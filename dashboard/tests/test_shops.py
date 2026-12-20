"""Shops and services (T1079): `scdash/shops.py` (Now's rows, Travel's line, the shop catalog), `RefData`'s readers for
them, and the loading fee's words. The services are the committed table's; the prices are invented. Run:
    python -m unittest discover -s dashboard/tests -p "test_shops.py"
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_surface as TS
from scdash import shops, views
from scdash.refdata import RefData

TERMS = {"1": {"terminal": "Refinery Shop - Levski", "shop": "SCShop_Levski_Refinery_Store", "place": "levski", "system": "Nyx", "where": "Levski"},
         "2": {"terminal": "Guns - Checkmate", "shop": None, "place": None, "system": "Pyro", "where": "Checkmate Station"},
         "3": {"terminal": "Example Pharmacy - Area 18", "shop": None, "place": None, "system": "Stanton", "where": "Area 18"},
         "4": {"terminal": "Nowhere Shop - Nowhere", "shop": None, "place": None, "system": "Pyro", "where": "Nowhere"}}
GOODS = {"item:a": {"name": "Example Module", "kind": "item", "category": "Mining Modules",
                    "rows": [[1, 1400, None, "2026-12-19"], [2, 1000, None, "2026-12-17"], [4, 0, None, "2026-12-19"]]},
         "item:b": {"name": "Example Pen", "kind": "item", "category": "Consumables", "rows": [[3, 99, None, "2026-12-18"]]},
         "rental:c": {"name": "Example Ship", "kind": "rental", "category": None, "rows": [[2, 28665, None, "2026-11-02"]]}}


def ref(stock=True):
    folder = Path(tempfile.mkdtemp())
    if stock:
        (folder / "stock.json").write_text(json.dumps({"terminals": TERMS, "goods": GOODS}), encoding="utf-8")
    return RefData(prices=folder / "prices.json")


class Catalog(unittest.TestCase):
    def setUp(self):
        self.ref = ref()
        data, self.rev = shops.build_shops(self.ref)
        self.doc = json.loads(data)
        self.thing = {t["key"]: t for t in self.doc["things"]}

    def sellers(self, key):
        d = self.doc
        return [(d["shops"][i]["name"], d["shops"][i]["place"], price, d["days"][day]) for i, price, day in self.thing[key]["rows"]]

    def test_a_thing_has_its_sellers_the_cheapest_first_each_with_its_day(self):
        self.assertEqual(self.sellers("item:a"), [("Guns", "checkmate", "1,000", ["Dec 17", True]), ("Refinery Shop", "levski", "1,400", ["Dec 19", False])])
        self.assertEqual(self.sellers("item:b"), [("Example Pharmacy", "area18", "99", ["Dec 18", False])])      # the patch's first day is new
        self.assertEqual((self.thing["rental:c"]["kind"], self.doc["old_text"], self.doc["rev"]), ("Ship to rent", "before 5.0", self.rev))

    def test_a_shop_with_no_report_is_listed_where_the_place_is_matched(self):
        levski = {s["name"]: s for s in self.doc["shops"] if s["place"] == "levski"}
        self.assertEqual((levski["Refinery Shop"]["n"], levski["Refinery Shop"]["deck"]), (1, "Refinery deck"))
        self.assertEqual((levski["Cordry's"]["n"], levski["Cordry's"]["day"], levski["Cordry's"]["sells"]), (0, None, "armor, helmets, undersuits, backpacks"))
        self.assertEqual([s["name"] for s in self.doc["shops"] if s["place"] == "checkmate"], ["Guns"])   # its shops are not matched

    def test_one_thing_gives_a_shop_no_kind(self):
        """T1084: one player's report of one thing made "Bounty Office (medical supplies)"."""
        kind = lambda n, sells=None: shops._shop_kind({"sells": sells, "kinds": {"medical supplies": n} if n else {}, "n": n})
        self.assertEqual([kind(n) for n in (0, 1, 2)], [None, None, "medical supplies"])
        self.assertIsNotNone(kind(1, "armor, helmets"), "a range written down says it without any")
        self.assertEqual(shops._shop_kind({"sells": None, "kinds": {shops.FOOD: 1}, "n": 1}), shops.FOOD, "Pyro's stalls have one each")

    def test_without_a_price_table_the_shops_stand_alone(self):
        doc = shops.shops_doc(ref(stock=False))
        self.assertEqual((doc["things"], doc["prices_from"], doc["shops_text"]), ([], None, None))
        self.assertIn("Cordry's", [s["name"] for s in doc["shops"]])


class Services(unittest.TestCase):
    def rows(self, place):
        return {r["k"]: r["text"] for r in shops.place_rows(ref(), place) or []}

    def test_levski(self):
        got = self.rows("levski")
        self.assertIn("Refuel and repair \u00b7 refinery \u00b7 hangars to XL", got["Services"])
        self.assertEqual(got["Beds"], "Hospital beds \u00b7 they can be your wake-up point")
        self.assertIn("loads and unloads a stored ship by itself", got["Trade"])
        self.assertIn("Cordry's (armor)", got["Grand Barter"])
        self.assertTrue(got["Grand Barter"].startswith("Bottom deck: "))
        self.assertTrue(all(len(t) <= shops.ROW_CHARS for t in got.values()))

    def test_what_is_not_known_is_a_question_mark(self):
        self.assertEqual(self.rows("new-babbage")["Beds"], "Hospital beds \u00b7 wake-up point: ?")
        self.assertNotIn("by itself", self.rows("new-babbage")["Trade"])
        self.assertIn("not marked as loading a ship by itself", self.rows("pyro-gateway-nyx")["Trade"])

    def test_a_moon_and_a_place_not_in_the_table_say_nothing(self):
        for place in ("daymar", "nyx-i", "no-such-place", None):
            self.assertEqual((shops.place_rows(ref(), place), shops.arrival_line(ref(), place)), (None, None), place)

    def test_the_views_carry_them(self):
        log = TS.Log()
        log.line(6, TS.TravelThere.LEVSKI)
        site = views.now_view(TS.context(log))["site"]
        self.assertEqual((site["at"], site["shops"], site["rows"][0]["k"]), ("Levski", "levski", "Services"))
        log.line(10, TS.TravelThere.TARGET)          # toward Nyx I: its own words, not repeated here (T1075)
        self.assertEqual(sum("ship services" in x for x in views.travel_view(TS.context(log))["arrive"]), 1)
        self.assertTrue(shops.arrival_line(ref(), "levski").startswith("Refuel and repair, refinery, hangars to XL"))


class LoadingFee(unittest.TestCase):
    """The trade view's words against the trade reader's table."""

    def test_the_words_are_the_tables(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
        self.addCleanup(sys.path.pop, 0)
        from sctrade import fees
        self.assertEqual([round(2 * fees.PER_BOX[n] / n + 1e-9) for n in (32, 16, 1)], [43, 45, 60])
        self.assertIn("%d a trip, then about 43 a SCU in boxes of 32, 45 in 16s, 60 in 1s" % (2 * fees.BASE), views.MG_FEE_OWN)

    def test_a_row_says_the_estimate_apart_from_its_net(self):
        self.assertEqual(views._fee({"loading_fee": 3020, "fees": 4240}), {"fee": "loading fee, rough est. 3,020, both ends (CargoDeck took off 4,240)"})
        self.assertEqual(views._fee({"loading_fee": 3020}), {"fee": "loading fee, rough est. 3,020, both ends"})
        self.assertEqual(views._fee({"fees": 4240}), {})


if __name__ == "__main__":
    unittest.main()
