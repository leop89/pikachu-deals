# Pikachu deals

Checks eBay once a day for underpriced vintage English Pikachu cards and writes a one-page report. It uses eBay's official Browse API, and it only searches: it never bids or buys.

Needs Python 3.9 or newer. Nothing else to install.

## Try it now (no eBay keys)

```
python pikachu_deals.py --demo --open
```

The listings in demo mode are made up. On a Mac, use `python3`.

## When eBay approves your account

1. On developer.ebay.com, create a **Production** keyset (not Sandbox).
2. eBay may keep the keyset disabled until you deal with "Marketplace Account Deletion" notifications. You either subscribe or claim an exemption. Read the exemption wording before you choose: this tool saves item IDs and prices for 90 days, plus the latest report. It never saves seller usernames.
3. Run `python pikachu_deals.py --setup` and paste the App ID and Cert ID. They are saved in `.pikachu-deals` in your home folder, outside this project. Never commit them.
4. Run `python pikachu_deals.py --open`.

## Run it every day at 9:00

The computer must be on at that time.

**Windows** (use your own folder path):

```
schtasks /Create /SC DAILY /ST 09:00 /TN PikachuDeals /TR "py C:\pikachu-deals\pikachu_deals.py --open"
```

**Mac:** run `crontab -e` and add this line (use your own folder path):

```
0 9 * * * /usr/bin/python3 "$HOME/pikachu-deals/pikachu_deals.py" --open
```

Keep the folder directly in your home folder, because macOS can block scheduled jobs from reading Documents, Desktop and Downloads.

## What counts as a deal

Price plus shipping must be at least 20% and $5 under the card's usual price in `config.json`.

- **Buy It Now:** listings appear once, then again only if the price drops.
- **Auctions:** those ending within 25 hours appear with a maximum bid. The current bid is not the final price.
- **No target price:** promos, Base Set 2, Neo Genesis, Legendary Collection, and grades without a price are listed for you to judge. Add prices in `config.json` to have them checked.

Useful settings in `config.json`: `discount`, `min_saving`, `max_price`, `min_feedback_percent`, `cards` and `exclude_words`.

## Limits

- Usual prices were estimated on 28 December 2026 from public price guides, which often disagree. Refresh them every month or so from eBay sold listings.
- Cards are identified from the title alone. Raw cards with no stated condition are priced as lightly played. Always check the photos.
- Only US listings in US dollars are searched.

## The website

`docs/index.html` is a stand-alone site. Pick your printing on a drawn card, open filtered eBay searches for it, check whether a listing is a deal, and keep a shortlist (saved in your own browser). It has its own copy of the prices, so update it when you change `config.json`.

## Tests

```
python -m unittest
```
