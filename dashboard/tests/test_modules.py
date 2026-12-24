"""Each ore's mining modules (T544 stage M; `scdash/modules.py`, `RefData.mining_entry`): the block's four
cases (a ship ore, a hand or vehicle ore, an ore the table does not have, a table missing, unreadable or
stale), the cut of `harder` to at most two rungs, `reach` shown only while the table's `mass_proven` is
true, an entry the block cannot read whole, and the key `modules` on the catalog's rows, on the picks
block's ores and on Mining's cards, read the way the page reads them (the catalog's bytes as served, the
board's payload).

Every test but one runs on the invented table `tests/mining_fixture.json` (the shape of T544 PLAN 6.3)
beside test_bestspots' invented ore tables, in a temporary folder. `RealTable` reads the committed
`reference/mining.json` (written by stage R) and skips, saying why, while it is absent.

    python -m unittest discover -s dashboard/tests -p test_modules.py
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib  # noqa: F401 - puts dashboard/ on the path
from scdash import catalog, modules
from scdash.refdata import RefData

import test_bestspots as TB

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "mining_fixture.json"
REAL = HERE.parent / "reference"
BUILD = "4.10.201.48085"
BLOCK_KEYS = ["mode", "setup", "reach", "harder", "gadget"]
RUNG_KEYS = ["modules", "ratio", "fire"]
NONE_KEYS = ["mode", "setup", "modes", "tool"]       # a hand or vehicle ore's block (T657 stage W)
# the fixture is a table from before Dec 12 (no `tools`, no `modes`, no gadget `with`): these are its blocks
HAND = {"mode": "hand", "setup": None, "modes": ["hand"], "tool": None}
# mining.json's `tools` as T657 plan 5.3 has it (stage D), with the user's answer to Q2 (`hand_first` "hand")
TOOLS = {"ship": {"name": "Golem Teach's Special", "record": "DRAK_Golem_Teach", "laser": "Mining_Laser_DRAK_Golem_S1",
                  "laser_name": "Pitman Mining Laser"},
         "vehicle": {"name": "ATLS GEO", "record": "ARGO_ATLS_GEO", "laser": "Mining_Laser_SHIN_Klein_S0",
                     "laser_name": "Lawson Mining Laser", "power": 0.8, "resistance": -40, "instability": 30, "window": 40,
                     "rate": 0, "slots": 0, "low_power": {"record": "Mining_Modules_VehicleMod_ARGOGeo", "factor": 0.15}},
         "hand": {"name": "Pyro RYT Multi-Tool with the OreBit Mining Attachment", "record": "grin_multitool_01",
                  "head": "grin_multitool_01_mining", "power": 0.1},
         "hand_first": "hand"}


def mining_doc():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def ores_doc(build=BUILD):
    doc = TB.ores_doc()
    if build is None:
        doc["_meta"] = {}
    else:
        doc["_meta"] = {"build": build}           # `_meta` stays first in the file, where the head read looks
    return doc


class Tables(TB.Tables):
    """test_bestspots' three tables, ores.json with a `_meta.build`, and mining.json beside them (`mining`:
    a dict written as JSON, a text written as it is, False for no file)."""

    def __init__(self, mining=None, ores=None, ores_build=BUILD):
        super().__init__(ores=ores if ores is not None else ores_doc(ores_build))
        doc = mining_doc() if mining is None else mining
        if isinstance(doc, str):
            (self.dir / "mining.json").write_text(doc, encoding="utf-8")
        elif doc is not False:
            (self.dir / "mining.json").write_text(json.dumps(doc), encoding="utf-8")


class Case(unittest.TestCase):
    def ref_of(self, mining=None, **kw):
        t = Tables(mining, **kw)
        self.addCleanup(t.close)
        return t.ref()

    def setUp(self):
        self.ref = self.ref_of()

    def edited(self, ore, **changes):
        """A RefData over the fixture with one ore's entry changed (a value of None deletes the key)."""
        doc = mining_doc()
        for k, v in changes.items():
            if v is None:
                doc["ores"][ore].pop(k, None)
            else:
                doc["ores"][ore][k] = v
        return self.ref_of(doc)


# ---------------------------------------------------------------------------- the four cases

class TheFourCases(Case):
    def test_a_ship_ore(self):
        b = modules.block(self.ref, "Gold")
        self.assertEqual(list(b), BLOCK_KEYS)
        self.assertEqual(b, {"mode": "ship", "setup": ["Rieger-C3", "Rieger-C3"], "reach": None,
                             "harder": [{"modules": ["Overrun", "Overrun"], "ratio": 7.03, "fire": None},
                                        {"modules": ["Surge", "Surge"], "ratio": 10.5, "fire": ["Surge", "Surge"]}],
                             "gadget": {"name": "Sabir", "ratio": 12.0, "with": None}})
        for r in b["harder"]:
            self.assertEqual(list(r), RUNG_KEYS)

    def test_a_hand_or_vehicle_ore(self):
        b = modules.block(self.ref, "Hadanite")
        self.assertEqual(list(b), NONE_KEYS)
        self.assertEqual(b, HAND, "a table with no `tools` and no `modes`: the one mode, no tool")
        ref = self.edited("Hadanite", mode="vehicle")
        self.assertEqual(modules.block(ref, "Hadanite"), {"mode": "vehicle", "setup": None, "modes": ["vehicle"], "tool": None})

    def test_an_ore_the_table_does_not_have(self):
        self.assertIsNone(modules.block(self.ref, "Jaclium"), "in ores.json, not in mining.json")
        self.assertIsNone(modules.block(self.ref, "Nothing"))
        for x in (None, "", 7, ["Gold"], "x" * 500):
            self.assertIsNone(modules.block(self.ref, x))

    def test_a_missing_table(self):
        ref = self.ref_of(False)
        for ore in ("Gold", "Ice", "Hadanite"):
            self.assertIsNone(modules.block(ref, ore))
        self.assertEqual(ref.mining_why(), "missing")
        self.assertEqual(ref.loaded.count("mining (missing)"), 1, "noted once, not per ore")

    def test_an_unreadable_table(self):
        no_build = mining_doc()
        no_build["_meta"].pop("build")
        no_ores = mining_doc()
        no_ores["ores"] = ["Gold"]
        for name, doc in (("not JSON", "{\"ores\": "), ("a list", "[]"), ("no build", no_build), ("no ores", no_ores)):
            with self.subTest(name):
                ref = self.ref_of(doc)
                self.assertIsNone(modules.block(ref, "Gold"))
                self.assertIn(ref.mining_why(), ("missing", "unreadable"))

    def test_a_stale_table(self):
        ref = self.ref_of(ores_build="4.11.0.1")
        for ore in ("Gold", "Ice", "Hadanite", "Gold"):
            self.assertIsNone(modules.block(ref, ore), "another build than ores.json: every ore null")
        self.assertEqual(ref.mining_why(), "stale: built for %s, ores.json for 4.11.0.1" % BUILD)
        self.assertEqual([x for x in ref.loaded if x.startswith("mining")],
                         ["mining (stale: built for %s, ores.json for 4.11.0.1)" % BUILD], "noted once")

    def test_ores_json_with_no_build_is_stale_too(self):
        ref = self.ref_of(ores_build=None)
        self.assertIsNone(modules.block(ref, "Gold"))
        self.assertEqual(ref.mining_why(), "stale: ores.json's build unknown")

    def test_a_missing_ore_table_judges_nothing(self):
        t = Tables(ores=False)
        self.addCleanup(t.close)
        (t.dir / "ores.json").unlink(missing_ok=True)
        ref = t.ref()
        self.assertIsNone(modules.block(ref, "Gold"))
        self.assertTrue(ref.mining_why().startswith("stale"))

    def test_the_table_in_use_is_noted_once(self):
        for _ in range(3):
            modules.block(self.ref, "Gold")
        self.assertEqual(self.ref.loaded.count("mining"), 1)
        self.assertIsNone(self.ref.mining_why())

    def test_a_name_as_norm_matches_it(self):
        self.assertEqual(modules.block(self.ref, "gold"), modules.block(self.ref, "Gold"))
        self.assertEqual(modules.block(self.ref, "  HADANITE "), HAND)


# ---------------------------------------------------------------------------- harder, reach

class TheCut(Case):
    def test_surge_rungs_only_keep_the_last(self):
        self.assertEqual(modules.block(self.ref, "Ice")["harder"],
                         [{"modules": ["Surge", "Surge"], "ratio": 1.44, "fire": ["Surge", "Surge"]}])

    def test_the_first_that_fires_nothing_and_the_last(self):
        rungs = [{"modules": [n, n], "ratio": i + 1.5, "fire": f} for i, (n, f) in
                 enumerate((("A", ["A"]), ("B", None), ("C", None), ("D", ["D"]), ("E", ["E", "E"])))]
        self.assertEqual([r["modules"][0] for r in modules.cut_harder(rungs)], ["B", "E"])

    def test_one_rung_when_the_last_fires_nothing(self):
        rungs = [{"modules": ["A", "A"], "ratio": 2, "fire": ["A"]}, {"modules": ["B", "B"], "ratio": 3, "fire": None}]
        self.assertEqual(modules.cut_harder(rungs), [rungs[1]])
        self.assertEqual(modules.cut_harder(rungs[1:]), [rungs[1]])

    def test_no_rung(self):
        self.assertEqual(modules.cut_harder([]), [])
        self.assertEqual(modules.block(self.edited("Gold", harder=[]), "Gold")["harder"], [])

    def test_the_table_order_is_kept(self):
        rungs = [{"modules": ["A", "A"], "ratio": 2, "fire": None}, {"modules": ["B", "B"], "ratio": 3, "fire": ["B"]}]
        self.assertEqual(modules.cut_harder(rungs), rungs)


class Reach(Case):
    def test_null_while_the_masses_are_not_proven(self):
        self.assertFalse(self.ref.mining_mass_proven())
        self.assertIsNone(modules.block(self.ref, "Gold")["reach"])

    def test_the_tables_figure_once_proven(self):
        doc = mining_doc()
        doc["mass_proven"] = True
        ref = self.ref_of(doc)
        self.assertTrue(ref.mining_mass_proven())
        self.assertEqual(modules.block(ref, "Gold")["reach"], 1325)
        self.assertEqual(modules.block(ref, "Ice")["reach"], 30469)
        self.assertEqual(modules.block(ref, "Hadanite"), HAND)

    def test_only_true_proves(self):
        for value in ("true", 1, "yes", None):
            with self.subTest(value=value):
                doc = mining_doc()
                doc["mass_proven"] = value
                self.assertIsNone(modules.block(self.ref_of(doc), "Gold")["reach"])

    def test_a_reach_that_is_not_a_figure_is_null(self):
        for value in (None, "1,325", float("nan"), -5, 0, True):
            with self.subTest(value=value):
                doc = mining_doc()
                doc["mass_proven"] = True
                doc["ores"]["Gold"]["setup"]["reach"] = value
                b = modules.block(self.ref_of(doc), "Gold")
                self.assertIsNotNone(b, "the rest of the block stands")
                self.assertIsNone(b["reach"])


# ---------------------------------------------------------------------------- entries it cannot read whole

class OneSlotLaser(Case):
    """A laser of one slot (as the Prospector's Hofstede-S1 of DECISIONS PG-24 was; the mechanism stays with PG-26):
    the default set and every rung name one module, and the block is read as the table has it; a rung of another size
    than the default is no block."""

    def one_slot(self, **changes):
        doc = mining_doc()
        gold = doc["ores"]["Gold"]
        gold["setup"]["modules"] = ["Rieger-C3"]
        gold["harder"] = [{"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge"]}]
        gold.update(changes)
        return self.ref_of(doc)

    def test_one_module_and_one_fired_rung(self):
        b = modules.block(self.one_slot(), "Gold")
        self.assertEqual(b["setup"], ["Rieger-C3"])
        self.assertEqual(b["harder"], [{"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge"]}])

    def test_an_always_on_rung_of_one_module(self):
        b = modules.block(self.one_slot(harder=[{"modules": ["Overrun"], "ratio": 1.1, "fire": None},
                                                {"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge"]}]), "Gold")
        self.assertEqual([r["modules"] for r in b["harder"]], [["Overrun"], ["Surge"]])

    def test_a_rung_of_another_size_is_no_block(self):
        for rung in ({"modules": ["Surge", "Surge"], "ratio": 2.25, "fire": ["Surge", "Surge"]},
                     {"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge", "Surge"]}):
            with self.subTest(rung=rung):
                self.assertIsNone(modules.block(self.one_slot(harder=[rung]), "Gold"))
        self.assertIsNone(modules.block(self.one_slot(setup={"modules": ["Rieger-C3"], "reach": 9766},
                                                      harder=[{"modules": ["Surge", "Surge"], "ratio": 2.0,
                                                               "fire": None}]), "Gold"))

    def test_the_two_slot_fixture_is_unchanged(self):
        self.assertEqual(modules.block(self.ref, "Gold")["setup"], ["Rieger-C3", "Rieger-C3"])


class DamagedEntries(Case):
    def test_a_ship_ore_with_no_setup(self):
        self.assertIsNone(modules.block(self.edited("Gold", setup=None), "Gold"))

    def test_a_hand_ore_with_no_setup_is_still_hand(self):
        self.assertEqual(modules.block(self.edited("Hadanite", setup=None), "Hadanite"), HAND)

    def test_shapes_it_cannot_read(self):
        good = mining_doc()["ores"]["Gold"]
        cases = {
            "mode": [("mode", "Ship"), ("mode", "roc"), ("mode", None)],
            "setup": [("setup", {"modules": ["Rieger-C3"]}), ("setup", {"modules": ["A", "B", "C"]}),
                      ("setup", {"modules": ["Rieger-C3", 5]}), ("setup", {"modules": ["Rieger-C3", "  "]}),
                      ("setup", ["Rieger-C3", "Rieger-C3"]), ("setup", "Rieger-C3 + Rieger-C3")],
            "harder": [("harder", None), ("harder", {"modules": ["Surge", "Surge"]}),
                       ("harder", [{"modules": ["Surge", "Surge"], "ratio": "x1.4", "fire": None}]),
                       ("harder", [{"modules": ["Surge", "Surge"], "ratio": float("inf"), "fire": None}]),
                       ("harder", [{"modules": ["Surge", "Surge"], "ratio": True, "fire": None}]),
                       ("harder", [{"modules": ["Surge", "Surge"], "ratio": 1.4, "fire": "Surge"}]),
                       ("harder", [{"modules": ["Surge", "Surge"], "ratio": 1.4, "fire": []}]),
                       ("harder", [{"modules": ["Surge"], "ratio": 1.4, "fire": None}]),
                       ("harder", copy.deepcopy(good["harder"]) + ["Surge + Surge"])],
            "gadget": [("gadget", "Sabir"), ("gadget", {"name": "Sabir"}), ("gadget", {"name": "", "ratio": 2}),
                       ("gadget", {"name": "Sabir", "ratio": 0}),
                       ("gadget", {"name": "Sabir", "ratio": 2, "with": "Surge + Surge"}),
                       ("gadget", {"name": "Sabir", "ratio": 2, "with": []}),
                       ("gadget", {"name": "Sabir", "ratio": 2, "with": ["Surge", "Surge", "Surge"]}),
                       ("gadget", {"name": "Sabir", "ratio": 2, "with": ["Surge", 5]})],
        }
        for part, edits in cases.items():
            for key, value in edits:
                with self.subTest(part=part, value=value):
                    doc = mining_doc()
                    if value is None:
                        doc["ores"]["Gold"].pop(key)
                    else:
                        doc["ores"]["Gold"][key] = value
                    ref = self.ref_of(doc)
                    self.assertIsNone(modules.block(ref, "Gold"), "never a part alone")
                    self.assertIsNotNone(modules.block(ref, "Ice"), "another ore keeps its block")

    def test_an_entry_that_is_not_an_object(self):
        doc = mining_doc()
        doc["ores"]["Gold"] = ["Rieger-C3", "Rieger-C3"]
        self.assertIsNone(modules.block(self.ref_of(doc), "Gold"))

    def test_names_are_cleaned_and_cut(self):
        doc = mining_doc()
        doc["ores"]["Gold"]["setup"]["modules"] = ["Rieger‮-C3​", "R" * 80]
        b = modules.block(self.ref_of(doc), "Gold")
        self.assertEqual(b["setup"][0], "Rieger-C3")
        self.assertEqual(len(b["setup"][1]), modules.NAME_CHARS)

    def test_a_block_is_its_own_copy(self):
        b = modules.block(self.ref, "Gold")
        b["setup"].append("x")
        b["harder"][0]["modules"][0] = "x"
        self.assertEqual(modules.block(self.ref, "Gold")["setup"], ["Rieger-C3", "Rieger-C3"])
        self.assertEqual(modules.block(self.ref, "Gold")["harder"][0]["modules"], ["Overrun", "Overrun"])

    def test_never_raises(self):
        with mock.patch.object(RefData, "mining_entry", side_effect=RuntimeError("boom")):
            self.assertIsNone(modules.block(self.ref, "Gold"))
        self.assertIsNone(modules.block(object(), "Gold"))
        self.assertIsNone(modules.block(None, "Gold"))

    def test_the_block_carries_no_words(self):
        """No text but the table's names: every string in a block is a module's or a gadget's name, or the
        mode word."""
        names = set(mining_doc()["modules"]) | {"Sabir"}
        for ore in ("Gold", "Ice", "Hadanite"):
            b = modules.block(self.ref, ore)
            texts = []

            def walk(x):
                if isinstance(x, str):
                    texts.append(x)
                elif isinstance(x, dict):
                    for v in x.values():
                        walk(v)
                elif isinstance(x, list):
                    for v in x:
                        walk(v)
            walk(b)
            self.assertEqual([x for x in texts if x not in names and x not in modules.MODES], [], ore)


# ---------------------------------------------------------------------------- W1: the tool for a hand or vehicle ore

class ToolsAndModes(Case):
    """T657 plan 5.5, stage W (the user's yes to Q3, Dec 12): a hand or vehicle ore's block carries `modes` (the
    entry's list) and `tool`, the table's `tools.vehicle.name`, when "vehicle" is among the modes, or when the
    mode is hand and the vehicle has a `low_power` (the lead's answer of Dec 12, the user's words "list both and
    indicate the atls geo at low power can do it along with the orebit hand thing": brief W gave it only with
    `hand_first` "vehicle"). A table with no `tools`, or one of a wrong shape, gives `tool` null, never no block."""

    def with_tools(self, tools=None, **changes):
        doc = mining_doc()
        doc["tools"] = copy.deepcopy(TOOLS) if tools is None else tools
        for k, v in changes.items():
            doc["ores"]["Hadanite"][k] = v
        return self.ref_of(doc)

    def test_a_vehicle_ore(self):
        b = modules.block(self.with_tools(mode="vehicle", modes=["vehicle"]), "Hadanite")
        self.assertEqual(list(b), NONE_KEYS)
        self.assertEqual(b, {"mode": "vehicle", "setup": None, "modes": ["vehicle"], "tool": "ATLS GEO"})
        no_low = copy.deepcopy(TOOLS)
        del no_low["vehicle"]["low_power"]
        self.assertEqual(modules.block(self.with_tools(no_low, mode="vehicle"), "Hadanite")["tool"], "ATLS GEO",
                         "a vehicle ore needs no low power")

    def test_a_hand_ore_with_either_tool_first(self):
        for first in ("hand", "vehicle"):
            with self.subTest(hand_first=first):
                tools = copy.deepcopy(TOOLS)
                tools["hand_first"] = first
                b = modules.block(self.with_tools(tools, modes=["hand"]), "Hadanite")
                self.assertEqual(b, {"mode": "hand", "setup": None, "modes": ["hand"], "tool": "ATLS GEO"})

    def test_a_hand_ore_needs_the_low_power(self):
        for low in (None, "0.15", {"factor": 0}, {"factor": "0.15"}, {"record": "x"}, [0.15]):
            with self.subTest(low_power=low):
                tools = copy.deepcopy(TOOLS)
                if low is None:
                    del tools["vehicle"]["low_power"]
                else:
                    tools["vehicle"]["low_power"] = low
                self.assertEqual(modules.block(self.with_tools(tools), "Hadanite"), HAND)

    def test_carinites_two_modes(self):
        b = modules.block(self.with_tools(modes=["hand", "vehicle"]), "Hadanite")
        self.assertEqual(b, {"mode": "hand", "setup": None, "modes": ["hand", "vehicle"], "tool": "ATLS GEO"})
        no_low = copy.deepcopy(TOOLS)
        del no_low["vehicle"]["low_power"]
        self.assertEqual(modules.block(self.with_tools(no_low, modes=["hand", "vehicle"]), "Hadanite")["tool"], "ATLS GEO",
                         "its vehicle rocks name the vehicle without the low power")

    def test_modes_of_another_shape_are_the_one_mode(self):
        for modes in ("hand", [], ["hand", "roc"], ["hand", "hand"], ["hand", 5], ["hand", "vehicle", "ship", "hand"], {"hand": 1}):
            with self.subTest(modes=modes):
                b = modules.block(self.with_tools(modes=modes), "Hadanite")
                self.assertEqual(b["modes"], ["hand"])
                self.assertEqual(b["tool"], "ATLS GEO", "from the mode and the low power")

    def test_a_table_without_tools(self):
        doc = mining_doc()
        doc["ores"]["Hadanite"]["modes"] = ["hand", "vehicle"]
        b = modules.block(self.ref_of(doc), "Hadanite")
        self.assertEqual(b, {"mode": "hand", "setup": None, "modes": ["hand", "vehicle"], "tool": None})
        self.assertEqual(self.ref_of(doc).mining_tools(), {})

    def test_tools_of_a_wrong_shape(self):
        for tools in ([], "ATLS GEO", 5, {"vehicle": "ATLS GEO"}, {"vehicle": None}, {"vehicle": {"name": 5}},
                      {"vehicle": {"name": "  "}}, {"vehicle": ["ATLS GEO"]}, {"hand": {"name": "x"}}):
            for modes in (["hand"], ["vehicle"], ["hand", "vehicle"]):
                with self.subTest(tools=tools, modes=modes):
                    b = modules.block(self.with_tools(tools, modes=modes), "Hadanite")
                    self.assertEqual(b, {"mode": "hand", "setup": None, "modes": modes, "tool": None}, "the tool alone is lost")
                    self.assertIsNotNone(modules.block(self.with_tools(tools), "Gold"), "a ship ore is untouched")

    def test_a_fault_costs_the_tool_never_the_block(self):
        ref = self.with_tools(modes=["vehicle"])
        with mock.patch.object(RefData, "mining_tools", side_effect=RuntimeError("boom")):
            self.assertEqual(modules.block(ref, "Hadanite"), {"mode": "hand", "setup": None, "modes": ["vehicle"], "tool": None})
        with mock.patch.object(RefData, "mining_tools", return_value=["ATLS GEO"]):
            self.assertIsNone(modules.block(ref, "Hadanite")["tool"])

    def test_the_name_is_cleaned_and_cut(self):
        tools = copy.deepcopy(TOOLS)
        tools["vehicle"]["name"] = "ATLS\u202e GEO\u200b" + "X" * 80
        name = modules.block(self.with_tools(tools), "Hadanite")["tool"]
        self.assertTrue(name.startswith("ATLS GEO"), name)
        self.assertEqual(len(name), modules.NAME_CHARS)

    def test_mining_tools_reads_the_table(self):
        self.assertEqual(self.with_tools().mining_tools(), TOOLS)
        for tools in ([], "x", None):
            with self.subTest(tools=tools):
                doc = mining_doc()
                doc["tools"] = tools
                self.assertEqual(self.ref_of(doc).mining_tools(), {})
        doc = mining_doc()
        doc["tools"] = copy.deepcopy(TOOLS)
        self.assertEqual(self.ref_of(doc, ores_build="4.11.0.1").mining_tools(), {}, "a stale table: no tools")
        self.assertEqual(self.ref_of(False).mining_tools(), {}, "no table")
        ref = self.with_tools()
        with mock.patch.object(RefData, "_mining_table", side_effect=RuntimeError("boom")):
            self.assertEqual(ref.mining_tools(), {}, "never raises")

    def test_the_block_carries_no_words_but_the_name(self):
        b = modules.block(self.with_tools(modes=["hand", "vehicle"]), "Hadanite")
        self.assertEqual({k: v for k, v in b.items() if isinstance(v, str)}, {"mode": "hand", "tool": TOOLS["vehicle"]["name"]})

    def test_the_gadgets_with(self):
        doc = mining_doc()
        doc["ores"]["Gold"]["gadget"]["with"] = ["Surge\u200b", "Surge"]
        self.assertEqual(modules.block(self.ref_of(doc), "Gold")["gadget"], {"name": "Sabir", "ratio": 12.0, "with": ["Surge", "Surge"]})
        doc["ores"]["Gold"]["gadget"]["with"] = None
        self.assertEqual(modules.block(self.ref_of(doc), "Gold")["gadget"]["with"], None, "a table from before Dec 12")


# ---------------------------------------------------------------------------- the three places, as the page reads them

class Payloads(Case):
    def board(self, ores, spot=None, clean=True):
        return TB.Payloads.board(self, ores, spot, clean)

    def test_the_catalogs_rows(self):
        mining = mining_doc()
        mining["ores"]["Jaclium"] = copy.deepcopy(mining["ores"]["Ice"])     # known to the table, not pickable
        self.ref = self.ref_of(mining)
        self.assertIsNotNone(modules.block(self.ref, "Jaclium"))
        doc = json.loads(catalog.make(self.ref)[0])
        rows = {r["ore"]: r for r in doc["ores"]}
        self.assertEqual(rows["Gold"]["modules"], modules.block(self.ref, "Gold"))
        self.assertEqual(rows["Gold"]["modules"]["harder"][0]["modules"], ["Overrun", "Overrun"])
        self.assertEqual(rows["Ice"]["modules"]["setup"], ["Rieger-C3", "Rieger-C3"])
        self.assertIn("modules", rows["Jaclium"])
        self.assertIsNone(rows["Jaclium"]["modules"], "not pickable: no modules, as no best spots")
        for r in doc["ores"]:
            self.assertEqual(r["modules"] is None, r["best_spots"] is None or not r["pickable"], r["ore"])

    def test_the_catalog_with_a_stale_table(self):
        ref = self.ref_of(ores_build="4.11.0.1")
        doc = json.loads(catalog.make(ref)[0])
        self.assertEqual([r["modules"] for r in doc["ores"]], [None] * len(doc["ores"]))
        self.assertTrue(all(r["best_spots"] for r in doc["ores"] if r["pickable"]), "the best spots stand")

    def test_the_picks_block_and_minings_cards(self):
        out = self.board([("Gold", 950), ("Ice", None)], spot="near-a")
        out = json.loads(json.dumps(out))                  # as the page gets it
        pk = {o["ore"]: o for o in out["picks"]["ores"]}
        cards = {c["name"]: c for c in out["model"]["ores"]}
        for ore in ("Gold", "Ice"):
            want = modules.block(self.ref, ore)
            self.assertEqual(want["mode"], "ship")
            self.assertEqual(pk[ore]["modules"], want)
            self.assertEqual(cards[ore]["modules"], want, "one function, one answer")

    def test_a_fault_costs_the_block_not_the_payload(self):
        with mock.patch.object(modules, "block", side_effect=RuntimeError("boom")):
            out = self.board([("Gold", 800)], spot="near-a", clean=False)
        self.assertIsNone(out["picks"]["ores"][0]["modules"])
        self.assertIsNone(out["model"]["ores"][0]["modules"])
        self.assertIsNotNone(out["model"]["ores"][0]["best_spots"], "the best spots stand")
        self.assertIsNotNone(out["picks"]["ores"][0]["best_spots"])

    def test_no_table_gives_null_everywhere(self):
        self.ref = self.ref_of(False)
        out = self.board([("Gold", 800)], spot="near-a")
        self.assertIsNone(out["picks"]["ores"][0]["modules"])
        self.assertIsNone(out["model"]["ores"][0]["modules"])
        doc = json.loads(catalog.make(self.ref)[0])
        self.assertTrue(all(r["modules"] is None for r in doc["ores"]))


# ---------------------------------------------------------------------------- the committed table
OWN_SETS = {"Hephaestanite": ["Focus III", "Focus III"], "Taranite": ["Rieger-C3", "Rieger-C3"],   # PG-38, Dec 21
            "Copper": ["Focus III", "Focus III"], "Corundum": ["Focus III", "Focus III"]}          # and Dec 24

class RealTable(unittest.TestCase):
    """`reference/mining.json` as stage R writes it (T544 PLAN 6.3, 5): read through `RefData` as the
    service reads it. Skips while the file is absent."""

    @classmethod
    def setUpClass(cls):
        if not (REAL / "mining.json").is_file():
            msg = "reference/mining.json is not there yet (T544 stage R writes it)"
            print("\n*** test_modules: RealTable SKIPS: %s ***" % msg, file=sys.stderr)
            raise unittest.SkipTest(msg)
        cls.ref = RefData(folder=REAL, prices=REAL / "no-prices.json")
        cls.doc = json.loads((REAL / "mining.json").read_text(encoding="utf-8"))

    def test_the_table_is_in_use(self):
        self.assertIsNone(self.ref.mining_why())

    def test_every_ore_of_the_table(self):
        ship = 0
        for ore, e in self.doc["ores"].items():
            with self.subTest(ore=ore):
                b = modules.block(self.ref, ore)
                self.assertIsNotNone(b)
                if e["mode"] != "ship":
                    modes = e.get("modes") or [e["mode"]]
                    vehicle = (self.doc.get("tools") or {}).get("vehicle") or {}
                    tool = vehicle.get("name") if "vehicle" in modes or (e["mode"] == "hand" and vehicle.get("low_power")) else None
                    self.assertEqual(b, {"mode": e["mode"], "setup": None, "modes": modes, "tool": tool})
                    continue
                ship += 1
                if ore in OWN_SETS:                                    # PG-38: test_the_two_ores_with_sets_of_their_own
                    self.assertEqual(b["setup"], OWN_SETS[ore])
                else:
                    self.assertEqual(b["setup"], ["Overrun", "Deluge"] if e.get("trip") else ["Rieger-C3", "Focus III"],
                                     "the user's default (DECISIONS PG-36, Dec 19), or the trip pair on the hardest ores"
                                     " (PG-28, Overrun + Deluge since its amendment of Dec 13)")
                    self.assertEqual([r["modules"] for r in b["harder"]],
                                     ([] if e.get("trip") else [["Rieger-C3", "Rieger-C3"]]) + [["Surge", "Surge"]],
                                     "the spare Rieger-C3 in the Focus III's place, then the Surges")
                self.assertLessEqual(len(b["harder"]), 2)
                self.assertEqual(b["harder"], modules.cut_harder([modules._rung(r, 2) for r in e["harder"]]))
                self.assertEqual(b["harder"][-1]["modules"], ["Surge", "Surge"], "the last rung everywhere")
                if self.doc.get("mass_proven") is not True:
                    self.assertIsNone(b["reach"])
        self.assertGreater(ship, 0)

    def test_the_two_ores_with_sets_of_their_own(self):
        """DECISIONS PG-38 (the user, Dec 21, 2026): the table's `by_ore` gives Taranite two Rieger-C3 and Hephaestanite
        two Focus III, and their blocks say so, with the rungs measured against those sets: on Taranite the crafted
        pair (always on, x1.1) and the Surges; on Hephaestanite the two Rieger-C3 (x1.7) and the Surges."""
        self.assertEqual(self.doc["rule"]["by_ore"], OWN_SETS)
        for ore, rungs in (("Taranite", [["Overrun", "Deluge"], ["Surge", "Surge"]]),
                           ("Hephaestanite", [["Rieger-C3", "Rieger-C3"], ["Surge", "Surge"]])):
            with self.subTest(ore=ore):
                b = modules.block(self.ref, ore)
                self.assertEqual(b["setup"], OWN_SETS[ore])
                self.assertEqual([r["modules"] for r in b["harder"]], rungs)
                self.assertEqual([r["fire"] for r in b["harder"]], [None, ["Surge", "Surge"]])
                self.assertIsNone(b["gadget"])

    def test_beryl_as_the_rule_has_it(self):
        if "Beryl" not in self.doc["ores"]:
            self.skipTest("no Beryl in the table")
        b = modules.block(self.ref, "Beryl")
        self.assertEqual(b["setup"], ["Rieger-C3", "Focus III"])                                  # PG-36, Dec 19
        self.assertEqual([r["modules"] for r in b["harder"]], [["Rieger-C3", "Rieger-C3"], ["Surge", "Surge"]])
        self.assertEqual([r["fire"] for r in b["harder"]], [None, ["Surge", "Surge"]])
        self.assertEqual([r["modules"] for r in self.doc["ores"]["Beryl"]["harder"]],
                         [["Rieger-C3", "Rieger-C3"], ["Overrun", "Deluge"], ["Surge", "Surge"]],
                         "the crafted pair stands between them in the table: the cut leaves it out")

    def test_the_sabir_on_the_hardest_ores(self):
        """DECISIONS PG-26, kept by PG-28: the Pitman's resistance is +25 percent, so the ores where it keeps under a
        quarter of its power name the Sabir (since PG-28 the last resort, on top of the last rung: the table's `with`),
        and the block carries the table's name, ratio and `with` as it has them (T668: the page words the last resort
        from `with`)."""
        named = {ore: e["gadget"] for ore, e in self.doc["ores"].items() if e.get("gadget")}
        self.assertTrue(named, "no ore names the gadget")
        for ore, g in named.items():
            with self.subTest(ore=ore):
                b = modules.block(self.ref, ore)
                self.assertEqual(b["gadget"], {"name": g["name"], "ratio": g["ratio"], "with": g.get("with")})
                self.assertEqual(g["name"], "Sabir")
                if g.get("with") is not None:
                    self.assertEqual(g["with"], b["harder"][-1]["modules"], "the last rung, which the cut keeps")

    def test_the_vehicle_for_every_hand_or_vehicle_ore(self):
        """T657 stage W, the user's yes of Dec 12: with the table's `tools`, every ore mined by hand or with a
        ground vehicle names the ATLS GEO (a vehicle ore for its rocks, a hand ore for its beam at low power)."""
        if not isinstance(self.doc.get("tools"), dict):
            self.skipTest("the table has no `tools` yet (T657 stage D writes it)")
        self.assertEqual(self.ref.mining_tools(), self.doc["tools"])
        rest = [ore for ore, e in self.doc["ores"].items() if e["mode"] != "ship"]
        self.assertTrue(rest)
        for ore in rest:
            with self.subTest(ore=ore):
                self.assertEqual(modules.block(self.ref, ore)["tool"], "ATLS GEO")
        if "Carinite" in self.doc["ores"]:
            self.assertEqual(modules.block(self.ref, "Carinite")["modes"], ["hand", "vehicle"])

    def test_every_pickable_ore_of_the_catalog(self):
        doc = json.loads(catalog.make(self.ref)[0])
        rows = [r for r in doc["ores"] if r["pickable"]]
        self.assertTrue(rows)
        for r in rows:
            with self.subTest(ore=r["ore"]):
                self.assertEqual(r["modules"], modules.block(self.ref, r["ore"]))


if __name__ == "__main__":
    unittest.main()
