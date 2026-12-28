#!/usr/bin/env python3
"""Daily eBay deal finder for vintage English Pikachu cards.

  python pikachu_deals.py --demo     try it with made-up listings (no keys needed)
  python pikachu_deals.py --setup    save your eBay keys (typed in, never shown)
  python pikachu_deals.py --open     do the daily run and open the report

Uses eBay's official Browse API. It only searches; it never bids or buys.
Python 3.9+, no extra packages.
"""
import argparse
import base64
import datetime as dt
import getpass
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIVATE = Path.home() / ".pikachu-deals"      # keys + history live outside the project
KEYS_FILE = PRIVATE / "keys.json"
SEEN_FILE = PRIVATE / "seen.json"
REPORT_FILE = HERE / "report.html"

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
CARD_CATEGORY = "183454"                      # CCG Individual Cards
GRADED, UNGRADED = "2750", "4000"
UTC = dt.timezone.utc


# ---------- reading a listing title ----------

NEGATED = re.compile(r"\b(?:not|non|no)[\s-]+(?:a\s+)?(?:1st(?:\s+ed(?:ition)?)?|first\s+edition|shadowless)\b")
FIRST_ED = re.compile(r"\b(?:1st\s*ed(?:ition)?|first\s+ed(?:ition)?|1st)\b")
GRADE = re.compile(
    r"\b(psa|bgs|cgc|sgc|tag|ace)\b[\s:-]*"
    r"(?:(?:gem|mint|mt|nm|near|pristine|graded|grade|ex|vg|good)[\s/-]*)*"
    r"(10|[1-9](?:\.5)?)(?![\d/.])")
RAW_CONDITIONS = [   # worst first, so "LP/MP" is treated as MP
    ("DMG", re.compile(r"\b(?:damaged?|dmg|creased?|poor)\b")),
    ("HP", re.compile(r"\b(?:hp|heavily played|heavy play)\b(?!\s*\d)")),
    ("MP", re.compile(r"\b(?:mp|moderately played|moderate play|played)\b")),
    ("LP", re.compile(r"\b(?:lp|lightly played|light play|excellent)\b")),
    ("NM", re.compile(r"\b(?:nm|near mint|mint)\b")),
]


def normalise(title):
    return re.sub(r"\s+", " ", title.lower().replace("’", "'")).strip()


def identify(title):
    """Return the card key for a title, or None. Unclear titles get the cheaper version."""
    t = NEGATED.sub(" ", normalise(title))
    first = bool(FIRST_ED.search(t))
    shadowless = "shadowless" in t
    red = bool(re.search(r"\bred[\s-]*cheeks?\b", t))

    if re.search(r"\b87/130\b|\bbase set (?:2|ii)\b(?!\d|/)", t):
        return "base_set_2"
    if re.search(r"\b70/111\b|\bneo genesis\b", t):
        return "neo_genesis_1st" if first else "neo_genesis"
    if re.search(r"\b86/110\b|\blegendary collection\b", t):
        return "legendary_collection"
    if re.search(r"\b60/64\b|\bjungle\b", t):
        if re.search(r"\bw[\s-]*(?:stamp|promo)|\bduelist\b", t):
            return "jungle_w_stamp"
        return "jungle_1st" if first else "jungle_unlimited"
    if re.search(r"\bblack star\b|\bwizards promo\b|\bwotc promo\b|\be3\b", t):
        return "wotc_promo"
    vintage = re.search(r"\b1999\b|\bwotc\b|\bwizards\b|#\s?58\b", t)
    if "58/102" in t or shadowless or ("base set" in t and vintage):
        if first:
            return "base_1st_red" if red else "base_1st_yellow"
        if red:
            return "base_shadowless_red"
        return "base_shadowless_yellow" if shadowless else "base_unlimited"
    return None


def read_grade(title):
    m = GRADE.search(normalise(title))
    return (m.group(1).upper(), m.group(2)) if m else None


def read_condition(title):
    t = normalise(title)
    for name, pattern in RAW_CONDITIONS:
        if pattern.search(t):
            return name
    return None


def is_excluded(title, words):
    t = normalise(title)
    return any(re.search(r"(?<!\w)" + re.escape(w.lower()) + r"(?!\w)", t) for w in words)


# ---------- judging a listing ----------

def money(value):
    """US dollar amount from an eBay price object, or None."""
    try:
        if value["currency"] != "USD":
            return None
        amount = float(value["value"])
        return amount if 0 <= amount < 10_000_000 else None
    except (KeyError, TypeError, ValueError):
        return None


def judge(item, cfg, now):
    """Turn one API result into a report row, or None if it should be skipped."""
    title = str(item.get("title", ""))[:200]
    if not re.search(r"\bpi(?:ka|cka)ch(?:u|oo)\b", normalise(title)) or is_excluded(title, cfg["exclude_words"]):
        return None
    key = identify(title)
    if key is None or key not in cfg["cards"]:
        return None

    seller = item.get("seller") or {}
    try:
        percent, score = float(seller["feedbackPercentage"]), int(seller["feedbackScore"])
    except (KeyError, TypeError, ValueError):
        return None
    if percent < cfg["min_feedback_percent"] or score < cfg["min_feedback_score"]:
        return None

    url = str(item.get("itemWebUrl", ""))
    if not url.startswith("https://www.ebay.com/"):
        return None
    image = str((item.get("image") or {}).get("imageUrl", ""))
    if not image.startswith("https://i.ebayimg.com/"):
        image = ""

    auction = "AUCTION" in (item.get("buyingOptions") or []) and item.get("_kind") == "auction"
    price = money(item.get("currentBidPrice")) if auction else None
    if price is None:
        price = money(item.get("price"))
    if price is None:
        return None
    ends = None
    if auction:
        try:
            ends = dt.datetime.fromisoformat(item["itemEndDate"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            return None
        if ends <= now:
            return None

    costs = [money(o.get("shippingCost")) for o in item.get("shippingOptions") or []]
    costs = [c for c in costs if c is not None]
    shipping = min(costs) if costs else float(cfg["assumed_shipping"])

    notes = [] if costs else ["Shipping not listed; assumed ${:.2f}".format(shipping)]
    card = cfg["cards"][key]
    prices = card["prices"]
    if str(item.get("conditionId")) == GRADED:
        grade = read_grade(title)
        label = " ".join(grade) if grade else "Graded (grade unclear)"
        comp = prices.get(label) if grade else None
    else:
        condition = read_condition(title)
        label = "Raw " + (condition or "(condition not stated)")
        comp = prices.get("raw NM")
        if comp is not None:
            comp *= cfg["condition_multipliers"][condition or "LP"]
        if read_grade(title):
            notes.append("Title mentions a grade but it is listed as ungraded")

    total = price + shipping
    row = {"id": str(item.get("itemId", "")), "title": title, "url": url, "image": image,
           "card": card["name"], "label": label, "price": price, "shipping": shipping,
           "total": total, "comp": comp, "auction": auction, "ends": ends,
           "bids": item.get("bidCount") or 0, "feedback": f"{percent:g}% ({score:,})", "notes": notes}
    if comp is None:
        row["kind"] = "unpriced"
        return row
    ceiling = min(comp * (1 - cfg["discount"]), comp - cfg["min_saving"])
    row["max_price"] = ceiling - shipping     # most to pay or bid, before shipping
    row["saving"] = comp - total
    if total > ceiling or row["max_price"] <= 0:
        return None
    if not auction and total < comp * cfg["suspicious_below"]:
        notes.append("Very cheap for this card. Check the photos for a fake or wrong version")
    if key == "base_shadowless_red" and "shadowless" not in normalise(title):
        notes.append("Red cheeks but not called shadowless. Check the photo")
    row["kind"] = "auction" if auction else "deal"
    return row


# ---------- eBay ----------

def request_json(req):
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read(20_000_000))


def get_token(keys):
    basic = base64.b64encode(f"{keys['client_id']}:{keys['client_secret']}".encode()).decode()
    body = urllib.parse.urlencode({"grant_type": "client_credentials",
                                   "scope": "https://api.ebay.com/oauth/api_scope"}).encode()
    return request_json(urllib.request.Request(TOKEN_URL, data=body, headers={
        "Authorization": "Basic " + basic,
        "Content-Type": "application/x-www-form-urlencoded"}))["access_token"]


def search(token, query, kind, cfg, now):
    filters = ["conditionIds:{%s|%s}" % (GRADED, UNGRADED), "itemLocationCountry:US",
               "price:[1..%s]" % cfg["max_price"], "priceCurrency:USD"]
    if kind == "auction":
        end = now + dt.timedelta(hours=cfg["auction_hours"])
        filters += ["buyingOptions:{AUCTION}", "itemEndDate:[..%s]" % end.strftime("%Y-%m-%dT%H:%M:%SZ")]
    else:
        filters.append("buyingOptions:{FIXED_PRICE}")
    headers = {"Authorization": "Bearer " + token, "X-EBAY-C-MARKETPLACE-ID": "EBAY_US"}
    for page in range(cfg["pages_per_search"]):
        params = {"q": query, "category_ids": CARD_CATEGORY, "limit": 200, "offset": page * 200,
                  "sort": "endingSoonest" if kind == "auction" else "newlyListed", "filter": ",".join(filters)}
        data = request_json(urllib.request.Request(SEARCH_URL + "?" + urllib.parse.urlencode(params), headers=headers))
        for item in data.get("itemSummaries") or []:
            item["_kind"] = kind
            yield item
        if not data.get("next"):
            break


def collect(cfg, now):
    token = get_token(load_keys())
    found = {}
    for query in cfg["searches"]:
        for kind in ("fixed", "auction"):
            for item in search(token, query, kind, cfg, now):
                found.setdefault((item.get("itemId"), kind), item)
    return list(found.values())


# ---------- private files ----------

def write_private(path, data):
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def setup():
    print("Paste your PRODUCTION keys from developer.ebay.com. Nothing will show as you paste.")
    keys = {"client_id": getpass.getpass("App ID (Client ID): ").strip(),
            "client_secret": getpass.getpass("Cert ID (Client Secret): ").strip()}
    if not all(keys.values()):
        sys.exit("Both values are needed. Nothing was saved.")
    if "-SBX-" in keys["client_id"]:
        sys.exit("That is a Sandbox key. Use the Production one. Nothing was saved.")
    try:
        get_token(keys)
    except urllib.error.HTTPError as e:
        sys.exit(f"eBay did not accept those keys (error {e.code}). Nothing was saved.")
    write_private(KEYS_FILE, keys)
    print(f"Keys work and are saved in {KEYS_FILE}")


def load_keys():
    if not KEYS_FILE.exists():
        raise RuntimeError("No eBay keys yet. Run: python pikachu_deals.py --setup")
    return json.loads(KEYS_FILE.read_text())


def only_new(rows, now):
    """Hide Buy It Now rows already reported at the same or a lower price. Auctions always show."""
    try:
        seen = json.loads(SEEN_FILE.read_text())
    except (FileNotFoundError, ValueError):
        seen = {}
    fresh = []
    for r in rows:
        old = seen.get(r["id"])
        if r["auction"] or old is None or r["total"] < old["total"] - 0.01:
            if old and not r["auction"]:
                r["notes"].append("Price dropped from ${:.2f}".format(old["total"]))
            fresh.append(r)
        if not r["auction"]:
            seen[r["id"]] = {"total": min(r["total"], old["total"]) if old else r["total"],
                             "date": now.date().isoformat()}
    cutoff = (now - dt.timedelta(days=90)).date().isoformat()
    return fresh, {k: v for k, v in seen.items() if v["date"] >= cutoff}


# ---------- report ----------

STYLE = """body{font:16px/1.5 system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#222;background:#fff}
h2{margin-top:2.2rem}.row{display:flex;gap:1rem;padding:1rem 0;border-top:1px solid #ddd}
.row img{width:90px;height:120px;object-fit:contain}.row a{font-weight:600;color:#0b57d0}
.note{color:#9a4b00}.muted{color:#666}.big{font-weight:600}
@media(prefers-color-scheme:dark){body{background:#181818;color:#eee}.row{border-color:#444}.row a{color:#8ab4f8}.note{color:#ffb870}.muted{color:#aaa}}"""


def row_html(r):
    e = html.escape
    img = f'<img src="{e(r["image"])}" alt="" loading="lazy">' if r["image"] else ""
    line = f'<span class="big">${r["total"]:,.2f}</span> with shipping'
    if r["comp"] is not None:
        line += f' · usual price about ${r["comp"]:,.2f}'
    if r["kind"] == "deal":
        line += f' · ${r["saving"]:,.2f} under'
    if r["auction"]:
        ends = r["ends"].astimezone().strftime("%a %I:%M %p")
        line += f' · {int(r["bids"])} bids · ends {ends}'
        if r["kind"] == "auction":
            line += f' · <span class="big">bid no more than ${r["max_price"]:,.2f}</span>'
    notes = "".join(f'<div class="note">{e(n)}</div>' for n in r["notes"])
    return (f'<div class="row">{img}<div><a href="{e(r["url"])}" rel="noreferrer">{e(r["title"])}</a>'
            f'<div>{line}</div><div class="muted">{e(r["card"])} · {e(r["label"])} · seller {e(r["feedback"])}</div>{notes}</div></div>')


def write_report(rows, now, demo=False, error=None):
    sections = [("deal", "Buy It Now deals", lambda r: -r["saving"]),
                ("auction", "Auctions ending soon, still under your limit", lambda r: r["ends"]),
                ("unpriced", "No target price set: judge these yourself", lambda r: r["total"])]
    body = ""
    if error:
        body = f'<p class="note big">Today\'s run failed: {html.escape(error)}</p>'
    else:
        for kind, heading, order in sections:
            picked = sorted((r for r in rows if r["kind"] == kind), key=order)
            body += f"<h2>{heading} ({len(picked)})</h2>" + ("".join(map(row_html, picked)) or '<p class="muted">Nothing today.</p>')
    banner = '<p class="note big">DEMO: these listings are made up.</p>' if demo else ""
    csp = "default-src 'none'; img-src https://i.ebayimg.com; style-src 'unsafe-inline'"
    REPORT_FILE.write_text(
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{csp}">'
        '<meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Pikachu deals</title><style>{STYLE}</style></head><body><h1>Pikachu deals</h1>'
        f'<p class="muted">{now.astimezone().strftime("%A %d %B %Y, %I:%M %p")}</p>{banner}{body}</body></html>', encoding="utf-8")


# ---------- main ----------

def demo_items(now):
    items = json.loads((HERE / "sample_listings.json").read_text(encoding="utf-8"))
    for i in items:
        if "_ends_in_hours" in i:
            i["itemEndDate"] = (now + dt.timedelta(hours=i["_ends_in_hours"])).isoformat()
    return items


def main():
    ap = argparse.ArgumentParser(description="Daily eBay deal finder for vintage English Pikachu cards")
    ap.add_argument("--setup", action="store_true", help="save your eBay keys")
    ap.add_argument("--demo", action="store_true", help="use made-up listings, no keys needed")
    ap.add_argument("--open", action="store_true", help="open the report when done")
    args = ap.parse_args()
    if args.setup:
        return setup()
    now = dt.datetime.now(UTC)
    failed = None
    try:
        cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
        items = demo_items(now) if args.demo else collect(cfg, now)
        rows = [r for r in (judge(i, cfg, now) for i in items) if r]
        if args.demo:
            write_report(rows, now, demo=True)
        else:
            rows, seen = only_new(rows, now)
            write_report(rows, now)
            write_private(SEEN_FILE, seen)      # only after the report is safely written
        print(f"Checked {len(items)} listings, {len(rows)} in the report: {REPORT_FILE}")
    except urllib.error.HTTPError as e:
        failed = f"eBay returned error {e.code}. 401 means a key problem, 403 means no API access, 429 means the daily limit."
    except urllib.error.URLError as e:
        failed = f"Could not reach eBay ({e.reason})."
    except (RuntimeError, ValueError, KeyError, OSError) as e:
        failed = f"{type(e).__name__}: {e}"
    if failed:
        write_report([], now, error=failed)
        print(failed, file=sys.stderr)
    if args.open:
        webbrowser.open(REPORT_FILE.as_uri())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
