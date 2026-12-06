"""The brief table's lookups and the contract and goods catalogs (UPDATES stage FW3):
`RefData.has_briefs`, `family`, `family_span`, `brief`, `ladder`, `site_for`, `pay_estimate`,
`pay_source`, `infraction` and the catalogs' readers; `scdash/catalogs.py`; `GET /api/catalog/contracts`,
`/api/catalog/goods`, `/api/catalog/blueprints` and `hints.catalog_revs`.

Requirements: UP-R14 (every lookup None or false on a table missing, not JSON, an array, without
`sites` or `encounters`, with null encounter keys; none raises), UP-R15 (each catalog once per run, a
`rev` that follows the content, the 503s, no unworded number, the size bounds), UP-R16 (group content
last), UP-R17 (the goods' buy, sell and margin), UP-R51's `site_for` clause, UP-R54's lookup (the
estimates' condition, "est." before every estimate and never before a record's figure), UP-R55's last
clause (`family_span` over the contracts at or below a tier), §10 item 2 (the table's spelling), and
stage FW1's `contracts` group judged by the committed table.

Every table here is invented, in the plan's shapes (§5.3.1, §5.3.7, §5.3.8, §5.3.9, §5.3.10): game
words and example names only, nothing of SCMDB's. The tests marked "real table" read
dashboard/reference/ as committed.

Run: python -m unittest discover -s dashboard/tests -p "test_catalogs.py"
"""
import copy
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import test_service_helpers as h
from scdash import catalogs, config, refdata, service
from scdash.refdata import RefData
from scdash.server import READ
from test_service import Case

MINING_CUT = h.RUN_A.read_bytes()[:10756]
FAM = "example-guild/ship-bounty/ship/lawful"
FAM_GROUP = "aardvark-co/defend/ship/-"
FAM_MIXED = "zed-haulers/haul-a-b/-/lawful"
FAM_FOOT = "example-gang/eliminate-target/foot/unlawful"
FAM_NONE = "-/story/-/-"
CHANGE = "13220821"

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
    """An invented brief table: FAM at four tiers and two with none (UP-R55), a group-content family,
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
        "Guild_Bounty_Extra_02": _row(FAM, None, (5, 5), risk=7),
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
                     marks={"from_start": "all", "at_percent_left": None}, mental=[3, 3], risk=[2, 7]),
        FAM_GROUP: _family("Aardvark Co", "defend", "ship", None, None, {"Super": 2}, contracts=2, mental=[7, 7], risk=[5, 6],
                           rank=None, rep=None),
        FAM_MIXED: _family("Zed Haulers", "haul-a-b", None, True, None, {"Easy": 1, "Super": 1}, contracts=2, mental=[3, 7], risk=[3, 3],
                           pay=[33250, 33250], has_deadline="some", rank=None, view="cargo"),
        FAM_FOOT: _family("Example Gang", "eliminate-target", "foot", False, None, {}, contracts=3,
                          site={"sites": 3, "indoors": 2, "open": 1, "own_not_hostile": 1, "no_list": 1},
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
                                                            "hours": 1}},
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


# ---------------------------------------------------------------------------- UP-R14: what the tables lack

def all_lookups(ref):
    """Every lookup of §5.3.10 FW3 builds, with the catalogs' readers, on an invented key."""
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
    """UP-R14: None (or false, or ()) for what the tables lack; nothing raises."""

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
                         {"candidates": 2, "where": None, "own_not_hostile": None})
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
        self.assertNotIn("classes", json.dumps(ref._brief_table().encounters, default=str), "never kept (UP-R12)")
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
        """UP-R55's last clause, worked by hand: Easy (twice: a sub row is counted, as the builder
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
        self.assertEqual((whole["contracts"], whole["rank"], whole["risk"]), (7, [0, 5], [2, 7]))
        self.assertEqual(whole["blueprints"], {"pools": 3, "chance": [0.25, 1.0]})
        self.assertIsNone(ref.family_span(FAM, "Super"), "a tier the family lacks")
        self.assertIsNone(ref.family_span(FAM, "Intro"))
        self.assertIsNone(ref.family_span(FAM_GROUP, "Easy"))
        self.assertIsNone(ref.family_span(FAM, "hard"), "tier words are the table's own")


class SiteFor(TablesCase):
    """UP-R51's `site_for` clause."""

    def test_two_that_agree_give_the_facts(self):
        self.assertEqual(self.ref().site_for("Gang_Eliminate_Agree", None),
                         {"candidates": 2, "where": "indoors", "own_not_hostile": False})

    def test_two_that_differ_give_none_and_count_two(self):
        self.assertEqual(self.ref().site_for("Gang_Eliminate_Differ", None),
                         {"candidates": 2, "where": None, "own_not_hostile": None})

    def test_a_text_that_fits_one(self):
        ref = self.ref()
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Remote Outpost near Example Moon"),
                         {"candidates": 1, "where": "indoors", "own_not_hostile": False}, "the filler fits any text")
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "EXAMPLE field"),
                         {"candidates": 1, "where": "open", "own_not_hostile": True})
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Somewhere Else"),
                         {"candidates": 0, "where": None, "own_not_hostile": None})
        self.assertEqual(ref.site_for("Gang_Eliminate_Differ", "Remote Outpost"),
                         {"candidates": 0, "where": None, "own_not_hostile": None}, "the filler still needs its text")

    def test_a_null_list(self):
        self.assertIsNone(self.ref().site_for("Gang_Eliminate_NoList", None))

    def test_no_own_people_is_false_and_an_unread_faction_none(self):
        doc = briefs_doc()
        doc["sites"]["Example_Cave_002"]["own"] = None
        doc["sites"]["Example_Field_003"]["own"]["not_hostile"] = None
        ref = self.ref(briefs=doc)
        self.assertEqual(ref.site_facts("Example_Cave_002"), {"where": "indoors", "own_not_hostile": False})
        self.assertEqual(ref.site_facts("Example_Field_003"), {"where": "open", "own_not_hostile": None})


class PayAndLaw(TablesCase):
    """UP-R54's lookup, and `infraction`."""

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
        self.assertEqual(ref.infraction("ASSAULT"), {"name": "Assault", "felony": False, "fine_x": 1.5, "hours": 1})
        self.assertIsNone(ref.infraction("Trespass"))
        self.assertIsNone(self.ref().infraction("Assault"), "no law.json")


# ---------------------------------------------------------------------------- the contract catalog

NUMBER_KEYS = ("rank_min", "worst", "value")      # the figures §5.4 names as values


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
            "solo": {"text": "Step three", "worst": 3}, "group": "none", "group_text": None, "risk": {"text": "Without help all die", "worst": 7},
            "site": None, "marks": "From the start", "window": None, "rep": "+25 to +250",
            "pay": "20,000 to 90,000 aUEC", "pay_from": "record", "blueprints": "3 pools, 25 to 100%"})
        self.assertIsNone(doc["est_from"], "no estimate loaded")
        self.assertEqual(doc["filters"], {"view": ["combat", "cargo", "mission"], "setting": ["Ship", "On foot"],
                                          "law": ["Lawful", "Unlawful"], "system": ["Pyro", "Stanton"]})
        self.assertEqual((doc["schema"], len(doc["rows"])), (1, 5))

    def test_the_other_cells(self):
        _doc, rows = self.rows()
        mixed, none, foot = rows[FAM_MIXED], rows[FAM_NONE], rows[FAM_FOOT]
        self.assertEqual((mixed["window"], mixed["setting"], mixed["rank"], mixed["rank_min"]),
                         ("Delivery window on some", None, None, None))
        self.assertEqual(mixed["solo"], {"text": "Not soloable", "worst": 7})
        self.assertEqual((none["giver"], none["law"], none["rep"], none["pay"], none["pay_from"], none["blueprints"]),
                         (None, None, None, None, None, None))
        self.assertEqual(foot["site"], {"sites": "3", "indoors": "some", "open": "some", "own_not_hostile": "some",
                                        "text": "Indoors at 2, open at 1 of 3 sites"})

    def test_group_content_is_listed_last(self):
        """UP-R16: A to Z by giver (none last), then the family whose every contract is at step 7;
        a family with one contract at 7 (worst 7) is not group content."""
        doc, _rows = self.rows()
        self.assertEqual([r["key"] for r in doc["rows"]], [FAM_FOOT, FAM, FAM_MIXED, FAM_NONE, FAM_GROUP])
        doc2 = briefs_doc()
        doc2["contracts"]["Aardvark_Defend_02"]["mental"] = 6
        self.assertEqual(contracts_answer(self.ref(briefs=doc2))[0]["rows"][0]["key"], FAM_GROUP)

    def test_group_marks(self):
        """UP-R16, ruling U38: `group`, `group_text` and each tier's `group` over the record's
        ratings; group content (`group` "all") last."""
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
        # 3. all rated, none at 7
        self.assertEqual(marks(doc["rows"], FAM), ("none", None, [("Easy", "none"), ("Medium", "none"), ("Hard", "none"),
                                                                ("VeryHard", "none")]))
        # 4. none at 7 and a row unrated; no row rated (solo null)
        self.assertEqual(marks(doc["rows"], FAM_FOOT), ("?", None, []))
        self.assertEqual((marks(doc["rows"], FAM_NONE), rows[FAM_NONE]["solo"]), (("?", None, []), None))

        def changed(**mental):
            d = briefs_doc()
            for internal, m in mental.items():
                d["contracts"][internal]["mental"] = m
            return contracts_answer(self.ref(briefs=d))[0]["rows"]
        # 5 and 6: one at 7, the other null: some, never all, no longer last
        got = changed(Aardvark_Defend_02=None)
        self.assertEqual(marks(got, FAM_GROUP), ("some", "1 of 2 not soloable", [("Super", "some")]))
        self.assertNotEqual(got[-1]["key"], FAM_GROUP)
        # 6. the lower row of case 2 at 7: all, last (after FAM_GROUP, A to Z)
        got = changed(Zed_Haul_02=7)
        self.assertEqual(marks(got, FAM_MIXED), ("all", "2 of 2 not soloable", [("Easy", "all"), ("Super", "all")]))
        self.assertEqual([r["key"] for r in got[-2:]], [FAM_GROUP, FAM_MIXED])
        # 6. a bool, a text and a float are unrated
        for m in (True, "7", 7.0):
            with self.subTest(mental=m):
                self.assertEqual(marks(changed(Aardvark_Defend_01=m), FAM_GROUP)[:2], ("some", "1 of 2 not soloable"))
        # a tier with another row beside the step-7 one: some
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
        self.assertEqual((catalogs.group_word(0, 0, 0), catalogs.group_word(3, 3, 0), catalogs.group_word(3, 1, 2),
                          catalogs.group_word(3, 0, 0), catalogs.group_word(3, 0, 1)), ("?", "all", "some", "none", "?"))
        self.assertEqual((catalogs.group_text(41, 5), catalogs.group_text(1234, 1234), catalogs.group_text(9, 0)),
                         ("5 of 41 not soloable", "1,234 of 1,234 not soloable", None))

    def test_est_before_every_estimate_and_never_before_a_record(self):
        """UP-R54: with pay.json loaded, a family with an estimate in its span says "est." and the
        table names the source and its day; a family of record figures only never says "est."."""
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

    def test_no_number_left_unworded(self):
        """UP-R15: every number of a row is a `rank_min`, a `worst` or a `value`."""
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
        """UP-R17, worked by hand: Titanium's lowest dated buy is 7,100 at two places (the newer day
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
        self.assertEqual(ti["at"], {"example-city": {"buy": None, "sell": "9,400"},
                                    "example-outpost": {"buy": "7,100", "sell": None},
                                    "example-yard": {"buy": "7,100", "sell": "9,000"}})
        self.assertEqual((ti["pickable"], ti["legal"]), (True, None))
        self.assertNotIn("margin", rows["Gold"])
        self.assertIsNone(rows["Gold"]["buy"])
        self.assertNotIn("margin", rows["Distilled Spirits"])
        self.assertIsNone(rows["Distilled Spirits"]["sell"])
        self.assertEqual(doc["prices_from"], "UEX, newest Dec 3")
        self.assertEqual(loose_numbers(doc["rows"]), [])

    def test_the_lowest_buy_and_the_highest_sell_of_different_figures(self):
        """UP-R17 with figures that differ (review F1): of two dated buys the lower wins whatever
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
        row = {r["key"]: r for r in goods_answer(self.ref(prices=PRICES), Names())[0]["rows"]}["Titanium"]
        self.assertEqual((row["sell"]["at"], row["buy"]["at"]), ("Example City", "example-outpost"))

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


# ---------------------------------------------------------------------------- the real tables

class RealTable(unittest.TestCase):
    """Real table: dashboard/reference/briefs.json as committed (built before stages FW2b and FW2c)."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData(prices=Path(tempfile.gettempdir()) / "scdash-no-such-prices.json")
        cls.raw = json.loads((config.REFERENCE_DIR / "briefs.json").read_text(encoding="utf-8"))

    def test_family_in_the_tables_spelling(self):
        """§10 item 2."""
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
            self.assertIsNone(b["contract"]["encounter"])
            self.assertIsNone(self.ref.site_for(internal, None), "no site lists before stage FW2b")

    def test_the_contract_catalog(self):
        """UP-R15's bound (T6, first measured 2026-12-06 at 95,819 bytes for build 4.10.201.48085 with
        no pay.json, the bound that plus a fifth, rounded up; with ruling U38's group keys 106,105 bytes
        without a pay.json and 110,561 with this PC's, still under it)."""
        data, rev = catalogs.build_contracts(self.ref)
        doc = json.loads(data.decode("utf-8"))
        self.assertEqual(len(doc["rows"]), len(self.raw["families"]))
        self.assertLess(len(data), 120000)
        self.assertGreater(len(data), 50000)
        self.assertEqual(loose_numbers(doc["rows"]), [])
        self.assertTrue(all(r["pickable"] for r in doc["rows"]))
        self.assertIsNone(doc["est_from"])
        for r in doc["rows"]:
            for k, v in r.items():
                if isinstance(v, str):
                    self.assertLessEqual(len(v), 120, k)


    def test_group_marks_on_the_real_table(self):
        """Ruling U38 on the committed table: each row's marks worked out again from the raw rows."""
        data, _rev = catalogs.build_contracts(self.ref)
        doc = json.loads(data.decode("utf-8"))
        by = {}
        for row in self.raw["contracts"].values():
            by.setdefault(row["family"], []).append(row)

        def count(rows):
            ms = [r["mental"] for r in rows]
            return (len(ms), sum(1 for m in ms if type(m) is int and m == 7), sum(1 for m in ms if type(m) is not int))
        tally, tier_tally, at_sum = {}, {}, 0
        for r in doc["rows"]:
            of, at, unrated = count(by[r["key"]])
            word = catalogs.group_word(of, at, unrated)
            self.assertEqual(r["group"], word, r["key"])
            self.assertEqual(r["group_text"], "%d of %d not soloable" % (at, of) if word in ("all", "some") else None)
            for t in r["tiers"]:
                tw = catalogs.group_word(*count([x for x in by[r["key"]] if x["tier"] == t["tier"]]))
                self.assertEqual(t["group"], tw, (r["key"], t["tier"]))
                tier_tally[tw] = tier_tally.get(tw, 0) + 1
            tally[word] = tally.get(word, 0) + 1
            at_sum += at if word == "some" else 0
        self.assertLess(len(data), 120000, "ruling U38 point 7: the bound stays")
        if self.raw["_meta"]["build"] != "4.10.201.48085":
            return
        self.assertEqual(len(doc["rows"]), 170)
        self.assertEqual(tally, {"some": 20, "none": 137, "?": 13})
        self.assertEqual(tier_tally, {"all": 13, "some": 4, "none": 267, "?": 9})
        self.assertEqual(at_sum, 116)
        self.assertTrue(all(r["group"] == "some" for r in doc["rows"] if (r["solo"] or {}).get("worst") == 7))
        nulls = [r for r in doc["rows"] if r["solo"] is None]
        self.assertEqual((len(nulls), {r["group"] for r in nulls}), (9, {"?"}))
        self.assertEqual(max((r["group_text"] or "" for r in doc["rows"]), key=len), "30 of 102 not soloable")
        self.assertNotEqual(doc["rows"][-1]["group"], "all", "nothing is group content on this build")

    def test_the_goods_catalog_on_this_pcs_price_table(self):
        """UP-R15's bound for the goods catalog (T6, measured 2026-12-06: 145,795 bytes, 124 rows, from
        this PC's git-ignored data/reference/prices.json of 2026-11-27; the bound is that plus a fifth,
        rounded up). Skipped where that file is absent (a fresh clone, a worktree)."""
        path = config.DATA_DIR / "reference" / "prices.json"
        if not path.is_file():
            self.skipTest("no data/reference/prices.json on this checkout")
        data, _rev = catalogs.build_goods(RefData(prices=path))
        doc = json.loads(data.decode("utf-8"))
        self.assertLess(len(data), 180000)
        self.assertEqual(loose_numbers(doc["rows"]), [])
        self.assertTrue(all(r["legal"] is None for r in doc["rows"]))


# ---------------------------------------------------------------------------- in the service

def types_server(svc):
    srv = service.Server(0, "t" * 43, logger=svc.log)
    svc._register(srv)
    return srv


class Req:
    def __init__(self, body):
        self.json = body


class InService(Case):
    """UP-R15 in the service: built once per run at the start of start_reading, outside the lock;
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
        self.assertIsNone(revs["blueprints"])
        self.assertEqual(svc._api_catalog_blueprints(None), (503, {"error": "the catalog could not be built: no table"}))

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
        self.assertEqual(svc.board_hints["catalog_revs"], {"contracts": None, "goods": None, "blueprints": None})

    def test_no_brief_table_and_a_failing_build(self):
        t = Tables(briefs=None, prices=None)
        self.addCleanup(t.cleanup)
        with mock.patch.object(catalogs, "goods_doc", side_effect=KeyError("x")):
            svc = self.started(t.ref())
        self.assertEqual(svc._api_catalog_contracts(None), (503, {"error": "the catalog could not be built: TableError"}))
        self.assertEqual(svc._api_catalog_goods(None), (503, {"error": "the catalog could not be built: KeyError"}))
        self.assertEqual(self.board(svc)["picks"]["catalog_revs"], {"contracts": None, "goods": None, "blueprints": None})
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
                                "shape": "Ship bounty", "up_to": "Hard", "up_to_word": "up to Hard"}])
        self.assertEqual(svc._api_picks_group(Req({"group": "contracts", "items": [{"key": "no/such/family/-"}]}))[0], 400)


if __name__ == "__main__":
    unittest.main()
