"""The catalog (PLAN T277 §4.4, stage P2): `scdash/catalog.py`, `GET /api/catalog`, and the two
`RefData` lookups it reads through (`best_price`, `best_refinery(system=)`).

Requirements: NP-R8 (the shape, all 39 ores and 86 spots of the real table (79 until T655), every text bounded, every
figure worded, `pickable` false exactly for the ores with no spawn record), NP-R9 (no price table; no
ore table, a damaged one), NP-R10 (one catalog per run, `rev` a hash of its bytes, in the payload from
the first message), NP-R11 (nothing in the message but `picks.catalog_rev`; built with the loop's lock
free), NP-R30 (`crafts` from `RefData.crafts`, with `cell`), NP-R35 (a changed `catalog_rev` alone is
in the next message). Round 5b (stage P2-fix): NP-R51 (one index: `pickable` true exactly when `at`
holds a spot, equal to `ore_pick`'s; the catalog opens no file), NP-R52 (an ore listed twice at one
spot has its larger share in `ore_spots`, `spot_mix`, `at` and `mining`), NP-R54 (503 before the
build), belts in the null group, the two `_from` strings; review T326's findings (a damaged entry of
the ore table is left out, not raised; an ore's name over 40 characters is left out, never cut).

Every table here is invented, in the shapes of the real ones (prices.json is not in the repo); an ore
table is a folder with an `ores.json` that `RefData(folder=...)` reads. The tests marked "real table"
read dashboard/reference/ as committed.

Run: python -m unittest discover -s dashboard/tests -p "test_catalog.py"
"""
import copy
import hashlib
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import test_service_helpers as h
from scdash import catalog, config, refdata, service
from scdash.names import LocationNames
from scdash.refdata import RefData
from scdash.server import READ
from test_service import Case

MINING_CUT = h.RUN_A.read_bytes()[:10756]

# The real tables' answer measured on 2026-12-05 (build 4.10.201.48085, with this PC's prices.json): 45,850
# bytes as P2 built it, 45,784 after P2-fix (belts in one group); 43,539 with no price table. Stage PG (a
# planet with its moons, 13 groups in place of 31): 45,295, and 43,050 with no price table. The bound is
# that and a quarter more (PLAN §4.4, T7). T534 (Dec 9) added each pickable ore's `best_spots`, four
# lists of three spots (none, Stanton, Pyro, Nyx first): 163,826 bytes, 161,613 with no price table, of
# which the lists are 117,779. T544 stage M (Dec 9) added each pickable ore's `modules`: 167,108 bytes with
# stage R's first mining.json (this PC's prices), of which the 33 blocks are 5,042; the bound is unchanged.
# T1081 (Dec 19) added Nyx I's second level, its 99 towns and the 634 sites the search finds: 227,992 bytes, of
# which the level is 41,582 (the sites 26,975); the bound is that and a quarter more again.
MEASURED_BYTES = 227992
SIZE_BOUND = MEASURED_BYTES * 5 // 4


# ---------------------------------------------------------------------------- invented tables

def _rock(mode, setting, sig, sizes=None):
    r = {"mode": mode, "setting": setting, "tier": None, "signature": sig}
    if sizes is not None:
        r["clusters"] = [{"preset": "P", "clustering": 100.0,
                          "sizes": [{"rocks": n, "chance": c, "scan": sig * n, "lookalikes": []} for n, c in sizes]}]
    return r


SPOTS = {
    "lyria": {"name": "Lyria", "kind": "moon", "body": "Lyria", "system": "Stanton"},
    "lyr-field": {"name": "Inner Lyria field", "kind": "field", "body": "Lyria", "system": "Stanton"},
    "arc-l1-field": {"name": "ARC L1", "kind": "field", "body": "ArcCorp", "system": "Stanton"},
    "bloom": {"name": "Bloom", "kind": "planet", "body": "Bloom", "system": "Pyro"},
    "stanton-bases": {"name": "Asteroid mining bases in Stanton (51)", "kind": "asteroid bases", "body": None,
                      "system": "Stanton"},
    "ring": {"name": "Glaciem Ring", "kind": "belt", "body": "Glaciem Ring", "system": "Nyx"},
    "ring-station": {"name": "Ring Station", "kind": "station", "body": "Glaciem Ring", "system": "Nyx"},
}

# ore -> (tier, modes, rocks, [(spot, mode, share, rock)])
ORES = {
    "Laranite": ("Uncommon", ["ship"],
                 {"Ast_Lar": _rock("ship", "asteroid", 3825, [(3, 0.6), (4, 0.3), (2, 0.1)]),
                  "Surf_Lar": _rock("ship", "surface", 3825, [(3, 0.6), (4, 0.3), (2, 0.1)])},
                 [("lyria", "ship", 0.285, "Surf_Lar"), ("arc-l1-field", "ship", 0.1, "Ast_Lar"),
                  ("bloom", "ship", 0.2, "Ast_Lar"), ("bloom", "ship", 0.05, "Surf_Lar")]),   # the larger first
    "Gold": ("Rare", ["ship"], {"Ast_Gold": _rock("ship", "asteroid", 3585, [(2, 0.6), (3, 0.6), (1, 0.2)])},
             [("bloom", "ship", 0.18, "Ast_Gold")]),
    "Iron": ("Common", ["ship"], {"Ast_Iron": _rock("ship", "asteroid", 4270, [(4, 0.6)])},
             [("lyria", "ship", 0.348, "Ast_Iron"), ("stanton-bases", "ship", 0.4, "Ast_Iron"),
              ("lyr-field", "ship", 0.3, "Ast_Iron"), ("ring", "ship", 0.5, "Ast_Iron"),
              ("arc-l1-field", "ship", 0.5, "Ast_Iron"), ("bloom", "ship", 0.1, "Ast_Iron")]),
    "Copper": ("Common", ["ship"], {"Ast_Cu": _rock("ship", "asteroid", 4240, [(4, 0.6)])},
               [("lyria", "ship", 0.348, "Ast_Cu"), ("stanton-bases", "ship", 0.3, "Ast_Cu"),
                ("lyr-field", "ship", 0.3, "Ast_Cu"), ("ring", "ship", 0.5, "Ast_Cu"),
                ("arc-l1-field", "ship", 0.4, "Ast_Cu"), ("bloom", "ship", 0.1, "Ast_Cu")]),
    "Quartz": ("Common", ["ship"], {"Ast_Q": _rock("ship", "asteroid", 4210, [(4, 0.6)])},
               [("stanton-bases", "ship", 0.2, "Ast_Q"), ("lyr-field", "ship", 0.4, "Ast_Q"),
                ("arc-l1-field", "ship", 0.0, "Ast_Q"), ("bloom", "ship", 0.47, "Ast_Q")]),
    "Ice": ("Common", ["ship"], {"Ast_Ice": _rock("ship", "asteroid", 4300, [(4, 0.6)])},     # refined: Pressurized Ice
            [("ring", "ship", 0.01, "Ast_Ice")]),
    "Hadanite": (None, ["hand"], {"FPS_Had": _rock("hand", None, 3000, [(1, 0.5), (2, 0.5)]),
                                  "FPS_Flow": _rock("hand", None, None)},
                 [("lyria", "hand", 0.2, "FPS_Had")]),
    "Beradom": (None, ["vehicle"], {"GV_Ber": _rock("vehicle", None, 4000)},
                [("lyria", "vehicle", 0.48, "GV_Ber"), ("bloom", "vehicle", 1, "GV_Ber")]),
    "Jaclium": (None, ["hand"], {"FPS_Jac": _rock("hand", None, 3000)}, []),
    "Carinite": (None, ["hand", "vehicle"], {"FPS_Car": _rock("hand", None, 3000),
                                             "GV_Car": _rock("vehicle", None, 4000)}, []),
}

REFINERIES = {
    "_meta": {}, "methods": {},
    "places": {"arc-l2": {"name": "ARC-L2 Lively Pathway Station", "short": "ARC-L2", "system": "Stanton"},
               "checkmate": {"name": "Checkmate", "short": "Checkmate", "system": "Pyro"}},
    "stations": {
        "arc-l2": {"name": "ARC-L2 Lively Pathway Station", "system": "Stanton", "place": "arc-l2", "yields": {
            "Laranite": [{"bonus": 7, "date": "2026-10-24", "source": "uex"}],
            "Gold": [{"bonus": -2, "date": "2026-10-24", "source": "uex"}]}},
        "checkmate": {"name": "Checkmate", "system": "Pyro", "place": "checkmate", "yields": {
            "Laranite": [{"bonus": 9, "date": "2026-11-17", "source": "uex"}],
            "Iron": [{"bonus": 3, "date": "2026-11-02", "source": "uex"}]}}}}

PRICES = {
    "_meta": {},
    "terminals": {"1": {"terminal": "TDD Area 18", "type": "commodity", "place": "area18", "system": "Stanton"},
                  "2": {"terminal": "Admin Checkmate", "type": "commodity", "place": "checkmate", "system": "Pyro"},
                  "3": {"terminal": "Admin ARC-L2", "type": "commodity", "place": "arc-l2", "system": "Stanton"}},
    "commodities": {
        "Laranite": {"rows": [{"terminal": 1, "place": "area18", "buy": None, "sell": 33000, "date": "2026-11-26"},
                              {"terminal": 2, "place": "checkmate", "buy": None, "sell": 35000, "date": "2026-11-20"},
                              {"terminal": 3, "place": "arc-l2", "buy": 31000, "sell": None, "date": "2026-11-27"}]},
        "Gold": {"rows": [{"terminal": 3, "place": "arc-l2", "buy": None, "sell": 6000, "date": "2026-11-25"},
                          {"terminal": 1, "place": "area18", "buy": None, "sell": 6000, "date": "2026-11-25"}]},
        "Pressurized Ice": {"rows": [{"terminal": 1, "place": "area18", "buy": None, "sell": 900, "date": "2026-11-21"}]},
        # A tie on price: the newer row, though its place comes later A to Z (best_price's rule).
        "Copper": {"rows": [{"terminal": 1, "place": "area18", "buy": None, "sell": 500, "date": "2026-11-20"},
                            {"terminal": 2, "place": "checkmate", "buy": None, "sell": 500, "date": "2026-11-24"}]},
        # A price of 0 pays nothing: no best price.
        "Quartz": {"rows": [{"terminal": 1, "place": "area18", "buy": 20, "sell": 0, "date": "2026-11-24"}]}}}

CRAFTING = {
    "_meta": {},
    "ores": {
        "Laranite": {"blueprints": 41, "kinds": [{"kind": "ship components", "count": 22}, {"kind": "armor", "count": 12},
                                                 {"kind": "ship weapons", "count": 7}],
                     "stats": ["Integrity"], "no_effect": 0, "top": None},
        "Gold": {"blueprints": 5, "kinds": [{"kind": "armor", "count": 5}], "stats": None, "no_effect": 0, "top": None},
        "Iron": {"blueprints": 3, "kinds": [], "stats": None, "no_effect": 0, "top": None}}}

NAMES = LocationNames({
    "TDD_Area18": {"name": "Area 18", "short": "Area 18", "place": "area18", "system": "Stanton"},
    "RR_ARC_L2": {"name": "ARC-L2 Lively Pathway Station", "short": "ARC-L2", "place": "arc-l2", "system": "Stanton"},
    "Checkmate": {"name": "Checkmate Station", "short": "Checkmate", "place": "checkmate", "system": "Pyro"},
})


def ores_doc(ores=None, spots=None):
    """An invented ores.json: each ore's `found` rows, and the same rows in its spots' rock mixes."""
    ores = ORES if ores is None else ores
    spots = {k: dict(v, rocks={}) for k, v in (SPOTS if spots is None else spots).items()}
    out = {}
    for name, (tier, modes, rocks, found) in ores.items():
        out[name] = {"refined": "Pressurized Ice" if name == "Ice" else name, "tier": tier, "modes": modes,
                     "rocks": rocks, "found": [{"spot": s, "name": spots[s]["name"], "mode": m, "share": sh,
                                                "rock": rk, "setting": None} for s, m, sh, rk in found]}
        for s, m, sh, rk in found:
            spots[s]["rocks"].setdefault(m, []).append({"ore": name, "rock": rk, "share": sh, "mix": "M", "cluster": "P"})
    return copy.deepcopy({"_meta": {}, "ores": out, "spots": spots})     # a test may damage it: never the shared tables


class Tables:
    """A temporary reference folder holding the invented tables (any of them left out on request)."""

    def __init__(self, ores=None, refineries=REFINERIES, prices=PRICES, crafting=CRAFTING, raw_ores=None):
        self.dir = Path(tempfile.mkdtemp(prefix="scdash-catalog-"))
        if raw_ores is not None:
            (self.dir / "ores.json").write_bytes(raw_ores)
        elif ores is not False:
            (self.dir / "ores.json").write_text(json.dumps(ores or ores_doc()), encoding="utf-8")
        for name, doc in (("refineries.json", refineries), ("crafting.json", crafting)):
            if doc is not None:
                (self.dir / name).write_text(json.dumps(doc), encoding="utf-8")
        self.prices = self.dir / "prices.json"
        if prices is not None:
            self.prices.write_text(json.dumps(prices), encoding="utf-8")

    def ref(self):
        return RefData(folder=self.dir, prices=self.prices)

    def cleanup(self):
        for p in self.dir.iterdir():
            p.unlink()
        self.dir.rmdir()


def answer(tables, names=NAMES):
    data, rev = catalog.make(tables.ref(), names)
    return json.loads(data.decode("utf-8")), data, rev


class TablesCase(unittest.TestCase):
    def tables(self, **kw):
        t = Tables(**kw)
        self.addCleanup(t.cleanup)
        return t

    def rows(self, **kw):
        doc = answer(self.tables(**kw))[0]
        return doc, {r["ore"]: r for r in doc["ores"]}


# ---------------------------------------------------------------------------- the two worded keys

class WordedKeys(unittest.TestCase):
    def test_found_text(self):
        self.assertEqual(catalog.found_text(5, "Pyro, Stanton", True), "5 spots · Pyro, Stanton")
        self.assertEqual(catalog.found_text(1, "Stanton", True), "1 spot · Stanton")
        self.assertEqual(catalog.found_text(0, None, False), "no spawn record")
        self.assertEqual(catalog.found_text(3, "Pyro", False), "no spawn record")
        # Bounded at 60 (PLAN §4.4), written out: a bound read from the module would grow with it (T326 M16).
        self.assertEqual(catalog.found_text(44, "N" * 80, True), "44 spots · " + "N" * 48 + "…")
        self.assertEqual(len(catalog.found_text(44, "N" * 80, True)), 60)

    def test_day(self):
        """A date as 'Nov 26', the day not padded (T326 M23)."""
        self.assertEqual(catalog.day("2026-11-26"), "Nov 26")
        self.assertEqual(catalog.day("2026-11-09"), "Nov 9")
        self.assertEqual(catalog.day("2026-01-01"), "Jan 1")
        for bad in ("2026-13-01", "2026-11-32", "soon", None, 7, "2026-11"):
            self.assertIsNone(catalog.day(bad), repr(bad))

    def test_share_text_is_rounded(self):
        """0.348 is '35%', not cut to '34%' (T326 M36); an ore that is there is never '0%'."""
        self.assertEqual([catalog.share_text(x) for x in (0.348, 0.285, 0.05, 1, 0, 0.004, 0.005, 0.00001, 0.996)],
                         ["35%", "28%", "5%", "100%", "0%", "<1%", "<1%", "<1%", "100%"])

    def test_crafts_cell(self):
        cell = catalog.crafts_cell
        self.assertEqual(cell({"count": "41", "kinds": "ship components 22, armor 12, ship weapons 7"}),
                         "41 · ship components", "three kinds, the first of two words")
        self.assertEqual(cell({"count": "5", "kinds": "armor 5"}), "5 · armor", "one kind")
        self.assertEqual(cell({"count": "349", "kinds": "armor 235, ship components 114"}), "349 · armor")
        self.assertEqual(cell({"count": "7", "kinds": "very long kind of thing 7, armor 1"}),
                         "7 · very long kind of thing", "a first kind of several words")
        self.assertEqual(cell({"count": "3", "kinds": ""}), "3", "no kind named: the count alone")
        self.assertEqual(cell({"count": "3", "kinds": "armor"}), "3", "a first entry of one word")
        self.assertIsNone(cell(None))
        long = cell({"count": "99999", "kinds": "w " * 50 + "9"})
        self.assertEqual((len(long), long[-1], long[:10]), (60, "…", "99999 · w "), "bounded at 60 (T326 M16)")


# ---------------------------------------------------------------------------- the rows (invented tables)

class Rows(TablesCase):
    def test_the_shape_and_the_figures(self):
        doc, rows = self.rows()
        self.assertEqual(list(doc), ["schema", "rev", "prices_from", "refine_from", "ores", "places"])
        self.assertEqual(doc["schema"], 1)
        lar = rows["Laranite"]
        self.assertEqual(list(lar), ["ore", "pickable", "mode", "tier", "tier_rank", "rock", "top", "top_rocks",
                                     "spots", "systems", "found_text", "at", "refine", "sell", "crafts",
                                     "best_spots", "modules"])
        self.assertEqual((lar["mode"], lar["tier"], lar["tier_rank"]), ("Ship", "Uncommon", 2))
        self.assertEqual((lar["rock"], lar["top"], lar["top_rocks"]), ("3,825", "11,475", "×3"))
        self.assertEqual((lar["spots"], lar["systems"], lar["found_text"]), (3, "Pyro, Stanton", "3 spots · Pyro, Stanton"))
        self.assertEqual(lar["at"]["lyria"], {"share": 0.285, "text": "28%"})
        self.assertEqual(lar["refine"], {"bonus": "+9%", "at": "Checkmate", "date": "Nov 17", "value": 9})
        self.assertEqual(lar["sell"], {"price": "35,000", "at": "Checkmate", "date": "Nov 20", "value": 35000})
        self.assertEqual(rows["Gold"]["refine"]["bonus"], "-2%")
        self.assertEqual(rows["Iron"]["at"]["lyria"], {"share": 0.348, "text": "35%"}, "rounded, not cut (T326 M36)")

    def test_where_the_figures_come_from(self):
        """Round 5b (ruling 4): '<source>, newest <the newest date among the figures shown>', and
        "reports", not "crowd reports" (some bonuses are terminal readings)."""
        doc = self.rows()[0]
        self.assertEqual(doc["prices_from"], "UEX, newest Nov 25", "the newest date of the prices shown")
        self.assertEqual(doc["refine_from"], "reports, newest Nov 17")

    def test_the_price_is_the_refined_commodity_s(self):
        """prices.json is keyed by the refined name: Ice sells as Pressurized Ice."""
        self.assertEqual(self.rows()[1]["Ice"]["sell"], {"price": "900", "at": "Area 18", "date": "Nov 21", "value": 900})

    def test_an_ore_found_at_one_spot_reads_one_spot(self):
        self.assertEqual(self.rows()[1]["Gold"]["found_text"], "1 spot · Pyro")

    def test_an_ore_listed_twice_at_one_spot_takes_the_larger_share(self):
        self.assertEqual(self.rows()[1]["Laranite"]["at"]["bloom"], {"share": 0.2, "text": "20%"})

    def test_the_most_likely_cluster_and_the_fewest_rocks_on_a_tie(self):
        self.assertEqual((self.rows()[1]["Gold"]["top"], self.rows()[1]["Gold"]["top_rocks"]), ("7,170", "×2"))

    def test_hand_and_roc_ores_have_no_cluster_reading(self):
        """PLAN §7 item 7: a hand ore given cluster readings. The invented Hadanite rock has a cluster
        list, as the real one does: the row still gives none."""
        rows = self.rows()[1]
        self.assertEqual({k: rows["Hadanite"][k] for k in ("mode", "tier", "tier_rank", "rock", "top", "top_rocks")},
                         {"mode": "Hand", "tier": None, "tier_rank": 0, "rock": "3,000", "top": None, "top_rocks": None})
        self.assertEqual({k: rows["Beradom"][k] for k in ("mode", "rock", "top", "top_rocks")},
                         {"mode": "ROC", "rock": "4,000", "top": None, "top_rocks": None})

    def test_an_ore_with_no_spawn_record_cannot_be_picked(self):
        rows = self.rows()[1]
        for name in ("Jaclium", "Carinite"):
            r = rows[name]
            self.assertEqual((r["pickable"], r["mode"], r["tier"], r["rock"], r["top"], r["spots"], r["systems"],
                              r["at"], r["found_text"]),
                             (False, None, None, None, None, 0, None, {}, "no spawn record"), name)
        self.assertEqual({n for n, r in rows.items() if not r["pickable"]}, {"Jaclium", "Carinite"})

    def test_pickable_is_the_pick_routes_own_rule(self):
        t = self.tables()
        doc, ref = answer(t)[0], t.ref()
        for r in doc["ores"]:
            self.assertEqual(r["pickable"], ref.ore_pick(r["ore"])["pickable"], r["ore"])

    def test_crafts_from_refdata_with_the_cell(self):
        """NP-R30: the row's `crafts` is RefData.crafts's, with `cell`."""
        t = self.tables()
        rows = {r["ore"]: r for r in answer(t)[0]["ores"]}
        self.assertEqual(rows["Laranite"]["crafts"], dict(t.ref().crafts("Laranite"), cell="41 · ship components"))
        self.assertEqual(rows["Gold"]["crafts"]["cell"], "5 · armor")
        self.assertEqual(rows["Iron"]["crafts"]["cell"], "3")
        self.assertIsNone(rows["Hadanite"]["crafts"], "the crafting table has no entry")

    def test_with_no_price_table_only_the_prices_go(self):
        """NP-R9: every `sell` and `prices_from` null; nothing else changes."""
        with_doc, with_rows = self.rows()
        doc, rows = self.rows(prices=None)
        self.assertIsNone(doc["prices_from"])
        self.assertTrue(all(r["sell"] is None for r in doc["ores"]))
        self.assertIsNotNone(with_rows["Laranite"]["sell"])
        for name, r in rows.items():
            self.assertEqual(dict(r, sell=None), dict(with_rows[name], sell=None), name)
        self.assertEqual(doc["places"], with_doc["places"])

    def test_with_no_crafting_table_every_crafts_is_null(self):
        doc, rows = self.rows(crafting=None)
        self.assertTrue(all(r["crafts"] is None for r in doc["ores"]))
        self.assertIsNotNone(self.rows()[1]["Laranite"]["crafts"])

    def test_with_no_refinery_table_every_refine_is_null(self):
        doc, rows = self.rows(refineries=None)
        self.assertIsNone(doc["refine_from"])
        self.assertTrue(all(r["refine"] is None for r in doc["ores"]))

    def test_a_figure_with_no_date_is_not_shown(self):
        """Every crowd-reported figure carries its date."""
        prices = json.loads(json.dumps(PRICES))
        for r in prices["commodities"]["Laranite"]["rows"]:
            r["date"] = None
        refin = json.loads(json.dumps(REFINERIES))
        refin["stations"]["checkmate"]["yields"]["Laranite"][0]["date"] = "soon"
        refin["stations"]["arc-l2"]["yields"]["Laranite"][0]["date"] = "2026-13-01"
        rows = self.rows(prices=prices, refineries=refin)[1]
        self.assertIsNone(rows["Laranite"]["sell"])
        self.assertIsNone(rows["Laranite"]["refine"])
        self.assertIsNotNone(rows["Gold"]["sell"])

    def test_the_sell_is_the_first_dated_price_below_one_that_cannot_be_shown(self):
        """Review T342 F3 (T353): an ore row's `sell` is the first dated entry of
        `RefData.best_prices`, the rule a Mining card's `sell` follows with no place known: a top row
        with no date, or with a date that is not a day, gives way to the dated one below it, and
        `prices_from` counts the price shown. (Before T353 the row took `best_price` and showed
        nothing.) The views' own test of the two agreeing is test_views.CatalogSellAsTheCardTest."""
        for date in (None, "soon", "2026-13-01", "Nov 20"):
            with self.subTest(date=date):
                prices = json.loads(json.dumps(PRICES))
                prices["commodities"]["Laranite"]["rows"][1]["date"] = date     # Checkmate's 35,000, the top
                ref = self.tables(prices=prices).ref()
                self.assertEqual((ref.best_price("Laranite")["place"], ref.best_price("Laranite")["date"]),
                                 ("checkmate", date))
                doc, rows = self.rows(prices=prices)
                self.assertEqual(rows["Laranite"]["sell"],
                                 {"price": "33,000", "at": "Area 18", "date": "Nov 26", "value": 33000})
                self.assertEqual(doc["prices_from"], "UEX, newest Nov 26")
                self.assertEqual(rows["Gold"]["sell"]["date"], "Nov 25", "an ore with a dated top row: as before")

    def test_first_dated_is_the_one_rule(self):
        """Review T353 N2 (T379): `catalog.first_dated` is the first entry of `best_prices` whose date
        is a day, anywhere or in a system, None when none is; the ore row's `sell` takes it (a stand-in
        for it is what the row shows). The views take the same function:
        test_views.PlaceKeyCleanedTest.test_n2_one_first_dated_for_the_card_and_the_catalog."""
        prices = json.loads(json.dumps(PRICES))
        prices["commodities"]["Laranite"]["rows"][1]["date"] = "2026-13-01"   # Checkmate's 35,000 (Pyro), the top
        ref = self.tables(prices=prices).ref()
        self.assertEqual(ref.best_prices("Laranite")[0]["place"], "checkmate")
        self.assertEqual(catalog.first_dated(ref, "Laranite")["place"], "area18")
        self.assertEqual(catalog.first_dated(ref, "Laranite", "Stanton")["place"], "area18")
        self.assertIsNone(catalog.first_dated(ref, "Laranite", "Pyro"), "Pyro's only price is not a day")
        self.assertIsNone(catalog.first_dated(ref, "No Such Good"))
        self.assertEqual(catalog.first_dated(ref, "Gold")["date"], "2026-11-25")
        fixed = {"commodity": "Laranite", "place": "checkmate", "system": "Pyro", "sell": 1234, "date": "2026-11-02"}
        with mock.patch.object(catalog, "first_dated", return_value=fixed) as spy:
            rows = {r["ore"]: r for r in catalog.build(ref, NAMES)["ores"]}
        self.assertEqual(rows["Laranite"]["sell"], {"price": "1,234", "at": "Checkmate", "date": "Nov 2", "value": 1234})
        self.assertIn(mock.call(ref, "Laranite"), spy.call_args_list)
        # Review T379 N4 (T387): the filter itself is `dated_prices`, every dated entry in best_prices'
        # order; `first_dated` is its first (a stand-in for it is what first_dated gives), and the
        # views' Cargo `best` its first three (test_views.PlaceKeyCleanedTest).
        self.assertEqual([e["place"] for e in catalog.dated_prices(ref, "Laranite")], ["area18"])
        self.assertEqual(list(catalog.dated_prices(ref, "Laranite", "Pyro")), [])
        self.assertEqual([e["place"] for e in catalog.dated_prices(self.tables().ref(), "Laranite")],
                         ["checkmate", "area18"])
        with mock.patch.object(catalog, "dated_prices", side_effect=lambda *a: iter([fixed])) as spy:
            self.assertIs(catalog.first_dated(ref, "Gold", "Pyro"), fixed)
        spy.assert_called_once_with(ref, "Gold", "Pyro")

    def test_place_text_cleans_before_it_cuts_and_names_nothing_when_nothing_is_left(self):
        """Review T353 N1 (T379): `catalog.place_text` is the first of the place's short name, its name,
        the fallback and the key that is still a text once cleaned of control and bidi characters and
        trimmed, cut to 60 characters after the cleaning; None when all clean to nothing, so no bare
        "at" is worded. The views name every price-table place with it (test_views.PlaceKeyCleanedTest)."""
        names = LocationNames(dict(NAMES.table, Odd={"name": "Proper Name", "short": "\u202e\x07", "place": "odd"}))
        for place, fallback, want in (
                ("area18", None, "Area 18"),                     # the short name
                ("odd", None, "Proper Name"),                    # a short name that cleans to nothing: the name
                ("Bad\x07 \u202ePort\x85\u2066", None, "Bad Port"),   # unknown: the key, cleaned
                ("\t" + "\u202e" * 20 + "L" * 70, None, "L" * 59 + "…"),   # cleaned, then cut
                ("", None, None), ("   ", None, None), ("\u202e\x07", None, None), ("\u2066\u2069\x85", None, None),
                ("\u202e", "Station \u202eOne", "Station One"),     # the key cleans to nothing: the fallback
                ("", "   ", None), (None, None, None), (5, None, None), (None, "Here", "Here")):
            with self.subTest(place=place, fallback=fallback):
                self.assertEqual(catalog.place_text(names, place, fallback), want)
        self.assertEqual(catalog.place_text(None, "Bad\x07Port"), "BadPort", "no names: the key, cleaned")
        self.assertIsNone(catalog.place_text(None, "\x07 "))
        # Review T379 N1 (T387): with no names, the fallback still comes before the key.
        self.assertEqual(catalog.place_text(None, "key", "Fallback"), "Fallback")

    def test_a_refinery_key_that_cleans_to_nothing_is_named_by_its_station(self):
        """Review T379 N1 (T387): the ore row's `refine.at` passes the refinery table's station name to
        `place_text` as the fallback, so a station whose key cleans to nothing is named by it, never
        left unnamed. The views' `better` does the same: test_views.PlaceKeyCleanedTest."""
        for key in ("\N{RIGHT-TO-LEFT OVERRIDE}\x07", "\N{ZERO WIDTH SPACE}\N{ZERO WIDTH NO-BREAK SPACE}", "  "):
            with self.subTest(key=key):
                refin = json.loads(json.dumps(REFINERIES))
                refin["stations"][key] = dict(refin["stations"].pop("checkmate"), name="Checkmate \x07Station")
                rows = self.rows(refineries=refin)[1]
                self.assertEqual(rows["Laranite"]["refine"],
                                 {"bonus": "+9%", "at": "Checkmate Station", "date": "Nov 17", "value": 9})

    def test_texts_are_cleaned_and_bounded(self):
        """NP-R8: a place's name at most 60 characters, found_text, cell and a place's ores 60; the
        bounds written out, not read from the module (T326 M16)."""
        ores = dict(ORES)
        for letter, share in (("A", 0.9), ("B", 0.8), ("C", 0.7)):     # three names of 40 at the ring, the commonest
            ores[letter * 40] = ("Common", ["ship"], {"Ast": _rock("ship", "asteroid", 4000, [(4, 0.6)])},
                                 [("ring", "ship", share, "Ast")])
        spots = dict(SPOTS, ring=dict(SPOTS["ring"], name="Ring‮" + "R" * 90, system="Nyx\x07"))
        doc = answer(self.tables(ores=ores_doc(ores, spots)))[0]
        for r in doc["ores"]:
            self.assertLessEqual(len(r["ore"]), 40)
            self.assertLessEqual(len(r["found_text"]), 60)
            self.assertLessEqual(len((r["crafts"] or {}).get("cell") or ""), 60)
            for k in ("refine", "sell"):
                self.assertLessEqual(len((r[k] or {}).get("at") or ""), 60)
        places = [s for p in doc["places"] for g in p["groups"] for s in g["spots"]]
        ring = next(s for s in places if s["spot"] == "ring")
        self.assertEqual(len(ring["name"]), 60)
        self.assertNotIn("‮", ring["name"])
        # The three names of 40 first: cut at 60, the count of the rest with them.
        self.assertEqual(ring["ores"], "A" * 40 + ", " + "B" * 17 + "…")
        self.assertEqual(len(ring["ores"]), 60)
        self.assertEqual([p["system"] for p in doc["places"]], ["Stanton", "Pyro", "Nyx"])

    def test_an_ore_name_over_40_is_left_out_not_cut(self):
        """The lead's ruling on T326: an ore's name is the key POST /api/picks/ores takes back, so a
        name over 40 characters (or one that cleaning would change) is left out, with its spawn rows,
        and counted with the damaged entries; one of 40 is shown as it is."""
        ores = dict(ORES)
        ores["X" * 41] = ores.pop("Iron")
        ores["Y" * 40] = ores.pop("Copper")
        ores["Bad\x07Name"] = ores.pop("Gold")
        t = self.tables(ores=ores_doc(ores))
        doc = answer(t)[0]
        names = [r["ore"] for r in doc["ores"]]
        self.assertIn("Y" * 40, names)
        self.assertFalse([n for n in names if n.startswith("X") or n.startswith("Bad")], names)
        self.assertFalse(any("…" in n for n in names))
        places = [s for p in doc["places"] for g in p["groups"] for s in g["spots"]]
        self.assertFalse([s["ores"] for s in places if s["ores"] and ("X" in s["ores"] or "Bad" in s["ores"])])
        ref = t.ref()
        self.assertEqual(ref.ore_pick("X" * 41), {"ore": "X" * 41, "pickable": False}, "nothing a page could send")
        self.assertEqual(ref.ore_spots("X" * 41), ())
        # Skipped: the two ores, and their rows (Iron's six, Gold's one).
        self.assertEqual(ref.ore_index_skipped(), 2 + 6 + 1)
        self.assertEqual(self.tables().ref().ore_index_skipped(), 0, "a sound table skips nothing")

    def test_a_figure_that_is_not_a_finite_number_is_not_shown(self):
        """json reads NaN and Infinity from a file: such a price or bonus never becomes a worded figure."""
        prices = json.loads(json.dumps(PRICES))
        for r in prices["commodities"]["Laranite"]["rows"]:
            r["sell"] = float("nan") if r["sell"] else None
        prices["commodities"]["Gold"]["rows"] = [dict(r, sell=float("inf")) for r in prices["commodities"]["Gold"]["rows"]]
        refin = json.loads(json.dumps(REFINERIES))
        refin["stations"]["checkmate"]["yields"]["Laranite"][0]["bonus"] = float("nan")
        refin["stations"]["arc-l2"]["yields"]["Laranite"][0]["bonus"] = float("inf")
        rows = self.rows(prices=prices, refineries=refin)[1]
        self.assertEqual((rows["Laranite"]["sell"], rows["Gold"]["sell"], rows["Laranite"]["refine"]), (None, None, None))
        self.assertIsNone(self.tables(prices=prices).ref().best_price("Gold"))

    def test_a_large_figure_is_worded(self):
        prices = json.loads(json.dumps(PRICES))
        prices["commodities"]["Gold"]["rows"][0]["sell"] = 1234567.4
        sell = self.rows(prices=prices)[1]["Gold"]["sell"]
        self.assertEqual((sell["price"], sell["value"], sell["at"]), ("1,234,567", 1234567.4, "ARC-L2"))


class Places(TablesCase):
    def test_by_system_then_body_the_planet_or_moon_first(self):
        doc = self.rows()[0]
        self.assertEqual([p["system"] for p in doc["places"]], ["Stanton", "Pyro", "Nyx"])
        stanton = doc["places"][0]["groups"]
        self.assertEqual([g["body"] for g in stanton], ["ArcCorp", "Lyria", None])
        self.assertEqual([s["spot"] for s in stanton[1]["spots"]], ["lyria", "lyr-field"])
        self.assertEqual(stanton[2]["spots"], [{"spot": "stanton-bases", "name": "Asteroid mining bases in Stanton (51)",
                                                "kind": "asteroid bases", "ores": "Iron, Copper, Quartz"}])
        self.assertEqual(stanton[0]["spots"][0]["ores"], "Iron, Copper, Laranite +1", "Iron 0.5 before Copper 0.4")
        bloom = doc["places"][1]["groups"][0]["spots"][0]
        self.assertEqual(bloom["ores"], "Quartz, Laranite, Gold +2", "Laranite's larger share at Bloom; ship ores only")
        self.assertEqual(sum(len(g["spots"]) for p in doc["places"] for g in p["groups"]), len(SPOTS))

    def test_belts_are_in_the_null_group(self):
        """Round 5b (ruling 3): a spot whose `body` is the name of a belt (the belt itself, a station in
        it) is in the group with no body."""
        nyx = self.rows()[0]["places"][2]
        self.assertEqual(nyx["system"], "Nyx")
        self.assertEqual([(g["body"], [s["spot"] for s in g["spots"]]) for g in nyx["groups"]],
                         [(None, ["ring", "ring-station"])])

    def test_a_spot_with_no_ship_ore_names_its_other_ores_with_their_mode(self):
        """T661: the QV Breaker Stations (T655's slot presets) hold only Sadaryx, mined by hand, and their
        chooser line would be blank. A spot with no ship ore names its other ores by the ship rule (the
        largest share first, ties by name, three and a count), each with its mode word; a spot with a ship
        ore still names ship ores only, and a spot with no ore at all stays null."""
        ores = dict(ORES)
        ores["Sadaryx"] = (None, ["hand"], {"FPS_Sad": _rock("hand", None, 3000)}, [("breaker", "hand", 0.5, "FPS_Sad")])
        ores["Beradom"] = ORES["Beradom"][:3] + (ORES["Beradom"][3] + [("breaker", "vehicle", 0.3, "GV_Ber")],)
        ores["Hadanite"] = ORES["Hadanite"][:3] + (ORES["Hadanite"][3] + [("breaker", "hand", 0.3, "FPS_Had")],)
        ores["Jaclium"] = ORES["Jaclium"][:3] + ([("breaker", "hand", 0.1, "FPS_Jac")],)
        spots = dict(SPOTS, breaker={"name": "QV Breaker Station", "kind": "station", "body": "Glaciem Ring",
                                     "system": "Nyx"})
        doc = answer(self.tables(ores=ores_doc(ores, spots)))[0]
        by_spot = {s["spot"]: s for p in doc["places"] for g in p["groups"] for s in g["spots"]}
        self.assertEqual(by_spot["breaker"]["ores"], "Sadaryx (Hand), Beradom (ROC), Hadanite (Hand) +1",
                         "Sadaryx 0.5 first; Beradom and Hadanite tie at 0.3, by name; Jaclium counted")
        self.assertEqual(by_spot["lyria"]["ores"], "Copper, Iron, Laranite",
                         "Copper and Iron tie at 0.348, by name; Beradom 0.48 and Hadanite at Lyria left out: ship only")
        self.assertIsNone(by_spot["ring-station"]["ores"], "no ore at all")
        one = dict(ores, Beradom=ORES["Beradom"], Hadanite=ORES["Hadanite"], Jaclium=ORES["Jaclium"])
        doc = answer(self.tables(ores=ores_doc(one, spots)))[0]
        by_spot = {s["spot"]: s for p in doc["places"] for g in p["groups"] for s in g["spots"]}
        self.assertEqual(by_spot["breaker"]["ores"], "Sadaryx (Hand)", "the real stations' line")

    def test_a_spot_key_a_page_could_not_send_back_is_left_out(self):
        """A spot's key goes back to POST /api/picks/place as it is: one with a control character, over
        60 characters or with a space at an end is in no place list, no `at` and no `spot_keys` (T326
        M35), and is counted."""
        spots = dict(SPOTS)
        bad = ("lyr\x07field", "k" * 61, " bloom2")
        for k in bad:
            spots[k] = dict(SPOTS["lyr-field"], name="Bad " + str(len(k)))
        doc = ores_doc(spots=spots)
        for k in bad:
            doc["spots"][k]["rocks"] = {"ship": [{"ore": "Gold", "rock": "Ast_Gold", "share": 0.9, "mix": "M",
                                                  "cluster": "P"}]}
        t = self.tables(ores=doc)
        out = answer(t)[0]
        rows = {r["ore"]: r for r in out["ores"]}
        listed = [s["spot"] for p in out["places"] for g in p["groups"] for s in g["spots"]]
        self.assertEqual(sorted(listed), sorted(SPOTS))
        self.assertEqual(list(rows["Gold"]["at"]), ["bloom"])
        self.assertEqual(t.ref().spot_keys(), tuple(SPOTS))
        self.assertEqual(t.ref().ore_index_skipped(), 3)
        self.assertEqual(t.ref().spot_mix("k" * 61), ())


def planets_doc():
    """An invented ores.json of stage PG: each spot's `planet`, each system's planets in orbit order.
    Stanton lists Hurston, ArcCorp and microTech (no spot); Abc and Crusader are named by spots and
    not listed. ArcCorp's moons in orbit order are Wala, then Lyria (not A to Z)."""
    planet = {"lyria": "ArcCorp", "lyr-field": "ArcCorp", "arc-l1-field": "ArcCorp", "bloom": "Bloom",
              "stanton-bases": None, "ring": None, "ring-station": None}
    spots = {k: dict(v, planet=planet[k]) for k, v in SPOTS.items()}
    spots.update({
        "arccorp": {"name": "ArcCorp", "kind": "planet", "body": "ArcCorp", "planet": "ArcCorp", "system": "Stanton"},
        "wala": {"name": "Wala", "kind": "moon", "body": "Wala", "planet": "ArcCorp", "system": "Stanton"},
        "a-field": {"name": "A field", "kind": "field", "body": "ArcCorp", "planet": "ArcCorp", "system": "Stanton"},
        "ita": {"name": "Ita", "kind": "moon", "body": "Ita", "planet": "Hurston", "system": "Stanton"},
        "hurston": {"name": "Hurston", "kind": "planet", "body": "Hurston", "planet": "Hurston", "system": "Stanton"},
        "cru-l1-field": {"name": "CRU L1", "kind": "field", "body": "Crusader", "planet": "Crusader",
                         "system": "Stanton"},
        "abc-field": {"name": "Abc field", "kind": "field", "body": "Abc", "planet": "Abc", "system": "Stanton"}})
    doc = ores_doc(spots=spots)
    doc["systems"] = {"Stanton": {"planets": ["Hurston", "ArcCorp", "microTech"],
                                  "moons": {"ArcCorp": ["Wala", "Lyria"], "Hurston": ["Ita"]}},
                      "Pyro": {"planets": ["Pyro I", "Bloom"]}, "Nyx": {"planets": []}}
    return doc


def groups_of(doc):
    return {p["system"]: [(g["body"], [s["spot"] for s in g["spots"]]) for g in p["groups"]] for p in doc["places"]}


class PlanetGroups(TablesCase):
    """Stage PG (plan §4.4, "The places' groups"; NP-R53) on invented tables."""

    def test_a_planet_with_its_moons_in_orbit_order_the_null_group_last(self):
        doc = answer(self.tables(ores=planets_doc()))[0]
        self.assertEqual([p["system"] for p in doc["places"]], ["Stanton", "Pyro", "Nyx"])
        self.assertEqual(groups_of(doc), {
            "Stanton": [("Hurston", ["hurston", "ita"]),
                        ("ArcCorp", ["arccorp", "wala", "lyria", "a-field", "arc-l1-field", "lyr-field"]),
                        ("Abc", ["abc-field"]), ("Crusader", ["cru-l1-field"]),
                        (None, ["stanton-bases"])],
            "Pyro": [("Bloom", ["bloom"])],
            "Nyx": [(None, ["ring", "ring-station"])]})
        # the shape of a place does not change
        self.assertEqual(doc["places"][0]["groups"][1]["spots"][2],
                         {"spot": "lyria", "name": "Lyria", "kind": "moon", "ores": "Copper, Iron, Laranite"})

    def test_the_orbit_order_is_the_table_s_not_a_to_z(self):
        t = planets_doc()
        t["systems"]["Stanton"]["planets"] = ["arccorp", "Crusader", "HURSTON"]    # matched as norm() matches names
        doc = answer(self.tables(ores=t))[0]
        self.assertEqual([g[0] for g in groups_of(doc)["Stanton"]], ["ArcCorp", "Crusader", "Hurston", "Abc", None])

    def test_a_moon_the_list_lacks_comes_after_the_listed_ones_a_to_z(self):
        t = planets_doc()
        t["systems"]["Stanton"]["moons"]["ArcCorp"] = ["lyria"]       # matched as norm() matches names
        t["spots"]["io"] = {"name": "Io", "kind": "moon", "body": "Io", "planet": "ArcCorp", "system": "Stanton",
                            "rocks": {}}
        doc = answer(self.tables(ores=t))[0]
        self.assertEqual(groups_of(doc)["Stanton"][1][1][:4], ["arccorp", "lyria", "io", "wala"])

    def test_planets_on_the_spots_and_no_systems_a_to_z(self):
        t = planets_doc()
        del t["systems"]
        doc = answer(self.tables(ores=t))[0]
        self.assertEqual([g[0] for g in groups_of(doc)["Stanton"]], ["Abc", "ArcCorp", "Crusader", "Hurston", None])
        self.assertEqual(groups_of(doc)["Stanton"][1][1][:3], ["arccorp", "lyria", "wala"])

    def test_systems_and_no_planet_on_any_spot_one_null_group(self):
        t = planets_doc()
        for s in t["spots"].values():
            del s["planet"]
        doc = answer(self.tables(ores=t))[0]
        self.assertEqual([[g[0] for g in groups] for groups in groups_of(doc).values()], [[None], [None], [None]])

    def test_an_ore_table_from_before_stage_pg_groups_by_body(self):
        """No `planet` on any spot and no `systems`: P2-fix's groups (each moon its own, A to Z, belts and
        the bases null, last)."""
        t = planets_doc()
        del t["systems"]
        for s in t["spots"].values():
            del s["planet"]
        doc = answer(self.tables(ores=t))[0]
        self.assertEqual(groups_of(doc)["Stanton"], [
            ("Abc", ["abc-field"]), ("ArcCorp", ["arccorp", "a-field", "arc-l1-field"]), ("Crusader", ["cru-l1-field"]),
            ("Hurston", ["hurston"]), ("Ita", ["ita"]), ("Lyria", ["lyria", "lyr-field"]), ("Wala", ["wala"]),
            (None, ["stanton-bases"])])
        self.assertEqual(groups_of(doc)["Nyx"], [(None, ["ring", "ring-station"])])

    def test_the_two_lookups(self):
        t = planets_doc()
        t["systems"]["Odd"] = {"planets": ["A", 5, None, "", "a", "x" * 201, "B"], "moons": ["A"]}
        t["systems"]["Stanton"]["moons"]["Hurston"] = ["Ita", 5, "ita", ""]
        t["systems"]["Flat"] = {"planets": "A, B"}
        t["systems"]["Bare"] = ["A"]
        t["spots"]["ita"]["planet"] = 7
        t["spots"]["hurston"]["planet"] = ""
        ref = self.tables(ores=t).ref()
        self.assertEqual(ref.system_planets("Stanton"), ("Hurston", "ArcCorp", "microTech"))
        self.assertEqual(ref.system_planets("stanton"), ("Hurston", "ArcCorp", "microTech"))
        self.assertEqual(ref.system_planets("Nyx"), ())
        self.assertEqual(ref.system_planets("Odd"), ("A", "B"), "not a text, empty, too long, the same name twice")
        for bad in ("Flat", "Bare", "Nowhere", "", None, 5, "x" * 201, ["Stanton"]):
            self.assertEqual(ref.system_planets(bad), (), repr(bad))
        self.assertEqual(ref.planet_moons("Stanton", "Hurston"), ("Ita",), "not a text, the same name twice, empty")
        self.assertEqual(ref.spot_info("lyria")["planet"], "ArcCorp")
        self.assertIsNone(ref.spot_info("stanton-bases")["planet"])
        self.assertIsNone(ref.spot_info("ita")["planet"], "not a text")
        self.assertIsNone(ref.spot_info("hurston")["planet"], "empty")
        self.assertTrue(ref.ore_table_has("systems"))
        self.assertEqual(ref.planet_moons("Stanton", "ArcCorp"), ("Wala", "Lyria"))
        self.assertEqual(ref.planet_moons("stanton", "ARCCORP"), ("Wala", "Lyria"))
        for bad in (("Stanton", "microTech"), ("Pyro", "Bloom"), ("Nowhere", "ArcCorp"), ("Stanton", None),
                    (None, "ArcCorp"), ("Stanton", 5), ("Stanton", "x" * 201), ("Odd", "A")):
            self.assertEqual(ref.planet_moons(*bad), (), repr(bad))

    def test_systems_not_an_object(self):
        for value in ([], "Stanton", None, 5):
            t = planets_doc()
            t["systems"] = value
            ref = self.tables(ores=t).ref()
            self.assertEqual(ref.system_planets("Stanton"), (), repr(value))
            self.assertFalse(ref.ore_table_has("systems"))
            doc = answer(self.tables(ores=t))[0]
            self.assertEqual([g[0] for g in groups_of(doc)["Stanton"]], ["Abc", "ArcCorp", "Crusader", "Hurston", None],
                             "the spots' planets still group, A to Z")
        self.assertEqual(self.tables().ref().system_planets("Stanton"), (), "an ore table with no systems")


# ---------------------------------------------------------------------------- rev, and the tables that fail

class RevAndFailures(TablesCase):
    def test_rev_is_a_short_hash_of_the_bytes(self):
        doc, data, rev = answer(self.tables())
        self.assertEqual(doc["rev"], rev)
        blank = json.dumps(dict(doc, rev=""), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertEqual(rev, hashlib.sha256(blank).hexdigest()[:12])
        self.assertEqual(answer(self.tables())[2], rev, "the same tables: the same rev")
        self.assertNotEqual(answer(self.tables(prices=None))[2], rev)

    def test_no_ore_table(self):
        """Round 5b: the catalog reads the ore table through RefData, so a missing one is TableError."""
        with self.assertRaises(catalog.TableError):
            catalog.make(self.tables(ores=False).ref(), NAMES)

    def test_a_damaged_ore_table(self):
        with self.assertRaises(catalog.TableError):
            catalog.make(self.tables(raw_ores=b'{"ores": {"Iron": ').ref(), NAMES)
        with self.assertRaises(catalog.TableError):
            catalog.make(self.tables(raw_ores=b"[" * 100000 + b"]" * 100000).ref(), NAMES)

    def test_the_catalog_opens_no_file(self):
        """NP-R51: building the catalog and then asking `RefData.mining` reads ores.json once; the
        module has no reader of its own."""
        self.assertFalse(hasattr(catalog, "load"))
        t = self.tables()
        ref = t.ref()
        reads, real = [], refdata._load

        def spy(path, hook=None):
            reads.append(Path(path).name)
            return real(path, hook)
        with mock.patch.object(refdata, "_load", spy):
            catalog.make(ref, NAMES)
            self.assertEqual(ref.mining(["Laranite"], "bloom")["ores"][0]["share"], 0.2)
        self.assertEqual(reads.count("ores.json"), 1, reads)

    def test_ores_or_spots_not_an_object_that_holds_something(self):
        for bad in ({"ores": {}, "spots": SPOTS}, {"ores": ores_doc()["ores"], "spots": []},
                    {"ores": ores_doc()["ores"], "spots": 7}, {"ores": None, "spots": SPOTS}, []):
            t = self.tables(raw_ores=json.dumps(bad).encode())
            with self.assertRaises(catalog.TableError, msg=repr(bad)[:60]):
                catalog.make(t.ref(), NAMES)
            self.assertFalse(t.ref().ore_table_has("ores", "spots"))


# ---------------------------------------------------------------------------- the two lookups

class Lookups(TablesCase):
    def test_best_price_anywhere_and_in_a_system(self):
        ref = self.tables().ref()
        self.assertEqual(ref.best_price("Laranite"), {"commodity": "Laranite", "place": "checkmate", "system": "Pyro",
                                                      "sell": 35000, "date": "2026-11-20"})
        self.assertEqual(ref.best_price("laranite", "stanton")["place"], "area18")
        self.assertEqual(ref.best_price("Gold")["place"], "arc-l2", "a tie on price and date: the place A to Z")
        self.assertIsNone(ref.best_price("Laranite", "Nyx"))
        self.assertIsNone(ref.best_price("Laranite", "!!"), "not a system name: matches none")
        self.assertIsNone(ref.best_price("Unobtainium"))
        self.assertEqual(ref.best_price("Pressurized Ice")["sell"], 900)

    def test_best_price_with_no_table(self):
        self.assertIsNone(self.tables(prices=None).ref().best_price("Laranite"))

    def test_best_price_a_tie_on_price_takes_the_newer_row(self):
        """The documented rule (T326 R02): on equal prices the newer row, before the place A to Z."""
        p = self.tables().ref().best_price("Copper")
        self.assertEqual((p["place"], p["date"]), ("checkmate", "2026-11-24"))

    def test_best_price_a_price_of_0_is_no_price(self):
        """T326 R03: `sell` must be above 0; a row that pays 0 is not a best price."""
        ref = self.tables().ref()
        self.assertIsNone(ref.best_price("Quartz"))
        self.assertIsNone(self.rows()[1]["Quartz"]["sell"])

    def test_best_refinery_in_a_system(self):
        ref = self.tables().ref()
        self.assertEqual(ref.best_refinery("Laranite")[:3], ("checkmate", "Checkmate", 9))
        self.assertEqual(ref.best_refinery("Laranite", system="Stanton")[:3], ("arc-l2", "ARC-L2 Lively Pathway Station", 7))
        self.assertIsNone(ref.best_refinery("Iron", system="Stanton"))
        self.assertIsNone(ref.best_refinery("Laranite", system="#"))
        self.assertEqual(ref.best_refinery("Laranite", places={"arc-l2"}, system="Stanton")[0], "arc-l2")


# ---------------------------------------------------------------------------- the one index (round 5b)

class PriceLookups(TablesCase):
    """Stage P3's fix round (plan T277 round 5c): `best_prices`, `pays_most` and `price()`'s
    `sell_date` and `buy_date` (NP-R55, NP-R56), the one reader of the price table."""

    SYSTEMS = (None, "Stanton", "stanton", "Pyro", "Nyx", "!!", "")

    def check_first_entries(self, ref):
        names = list(ref._price_table())
        for name in names + ["Unobtainium", "laranite"]:
            for system in self.SYSTEMS:
                found = ref.best_prices(name, system)
                self.assertIsInstance(found, tuple)
                self.assertEqual(ref.best_price(name, system), found[0] if found else None, (name, system))
                places = [e["place"] for e in found]
                self.assertEqual(len(places), len(set(places)), "one entry per place")
        return names

    def test_best_price_is_the_first_entry_on_an_invented_table(self):
        self.check_first_entries(self.tables().ref())

    def test_best_price_is_the_first_entry_on_the_real_table(self):
        ref = RefData()
        if not ref.prices_available():
            self.skipTest("no dashboard/data/reference/prices.json in this checkout")
        self.assertGreater(len(self.check_first_entries(ref)), 50)

    def test_best_prices_order_and_entries(self):
        ref = self.tables().ref()
        self.assertEqual(ref.best_prices("Laranite"), (
            {"commodity": "Laranite", "place": "checkmate", "system": "Pyro", "sell": 35000, "date": "2026-11-20"},
            {"commodity": "Laranite", "place": "area18", "system": "Stanton", "sell": 33000, "date": "2026-11-26"}))
        self.assertEqual([e["place"] for e in ref.best_prices("Gold")], ["arc-l2", "area18"], "a tie: A to Z")
        self.assertEqual([e["place"] for e in ref.best_prices("Copper")], ["checkmate", "area18"], "a tie: the newer")
        self.assertEqual(ref.best_prices("Quartz"), (), "a price of 0 pays nothing")
        self.assertEqual(ref.best_prices("Laranite", "Nyx"), ())
        self.assertEqual(ref.best_prices("Laranite", ""), ())
        self.assertEqual(self.tables(prices=None).ref().best_prices("Laranite"), ())

    def test_a_place_with_several_rows_gives_its_best_and_an_undated_row_counts(self):
        prices = copy.deepcopy(PRICES)
        prices["commodities"]["Tin"] = {"rows": [
            {"terminal": 1, "place": "area18", "buy": None, "sell": 70, "date": "2026-11-26"},
            {"terminal": 1, "place": "area18", "buy": None, "sell": 80, "date": "2026-11-01"},
            {"terminal": 1, "place": "area18", "buy": None, "sell": 80, "date": "2026-11-03"},
            {"terminal": 2, "place": "checkmate", "buy": None, "sell": 75, "date": None}]}
        ref = self.tables(prices=prices).ref()
        self.assertEqual([(e["place"], e["sell"], e["date"]) for e in ref.best_prices("Tin")],
                         [("area18", 80, "2026-11-03"), ("checkmate", 75, None)])
        self.assertEqual(ref.pays_most("checkmate")[-1], {"commodity": "Tin", "sell": 75, "date": None})

    def test_pays_most(self):
        ref = self.tables().ref()
        self.assertEqual(ref.pays_most("area18"), (
            {"commodity": "Laranite", "sell": 33000, "date": "2026-11-26"},
            {"commodity": "Gold", "sell": 6000, "date": "2026-11-25"},
            {"commodity": "Pressurized Ice", "sell": 900, "date": "2026-11-21"},
            {"commodity": "Copper", "sell": 500, "date": "2026-11-20"}))
        self.assertEqual([e["commodity"] for e in ref.pays_most("arc-l2")], ["Gold"], "a buy-only row pays nothing")
        for place in (None, "", "nowhere", 7):
            self.assertEqual(ref.pays_most(place), ())
        self.assertEqual(self.tables(prices=None).ref().pays_most("area18"), ())

    def test_pays_most_a_tie_by_name(self):
        prices = copy.deepcopy(PRICES)
        for name in ("Zinc", "aluminum", "Beryl"):
            prices["commodities"][name] = {"rows": [{"terminal": 1, "place": "area18", "buy": None, "sell": 6000,
                                                     "date": "2026-11-25"}]}
        got = [e["commodity"] for e in self.tables(prices=prices).ref().pays_most("area18")]
        self.assertEqual(got[1:5], ["aluminum", "Beryl", "Gold", "Zinc"])

    def test_np_r56_price_dates_its_figures_by_their_own_rows(self):
        prices = copy.deepcopy(PRICES)
        prices["commodities"]["Tin"] = {"rows": [
            {"terminal": 1, "place": "area18", "buy": None, "sell": 80, "date": "2026-10-24"},
            {"terminal": 1, "place": "area18", "buy": 60, "sell": None, "date": "2026-11-26"},
            {"terminal": 2, "place": "checkmate", "buy": None, "sell": 90, "date": "2026-11-01"},
            {"terminal": 2, "place": "checkmate", "buy": None, "sell": 90, "date": "2026-11-05"}]}
        ref = self.tables(prices=prices).ref()
        p = ref.price("Tin", "area18")
        self.assertEqual((p["sell"], p["buy"], p["date"], p["sell_date"], p["buy_date"]),
                         (80, 60, "2026-11-26", "2026-10-24", "2026-11-26"))
        p = ref.price("Tin", "checkmate")
        self.assertEqual((p["sell_date"], p["buy"], p["buy_date"]), ("2026-11-05", None, None))
        p = ref.price("Laranite", "arc-l2")
        self.assertEqual((p["sell"], p["sell_date"], p["buy_date"]), (None, None, "2026-11-27"))

    def test_a_damaged_table_raises_nothing(self):
        bad_rows = [["R", "area18", None, 5, "2026-11-26"], True, "text", 10 ** 400, float("nan"),
                    {"terminal": 1, "place": "area18", "buy": None, "sell": float("nan"), "date": "2026-11-26"},
                    {"terminal": 1, "place": "area18", "buy": None, "sell": "9000", "date": "2026-11-26"},
                    {"terminal": 1, "place": 7, "buy": None, "sell": 9000, "date": "2026-11-26"},
                    {"terminal": 1, "place": "area18", "buy": None, "sell": True, "date": 20261126},
                    {"terminal": 1, "place": "area18", "buy": None, "sell": 40, "date": "2026-11-26"}]
        for rows in (bad_rows, [], True, "text", 10 ** 400, float("nan"), {"a": 1}, None):
            with self.subTest(rows=repr(rows)[:40]):
                prices = copy.deepcopy(PRICES)
                prices["commodities"]["Tin"] = {"rows": rows}
                ref = self.tables(prices=prices).ref()
                good = [("area18", 40)] if rows is bad_rows else []
                self.assertEqual([(e["place"], e["sell"]) for e in ref.best_prices("Tin")], good)
                self.assertEqual([e["commodity"] for e in ref.pays_most("area18") if e["commodity"] == "Tin"],
                                 ["Tin"] if good else [])
                ref.price("Tin", "area18")
                self.assertEqual(ref.best_price("Laranite")["place"], "checkmate", "the other goods stand")


def _row(ore, rock, share, mix="M"):
    return {"ore": ore, "rock": rock, "share": share, "mix": mix, "cluster": "P"}


def damaged_doc():
    """The invented table with the three damages NP-R51 names: a row with a share of 1.5, a spot whose
    key has a control character, an ore listed only under an unknown mode key."""
    doc = ores_doc()
    doc["spots"]["bloom"]["rocks"]["ship"].append(_row("Gold", "Ast_Gold", 1.5))           # Gold keeps its 0.18
    doc["spots"]["lyria"]["rocks"]["hand"].append(_row("Jaclium", "FPS_Jac", 1.5))         # its only row
    doc["spots"]["bad\x01key"] = dict(SPOTS["bloom"], name="Bad key", rocks={"ship": [_row("Carinite", "GV_Car", 0.5)]})
    doc["ores"]["Odd"] = {"tier": "Rare", "refined": "Odd", "rocks": {"Ast_Odd": _rock("ship", "asteroid", 5000, [(2, 1)])},
                          "found": [{"spot": "lyria", "name": "Lyria", "mode": "drone", "share": 0.3, "rock": "Ast_Odd"}]}
    doc["spots"]["lyria"]["rocks"]["drone"] = [_row("Odd", "Ast_Odd", 0.3)]
    return doc


def check_one_index(case, ref):
    """NP-R51 on any table: for every row `pickable` is true exactly when `at` holds a spot, equals
    `ore_pick`'s, and `found_text` is "no spawn record" exactly on the others; `at` is `ore_spots`."""
    doc = json.loads(catalog.make(ref, NAMES)[0].decode("utf-8"))
    for r in doc["ores"]:
        case.assertEqual(r["pickable"], bool(r["at"]), r["ore"])
        case.assertEqual(r["pickable"], ref.ore_pick(r["ore"])["pickable"], r["ore"])
        case.assertEqual(r["found_text"] == "no spawn record", not r["pickable"], r["ore"])
        case.assertEqual(r["at"], {s: {"share": sh, "text": catalog.share_text(sh)} for s, sh, _m, _r in ref.ore_spots(r["ore"])})
    return {r["ore"]: r for r in doc["ores"]}


class OneIndex(TablesCase):
    def test_pickable_and_at_from_one_index_on_a_damaged_table(self):
        t = self.tables(ores=damaged_doc())
        rows = check_one_index(self, t.ref())
        self.assertEqual(rows["Gold"]["at"], {"bloom": {"share": 0.18, "text": "18%"}}, "the share of 1.5 left out")
        for name in ("Jaclium", "Carinite", "Odd"):
            self.assertEqual((rows[name]["pickable"], rows[name]["found_text"]), (False, "no spawn record"), name)
        self.assertEqual(t.ref().ore_index_skipped(), 3, "two rows of 1.5 and the spot; the unknown mode is ignored")
        check_one_index(self, self.tables().ref())

    def test_an_ore_listed_twice_at_one_spot_has_its_larger_share_everywhere(self):
        """NP-R52: a spot with two rock mixes, one ore larger in the first, one larger in the second."""
        doc = ores_doc()
        doc["ores"]["Titanium"] = {"tier": "Uncommon", "refined": "Titanium", "found": [],
                                   "rocks": {"Ast_Ti": _rock("ship", "asteroid", 3500, [(2, 1)]),
                                             "Surf_Ti": _rock("ship", "surface", 3500, [(2, 1)])}}
        doc["spots"]["bloom"]["rocks"]["ship"] += [_row("Titanium", "Ast_Ti", 0.142, "Belt"),
                                                   _row("Copper", "Ast_Cu", 0.205, "Belt"),
                                                   _row("Titanium", "Surf_Ti", 0.285, "Surface"),
                                                   _row("Copper", "Ast_Cu", 0.203, "Surface")]
        t = self.tables(ores=doc)
        ref = t.ref()
        self.assertEqual([e for e in ref.ore_spots("Titanium")], [("bloom", 0.285, "ship", "Surf_Ti")])
        self.assertEqual([e for e in ref.ore_spots("Copper") if e[0] == "bloom"], [("bloom", 0.205, "ship", "Ast_Cu")])
        mix = ref.spot_mix("bloom")
        self.assertEqual([e[:2] for e in mix if e[0] in ("Titanium", "Copper")], [("Titanium", 0.285), ("Copper", 0.205)])
        self.assertEqual(len(mix), len({e[0] for e in mix}), "one entry per ore")
        rows = {r["ore"]: r for r in answer(t)[0]["ores"]}
        self.assertEqual(rows["Titanium"]["at"], {"bloom": {"share": 0.285, "text": "28%"}})
        self.assertEqual(rows["Copper"]["at"]["bloom"]["share"], 0.205)
        m = {o["ore"]: o for o in ref.mining(["Titanium", "Copper"], "bloom")["ores"]}
        self.assertEqual((m["Titanium"]["share"], m["Copper"]["share"]), (0.285, 0.205))

    def test_on_equal_shares_the_mode_order_then_the_earlier_row(self):
        doc = ores_doc()
        doc["spots"]["ring"]["rocks"] = {"hand": [_row("Gold", "FPS_X", 0.5)],
                                         "ship": [_row("Gold", "Ast_Gold", 0.5), _row("Gold", "Ast_Other", 0.5)]}
        ref = self.tables(ores=doc).ref()
        self.assertEqual([e for e in ref.ore_spots("Gold") if e[0] == "ring"], [("ring", 0.5, "ship", "Ast_Gold")])

    def test_the_lookups(self):
        ref = self.tables().ref()
        self.assertEqual(ref.ore_names(), tuple(ORES))
        self.assertEqual(ref.spot_keys(), tuple(SPOTS), "with or without rows, in the table's order")
        self.assertEqual(ref.ore_spots("laranite"), (("lyria", 0.285, "ship", "Surf_Lar"), ("arc-l1-field", 0.1, "ship", "Ast_Lar"),
                                                     ("bloom", 0.2, "ship", "Ast_Lar")), "the table's spot order")
        self.assertEqual(ref.ore_spots("Jaclium"), ())
        self.assertEqual(ref.ore_spots("Unobtainium"), ())
        self.assertEqual(ref.ore_spots(["Iron"]), ())
        self.assertEqual([e[:3] for e in ref.spot_mix("Ring")], [("Copper", 0.5, "ship"), ("Iron", 0.5, "ship"), ("Ice", 0.01, "ship")],
                         "the largest first, ties by name; the spot matched as spot_info matches it")
        self.assertEqual(ref.spot_mix("ring-station"), ())
        self.assertEqual(ref.spot_mix("nowhere"), ())
        self.assertEqual(ref.ore_reading("laranite"), {"ore": "Laranite", "mode": "ship", "tier": "Uncommon",
                                                       "refined": "Laranite", "signature": 3825, "top": (11475, 3)})
        self.assertEqual(ref.ore_reading("Hadanite"), {"ore": "Hadanite", "mode": "hand", "tier": None,
                                                       "refined": "Hadanite", "signature": 3000, "top": None})
        self.assertEqual(ref.ore_reading("Beradom")["mode"], "vehicle")
        self.assertEqual(ref.ore_reading("Jaclium"), {"ore": "Jaclium", "mode": None, "tier": None, "refined": "Jaclium",
                                                      "signature": None, "top": None})
        self.assertIsNone(ref.ore_reading("Unobtainium"))
        none = self.tables(raw_ores=json.dumps({"ores": ores_doc()["ores"], "spots": {}}).encode()).ref()
        self.assertEqual((none.ore_names(), none.spot_keys(), none.ore_spots("Laranite"), none.ore_reading("Laranite")),
                         ((), (), (), None), "a table that judges nothing")

    def test_a_deposit_reading_is_the_signature_most_rows_name(self):
        """A hand or ROC ore: the signature most of its spawn rows name, the smallest on a tie, else any
        rock of that mode's."""
        doc = ores_doc()
        doc["ores"]["Hadanite"]["rocks"] = {"A": _rock("hand", None, 3500), "B": _rock("hand", None, 3000),
                                            "C": _rock("hand", None, 3000), "D": _rock("hand", None, 2000)}
        for spot, rock in (("lyria", "A"), ("bloom", "B"), ("ring", "C")):
            doc["spots"][spot]["rocks"]["hand"] = [_row("Hadanite", rock, 0.2)]
        self.assertEqual(self.tables(ores=doc).ref().ore_reading("Hadanite")["signature"], 3000, "two rows name 3,000")
        doc["spots"]["ring"]["rocks"]["hand"] = [_row("Hadanite", "D", 0.2)]
        self.assertEqual(self.tables(ores=doc).ref().ore_reading("Hadanite")["signature"], 2000, "a tie: the smallest")
        for spot in ("lyria", "bloom", "ring"):
            doc["spots"][spot]["rocks"]["hand"] = [_row("Hadanite", "nowhere", 0.2)]
        self.assertEqual(self.tables(ores=doc).ref().ore_reading("Hadanite")["signature"], 3500, "any hand rock's")


class DamagedEntries(TablesCase):
    """T326 F1: a damaged entry of the ore table is left out; the catalog is still built."""

    def build(self, damage):
        doc = ores_doc()
        damage(doc)
        t = self.tables(ores=doc)
        out = json.loads(catalog.make(t.ref(), NAMES)[0].decode("utf-8"))
        return {r["ore"]: r for r in out["ores"]}, out, t.ref()

    def test_a_row_whose_rock_is_not_a_text_is_left_out(self):
        rows, _out, ref = self.build(lambda d: d["spots"]["lyria"]["rocks"]["hand"][0].__setitem__("rock", ["FPS_Had"]))
        self.assertEqual((rows["Hadanite"]["pickable"], rows["Hadanite"]["at"]), (False, {}), "its only row")
        self.assertEqual(ref.ore_index_skipped(), 1)
        rows = self.build(lambda d: d["spots"]["bloom"]["rocks"]["ship"][0].__setitem__("rock", {"x": 1}))[0]
        self.assertEqual(list(rows["Laranite"]["at"]), ["lyria", "arc-l1-field", "bloom"], "its smaller row at Bloom stands")
        self.assertEqual(rows["Laranite"]["at"]["bloom"]["share"], 0.05)

    def test_a_reading_too_large_to_word_is_no_reading(self):
        """A signature or scan of 10**400 (json reads it as an int; `number()` goes through a float)."""
        def huge_signature(d):
            for r in d["ores"]["Laranite"]["rocks"].values():
                r["signature"] = 10 ** 400
            d["ores"]["Hadanite"]["rocks"]["FPS_Had"]["signature"] = 10 ** 400
        rows = self.build(huge_signature)[0]
        self.assertEqual((rows["Laranite"]["rock"], rows["Laranite"]["top"]), (None, "11,475"), "its clusters still read")
        self.assertIsNone(rows["Hadanite"]["rock"])

        def huge_scan(d):
            sizes = d["ores"]["Gold"]["rocks"]["Ast_Gold"]["clusters"][0]["sizes"]
            sizes[0]["scan"] = sizes[1]["scan"] = 10 ** 400                  # the two likeliest
        gold = self.build(huge_scan)[0]["Gold"]
        self.assertEqual((gold["rock"], gold["top"], gold["top_rocks"]), ("3,585", "3,585", "×1"), "the next size")
        rows = self.build(lambda d: d["ores"]["Gold"]["rocks"]["Ast_Gold"]["clusters"][0]["sizes"][0].__setitem__("rocks", 10 ** 400))[0]
        self.assertEqual((rows["Gold"]["top"], rows["Gold"]["top_rocks"]), ("10,755", "×3"))
        rows = self.build(lambda d: d["ores"]["Gold"]["rocks"]["Ast_Gold"]["clusters"][0]["sizes"][0].__setitem__("chance", float("nan")))[0]
        self.assertEqual((rows["Gold"]["top"], rows["Gold"]["top_rocks"]), ("10,755", "×3"), "a chance of NaN is passed over")

    def test_no_damage_takes_the_catalog_down(self):
        """The reviewer's list (probes/fuzz.py), on the slim table the catalog now reads."""
        L, H = "Laranite", "Hadanite"

        def each_size(d, key, value):
            for r in d["ores"][L]["rocks"].values():
                for c in r.get("clusters") or []:
                    for z in c["sizes"]:
                        z[key] = value
        damages = {
            "found row mode a list": lambda d: d["ores"][L]["found"][0].__setitem__("mode", []),
            "found a dict": lambda d: d["ores"][L].__setitem__("found", {"a": 1}),
            "chance NaN": lambda d: each_size(d, "chance", float("nan")),
            "rocks 1000": lambda d: each_size(d, "rocks", 1000),
            "clusters a dict": lambda d: [r.__setitem__("clusters", {"a": 1}) for r in d["ores"][L]["rocks"].values()],
            "sizes a text": lambda d: [c.__setitem__("sizes", "abc") for r in d["ores"][L]["rocks"].values()
                                       for c in r.get("clusters") or []],
            "ore rocks a list": lambda d: d["ores"][L].__setitem__("rocks", [1, 2]),
            "hand rocks a list": lambda d: d["ores"][H].__setitem__("rocks", [1, 2]),
            "spot system a list": lambda d: d["spots"]["lyria"].__setitem__("system", ["x"]),
            "spot body an object": lambda d: d["spots"]["lyria"].__setitem__("body", {"x": 1}),
            "spot kind a list": lambda d: d["spots"]["lyria"].__setitem__("kind", ["moon"]),
            "spot places a number": lambda d: d["spots"]["lyria"].__setitem__("places", 7),
            "spot rocks a list": lambda d: d["spots"]["lyria"].__setitem__("rocks", [1]),
            "spot ship rows an object": lambda d: d["spots"]["lyria"]["rocks"].__setitem__("ship", {"a": 1}),
            "spot value a text": lambda d: d["spots"].__setitem__("zed", "x"),
            "ore value a list": lambda d: d["ores"].__setitem__("Zed", [1]),
            "ore tier a list": lambda d: d["ores"][L].__setitem__("tier", ["Rare"]),
            "refined a list": lambda d: d["ores"][L].__setitem__("refined", ["x"]),
            "share 1e308": lambda d: d["spots"]["lyria"]["rocks"]["ship"][0].__setitem__("share", 1e308),
            "share NaN": lambda d: d["spots"]["lyria"]["rocks"]["ship"][0].__setitem__("share", float("nan")),
            "share true": lambda d: d["spots"]["lyria"]["rocks"]["ship"][0].__setitem__("share", True),
            "row ore a list": lambda d: d["spots"]["lyria"]["rocks"]["ship"][0].__setitem__("ore", ["Iron"]),
            "spot name bidi": lambda d: d["spots"]["lyria"].__setitem__("name", "‮evil\x00name"),
        }
        for label, damage in damages.items():
            with self.subTest(label):
                rows, out, ref = self.build(damage)
                self.assertGreaterEqual(len(rows), len(ORES) - 1)
                check_one_index(self, ref)

    def test_damaged_found_rows_change_nothing(self):
        """The `found` lists are not read: the spots' rock mixes are the record of where an ore spawns."""
        def damage(d):
            for o in d["ores"].values():
                o["found"] = [{"spot": ["x"], "mode": [], "share": "lots", "rock": {}}]
        self.assertEqual(self.build(damage)[1], self.build(lambda d: None)[1])


# ---------------------------------------------------------------------------- the real table

class RealTable(unittest.TestCase):
    """dashboard/reference/ as committed, and this PC's prices.json when there is one."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData()
        cls.names = LocationNames.load(config.LOCATIONS_FILE)
        cls.data, cls.rev = catalog.make(cls.ref, cls.names)
        cls.doc = json.loads(cls.data.decode("utf-8"))
        with open(config.REFERENCE_DIR / "ores.json", encoding="utf-8") as f:
            cls.table = json.load(f)

    def test_all_39_ores_and_87_spots(self):
        """NP-R8. 86 spots: the 79 of the spawn tables, and since T655 (Dec 12) the seven places the slot
        presets give that no spawn table had, all Sadaryx's in Nyx: the five public QV Breaker Stations
        (BRK-127, -204, -320, -425, -546) and the two groups of stations off the star map (31 and 5).
        The Orbageddon cave preset of T655 adds no spot: its ores are placed at Aberdeen and Daymar,
        spots already there. So Stanton and Pyro are as before, and Nyx has 5 + 7."""
        self.assertEqual([r["ore"] for r in self.doc["ores"]], list(self.table["ores"]))
        self.assertEqual(len(self.doc["ores"]), 39)
        spots = [s["spot"] for p in self.doc["places"] for g in p["groups"] for s in g["spots"]]
        self.assertEqual(sorted(spots), sorted(self.table["spots"]))
        self.assertEqual(len(spots), 87)       # Nyx I since T1067
        self.assertEqual([(p["system"], sum(len(g["spots"]) for g in p["groups"])) for p in self.doc["places"]],
                         [("Stanton", 36), ("Pyro", 38), ("Nyx", 13)])

    def test_the_one_ore_with_no_spawn_record(self):
        """NP-R8: `pickable` false exactly for it, reading "no spawn record". Six until T655 (Dec 12): the
        slot presets place Sadaryx at the QV Breaker Stations and Carinite, Carinite (Pure), Jaclium and
        Saldynium in the Orbageddon cave preset at Aberdeen and Daymar. Vlk Limpet is still nowhere."""
        none = {"Vlk Limpet"}
        self.assertEqual({r["ore"] for r in self.doc["ores"] if not r["pickable"]}, none)
        for r in self.doc["ores"]:
            self.assertEqual(r["found_text"] == "no spawn record", r["ore"] in none, r["ore"])
            self.assertEqual(r["mode"] is None, r["ore"] in none, r["ore"])
            self.assertEqual(r["pickable"], self.ref.ore_pick(r["ore"])["pickable"], r["ore"])
            self.assertEqual(r["pickable"], bool(r["at"]), r["ore"])

    def test_one_index(self):
        """NP-R51 on the real table: `pickable`, `at` and `found_text` from the one index; the (ore,
        spot) pairs are the table's `found` pairs."""
        check_one_index(self, self.ref)
        found = {(name, f["spot"]) for name, o in self.table["ores"].items() for f in o.get("found") or []}
        self.assertEqual({(r["ore"], s) for r in self.doc["ores"] for s in r["at"]}, found)
        self.assertEqual(self.ref.ore_index_skipped(), 0)

    def test_the_mining_card_s_share_is_the_table_s(self):
        """T326 F0, NP-R52: for every ship row and every spot in its `at`, `RefData.mining` gives the
        same share, so the table's Here and a Mining card cannot differ (3 of 380 pairs did, at
        Terminus); Titanium at Terminus is 0.285 in all four places."""
        pairs = 0
        for r in self.doc["ores"]:
            if r["mode"] != "Ship":
                continue
            for spot, at in r["at"].items():
                share = self.ref.mining([r["ore"]], spot)["ores"][0]["share"]
                self.assertEqual((share, catalog.share_text(share)), (at["share"], at["text"]), (r["ore"], spot))
                pairs += 1
        self.assertGreater(pairs, 300)
        rows = {r["ore"]: r for r in self.doc["ores"]}
        terminus = [e for e in self.ref.ore_spots("Titanium") if e[0] == "terminus"]
        self.assertEqual(terminus, [("terminus", 0.285, "ship", "MineableRock_AsteroidUncommon_Titanium")])
        self.assertIn(("Titanium", 0.285, "ship", "MineableRock_AsteroidUncommon_Titanium"), self.ref.spot_mix("terminus"))
        self.assertEqual(rows["Titanium"]["at"]["terminus"], {"share": 0.285, "text": "28%"})
        self.assertEqual(self.ref.mining(["Titanium"], "terminus")["ores"][0]["share"], 0.285)

    def test_the_groups(self):
        """NP-R53 (stage PG): each planet with its moons and its fields, in orbit order, the group with
        no planet last; Nyx is one group with no body, of its twelve spots (round 5b, ruling 3; five until
        T655 added the seven QV Breaker Station spots, whose `body` is the Keeger Belt). Each moon
        under the planet it orbits, the moons in orbit order (the lead's ruling of Dec 5): Stanton's by the game's place codes (OOC_Stanton_1a_Ariel is
        Hurston's), Pyro's six under Pyro V as the chooser's capture draws them [ref]."""
        by_sys = {p["system"]: p["groups"] for p in self.doc["places"]}
        self.assertEqual([p["system"] for p in self.doc["places"]], ["Stanton", "Pyro", "Nyx"])
        self.assertEqual({s: [(g["body"], len(g["spots"])) for g in gs] for s, gs in by_sys.items()}, {
            "Stanton": [("Hurston", 10), ("Crusader", 8), ("ArcCorp", 7), ("microTech", 9), (None, 2)],
            "Pyro": [("Pyro I", 6), ("Monox", 6), ("Bloom", 6), ("Pyro IV", 1), ("Pyro V", 11), ("Terminus", 6),
                     (None, 2)],
            "Nyx": [("Nyx I", 1), (None, 12)]})
        moons = {"Hurston": ["arial", "aberdeen", "magda", "ita"], "Crusader": ["cellin", "daymar", "yela"],
                 "ArcCorp": ["lyria", "wala"], "microTech": ["calliope", "clio", "euterpe"],
                 "Pyro V": ["ignis", "vatra", "adir", "fairo", "fuego", "vuur"]}     # orbit order: Pyro5a .. Pyro5f
        for system, groups in by_sys.items():
            for g in groups:
                with self.subTest(group=g["body"]):
                    kinds = [s["kind"] for s in g["spots"]]
                    own = [s["spot"] for s in g["spots"] if s["kind"] == "planet"]
                    if own:
                        self.assertEqual((kinds[0], g["spots"][0]["name"]), ("planet", g["body"]), "its own spot first")
                    self.assertEqual([s["spot"] for s in g["spots"] if s["kind"] == "moon"], moons.get(g["body"], []))
                    self.assertEqual(kinds, sorted(kinds, key=lambda k: {"planet": 0, "moon": 1}.get(k, 2)))
                    rest = [s["name"].casefold() for s in g["spots"] if s["kind"] not in ("planet", "moon")]
                    self.assertEqual(rest, sorted(rest))
        self.assertEqual([s["spot"] for s in by_sys["Pyro"][4]["spots"]][6:],
                         ["pyr5-l1-field", "pyr5-l2-field", "pyr5-l3-field", "pyr5-l4-field", "pyr5-l5-field"])
        self.assertEqual(sorted(s["spot"] for s in by_sys["Stanton"][-1]["spots"]),
                         ["aaron-halo", "stanton-asteroid-mining-bases"])
        self.assertEqual(sorted(s["spot"] for s in by_sys["Pyro"][-1]["spots"]),
                         ["akiro-cluster", "pyro-asteroid-mining-bases"])

    def test_the_breaker_stations_name_sadaryx(self):
        """T661: the seven spots T655's slot presets added (Sadaryx's, in Nyx) have no ship ore, so the
        place chooser names their hand ore with its mode word, "Sadaryx (Hand)", where it showed a blank
        line; they are the only spots with no ship ore, and every spot's line names something."""
        spots = [s for p in self.doc["places"] for g in p["groups"] for s in g["spots"]]
        no_ship = sorted(s["name"] for s in spots if not any(e[2] == "ship" for e in self.ref.spot_mix(s["spot"])))
        self.assertEqual(no_ship, ["QV Breaker Station BRK-127", "QV Breaker Station BRK-204", "QV Breaker Station BRK-320",
                                   "QV Breaker Station BRK-425", "QV Breaker Station BRK-546",
                                   "QV Breaker Stations in Nyx, off the star map (31)",
                                   "QV Breaker Stations in Nyx, off the star map (5)"])
        for s in spots:
            with self.subTest(spot=s["spot"]):
                self.assertTrue(s["ores"])
                self.assertEqual(s["ores"] == "Sadaryx (Hand)", s["name"] in no_ship)
                if s["name"] not in no_ship:
                    self.assertNotRegex(s["ores"], r"\((Hand|ROC|Ship)\)", "a spot with a ship ore names ship ores only")

    def test_modes_tiers_and_cluster_readings(self):
        by_mode = {}
        for r in self.doc["ores"]:
            by_mode.setdefault(r["mode"], []).append(r)
            if r["mode"] == "Ship":
                self.assertRegex(r["top"], r"^\d{1,3}(,\d{3})*$")
                self.assertRegex(r["top_rocks"], r"^×\d$")
                self.assertIn(r["tier_rank"], range(1, 6))
            else:
                self.assertEqual((r["top"], r["top_rocks"], r["tier"], r["tier_rank"]), (None, None, None, 0), r["ore"])
        # Hand 4, ROC 3 and six with none until T655 (Dec 12): its slot presets gave Carinite (Pure),
        # Jaclium, Saldynium and Sadaryx a hand rock and Carinite a ROC deposit; Vlk Limpet still has none.
        self.assertEqual({k: len(v) for k, v in by_mode.items()}, {"Ship": 26, "Hand": 8, "ROC": 4, None: 1})
        self.assertEqual({r["ore"] for r in by_mode["Hand"]},
                         {"Aphorite", "Carinite (Pure)", "Dolivine", "Hadanite", "Jaclium", "Janalite", "Sadaryx", "Saldynium"})
        self.assertEqual({r["ore"] for r in by_mode["ROC"]}, {"Beradom", "Carinite", "Feynmaline", "Glacosite"})
        self.assertEqual({r["rock"] for r in by_mode["Hand"]}, {"3,000"})
        self.assertEqual({r["rock"] for r in by_mode["ROC"]}, {"4,000"})
        # 508 until T655, which added 15: Sadaryx at its seven Nyx spots, and Carinite, Carinite (Pure),
        # Jaclium and Saldynium each at Aberdeen and Daymar (the Orbageddon cave preset).
        self.assertEqual(sum(len(r["at"]) for r in self.doc["ores"]), 542, "the (ore, spot) pairs")

    def test_every_text_bounded_and_every_figure_worded(self):
        figure = r"^\d{1,3}(,\d{3})*$"
        date = r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}$"
        for r in self.doc["ores"]:
            self.assertLessEqual(len(r["ore"]), 40)
            self.assertLessEqual(len(r["found_text"]), 60)
            if r["rock"] is not None:
                self.assertRegex(r["rock"], figure)
            for spot, at in r["at"].items():
                self.assertRegex(at["text"], r"^(<1|[1-9]\d{0,2})%$", "there, so never 0%")
            if r["refine"]:
                self.assertRegex(r["refine"]["bonus"], r"^([+-]\d+|0)%$")
                self.assertRegex(r["refine"]["date"], date)
                self.assertLessEqual(len(r["refine"]["at"]), 60)
            if r["sell"]:
                self.assertRegex(r["sell"]["price"], figure)
                self.assertRegex(r["sell"]["date"], date)
                self.assertLessEqual(len(r["sell"]["at"]), 60)
            if r["crafts"]:
                self.assertLessEqual(len(r["crafts"]["cell"]), 60)
                self.assertRegex(r["crafts"]["cell"], r"^\d+( · [a-z ]+)?$")
        for p in self.doc["places"]:
            for g in p["groups"]:
                for s in g["spots"]:
                    self.assertLessEqual(len(s["name"]), 60)
                    self.assertLessEqual(len(s["ores"]), 60)

    def test_the_size(self):
        """T7: measured 45,295 bytes on 2026-12-05 after stage PG, 163,826 on 2026-12-09 with T534's best
        spots, and 227,992 on 2026-12-19 with Nyx I's towns and sites (T1081; with this PC's prices.json); the bound
        is that and a quarter more."""
        self.assertLess(len(self.data), SIZE_BOUND)
        self.assertGreater(len(self.data), 20000, "nothing missing")

    def test_crafts_cells_from_the_crafting_table(self):
        rows = {r["ore"]: r for r in self.doc["ores"]}
        for name, r in rows.items():
            c = self.ref.crafts(name)
            self.assertEqual(r["crafts"], dict(c, cell=catalog.crafts_cell(c)) if c else None, name)
        self.assertIsNone(rows["Jaclium"]["crafts"], "no player blueprint takes it [seen, T288]")


# ---------------------------------------------------------------------------- in the service

class InService(Case):
    """NP-R9 to R11 and R35 in the service: built once per run at the start of start_reading, before
    the first board and outside the loop's lock; served on GET /api/catalog."""

    def started(self, ref=None, build=True):
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        if ref is not None:
            svc.reader.state.ref = ref
        if build:
            svc.start_reading()
        else:
            with mock.patch.object(svc, "_build_catalog"):
                svc.start_reading()
        self.drain(svc)
        return svc

    def first_board(self, svc):
        return json.loads(svc.hub.latest)["board"]

    def test_the_route_is_a_read_route(self):
        svc = self.make()
        srv = types_server(svc)
        guard, fn = srv.routes["/api/catalog"]["GET"]
        self.assertIs(guard, READ)
        self.assertEqual(fn.__name__, "_api_catalog")

    def test_rev_in_the_answer_and_in_the_first_message(self):
        """NP-R10."""
        published = []
        svc = None
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        real = svc.hub.publish

        def keep(text, *a, **kw):
            published.append(text)
            return real(text, *a, **kw)
        with mock.patch.object(svc.hub, "publish", keep):
            svc.start_reading()
            self.drain(svc)
        status, (body, ctype, extra) = svc._api_catalog(None)
        self.assertEqual((status, ctype), (200, "application/json; charset=utf-8"))
        rev = json.loads(body.decode("utf-8"))["rev"]
        self.assertRegex(rev, r"^[0-9a-f]{12}$")
        self.assertEqual(rev, catalog.rev_of(json.loads(body.decode("utf-8"))))
        self.assertTrue(published)
        self.assertEqual(json.loads(published[0])["board"]["picks"]["catalog_rev"], rev, "from the first message")
        self.assertEqual(self.first_board(svc)["picks"]["catalog_rev"], rev)

    def test_once_per_run(self):
        calls = []
        real = catalog.make

        def spy(*a, **kw):
            calls.append(1)
            return real(*a, **kw)
        with mock.patch.object(catalog, "make", spy):
            svc = self.started()
            svc._build_catalog()
            svc.tick()
        self.assertEqual(len(calls), 1)

    def test_built_with_the_lock_free(self):
        """NP-R11: no thread holds the loop's lock while the files are read."""
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        got, real = [], catalog.make

        def spy(*a, **kw):
            def try_lock():
                ok = svc._lock.acquire(timeout=0)
                if ok:
                    svc._lock.release()
                got.append(ok)
            t = threading.Thread(target=try_lock)
            t.start()
            t.join()
            return real(*a, **kw)
        with mock.patch.object(catalog, "make", spy):
            svc.start_reading()
        self.assertEqual(got, [True])

    def test_the_message_gains_nothing_but_the_rev(self):
        """NP-R11: the same log with and without the catalog gives the same message, but for
        picks.catalog_rev."""
        with_it = self.started()
        without = self.started(build=False)
        a, b = json.loads(with_it.hub.latest), json.loads(without.hub.latest)
        self.assertIsNotNone(a["board"]["picks"]["catalog_rev"])
        self.assertIsNone(b["board"]["picks"]["catalog_rev"])
        for m in (a, b):
            m["board"]["picks"]["catalog_rev"] = None
            for k in ("clock", "service"):
                m.pop(k, None)
            m["board"].pop("next_change_ms", None)
        self.assertEqual(a, b)
        self.assertNotIn("Laranite", with_it.hub.latest.replace('"Laranite"', ""), "no ore row in the message")

    def test_before_the_build_the_route_says_so(self):
        svc = self.make()
        self.assertEqual(svc._api_catalog(None), (503, {"error": "the catalog is not built yet"}))
        self.assertIsNone(svc.board_hints["catalog_rev"])

    def test_no_ore_table(self):
        """NP-R9: 503 naming why; the hint null; nothing raised in the main loop."""
        t = Tables(ores=False)
        self.addCleanup(t.cleanup)
        svc = self.started(ref=t.ref())
        self.assertEqual(svc._api_catalog(None), (503, {"error": "the catalog could not be built: TableError"}))
        self.assertIsNone(self.first_board(svc)["picks"]["catalog_rev"])
        self.assertEqual(svc.errors, 0)

    def test_a_damaged_ore_table(self):
        t = Tables(raw_ores=b'{"ores": ')
        self.addCleanup(t.cleanup)
        svc = self.started(ref=t.ref())
        self.assertEqual(svc._api_catalog(None), (503, {"error": "the catalog could not be built: TableError"}))
        self.assertIsNone(svc.board_hints["catalog_rev"])
        self.assertEqual(svc.errors, 0)

    def test_an_ore_table_with_no_spots(self):
        t = Tables(raw_ores=json.dumps({"ores": ores_doc()["ores"], "spots": 7}).encode())
        self.addCleanup(t.cleanup)
        svc = self.started(ref=t.ref())
        self.assertEqual(svc._api_catalog(None), (503, {"error": "the catalog could not be built: TableError"}))

    def test_a_changed_rev_alone_is_in_the_next_message(self):
        """NP-R35 for catalog_rev: the build set after the first message (as if it came late) changes
        only the hints in the rebuild signature, and the next turn sends it."""
        svc = self.started(build=False)
        self.assertIsNone(self.first_board(svc)["picks"]["catalog_rev"])
        builds, sig = svc.board_builds, svc._board_inputs()
        svc._build_catalog()
        self.assertEqual(svc._board_inputs()[:-1], sig[:-1], "only the hints changed")
        self.assertNotEqual(svc._board_inputs()[-1], sig[-1])
        svc.tick()
        self.assertEqual(svc.board_builds, builds + 1)
        self.assertEqual(self.first_board(svc)["picks"]["catalog_rev"], svc.catalog["rev"])


def types_server(svc):
    """A Server with the service's routes registered, not started (no socket is opened)."""
    srv = service.Server(0, "t" * 43, logger=svc.log)
    svc._register(srv)
    return srv


if __name__ == "__main__":
    unittest.main()
