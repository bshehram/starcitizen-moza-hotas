"""Each ore's best spots (T525, built by T534; `scdash/bestspots.py`): rule A, the current system first,
the nine PYAM-FARSTAT stations not refineries, a spot with no position, an ore with no bonus, a floor that
reorders the list, the keys on the catalog's rows, on the picks block's ores and on Mining's cards, and
older tables (no positions, no quality records) that still give a list.

Every test runs on small invented tables in a temporary folder (`Tables`), shaped as the real ones are
(`dashboard/reference/ores.json`, `refineries.json`, `locations.json`), so each figure is worked out here
again from the same records. One test reads the committed tables (`RealTables`) for the figures
T525's survey worked out by hand.

    python -m unittest discover -s dashboard/tests -p test_bestspots.py
"""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib  # noqa: F401 - puts dashboard/ on the path
from scdash import board, bestspots, catalog, picks
from scdash.refdata import RefData

import test_picks as TP

GOLD_BANDS = [{"from": 0, "to": 399, "value": 264}, {"from": 400, "to": 599, "value": 553},
              {"from": 600, "to": 699, "value": 644}, {"from": 700, "to": 799, "value": 786},
              {"from": 800, "to": 899, "value": 864}, {"from": 900, "to": 949, "value": 916},
              {"from": 950, "to": 998, "value": 959}, {"from": 999, "to": 1000, "value": 1000}]


def dist(sd, lo=501):
    return {"min": lo, "max": 1000, "mean": 500, "sd": sd}


def quality(sd, pyro_sd=None, extra=()):
    q = {"distribution": dict(dist(sd), record="RareShipMineable_QualityDistribution_Default"),
         "overrides": [], "bands": copy.deepcopy(GOLD_BANDS),
         "values": [b["value"] for b in GOLD_BANDS]}
    if pyro_sd is not None:
        q["overrides"].append(dict(dist(pyro_sd), where="Pyro System", count=1))
    q["overrides"].extend(extra)
    return q


def spot(name, system, ores, places=None, kind="field", body=None, planet=None):
    return {"name": name, "kind": kind, "body": body, "planet": planet, "system": system, "src": "game",
            "mixes": ["M"], "places": places if places is not None else [name.lower().replace(" ", "-")],
            "rocks": {"ship": [{"ore": o, "rock": "Rock_" + o, "share": s, "cluster": "C", "mix": "M"}
                               for o, s in ores]}}


def ores_doc():
    gold = {"tier": "Rare", "refined": "Gold", "src": "game",
            "quality": quality(163, 173, [dict(dist(173, 651), where="QV Breaker Station", count=61)])}
    ice = {"tier": "Common", "refined": "Pressurized Ice", "src": "game", "quality": quality(143, 214)}
    return {"_meta": {}, "systems": {},
            "ores": {"Gold": gold, "Ice": ice, "Jaclium": {"tier": None, "src": "game"}},
            "spots": {
                "near-a": spot("Near A", "Stanton", [("Gold", 0.18)], body="Hurston", planet="Hurston"),
                "near-b": spot("Near B", "Stanton", [("Gold", 0.18)]),
                "zeta": spot("Zeta", "Stanton", [("Gold", 0.18)], places=["twin"]),
                "beta": spot("Beta", "Stanton", [("Gold", 0.18)], places=["twin"]),
                "alpha": spot("Alpha", "Stanton", [("Gold", 0.18)]),
                "low": spot("Low", "Stanton", [("Gold", 0.10)]),
                "pyro-x": spot("Pyro X", "Pyro", [("Gold", 0.18)]),
                "pyro-bases": spot("Asteroid bases in Pyro (2)", "Pyro", [("Gold", 0.18)],
                                   places=["base-1", "base-2"], kind="asteroid bases"),
                "qv": spot("QV Breaker Station Q-1", "Nyx", [("Gold", 0.02)], kind="station", body="Keeger Belt"),
                "ice-stanton": spot("Ice Stanton", "Stanton", [("Ice", 0.30)]),
                "ice-pyro": spot("Ice Pyro", "Pyro", [("Ice", 0.10)]),
            }}


def loc(place, system, pos):
    out = {"name": place, "short": place, "kind": "field", "body": None, "system": system, "place": place,
           "src": "game"}
    if pos is not None:
        out["pos"] = pos
    return out


GM = 1e9
POSITIONS = {   # place -> (system, pos); a None pos is a place the table has with no position
    "near-a": ("Stanton", [0, 0, 0]), "near-b": ("Stanton", [5 * GM, 0, 0]), "twin": ("Stanton", [10 * GM, 0, 0]),
    "alpha": ("Stanton", [20 * GM, 0, 0]), "low": ("Stanton", [1 * GM, 0, 0]),
    "pyro-x": ("Pyro", [1 * GM, 0, 0]), "base-1": ("Pyro", None), "base-2": ("Pyro", [7 * GM, 0, 0]),
    "qv-breaker-station-q-1": ("Nyx", [3 * GM, 4 * GM, 0]),
    "ice-stanton": ("Stanton", [2 * GM, 0, 0]), "ice-pyro": ("Pyro", [2 * GM, 0, 0]),
    "ref-st": ("Stanton", [0, 0, 0]), "ref-py": ("Pyro", [0, 0, 0]), "ref-nyx": ("Nyx", [0, 0, 0]),
    "pyam-farstat-9-9": ("Pyro", [1 * GM, 0, 0]),         # exactly at Pyro X: nearer than ref-py
}


def locations_doc():
    return {"_meta": {}, "patterns": [],
            "locations": {"LOC_" + p: loc(p, s, pos) for p, (s, pos) in POSITIONS.items()}}


def refineries_doc():
    def place(name, system):
        return {"name": name, "short": name, "system": system, "src": "game", "amenity": True, "refinery_shop": True}
    return {"_meta": {}, "methods": {},
            "places": {"ref-st": place("Stanton Refinery", "Stanton"), "ref-py": place("Pyro Refinery", "Pyro"),
                       "ref-nyx": place("Nyx Refinery", "Nyx"),
                       "pyam-farstat-9-9": dict(place("PYAM-FARSTAT-9-9", "Pyro"), refinery_shop=False)},
            "stations": {
                "ref-st": {"name": "Stanton Refinery", "system": "Stanton", "src": "ref",
                           "yields": {"Gold": [{"bonus": 5, "date": "2026-11-01", "src": "ref", "source": "uex"}],
                                      "Ice": [{"bonus": -2, "date": "2026-11-26", "src": "seen", "source": "terminal"}]}},
                "ref-py": {"name": "Pyro Refinery", "system": "Pyro", "src": "ref",
                           "yields": {"Ice": [{"bonus": 3, "date": "2026-10-24", "src": "ref", "source": "uex"}]}},
                "ref-nyx": {"name": "Nyx Refinery", "system": "Nyx", "src": "ref",
                            "yields": {"Gold": [{"bonus": 9, "date": "not a day", "src": "ref", "source": "uex"}]}},
                "pyam-farstat-9-9": {"name": "PYAM-FARSTAT-9-9", "system": "Pyro", "src": "ref",
                                     "yields": {"Gold": [{"bonus": 50, "date": "2026-11-01", "src": "ref", "source": "uex"}]}},
            }}


class Tables:
    """The three tables written into a temporary folder; `ref()` a RefData over them (no price table)."""

    def __init__(self, ores=None, refineries=None, locations=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for name, doc in (("ores.json", ores if ores is not None else ores_doc()),
                          ("refineries.json", refineries if refineries is not None else refineries_doc()),
                          ("locations.json", locations if locations is not None else locations_doc())):
            if doc is not False:
                (self.dir / name).write_text(json.dumps(doc), encoding="utf-8")

    def ref(self):
        return RefData(folder=self.dir, prices=self.dir / "no-prices.json")

    def close(self):
        self.tmp.cleanup()


def phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def odds_by_hand(t, sd, lo=501, hi=1000, mean=500):
    clamp = 1 - phi((t - mean) / sd)
    a, b = phi((lo - mean) / sd), phi((hi - mean) / sd)
    redraw = (b - phi((t - mean) / sd)) / (b - a)
    return min(clamp, redraw), max(clamp, redraw)


class Case(unittest.TestCase):
    def setUp(self):
        self.tables = Tables()
        self.addCleanup(self.tables.close)
        self.ref = self.tables.ref()

    def names(self, ore="Gold", floor=None, system=None, n=None):
        with mock.patch.object(bestspots, "MAX_SPOTS", n or bestspots.MAX_SPOTS):
            b = bestspots.block(self.ref, ore, floor, system)
        return [s["spot"] for s in b["spots"]]


# ---------------------------------------------------------------------------- the figures

class Figures(Case):
    def test_the_odds_are_the_two_readings_of_the_model(self):
        lo, hi = bestspots.odds((501.0, 1000.0, 500.0, 163.0), 800.0)
        self.assertAlmostEqual(lo, 1 - phi(300 / 163), 12, "clamp: the plain normal tail")
        self.assertAlmostEqual(hi, odds_by_hand(800, 163)[1], 12, "redraw: the normal cut to min..max")
        self.assertLess(lo, hi)
        self.assertEqual(bestspots.odds((501.0, 1000.0, 500.0, 163.0), 501.0), (1.0, 1.0))
        self.assertEqual(bestspots.odds((501.0, 1000.0, 500.0, 163.0), 1001.0), (0.0, 0.0))
        self.assertEqual(bestspots.odds((501.0, 1000.0, 500.0, 163.0), None), (0.0, 0.0))

    def test_a_spot_carries_its_share_odds_grade_and_refinery(self):
        b = bestspots.block(self.ref, "Gold", 800, "Stanton")
        s = b["spots"][0]
        self.assertEqual(s, {"spot": "near-a", "name": "Near A", "body": "Hurston", "system": "Stanton",
                             "share": "18%", "odds": bestspots.odds_text(*odds_by_hand(800, 163)),
                             "grade": "553-1000",
                             "refinery": {"place": "ref-st", "name": "Stanton Refinery", "distance": "0.0 Gm",
                                          "bonus": "+5%", "bonus_value": 5, "date": "Nov 1", "source": "uex"}})
        self.assertEqual(s["odds"], "3-6%", "T525: Gold in Stanton at 800, 3.3-6.4%")
        self.assertEqual(b["spots"][1]["refinery"]["distance"], "5.0 Gm")
        self.assertEqual(b["grade"], "553-1000", "the snap values of the bands 501 and 1000 fall in")

    def test_the_odds_count_a_lot_by_its_snapped_value(self):
        # 790 is reached only by the 800-899 band (the 700-799 band snaps to 786): the odds at 790 are 800's
        self.assertEqual(bestspots.block(self.ref, "Gold", 790, None)["spots"],
                         [dict(s) for s in bestspots.block(self.ref, "Gold", 800, None)["spots"]])
        self.assertEqual(bestspots._threshold(bestspots._bands(quality(163)), 790), 800.0)
        self.assertEqual(bestspots._threshold(None, 790), 790.0, "no sound bands: the floor itself")
        falling = quality(163)
        falling["bands"][3]["value"] = 999                  # values that fall are not snap bands
        self.assertIsNone(bestspots._bands(falling))

    def test_a_location_override_gives_its_spot_its_own_range_and_odds(self):
        b = bestspots.block(self.ref, "Gold", 800, "Nyx")
        qv = b["spots"][0]
        self.assertEqual(qv["spot"], "qv")
        self.assertEqual(qv["grade"], "644-1000", "min 651 falls in the 600-699 band, which snaps to 644")
        self.assertEqual(qv["odds"], bestspots.odds_text(*odds_by_hand(800, 173, lo=651)))
        self.assertEqual(b["grade"], "553-1000", "the block's grade is the system's draw, no location override")

    def test_the_pyro_override_widens_the_odds_there(self):
        b = bestspots.block(self.ref, "Gold", 800, "Pyro")
        self.assertEqual(b["spots"][0]["odds"], bestspots.odds_text(*odds_by_hand(800, 173)))
        self.assertEqual(b["spots"][0]["odds"], "4-8%", "T525: Gold in Pyro at 800, 4.1-8.0%")

    def test_the_words(self):
        self.assertEqual(bestspots.odds_text(0.033, 0.064), "3-6%")
        self.assertEqual(bestspots.odds_text(0.13, 0.134), "13%")
        self.assertEqual(bestspots.odds_text(0.004, 0.012), "<1-1%")
        self.assertEqual(bestspots.odds_text(0.0, 0.0), "0%")
        self.assertEqual(bestspots.odds_text(1.0, 1.0), "100%")
        for x, want in ((None, 800), ("Any", 800), (0, 800), (1001, 800), (True, 800), (float("nan"), 800),
                        (600, 600), ("950", 950), ("1,000", 1000), ("800+", 800), (600.2, 601)):
            self.assertEqual(bestspots.floor_of(x), want, x)


# ---------------------------------------------------------------------------- rule A

class RuleA(Case):
    def test_share_times_the_odds_at_the_floor(self):
        # Low (10%) is under every 18% spot; Pyro X outranks the Stanton 18% spots by Pyro's wider spread
        order = self.names(n=20)
        self.assertEqual(order[0], "pyro-x")
        self.assertEqual(order[-2:], ["low", "qv"], "10% and 2% last, the lower share last")
        w = {s: share * bestspots.odds(d, 800.0)[0] for s, share, d in
             (("pyro-x", 0.18, (501.0, 1000.0, 500.0, 173.0)), ("near-a", 0.18, (501.0, 1000.0, 500.0, 163.0)))}
        self.assertGreater(w["pyro-x"], w["near-a"])

    def test_ties_go_to_the_nearer_refinery_then_to_the_name(self):
        # the Stanton 18% spots tie on the weight: 0, 5, 10, 10 and 20 Gm from the Stanton refinery;
        # Beta and Zeta share a place, so their distance ties too, and the name decides
        order = self.names(system="Stanton", n=20)
        self.assertEqual(order[:5], ["near-a", "near-b", "beta", "zeta", "alpha"])

    def test_a_spot_with_no_distance_comes_after_those_with_one(self):
        # in Pyro both 18% spots tie on the weight; the asteroid bases have no position
        self.assertEqual(self.names(system="Pyro", n=2), ["pyro-x", "pyro-bases"])

    def test_a_floor_change_reorders_the_spots(self):
        # Ice: 30% in Stanton (sd 143) against 10% in Pyro (sd 214). At 600 the share wins; at 950 Pyro's spread
        self.assertEqual(self.names("Ice", 600), ["ice-stanton", "ice-pyro"])
        self.assertEqual(self.names("Ice", 950), ["ice-pyro", "ice-stanton"])
        self.assertEqual(self.names("Ice", "950"), ["ice-pyro", "ice-stanton"], "a worded floor")
        self.assertEqual(bestspots.block(self.ref, "Ice", None)["floor"], 800, "Any is 800")
        self.assertEqual(bestspots.block(self.ref, "Ice", 950)["floor_text"], "950+")

    def test_the_rule_weighs_the_low_end_of_the_odds(self):
        # a spot that wins only on the redraw reading must not win: rank on the clamp reading
        with mock.patch.object(bestspots, "odds", lambda d, t: (0.01, 0.9) if d[3] == 163.0 else (0.02, 0.03)):
            self.assertEqual(self.names(n=1), ["pyro-x"])


# ---------------------------------------------------------------------------- the place

class CurrentSystemFirst(Case):
    def test_with_a_place_its_system_comes_first(self):
        b = bestspots.block(self.ref, "Gold", 800, "Stanton")
        self.assertEqual([s["system"] for s in b["spots"]], ["Stanton"] * 3)
        self.assertIs(b["in_system"], True)
        self.assertEqual((b["system"], b["count"], b["shown"], b["total"]), ("Stanton", "3 of 9", 3, 9))

    def test_the_rest_fill_the_list_after_the_systems_spots(self):
        # Nyx has one Gold spot: it comes first, then the best of the rest
        self.assertEqual(self.names(system="Nyx"), ["qv", "pyro-x", "pyro-bases"])

    def test_with_no_place_every_system_together(self):
        b = bestspots.block(self.ref, "Gold", 800, None)
        self.assertEqual([s["spot"] for s in b["spots"]], ["pyro-x", "pyro-bases", "near-a"])
        self.assertIsNone(b["in_system"])
        self.assertIsNone(b["system"])

    def test_a_system_with_none_of_the_ores_spots(self):
        b = bestspots.block(self.ref, "Gold", 800, "Castra")
        self.assertIs(b["in_system"], False, "the page says 'Not in Castra'")
        self.assertEqual([s["spot"] for s in b["spots"]], self.names())


# ---------------------------------------------------------------------------- the refinery

class Refinery(Case):
    def test_pyam_farstat_is_not_a_refinery(self):
        self.assertNotIn("pyam-farstat-9-9", [p[0] for p in self.ref.refinery_places()])
        r = bestspots.block(self.ref, "Gold", 800, "Pyro")["spots"][0]["refinery"]
        self.assertEqual((r["place"], r["distance"]), ("ref-py", "1.0 Gm"), "not the station 0.0 Gm away")

    def test_the_same_station_under_another_name_would_be_chosen(self):
        doc = refineries_doc()
        doc["places"]["pyam-farstat-9-9"]["name"] = "Other Station"
        tables = Tables(refineries=doc)
        self.addCleanup(tables.close)
        # its key still starts PYAM-FARSTAT: out; under another key as well, in
        self.assertEqual(bestspots.block(tables.ref(), "Gold", 800, "Pyro")["spots"][0]["refinery"]["place"], "ref-py")
        doc["places"]["other"] = doc["places"].pop("pyam-farstat-9-9")
        locs = locations_doc()
        locs["locations"]["LOC_other"] = loc("other", "Pyro", [1 * GM, 0, 0])
        tables = Tables(refineries=doc, locations=locs)
        self.addCleanup(tables.close)
        r = bestspots.block(tables.ref(), "Gold", 800, "Pyro")["spots"][0]["refinery"]
        self.assertEqual((r["place"], r["name"], r["distance"]), ("other", "Other Station", "0.0 Gm"))

    def test_a_spot_with_no_position_has_no_refinery(self):
        b = bestspots.block(self.ref, "Gold", 800, "Pyro")
        bases = b["spots"][1]
        self.assertEqual(bases["spot"], "pyro-bases")
        self.assertIsNone(bases["refinery"], "a group of bases has no one position: never the system's best")
        self.assertIsNone(self.ref.spot_pos("pyro-bases"), "two places, one with a position: still none")

    def test_an_ore_with_no_bonus_at_its_nearest_refinery(self):
        r = bestspots.block(self.ref, "Gold", 800, "Pyro")["spots"][0]["refinery"]
        self.assertEqual(r, {"place": "ref-py", "name": "Pyro Refinery", "distance": "1.0 Gm", "bonus": None,
                             "bonus_value": None, "date": None, "source": None})

    def test_a_bonus_whose_date_is_not_a_day_is_not_shown(self):
        r = bestspots.block(self.ref, "Gold", 800, "Nyx")["spots"][0]["refinery"]
        self.assertEqual((r["place"], r["distance"], r["bonus"], r["date"]), ("ref-nyx", "5.0 Gm", None, None))

    def test_a_terminal_reading_keeps_its_source(self):
        r = bestspots.block(self.ref, "Ice", 600, "Stanton")["spots"][0]["refinery"]
        self.assertEqual((r["bonus"], r["date"], r["source"]), ("-2%", "Nov 26", "terminal"))

    def test_the_nearest_is_in_the_spots_own_system(self):
        # a Stanton refinery at Pyro X's very coordinates (and first by key) is in another system
        doc, locs = refineries_doc(), locations_doc()
        doc["places"]["aaa"] = dict(doc["places"]["ref-st"], name="Aaa")
        locs["locations"]["LOC_aaa"] = loc("aaa", "Stanton", [1 * GM, 0, 0])
        tables = Tables(refineries=doc, locations=locs)
        self.addCleanup(tables.close)
        r = bestspots.block(tables.ref(), "Gold", 800, "Pyro")["spots"][0]["refinery"]
        self.assertEqual((r["place"], r["distance"]), ("ref-py", "1.0 Gm"))


# ---------------------------------------------------------------------------- the payloads

BLOCK_KEYS = ["floor", "floor_text", "system", "in_system", "grade", "count", "shown", "total", "spots"]
SPOT_KEYS = ["spot", "name", "body", "system", "share", "odds", "grade", "refinery"]


class Payloads(Case):
    def check_block(self, b, floor, system):
        self.assertEqual(list(b), BLOCK_KEYS)
        self.assertEqual((b["floor"], b["system"]), (floor, system))
        for s in b["spots"]:
            self.assertEqual(list(s), SPOT_KEYS)

    def test_the_pickers_rows(self):
        doc = json.loads(catalog.make(self.ref)[0])
        rows = {r["ore"]: r for r in doc["ores"]}
        gold = rows["Gold"]["best_spots"]
        self.assertEqual(list(gold), ["", "Stanton", "Pyro", "Nyx"], "no place, then each system of the table")
        self.check_block(gold[""], 800, None)
        for system in ("Stanton", "Pyro", "Nyx"):
            self.check_block(gold[system], 800, system)
            self.assertEqual(gold[system], bestspots.block(self.ref, "Gold", 800, system))
        self.assertEqual(gold["Nyx"]["spots"][0]["spot"], "qv")
        self.assertIsNone(rows["Jaclium"]["best_spots"], "no spawn record: nothing to rank")

    def board(self, ores, spot=None, clean=True):
        log = TP.Log(ref=self.ref)
        now = log.t + 5
        user = TP.user_with(ores, TP.pick_place(log, spot, now) if spot else None)
        user["view"] = board.pick(log.st, None, "mining", now=now)
        out = board.build(log.st, None, user, now)
        if clean:
            self.assertEqual(out.get("problems") or [], [])
        return out

    def test_the_picks_block_and_minings_cards_with_a_place(self):
        out = self.board([("Gold", 950), ("Ice", None)], spot="near-a")
        pk = {o["ore"]: o for o in out["picks"]["ores"]}
        cards = {c["name"]: c for c in out["model"]["ores"]}
        self.assertEqual(out["picks"]["place"]["system"], "Stanton")
        for ore, floor in (("Gold", 950), ("Ice", 800)):
            self.check_block(pk[ore]["best_spots"], floor, "Stanton")
            self.check_block(cards[ore]["best_spots"], floor, "Stanton")
            self.assertEqual(pk[ore]["best_spots"], cards[ore]["best_spots"], "one function, one answer")
        self.assertEqual(cards["Gold"]["best_spots"]["spots"][0]["spot"], "near-a",
                         "drawn although the ore is in the place's mix")

    def test_with_no_place(self):
        out = self.board([("Ice", 950)])
        card = out["model"]["ores"][0]
        self.check_block(card["best_spots"], 950, None)
        self.assertEqual([s["spot"] for s in card["best_spots"]["spots"]], ["ice-pyro", "ice-stanton"])
        self.assertEqual(out["picks"]["ores"][0]["best_spots"], card["best_spots"])

    def test_a_fault_costs_the_list_not_the_block(self):
        with mock.patch.object(bestspots, "block", side_effect=RuntimeError("boom")):
            out = self.board([("Gold", 800)], spot="near-a", clean=False)
        self.assertIsNone(out["picks"]["ores"][0]["best_spots"])
        self.assertIsNone(out["model"]["ores"][0]["best_spots"])
        self.assertEqual(out["picks"]["ores"][0]["ore"], "Gold", "the rest of the picks block stands")


# ---------------------------------------------------------------------------- older tables

class OlderTables(unittest.TestCase):
    def ref(self, **kw):
        t = Tables(**kw)
        self.addCleanup(t.close)
        return t.ref()

    def test_no_positions_table(self):
        ref = self.ref(locations=False)
        b = bestspots.block(ref, "Gold", 800, "Stanton")
        self.assertEqual([s["refinery"] for s in b["spots"]], [None] * 3, "no distance: unknown, never a guess")
        self.assertEqual(ref.refinery_places(), ())
        self.assertEqual([s["spot"] for s in b["spots"]], ["alpha", "beta", "near-a"], "ties by name alone")

    def test_no_quality_records(self):
        doc = ores_doc()
        for o in doc["ores"].values():
            o.pop("quality", None)
        ref = self.ref(ores=doc)
        b = bestspots.block(ref, "Gold", 800, None)
        self.assertIsNone(b["grade"])
        self.assertEqual({s["odds"] for s in b["spots"]}, {None})
        self.assertEqual([s["share"] for s in b["spots"]], ["18%"] * 3, "ranked by share alone")

    def test_damaged_figures_never_raise(self):
        doc = ores_doc()
        q = doc["ores"]["Gold"]["quality"]
        q["distribution"]["sd"] = 0
        q["overrides"] = [{"where": ["x"]}, "y", dict(dist(float("inf")), where="Pyro System")]
        q["bands"] = [{"from": "a"}]
        doc["spots"]["near-a"]["system"] = ["a list"]
        doc["spots"]["near-b"]["name"] = {"a": 1}
        ref = self.ref(ores=doc, refineries={"places": {"x": 1, "y": {"name": ["l"], "system": 5}}, "stations": {}},
                       locations={"locations": {"a": {"place": "near-a", "pos": [1, "x", 3]}, "b": [1],
                                                "c": {"place": "y", "pos": [0, 0, float("nan")]}}})
        b = bestspots.block(ref, "Gold", 800, "Stanton")
        self.assertIsNone(b["grade"])
        self.assertEqual(b["total"], 9)
        self.assertEqual([s["refinery"] for s in b["spots"]], [None] * 3)
        self.assertEqual([s["odds"] for s in b["spots"]], [None] * 3, "sd 0: no draw, no odds")
        self.assertNotIn("near-a", [s["spot"] for s in b["spots"]], "a system that is a list is in no system")

    def test_a_table_from_before_the_places_kept_their_system(self):
        doc = refineries_doc()
        for p in doc["places"].values():
            p.pop("system")
        b = bestspots.block(self.ref(refineries=doc), "Gold", 800, "Stanton")
        self.assertEqual([s["refinery"] for s in b["spots"]], [None] * 3, "no system: no refinery is in the spot's")

    def test_the_catalog_and_the_board_build_without_positions(self):
        ref = self.ref(locations=False)
        doc = json.loads(catalog.make(ref)[0])
        self.assertTrue(all(r["best_spots"] is None or "" in r["best_spots"] for r in doc["ores"]))


# ---------------------------------------------------------------------------- the committed tables

class RealTables(unittest.TestCase):
    """The committed tables (build 4.10.201.48085) give T525's worked examples (DATA.md §7)."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData(prices=Path(tempfile.gettempdir()) / "scdash-no-such-prices.json")
        if not cls.ref.ore_table_has("ores", "spots"):
            raise unittest.SkipTest("no ore table")

    def test_gold_and_bexalite_anywhere(self):
        gold = bestspots.block(self.ref, "Gold", 800, None)
        self.assertEqual([(s["name"], s["share"], s["odds"]) for s in gold["spots"]],
                         [("Terminus", "18%", "4-8%"), ("PYR3 L2", "18%", "4-8%"), ("PYR3 L1", "18%", "4-8%")])
        self.assertEqual((gold["grade"], gold["count"]), ("553-1000", "3 of 13"))   # 13 since T1067: Nyx I
        bex = bestspots.block(self.ref, "Bexalite", 800, None)
        self.assertEqual([(s["name"], s["refinery"]["name"], s["refinery"]["distance"]) for s in bex["spots"]],
                         [("PYR2 L4", "Checkmate", "0.0 Gm"), ("PYR1 L3", "Checkmate", "3.9 Gm"),
                          ("PYR2 L1", "Checkmate", "8.4 Gm")])

    def test_gold_in_stanton(self):
        b = bestspots.block(self.ref, "Gold", 800, "Stanton")
        r = b["spots"][0]["refinery"]
        self.assertEqual((b["spots"][0]["name"], r["name"], r["distance"], r["bonus"]),
                         ("ARC L5", "Pyro Gateway (Stanton)", "13.5 Gm", "-6%"))

    def test_no_pyam_farstat_is_ever_the_nearest(self):
        for ore in self.ref.ore_names():
            for system in (None, "Stanton", "Pyro", "Nyx"):
                b = bestspots.block(self.ref, ore, 800, system)
                for s in (b or {}).get("spots") or []:
                    if s["refinery"]:
                        self.assertNotIn("pyam", s["refinery"]["place"])


if __name__ == "__main__":
    unittest.main()
