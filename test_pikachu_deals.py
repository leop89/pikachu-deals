import copy
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import pikachu_deals as p

CFG = json.loads((p.HERE / "config.json").read_text())
NOW = dt.datetime(2026, 12, 28, 20, tzinfo=dt.timezone.utc)
BASE = {"itemId": "x", "title": "Pikachu 60/64 Jungle 1st Edition PSA 9", "conditionId": "2750",
        "price": {"value": "90", "currency": "USD"}, "seller": {"feedbackPercentage": "99.9", "feedbackScore": 100},
        "shippingOptions": [{"shippingCost": {"value": "5", "currency": "USD"}}],
        "buyingOptions": ["FIXED_PRICE"], "itemWebUrl": "https://www.ebay.com/itm/1", "_kind": "fixed"}


def item(**changes):
    return {**copy.deepcopy(BASE), **changes}


class Titles(unittest.TestCase):
    def test_cards(self):
        for title, want in {
            "Pikachu 58/102 Base Set Unlimited": "base_unlimited",
            "Pikachu 58/102 not 1st edition not shadowless": "base_unlimited",
            "Pikachu Shadowless 58/102": "base_shadowless_yellow",
            "Shadowless Red Cheeks Pikachu 1999": "base_shadowless_red",
            "1st Edition Pikachu 58/102": "base_1st_yellow",
            "1st Edition Red Cheeks Pikachu Base Set 58/102": "base_1st_red",
            "Pikachu Jungle 60/64": "jungle_unlimited",
            "Pikachu 87/130 Base Set 2": "base_set_2",
            "1999 Base Set 25 card Pikachu": "base_unlimited",
            "Pikachu plush": None,
        }.items():
            self.assertEqual(p.identify(title), want, title)

    def test_grades(self):
        for title, want in {"PSA 9 MINT": ("PSA", "9"), "PSA GEM MT 10": ("PSA", "10"), "CGC 8.5": ("CGC", "8.5"),
                            "PSA 58/102": None, "psa9": None, "Pikachu 58/102": None}.items():
            self.assertEqual(p.read_grade(title), want, title)

    def test_condition(self):
        self.assertEqual(p.read_condition("Pikachu LP/MP"), "MP")
        self.assertIsNone(p.read_condition("Pikachu 58/102"))


class Judging(unittest.TestCase):
    def test_deal_and_not_deal(self):
        self.assertEqual(p.judge(item(), CFG, NOW)["kind"], "deal")
        self.assertIsNone(p.judge(item(price={"value": "130", "currency": "USD"}), CFG, NOW))

    def test_shipping_counts(self):
        dear = [{"shippingCost": {"value": "60", "currency": "USD"}}]
        self.assertIsNone(p.judge(item(shippingOptions=dear), CFG, NOW))

    def test_grade_needs_graded_listing(self):
        r = p.judge(item(conditionId="4000", price={"value": "1", "currency": "USD"}), CFG, NOW)
        self.assertTrue(r is None or r["comp"] < 20)

    def test_rejects(self):
        for bad in (dict(title="Japanese Pikachu Jungle 60/64"), dict(title="Pikachu Jungle lot of 5"),
                    dict(seller={"feedbackPercentage": "90", "feedbackScore": 100}), dict(seller=None),
                    dict(itemWebUrl="https://evil.example/www.ebay.com/"), dict(itemWebUrl="javascript:alert(1)"),
                    dict(price={"value": "junk", "currency": "USD"}), dict(price={"value": "9", "currency": "GBP"})):
            self.assertIsNone(p.judge(item(**bad), CFG, NOW), bad)

    def test_auction_ended(self):
        self.assertIsNone(p.judge(item(_kind="auction", buyingOptions=["AUCTION"],
                                       itemEndDate="2026-12-28T19:00:00.000Z"), CFG, NOW))


class Output(unittest.TestCase):
    def test_script_in_title_is_escaped(self):
        r = p.judge(item(title="Pikachu Jungle 60/64 1st Edition PSA 9 <script>x</script>"), CFG, NOW)
        self.assertNotIn("<script>", p.row_html(r))

    def test_seen_and_price_drop(self):
        with tempfile.TemporaryDirectory() as d:
            p.PRIVATE, p.SEEN_FILE = Path(d), Path(d) / "seen.json"
            rows, seen = p.only_new([p.judge(item(), CFG, NOW)], NOW)
            self.assertEqual(len(rows), 1)
            p.write_private(p.SEEN_FILE, seen)
            self.assertEqual(p.only_new([p.judge(item(), CFG, NOW)], NOW)[0], [])
            lower = item(price={"value": "80", "currency": "USD"})
            self.assertEqual(len(p.only_new([p.judge(lower, CFG, NOW)], NOW)[0]), 1)


if __name__ == "__main__":
    unittest.main()
