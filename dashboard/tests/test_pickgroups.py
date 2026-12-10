"""The pick groups beside P1's picks (dashboard/UPDATES.md §5.2, §5.5, §6.4; stage FW1): the stored
groups and the pin read with bounds (UP-R3), the fullest block through P1's carry rule (UP-R3, §10
item 9), a missing table judging nothing (UP-R4), goods' `over` (UP-R5), the pin's `waiting` and
`dropped` (UP-R6), the payload keys in every build (UP-R7, R8), the hardest tier (UP-R55's first
two clauses), a key read back in the table's spelling (§10 item 2), and the goods group's `here` and
`here_name` (stage CG1b part L, ruling U111). The three routes, the
operations across the service and the service removing a dropped pin are in tests/test_wiring.py
(`PickGroupRoutes`, `PickGroupsInService`).

Every family, blueprint, commodity row, mission id and title here is invented. The commodity names
are the game's ordinary ones; the price rows are made up."""
import copy
import json
import random
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib  # puts dashboard/ on the path
from scdash import board, pickgroups, picks
from scdash import plan as P
from scdash.events import (ContractAccepted, ContractComplete, ContractFailed, Login, ObjectiveNew,
                           SessionStart)
from scdash.names import LocationNames
from scdash.refdata import RefData
from scdash.server import json_text
from scdash.service import apply_user_op
from scdash.state import State
from scdash.words import parse_time

T0 = parse_time("2026-11-30T16:00:00.000Z")
FAM = "bounty-hunters-guild/ship-bounty/ship/lawful"
FAM2 = "example-haulers/haul/-/lawful"
FAMILIES = {
    FAM: {"key": FAM, "giver": "Bounty Hunters Guild", "shape_word": "Ship bounty",
          "tiers": {"VeryEasy": 12, "Easy": 14, "Medium": 18, "Hard": 16, "VeryHard": 10}},
    FAM2: {"key": FAM2, "giver": "Example Haulers", "shape_word": "Haul", "tiers": {}},
}
BLUEPRINTS = {"qdrv-s03-example-drive": {"key": "qdrv-s03-example-drive", "name": "Example Drive"},
              "armr-example-helmet": {"key": "armr-example-helmet", "name": "Example Helmet"}}
COMMODITIES = ("Titanium", "Distilled Spirits", "Gold", "Agricium", "Beryl", "Copper", "Iron")
M1 = "0f3a9c1e-0000-4000-8000-00000000c0de"
M2 = "0f3a9c1e-0000-4000-8000-00000000beef"

_DIR = None


def setUpModule():
    global _DIR
    _DIR = tempfile.TemporaryDirectory()
    rows = {c: {"rows": [{"terminal": "T", "place": "arc-l1", "buy": 10, "sell": 12, "date": "2026-11-30"}]}
            for c in COMMODITIES}
    (Path(_DIR.name) / "prices.json").write_text(json.dumps({"commodities": rows}), encoding="utf-8")


def tearDownModule():
    _DIR.cleanup()


def prices_path():
    return Path(_DIR.name) / "prices.json"


def rmc_prices(folder):
    """This module's invented price table with "Recycled Material Composite" added, in `folder`."""
    rows = {c: {"rows": [{"terminal": "T", "place": "arc-l1", "buy": 10, "sell": 12, "date": "2026-11-30"}]}
            for c in COMMODITIES + ("Recycled Material Composite",)}
    (folder / "prices.json").write_text(json.dumps({"commodities": rows}), encoding="utf-8")
    return folder / "prices.json"


class StandIn(RefData):
    """RefData with the lookups stages FW3 and AC1 add (`has_briefs`, `family`, `has_blueprints`,
    `blueprint`), as pickgroups.judge's interface fixes them; each lookup ignores case."""

    def __init__(self, briefs=True, blueprints=True, families=FAMILIES, prices=None):
        super().__init__(prices=prices or prices_path())
        self._briefs, self._bps, self._fams = briefs, blueprints, families

    def has_briefs(self):
        return self._briefs

    def family(self, key):
        return next((v for k, v in self._fams.items() if k.lower() == str(key).lower()), None)

    def has_blueprints(self):
        return self._bps

    def blueprint(self, key):
        return next((v for k, v in BLUEPRINTS.items() if k.lower() == str(key).lower()), None)


class Log:
    """One invented session's events, one second apart unless told."""

    def __init__(self, ref=None, session="s1"):
        self.st = State(lib.NAMES, ref or StandIn())
        self.t, self.n, self.session = T0, 0, session
        self.apply(SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)

    def apply(self, cls, dt=1.0, **kw):
        self.t += dt
        self.n += 1
        self.st.apply(cls(session=self.session, offset=self.n, t=self.t, **kw))
        return self

    def accept(self, mid=M1, title="Verified Bounty: Example Target", dt=1.0):
        return self.apply(ContractAccepted, dt, title=title, mission_id=mid)


def plan_of(raw):
    plan, skipped = P.normalize(raw)
    assert not skipped, skipped
    return plan


TRADE_RUN = plan_of({"runs": [{"id": "r1", "name": "Spirits run", "kind": "trade", "status": "in_progress",
                               "trade": {"commodity": "Distilled Spirits", "scu": 32}}]})
TRADE_DONE = plan_of({"runs": [{"id": "r1", "name": "Spirits run", "kind": "trade", "status": "done",
                                "trade": {"commodity": "Distilled Spirits", "scu": 32}}]})
MINING_RUN = plan_of({"runs": [{"id": "r2", "name": "Run", "kind": "mining", "status": "in_progress",
                                "targets": ["Agricium"]}]})


def build(log, user=None, plan=None, hints=None, now=None):
    return board.build(log.st, plan, user, now if now is not None else log.t + 5, hints=hints)["picks"]


def group(items, at="2026-11-30T16:10:00.000Z", **kw):
    return dict({"items": items, "at": at}, **kw)


def caught(**kw):
    return dict({"caught_up": True}, **kw)


# ---------------------------------------------------------------------------- UP-R3: read with bounds

class CleanTest(unittest.TestCase):
    JUNK = (None, 0, 1.5, float("nan"), True, "x", "", [], [1], {}, {"items": "x"}, {"items": {}},
            {"items": [None, 1, "x", [], {"key": 5}, {"key": ""}, {"key": " "}, {"key": "a" * 121},
                       {"key": "a\x07"}, {"key": "a‮"}, {"key": "a\n"}, {"nokey": 1}, {"key": None}]},
            {"items": [], "at": 5}, {"items": [], "at": "never"}, {"items": [], "over": 3},
            {"items": [], "over": "run: x"}, {"mission": None}, {"mission": 5}, {"mission": "m" * 121},
            {"mission": "m\x07"}, {"mission": "ok", "at": [], "at_event": {}})

    def test_never_raises_on_any_json_value_and_stores_objects_only(self):
        rnd = random.Random(7)

        def value(depth=0):
            kinds = [None, True, 3, -1.5, "Titanium", "x" * 130, "‮", [], {}]
            if depth < 4:
                kinds += ["list", "dict", "dict"]
            k = rnd.choice(kinds)
            if k == "list":
                return [value(depth + 1) for _ in range(rnd.randint(0, 8))]
            if k == "dict":
                keys = ["items", "key", "up_to", "at", "over", "mission", "at_event", "x"]
                return {rnd.choice(keys): value(depth + 1) for _ in range(rnd.randint(0, 5))}
            return k
        cases = [{k: j} for k in pickgroups.KEYS for j in self.JUNK]
        cases += [{k: value() for k in pickgroups.KEYS} for _ in range(400)]
        for raw in cases:
            out, left = picks.clean(raw)                  # never raises
            self.assertTrue(set(out) <= set(picks.KNOWN_KEYS), raw)
            for k in pickgroups.KEYS:
                self.assertTrue(k not in out or isinstance(out[k], dict), (k, raw))
            for k in pickgroups.GROUP_NAMES:
                if k in out:
                    self.assertLessEqual(len(out[k]["items"]), pickgroups.GROUPS[k]["most"])
                    self.assertTrue(all(pickgroups.valid_key(x["key"]) for x in out[k]["items"]))
            self.assertEqual(picks.clean(out)[0], out, "read again: the same")
        self.assertEqual(pickgroups.clean_group("nope", {}), (None, ["a pick group this build does not know"]))

    def test_what_the_bounds_name_is_left_out_and_counted(self):
        items = [{"key": "Titanium"}, {"key": "titanium"}, {"key": "TI-TANIUM"}, {"key": "a" * 121},
                 {"key": "Go\x07ld"}, {"key": "Go‮ld"}, {"key": 5}, "junk",
                 {"key": "Gold", "up_to": "Hard"}, {"key": "Beryl"}, {"key": "Copper"}, {"key": "Iron"},
                 {"key": "Agricium"}, {"key": "Distilled Spirits"}]
        raw = {"goods": group(items, at="not a time", over="nope"),
               "contracts": group([{"key": FAM, "up_to": "Very hard"}, {"key": FAM2, "up_to": "VeryHard"},
                                   {"key": "x", "up_to": None}])}
        out, left = picks.clean(raw)
        self.assertEqual([x["key"] for x in out["goods"]["items"]],
                         ["Titanium", "Gold", "Beryl", "Copper", "Iron", "Agricium"])
        self.assertEqual(out["goods"]["items"][1], {"key": "Gold"}, "an up_to on goods goes, the item stays")
        self.assertEqual((out["goods"]["at"], out["goods"]["over"]), (None, None))
        self.assertEqual(out["contracts"]["items"], [{"key": FAM}, {"key": FAM2, "up_to": "VeryHard"}, {"key": "x"}])
        # twice, twice, 121, control, bidi, 5, junk, goods' up_to, past the 6th, the time, the plan
        # key, the tier word that is no tier: 12
        self.assertEqual(len(left), 12, left)
        many = {"crafts": group([{"key": "k%d" % i} for i in range(100)])}
        out, left = picks.clean(many)
        self.assertEqual(len(out["crafts"]["items"]), 4)
        self.assertIn("60 picked crafts past the first 40", left)

    def test_the_pin_is_absent_never_null(self):
        for bad in (None, 1, "x", [], {}, {"mission": ""}, {"mission": "m" * 121}, {"mission": "m‮"}):
            out, left = picks.clean({"pin": bad})
            self.assertNotIn("pin", out, bad)
            self.assertEqual(len(left), 1, bad)
        out, left = picks.clean({"pin": {"mission": M1, "at": "2026-11-30T16:20:00.000Z", "at_event": "x"}})
        self.assertEqual(out["pin"], {"mission": M1, "at": "2026-11-30T16:20:00.000Z", "at_event": None})
        self.assertEqual(left, ["a pin's event time that cannot be read"])
        user = apply_user_op({"picks": out}, ("picks_pin", None))
        self.assertNotIn("pin", user["picks"], "cleared: absent, not null")
        self.assertNotIn("pin", apply_user_op({}, ("picks_pin", None))["picks"])

    def test_known_keys_are_p1s_four_then_the_groups(self):
        self.assertEqual(picks.KNOWN_KEYS, ("ores", "ores_at", "over", "place") + pickgroups.KEYS)


def fullest(ch):
    """The fullest block the bounds allow, every key 120 characters of `ch`."""
    def key(i):
        return (ch * 120)[:118] + "%02d" % i
    return {
        "ores": [{"ore": "Gold", "min_quality": 600}], "ores_at": "2026-11-30T16:05:00.000Z", "over": None,
        "place": None,
        "contracts": group([{"key": key(i), "up_to": "VeryHard"} for i in range(6)]),
        "goods": group([{"key": key(i)} for i in range(6)], over="run:" + "r" * 40),
        "crafts": group([{"key": key(i)} for i in range(4)]),
        "pin": {"mission": key(99), "at": "2026-11-30T16:20:00.000Z", "at_event": "2026-11-30T16:19:58.120Z"},
    }


class FullestBlockTest(unittest.TestCase):
    """UP-R3, §10 item 9: the fullest block of the four groups is far under P1's 16 KB, and P1's
    `clean` (as on `main`: KNOWN_KEYS cut back to its four) carries all four through unchanged."""

    def test_under_16_kb_and_carried_whole_by_p1s_clean(self):
        for ch in ('"', "\\", "é", "\U0001f680"):          # escaped twice, one byte, two, four
            raw = fullest(ch)
            out, left = picks.clean(raw)
            self.assertEqual((out, left), (raw, []), "the fullest block reads back the same")
            groups = {k: raw[k] for k in pickgroups.KEYS}
            chars = len(json_text(groups))                 # what P1's _carry measures
            utf8 = len(json_text(groups).encode("utf-8"))
            self.assertLess(chars, 16 * 1024)
            self.assertLess(utf8, 16 * 1024)
            if ch == '"':
                print("\n[FW1] the fullest block of the four groups: %d characters as JSON" % chars)
            with mock.patch.object(picks, "KNOWN_KEYS", ("ores", "ores_at", "over", "place")):
                p1, p1_left = picks.clean(raw)
            for k in pickgroups.KEYS:
                self.assertIs(p1[k], raw[k], "P1's clean carries %s unchanged" % k)
            self.assertEqual([w for w in p1_left if w.startswith("a picks key")], [])


# ---------------------------------------------------------------------------- UP-R4: a missing table

class MissingTableTest(unittest.TestCase):
    STORED = {"contracts": group([{"key": FAM, "up_to": "Hard"}]), "goods": group([{"key": "Titanium"}], over=None),
              "crafts": group([{"key": "qdrv-s03-example-drive"}]), "pin": None}

    def refs(self):
        """Per group, refs whose table is missing: a lookup RefData lacks, a table not read."""
        nowhere = Path(_DIR.name) / "absent.json"
        # Until stage AC1 main's RefData had no blueprint lookup; since then its blueprint table is missing
        # in a folder that holds none (the tracked dashboard/reference/blueprints.json would judge).
        plain = RefData(folder=Path(_DIR.name), prices=prices_path())
        # Since stage FW3 main's RefData has the family lookups: its brief table is missing in a folder
        # that holds none.
        no_briefs = RefData(folder=Path(_DIR.name), prices=prices_path())
        return {"contracts": (no_briefs, StandIn(briefs=False)),
                "goods": (RefData(prices=nowhere), StandIn(prices=nowhere)),
                "crafts": (plain, StandIn(blueprints=False))}

    def test_judges_nothing_and_shows_an_empty_group(self):
        for name, refs in self.refs().items():
            for ref in refs:
                with self.subTest(group=name, ref=type(ref).__name__):
                    self.assertEqual(pickgroups.judge(name, self.STORED[name]["items"], ref), (False, [], 0))
                    with self.assertRaises(pickgroups.TableMissing) as e:
                        pickgroups.items_from_request(name, [{"key": "x"}], ref)
                    table = pickgroups.GROUPS[name]["table"]
                    self.assertEqual(str(e.exception), "the %s table is missing: nothing to pick from" % table)
                    user = {"picks": {k: v for k, v in self.STORED.items() if v is not None}}
                    before = copy.deepcopy(user)
                    b = build(Log(ref), user)
                    self.assertEqual(b[name], pickgroups.empty_group(name))
                    self.assertEqual(user, before, "the stored block is not touched")

    def test_the_real_price_table_judges_goods_now(self):
        ref = RefData(prices=prices_path())
        ok, kept, left = pickgroups.judge("goods", [{"key": "TITANIUM"}, {"key": "Unobtainium"}], ref)
        self.assertEqual((ok, [k[0] for k in kept], left), (True, [{"key": "Titanium"}], 1))


# ---------------------------------------------------------------------------- the payload

class PayloadTest(unittest.TestCase):
    def test_every_new_key_in_every_build_never_null_and_pure(self):
        """UP-R7, R8."""
        log = Log()
        keys = {"contracts", "goods", "crafts", "pin", "catalog_revs"}
        for user in (None, {}, {"picks": {"ores": []}}, {"picks": {"goods": group([])}}):
            b = build(log, user)
            self.assertTrue(keys <= set(b), user)
            for name in pickgroups.GROUP_NAMES:
                self.assertEqual(b[name], pickgroups.empty_group(name), "a block without them: nothing picked")
            self.assertIsNone(b["pin"])
            self.assertEqual(b["catalog_revs"], {"contracts": None, "goods": None, "blueprints": None})
        with mock.patch.object(board, "_build", side_effect=RuntimeError("x")):
            failed = board.build(log.st, None, None, log.t)["picks"]
        self.assertEqual(failed, picks.empty_block())
        self.assertTrue(keys <= set(failed))
        user = {"picks": dict(fullest("a"), contracts=group([{"key": FAM.upper(), "up_to": "Hard"}]),
                              pin={"mission": M1, "at": "2026-11-30T16:20:00.000Z", "at_event": None})}
        log.accept()
        first = build(log, user, TRADE_RUN, caught())
        with mock.patch("time.time", side_effect=AssertionError("the clock was read")):
            again = build(log, user, TRADE_RUN, caught())
        self.assertEqual(first, again, "two builds of the same inputs are equal")
        self.assertEqual(first["contracts"]["items"], [{"key": FAM, "giver": "Bounty Hunters Guild",
                                                        "shape": "Ship bounty", "up_to": "Hard",
                                                        "up_to_word": "up to Hard"}])
        self.assertTrue(first["contracts"]["text"].startswith("Picked "), first["contracts"]["text"])
        self.assertTrue(first["pin"]["text"].startswith("Pinned "))

    def test_texts_are_scrubbed_and_bounded(self):
        long_giver = {FAM: dict(FAMILIES[FAM], giver="G\x07iver‮ " + "g" * 400)}
        log = Log(StandIn(families=long_giver)).accept(title="Title\x07 ‮" + "t" * 400)
        user = {"picks": {"contracts": group([{"key": FAM}]),
                          "pin": {"mission": M1, "at": "2026-11-30T16:20:00.000Z", "at_event": None}}}
        b = build(log, user, None, caught())
        for text in (b["contracts"]["items"][0]["giver"], b["pin"]["title"]):
            self.assertLessEqual(len(text), board.MAX_TEXT)
            self.assertNotRegex(text, "[\x07‮]")

    def test_catalog_revs_come_from_the_hint_bounded(self):
        log = Log()
        b = build(log, None, None, {"catalog_revs": {"contracts": "a41c07", "goods": "x" * 65, "blueprints": 5}})
        self.assertEqual(b["catalog_revs"], {"contracts": "a41c07", "goods": None, "blueprints": None})
        self.assertEqual(build(log, None, None, {"catalog_revs": "x"})["catalog_revs"]["contracts"], None)

    def test_a_key_the_table_lacks_is_left_out_and_counted_the_stored_list_untouched(self):
        log = Log()
        user = {"picks": {"crafts": group([{"key": "QDRV-S03-EXAMPLE-DRIVE"}, {"key": "nope"},
                                           {"key": "qdrv-s03-example-drive"}])}}
        before = copy.deepcopy(user)
        b = build(log, user)
        self.assertEqual(b["crafts"]["items"], [{"key": "qdrv-s03-example-drive", "name": "Example Drive"}])
        self.assertEqual(b["crafts"]["left_out"], 1, "the one the table lacks (the case twin goes at the read)")
        self.assertEqual(user, before)
        # two stored keys that are one table key (the read compares by norm(), the table may not)
        ok, kept, left = pickgroups.judge("crafts", [{"key": "QDRV-S03-EXAMPLE-DRIVE"}, {"key": "qdrv-s03-example-drive"}],
                                          StandIn())
        self.assertEqual((ok, len(kept), left), (True, 1, 1))


# ---------------------------------------------------------------------------- UP-R55, §10 item 2

class TierTest(unittest.TestCase):
    def test_the_route_refuses_a_word_that_is_not_one_of_the_seven(self):
        ref = StandIn()
        for word in ("Very hard", "hard", "HARD", "Extreme", 5, True, ""):
            with self.subTest(word=word), self.assertRaises(ValueError) as e:
                pickgroups.items_from_request("contracts", [{"key": FAM, "up_to": word}], ref)
            self.assertTrue(str(e.exception).startswith("no such tier for %s: " % FAM[:40]), str(e.exception))
        with self.assertRaises(ValueError) as e:
            pickgroups.items_from_request("contracts", [{"key": FAM, "up_to": "Super"}], ref)
        self.assertEqual(str(e.exception), "no such tier for %s: Super" % FAM[:40], "a tier the family lacks")
        with self.assertRaises(ValueError):
            pickgroups.items_from_request("contracts", [{"key": FAM2, "up_to": "Easy"}], ref)
        self.assertEqual(pickgroups.items_from_request("contracts", [{"key": FAM, "up_to": "VeryHard"},
                                                                    {"key": FAM2, "up_to": None}], ref),
                         [{"key": FAM, "up_to": "VeryHard"}, {"key": FAM2}])

    def test_a_stored_tier_the_family_lacks_is_dropped_and_counted_the_family_stays(self):
        user = {"picks": {"contracts": group([{"key": FAM, "up_to": "Super"}, {"key": FAM2, "up_to": "Hard"}])}}
        b = build(Log(), user)
        self.assertEqual([(x["key"], x["up_to"], x["up_to_word"]) for x in b["contracts"]["items"]],
                         [(FAM, None, None), (FAM2, None, None)])
        self.assertEqual(b["contracts"]["left_out"], 2)
        b = build(Log(), {"picks": {"contracts": group([{"key": FAM, "up_to": "VeryHard"}])}})
        self.assertEqual(b["contracts"]["items"][0]["up_to_word"], "up to Very hard")

    def test_a_key_that_differs_only_by_case_is_stored_and_read_back_in_the_tables_spelling(self):
        ref = StandIn()
        for name, asked, table in (("contracts", FAM.upper(), FAM), ("goods", "distilled SPIRITS", "Distilled Spirits"),
                                   ("crafts", "Armr-Example-Helmet", "armr-example-helmet")):
            stored = pickgroups.items_from_request(name, [{"key": asked}], ref)
            self.assertEqual(stored, [{"key": table}], name)
            b = build(Log(ref), {"picks": {name: group([{"key": asked}])}})
            self.assertEqual(b[name]["items"][0]["key"], table, "a hand-edited file too")
            self.assertNotIn(asked, json.dumps(b))


class RefusalOrderTest(unittest.TestCase):
    """§5.8's refusals after the body's fields, in order (the routes add the body's fields and
    `no such group` in tests/test_wiring.py)."""

    def refused(self, name, items, ref=None):
        with self.assertRaises(ValueError) as e:
            pickgroups.items_from_request(name, items, ref or StandIn())
        return str(e.exception)

    def test_each_refusal_and_its_order(self):
        self.assertEqual(self.refused("crafts", "x"), "items must be a list of at most 4")
        self.assertEqual(self.refused("crafts", [{"key": "a"}] * 5), "items must be a list of at most 4")
        self.assertIn("each entry of items", self.refused("goods", [{"key": "Gold", "up_to": "Hard"}]))
        self.assertIn("each entry of items", self.refused("contracts", [{"key": FAM, "x": 1}]))
        self.assertIn("each entry of items", self.refused("goods", ["Gold"]))
        # the shape before the table, the table before twice, twice before no such
        self.assertIn("each entry of items", self.refused("goods", ["Gold"], StandIn(prices=Path("nowhere.json"))))
        self.assertIsInstance(self.raises_missing([{"key": "Gold"}, {"key": "gold"}]), pickgroups.TableMissing)
        self.assertEqual(self.refused("goods", [{"key": "Unobtainium"}, {"key": "Gold"}, {"key": "GOLD"}]),
                         "GOLD is listed twice")
        self.assertEqual(self.refused("goods", [{"key": "Unobtainium"}]), "no such commodity: Unobtainium")
        self.assertEqual(self.refused("goods", [{"key": "x" * 10000}]), "no such commodity: " + "x" * 40)
        self.assertEqual(self.refused("goods", [{"key": "Go‮ld\x07"}]), "no such commodity: Gold")
        self.assertEqual(self.refused("goods", [{"key": True}]), "no such commodity: True")
        self.assertEqual(self.refused("contracts", [{"key": "nope"}]), "no such contract family: nope")
        self.assertEqual(self.refused("crafts", [{"key": "nope"}]), "no such blueprint: nope")
        self.assertEqual(self.refused("contracts", [{"key": "nope"}, {"key": FAM, "up_to": "x"}]),
                         "no such contract family: nope", "no such before the tier")

    def test_an_alias_counts_only_when_the_price_table_has_its_name(self):
        """RefData.commodity_name gives an alias's target unchecked ("RMC" -> "Recycled Material
        Composite"): the goods judge takes it only when the table has that name (review of FW1, M5).
        This module's price table lacks it."""
        self.assertEqual(self.refused("goods", [{"key": "RMC"}]), "no such commodity: RMC")
        self.assertEqual(pickgroups.judge("goods", [{"key": "RMC"}, {"key": "Gold"}], StandIn())[1:],
                         ([({"key": "Gold"}, "Gold")], 1), "left out and counted")
        with tempfile.TemporaryDirectory() as d:
            ref = StandIn(prices=rmc_prices(Path(d)))
            self.assertEqual(pickgroups.items_from_request("goods", [{"key": "rmc"}], ref),
                             [{"key": "Recycled Material Composite"}], "the table has it: its name is stored")

    def test_two_keys_that_name_one_table_key_are_listed_twice(self):
        """Two request keys that differ by norm() but are one key of the table (review of FW1, M13)."""
        with tempfile.TemporaryDirectory() as d:
            ref = StandIn(prices=rmc_prices(Path(d)))
            self.assertEqual(self.refused("goods", [{"key": "RMC"}, {"key": "Recycled Material Composite"}], ref),
                             "Recycled Material Composite is listed twice")
            self.assertEqual(pickgroups.judge("goods", [{"key": "RMC"}, {"key": "Recycled Material Composite"}],
                                              ref)[1:],
                             ([({"key": "Recycled Material Composite"}, "Recycled Material Composite")], 1),
                             "stored twice: the second is left out and counted")

    def raises_missing(self, items):
        try:
            pickgroups.items_from_request("goods", items, StandIn(prices=Path("nowhere.json")))
        except ValueError as e:
            return e
        return None


# ---------------------------------------------------------------------------- UP-R5: goods' over

class GoodsOverTest(unittest.TestCase):
    def test_picks_show_until_a_trade_run_is_current_then_the_switch_holds_while_it_is(self):
        log = Log()
        picked = {"picks": {"goods": group([{"key": "Titanium"}], over=pickgroups.plan_key(None))}}
        b = build(log, picked)["goods"]
        self.assertEqual((b["showing"], b["plan_goods"], b["can_switch"]), ("picks", [], False), "no plan key")
        self.assertEqual(build(log, picked, MINING_RUN)["goods"]["showing"], "picks", "a run with no trade")
        b = build(log, picked, TRADE_RUN)["goods"]
        self.assertEqual((b["showing"], b["plan_goods"], b["can_switch"]), ("plan", ["Distilled Spirits"], True))
        self.assertEqual(pickgroups.plan_key(TRADE_RUN), "run:r1")
        shown = apply_user_op(picked, ("picks_group_show", pickgroups.plan_key(TRADE_RUN)))
        self.assertEqual(build(log, shown, TRADE_RUN)["goods"]["showing"], "picks", "Show my picks")
        self.assertEqual(build(log, shown, TRADE_DONE)["goods"]["showing"], "picks", "the run done: the picks")
        back = apply_user_op(shown, ("picks_group_show", None))
        self.assertEqual(build(log, back, TRADE_RUN)["goods"]["showing"], "plan", "one click back")
        self.assertEqual(back["picks"]["goods"]["items"], [{"key": "Titanium"}], "the picks are kept")
        none = build(log, None, TRADE_RUN)["goods"]
        self.assertEqual((none["showing"], none["can_switch"]), ("plan", False))


# ---------------------------------------------------------------------------- stage CG1b: goods.here

def here_prices(folder):
    """An invented price table: MIC-L2 trades (a dated buy and sell), New Babbage has only an undated
    row, ARC-L4 only figures of 0, and a long-named place trades."""
    rows = {"Titanium": {"rows": [{"terminal": "T", "place": "mic-l2", "buy": 10, "sell": 12, "date": "2026-11-30"},
                                  {"terminal": "T", "place": "new-babbage", "buy": 10, "sell": 12, "date": None},
                                  {"terminal": "T", "place": "arc-l4", "buy": 0, "sell": 0, "date": "2026-11-30"},
                                  {"terminal": "T", "place": "long-place", "buy": 10, "sell": None, "date": "2026-11-30"}]}}
    (folder / "prices.json").write_text(json.dumps({"commodities": rows}), encoding="utf-8")
    return folder / "prices.json"


def stand_at(log, code, left=None):
    """The state's location as `State._arrive` writes it (test_state_facts sets it the same way)."""
    log.st.location = {"code": code, "how": None, "t": log.t, "docked": True, "id": None, "left": left}
    return log


class GoodsHereTest(unittest.TestCase):
    """Stage CG1b part L (ruling U111, Revision 1 finding 1): the goods group's `here`, the user's place
    key where the price table trades, and `here_name`; both always present, both null otherwise, and
    a lookup that raises costs these two keys only."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="scdash-here-")
        self.addCleanup(self._dir.cleanup)
        self.prices = here_prices(Path(self._dir.name))

    def ref(self, cls=RefData):
        return cls(prices=self.prices)

    def picked(self):
        return {"picks": {"goods": group([{"key": "Titanium"}], over=pickgroups.plan_key(None))}}

    def test_at_a_place_the_price_table_trades_at(self):
        for code in ("LOC_RR_S4_L2", "RR_MIC_L2"):             # two codes of one place key
            with self.subTest(code=code):
                g = build(stand_at(Log(self.ref()), code), self.picked())["goods"]
                self.assertEqual((g["here"], g["here_name"]), ("mic-l2", "MIC-L2 Long Forest Station"))
                self.assertEqual((g["showing"], [x["key"] for x in g["items"]]), ("picks", ["Titanium"]))

    def test_null_and_present_at_no_trading_place_at_no_place_and_with_no_table(self):
        nowhere = Path(self._dir.name) / "absent.json"
        cases = {"a place with only an undated row": stand_at(Log(self.ref()), "Stanton4_NewBabbage"),
                 "a place with only figures of 0": stand_at(Log(self.ref()), "LOC_RR_S3_L4"),
                 "a place no row names": stand_at(Log(self.ref()), "Unknown_Place_Code"),
                 "no place": Log(self.ref()),
                 "a place left": stand_at(Log(self.ref()), "LOC_RR_S4_L2", left=T0),
                 "no price table": stand_at(Log(RefData(prices=nowhere)), "LOC_RR_S4_L2")}
        for label, log in cases.items():
            for user in (None, self.picked()):
                with self.subTest(case=label, picked=user is not None):
                    g = build(log, user)["goods"]
                    self.assertIn("here", g)
                    self.assertIn("here_name", g)
                    self.assertEqual((g["here"], g["here_name"]), (None, None))

    def test_the_empty_group_has_both_null_and_no_other_group_has_them(self):
        g = pickgroups.empty_group("goods")
        self.assertEqual((g["here"], g["here_name"]), (None, None))
        self.assertEqual(list(g), ["items", "text", "left_out", "max", "showing", "plan_goods", "can_switch",
                                   "here", "here_name"])
        for name in ("contracts", "crafts"):
            self.assertNotIn("here", pickgroups.empty_group(name))
            self.assertNotIn("here_name", pickgroups.empty_group(name))
        self.assertEqual(picks.empty_block()["goods"], g)

    def test_a_context_with_no_facts_gives_null(self):
        log = stand_at(Log(self.ref()), "LOC_RR_S4_L2")
        for f in (None, object(), types.SimpleNamespace(here=None), types.SimpleNamespace(here=5),
                  types.SimpleNamespace(here="")):
            ctx = types.SimpleNamespace(state=log.st, plan=None, ref=log.st.ref, names=log.st.names, f=f,
                                        when=lambda t: "now")
            with self.subTest(f=f):
                g = pickgroups.block(ctx, self.picked()["picks"])["goods"]
                self.assertEqual((g["here"], g["here_name"]), (None, None))
                self.assertEqual([x["key"] for x in g["items"]], ["Titanium"])
        bare = types.SimpleNamespace(state=log.st, plan=None, ref=log.st.ref, names=log.st.names, when=lambda t: "now")
        self.assertEqual(pickgroups.block(bare, None)["goods"]["here"], None, "no `f` at all")

    def test_a_lookup_that_raises_costs_these_two_keys_only(self):
        """`trades_at` or `place_name` raising: both null, and every other key of the picks block is what
        it is when the place does not trade (main's block, but for the two keys)."""
        class Raises(StandIn):
            def trades_at(self, place):
                raise RuntimeError("x")

        class NoTrade(StandIn):
            def trades_at(self, place):
                return False

        def without_here(b):
            b = copy.deepcopy(b)
            del b["goods"]["here"], b["goods"]["here_name"]
            return b

        user = dict(self.picked(), picks=dict(self.picked()["picks"],
                                              contracts=group([{"key": FAM, "up_to": "Hard"}])))
        want = build(stand_at(Log(StandIn(prices=self.prices)), "LOC_RR_S4_L2"), user, TRADE_RUN, caught())
        self.assertEqual(want["goods"]["here"], "mic-l2")
        plain = build(stand_at(Log(NoTrade(prices=self.prices)), "LOC_RR_S4_L2"), user, TRADE_RUN, caught())
        self.assertEqual((plain["goods"]["here"], plain["goods"]["here_name"]), (None, None))
        raised = build(stand_at(Log(Raises(prices=self.prices)), "LOC_RR_S4_L2"), user, TRADE_RUN, caught())
        self.assertEqual((raised["goods"]["here"], raised["goods"]["here_name"]), (None, None))
        self.assertEqual(raised, plain, "the rest of the block stands")
        self.assertEqual(without_here(raised), without_here(want))
        self.assertEqual([x["key"] for x in raised["goods"]["items"]], ["Titanium"])
        self.assertEqual(raised["goods"]["showing"], "plan")
        self.assertEqual(raised["contracts"]["items"][0]["key"], FAM)

        class BadNames:
            def place(self, code):
                return lib.NAMES.place(code)

            def __getattr__(self, name):
                return getattr(lib.NAMES, name)

            def place_name(self, place):
                raise RuntimeError("x")
        log = stand_at(Log(self.ref()), "LOC_RR_S4_L2")
        ctx = types.SimpleNamespace(state=log.st, plan=None, ref=log.st.ref, names=BadNames(),
                                    f=types.SimpleNamespace(here="mic-l2"), when=lambda t: "now")
        g = pickgroups.block(ctx, self.picked()["picks"])["goods"]
        self.assertEqual((g["here"], g["here_name"]), (None, None))
        self.assertEqual([x["key"] for x in g["items"]], ["Titanium"])

    def test_a_name_that_is_no_text_is_null_and_here_stands(self):
        class Names:
            def __init__(self, name):
                self.name = name

            def place_name(self, place):
                return self.name
        log = stand_at(Log(self.ref()), "LOC_RR_S4_L2")
        for name in ("", None, 5, ["MIC-L2"]):
            ctx = types.SimpleNamespace(state=log.st, plan=None, ref=log.st.ref, names=Names(name),
                                        f=types.SimpleNamespace(here="mic-l2"), when=lambda t: "now")
            with self.subTest(name=name):
                g = pickgroups.block(ctx, None)["goods"]
                self.assertEqual((g["here"], g["here_name"]), ("mic-l2", None))

    def test_the_name_is_scrubbed_and_bounded_as_the_blocks_other_texts(self):
        names = LocationNames({"LOC_LONG": {"name": "Long\x07 \N{RIGHT-TO-LEFT OVERRIDE}" + "n" * 400, "short": "Long",
                                            "kind": "station", "place": "long-place"}})
        log = Log(self.ref())
        log.st = State(names, self.ref())
        log.apply(SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        g = build(stand_at(log, "LOC_LONG"), self.picked())["goods"]
        self.assertEqual(g["here"], "long-place")
        self.assertLessEqual(len(g["here_name"]), board.MAX_TEXT)
        self.assertTrue(g["here_name"].startswith("Long"))
        self.assertNotRegex(g["here_name"], "[\x07\N{RIGHT-TO-LEFT OVERRIDE}]")


# ---------------------------------------------------------------------------- UP-R6: the pin

def pinned(mid=M1, at_event=None):
    return {"picks": {"pin": {"mission": mid, "at": "2026-11-30T16:20:00.000Z", "at_event": at_event}}}


class PinTest(unittest.TestCase):
    def pin(self, log, user=None, **hints):
        return build(log, user or pinned(), None, hints)["pin"]

    def test_stands_while_active_and_is_dropped_when_the_log_ends_it(self):
        log = Log().accept()
        p = self.pin(log, caught_up=True)
        self.assertEqual(p, {"mission": M1, "title": "Verified Bounty: Example Target",
                             "text": p["text"], "waiting": False, "dropped": False})
        self.assertTrue(p["text"].startswith("Pinned "))
        log.apply(ContractComplete, title="Verified Bounty: Example Target", mission_id=M1)
        self.assertEqual((self.pin(log, caught_up=True)["dropped"]), True)
        self.assertEqual((self.pin(log)["dropped"], self.pin(log, caught_up=False)["dropped"]), (False, False),
                         "not caught up: nothing is dropped")

    def test_a_pin_made_on_a_contract_that_ends_in_the_same_second_is_dropped(self):
        log = Log().accept()
        rec = pickgroups.pin_record(log.st, M1, log.t)
        user = {"picks": {"pin": rec}}
        log.apply(ContractFailed, 0.0, title="Verified Bounty: Example Target", mission_id=M1)
        self.assertEqual(log.st.session["last_t"], parse_time(rec["at_event"]), "the same moment")
        self.assertTrue(self.pin(log, user, caught_up=True)["dropped"])

    def test_carried_and_not_active_waits_then_stands_again_when_the_log_names_it(self):
        log = Log()                                         # a new session: nothing held
        p = self.pin(log, caught_up=True, carried_ids=[M1])
        self.assertEqual((p["waiting"], p["dropped"], p["title"]), (True, False, None))
        self.assertTrue(self.pin(log, caught_up=True, carried_ids=[M2])["dropped"], "neither held nor carried")
        self.assertTrue(self.pin(log, caught_up=True)["dropped"], "no carried ids: dropped (until FW5)")
        log.apply(ObjectiveNew, text="Go to the drop-off", mission_id=M1, objective_id="o1")
        p = self.pin(log, caught_up=True, carried_ids=[M1])
        self.assertEqual((p["waiting"], p["dropped"]), (False, False), "named as held: it stands again")

    def test_an_ended_contract_is_dropped_even_when_carried(self):
        log = Log().accept()
        log.apply(ContractComplete, title="Verified Bounty: Example Target", mission_id=M1)
        p = self.pin(log, caught_up=True, carried_ids=[M1])
        self.assertEqual((p["waiting"], p["dropped"]), (False, True))

    def test_carried_for_another_session_drops_and_marks_nothing(self):
        log = Log(session="s2")
        sid = log.st.session["id"]
        for other in ("an-earlier-session", None):
            p = self.pin(log, caught_up=True, carried_ids=[], carried_for=other)
            self.assertEqual((p["waiting"], p["dropped"]), (False, False), other)
            p = self.pin(log, caught_up=True, carried_ids=[M1], carried_for=other)
            self.assertEqual((p["waiting"], p["dropped"]), (False, False), other)
        self.assertTrue(self.pin(log, caught_up=True, carried_ids=[], carried_for=sid)["dropped"])
        self.assertTrue(self.pin(log, caught_up=True, carried_ids=[M1], carried_for=sid)["waiting"])

    def test_nothing_pinned_is_null(self):
        self.assertIsNone(build(Log(), {"picks": {}}, None, caught())["pin"])


def ledger_of(*rows):
    """The service's `ledger` hint (ledger.build's shape) with these carried rows."""
    full = [dict({"giver": "Example Shipping", "kind": "hauling", "view": "cargo", "internal": None,
                  "accepted": "2026-11-30T15:00:00.000Z", "done": 0, "open": 2, "failed": 0}, **r) for r in rows]
    return {"carried": {"session_end": "2026-11-30T15:30:00.000Z", "rows": full}}


class PinTitleTest(unittest.TestCase):
    """T456 (stage TR2): a waiting pin's `title` from the ledger's carried row of its mission, since the
    state does not hold it; the state's own title while it holds the contract; null when neither knows."""

    def pin(self, log, **hints):
        return build(log, pinned(), None, caught(**hints))["pin"]

    def test_a_waiting_pin_has_the_carried_rows_title(self):
        led = ledger_of({"id": M2, "title": "Another Example Haul"}, {"id": M1, "title": "Direct Bulk Cargo Haul"})
        p = self.pin(Log(), carried_ids=[M2, M1], ledger=led)
        self.assertEqual((p["waiting"], p["dropped"], p["title"]), (True, False, "Direct Bulk Cargo Haul"))
        # caught up or not, carried for this session or not: a title is the contract's, whatever the pin's state
        self.assertEqual(build(Log(), pinned(), None, {"ledger": led})["pin"]["title"], "Direct Bulk Cargo Haul")

    def test_the_states_title_while_it_holds_the_contract(self):
        led = ledger_of({"id": M1, "title": "An Older Example Title"})
        log = Log().accept(M1, "Verified Bounty: Example Target")
        p = self.pin(log, carried_ids=[M1], ledger=led)
        self.assertEqual((p["waiting"], p["title"]), (False, "Verified Bounty: Example Target"))

    def test_null_when_neither_knows_and_never_the_internal_name(self):
        for name, led in (("no ledger", None), ("a ledger that is no object", "x"),
                          ("rows that are no list", {"carried": {"rows": "x"}}),
                          ("no row of the mission", ledger_of({"id": M2, "title": "Another Example Haul"})),
                          ("a row with no title", ledger_of({"id": M1, "title": None, "internal": "Example_Internal"})),
                          ("an empty title", ledger_of({"id": M1, "title": ""}))):
            with self.subTest(name):
                self.assertIsNone(self.pin(Log(), carried_ids=[M1], ledger=led)["title"])

    def test_the_title_is_scrubbed_and_bounded_as_the_carried_rows_are(self):
        log = Log().apply(Login, handle="Pilot_Example")
        led = ledger_of({"id": M1, "title": "Escort Pilot_Example to Example Yard‮"},
                        {"id": M2, "title": "Example Haul " + "t" * 400})
        self.assertEqual(self.pin(log, carried_ids=[M1, M2], ledger=led)["title"], "Escort you to Example Yard")
        long = build(log, pinned(M2), None, caught(carried_ids=[M1, M2], ledger=led))["pin"]["title"]
        self.assertEqual(len(long), board.MAX_TEXT)
        self.assertTrue(long.startswith("Example Haul ttt") and long.endswith("…"))


if __name__ == "__main__":
    unittest.main()
