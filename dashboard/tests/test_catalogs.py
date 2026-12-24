"""The brief table's lookups and the contract and goods catalogs (stages FW3 and FW3b):
`RefData.has_briefs`, `family`, `family_span`, `brief`, `ladder`, `site_for`, `pay_estimate`,
`pay_source`, `infraction` and the catalogs' readers; `scdash/catalogs.py`; `GET /api/catalog/contracts`,
`/api/catalog/goods`, `/api/catalog/blueprints` and `hints.catalog_revs`.

What it holds: every lookup None or false on a table missing, not JSON, an array, without `sites`
or `encounters`, with null encounter keys, and none raises; each catalog once per run, a `rev` that
follows the content, the 503s, no unworded number, the size bounds; group content last, read from
the mental, risk and skill scales; the goods' buy, sell and margin; `site_for`; the site cell's
unlisted contracts and `no_list`; the estimates' condition, "est." before every estimate and never
before a record's figure; `family_span` over the contracts at or below a tier; the table's spelling;
and stage FW1's `contracts` group judged by the committed table; and stage CB1's lookups (rulings U83, U86,
U89): `RefData.stock_fit`, `family_contracts` and `pay_cell` over a part of a family, `own_text`,
`harm_text`, `offered_text`, `tag_words`, `family_card`, and the row's `harm` and the site cell's
`own_text`; and stage CG1b part L's lookups (rulings U105 to U107, U111): `RefData.sells`, `trades_at`,
`catalogs.goods_row`, `goods_card` and `prices_from`, with the goods catalog's bytes pinned to `main`'s.

Every table here is invented, in the committed tables' shapes: game
words and example names only, nothing of SCMDB's. The tests marked "real table" read
dashboard/reference/ as committed.

Run: python -m unittest discover -s dashboard/tests -p "test_catalogs.py"
"""
import copy
import hashlib
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import catalog, catalogs, config, refdata, service
from scdash.refdata import RefData
from scdash.server import READ
from scdash.words import number
from test_service import Case

MINING_CUT = h.RUN_A.read_bytes()[:10756]
FAM = "example-guild/ship-bounty/ship/lawful"
FAM_GROUP = "aardvark-co/defend/ship/-"
FAM_MIXED = "zed-haulers/haul-a-b/-/lawful"
FAM_FOOT = "example-gang/eliminate-target/foot/unlawful"
FAM_NONE = "-/story/-/-"
FAM_RISK = "zulu-co/defend/ship/-"            # added by a test: one contract at risk step 7
FAM_TWELVE = "yak-co/defend/ship/-"           # added by a test: twelve contracts, one at 7, three unrated
FAM_SPAN = "example-guild/haul-a-b/ship/lawful"   # added by a test: an estimate between two record figures
CHANGE = "13220821"
CATALOG_BOUND = 160000          # the contract catalog's size: 131,393 bytes on 5.0 (Dec 18) plus 15 %, up to the next 10,000

SCALE = ["Step one", "Step two", "Step three", "Step four", "Step five", "Step six", "Not soloable", "No content"]
RISK = ["Safe", "Barely", "Minimal", "Ship could get damaged", "Player might die", "Likely to die",
        "Without help all die", "No content"]


def _row(family, tier=None, rank=(0, 1), mental=3, risk=4, pay=None, pay_kind="calculated", bps=None,
         system="Stanton", rep=100, deadline=None, marks=None, sites=None, encounter=None, **kw):
    r = {"family": family, "system": system, "tier": tier, "rank": list(rank) if rank else None,
         "crimestat": [0, 2], "skill": 3, "mental": mental, "risk": risk, "knowledge": 2, "expected": 30,
         "deadline": deadline, "buy_in": None, "rep": rep, "pay": pay, "pay_kind": pay_kind,
         "blueprints": bps, "items": 0, "marks": marks, "do_not_harm": None, "waves": None, "escape": None,
         "partial_pay": None, "encounter": encounter, "haul": None, "sites": sites, "shape": family.split("/")[1]}
    r.update(kw)
    return r


def _bp(pool, size, chance):
    return {"pool": pool, "size": size, "chance": chance}


def _family(giver, shape, setting, lawful, ladder, tiers, **kw):
    f = {"giver": giver, "shape": shape, "kind": "bounty", "view": "combat", "setting": setting, "lawful": lawful,
         "ladder": ladder, "contracts": 0, "tiers": tiers, "systems": ["Stanton"], "offered": ["Stanton"],
         "rank": [0, 5], "crimestat": [0, 2], "skill": [3, 3], "mental": [3, 3], "risk": [2, 7], "knowledge": [2, 2],
         "expected": [30, 30], "deadline": None, "buy_in": None, "rep": [25, 250], "pay": None,
         "pay_kind": ["calculated"], "blueprints": None, "items": [0, 0], "marks": None, "do_not_harm": None,
         "waves": None, "escape": "none", "partial_pay": "none", "has_deadline": "none", "site": None}
    f.update(kw)
    return f


def briefs_doc():
    """An invented brief table: FAM at four tiers and two with none, a group-content family,
    a family with one contract at step 7, an on-foot family with sites, and one with no giver."""
    contracts = {
        "Guild_Bounty_Easy_01": _row(FAM, "Easy", (0, 1), risk=3, bps=[_bp("Example_Pool_A", 5, 1.0)],
                                     encounter="enc1"),
        "Guild_Bounty_Medium_01": _row(FAM, "Medium", (1, 2), risk=4, pay=20000, pay_kind="fixed",
                                       bps=[_bp("Example_Pool_A", 5, 1.0), _bp("Example_Pool_B", 12, 0.25)],
                                       encounter="enc1", marks={"from_start": True, "at_percent_left": None}),
        "Guild_Bounty_Hard_01": _row(FAM, "Hard", (2, 4), risk=5, bps=[_bp("Example_Pool_B", 12, 0.25)],
                                     marks=None),
        "Guild_Bounty_VeryHard_01": _row(FAM, "VeryHard", (4, 5), risk=6, pay=90000, pay_kind="fixed",
                                         bps=[_bp("Example_Pool_C", 3, 0.5)]),
        "Guild_Bounty_Extra_01": _row(FAM, None, (0, 0), risk=2, pay_kind=None),
        "Guild_Bounty_Extra_02": _row(FAM, None, (5, 5), risk=6),   # 7 until FW3b: FAM has nothing at 7
        "Aardvark_Defend_01": _row(FAM_GROUP, "Super", mental=7, risk=6),
        "Aardvark_Defend_02": _row(FAM_GROUP, "Super", mental=7, risk=5),
        "Zed_Haul_01": _row(FAM_MIXED, "Super", mental=7, risk=3, pay=33250, pay_kind="fixed", deadline=300),
        "Zed_Haul_02": _row(FAM_MIXED, "Easy", mental=3, risk=3, deadline=None),
        "Gang_Eliminate_Agree": _row(FAM_FOOT, sites=["Example_Outpost_001", "Example_Cave_002"]),
        "Gang_Eliminate_Differ": _row(FAM_FOOT, sites=["Example_Outpost_001", "Example_Field_003"]),
        "Gang_Eliminate_NoList": _row(FAM_FOOT, sites=None, mental=None),
        "Story_Example_01": _row(FAM_NONE, rank=None, rep=None, mental=None),
    }
    contracts["Guild_Bounty_Easy_01_0"] = dict(contracts["Guild_Bounty_Easy_01"], sub_of="Guild_Bounty_Easy_01")
    families = {
        FAM: _family("Example Guild", "ship-bounty", "ship", True, "example-guild",
                     {"Easy": 2, "Medium": 1, "Hard": 1, "VeryHard": 1}, contracts=7, rank=[0, 5], rep=[25, 250],
                     pay=[20000, 90000], pay_kind=["calculated", "fixed"],
                     blueprints={"pools": 3, "chance": [0.25, 1.0]},
                     marks={"from_start": "all", "at_percent_left": None}, mental=[3, 3], risk=[2, 6]),
        FAM_GROUP: _family("Aardvark Co", "defend", "ship", None, None, {"Super": 2}, contracts=2, mental=[7, 7], risk=[5, 6],
                           rank=None, rep=None),
        FAM_MIXED: _family("Zed Haulers", "haul-a-b", None, True, None, {"Easy": 1, "Super": 1}, contracts=2, mental=[3, 7], risk=[3, 3],
                           pay=[33250, 33250], has_deadline="some", rank=None, view="cargo"),
        FAM_FOOT: _family("Example Gang", "eliminate-target", "foot", False, None, {}, contracts=3,
                          site={"sites": 3, "indoors": 2, "mixed": 0, "open": 1, "own_not_hostile": 1, "no_list": 1},
                          rank=None, mental=[3, 3], risk=[4, 4]),
        FAM_NONE: _family(None, "story", None, None, None, {}, contracts=1, rank=None, rep=None, risk=[4, 4], mental=None,
                          systems=["Pyro"], view="mission"),
    }
    sites = {
        "Example_Outpost_001": {"name": "Remote Outpost near ~mission(NearbyLocation)", "system": "Stanton",
                                "setting": "surface", "types": ["Bunker"], "where": "indoors", "where_src": "type tag",
                                "own": {"groups": 7, "factions": {"Example Gang": 7}, "not_hostile": False}},
        "Example_Cave_002": {"name": "Example Cave", "system": "Stanton", "setting": "surface", "types": ["Cave"],
                             "where": "indoors", "where_src": "type tag",
                             "own": {"groups": 2, "factions": {"Example Gang": 2}, "not_hostile": False}},
        "Example_Field_003": {"name": "Example Field", "system": "Stanton", "setting": "surface", "types": [],
                              "where": "open", "where_src": "hand",
                              "own": {"groups": 1, "factions": {"Example Farmers": 1}, "not_hostile": True}},
    }
    encounters = {"enc1": {"groups": [{"name": "Target", "ships": [1, 1], "faction": ["Criminal"],
                                       "class": ["VeryEasy", "Easy"], "skill": [40, 60]}],
                           "groups_more": 0, "classes": {"Target": ["AI Example Fighter"]},
                           "classes_src": "tags, unverified"}}
    return {"_meta": {"build": "4.10.201.48085", "change": CHANGE, "generated_by": "invented",
                      "units": {"expected": None, "deadline": None}, "lookup": "invented"},
            "scales": {"skill": SCALE, "mental": SCALE, "risk": RISK, "knowledge": SCALE},
            "tiers": ["Intro", "VeryEasy", "Easy", "Medium", "Hard", "VeryHard", "Super"],
            "shapes": {"ship-bounty": "Ship bounty", "defend": "Defend", "haul-a-b": "Haul A to B",
                       "eliminate-target": "Eliminate a target", "story": "Story"},
            "ladders": {"example-guild": {"name": "Example Guild", "scope": "ExampleScope",
                                          "ranks": ["Applicant", "Trainee", "Journeyman", "Tracker", "Hunter",
                                                    "Master Hunter"]}},
            "families": families, "contracts": contracts, "sites": sites, "encounters": encounters}


PAY = {"_meta": {"source": "SCMDB", "fetched": "2026-12-05", "build": "4.10.201.48085", "change": CHANGE,
                 "join": "internal name"},
       "pay": {"Guild_Bounty_Easy_01": 15000, "Guild_Bounty_Hard_01": 45000, "Guild_Bounty_Medium_01": 1}}
LAW = {"_meta": {"build": "x"}, "infractions": {"Assault": {"name": "Assault", "felony": False, "fine_x": 1.5,
                                                            "lifetime": 1}},
       "jurisdictions": {"Example": ["Assault"]}}


def _price(place, buy, sell, date, terminal=1):
    return {"terminal": terminal, "place": place, "buy": buy, "sell": sell, "date": date}


PRICES = {"terminals": {"1": {"terminal": "T1", "type": "commodity", "place": "example-outpost", "system": "Stanton"},
                        "2": {"terminal": "T2", "type": "commodity", "place": "example-city", "system": "Stanton"},
                        "3": {"terminal": "T3", "type": "commodity", "place": "example-yard", "system": "Pyro"}},
          "commodities": {
              "Titanium": {"rows": [_price("example-outpost", 7100, None, "2026-12-02"),
                                    _price("example-yard", 6000, None, None, 3),          # undated: not counted
                                    _price("example-yard", 7100, 9000, "2026-11-20", 3),  # a tie on buy, older
                                    _price("example-city", None, 9400, "2026-11-26", 2),
                                    _price("example-city", None, 9999, "not a day", 2),   # not dated
                                    _price("example-city", True, -5, "2026-12-01", 2)]},  # no figure
              "Gold": {"rows": [_price("example-city", None, 5000, "2026-12-01", 2)]},
              "Distilled Spirits": {"rows": [_price("example-outpost", 300, None, "2026-12-03")]},
              "Nothing Here": {"rows": [_price("example-city", None, None, "2026-12-01", 2)]}}}


class Tables:
    """A temporary reference folder (briefs.json, contracts.json, law.json) and data folder
    (prices.json, pay.json); `None` leaves a file out, bytes are written as they are."""

    def __init__(self, briefs=None, pay=None, law=None, prices=None, change=CHANGE):
        self._tmp = tempfile.TemporaryDirectory(prefix="scdash-catalogs-")
        self.dir = Path(self._tmp.name)
        self.data = self.dir / "data"
        self.data.mkdir()
        for folder, name, doc in ((self.dir, "briefs.json", briefs), (self.dir, "law.json", law),
                                  (self.data, "pay.json", pay), (self.data, "prices.json", prices)):
            if doc is not None:
                (folder / name).write_bytes(doc if isinstance(doc, bytes) else json.dumps(doc).encode("utf-8"))
        if change is not None:
            (self.dir / "contracts.json").write_text(json.dumps({"_meta": {"build": "x", "change": change},
                                                                 "contracts": {}}), encoding="utf-8")

    def ref(self):
        return RefData(folder=self.dir, prices=self.data / "prices.json")

    def cleanup(self):
        self._tmp.cleanup()


class TablesCase(unittest.TestCase):
    def tables(self, briefs=None, **kw):
        t = Tables(briefs=briefs, **kw)
        self.addCleanup(t.cleanup)
        return t

    def ref(self, briefs=None, **kw):
        return self.tables(briefs=briefs_doc() if briefs is None else briefs, **kw).ref()


def contracts_answer(ref):
    data, rev = catalogs.build_contracts(ref)
    return json.loads(data.decode("utf-8")), data, rev


def goods_answer(ref, names=None):
    data, rev = catalogs.build_goods(ref, names)
    return json.loads(data.decode("utf-8")), data, rev


# ---------------------------------------------------------------------------- what the tables lack

def all_lookups(ref):
    """Every lookup stage FW3 builds, with the catalogs' readers, on an invented key."""
    return {"has_briefs": ref.has_briefs(), "family": ref.family(FAM), "family_span": ref.family_span(FAM, "Hard"),
            "family_span_all": ref.family_span(FAM, None), "brief": ref.brief("Guild_Bounty_Easy_01"),
            "brief_row": ref.brief_row("Guild_Bounty_Easy_01"), "ladder": ref.ladder("example-guild"),
            "site_for": ref.site_for("Gang_Eliminate_Agree", None),
            "site_for_text": ref.site_for("Gang_Eliminate_Agree", "Example Cave"),
            "site_facts": ref.site_facts("Example_Cave_002"), "pay_estimate": ref.pay_estimate("Guild_Bounty_Easy_01"),
            "pay_source": ref.pay_source(), "infraction": ref.infraction("Assault"),
            "family_keys": ref.family_keys(), "family_contracts": ref.family_contracts(FAM), "family_group": ref.family_group(FAM, "Hard"),
            "scale_word": ref.scale_word("mental", 7)}


class MissingTables(TablesCase):
    """None (or false, or ()) for what the tables lack; nothing raises."""

    EMPTY = {"has_briefs": False, "family": None, "family_span": None, "family_span_all": None, "brief": None,
             "brief_row": None, "ladder": None, "site_for": None, "site_for_text": None, "site_facts": None,
             "pay_estimate": None, "pay_source": None, "infraction": None, "family_keys": (),
             "family_contracts": (), "family_group": None, "scale_word": None}

    def test_missing_not_json_an_array_and_a_wrong_shape(self):
        for name, briefs in (("missing", False), ("not JSON", b'{"families": '), ("an array", b"[1, 2]"),
                             ("families an array", {"families": [], "contracts": {}}),
                             ("a number", b"7"), ("empty", b"")):
            with self.subTest(name):
                t = self.tables(briefs=None if briefs is False else briefs,
                                pay=b"[]" if name == "an array" else None,
                                law=b"{" if name == "not JSON" else None)
                self.assertEqual(all_lookups(t.ref()), self.EMPTY)

    def test_odd_arguments_never_raise(self):
        ref = self.ref(pay=PAY, law=LAW)
        for x in (None, 7, True, [], {}, "", "x" * 10000):
            with self.subTest(x=repr(x)[:30]):
                self.assertIsNone(ref.family(x))
                self.assertIsNone(ref.family_span(x, None))
                self.assertIsNone(ref.brief(x))
                self.assertIsNone(ref.ladder(x))
                self.assertIsNone(ref.site_for(x, None))
                self.assertIsNone(ref.infraction(x))
                self.assertIsNone(ref.pay_estimate(x))
                self.assertIsNone(ref.family_span(FAM, x) if x is not None else None)
                self.assertIsNone(ref.scale_word(x, 1))
        for x in ("\u202e" + FAM, FAM + "\x07", " " + FAM.upper()):
            # compared through norm(): the answer is the table's own spelling, never the request's
            self.assertEqual(ref.family(x)["key"], FAM)
        self.assertIsNone(ref.scale_word("mental", 0))
        self.assertIsNone(ref.scale_word("mental", 9))
        self.assertIsNone(ref.scale_word("mental", True))

    def test_a_table_built_before_the_sites_and_the_encounters(self):
        """No `sites` object, no `encounters` object, null encounter keys: those answers are None and
        the rest is unchanged."""
        doc = briefs_doc()
        del doc["sites"], doc["encounters"]
        for row in doc["contracts"].values():
            row["encounter"] = None
        ref = self.ref(briefs=doc)
        self.assertTrue(ref.has_briefs())
        self.assertIsNone(ref.site_for("Gang_Eliminate_Agree", None))
        self.assertIsNone(ref.site_facts("Example_Cave_002"))
        self.assertIsNone(ref.brief("Guild_Bounty_Easy_01")["contract"]["encounter"])
        self.assertEqual(ref.family(FAM)["key"], FAM)
        # FW2a's own form: "sites": {} and "encounters": {}, the rows' keys null
        doc["sites"], doc["encounters"] = {}, {}
        ref = self.ref(briefs=doc)
        self.assertEqual(ref.site_for("Gang_Eliminate_Agree", None),
                         {"candidates": 2, "where": None, "own_people": None, "own_not_hostile": None})
        self.assertIsNone(ref.site_for("Gang_Eliminate_NoList", None))
        self.assertIsNone(ref.brief("Guild_Bounty_Easy_01")["contract"]["encounter"])
        doc["contracts"]["Guild_Bounty_Easy_01"]["encounter"] = "no-such-key"
        self.assertIsNone(self.ref(briefs=doc).brief("Guild_Bounty_Easy_01")["contract"]["encounter"])

    def test_two_rows_share_one_encounter_and_no_classes(self):
        ref = self.ref()
        a, b = ref.brief("Guild_Bounty_Easy_01"), ref.brief("Guild_Bounty_Medium_01")
        want = {"groups": [{"name": "Target", "ships": [1, 1], "faction": ["Criminal"], "class": ["VeryEasy", "Easy"],
                            "skill": [40, 60]}], "groups_more": 0}
        self.assertEqual(a["contract"]["encounter"], want)
        self.assertEqual(b["contract"]["encounter"], want)
        a["contract"]["encounter"]["groups"].clear()
        self.assertEqual(ref.brief("Guild_Bounty_Medium_01")["contract"]["encounter"], want, "a new dict each time")
        self.assertNotIn("classes", json.dumps(ref._brief_table().encounters, default=str), "never kept")
        self.assertNotIn("AI Example Fighter", json.dumps(ref.brief("Guild_Bounty_Easy_01")))

    def test_null_marks_and_two_pools_read_without_an_error(self):
        ref = self.ref()
        hard, medium = ref.brief("Guild_Bounty_Hard_01"), ref.brief("Guild_Bounty_Medium_01")
        self.assertIsNone(hard["contract"]["marks"])
        self.assertEqual(medium["contract"]["blueprints"],
                         [_bp("Example_Pool_A", 5, 1.0), _bp("Example_Pool_B", 12, 0.25)])
        self.assertEqual(hard["family"]["key"], FAM)

    def test_a_sub_row_answers_with_its_parents_figures(self):
        ref = self.ref()
        sub = ref.brief("Guild_Bounty_Easy_01_0")
        whole = ref.brief("Guild_Bounty_Easy_01")["contract"]
        self.assertEqual(sub["contract"], dict(whole, sub_of="Guild_Bounty_Easy_01"))
        self.assertIsNone(ref.brief("Guild_Bounty_Easy_0"), "nothing is inferred from a name")

    def test_the_slim_table_keeps_no_site_detail_and_reads_once(self):
        ref = self.ref()
        ref.family(FAM)
        ref.brief("Guild_Bounty_Easy_01")
        ref.site_for("Gang_Eliminate_Agree", None)
        self.assertEqual(ref.loaded.count("briefs"), 1)
        kept = json.dumps(refdata._thaw(ref._brief_table().sites["Example_Outpost_001"]))
        self.assertEqual(json.loads(kept), {"name": "Remote Outpost near ~mission(NearbyLocation)", "where": "indoors",
                                            "own": {"not_hostile": False}})
        self.assertNotIn("lookup", ref._brief_table().meta)


class FamilyLookups(TablesCase):
    def test_family_adds_key_shape_word_and_ladder_name(self):
        f = self.ref().family(FAM.upper())
        self.assertEqual((f["key"], f["shape_word"], f["ladder_name"]), (FAM, "Ship bounty", "Example Guild"))
        self.assertEqual(f["tiers"], {"Easy": 2, "Medium": 1, "Hard": 1, "VeryHard": 1})

    def test_two_keys_alike_under_norm_answer_only_to_their_own_spelling(self):
        doc = briefs_doc()
        doc["families"]["example-guild/ship-bounty/ship/law-ful"] = copy.deepcopy(doc["families"][FAM])
        ref = self.ref(briefs=doc)
        self.assertEqual(ref.family(FAM)["key"], FAM)
        self.assertEqual(ref.family("example-guild/ship-bounty/ship/law-ful")["key"],
                         "example-guild/ship-bounty/ship/law-ful")
        self.assertIsNone(ref.family(FAM.upper()), "ambiguous under norm: no answer")

    def test_ladder(self):
        ref = self.ref()
        self.assertEqual(ref.ladder("EXAMPLE-GUILD"), {"name": "Example Guild", "scope": "ExampleScope",
                                                       "ranks": ["Applicant", "Trainee", "Journeyman", "Tracker",
                                                                 "Hunter", "Master Hunter"]})
        self.assertIsNone(ref.ladder("no-such-ladder"))

    def test_family_span_up_to_hard(self):
        """`family_span` over the contracts at or below a tier, worked by hand: Easy (twice: a sub row is counted, as the builder
        counts it), Medium and Hard; not VeryHard, not the two with no tier word."""
        s = self.ref().family_span(FAM, "Hard")
        self.assertEqual(s["contracts"], 4)
        self.assertEqual(s["tiers"], {"Easy": 2, "Medium": 1, "Hard": 1})
        self.assertEqual(s["rank"], [0, 4])
        self.assertEqual(s["risk"], [3, 5])
        self.assertEqual(s["pay_kind"], ["calculated", "fixed"])
        self.assertEqual(s["pay"], [20000, 20000])
        self.assertEqual(s["blueprints"], {"pools": 2, "chance": [0.25, 1.0]}, "Example_Pool_A, on two rows, once")
        self.assertEqual(s["marks"], {"from_start": "all", "at_percent_left": None})
        self.assertEqual((s["escape"], s["has_deadline"]), ("none", "none"))
        self.assertEqual(s["up_to"], "Hard")
        self.assertEqual((s["key"], s["ladder"], s["giver"]), (FAM, "example-guild", "Example Guild"))

    def test_family_span_lower_and_whole(self):
        ref = self.ref()
        easy = ref.family_span(FAM, "Easy")
        self.assertEqual((easy["contracts"], easy["rank"], easy["risk"], easy["pay_kind"]),
                         (2, [0, 1], [3, 3], ["calculated"]))
        self.assertEqual(easy["blueprints"], {"pools": 1, "chance": [1.0, 1.0]})
        self.assertIsNone(easy["marks"], "no row of the part gives marks")
        whole = ref.family_span(FAM, None)
        self.assertEqual((whole["contracts"], whole["rank"], whole["risk"]), (7, [0, 5], [2, 6]))
        self.assertEqual(whole["blueprints"], {"pools": 3, "chance": [0.25, 1.0]})
        self.assertIsNone(ref.family_span(FAM, "Super"), "a tier the family lacks")
        self.assertIsNone(ref.family_span(FAM, "Intro"))
        self.assertIsNone(ref.family_span(FAM_GROUP, "Easy"))
        self.assertIsNone(ref.family_span(FAM, "hard"), "tier words are the table's own")


class SiteFor(TablesCase):
    """`site_for`."""

    def test_two_that_agree_give_the_facts(self):
        self.assertEqual(self.ref().site_for("Gang_Eliminate_Agree", None),
                         {"candidates": 2, "where": "indoors", "own_people": True, "own_not_hostile": False})

    def test_two_that_differ_give_none_and_count_two(self):
        self.assertEqual(self.ref().site_for("Gang_Eliminate_Differ", None),
                         {"candidates": 2, "where": None, "own_people": True, "own_not_hostile": None})

    def test_a_text_that_fits_one(self):
        ref = self.ref()
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Remote Outpost near Example Moon"),
                         {"candidates": 1, "where": "indoors", "own_people": True, "own_not_hostile": False}, "the filler fits any text")
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "EXAMPLE field"),
                         {"candidates": 1, "where": "open", "own_people": True, "own_not_hostile": True})
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Somewhere Else"),
                         {"candidates": 0, "where": None, "own_people": None, "own_not_hostile": None})
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Remote Outpost"),
                         {"candidates": 0, "where": None, "own_people": None, "own_not_hostile": None}, "the filler still needs its text")

    def test_a_null_list(self):
        self.assertIsNone(self.ref().site_for("Gang_Eliminate_NoList", None))

    def test_no_own_people_is_false_and_an_unread_faction_none(self):
        doc = briefs_doc()
        doc["sites"]["Example_Cave_002"]["own"] = None
        doc["sites"]["Example_Field_003"]["own"]["not_hostile"] = None
        ref = self.ref(briefs=doc)
        self.assertEqual(ref.site_facts("Example_Cave_002"), {"where": "indoors", "own_people": False, "own_not_hostile": False})
        self.assertEqual(ref.site_facts("Example_Field_003"), {"where": "open", "own_people": True, "own_not_hostile": None})

    def test_up_r63_own_people_agreed_over_the_candidates(self):
        """Stage TR1 (ruling U42): two candidates with `own` null give `own_people` False and
        `own_not_hostile` False; one null and one whose people are hostile give None and False; a site
        row without an `own` key gives None and None, and so does one whose `own` is not an object."""
        doc = briefs_doc()
        doc["sites"]["Example_Outpost_001"]["own"] = None
        doc["sites"]["Example_Cave_002"]["own"] = None
        self.assertEqual(self.ref(briefs=doc).site_for("Gang_Eliminate_Agree", None),
                         {"candidates": 2, "where": "indoors", "own_people": False, "own_not_hostile": False})
        doc = briefs_doc()
        doc["sites"]["Example_Cave_002"]["own"] = None              # Outpost_001's people are hostile
        self.assertEqual(self.ref(briefs=doc).site_for("Gang_Eliminate_Agree", None),
                         {"candidates": 2, "where": "indoors", "own_people": None, "own_not_hostile": False})
        for name, change in (("no own key", lambda s: s.pop("own")), ("own a list", lambda s: s.update(own=[1]))):
            with self.subTest(name):
                doc = briefs_doc()
                change(doc["sites"]["Example_Cave_002"])
                ref = self.ref(briefs=doc)
                self.assertEqual(ref.site_facts("Example_Cave_002"),
                                 {"where": "indoors", "own_people": None, "own_not_hostile": None})
                self.assertEqual(ref.site_for("Gang_Eliminate_Agree", "Example Cave"),
                                 {"candidates": 1, "where": "indoors", "own_people": None, "own_not_hostile": None})


def foot_table(words, no_list=0):
    """briefs_doc() with the foot family's two listed contracts naming len(`words`) invented sites (the
    fixture's own three stay, named by no contract), the i-th reading words[i] (None: unread), and the
    family's own counts to match (stage MIX)."""
    d = briefs_doc()
    keys = ["Example_Site_%03d" % i for i in range(len(words))]
    for k, w in zip(keys, words):
        d["sites"][k] = {"name": "Example Site " + k[-3:], "system": "Stanton", "setting": "surface", "types": [],
                         "where": w, "where_src": "hand" if w else None,
                         "own": {"groups": 1, "factions": {"Example Gang": 1}, "not_hostile": False}}
    d["contracts"]["Gang_Eliminate_Agree"]["sites"] = keys
    d["contracts"]["Gang_Eliminate_Differ"]["sites"] = keys[:1]
    d["families"][FAM_FOOT]["site"] = {"sites": len(words), "indoors": words.count("indoors"),
                                       "mixed": words.count("mixed"), "open": words.count("open"),
                                       "own_not_hostile": 0, "no_list": no_list}
    return d


def counted(indoors, mixed, open_, n):
    """The words of `n` sites: so many indoors, mixed and open, the rest unread."""
    return ["indoors"] * indoors + ["mixed"] * mixed + ["open"] * open_ + [None] * (n - indoors - mixed - open_)


# The site cell's texts (MX-R4, MIX.brief.md Part S step 3): (indoors, mixed, open, listed sites, text).
SITE_TEXTS = ((5, 0, 0, 37, "Indoors at 5 of 37 sites"),
              (0, 3, 0, 37, "Partly indoors at 3 of 37 sites"),
              (0, 0, 4, 37, "Open at 4 of 37 sites"),
              (5, 3, 0, 37, "Indoors at 5, partly at 3 of 37 sites"),
              (5, 0, 12, 37, "Indoors at 5, open at 12 of 37 sites"),
              (0, 3, 12, 37, "Partly indoors at 3, open at 12 of 37 sites"),
              (6, 13, 33, 54, "Indoors at 6, partly at 13, open at 33 of 54 sites"),
              (0, 0, 0, 37, "Site: ? (37 sites)"),
              (0, 0, 0, 0, "Site: ?"))


class PartlyIndoors(TablesCase):
    """Stage MIX (T468): a site's third word, "mixed" ("Partly indoors"): MX-R3 (`site_facts` passes it
    and answers None for any other word; `site_for` keeps its rule) and MX-R4 (the site cell's `mixed`
    flag and its seven texts, the four of before unchanged)."""

    def cell(self, words, no_list=0):
        doc = contracts_answer(self.ref(briefs=foot_table(words, no_list)))[0]
        return {r["key"]: r for r in doc["rows"]}[FAM_FOOT]["site"]

    def test_mx_r3_site_facts_passes_the_three_words_and_no_other(self):
        for word, want in (("mixed", "mixed"), ("indoors", "indoors"), ("open", "open"), ("underwater", None),
                           ("Mixed", None), ("partly", None), ("", None), (None, None), (3, None), (["mixed"], None)):
            with self.subTest(word=word):
                doc = briefs_doc()
                doc["sites"]["Example_Cave_002"]["where"] = word
                self.assertEqual(self.ref(briefs=doc).site_facts("Example_Cave_002"),
                                 {"where": want, "own_people": True, "own_not_hostile": False})
        self.assertEqual(refdata.SITE_WORDS, ("indoors", "open", "mixed"))

    def test_mx_r3_site_for_reads_a_word_only_when_every_candidate_has_it(self):
        """Agree lists Outpost_001 and Cave_002 (both indoors in the fixture), Differ Outpost_001 and
        Field_003 (open): every candidate "mixed" gives "mixed"; "mixed" beside "open" or beside
        "indoors" gives None (no rule merges two words); a text that picks the one mixed site gives it."""
        doc = briefs_doc()
        doc["sites"]["Example_Outpost_001"]["where"] = "mixed"
        doc["sites"]["Example_Cave_002"]["where"] = "mixed"
        ref = self.ref(briefs=doc)
        self.assertEqual(ref.site_for("Gang_Eliminate_Agree", None)["where"], "mixed")
        self.assertIsNone(ref.site_for("Gang_Eliminate_Differ", None)["where"], "mixed and open")
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Remote Outpost near Example Moon")["where"], "mixed")
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Example Field")["where"], "open")
        doc = briefs_doc()
        doc["sites"]["Example_Outpost_001"]["where"] = "mixed"
        ref = self.ref(briefs=doc)
        self.assertIsNone(ref.site_for("Gang_Eliminate_Agree", None)["where"], "mixed and indoors")
        self.assertEqual(ref.site_for("Gang_Eliminate_Agree", "Example Cave")["where"], "indoors")

    def test_mx_r4_the_nine_texts_to_the_character(self):
        """`site_text` directly and through the cell (each row's sites invented, the rest unread); rows
        1, 3, 5, 8 and 9 are the texts of before (stage FW3b), unchanged."""
        for indoors, mixed, open_, n, text in SITE_TEXTS:
            with self.subTest(text=text):
                self.assertEqual(catalogs.site_text(indoors, mixed, open_, n), text)
                got = self.cell(counted(indoors, mixed, open_, n))
                self.assertEqual((got["text"], got["sites"]), (text, number(n)))

    def test_mx_r4_the_mixed_flag(self):
        """`mixed` is worded as `indoors` and `open` are (`_flag_word`): all, some, none, and "?" where a
        member is unknown (an unlisted contract, an unread site, a word the service does not know) and no
        site reads "mixed"."""
        cases = ((["mixed", "mixed", "mixed"], 0, ("none", "all", "none"), "Partly indoors at 3 of 3 sites"),
                 (["mixed", "open"], 0, ("none", "some", "some"), "Partly indoors at 1, open at 1 of 2 sites"),
                 (["mixed", "mixed"], 1, ("?", "some", "?"), "Partly indoors at 2 of 2 sites"),
                 (["indoors", "mixed"], 2, ("some", "some", "?"), "Indoors at 1, partly at 1 of 2 sites"),
                 (["indoors", "open"], 0, ("some", "none", "some"), "Indoors at 1, open at 1 of 2 sites"),
                 (["indoors", "open"], 1, ("some", "?", "some"), "Indoors at 1, open at 1 of 2 sites"),
                 (["indoors", None], 0, ("some", "?", "?"), "Indoors at 1 of 2 sites"),
                 (["underwater", "open"], 0, ("?", "?", "some"), "Open at 1 of 2 sites"),
                 ([], 2, ("?", "?", "?"), "Site: ?"))
        for words, no_list, flags, text in cases:
            with self.subTest(words=words, no_list=no_list):
                got = self.cell(words, no_list)
                self.assertEqual((got["indoors"], got["mixed"], got["open"]), flags)
                self.assertEqual(got["text"], text)
                self.assertEqual(list(got), ["sites", "indoors", "mixed", "open", "own_not_hostile", "no_list", "text",
                                             "own_text"])

    def test_mx_r4_three_figure_counts_are_whole(self):
        """The longest of the seven with three-figure counts fits TEXT_CHARS uncut: 199, 199 and 199 of
        227 directly (the brief's case: a cell's counts never pass its sites), 333 of each of 999 through
        the cell."""
        text = catalogs.site_text(199, 199, 199, 227)
        self.assertEqual(text, "Indoors at 199, partly at 199, open at 199 of 227 sites")
        self.assertLessEqual(len(text), catalogs.TEXT_CHARS)
        got = self.cell(counted(333, 333, 333, 999))["text"]
        self.assertEqual(got, "Indoors at 333, partly at 333, open at 333 of 999 sites")
        self.assertLessEqual(len(got), catalogs.TEXT_CHARS)

    def test_mx_r4_a_card_carries_the_cell(self):
        ref = self.ref(briefs=foot_table(["indoors", "mixed", "open"]))
        card = catalogs.family_card(ref, FAM_FOOT)
        row = {r["key"]: r for r in contracts_answer(ref)[0]["rows"]}[FAM_FOOT]
        self.assertEqual(card["site"], row["site"])
        self.assertEqual((card["site"]["mixed"], card["site"]["text"]),
                         ("some", "Indoors at 1, partly at 1, open at 1 of 3 sites"))
        self.assertEqual(site_cell_disagreements([row], foot_table(["indoors", "mixed", "open"])["families"]), [])


class PayAndLaw(TablesCase):
    """The pay estimate's lookup, and `infraction`."""

    def test_the_figure_when_the_change_numbers_agree(self):
        ref = self.ref(pay=PAY)
        self.assertEqual(ref.pay_estimate("Guild_Bounty_Easy_01"), 15000)
        self.assertEqual(ref.pay_estimate("Guild_Bounty_Easy_01_0"), 15000, "a sub row takes its parent's")
        self.assertIsNone(ref.pay_estimate("Guild_Bounty_VeryHard_01"))
        self.assertEqual(ref.pay_source(), {"source": "SCMDB", "fetched": "2026-12-05"})

    def test_none_when_missing_malformed_or_of_another_change(self):
        other = copy.deepcopy(PAY)
        other["_meta"]["change"] = "13000000"
        no_day = copy.deepcopy(PAY)
        no_day["_meta"]["fetched"] = "Dec 5"
        for name, kw in (("missing", {}), ("not JSON", {"pay": b'{"_meta": '}), ("an array", {"pay": b"[]"}),
                         ("pay not an object", {"pay": dict(PAY, pay=[15000])}),
                         ("no _meta", {"pay": {"pay": PAY["pay"]}}), ("another change", {"pay": other}),
                         ("no day", {"pay": no_day}), ("contracts.json missing", {"pay": PAY, "change": None})):
            with self.subTest(name):
                ref = self.ref(**kw)
                self.assertIsNone(ref.pay_estimate("Guild_Bounty_Easy_01"))
                self.assertIsNone(ref.pay_source())

    def test_bad_figures_are_no_estimate(self):
        pay = copy.deepcopy(PAY)
        pay["pay"].update({"Guild_Bounty_Hard_01": True, "Guild_Bounty_Extra_01": -5, "Guild_Bounty_Extra_02": "9"})
        ref = self.ref(pay=pay)
        for k in ("Guild_Bounty_Hard_01", "Guild_Bounty_Extra_01", "Guild_Bounty_Extra_02"):
            self.assertIsNone(ref.pay_estimate(k), k)

    def test_infraction(self):
        ref = self.ref(law=LAW)
        self.assertEqual(ref.infraction("ASSAULT"), {"name": "Assault", "felony": False, "fine_x": 1.5, "lifetime": 1})
        self.assertIsNone(ref.infraction("Trespass"))
        self.assertIsNone(self.ref().infraction("Assault"), "no law.json")


# ---------------------------------------------------------------------------- the contract catalog

NUMBER_KEYS = ("rank_min", "worst", "value")      # the figures a row holds as values


def loose_numbers(obj, path=""):
    """Every number in `obj` not under one of NUMBER_KEYS, with where it is."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                if k not in NUMBER_KEYS:
                    out.append("%s.%s" % (path, k))
            else:
                out += loose_numbers(v, "%s.%s" % (path, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append("%s[%d]" % (path, i))
            else:
                out += loose_numbers(v, "%s[%d]" % (path, i))
    return out


def site_cell_disagreements(doc_rows, families):
    """The site cell's agreement (ruling U44), worked out here from the family records: for every family
    whose `site` is not null, the catalog's cell against the family's own counts. `sites` is
    number(site.sites); `no_list` the family's in words (null for 0, "?" when not a whole number from
    0 up); for each fact the word is "all" only if its count equals `sites` and `no_list` is 0,
    "some" exactly when the count is above 0 and the word is not "all", and "none" or "?" exactly
    when the count is 0; a fact's count that is not a whole number disagrees (stage MIX: `mixed` is
    checked as `indoors` and `open` are). [(family key, what disagrees)], empty when all agree."""
    cells = {r["key"]: r["site"] for r in doc_rows}
    out = []
    for key, fam in families.items():
        site = fam.get("site")
        if site is None or key not in cells:
            continue
        cell = cells[key]
        if cell is None:
            out.append((key, "no cell"))
            continue
        nl = site.get("no_list")
        whole = type(nl) is int and nl >= 0
        if cell["sites"] != number(site.get("sites")):
            out.append((key, "sites"))
        if cell["no_list"] != ((number(nl) if nl else None) if whole else "?"):
            out.append((key, "no_list"))
        for fact in ("indoors", "mixed", "open", "own_not_hostile"):
            count, word = site.get(fact), cell[fact]
            if type(count) is not int:
                out.append((key, fact))
            elif (word == "all" and not (count == site.get("sites") and whole and nl == 0)
                    or (word == "some") != (count > 0 and word != "all")
                    or (word in ("none", "?")) != (count == 0)):
                out.append((key, fact))
    return out


class ContractCatalog(TablesCase):
    def rows(self, **kw):
        doc = contracts_answer(self.ref(**kw))[0]
        return doc, {r["key"]: r for r in doc["rows"]}

    def test_a_row_worded(self):
        doc, rows = self.rows()
        r = rows[FAM]
        self.assertEqual(r, {
            "key": FAM, "pickable": True, "giver": "Example Guild", "shape": "Ship bounty", "view": "combat",
            "setting": "Ship", "law": "Lawful", "contracts": "7", "systems": "Stanton",
            "rank": "Applicant to Master Hunter", "rank_min": 0,
            "tiers": [{"tier": "Easy", "word": "Easy", "contracts": "2", "group": "none"},
                      {"tier": "Medium", "word": "Medium", "contracts": "1", "group": "none"},
                      {"tier": "Hard", "word": "Hard", "contracts": "1", "group": "none"},
                      {"tier": "VeryHard", "word": "Very hard", "contracts": "1", "group": "none"}],
            "solo": {"text": "Step three", "worst": 3}, "group": "none", "group_text": None, "group_tone": None, "risk": {"text": "Likely to die", "worst": 6},
            "site": None, "marks": "From the start", "window": None, "rep": "+25 to +250",
            "pay": "20,000 to 90,000 aUEC", "pay_from": "record", "blueprints": "3 pools, 25 to 100%",
            "harm": None,
            "taken": None, "taken_at": [], "guild": None})     # T1076: a table that knows no boards (test_taken.py)
        self.assertIsNone(doc["est_from"], "no estimate loaded")
        self.assertEqual(doc["filters"], {"view": ["combat", "cargo", "mission"], "setting": ["Ship", "On foot"],
                                          "law": ["Lawful", "Unlawful"], "taken": [], "system": ["Pyro", "Stanton"]})
        self.assertEqual((doc["schema"], len(doc["rows"])), (1, 5))

    def test_the_other_cells(self):
        _doc, rows = self.rows()
        mixed, none, foot = rows[FAM_MIXED], rows[FAM_NONE], rows[FAM_FOOT]
        self.assertEqual((mixed["window"], mixed["setting"], mixed["rank"], mixed["rank_min"]),
                         ("Delivery window on some", None, None, None))
        self.assertEqual(mixed["solo"], {"text": "Not soloable", "worst": 7})
        self.assertEqual((none["giver"], none["law"], none["rep"], none["pay"], none["pay_from"], none["blueprints"]),
                         (None, None, None, None, None, None))
        self.assertEqual(foot["site"], {"sites": "3", "indoors": "some", "mixed": "?", "open": "some", "own_not_hostile": "some",
                                        "no_list": "1", "text": "Indoors at 2, open at 1 of 3 sites",
                                        "own_text": "The site's own people are not hostile by default at 1 of 3 sites"})

    def test_group_content_is_listed_last(self):
        """A to Z by giver (none last), then the family whose every contract is at step 7;
        a family with one contract at 7 (worst 7) is not group content."""
        doc, _rows = self.rows()
        self.assertEqual([r["key"] for r in doc["rows"]], [FAM_FOOT, FAM, FAM_MIXED, FAM_NONE, FAM_GROUP])
        doc2 = briefs_doc()
        doc2["contracts"]["Aardvark_Defend_02"]["mental"] = 6
        self.assertEqual(contracts_answer(self.ref(briefs=doc2))[0]["rows"][0]["key"], FAM_GROUP)

    def test_group_marks(self):
        """Ruling U38: `group`, `group_text` and each tier's `group` over the record's
        ratings on the mental, risk and skill scales; group content (`group` "all") last."""
        def marks(doc_rows, key):
            r = {x["key"]: x for x in doc_rows}[key]
            return r["group"], r["group_text"], [(t["tier"], t["group"]) for t in r["tiers"]]
        doc, rows = self.rows()
        keys = [r["key"] for r in doc["rows"]]
        # 1. every row rated and at 7: all, last
        self.assertEqual(marks(doc["rows"], FAM_GROUP), ("all", "2 of 2 not soloable", [("Super", "all")]))
        self.assertEqual(keys[-1], FAM_GROUP)
        # 2. one row at 7, the other rated lower: some, not last; the tier holding it alone "all"
        self.assertEqual(marks(doc["rows"], FAM_MIXED), ("some", "1 of 2 not soloable", [("Easy", "none"), ("Super", "all")]))
        self.assertEqual(rows[FAM_MIXED]["solo"]["worst"], 7)
        self.assertNotEqual(keys[-1], FAM_MIXED)
        # 3. all rated on the three scales, none at 7
        fam_none = ("none", None, [("Easy", "none"), ("Medium", "none"), ("Hard", "none"), ("VeryHard", "none")])
        self.assertEqual(marks(doc["rows"], FAM), fam_none)
        # 4. none at 7 and a row unrated; no row rated (solo null)
        self.assertEqual(marks(doc["rows"], FAM_FOOT), ("?", None, []))
        self.assertEqual((marks(doc["rows"], FAM_NONE), rows[FAM_NONE]["solo"]), (("?", None, []), None))

        def answer(d):
            ref = self.ref(briefs=d)
            return contracts_answer(ref)[0]["rows"], ref

        def changed(**fields):
            """The fixture with rows changed: internal=<a mental> or internal={field: value, ...}."""
            d = briefs_doc()
            for internal, v in fields.items():
                d["contracts"][internal].update(v if isinstance(v, dict) else {"mental": v})
            return answer(d)
        # 5 and 6: one at 7, the other null: some, never all, no longer last
        with self.subTest(case='one at 7, the other null'):
            got = changed(Aardvark_Defend_02=None)[0]
            self.assertEqual(marks(got, FAM_GROUP), ("some", "1 of 2 not soloable, 1 not rated", [("Super", "some")]))
            self.assertNotEqual(got[-1]["key"], FAM_GROUP)
        # 6. the lower row of case 2 at 7: all, last (after FAM_GROUP, A to Z)
        with self.subTest(case='the lower row at 7'):
            got = changed(Zed_Haul_02=7)[0]
            self.assertEqual(marks(got, FAM_MIXED), ("all", "2 of 2 not soloable", [("Easy", "all"), ("Super", "all")]))
            self.assertEqual([r["key"] for r in got[-2:]], [FAM_GROUP, FAM_MIXED])
        # 6. a bool, a text and a float are no rating: on a row of FAM (rated throughout, nothing at 7),
        # where reading one as a rating would give "none" (True as 1) or "some" ("7" or 7.0 as 7)
        hard_unrated = ("?", None, [("Easy", "none"), ("Medium", "none"), ("Hard", "?"), ("VeryHard", "none")])
        for m in (True, "7", 7.0):
            with self.subTest(mental=m):
                got, ref = changed(Guild_Bounty_Hard_01=m)
                self.assertEqual(marks(got, FAM), hard_unrated)
                self.assertEqual((ref.family_group(FAM)["unrated"], ref.family_group(FAM)["at"]), (1, 0))
        # 6b. the three scales (FW3b): one of mental, risk and skill at 7 is enough, whatever the others hold
        hard_at = ("some", "1 of 7 not soloable", [("Easy", "none"), ("Medium", "none"), ("Hard", "all"), ("VeryHard", "none")])
        for fields in ({"mental": 6, "risk": 7}, {"mental": 6, "skill": 7}, {"mental": 3, "risk": 3, "skill": 7},
                       {"mental": 7, "risk": None}, {"mental": 7, "risk": 8}, {"mental": None, "skill": 7},
                       {"mental": 0, "risk": 7, "skill": "x"}):
            with self.subTest(**{k: repr(v) for k, v in fields.items()}):
                self.assertEqual(marks(changed(Guild_Bounty_Hard_01=fields)[0], FAM), hard_at)
        # with none at 7, any of the three no rating (null, a bool, a text, a float, a 0, an 8 or a
        # -1: the scales' eighth word is no rating) makes the row unrated: "?", never "none"
        for scale in ("mental", "risk", "skill"):
            for v in (None, True, "5", "7", 5.0, 7.0, 0, 8, -1):
                with self.subTest(scale=scale, value=repr(v)):
                    fields = {"mental": 5, "risk": 5, "skill": 5}
                    fields[scale] = v
                    got, ref = changed(Guild_Bounty_Hard_01=fields)
                    self.assertEqual(marks(got, FAM), hard_unrated)
                    self.assertEqual(ref.family_group(FAM)["unrated"], 1)
        # the knowledge scale is not read: its step 7 names no group
        with self.subTest(case='knowledge 7 alone'):
            self.assertEqual(marks(changed(Guild_Bounty_Hard_01={"knowledge": 7})[0], FAM), fam_none)
        # a family of one row at risk 7 (its mental step 3): all, listed last; solo.worst decides nothing
        with self.subTest(case='one row at risk 7'):
            d = briefs_doc()
            d["families"][FAM_RISK] = _family("Zulu Co", "defend", "ship", None, None, {"Medium": 1}, contracts=1,
                                              mental=[3, 3], risk=[7, 7], rank=None, rep=None)
            d["contracts"]["Zulu_Defend_01"] = _row(FAM_RISK, "Medium", mental=3, risk=7)
            got, _ref = answer(d)
            self.assertEqual(marks(got, FAM_RISK), ("all", "1 of 1 not soloable", [("Medium", "all")]))
            self.assertEqual([r["key"] for r in got[-2:]], [FAM_GROUP, FAM_RISK])
            self.assertEqual({r["key"]: r for r in got}[FAM_RISK]["solo"], {"text": "Step three", "worst": 3})
        # one row at 7 and three unrated among twelve: the share says the unrated ones
        with self.subTest(case='twelve rows'):
            d = briefs_doc()
            d["families"][FAM_TWELVE] = _family("Yak Co", "defend", "ship", None, None, {}, contracts=12, rank=None, rep=None)
            for i in range(12):
                d["contracts"]["Yak_Defend_%02d" % i] = _row(FAM_TWELVE, mental=4, risk=4)
            d["contracts"]["Yak_Defend_00"]["skill"] = 7
            d["contracts"]["Yak_Defend_01"]["risk"] = None
            d["contracts"]["Yak_Defend_02"]["mental"] = None
            d["contracts"]["Yak_Defend_03"]["skill"] = 8
            got, ref = answer(d)
            self.assertEqual(marks(got, FAM_TWELVE), ("some", "1 of 12 not soloable, 3 not rated", []))
            self.assertEqual(ref.family_group(FAM_TWELVE), {"of": 12, "at": 1, "unrated": 3, "tiers": {}})
        # a tier with another row beside the step-7 one: some
        with self.subTest(case='a tier with another row'):
            d = briefs_doc()
            d["contracts"]["Zed_Haul_03"] = _row(FAM_MIXED, "Super", mental=3)
            d["families"][FAM_MIXED]["tiers"] = {"Easy": 1, "Super": 2}
            got = contracts_answer(self.ref(briefs=d))[0]["rows"]
            self.assertEqual(marks(got, FAM_MIXED), ("some", "1 of 3 not soloable", [("Easy", "none"), ("Super", "some")]))

    def test_family_group(self):
        """Ruling U38 point 3: over exactly the rows family_span covers, by hand."""
        ref = self.ref()
        g = ref.family_group(FAM, "Hard")
        self.assertEqual(g, {"of": 4, "at": 0, "unrated": 0,
                             "tiers": {"Easy": {"of": 2, "at": 0, "unrated": 0}, "Medium": {"of": 1, "at": 0, "unrated": 0},
                                       "Hard": {"of": 1, "at": 0, "unrated": 0}}})
        self.assertEqual(g["of"], ref.family_span(FAM, "Hard")["contracts"])
        self.assertEqual(ref.family_group(FAM)["of"], 7, "the two with no tier word count in the top figures")
        self.assertEqual(ref.family_group(FAM_FOOT), {"of": 3, "at": 0, "unrated": 1, "tiers": {}})
        self.assertEqual(ref.family_group(FAM_MIXED, "Easy"), {"of": 1, "at": 0, "unrated": 0,
                                                               "tiers": {"Easy": {"of": 1, "at": 0, "unrated": 0}}})
        self.assertIsNone(ref.family_group("no/such/family/-"))
        self.assertIsNone(ref.family_group(FAM, "Super"))
        # the three scales, by hand, over a part cut by up_to: Hard at risk 7, Medium unrated by its
        # skill; VeryHard (unrated) and a row with no tier word (at skill 7) above the cut
        d = briefs_doc()
        d["contracts"]["Guild_Bounty_Hard_01"]["risk"] = 7
        d["contracts"]["Guild_Bounty_Medium_01"]["skill"] = None
        d["contracts"]["Guild_Bounty_VeryHard_01"]["risk"] = 0
        d["contracts"]["Guild_Bounty_Extra_01"]["skill"] = 7
        ref = self.ref(briefs=d)
        self.assertEqual(ref.family_group(FAM, "Hard"), {
            "of": 4, "at": 1, "unrated": 1,
            "tiers": {"Easy": {"of": 2, "at": 0, "unrated": 0}, "Medium": {"of": 1, "at": 0, "unrated": 1},
                      "Hard": {"of": 1, "at": 1, "unrated": 0}}})
        self.assertEqual(ref.family_group(FAM, "Medium"), {
            "of": 3, "at": 0, "unrated": 1,
            "tiers": {"Easy": {"of": 2, "at": 0, "unrated": 0}, "Medium": {"of": 1, "at": 0, "unrated": 1}}})
        whole = ref.family_group(FAM)
        self.assertEqual((whole["of"], whole["at"], whole["unrated"], whole["tiers"]["VeryHard"]),
                         (7, 2, 2, {"of": 1, "at": 0, "unrated": 1}))
        self.assertEqual((catalogs.group_word(0, 0, 0), catalogs.group_word(3, 3, 0), catalogs.group_word(3, 1, 2),
                          catalogs.group_word(3, 0, 0), catalogs.group_word(3, 0, 1)), ("?", "all", "some", "none", "?"))
        self.assertEqual((catalogs.group_text(41, 5, 0), catalogs.group_text(1234, 1234, 0), catalogs.group_text(9, 0, 0),
                          catalogs.group_text(9, 0, 3), catalogs.group_text(12, 1, 3), catalogs.group_text(2345, 1, 1234)),
                         ("5 of 41 not soloable", "1,234 of 1,234 not soloable", None, None,
                          "1 of 12 not soloable, 3 not rated", "1 of 2,345 not soloable, 1,234 not rated"))

    def test_the_site_cells_unlisted_contracts(self):
        """Ruling U44: the family's own `site.no_list` contracts are unknown members of each
        of the three facts, worded in `no_list` (null for 0), and never counted from the rows (the
        unlisted row of the fixture stays in every case); a family whose `site` is not null and whose
        contracts name no site has a cell of three "?"; the cell is null only for a `site` null."""
        def cell(site, lists):
            d = briefs_doc()
            d["families"][FAM_FOOT]["site"] = site
            for internal, sites in lists.items():
                d["contracts"][internal]["sites"] = sites
            doc = contracts_answer(self.ref(briefs=d))[0]
            return doc, {r["key"]: r for r in doc["rows"]}
        one = {"Gang_Eliminate_Agree": ["Example_Cave_002"], "Gang_Eliminate_Differ": ["Example_Cave_002"]}
        field = {"Gang_Eliminate_Agree": ["Example_Field_003"], "Gang_Eliminate_Differ": None}
        none = {"Gang_Eliminate_Agree": None, "Gang_Eliminate_Differ": None}
        cave_site = {"sites": 1, "indoors": 1, "mixed": 0, "open": 0, "own_not_hostile": 0}
        # one listed site, indoors, with no people of its own who are not hostile
        got = cell(dict(cave_site, no_list=1), one)[1][FAM_FOOT]["site"]
        self.assertEqual(got, {"sites": "1", "indoors": "some", "mixed": "?", "open": "?", "own_not_hostile": "?", "no_list": "1",
                               "text": "Indoors at 1 of 1 sites", "own_text": "The site's own people: ?"})
        got = cell(dict(cave_site, no_list=0), one)[1][FAM_FOOT]["site"]
        self.assertEqual(got, {"sites": "1", "indoors": "all", "mixed": "none", "open": "none", "own_not_hostile": "none", "no_list": None,
                               "text": "Indoors at 1 of 1 sites", "own_text": None})
        # one listed site in the open whose people are not hostile
        field_site = {"sites": 1, "indoors": 0, "mixed": 0, "open": 1, "own_not_hostile": 1}
        got = cell(dict(field_site, no_list=0), field)[1][FAM_FOOT]["site"]
        self.assertEqual((got["indoors"], got["open"], got["own_not_hostile"], got["no_list"]), ("none", "all", "all", None))
        got = cell(dict(field_site, no_list=2), field)[1][FAM_FOOT]["site"]
        self.assertEqual((got["indoors"], got["open"], got["own_not_hostile"], got["no_list"]), ("?", "some", "some", "2"))
        self.assertEqual(cell(dict(field_site, no_list=1234), field)[1][FAM_FOOT]["site"]["no_list"], "1,234")
        # a family whose site is null, beside rows whose lists are null or not: no cell
        got = cell(None, {})[1]
        self.assertEqual((got[FAM_FOOT]["site"], got[FAM]["site"]), (None, None))
        # no listed site at all: a cell of three "?", unlisted contracts or none (no member is "?")
        self.assertEqual(cell({"sites": 0, "no_list": 3}, none)[1][FAM_FOOT]["site"],
                         {"sites": "0", "indoors": "?", "mixed": "?", "open": "?", "own_not_hostile": "?", "no_list": "3", "text": "Site: ?",
                          "own_text": "The site's own people: ?"})
        self.assertEqual(cell({"sites": 0, "no_list": 0}, none)[1][FAM_FOOT]["site"],
                         {"sites": "0", "indoors": "?", "mixed": "?", "open": "?", "own_not_hostile": "?", "no_list": None, "text": "Site: ?",
                          "own_text": "The site's own people: ?"})
        # a no_list missing or malformed: one unknown member, worded "?": neither "all" nor "none"
        missing = {"sites": "1", "indoors": "some", "mixed": "?", "open": "?", "own_not_hostile": "?", "no_list": "?",
                   "text": "Indoors at 1 of 1 sites", "own_text": "The site's own people: ?"}
        self.assertEqual(cell(dict(cave_site), one)[1][FAM_FOOT]["site"], missing)
        for bad in (None, -1, True, False, "2", 1.5, [1]):
            with self.subTest(no_list=bad):
                self.assertEqual(cell(dict(cave_site, no_list=bad), one)[1][FAM_FOOT]["site"], missing)
        for bad_site in ("broken", True, []):
            with self.subTest(site=bad_site):
                self.assertEqual(cell(bad_site, one)[1][FAM_FOOT]["site"], missing)
        self.assertEqual((catalogs._flag_word(0, 0, 0), catalogs._flag_word(0, 0, 2), catalogs._flag_word(0, 1, 2),
                          catalogs._flag_word(2, 0, 2), catalogs._flag_word(1, 1, 2)), ("?", "none", "?", "all", "some"))

    def test_the_site_cell_agrees_with_the_family_counts_on_the_fixture(self):
        """The site cell's agreement check (`site_cell_disagreements`, which the real table runs once FW2b
        fills it) holds on the fixture, and finds a family count or a no_list that disagrees."""
        doc = contracts_answer(self.ref())[0]
        families = briefs_doc()["families"]
        self.assertEqual(site_cell_disagreements(doc["rows"], families), [])
        for change, want in ((("indoors", 0), "indoors"), (("open", 0), "open"), (("own_not_hostile", 0), "own_not_hostile"),
                             (("sites", 4), "sites"), (("no_list", 0), "no_list"), (("mixed", 1), "mixed"),
                             (("mixed", None), "mixed")):
            with self.subTest(change=change):
                fams = copy.deepcopy(families)
                fams[FAM_FOOT]["site"][change[0]] = change[1]
                self.assertIn((FAM_FOOT, want), site_cell_disagreements(doc["rows"], fams))
        fams = copy.deepcopy(families)
        fams[FAM]["site"] = {"sites": 0, "no_list": 0}
        self.assertIn((FAM, "no cell"), site_cell_disagreements(doc["rows"], fams))
        # "all" said where the family counts fewer sites with the fact than it has sites
        d = briefs_doc()
        d["families"][FAM_FOOT]["site"] = {"sites": 1, "indoors": 1, "mixed": 0, "open": 0, "own_not_hostile": 0, "no_list": 0}
        d["contracts"]["Gang_Eliminate_Agree"]["sites"] = ["Example_Cave_002"]
        d["contracts"]["Gang_Eliminate_Differ"]["sites"] = None
        doc = contracts_answer(self.ref(briefs=d))[0]
        self.assertEqual(site_cell_disagreements(doc["rows"], d["families"]), [])
        d["families"][FAM_FOOT]["site"]["sites"] = 2
        self.assertIn((FAM_FOOT, "indoors"), site_cell_disagreements(doc["rows"], d["families"]))

    def test_est_before_every_estimate_and_never_before_a_record(self):
        """With pay.json loaded, a family with an estimate in its span says "est." and the
        table names the source and its day; a family of record figures only never says "est."; a
        family whose two ends are the record's with an estimate between them says "est." too."""
        doc, rows = self.rows(pay=PAY)
        # Easy 15,000 (est.), its sub row the same, Medium 20,000 (the record's, not the est. 1), Hard
        # 45,000 (est.), VeryHard 90,000 (the record's), the two with no tier: nothing
        self.assertEqual(rows[FAM]["pay"], "est. 15,000 to 90,000 aUEC")
        self.assertEqual(rows[FAM]["pay_from"], "estimate")
        self.assertEqual((rows[FAM_MIXED]["pay"], rows[FAM_MIXED]["pay_from"]), ("33,250 aUEC", "record"))
        self.assertEqual(doc["est_from"], "SCMDB, Dec 5")
        for r in doc["rows"]:
            if r["pay"] is not None:
                self.assertEqual(r["pay"].startswith("est. "), r["pay_from"] == "estimate", r["key"])
                self.assertEqual(r["pay"].count("est."), 1 if r["pay_from"] == "estimate" else 0)
        # no estimate shown: no est_from, even with pay.json loaded
        quiet = copy.deepcopy(PAY)
        quiet["pay"] = {"Guild_Bounty_VeryHard_01": 5}
        doc, rows = self.rows(pay=quiet)
        self.assertIsNone(doc["est_from"])
        self.assertEqual(rows[FAM]["pay_from"], "record", "a record's figure wins over an estimate")
        other = copy.deepcopy(PAY)
        other["_meta"]["change"] = "1"
        self.assertIsNone(self.rows(pay=other)[0]["est_from"], "another build's estimates are not used")
        # the two ends the record's and an estimate between them: still "est." (ruling U39), not a
        # span worded by its ends alone
        d = briefs_doc()
        d["families"][FAM_SPAN] = _family("Example Guild", "haul-a-b", "ship", True, "example-guild",
                                          {"Easy": 1, "Medium": 1, "Hard": 1}, contracts=3, pay=[10000, 90000],
                                          pay_kind=["calculated", "fixed"], view="cargo")
        d["contracts"]["Guild_Haul_Easy_01"] = _row(FAM_SPAN, "Easy", pay=10000, pay_kind="fixed")
        d["contracts"]["Guild_Haul_Medium_01"] = _row(FAM_SPAN, "Medium")
        d["contracts"]["Guild_Haul_Hard_01"] = _row(FAM_SPAN, "Hard", pay=90000, pay_kind="fixed")
        between = copy.deepcopy(PAY)
        between["pay"]["Guild_Haul_Medium_01"] = 40000
        rows = self.rows(briefs=d, pay=between)[1]
        self.assertEqual((rows[FAM_SPAN]["pay"], rows[FAM_SPAN]["pay_from"]), ("est. 10,000 to 90,000 aUEC", "estimate"))

    def test_no_number_left_unworded(self):
        """Every number of a row is a `rank_min`, a `worst` or a `value`."""
        doc = contracts_answer(self.ref(pay=PAY))[0]
        self.assertEqual(loose_numbers(doc["rows"]), [])
        self.assertEqual(loose_numbers({"x": 1, "rank_min": 0, "y": [2]}), [".x", ".y[0]"], "the walk finds them")

    def test_a_brief_table_that_judges_nothing(self):
        for briefs in (b"", b"[]", b'{"contracts": {}}'):
            with self.subTest(briefs=briefs):
                with self.assertRaises(catalogs.TableError):
                    catalogs.build_contracts(self.tables(briefs=briefs).ref())

    def test_the_rev_follows_the_content(self):
        a = contracts_answer(self.ref())
        b = contracts_answer(self.ref())
        self.assertEqual(a[2], b[2], "the same tables, the same rev")
        self.assertRegex(a[2], r"^[0-9a-f]{12}$")
        self.assertEqual(a[0]["rev"], a[2])
        doc = briefs_doc()
        doc["families"][FAM]["rep"] = [25, 300]
        self.assertNotEqual(contracts_answer(self.ref(briefs=doc))[2], a[2])
        doc = briefs_doc()
        doc["_meta"]["generated"] = "2026-12-06"
        self.assertEqual(contracts_answer(self.ref(briefs=doc))[2], a[2], "what the catalog does not show moves nothing")


# ---------------------------------------------------------------------------- the goods catalog

class GoodsCatalog(TablesCase):
    def test_buy_sell_margin(self):
        """The goods' buy, worked by hand: Titanium's lowest dated buy is 7,100 at two places (the newer day
        wins); its highest dated sell 9,400 (the 9,999 has no day, -5 and True are no figure)."""
        doc = goods_answer(self.ref(prices=PRICES))[0]
        rows = {r["key"]: r for r in doc["rows"]}
        self.assertEqual(sorted(rows), ["Distilled Spirits", "Gold", "Titanium"], "Nothing Here has no price")
        ti = rows["Titanium"]
        self.assertEqual(ti["buy"], {"price": "7,100", "at": "example-outpost", "system": "Stanton", "date": "Dec 2",
                                     "value": 7100})
        self.assertEqual(ti["sell"], {"price": "9,400", "at": "example-city", "system": "Stanton", "date": "Nov 26",
                                      "value": 9400})
        self.assertEqual(ti["margin"], {"text": "+2,300 a SCU", "value": 2300})
        self.assertEqual(ti["at"], {"example-city": {"buy": None, "sell": "9,400", "sell_date": "Nov 26"},
                                    "example-outpost": {"buy": "7,100", "sell": None, "buy_date": "Dec 2"},
                                    "example-yard": {"buy": "7,100", "sell": "9,000", "buy_date": "Nov 20",
                                                     "sell_date": "Nov 20"}})
        self.assertEqual((ti["pickable"], ti["legal"]), (True, None))
        self.assertNotIn("margin", rows["Gold"])
        self.assertIsNone(rows["Gold"]["buy"])
        self.assertNotIn("margin", rows["Distilled Spirits"])
        self.assertIsNone(rows["Distilled Spirits"]["sell"])
        self.assertEqual(doc["prices_from"], "UEX, newest Dec 3")
        self.assertEqual(loose_numbers(doc["rows"]), [])

    def test_the_lowest_buy_and_the_highest_sell_of_different_figures(self):
        """The goods' buy with figures that differ (review F1): of two dated buys the lower wins whatever
        their order or days, of two dated sells the higher."""
        prices = {"commodities": {"Iron": {"rows": [_price("place-a", 900, 400, "2026-12-03"),
                                                    _price("place-b", 700, 1200, "2026-11-30"),
                                                    _price("place-c", 800, 1100, "2026-12-01")]}}}
        row = goods_answer(self.ref(prices=prices))[0]["rows"][0]
        self.assertEqual((row["buy"]["value"], row["buy"]["at"], row["buy"]["price"]), (700, "place-b", "700"))
        self.assertEqual((row["sell"]["value"], row["sell"]["at"], row["sell"]["price"]), (1200, "place-b", "1,200"))
        self.assertEqual(row["margin"], {"text": "+500 a SCU", "value": 500})

    def test_a_negative_margin_is_signed(self):
        prices = {"commodities": {"Iron": {"rows": [_price("a", 900, None, "2026-12-01"), _price("b", None, 400, "2026-12-01")]}}}
        row = goods_answer(self.ref(prices=prices))[0]["rows"][0]
        self.assertEqual(row["margin"], {"text": "-500 a SCU", "value": -500})

    def test_place_names_from_the_place_table(self):
        class Names:
            def place_short(self, place):
                return {"example-city": "Example City"}.get(place)

            def place_name(self, place):
                return None
        row = {r["key"]: r for r in goods_answer(self.ref(prices=PRICES), Names())[0]["rows"]}["Titanium"]
        self.assertEqual((row["sell"]["at"], row["buy"]["at"]), ("Example City", "example-outpost"))

    def test_places_are_named_by_the_ore_catalogs_rule(self):
        """Review T379 N4 (T387): a price's `at` is `catalog.place_text`'s, as the ore catalog and every
        card name a place: the short name, else the name (a short name that cleans to nothing gives
        way to it), else the key, each cleaned; null when all of them clean to nothing."""
        class Names:
            def place_short(self, place):
                return {"example-city": "\N{RIGHT-TO-LEFT OVERRIDE}\x07", "example-outpost": "Out\x07post"}.get(place)

            def place_name(self, place):
                return {"example-city": "Example City \x07Long Name"}.get(place)
        row = {r["key"]: r for r in goods_answer(self.ref(prices=PRICES), Names())[0]["rows"]}["Titanium"]
        self.assertEqual((row["sell"]["at"], row["buy"]["at"]), ("Example City Long Name", "Outpost"))
        for key in ("\N{ZERO WIDTH SPACE}\N{ZERO WIDTH NO-BREAK SPACE}", "\x07 \N{RIGHT-TO-LEFT OVERRIDE}"):
            with self.subTest(key=key):
                prices = {"commodities": {"Iron": {"rows": [_price(key, 900, 1200, "2026-12-01")]}}}
                row = goods_answer(self.ref(prices=prices), Names())[0]["rows"][0]
                self.assertEqual((row["buy"]["at"], row["sell"]["at"], row["sell"]["price"]), (None, None, "1,200"))

    def test_no_price_table(self):
        for prices in (None, b"{", b"[]"):
            with self.subTest(prices=prices):
                doc = goods_answer(self.ref(prices=prices))[0]
                self.assertEqual((doc["rows"], doc["prices_from"], doc["schema"]), ([], None, 1))

    def test_the_rev_follows_the_content(self):
        a = goods_answer(self.ref(prices=PRICES))[2]
        self.assertEqual(goods_answer(self.ref(prices=PRICES))[2], a)
        p = copy.deepcopy(PRICES)
        p["commodities"]["Gold"]["rows"][0]["sell"] = 5100
        self.assertNotEqual(goods_answer(self.ref(prices=p))[2], a)


# ---------------------------------------------------------------------------- stage CG1b part L: the lookups

# What a terminal sells (`RefData.sells`), whether the table trades at a place (`trades_at`), the goods
# catalog's row for one commodity (`catalogs.goods_row`), a picked good's card (`goods_card`) and the
# words of `prices_from` (stage CG1b part L; rulings U105, U106, U107, U111).

SELLS = {"terminals": {"1": {"terminal": "T1", "type": "commodity", "place": "example-outpost", "system": "Stanton"}},
         "commodities": {
             "Titanium": {"rows": [_price("example-outpost", 7300, None, "2026-12-01"),
                                   _price("example-outpost", 7100, None, "2026-11-28"),   # a tie on buy, older
                                   _price("example-outpost", 7100, 9000, "2026-12-02"),   # the newer day wins
                                   _price("example-city", 6000, None, "2026-12-03", 2)]},  # another place
             "Agricium": {"rows": [_price("example-outpost", 2500, 2700, "2026-11-30")]},
             "Beryl": {"rows": [_price("example-outpost", 4000, None, "2026-12-03"),
                                _price("example-outpost", 3000, None, None)]},            # no day: skipped
             "Copper": {"rows": [_price("example-outpost", 0, 900, "2026-12-01")]},       # a buy of 0: not sold
             "Gold": {"rows": [_price("example-outpost", 500, None, "not a day")]},       # not a day
             "Hydrogen": {"rows": [_price("example-outpost", True, None, "2026-12-01"),   # a bool, a negative
                                   _price("example-outpost", -5, None, "2026-12-01")]},
             "Iron": {"rows": [_price("example-city", 100, None, "2026-12-01", 2)]},      # only elsewhere
             "Quartz": {"rows": [_price(5, 100, None, "2026-12-01")]}}}                  # a place that is no text

# Each pinned from `main` at f605685 (stage CG1b part L landed, before the addendum's DK2 and DK3): the
# sha256 of `catalogs.goods_doc`'s answer (`rev` "") in the served form (`catalog._bytes`) with
# `prices_from` taken out. The build's answer, with `prices_from`, `goods_text` and every `at` entry's
# `buy_date` and `sell_date` taken out (the keys DK2 and DK3 add, and the one whose day DK2 widens),
# must give the same: `goods_doc` making its rows through `goods_row` moves nothing else. (Part L pinned
# `build_goods`' whole bytes from 2dff1ad; the addendum moves those on purpose, once.)
GOODS_BYTES_MAIN = {("fixture", "none"): "5c2769ad7102d99f2bb03aef3cd92460056a9d5f93619eea244345ebb2e58bcf",
                    ("fixture", "lib"): "0e832e93867449e8a0f7c154d3dbf48a7a62c1ff43c1759a6f01a420f97d7dc4",
                    ("prices", "none"): "fe61bd3dd3f7c80535ac3df21c1d8eed2b121b12c46c2e88cb01d6755653d3cf",
                    ("prices", "stub"): "d9b9e795f2d3b84c56342eddc4d1253155fe4aa8ff42dec8f0e1a41643a5c052"}
FIXTURE = Path(__file__).resolve().parent / "prices_fixture.json"


class StubNames:
    """A place table that names two of PRICES' places (a short name, a name)."""

    def place_short(self, place):
        return {"example-city": "Example City"}.get(place)

    def place_name(self, place):
        return {"example-yard": "Example Yard Long Name"}.get(place)


class Sells(TablesCase):
    def test_three_goods_a_to_z_each_the_lowest_buy_there_with_its_own_day(self):
        """A place selling three goods gives three entries A to Z, each its lowest dated buy there (a
        tie: the newer day) with that row's day; a row with no day, a buy of 0, a bool or a negative, a
        day that is not one and a place that is not a text are skipped; another place's rows are not
        this place's."""
        ref = self.ref(prices=SELLS)
        self.assertEqual(ref.sells("example-outpost"),
                         ({"commodity": "Agricium", "buy": 2500, "date": "2026-11-30"},
                          {"commodity": "Beryl", "buy": 4000, "date": "2026-12-03"},
                          {"commodity": "Titanium", "buy": 7100, "date": "2026-12-02"}))
        self.assertEqual(ref.sells("example-city"), ({"commodity": "Iron", "buy": 100, "date": "2026-12-01"},
                                                     {"commodity": "Titanium", "buy": 6000, "date": "2026-12-03"}))

    def test_the_names_order_ignores_case(self):
        prices = {"commodities": {n: {"rows": [_price("p", 10, None, "2026-12-01")]} for n in ("beryl", "Agricium", "Copper")}}
        self.assertEqual([e["commodity"] for e in self.ref(prices=prices).sells("p")], ["Agricium", "beryl", "Copper"])

    def test_an_unknown_place_none_a_number_and_no_table_give_nothing(self):
        ref = self.ref(prices=SELLS)
        for place in ("nowhere", None, 5, "", ["example-outpost"], b"example-outpost"):
            with self.subTest(place=place):
                self.assertEqual(ref.sells(place), ())
        for prices in (None, b"{", b"[]", {"commodities": []}):
            with self.subTest(prices=prices):
                self.assertEqual(self.ref(prices=prices).sells("example-outpost"), ())

    def test_a_damaged_table_raises_nothing(self):
        """A row of another shape is skipped; rows in a list are read; a table that is not an object
        gives nothing (each set by hand: the loader never makes them)."""
        ref = self.ref(prices=SELLS)
        ref._price_table()
        ref._prices = {"Titanium": (("R",), None, "x", ("R", "example-outpost", 7100), ["R", "example-outpost", 1, None, "2026-12-01"],
                                    ("R", None, 1, 1, "2026-12-01"), ("R", "example-outpost", 7100, None, 20261201),
                                    ("R", "example-outpost", float("nan"), None, "2026-12-01"),
                                    ("R", "example-outpost", float("inf"), None, "2026-12-01"),
                                    ("R", "example-outpost", 7200, None, "2026-12-01")),
                       "Gold": None, "Iron": 5, "Beryl": "R",
                       "Copper": [("R", "example-outpost", 50, None, "2026-12-02")]}
        self.assertEqual(ref.sells("example-outpost"), ({"commodity": "Copper", "buy": 50, "date": "2026-12-02"},
                                                        {"commodity": "Titanium", "buy": 7200, "date": "2026-12-01"}))
        self.assertTrue(ref.trades_at("example-outpost"))
        for damaged in ([("R", "example-outpost", 1, 1, "2026-12-01")], "x", 5):
            with self.subTest(table=damaged):
                ref._prices = damaged
                self.assertEqual((ref.sells("example-outpost"), ref.trades_at("example-outpost")), ((), False))

    def test_it_keeps_nothing(self):
        """No index, no cache: a second answer reads the table as it is then."""
        ref = self.ref(prices=SELLS)
        ref._price_table()
        names, cache = set(vars(ref)), copy.deepcopy(ref._cache)
        first = ref.sells("example-outpost")
        ref.trades_at("example-outpost")
        self.assertEqual(set(vars(ref)), names, "no new attribute")
        self.assertEqual(ref._cache, cache, "nothing cached")
        ref._prices = {"Zinc": (("R", "example-outpost", 3, None, "2026-12-04"),)}
        self.assertNotEqual(ref.sells("example-outpost"), first)
        self.assertEqual(ref.sells("example-outpost"), ({"commodity": "Zinc", "buy": 3, "date": "2026-12-04"},))


class TradesAt(TablesCase):
    TABLE = {"commodities": {
        "Titanium": {"rows": [_price("sells-only", None, 9000, "2026-12-01"), _price("buys-only", 7000, None, "2026-12-01"),
                              _price("undated", 7000, 9000, None), _price("zero", 0, 0, "2026-12-01"),
                              _price("bad-day", 7000, 9000, "2026-13-01"), _price("bool", True, False, "2026-12-01")]}}}

    def test_a_row_on_either_side_counts_as_the_goods_table_counts_one(self):
        ref = self.ref(prices=self.TABLE)
        for place, want in (("sells-only", True), ("buys-only", True), ("undated", False), ("zero", False),
                            ("bad-day", False), ("bool", False), ("nowhere", False), (None, False), (5, False),
                            ("", False)):
            with self.subTest(place=place):
                self.assertIs(ref.trades_at(place), want)
                at = (ref.goods_prices("Titanium") or {}).get("at") or {}
                self.assertEqual(place in at, want, "the catalog's `at` and trades_at agree")

    def test_no_table(self):
        for prices in (None, b"{", b"[]"):
            with self.subTest(prices=prices):
                self.assertIs(self.ref(prices=prices).trades_at("sells-only"), False)


class GoodsRow(TablesCase):
    def goods_bytes(self, ref, names):
        """The sha256 of the goods catalog's answer with the addendum's keys taken out (GOODS_BYTES_MAIN)."""
        doc = catalogs.goods_doc(ref, names)
        for key in ("prices_from", "goods_text"):
            doc.pop(key, None)
        for row in doc["rows"]:
            for entry in row["at"].values():
                entry.pop("buy_date", None)
                entry.pop("sell_date", None)
        return hashlib.sha256(catalog._bytes(doc)).hexdigest()

    def test_the_catalogs_bytes_are_mains(self):
        """Guard: the goods catalog's answer over the tracked test table and an invented one, with and
        without place names, is `main`'s to the byte (GOODS_BYTES_MAIN) once the keys the addendum's DK2
        and DK3 add, and `prices_from`, are taken out of both sides."""
        got = {("fixture", "none"): self.goods_bytes(RefData(prices=FIXTURE), None),
               ("fixture", "lib"): self.goods_bytes(RefData(prices=FIXTURE), lib.NAMES),
               ("prices", "none"): self.goods_bytes(self.ref(prices=PRICES), None),
               ("prices", "stub"): self.goods_bytes(self.ref(prices=PRICES), StubNames())}
        self.assertEqual(got, GOODS_BYTES_MAIN)

    def test_every_row_is_goods_row_and_a_name_the_catalog_leaves_out_is_none(self):
        prices = copy.deepcopy(PRICES)
        prices["commodities"]["Bad\N{RIGHT-TO-LEFT OVERRIDE}Name"] = {"rows": [_price("example-city", 10, 20, "2026-12-01", 2)]}
        for label, ref, names in (("fixture", RefData(prices=FIXTURE), lib.NAMES), ("prices", self.ref(prices=prices), StubNames()),
                                  ("no names", self.ref(prices=prices), None)):
            doc = catalogs.goods_doc(ref, names)
            rows = {r["key"]: r for r in doc["rows"]}
            with self.subTest(table=label):
                self.assertTrue(rows)
                for name in ref.price_commodities():
                    self.assertEqual(catalogs.goods_row(ref, names, name), rows.get(name), name)
                self.assertEqual(len(rows), len([n for n in ref.price_commodities() if catalogs.goods_row(ref, names, n)]))
        ref = self.ref(prices=prices)
        for key in ("Nothing Here", "Bad\N{RIGHT-TO-LEFT OVERRIDE}Name", "titanium", "TITANIUM", " Titanium", "Unobtainium",
                    "rmc", None, 5, ""):
            with self.subTest(key=key):
                self.assertIsNone(catalogs.goods_row(ref, None, key))
        self.assertIsNotNone(catalogs.goods_row(ref, None, "Titanium"))

    def test_prices_from_is_the_newest_day_of_every_row(self):
        """The catalog's `prices_from` names the newest day of all its rows, wherever that row sorts
        (the newest here is the last commodity's sell)."""
        prices = {"commodities": {"Agricium": {"rows": [_price("a", 900, 1000, "2026-11-01")]},
                                  "Beryl": {"rows": [_price("a", 900, None, "2026-11-20")]},
                                  "Zinc": {"rows": [_price("a", 900, None, "2026-11-02"), _price("b", None, 990, "2026-12-05")]}}}
        ref = self.ref(prices=prices)
        self.assertEqual(catalogs.goods_doc(ref)["prices_from"], "UEX, newest Dec 5")
        days = [d for n in ref.price_commodities() for d in catalogs.goods_card(ref, None, n)["days"]]
        self.assertEqual(catalogs.prices_from(days), "UEX, newest Dec 5")

    def test_no_table_gives_none(self):
        for prices in (None, b"{", b"[]"):
            with self.subTest(prices=prices):
                ref = self.ref(prices=prices)
                self.assertIsNone(catalogs.goods_row(ref, None, "Titanium"))
                self.assertIsNone(catalogs.goods_card(ref, None, "Titanium", "example-city"))


class GoodsCard(TablesCase):
    def test_the_rows_buy_sell_and_margin_with_here_on_the_entry_whose_place_it_is(self):
        """`here` is true only on the entry whose own place key is the one given: Titanium's buy is
        example-outpost's (its tie with example-yard went to the newer day), its sell example-city's."""
        ref = self.ref(prices=PRICES)
        row = catalogs.goods_row(ref, StubNames(), "Titanium")
        for here, buy_here, sell_here in (("example-outpost", True, False), ("example-city", False, True),
                                          ("example-yard", False, False), (None, False, False), ("nowhere", False, False)):
            with self.subTest(here=here):
                card = catalogs.goods_card(ref, StubNames(), "Titanium", here)
                self.assertEqual(set(card), {"key", "buy", "sell", "margin", "days"})
                self.assertEqual(card["key"], "Titanium")
                self.assertEqual(card["buy"], dict(row["buy"], here=buy_here))
                self.assertEqual(card["sell"], dict(row["sell"], here=sell_here))
                self.assertEqual(list(card["buy"]), ["price", "at", "system", "date", "value", "here"])
                self.assertEqual(card["margin"], row["margin"])
                self.assertEqual(card["margin"], {"text": "+2,300 a SCU", "value": 2300})
        self.assertEqual(catalogs.goods_card(ref, None, "Titanium")["sell"]["at"], "example-city", "the row's own wording")
        self.assertEqual(catalogs.goods_row(ref, StubNames(), "Titanium"), row, "a card changes no row")

    def test_a_one_sided_row_has_the_other_side_and_the_margin_null(self):
        ref = self.ref(prices=PRICES)
        gold = catalogs.goods_card(ref, None, "Gold", "example-city")
        self.assertEqual((gold["buy"], gold["margin"]), (None, None))
        self.assertEqual(gold["sell"], dict(catalogs.goods_row(ref, None, "Gold")["sell"], here=True))
        spirits = catalogs.goods_card(ref, None, "Distilled Spirits", "example-outpost")
        self.assertEqual((spirits["sell"], spirits["margin"]), (None, None))
        self.assertIs(spirits["buy"]["here"], True)

    def test_a_here_of_the_wrong_type_marks_nothing(self):
        ref = self.ref(prices=PRICES)
        for here in (5, ["example-outpost"], ("example-outpost",), b"example-outpost", {"example-outpost": 1}, True):
            with self.subTest(here=here):
                card = catalogs.goods_card(ref, None, "Titanium", here)
                self.assertEqual((card["buy"]["here"], card["sell"]["here"]), (False, False))

    def test_days_are_the_raw_days_of_the_entries_used(self):
        """`days`: the buy's and the sell's raw day, buy first; one for a one-sided row."""
        ref = self.ref(prices=PRICES)
        self.assertEqual(catalogs.goods_card(ref, None, "Titanium")["days"], ["2026-12-02", "2026-11-26"])
        self.assertEqual(catalogs.goods_card(ref, None, "Gold")["days"], ["2026-12-01"])
        self.assertEqual(catalogs.goods_card(ref, None, "Distilled Spirits")["days"], ["2026-12-03"])
        self.assertIsNone(catalogs.goods_card(ref, None, "Nothing Here"))
        self.assertIsNone(catalogs.goods_card(ref, None, "titanium"), "no alias")

    def test_a_negative_margin_is_the_rows(self):
        prices = {"commodities": {"Iron": {"rows": [_price("a", 900, None, "2026-12-01"), _price("b", None, 400, "2026-11-30")]}}}
        card = catalogs.goods_card(self.ref(prices=prices), None, "Iron", "b")
        self.assertEqual(card["margin"], {"text": "-500 a SCU", "value": -500})
        self.assertEqual((card["buy"]["here"], card["sell"]["here"], card["days"]), (False, True, ["2026-12-01", "2026-11-30"]))


class PricesFrom(TablesCase):
    def test_the_catalogs_own_words_for_the_same_days(self):
        ref = self.ref(prices=PRICES)
        days = [d for name in ref.price_commodities() if catalogs.goods_card(ref, None, name)
                for d in catalogs.goods_card(ref, None, name)["days"]]
        self.assertEqual(sorted(days), ["2026-11-26", "2026-12-01", "2026-12-02", "2026-12-03"])
        self.assertEqual(catalogs.prices_from(days), catalogs.goods_doc(ref)["prices_from"])
        self.assertEqual(catalogs.prices_from(days), "UEX, newest Dec 3")
        self.assertEqual(catalogs.prices_from(["2026-11-09"]), "UEX, newest Nov 9")
        self.assertEqual(catalogs.prices_from(("2026-11-09", "2026-11-30")), "UEX, newest Nov 30")

    def test_none_without_a_day(self):
        for days in ([], (), None, 5, "2026-12-01", ["not a day", None, 5, "2026-13-01", "2026-1-05", "2026-12-1"]):
            with self.subTest(days=days):
                self.assertIsNone(catalogs.prices_from(days))

    def test_a_day_that_is_not_one_is_not_the_newest(self):
        self.assertEqual(catalogs.prices_from(["2026-11-30", "2026-13-01", "2027-1-01", "2026-12-32", None]),
                         "UEX, newest Nov 30")


# ---------------------------------------------------------------------------- stage CG1b, the addendum (T513)

# DK2: each `at` entry names the day of its own figures' rows (DECISIONS DP-13), and the catalog's
# `prices_from` counts those days too. DK3: `goods_text`.

class AtDays(TablesCase):
    def at(self, rows, place="a"):
        """(the catalog's `at[place]`, `goods_prices`' `at[place]`) for a commodity "Iron" over `rows`."""
        ref = self.ref(prices={"commodities": {"Iron": {"rows": rows}}})
        return catalogs.goods_row(ref, None, "Iron")["at"][place], ref.goods_prices("Iron")["at"][place]

    def test_the_lowest_buy_with_its_own_day_not_the_newest(self):
        """A buy of 7,300 on Dec 1 and one of 7,100 on Nov 20 at one place: the lowest, with its own day."""
        for rows in ([_price("a", 7300, None, "2026-12-01"), _price("a", 7100, None, "2026-11-20")],
                     [_price("a", 7100, None, "2026-11-20"), _price("a", 7300, None, "2026-12-01")]):
            with self.subTest(first=rows[0]["buy"]):
                cat, raw = self.at(rows)
                self.assertEqual(cat, {"buy": "7,100", "sell": None, "buy_date": "Nov 20"})
                self.assertEqual(raw, {"buy": 7100, "sell": None, "buy_date": "2026-11-20", "sell_date": None})

    def test_one_buy_figure_on_two_days_gives_the_newer(self):
        for rows in ([_price("a", 7100, None, "2026-11-20"), _price("a", 7100, None, "2026-12-01")],
                     [_price("a", 7100, None, "2026-12-01"), _price("a", 7100, None, "2026-11-20")]):
            with self.subTest(first=rows[0]["date"]):
                cat, raw = self.at(rows)
                self.assertEqual(cat, {"buy": "7,100", "sell": None, "buy_date": "Dec 1"})
                self.assertEqual(raw["buy_date"], "2026-12-01")

    def test_the_highest_sell_with_its_own_day_not_the_newest(self):
        for rows in ([_price("a", None, 9000, "2026-12-01"), _price("a", None, 9400, "2026-11-20")],
                     [_price("a", None, 9400, "2026-11-20"), _price("a", None, 9000, "2026-12-01")]):
            with self.subTest(first=rows[0]["sell"]):
                cat, raw = self.at(rows)
                self.assertEqual(cat, {"buy": None, "sell": "9,400", "sell_date": "Nov 20"})
                self.assertEqual(raw, {"buy": None, "sell": 9400, "buy_date": None, "sell_date": "2026-11-20"})

    def test_one_sell_figure_on_two_days_gives_the_newer(self):
        for rows in ([_price("a", None, 9400, "2026-11-20"), _price("a", None, 9400, "2026-12-01")],
                     [_price("a", None, 9400, "2026-12-01"), _price("a", None, 9400, "2026-11-20")]):
            with self.subTest(first=rows[0]["date"]):
                cat, raw = self.at(rows)
                self.assertEqual(cat, {"buy": None, "sell": "9,400", "sell_date": "Dec 1"})
                self.assertEqual(raw["sell_date"], "2026-12-01")

    def test_both_sides_each_with_the_day_of_its_own_row(self):
        cat, raw = self.at([_price("a", 7100, None, "2026-11-20"), _price("a", None, 9400, "2026-12-01")])
        self.assertEqual(cat, {"buy": "7,100", "sell": "9,400", "buy_date": "Nov 20", "sell_date": "Dec 1"})
        self.assertEqual(list(cat), ["buy", "sell", "buy_date", "sell_date"])
        self.assertEqual(raw, {"buy": 7100, "sell": 9400, "buy_date": "2026-11-20", "sell_date": "2026-12-01"})

    def test_a_null_figure_has_no_day_key_in_the_catalog_and_none_in_goods_prices(self):
        cat, raw = self.at([_price("a", 7100, None, "2026-12-01")])
        self.assertNotIn("sell_date", cat)
        self.assertIsNone(raw["sell_date"])
        cat, raw = self.at([_price("a", None, 9400, "2026-12-01")])
        self.assertNotIn("buy_date", cat)
        self.assertIsNone(raw["buy_date"])

    def test_a_row_whose_day_does_not_count_gives_neither_figure_nor_day(self):
        """As before DK2: an undated row, or one whose day is not one, is not counted at its place,
        on either side; a place with only such rows is not in `at`."""
        rows = [_price("a", 7100, 9000, "2026-11-20"), _price("a", 5000, 9900, None), _price("a", 5000, 9900, "2026-13-01"),
                _price("b", 4000, 9800, "not a day")]
        cat, raw = self.at(rows)
        self.assertEqual(cat, {"buy": "7,100", "sell": "9,000", "buy_date": "Nov 20", "sell_date": "Nov 20"})
        self.assertNotIn("b", catalogs.goods_row(self.ref(prices={"commodities": {"Iron": {"rows": rows}}}), None, "Iron")["at"])

    def test_prices_from_names_a_day_only_an_at_figure_has(self):
        """The newest day of the table is a figure that is neither the lowest buy nor the highest sell
        (place b's buy of 900 on Dec 5): the catalog's `prices_from` names it; a card's `days` is still
        its buy's and its sell's two."""
        prices = {"commodities": {"Iron": {"rows": [_price("a", 700, None, "2026-11-20"), _price("b", 900, None, "2026-12-05"),
                                                    _price("a", None, 1000, "2026-11-21")]}}}
        ref = self.ref(prices=prices)
        doc = catalogs.goods_doc(ref)
        self.assertEqual(doc["prices_from"], "UEX, newest Dec 5")
        self.assertEqual(doc["rows"][0]["at"]["b"], {"buy": "900", "sell": None, "buy_date": "Dec 5"})
        self.assertEqual(catalogs.goods_card(ref, None, "Iron")["days"], ["2026-11-20", "2026-11-21"])
        self.assertEqual(catalogs.prices_from(catalogs.goods_card(ref, None, "Iron")["days"]), "UEX, newest Nov 21")

    def test_a_cards_days_are_unchanged_for_the_test_table(self):
        ref = self.ref(prices=PRICES)
        self.assertEqual(catalogs.goods_card(ref, None, "Titanium")["days"], ["2026-12-02", "2026-11-26"])
        self.assertNotIn("at", catalogs.goods_card(ref, None, "Titanium"))


class GoodsText(TablesCase):
    def test_how_many_rows_the_catalog_sends(self):
        three = {"commodities": {n: {"rows": [_price("a", 100, None, "2026-12-01")]} for n in ("Agricium", "Beryl", "Copper")}}
        one = {"commodities": {"Beryl": {"rows": [_price("a", 100, None, "2026-12-01")]},
                               "Copper": {"rows": [_price("a", 100, None, None)]}}}      # an undated row: no row
        none = {"commodities": {"Copper": {"rows": [_price("a", 0, None, "2026-12-01")]}}}
        for prices, words in ((three, "3 goods with a price"), (one, "1 good with a price"), (none, None),
                              (None, None), (b"{", None)):
            with self.subTest(words=words, prices=prices):
                doc = catalogs.goods_doc(self.ref(prices=prices))
                self.assertEqual(doc["goods_text"], words)
                self.assertEqual(list(doc), ["schema", "rev", "prices_from", "goods_text", "rows"])
        self.assertEqual(catalogs.goods_text(1240), "1,240 goods with a price")
        self.assertEqual(goods_answer(self.ref(prices=PRICES))[0]["goods_text"], "3 goods with a price")


# ---------------------------------------------------------------------------- the real tables

class RealTable(unittest.TestCase):
    """Real table: dashboard/reference/briefs.json as committed (with FW2b's sites and FW2c's encounters)."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData(prices=Path(tempfile.gettempdir()) / "scdash-no-such-prices.json")
        cls.raw = json.loads((config.REFERENCE_DIR / "briefs.json").read_text(encoding="utf-8"))

    def test_family_in_the_tables_spelling(self):
        """A key read back in the table's spelling."""
        f = self.ref.family("BOUNTY-HUNTERS-GUILD/SHIP-BOUNTY/SHIP/LAWFUL")
        self.assertEqual(f["key"], "bounty-hunters-guild/ship-bounty/ship/lawful")
        self.assertEqual(f["shape_word"], "Ship bounty")

    def test_family_span_of_the_whole_family_is_the_builders(self):
        """Every family's figures worked out again over its rows equal the builder's (the same
        rules, so a narrowed span is the builder's over that part)."""
        for key, fam in self.raw["families"].items():
            span = self.ref.family_span(key, None)
            for k, v in span.items():
                if k not in ("key", "shape_word", "ladder_name", "up_to"):
                    self.assertEqual(v, fam.get(k), "%s %s" % (key, k))

    def test_every_lookup_answers_on_the_real_table(self):
        for internal in list(self.raw["contracts"])[::50]:
            b = self.ref.brief(internal)
            self.assertEqual(b["family"]["key"], self.raw["contracts"][internal]["family"])
            key = self.raw["contracts"][internal]["encounter"]
            if key is None:
                self.assertIsNone(b["contract"]["encounter"])
            else:   # stage FW2c: the table's encounter under the row's key, without `classes`
                self.assertEqual(b["contract"]["encounter"],
                                 {k: v for k, v in self.raw["encounters"][key].items()
                                  if k not in ("classes", "classes_src")})
        # stage FW2b: every row with a site list gets one candidate per different site, a row without one None
        listed = 0
        for internal, row in self.raw["contracts"].items():
            site = self.ref.site_for(internal, None)
            if row.get("sites") is None:
                self.assertIsNone(site, internal)
            else:
                listed += 1
                self.assertEqual(site["candidates"], len(set(row["sites"])), internal)
        self.assertTrue(listed)

    def test_the_contract_catalog(self):
        """The catalog's size bound (T6, first measured 2026-12-06 at 95,819 bytes for build 4.10.201.48085 with
        no pay.json; with ruling U38's group keys 106,105 bytes without a pay.json and 110,561 with this
        PC's; with FW3b's three scales and site cells 106,165 and 110,621). The bound is the measured figure plus
        15 %, rounded up to the next 10,000 (ruling U38 point 7): 130,000 from FW3b on 4.10, and CATALOG_BOUND since
        5.0, whose 2,615 contracts in 198 families measure 131,393 [seen 2026-12-18, build 5.0.205.33738]."""
        data, rev = catalogs.build_contracts(self.ref)
        doc = json.loads(data.decode("utf-8"))
        self.assertEqual(len(doc["rows"]), len(self.raw["families"]))
        self.assertLess(len(data), CATALOG_BOUND)
        self.assertGreater(len(data), 50000)
        self.assertEqual(loose_numbers(doc["rows"]), [])
        self.assertTrue(all(r["pickable"] for r in doc["rows"]))
        self.assertIsNone(doc["est_from"])
        for r in doc["rows"]:
            for k, v in r.items():
                if isinstance(v, str):
                    self.assertLessEqual(len(v), 120, k)


    def test_group_marks_on_the_real_table(self):
        """Ruling U38 on the committed table: each row's marks worked out again from the raw rows by
        the three-scale rule, with lines of its own."""
        data, _rev = catalogs.build_contracts(self.ref)
        doc = json.loads(data.decode("utf-8"))
        by = {}
        for row in self.raw["contracts"].values():
            by.setdefault(row["family"], []).append(row)

        def count(rows):
            """(rows, not soloable, unrated): a rating is an int from 1 to 7 on mental, risk or skill."""
            at = unrated = 0
            for r in rows:
                vals = [r.get("mental"), r.get("risk"), r.get("skill")]
                ok = [type(v) is int and 1 <= v <= 7 for v in vals]
                if any(o and v == 7 for o, v in zip(ok, vals)):
                    at += 1
                elif not all(ok):
                    unrated += 1
            return len(rows), at, unrated
        tally, tier_tally, at_sum = {}, {}, 0
        for r in doc["rows"]:
            of, at, unrated = count(by[r["key"]])
            word = catalogs.group_word(of, at, unrated)
            self.assertEqual(r["group"], word, r["key"])
            text = "{:,} of {:,} not soloable".format(at, of) + (", {:,} not rated".format(unrated) if unrated else "")
            self.assertEqual(r["group_text"], text if word in ("all", "some") else None, r["key"])
            for t in r["tiers"]:
                tw = catalogs.group_word(*count([x for x in by[r["key"]] if x["tier"] == t["tier"]]))
                self.assertEqual(t["group"], tw, (r["key"], t["tier"]))
                tier_tally[tw] = tier_tally.get(tw, 0) + 1
            tally[word] = tally.get(word, 0) + 1
            at_sum += at
        self.assertLess(len(data), CATALOG_BOUND, "ruling U38 point 7: the bound")
        if self.raw["_meta"]["build"] not in ("5.0.205.33738", "5.0.205.51942"):
            return
        # [game, build 5.0.205.33738, 2026-12-18] the three scales null together on 584 rows, rated 1 to 7 together on the rest
        scales = [(r.get("mental"), r.get("risk"), r.get("skill")) for r in self.raw["contracts"].values()]
        self.assertEqual(sum(1 for v in scales if v == (None, None, None)), 584)
        self.assertEqual(sum(1 for v in scales if all(type(x) is int and 1 <= x <= 7 for x in v)), len(scales) - 584)
        self.assertEqual(len(doc["rows"]), 195)
        self.assertEqual(tally, {"all": 2, "some": 20, "none": 159, "?": 14})
        self.assertEqual(tier_tally, {"all": 19, "some": 2, "none": 261, "?": 13})
        self.assertEqual(at_sum, 130)
        self.assertTrue(all(r["group"] in ("some", "all") for r in doc["rows"] if (r["solo"] or {}).get("worst") == 7))
        nulls = [r for r in doc["rows"] if r["solo"] is None]
        self.assertEqual((len(nulls), {r["group"] for r in nulls}), (9, {"?"}))
        self.assertEqual(max((r["group_text"] or "" for r in doc["rows"]), key=len), "30 of 102 not soloable")
        self.assertEqual([(r["group"], r["contracts"]) for r in doc["rows"][-2:]], [("all", "1"), ("all", "1")],
                         "the two group-content families, each of one contract, are the last two rows")

    def test_site_cell_agrees_with_the_family_counts(self):
        """The site cell on the committed table (ruling U44): every family whose `site` is not null has a
        cell that agrees with its own counts (`site_cell_disagreements`). Skipped while the table
        holds no sites (built before stage FW2b)."""
        if not self.raw.get("sites"):
            self.skipTest("the committed briefs.json holds no sites (stage FW2b fills them)")
        data, _rev = catalogs.build_contracts(self.ref)
        doc = json.loads(data.decode("utf-8"))
        self.assertEqual(site_cell_disagreements(doc["rows"], self.raw["families"]), [])

    def test_the_goods_catalog_on_this_pcs_price_table(self):
        """The size bound for the goods catalog, which the stage sets from its measurement: that plus a
        fifth, rounded up. T6 measured 145,795 bytes, 124 rows (2026-12-06, from this PC's git-ignored
        data/reference/prices.json of 2026-11-27), so 180,000. Stage CG1b gave every figure of a row's
        `at` its day (DK2, `buy_date` / `sell_date`) and the catalog `goods_text` (DK3): measured again
        on 2026-12-09 (T545), 196,970 bytes, 124 rows, from the prices.json of that day (145,697 bytes
        before CG1b on the same file), so 240,000. Skipped where that file is absent (a fresh clone, a
        worktree)."""
        path = config.DATA_DIR / "reference" / "prices.json"
        if not path.is_file():
            self.skipTest("no data/reference/prices.json on this checkout")
        data, _rev = catalogs.build_goods(RefData(prices=path))
        doc = json.loads(data.decode("utf-8"))
        self.assertLess(len(data), 240000)
        self.assertEqual(loose_numbers(doc["rows"]), [])
        self.assertTrue(all(r["legal"] is None for r in doc["rows"]))


# ---------------------------------------------------------------------------- in the service

# ---------------------------------------------------------------------------- stage CB1: the lookups

def _fit(guns=(), racks=(), shields=(), t_guns=(), t_racks=(), unlisted=0):
    mounts = lambda xs: [{"size": s, "n": n} for s, n in xs]
    return {"guns": mounts(guns), "racks": mounts(racks), "shields": mounts(shields),
            "turrets": {"guns": mounts(t_guns), "racks": mounts(t_racks), "unlisted": unlisted}}


def ships_doc():
    """An invented ships.json: two classes with one fit, one without, one with a null fit, one with a text."""
    fighter = _fit(guns=((5, 2), (4, 2)), racks=((4, 4),), shields=((2, 2),))
    row = lambda name, **kw: dict({"name": name, "kind": "ship", "maker": "Example", "maker_code": "EXMP",
                                   "cargo_how": "named grid", "cargo_scu": 2, "cargo_grids": {"exmp_Grid": 2}}, **kw)
    return {"_meta": {"counts": {"fit": 2, "no_fit": {"xml loadout": 1}}}, "fleet": {},
            "ships": {"EXMP_Fighter": row("Example Fighter", fit=fighter),
                      "EXMP_Twin": row("Example Twin", fit=copy.deepcopy(fighter)),
                      "EXMP_NoFit": row("Example No Fit"), "EXMP_NullFit": row("Example Null", fit=None),
                      "EXMP_TextFit": row("Example Text", fit="stock")}}


def _harm(allies, civilians):
    return {"do_not_harm": {"allies": allies, "civilians": civilians}}


class StockFit(TablesCase):
    """Ruling U83: `RefData.stock_fit(cls)`, ships.json's `fit` as the table has it, a copy each call."""

    def ref_with_ships(self, doc):
        t = self.tables(briefs=briefs_doc())
        (t.dir / "ships.json").write_text(json.dumps(doc), encoding="utf-8")
        return t.ref()

    def test_the_fit_as_the_table_has_it(self):
        ref = self.ref_with_ships(ships_doc())
        want = ships_doc()["ships"]["EXMP_Fighter"]["fit"]
        self.assertEqual(ref.stock_fit("EXMP_Fighter"), want)
        self.assertEqual(ref.stock_fit("exmp_FIGHTER"), want, "found as ship() finds a class: without regard to case")
        for cls in ("EXMP_NoFit", "EXMP_NullFit", "EXMP_TextFit", "EXMP_Nothing", None, 5, "", ["EXMP_Fighter"]):
            with self.subTest(cls=cls):
                self.assertIsNone(ref.stock_fit(cls))
        self.assertNotIn("fit", ref.ship("EXMP_Fighter"), "ship()'s dict reaches the state's snapshot")
        self.assertEqual(ref.ship("EXMP_Fighter")["cargo_scu"], 2)

    def test_a_copy_each_call_and_equal_fits_share_one_object(self):
        ref = self.ref_with_ships(ships_doc())
        a = ref.stock_fit("EXMP_Fighter")
        a["guns"].append({"size": 9, "n": 9})
        a["guns"][0]["n"] = 99
        a["turrets"]["unlisted"] = 7
        self.assertEqual(ref.stock_fit("EXMP_Fighter"), ships_doc()["ships"]["EXMP_Fighter"]["fit"])
        table = ref._ship_table()
        self.assertIs(table["EXMP_Fighter"][7], table["EXMP_Twin"][7])


class PartOfAFamily(TablesCase):
    """Ruling U83: `family_contracts(key, up_to)` and `pay_cell(fam, ref, up_to)` over exactly the rows
    `family_span(key, up_to)` covers."""

    def test_the_rows_of_a_part(self):
        ref = self.ref()
        self.assertEqual(ref.family_contracts(FAM, "Hard"), ("Guild_Bounty_Easy_01", "Guild_Bounty_Medium_01",
                                                            "Guild_Bounty_Hard_01", "Guild_Bounty_Easy_01_0"))
        self.assertEqual(ref.family_contracts(FAM, "Easy"), ("Guild_Bounty_Easy_01", "Guild_Bounty_Easy_01_0"))
        self.assertEqual(ref.family_contracts(FAM, None), ref.family_contracts(FAM))
        self.assertEqual(len(ref.family_contracts(FAM)), 7)
        for up_to in ("Super", "Nope", 3, None):
            with self.subTest(up_to=up_to):
                got = ref.family_contracts(FAM, up_to)
                span = ref.family_span(FAM, up_to)
                self.assertEqual(len(got), span["contracts"] if span else 0)
        self.assertEqual(ref.family_contracts("no/such/family/-", "Hard"), ())

    def test_est_for_the_part_that_holds_the_estimate(self):
        pay = {"_meta": PAY["_meta"], "pay": {"Guild_Bounty_Hard_01": 45000}}
        ref = self.ref(pay=pay)
        fam = ref.family(FAM)
        self.assertEqual(catalogs.pay_cell(fam, ref, "Hard"), ("est. 20,000 to 45,000 aUEC", "estimate"))
        self.assertEqual(catalogs.pay_cell(fam, ref, "Medium"), ("20,000 aUEC", "record"))
        self.assertEqual(catalogs.pay_cell(fam, ref, "Easy"), (None, None))
        self.assertEqual(catalogs.pay_cell(fam, ref), ("est. 20,000 to 90,000 aUEC", "estimate"))
        self.assertEqual(catalogs.pay_cell(fam, ref, None), catalogs.pay_cell(fam, ref))
        self.assertEqual(catalogs.pay_cell(fam, ref, "Super"), (None, None))


class CardWords(TablesCase):
    """Rulings U86 and U89: the wording functions the row, the card and Combat's held contract share."""

    def test_own_text(self):
        own = catalogs.own_text
        self.assertEqual(own("all", 37, 37), "The site's own people are not hostile by default at all 37 sites")
        self.assertEqual(own("all", 1, 1), "The site's own people are not hostile by default at its 1 site")
        self.assertEqual(own("some", 22, 43), "The site's own people are not hostile by default at 22 of 43 sites")
        self.assertEqual(own("some", 1, 1), "The site's own people are not hostile by default at 1 of 1 sites")
        self.assertEqual(own("all", 1234, 1234), "The site's own people are not hostile by default at all 1,234 sites")
        self.assertEqual(own("some", 1000, 2345), "The site's own people are not hostile by default at 1,000 of 2,345 sites")
        self.assertEqual(own("?", 0, 0), "The site's own people: ?")
        for flag, has, n in (("none", 0, 4), (None, 1, 2), ("ALL", 2, 2), ("all", 0, 0), ("all", 1, True),
                             ("some", 1, "2"), ("some", -1, 2), (["all"], 1, 1)):
            with self.subTest(flag=flag, has=has, n=n):
                self.assertIsNone(own(flag, has, n))
        self.assertLessEqual(len(own("some", 10 ** 30, 10 ** 30)), catalogs.CARD_CHARS)

    def test_harm_text(self):
        harm = catalogs.harm_text
        self.assertEqual(harm(_harm("all", "all")), "Allies: do not harm; Civilians: do not harm")
        self.assertEqual(harm(_harm("some", "none")), "Allies: do not harm on some")
        self.assertEqual(harm(_harm("none", "some")), "Civilians: do not harm on some")
        self.assertEqual(harm({"do_not_harm": {"civilians": "all", "allies": "some"}}),
                         "Allies: do not harm on some; Civilians: do not harm")
        for fam in (_harm("none", "none"), {"do_not_harm": None}, {"do_not_harm": "all"}, {}, None, "all",
                    {"do_not_harm": {"allies": True, "civilians": "?"}}):
            with self.subTest(fam=fam):
                self.assertIsNone(harm(fam))

    def test_offered_text(self):
        off = lambda pieces: catalogs.offered_text({"offered": pieces})
        self.assertEqual(off(["Nyx"]), "Nyx")
        self.assertEqual(off(["Nyx", "Stanton 1 (Hurston)", "Pyro"]), "Nyx; Stanton 1 (Hurston); Pyro")
        self.assertEqual(off(["Nyx", 5, None, "  ", "Pyro"]), "Nyx; Pyro")
        for bad in (None, "Nyx", [], [5], {"Nyx": 1}):
            with self.subTest(offered=bad):
                self.assertIsNone(off(bad))
        self.assertIsNone(catalogs.offered_text(None))
        long = ["Piece %d: %s" % (i, "x" * 40) for i in range(7)]     # 49 characters each
        got = off(long)
        self.assertLessEqual(len(got), catalogs.CARD_CHARS)
        shown, tail = got.rsplit("; ", 1)
        self.assertEqual(shown.split("; "), long[:3])                 # whole pieces, none cut inside
        self.assertEqual((tail, len(got)), ("+4 more", 160))         # 151 + "; +4 more": exactly the bound
        self.assertEqual(off(long[:4] + ["z" * 2]), "; ".join(long[:3]) + "; +2 more")
        self.assertEqual(off(long[:3]), "; ".join(long[:3]))          # 151 characters: all three
        cut_piece = off(["y" * 80, "Nyx"])
        self.assertEqual(cut_piece, "y" * 59 + "…; Nyx", "a piece is cut as the catalog cuts a text")

    def test_tag_words(self):
        tw = catalogs.tag_words
        for raw, want in (("PrivateSecurity", "Private Security"), ("UEE_Navy", "UEE Navy"), ("Wave1", "Wave1"),
                          ("Ninetails", "Ninetails"), ("First Wave ", "First Wave"), ("XenoThreat", "Xeno Threat"),
                          ("ShipToDefend", "Ship To Defend"), ("Hijacked890J", "Hijacked890J"), ("_Pyro_Outlaw_", "Pyro Outlaw")):
            with self.subTest(raw=raw):
                self.assertEqual(tw(raw), want)
        long = tw("a" * 200)
        self.assertEqual((len(long), long[-1]), (40, "…"))
        for bad in (None, 5, ["Wave1"], "", "   ", " _ "):
            with self.subTest(bad=bad):
                self.assertIsNone(tw(bad))


class FamilyCard(TablesCase):
    """Ruling U89: `family_card(ref, key, up_to)` over `family_span(key, up_to)`, worded as the row words
    each thing; no tone and no `up_to` key."""

    ENC_PEOPLE = {"people": {"groups": 2, "most": 18, "at_once": 12, "factions": ["Example_Gang", "PrivateSecurity"]}}

    def doc(self):
        d = briefs_doc()
        d["encounters"]["enc1"]["classes"] = [["EXMP_Test_Code"]]
        d["encounters"]["encP"] = copy.deepcopy(self.ENC_PEOPLE)
        return d

    def test_a_card_of_the_whole_family_is_the_rows_words(self):
        ref = self.ref(briefs=self.doc())
        for key in (FAM, FAM_GROUP, FAM_MIXED, FAM_FOOT, FAM_NONE):
            with self.subTest(key=key):
                # the invented rows' figures differ from their families' own (the real table's agree: its
                # test), so the row is worded over the same span the card is
                card, row = catalogs.family_card(ref, key), catalogs.contract_row(ref.family_span(key), ref)
                for k in ("key", "giver", "shape", "setting", "law", "contracts", "systems", "rep", "blueprints",
                          "marks", "group", "group_text", "pay", "pay_from", "site", "harm"):
                    self.assertEqual(card[k], row[k], k)
                self.assertEqual(card["solo"], (row["solo"] or {}).get("text"))
                self.assertEqual(card["risk"], (row["risk"] or {}).get("text"))
                self.assertFalse([k for k in card if k.endswith("_tone") or k == "up_to"])
        card = catalogs.family_card(ref, FAM)
        self.assertEqual((card["unlawful"], card["offered"], card["encounter"]),
                         (False, "Stanton", "Ships: Criminal, Very easy to Easy"))
        self.assertTrue(catalogs.family_card(ref, FAM_FOOT)["unlawful"])
        self.assertIsNone(catalogs.family_card(ref, FAM_GROUP)["unlawful"])
        self.assertNotIn("EXMP_Test_Code", json.dumps(catalogs.family_card(ref, FAM)))
        self.assertNotIn("Test Code", json.dumps(catalogs.family_card(ref, FAM)))

    def test_a_part_and_what_has_none(self):
        ref = self.ref(briefs=self.doc())
        hard = catalogs.family_card(ref, FAM, "Hard")
        self.assertEqual((hard["contracts"], hard["rep"]), ("4", "+100"))
        self.assertEqual(catalogs.family_card(ref, FAM)["contracts"], "7")
        # the group words over the part: the Easy contract alone is rated and not at step 7
        easy, whole = catalogs.family_card(ref, FAM_MIXED, "Easy"), catalogs.family_card(ref, FAM_MIXED)
        self.assertEqual((easy["group"], easy["group_text"]), ("none", None))
        self.assertEqual((whole["group"], whole["group_text"]), ("some", "1 of 2 not soloable"))
        for key, up_to in ((FAM, "Super"), (FAM, "Nope"), ("no/such/family/-", None), (None, None), (FAM, 5)):
            with self.subTest(key=key, up_to=up_to):
                self.assertIsNone(catalogs.family_card(ref, key, up_to))

    def test_needs(self):
        d = self.doc()
        ref = self.ref(briefs=d)
        self.assertIsNone(catalogs.family_card(ref, FAM)["needs"], "step 0")
        self.assertEqual(catalogs.family_card(ref, FAM, "Easy")["needs"], None, "Easy is ranks 0 to 1")
        self.assertIsNone(catalogs.family_card(ref, FAM_GROUP)["needs"], "no ladder")
        for internal, row in d["contracts"].items():
            if row["family"] == FAM:
                row["rank"] = [2, 4]
        self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM)["needs"], "Needs Journeyman")
        for internal, row in d["contracts"].items():
            if row["family"] == FAM:
                row["rank"] = [9, 9]                 # a step the ladder lacks
        self.assertIsNone(catalogs.family_card(self.ref(briefs=d), FAM)["needs"])

    def test_encounter(self):
        d = self.doc()
        for internal in ("Gang_Eliminate_Agree", "Gang_Eliminate_Differ"):
            d["contracts"][internal]["encounter"] = "encP"
        ref = self.ref(briefs=d)
        self.assertEqual(catalogs.family_card(ref, FAM)["encounter"], "Ships: Criminal, Very easy to Easy")
        self.assertEqual(catalogs.family_card(ref, FAM_FOOT)["encounter"], "People: up to 18, Example Gang, Private Security")
        self.assertIsNone(catalogs.family_card(ref, FAM_GROUP)["encounter"], "no contract has an encounter")
        # both kinds, five factions, a class the tier words lack, a people figure missing
        d["encounters"]["encB"] = {"groups": [{"name": "Wave1", "ships": [2, 4], "faction": ["Vanduul", "Criminal"],
                                               "class": ["Medium", "EndGame"], "skill": None},
                                              {"name": None, "ships": [1, 1], "faction": ["UEE_Navy", "Advocacy", "Civilians"],
                                               "class": ["VeryEasy"], "skill": [40, 40]}],
                                   "groups_more": 0, "people": {"groups": 1, "most": None, "at_once": None,
                                                                "factions": ["HeadHunters"]}}
        d["contracts"]["Guild_Bounty_Hard_01"]["encounter"] = "encB"
        ref = self.ref(briefs=d)
        self.assertEqual(catalogs.family_card(ref, FAM, "Hard")["encounter"],
                         "Ships: Advocacy, Civilians, Criminal, +2 more, Very easy to End Game; People: ?, Headhunters")
        self.assertEqual(catalogs.family_card(ref, FAM, "Medium")["encounter"], "Ships: Criminal, Very easy to Easy",
                         "the Hard contract's encounter is not in the part up to Medium")
        d["encounters"]["encB"]["people"]["factions"] = None
        d["encounters"]["encB"]["groups"] = [{"name": "X", "ships": [1, 1], "faction": None, "class": None, "skill": None}]
        d["contracts"]["Guild_Bounty_Easy_01"]["encounter"] = None
        d["contracts"]["Guild_Bounty_Easy_01_0"]["encounter"] = None
        d["contracts"]["Guild_Bounty_Medium_01"]["encounter"] = None
        self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM, "Hard")["encounter"], "Ships; People: ?")

    def test_the_people_figure_is_the_largest_and_says_what_is_unknown(self):
        """Review T469 F2 and P1 (the lead's ruling, CB1 fix 1): the largest `most` over the part, in
        either order of the contracts; ", some ?" after it when another count of the part is unknown (a
        `most` that is not a whole number from 0 up); "People: ?" when none is known. The real case is
        `RealTableCards.test_a_card_with_an_unknown_people_count`."""
        d = self.doc()
        d["encounters"]["encQ"] = {"people": {"groups": 1, "most": 25, "at_once": None, "factions": ["Example_Gang"]}}
        d["encounters"]["encU"] = {"people": {"groups": 1, "most": None, "at_once": None, "factions": None}}
        for first, second in (("encP", "encQ"), ("encQ", "encP")):
            d["contracts"]["Gang_Eliminate_Agree"]["encounter"] = first
            d["contracts"]["Gang_Eliminate_Differ"]["encounter"] = second
            with self.subTest(first=first):
                self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM_FOOT)["encounter"],
                                 "People: up to 25, Example Gang, Private Security")
        d["contracts"]["Gang_Eliminate_NoList"]["encounter"] = "encU"
        for bad in (None, -1, "20", True, 2.5):
            with self.subTest(bad=bad):
                d["encounters"]["encU"]["people"]["most"] = bad
                self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM_FOOT)["encounter"],
                                 "People: up to 25, some ?, Example Gang, Private Security")
        d["encounters"]["encU"]["people"]["most"] = None
        for internal in ("Gang_Eliminate_Agree", "Gang_Eliminate_Differ"):
            d["contracts"][internal]["encounter"] = "encU"
        self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM_FOOT)["encounter"], "People: ?")
        d["encounters"]["encU"]["people"]["factions"] = ["Example_Gang"]
        self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM_FOOT)["encounter"], "People: ?, Example Gang")

    def test_the_card_helpers_are_private(self):
        """Review T469 (the lead's ruling): the two card helpers are used only inside catalogs.py and
        are named private."""
        self.assertFalse([n for n in ("encounter_text", "needs_text") if hasattr(catalogs, n)])
        self.assertTrue(callable(catalogs._encounter_text) and callable(catalogs._needs_text))

    def test_a_group_of_no_ships_is_no_ships(self):
        """The lead's ruling, CB1 fix 1: a group whose ships are [0, 0] gives a card no "Ships" (nor its
        factions and classes), as it gives Combat's held contract no line."""
        d = self.doc()
        d["encounters"]["enc1"]["groups"] = [{"name": "Empty", "ships": [0, 0], "faction": ["Vanduul"],
                                              "class": ["Hard"], "skill": None}]
        self.assertIsNone(catalogs.family_card(self.ref(briefs=d), FAM)["encounter"])
        d["encounters"]["enc1"]["groups"].append({"name": "Kept", "ships": [0, 2], "faction": ["Criminal"],
                                                  "class": ["Easy"], "skill": None})
        self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM)["encounter"], "Ships: Criminal, Easy")

    def test_harm_over_a_part(self):
        d = self.doc()
        for internal, row in d["contracts"].items():
            if row["family"] == FAM:
                row["do_not_harm"] = {"allies": internal.startswith("Guild_Bounty_Easy_01"), "civilians": False}
        ref = self.ref(briefs=d)
        self.assertEqual(catalogs.family_card(ref, FAM, "Easy")["harm"], "Allies: do not harm")
        self.assertEqual(catalogs.family_card(ref, FAM)["harm"], "Allies: do not harm on some")
        self.assertIsNone(catalogs.family_card(ref, FAM_GROUP)["harm"])

    def test_the_card_pays_over_its_part(self):
        ref = self.ref(pay={"_meta": PAY["_meta"], "pay": {"Guild_Bounty_Hard_01": 45000}})
        hard, medium = catalogs.family_card(ref, FAM, "Hard"), catalogs.family_card(ref, FAM, "Medium")
        self.assertEqual((hard["pay"], hard["pay_from"]), ("est. 20,000 to 45,000 aUEC", "estimate"))
        self.assertEqual((medium["pay"], medium["pay_from"]), ("20,000 aUEC", "record"))

    def test_contracts_text(self):
        """T481's K4 (CB1 fix 2): the card's head figure in words, after `contracts`; not on the row."""
        ref = self.ref(briefs=self.doc())
        self.assertEqual([catalogs.family_card(ref, k)["contracts_text"] for k in (FAM, FAM_GROUP, FAM_NONE)],
                         ["7 contracts", "2 contracts", "1 contract"])
        self.assertEqual(catalogs.family_card(ref, FAM, "Hard")["contracts_text"], "4 contracts")
        keys = list(catalogs.family_card(ref, FAM))
        self.assertEqual(keys[keys.index("contracts") + 1], "contracts_text")
        self.assertEqual([catalogs._contracts_text({"contracts": n}) for n in (1234, 0, None, -1, "7", True)],
                         ["1,234 contracts", "0 contracts", None, None, None, None])
        self.assertNotIn("contracts_text", catalogs.contract_row(ref.family(FAM), ref))

    def test_a_site_and_its_words_stay_the_whole_familys(self):
        ref = self.ref(briefs=self.doc())
        card = catalogs.family_card(ref, FAM_FOOT)
        self.assertEqual(card["site"]["own_text"], "The site's own people are not hostile by default at 1 of 3 sites")
        self.assertEqual(card["setting"], "On foot")
        self.assertIsNone(catalogs.family_card(ref, FAM)["site"])

    def test_a_part_keeps_the_whole_familys_site(self):
        """Review T469 F3: the card of a part (an `up_to`) of an on-foot family keeps the whole family's
        site cell, as it keeps `offered`."""
        d = self.doc()
        d["families"][FAM_FOOT]["tiers"] = {"Easy": 1, "Hard": 1}
        d["contracts"]["Gang_Eliminate_Agree"]["tier"] = "Easy"
        d["contracts"]["Gang_Eliminate_Differ"]["tier"] = "Hard"
        ref = self.ref(briefs=d)
        whole, easy = catalogs.family_card(ref, FAM_FOOT), catalogs.family_card(ref, FAM_FOOT, "Easy")
        self.assertEqual((whole["contracts"], easy["contracts"]), ("3", "1"))
        self.assertIsNotNone(easy["site"])
        self.assertEqual((easy["site"], easy["offered"]), (whole["site"], whole["offered"]))


class FactionNames(TablesCase):
    """T481's K1 (CB1 fix 2; the user's choice of Dec 8): a faction tag reads by the game's own name where
    the game has one, else in tag words; a card's factions and Combat's lines both read through it."""

    PAIRS = {"Advocacy": "Advocacy", "AssociatedScienceandDevelopment": "ASD",
             "CitizensForProsperity": "Citizens For Prosperity", "Civilians": "Civilians",
             "ContestedZone": "Contested Zone", "Criminal": "Criminal", "FirstLegion": "First Legion", "FrontierFighters": "Frontier Fighters",
             "HeadHunters": "Headhunters", "KaboosEnemy": "Kaboos Enemy", "Ninetails": "Nine Tails",
             "PeopleAlliance": "People's Alliance", "Pirates": "Pirates", "PrivateSecurity": "Private Security",
             "Pyro_Outlaw": "Pyro Outlaw", "Salamanders": "Salamanders", "ShatteredBlade": "Shattered Blade",
             "UEE_Navy": "UEE Navy", "Vanduul": "Vanduul",
             "XenoThreat": "XenoThreat"}

    def test_the_20_pairs_and_an_unknown_tag(self):
        self.assertEqual(catalogs.FACTION_NAMES, self.PAIRS)
        for tag, name in self.PAIRS.items():
            self.assertEqual(catalogs.faction_words(tag), name, tag)
        self.assertEqual(catalogs.faction_words("NewGang_Alpha"), "New Gang Alpha")
        self.assertEqual(catalogs.tag_words("XenoThreat"), "Xeno Threat", "a name keeps tag words")
        for bad in (None, 5, "", "   "):
            self.assertIsNone(catalogs.faction_words(bad))

    def test_every_tag_of_the_tracked_table_is_a_key(self):
        """[seen 2026-12-08] 18 tags, 19 of the 20 keys on 5.0 [seen 2026-12-18]; a tag a later build adds fails here, while the service still words it."""
        raw = json.loads((config.REFERENCE_DIR / "briefs.json").read_text(encoding="utf-8"))
        tags = set()
        for e in raw["encounters"].values():
            for g in e.get("groups") or []:
                tags.update(t for t in g.get("faction") or [] if isinstance(t, str))
            tags.update(t for t in (e.get("people") or {}).get("factions") or [] if isinstance(t, str))
        self.assertEqual(sorted(tags - set(catalogs.FACTION_NAMES)), [])
        self.assertGreaterEqual(len(tags), 18)

    def test_a_card_reads_the_game_s_names(self):
        d = briefs_doc()
        d["encounters"]["encP"] = {"people": {"groups": 1, "most": 3, "at_once": None,
                                              "factions": ["XenoThreat", "HeadHunters", "Ninetails", "Pyro_Outlaw"]}}
        d["contracts"]["Gang_Eliminate_Agree"]["encounter"] = "encP"
        self.assertEqual(catalogs.family_card(self.ref(briefs=d), FAM_FOOT)["encounter"],
                         "People: up to 3, Headhunters, Nine Tails, Pyro Outlaw, +1 more")


class GroupTone(TablesCase):
    """T481's K2 (CB1 fix 2; the user's choice of Dec 8): the row's `group_tone`, "warn" where `group` is
    "all" or "some" and the family's record setting is in `GROUP_WARN` (on foot), else null."""

    def tone(self, mental):
        d = briefs_doc()
        if mental is not None:
            d["contracts"]["Gang_Eliminate_NoList"]["mental"] = mental
        ref = self.ref(briefs=d)
        return {k: (lambda r: (r["group"], r["group_tone"]))(catalogs.contract_row(ref.family(k), ref))
                for k in (FAM_FOOT, FAM_GROUP, FAM_MIXED, FAM)}

    def test_the_cases(self):
        self.assertEqual(catalogs.GROUP_WARN, ("foot",))
        some = self.tone(7)
        self.assertEqual(some[FAM_FOOT], ("some", "warn"))
        self.assertEqual(some[FAM_GROUP], ("all", None), "a ship family")
        self.assertEqual(some[FAM_MIXED], ("some", None), "a family with no setting")
        self.assertEqual(some[FAM], ("none", None))
        self.assertEqual(self.tone(3)[FAM_FOOT], ("none", None))
        self.assertEqual(self.tone(None)[FAM_FOOT], ("?", None))


class FamiliesText(TablesCase):
    """T481's K3 (CB1 fix 2): the catalog's `families_text`, its rows counted in words."""

    def test_many_and_one(self):
        doc = catalogs.contracts_doc(self.ref(briefs=briefs_doc()))
        self.assertEqual(doc["families_text"], "%d families in this build's table" % len(doc["rows"]))
        self.assertGreater(len(doc["rows"]), 1)
        d = briefs_doc()
        d["families"] = {FAM: d["families"][FAM]}
        d["contracts"] = {k: r for k, r in d["contracts"].items() if r["family"] == FAM}
        doc = catalogs.contracts_doc(self.ref(briefs=d))
        self.assertEqual((len(doc["rows"]), doc["families_text"]), (1, "1 family in this build's table"))


class RealTableCards(unittest.TestCase):
    """Real table (dashboard/reference/ as committed): stage CB1's lookups over every family and class."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData(prices=Path(tempfile.gettempdir()) / "scdash-no-such-prices.json")
        cls.raw = json.loads((config.REFERENCE_DIR / "briefs.json").read_text(encoding="utf-8"))
        cls.ships = json.loads((config.REFERENCE_DIR / "ships.json").read_text(encoding="utf-8"))["ships"]

    def test_stock_fit(self):
        """[seen 2026-12-08] the Liberator and the M80 as ruling U83 gives them; every
        class answers its row's `fit` exactly, and no mount of any answer is None (the slimming hook's
        trap: a mount's values are all numbers, as the cargo grids' are)."""
        lib = {"guns": [], "racks": [{"size": 4, "n": 4}], "shields": [{"size": 3, "n": 2}],
               "turrets": {"guns": [{"size": 5, "n": 2}, {"size": 3, "n": 4}], "racks": [], "unlisted": 2}}
        self.assertEqual(self.ref.stock_fit("ANVL_Liberator"), lib)
        self.assertEqual(self.ref.stock_fit("anvl_liberator"), lib)
        self.assertEqual(self.ref.stock_fit("ORIG_m80"), {
            "guns": [{"size": 5, "n": 2}, {"size": 4, "n": 2}], "racks": [{"size": 4, "n": 4}],
            "shields": [{"size": 2, "n": 2}], "turrets": {"guns": [], "racks": [], "unlisted": 0}})
        self.assertIsNone(self.ref.stock_fit("AEGS_Javelin"))
        self.assertIsNone(self.ref.stock_fit("EXMP_No_Such_Class"))
        a = self.ref.stock_fit("ORIG_m80")
        a["guns"].clear()
        self.assertEqual(len(self.ref.stock_fit("ORIG_m80")["guns"]), 2)
        with_fit = 0
        for cls, row in self.ships.items():
            got = self.ref.stock_fit(cls)
            self.assertEqual(got, row.get("fit"), cls)
            if got is None:
                continue
            with_fit += 1
            for mounts in (got["guns"], got["racks"], got["shields"], got["turrets"]["guns"], got["turrets"]["racks"]):
                for m in mounts:
                    self.assertTrue(isinstance(m, dict) and type(m["size"]) is int and type(m["n"]) is int, (cls, m))
        self.assertEqual(with_fit, sum(1 for r in self.ships.values() if r.get("fit") is not None))
        self.assertGreater(with_fit, 900)

    def test_every_part_of_every_family(self):
        n = 0
        for key in self.ref.family_keys():
            self.assertEqual(self.ref.family_contracts(key, None), self.ref.family_contracts(key))
            for tier in self.ref.family(key)["tiers"]:
                got = self.ref.family_contracts(key, tier)
                self.assertEqual(len(got), self.ref.family_span(key, tier)["contracts"], (key, tier))
                self.assertTrue(set(got) <= set(self.ref.family_contracts(key)))
                card = catalogs.family_card(self.ref, key, tier)
                self.assertIsNotNone(card)
                for k in ("encounter", "needs", "offered", "harm"):
                    self.assertLessEqual(len(card[k] or ""), catalogs.CARD_CHARS, (key, tier, k))
                self.assertFalse((card["encounter"] or "").endswith("…"), (key, tier))
                n += 1
        self.assertGreater(n, 100)

    def test_a_card_with_an_unknown_people_count(self):
        """[seen 2026-12-08, build 4.10.201.48085] The lead's ruling on review T469 P1: the encounters of
        eckhart-security/eliminate-all (on foot) count ?, 10, 11 and 20 people, and its card says so."""
        if self.raw["_meta"]["build"] != "4.10.201.48085":
            self.skipTest("the case was read on build 4.10.201.48085")
        self.assertEqual(catalogs.family_card(self.ref, "eckhart-security/eliminate-all/foot/lawful")["encounter"],
                         "People: up to 20, some ?, Pirates, Pyro Outlaw")

    def test_the_rows_new_keys(self):
        data, _rev = catalogs.build_contracts(self.ref)
        doc = json.loads(data.decode("utf-8"))
        cells = 0
        for r in doc["rows"]:
            self.assertIn("harm", r)
            if r["site"] is None:
                continue
            cells += 1
            self.assertIn("own_text", r["site"])
            self.assertEqual(r["site"]["own_text"] is None, r["site"]["own_not_hostile"] == "none", r["key"])
            if r["site"]["own_text"]:
                self.assertFalse(r["site"]["own_text"].endswith("…"), r["key"])
        self.assertTrue(cells)
        self.assertLess(len(data), CATALOG_BOUND, "ruling U38 point 7: the bound")

    def test_every_card(self):
        """Every family's card without a part: the row's words, no tone, no `up_to`, the long texts within
        CARD_CHARS, and no encounter cut (a cut one would mean the bound is too small for this build)."""
        data, _rev = catalogs.build_contracts(self.ref)
        rows = {r["key"]: r for r in json.loads(data.decode("utf-8"))["rows"]}
        seven = 0
        for key in self.ref.family_keys():
            card = catalogs.family_card(self.ref, key)
            row = rows[key]
            for k in ("giver", "shape", "setting", "law", "contracts", "systems", "rep", "blueprints", "marks",
                      "group", "pay", "pay_from", "site", "harm"):
                self.assertEqual(card[k], row[k], (key, k))
            self.assertEqual((card["solo"], card["risk"]), ((row["solo"] or {}).get("text"), (row["risk"] or {}).get("text")))
            self.assertFalse([k for k in card if k.endswith("_tone") or k == "up_to"])
            for k in ("encounter", "needs", "offered", "harm"):
                self.assertLessEqual(len(card[k] or ""), catalogs.CARD_CHARS, (key, k))
            self.assertFalse((card["encounter"] or "").endswith("…"), key)
            offered = [p for p in self.raw["families"][key].get("offered") or [] if isinstance(p, str)]
            if len(offered) == 7:
                seven += 1
                if len("; ".join(offered)) > catalogs.CARD_CHARS:
                    self.assertRegex(card["offered"], r"; \+\d+ more$", key)
                else:                                     # 5.0's Covalex family: seven short pieces, all drawn
                    self.assertEqual(card["offered"], "; ".join(offered), key)
        if self.raw["_meta"]["build"] in ("4.10.201.48085", "5.0.205.33738", "5.0.205.51942"):
            self.assertGreaterEqual(seven, 1, "[seen 2026-12-08, 2026-12-18] a family offered in 7 pieces")


def types_server(svc):
    srv = service.Server(0, "t" * 43, logger=svc.log)
    svc._register(srv)
    return srv


class Req:
    def __init__(self, body):
        self.json = body


class InService(Case):
    """The catalogs in the service: built once per run at the start of start_reading, outside the lock;
    the 503s; `hints.catalog_revs`; stage FW1's contracts group judged by the committed table."""

    def started(self, ref=None, build=True):
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        if ref is not None:
            svc.reader.state.ref = ref
        if build:
            svc.start_reading()
        else:
            with mock.patch.object(svc, "_build_catalogs"):
                svc.start_reading()
        self.drain(svc)
        return svc

    def board(self, svc):
        return json.loads(svc.hub.latest)["board"]

    def invented(self, **kw):
        t = Tables(briefs=briefs_doc(), prices=PRICES, **kw)
        self.addCleanup(t.cleanup)
        return t.ref()

    def test_the_routes_are_read_routes(self):
        srv = types_server(self.make())
        for path, fn in (("/api/catalog/contracts", "_api_catalog_contracts"), ("/api/catalog/goods", "_api_catalog_goods"),
                         ("/api/catalog/blueprints", "_api_catalog_blueprints")):
            guard, f = srv.routes[path]["GET"]
            self.assertIs(guard, READ, path)
            self.assertEqual(f.__name__, fn)

    def test_served_with_the_revs_in_the_payload(self):
        svc = self.started(self.invented())
        revs = self.board(svc)["picks"]["catalog_revs"]
        for name, route in (("contracts", svc._api_catalog_contracts), ("goods", svc._api_catalog_goods)):
            status, (body, ctype, _extra) = route(None)
            self.assertEqual((status, ctype), (200, "application/json; charset=utf-8"))
            self.assertEqual(json.loads(body.decode("utf-8"))["rev"], revs[name], name)
            self.assertRegex(revs[name], r"^[0-9a-f]{12}$")
        # Stage AC1: the invented tables hold no blueprints.json, so the blueprint catalog cannot be built
        # (until AC1 the route answered "no table" whatever the tables held).
        self.assertIsNone(revs["blueprints"])
        self.assertEqual(svc._api_catalog_blueprints(None), (503, {"error": "the catalog could not be built: TableError"}))

    def test_once_per_run_and_with_the_lock_free(self):
        calls, free = [], []
        real_c, real_g = catalogs.build_contracts, catalogs.build_goods
        self.inst.write_log(MINING_CUT)
        svc = self.make(running=True)
        svc.reader.state.ref = self.invented()

        def spy(real):
            def f(*a, **kw):
                # From another thread (review F2): the loop's lock is an RLock, which the building
                # thread could take again even while it holds it.
                calls.append(real.__name__)

                def try_lock():
                    ok = svc._lock.acquire(timeout=0.2)
                    if ok:
                        svc._lock.release()
                    free.append(ok)
                t = threading.Thread(target=try_lock)
                t.start()
                t.join()
                return real(*a, **kw)
            return f
        with mock.patch.object(catalogs, "build_contracts", spy(real_c)), \
                mock.patch.object(catalogs, "build_goods", spy(real_g)):
            svc.start_reading()
            self.drain(svc)
            svc._build_catalogs()
            svc.tick()
        self.assertEqual(sorted(calls), ["build_contracts", "build_goods"])
        self.assertEqual(free, [True, True])

    def test_before_the_build(self):
        svc = self.make()
        self.assertEqual(svc._api_catalog_contracts(None), (503, {"error": "the catalog is not built yet"}))
        self.assertEqual(svc._api_catalog_goods(None), (503, {"error": "the catalog is not built yet"}))
        self.assertEqual(svc.board_hints["catalog_revs"], {"contracts": None, "goods": None, "blueprints": None, "shops": None})

    def test_no_brief_table_and_a_failing_build(self):
        t = Tables(briefs=None, prices=None)
        self.addCleanup(t.cleanup)
        with mock.patch.object(catalogs, "goods_doc", side_effect=KeyError("x")):
            svc = self.started(t.ref())
        self.assertEqual(svc._api_catalog_contracts(None), (503, {"error": "the catalog could not be built: TableError"}))
        self.assertEqual(svc._api_catalog_goods(None), (503, {"error": "the catalog could not be built: KeyError"}))
        revs = dict(self.board(svc)["picks"]["catalog_revs"])
        self.assertIsInstance(revs.pop("shops"), str)            # T1079: the shops stand on a table of their own
        self.assertEqual(revs, {"contracts": None, "goods": None, "blueprints": None})
        self.assertEqual(svc.errors, 0)

    def test_no_price_table_is_200_with_no_rows(self):
        t = Tables(briefs=briefs_doc(), prices=None)
        self.addCleanup(t.cleanup)
        svc = self.started(t.ref())
        status, (body, _c, _e) = svc._api_catalog_goods(None)
        doc = json.loads(body.decode("utf-8"))
        self.assertEqual((status, doc["rows"], doc["prices_from"]), (200, [], None))

    def test_the_contracts_group_is_judged_by_the_committed_table(self):
        """Stage FW1's group comes alive: a family set through POST /api/picks/group against the
        committed briefs.json, in another case, reads back in the table's spelling with its words."""
        svc = self.started(RefData(prices=self.inst.data / "no-prices.json"))
        status, _body = svc._api_picks_group(Req({"group": "contracts", "items": [
            {"key": "Bounty-Hunters-Guild/Ship-Bounty/Ship/Lawful", "up_to": "Hard"}]}))
        self.assertEqual(status, 200)
        svc._board_next_ms = 0
        svc.tick()
        got = self.board(svc)["picks"]["contracts"]["items"]
        self.assertEqual(got, [{"key": "bounty-hunters-guild/ship-bounty/ship/lawful", "giver": "Bounty Hunters Guild",
                                "shape": "Ship bounty", "up_to": "Hard", "up_to_word": "up to Hard",
                                "taken": "Guild hall board, some in the mobiGlas"}])      # T1076: 5.0's boards
        self.assertEqual(svc._api_picks_group(Req({"group": "contracts", "items": [{"key": "no/such/family/-"}]}))[0], 400)


# ---------------------------------------------------------------------------- blueprints (stage AC1: the catalog)

SHARE1, SHARE2 = "Example_Pool_Share1", "Example_Pool_Share2"   # two invented pools that share one blueprint
DRIVE = "qdrv-s03-example-drive"


def _need(resource, amount, unit="SCU", ore=None, q=None, alt=False, slot="Casing"):
    return {"resource": resource, "ore": ore, "amount": amount, "unit": unit, "min_quality": q, "slot": slot, "alt": alt}


def _bprow(key, name="Example Thing", kind="armor", slot=None, size=None, time_s=None, needs=(), stats=(), pools=()):
    return {"key": key, "name": name, "name_src": "game", "kind": kind, "slot": slot, "size": size, "time_s": time_s,
            "needs": list(needs), "stats": list(stats), "pools": list(pools)}


def blueprints_doc():
    """An invented blueprint table: the example row in two pools; a row with no time, needs or
    pools; two keys with one normal form; a row in a pool no contract hands out."""
    return {"_meta": {"build": "4.10.201.48085", "change": CHANGE, "generated_by": "invented", "lookup": "invented",
                      "counts": {"blueprints": 5}},
            "rows": [_bprow("armr-example-helmet"),
                     _bprow("Qdrv-Twin", name="Twin A"), _bprow("qdrv-twin", name="Twin B"),
                     _bprow(DRIVE, name="Example Drive", kind="ship components", slot="QuantumDrive", size=3, time_s=1710,
                            needs=[_need("Agricium", 4.28, ore="Agricium", q=600),
                                   _need("Example Gem", 3, unit="count", alt=True, slot="Lens")],
                            stats=["Fuel use", "Speed"], pools=[SHARE1, SHARE2]),
                     _bprow("wpn-example-orphan", pools=["Example_Pool_Nobody"])]}


def shared_briefs():
    """briefs_doc() with SHARE1 and SHARE2 handed out by three families: FAM through two contracts (SHARE1 at
    0.25 from a pool of 30, SHARE2 at 1.0 from 12), FAM_GROUP at 0.25 from 30, FAM_MIXED at 0.25 from 12. FAM_FOOT's
    only entries have chances that count for nothing; FAM_NONE's sub row names SHARE1 at 1.0 but its parent
    names nothing, and a sub row reads its parent's row; FAM's sub row Guild_Bounty_Easy_01_0 copies its parent."""
    d = briefs_doc()
    c = d["contracts"]
    c["Guild_Bounty_Easy_01"]["blueprints"] = [_bp(SHARE1, 30, 0.25)]
    c["Guild_Bounty_Easy_01_0"]["blueprints"] = [_bp(SHARE1, 30, 0.25)]
    c["Guild_Bounty_Hard_01"]["blueprints"] = [_bp(SHARE2, 12, 1.0), _bp("Example_Pool_B", 12, 0.25)]
    c["Aardvark_Defend_01"]["blueprints"] = [_bp(SHARE1, 30, 0.25)]
    c["Zed_Haul_01"]["blueprints"] = [_bp(SHARE2, 12, 0.25)]
    c["Gang_Eliminate_Agree"]["blueprints"] = [_bp(SHARE1, 30, 0), _bp(SHARE1, 30, 1.5), _bp(SHARE2, 12, True),
                                               _bp(SHARE2, 12, "0.5"), _bp(SHARE2, 12, float("nan"))]
    c["Story_Example_01_0"] = dict(c["Story_Example_01"], sub_of="Story_Example_01", blueprints=[_bp(SHARE1, 30, 1.0)])
    return d


def write_table(folder, doc):
    (Path(folder) / "blueprints.json").write_bytes(doc if isinstance(doc, bytes) else json.dumps(doc).encode("utf-8"))


class BlueprintLookups(TablesCase):
    """The loader and the three lookups (stage AC1)."""

    def bp_ref(self, doc=None, briefs=None):
        t = self.tables(briefs=shared_briefs() if briefs is None else briefs)
        if doc is not False:
            write_table(t.dir, blueprints_doc() if doc is None else doc)
        return t.ref()

    def test_a_row_of_each_wrong_shape_is_left_out_and_nothing_raises(self):
        need = _need("Exampleite", 1.5)
        doc = {"_meta": {}, "rows": [5, "x", None, [1], {"name": "no key"}, {"key": ""}, {"key": "k" * 121},
                                      {"key": 7, "needs": []}, _bprow("dup"), _bprow("dup", name="again"),
                                      _bprow("textual", time_s="1710"), dict(_bprow("dicty"), needs={"a": need}),
                                      _bprow("forty", needs=[need] * 40), _bprow("good", needs=[need], stats=["S"] * 20,
                                                                                    pools=["P%d" % i for i in range(40)]),
                                      dict(_bprow("odd"), name=5, kind=["armor"], size="3", stats="Speed", pools=None,
                                           needs=[{"resource": 5, "amount": "4", "unit": None, "alt": "yes"}, 3])]}
        ref = self.bp_ref(doc)
        self.assertTrue(ref.has_blueprints())
        self.assertEqual(ref.blueprint_keys(), ("textual", "dicty", "forty", "good", "odd"))
        self.assertIsNone(ref.blueprint("dup"), "a key the table names twice is left out")
        self.assertIsNone(ref.blueprint("textual")["time_s"])
        self.assertEqual(ref.blueprint("dicty")["needs"], [])
        self.assertEqual(len(ref.blueprint("forty")["needs"]), refdata.BP_NEEDS)
        good = ref.blueprint("good")
        self.assertEqual((len(good["stats"]), len(good["pools"])), (refdata.BP_STATS, refdata.BP_POOLS))
        self.assertEqual(ref.blueprint("odd"), {"key": "odd", "name": None, "name_src": "game", "kind": None, "slot": None,
                                                "size": None, "time_s": None, "stats": [], "pools": [],
                                                "needs": [{"resource": None, "ore": None, "amount": None, "unit": None,
                                                           "min_quality": None, "slot": None, "alt": None}]})
        self.assertEqual(ref.loaded[-1], "blueprints")

    def test_a_missing_table_and_one_that_is_not_json(self):
        for doc in (False, b'{"rows": [', b"[1, 2]", b'{"rows": {}}'):
            with self.subTest(doc=doc):
                ref = self.bp_ref(doc)
                self.assertFalse(ref.has_blueprints())
                self.assertIsNone(ref.blueprint(DRIVE))
                self.assertIsNone(ref.families_awarding(DRIVE))
                self.assertEqual(ref.blueprint_keys(), ())
                self.assertIn("blueprints (missing)", ref.loaded)
                with self.assertRaises(catalog.TableError):
                    catalogs.blueprints_doc(ref)

    def test_blueprint_spelling(self):
        ref = self.bp_ref()
        self.assertEqual(ref.blueprint("QDRV-S03-EXAMPLE-DRIVE")["key"], DRIVE)
        self.assertEqual(ref.blueprint("Qdrv-Twin")["name"], "Twin A")
        self.assertEqual(ref.blueprint("qdrv-twin")["name"], "Twin B")
        self.assertIsNone(ref.blueprint("QDRV-TWIN"), "two keys with one normal form answer only to themselves")
        for bad in (None, 5, "", "x" * (refdata.MAX_LOOKUP + 1), "nope"):
            self.assertIsNone(ref.blueprint(bad), bad)
        a = ref.blueprint(DRIVE)
        a["needs"].clear()
        self.assertEqual(len(ref.blueprint(DRIVE)["needs"]), 2, "a new dict on every call")
        self.assertEqual(list(a), list(refdata.BP_FIELDS))
        self.assertEqual(ref.blueprint_keys(), ("armr-example-helmet", "Qdrv-Twin", "qdrv-twin", DRIVE, "wpn-example-orphan"))

    def test_up_r56_three_families_each_once(self):
        got = self.bp_ref().families_awarding(DRIVE)
        self.assertEqual(got, [
            {"family": FAM, "giver": "Example Guild", "shape": "Ship bounty", "chance": 1.0, "pool_size": 12},
            {"family": FAM_MIXED, "giver": "Zed Haulers", "shape": "Haul A to B", "chance": 0.25, "pool_size": 12},
            {"family": FAM_GROUP, "giver": "Aardvark Co", "shape": "Defend", "chance": 0.25, "pool_size": 30}])
        self.assertEqual(self.bp_ref().families_awarding(DRIVE.upper()), got, "the key read as blueprint() reads it")

    def test_a_sub_row_reads_its_parent(self):
        d = shared_briefs()
        d["contracts"]["Story_Example_01"]["blueprints"] = [_bp(SHARE1, 30, 0.5)]
        d["contracts"]["Story_Example_01_0"]["blueprints"] = None
        got = {r["family"]: r["chance"] for r in self.bp_ref(briefs=d).families_awarding(DRIVE)}
        self.assertEqual(got[FAM_NONE], 0.5)
        d["contracts"]["Story_Example_01"]["family"] = FAM_FOOT        # the parent elsewhere: the sub row still counts
        got = {r["family"]: r["chance"] for r in self.bp_ref(briefs=d).families_awarding(DRIVE)}
        self.assertEqual((got[FAM_NONE], got[FAM_FOOT]), (0.5, 0.5))

    def test_nothing_handed_out_and_no_brief_table(self):
        ref = self.bp_ref()
        self.assertEqual(ref.families_awarding("wpn-example-orphan"), [])
        self.assertEqual(ref.families_awarding("armr-example-helmet"), [])
        self.assertIsNone(ref.families_awarding("nope"))
        t = Tables(briefs=None)
        self.addCleanup(t.cleanup)
        write_table(t.dir, blueprints_doc())
        self.assertIsNone(t.ref().families_awarding(DRIVE))
        self.assertTrue(t.ref().has_blueprints())

    def test_a_pool_size_that_is_not_a_whole_number(self):
        d = shared_briefs()
        d["contracts"]["Guild_Bounty_Hard_01"]["blueprints"] = [_bp(SHARE2, 12.5, 1.0)]
        got = self.bp_ref(briefs=d).families_awarding(DRIVE)
        self.assertEqual((got[0]["family"], got[0]["pool_size"]), (FAM, None))


class BlueprintCatalog(TablesCase):
    """The blueprint catalog (stage AC1)."""

    def answer(self, doc=None, briefs=None):
        t = self.tables(briefs=shared_briefs() if briefs is None else briefs)
        write_table(t.dir, blueprints_doc() if doc is None else doc)
        ref = t.ref()
        data, rev = catalogs.build_blueprints(ref)
        return json.loads(data.decode("utf-8")), data, rev, ref

    def test_the_example_row(self):
        doc, _data, rev, _ref = self.answer()
        self.assertEqual(list(doc), ["schema", "rev", "blueprints_text", "rows"])
        self.assertEqual((doc["schema"], doc["rev"]), (1, rev))
        self.assertEqual(doc["blueprints_text"], "5 blueprints in this build's table")
        row = next(r for r in doc["rows"] if r["key"] == DRIVE)
        self.assertEqual(row, {"key": DRIVE, "name": "Example Drive", "kind": "Ship component", "slot": "Quantum drive",
                               "size": "S3", "time": "28 min", "value_time": 1710,
                               "needs": "Agricium 4.28, Example Gem 3 (a choice)", "min_quality": "600",
                               "stats": "Fuel use, Speed", "from": "3 contract families", "from_n": 3})
        self.assertEqual([r["key"] for r in doc["rows"]], ["armr-example-helmet", "Qdrv-Twin", "qdrv-twin", DRIVE,
                                                           "wpn-example-orphan"], "the table's order")

    def test_a_row_with_nothing(self):
        doc = self.answer()[0]
        self.assertEqual(doc["rows"][0], {"key": "armr-example-helmet", "name": "Example Thing", "kind": "Armor",
                                          "slot": None, "size": None, "time": None, "value_time": None, "needs": None,
                                          "min_quality": None, "stats": None, "from": "No contract family", "from_n": 0})

    def test_from_with_no_brief_table_and_one_family(self):
        t = Tables(briefs=None)
        self.addCleanup(t.cleanup)
        write_table(t.dir, blueprints_doc())
        row = next(r for r in catalogs.blueprints_doc(t.ref())["rows"] if r["key"] == DRIVE)
        self.assertEqual((row["from"], row["from_n"]), ("?", None))
        self.assertEqual(catalogs.from_text([{}]), ("1 contract family", 1))
        self.assertEqual(catalogs.blueprint_count_text(1), "1 blueprint in this build's table")
        self.assertEqual(catalogs.blueprint_count_text(1627), "1,627 blueprints in this build's table")

    def test_twenty_needs_cut_at_a_whole_piece(self):
        needs = [_need("Exampleite %02d" % i, 1.25 + i) for i in range(20)]
        doc = blueprints_doc()
        doc["rows"].append(_bprow("many", needs=needs))
        row = next(r for r in self.answer(doc)[0]["rows"] if r["key"] == "many")
        self.assertLessEqual(len(row["needs"]), catalogs.CARD_CHARS)
        shown, _sep, more = row["needs"].rpartition(", +")
        pieces = shown.split(", ")
        self.assertEqual(pieces[0], "Exampleite 19 20.2", "the largest SCU amount first")
        self.assertTrue(all(p.startswith("Exampleite ") and len(p.split(" ")) == 3 for p in pieces), "whole pieces")
        self.assertEqual(more, "%d more" % (20 - len(pieces)))

    def test_the_small_words(self):
        self.assertEqual(catalogs.slot_text("Char_Armor_Helmet.Medium"), "Char armor helmet medium")
        self.assertEqual(catalogs.slot_text("WeaponGun.Gun"), "Weapon gun gun")
        self.assertEqual(catalogs.slot_text("EMP"), "EMP")
        self.assertIsNone(catalogs.slot_text(None))
        self.assertEqual([catalogs.kind_text(k) for k in ("armor", "personal weapons", "ship weapons", "gadgets", "FPSGadgets", 5)],
                         ["Armor", "Personal weapon", "Ship weapon", "Gadget", "FPSGadgets", None])
        self.assertEqual([catalogs.size_text(s) for s in (3, 0, 3.0, -1, True, "3", None)], ["S3", "S0", "S3", None, None, None, None])
        self.assertEqual([catalogs.time_text(s) for s in (0, 59, 1710, 3599, 3600, 6420, 7500, 7559, None, "9", True)],
                         ["1 min", "1 min", "28 min", "59 min", "1 h 00 min", "1 h 47 min", "2 h 05 min", "2 h 05 min",
                          None, None, None])
        self.assertEqual(catalogs.min_quality_text([{"min_quality": 600}, {"min_quality": 1000}, {"min_quality": None}]), "1,000")
        self.assertIsNone(catalogs.min_quality_text([{"min_quality": True}]))
        self.assertEqual(catalogs.blueprint_needs_text([_need("Gem", 2, unit="count"), _need("Big", 9.5), _need("Small", 0.04)]),
                         "Big 9.5, Small 0.04, Gem 2")
        self.assertEqual(catalogs.blueprint_needs_text([_need("Choice", 1, alt=True), _need("Whole", 1, alt=None)]),
                         "Choice 1 (a choice), Whole 1")

    def test_every_text_cut_and_cleaned(self):
        doc = blueprints_doc()
        doc["rows"].append(_bprow("long", name="N\u202e" + "x" * 300, kind="k" * 300, slot="S" * 300, stats=["s" * 300]))
        row = next(r for r in self.answer(doc)[0]["rows"] if r["key"] == "long")
        self.assertEqual(len(row["name"]), catalogs.TEXT_CHARS)
        self.assertNotIn("\u202e", row["name"])
        self.assertLessEqual(len(row["kind"]), catalogs.TEXT_CHARS)
        self.assertLessEqual(len(row["slot"]), catalogs.TAG_CHARS)
        self.assertLessEqual(len(row["stats"]), catalogs.CARD_CHARS)


class BlueprintsInService(InService):
    """The blueprint catalog's route and rev (stage AC1), and the crafts pick group on a service with an
    invented blueprint table."""

    def bp_tables(self, table=True):
        t = Tables(briefs=shared_briefs(), prices=PRICES)
        self.addCleanup(t.cleanup)
        if table:
            write_table(t.dir, blueprints_doc())
        return t.ref()

    def test_served_with_its_rev_in_the_payload(self):
        ref = self.bp_tables()
        want, rev = catalogs.build_blueprints(ref)
        svc = self.started(ref)
        status, (body, ctype, _extra) = svc._api_catalog_blueprints(None)
        self.assertEqual((status, ctype, body), (200, "application/json; charset=utf-8", want))
        self.assertEqual(self.board(svc)["picks"]["catalog_revs"]["blueprints"], rev)
        self.assertRegex(rev, r"^[0-9a-f]{12}$")

    def test_no_blueprint_table_is_503_and_the_others_still_answer(self):
        svc = self.started(self.bp_tables(table=False))
        self.assertEqual(svc._api_catalog_blueprints(None), (503, {"error": "the catalog could not be built: TableError"}))
        self.assertEqual((svc._api_catalog_contracts(None)[0], svc._api_catalog_goods(None)[0]), (200, 200))
        revs = self.board(svc)["picks"]["catalog_revs"]
        self.assertIsNone(revs["blueprints"])
        self.assertRegex(revs["contracts"], r"^[0-9a-f]{12}$")
        self.assertEqual(svc.errors, 0)

    def test_the_crafts_group_is_judged_by_the_table(self):
        svc = self.started(self.bp_tables())
        status, _body = svc._api_picks_group(Req({"group": "crafts", "items": [{"key": DRIVE.upper()}]}))
        self.assertEqual(status, 200)
        self.assertEqual(svc.user_data["picks"]["crafts"]["items"], [{"key": DRIVE}], "the table's spelling is stored")
        svc._board_next_ms = 0
        svc.tick()
        self.assertEqual(self.board(svc)["picks"]["crafts"]["items"], [{"key": DRIVE, "name": "Example Drive"}])
        status, body = svc._api_picks_group(Req({"group": "crafts", "items": [{"key": "nope"}]}))
        self.assertEqual((status, body), (400, {"error": "no such blueprint: nope"}))
        goods = svc._api_picks_group(Req({"group": "goods", "items": [{"key": "Unobtainium"}]}))
        self.assertEqual(goods, (400, {"error": "no such commodity: Unobtainium"}), "refused as a goods key is")
        missing = self.started(self.bp_tables(table=False))
        self.assertEqual(missing._api_picks_group(Req({"group": "crafts", "items": [{"key": DRIVE}]}))[0], 409)


if __name__ == "__main__":
    unittest.main()
