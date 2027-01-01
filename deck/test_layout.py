"""Tests of deck/layout.py:  python -m unittest discover -s deck -p "test_layout.py"

They run on an invented profile (`fixture/`: the shape of a real one, every id and the device made up), copied to a
temporary folder first. %APPDATA% points into that folder while a test runs, so a fault in the tool cannot reach the
Stream Deck app's own folder, and an audit hook fails a test that opens anything there all the same (L-R8).
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import layout  # noqa: E402

FIXTURE = HERE / "fixture"
DEVICE = "INVENTED-DEVICE-ID"
REAL = os.path.normcase(os.path.join(os.environ.get("APPDATA", "no appdata"), "Elgato"))
touched = []


def watch(event, args):
    if event.startswith(("open", "os.", "shutil.")):
        touched.extend(str(a) for a in args[:2]
                       if isinstance(a, (str, Path)) and os.path.normcase(str(a)).startswith(REAL))


sys.addaudithook(watch)

# PLAN.md 5.2 and 5.3, written out by hand: what stands on each key of our pages, row by row. > is a page key.
GRID = {"Ship Power": ["Ship 0,0 | Ship 1,0 | Ship 2,0 | >PIPS lit | >CAM | | | |",
                       "Ship 0,1 | WPN + | THR + | SHLD + | | WPN MAX | THR MAX | SHLD MAX | RESET",
                       "Ship 0,2 | WPN - | THR - | SHLD - | | WPN MIN | THR MIN | SHLD MIN |",
                       "Ship 0,3 | Ship 4,1 | Ship 3,1 | Ship 2,1 | Ship IFCS 1,1 | Ship IFCS 1,1 | Ship IFCS 1,1 |"
                       " Ship IFCS 1,1 | Ship 8,3"],
        "Ship Camera": ["Ship 0,0 | Ship 1,0 | Ship 2,0 | >PIPS | >CAM lit | | | |",
                        "Ship 0,1 | CAM - | CAM + | RESET | | Z + | Y + | | VIEW",
                        "Ship 0,2 | VIEW 1 | VIEW 2 | VIEW 3 | | X - | | X + |",
                        "Ship 0,3 | CLEAR | | | | Z - | Y - | | Ship 8,3"]}
DIALS = {"Ship Power": "WEAPONS | THRUSTERS | SHIELDS | | CAM ZOOM | Ship 5,0",
         "Ship Camera": "OFFSET X | OFFSET Y | OFFSET Z | | CAM ZOOM | Ship 5,0"}
# What each stroke sends, by page and label: hold+key, with ~ for a key held through and /ms for a repeat.
KEYS = {"Ship Power": {"RESET": "f8"},
        "Ship Camera": {"CAM -": "f4+np_subtract/150", "CAM +": "f4+np_add/150", "RESET": "f4+np_multiply",
                        "VIEW 1": "f4+np_1~", "VIEW 2": "f4+np_2~", "VIEW 3": "f4+np_3~", "CLEAR": "f4+np_0~",
                        "X -": "f4+left~", "X +": "f4+right~", "Y +": "f4+up~", "Y -": "f4+down~",
                        "Z +": "f4+pgup~", "Z -": "f4+pgdn~", "VIEW": "f4"}}
for system, key in (("WPN", "f5"), ("THR", "f6"), ("SHLD", "f7")):
    KEYS["Ship Power"].update({system + " +": key + "/200", system + " -": "lalt+%s/200" % key,
                               system + " MAX": key + "~", system + " MIN": "lalt+%s~" % key})
TURNS = {"WEAPONS": ("lalt+f5", "f5", "p"), "THRUSTERS": ("lalt+f6", "f6", "i"), "SHIELDS": ("lalt+f7", "f7", "o"),
         "CAM ZOOM": ("f4+np_subtract", "f4+np_add", "f4+np_multiply"), "OFFSET X": ("f4+left", "f4+right", None),
         "OFFSET Y": ("f4+down", "f4+up", None), "OFFSET Z": ("f4+pgdn", "f4+pgup", None)}
STOCK = ("Ship", "Ship Weapons", "Ship IFCS")


def said(keys):
    """A stroke in the notation above."""
    return keys and "+".join([*keys["hold"], keys["key"]]) + ("~" if keys["mode"] == "through" else "") \
        + ("/%d" % keys["repeat_ms"] if "repeat_ms" in keys else "")


def called(entry):
    """A cell of the layout in the notation above."""
    if "goto" in entry:
        return ">" + entry["image"].removeprefix("tab_").upper().replace("_LIT", " lit")
    return entry["stroke"]["label"] if "stroke" in entry else "%s %s" % (entry["copy"][0], entry["copy"][2])


def junction(link, to):
    """A folder link, which Windows lets anyone make."""
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(to)], check=True, capture_output=True)


class Case(unittest.TestCase):
    """A copy of the fixture at self.profiles, nothing running, backups in self.data."""

    def setUp(self):
        touched.clear()
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-")).resolve()      # not a short or linked spelling
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data, self.appdata, self.imgs = self.tmp / "data", self.tmp / "appdata", self.tmp / "imgs"
        (self.appdata / "Elgato" / "StreamDeck").mkdir(parents=True)
        shutil.copytree(HERE / "imgs", self.imgs)
        for patch in (mock.patch.dict(os.environ, APPDATA=str(self.appdata)),
                      mock.patch.object(layout, "MOVE_WAITS", (0,)), mock.patch.object(layout, "PICTURES", self.imgs)):
            patch.start()
            self.addCleanup(patch.stop)
        self.names = json.loads((HERE / "layout.json").read_text(encoding="utf-8"))
        self.use(self.tmp / "copy")

    def tearDown(self):
        self.assertEqual(touched, [], "a test reached the Stream Deck app's own folder")

    def use(self, home):
        """Put the fixture at <home>/ProfilesV3 and <home>/Plugins and work on that one."""
        shutil.copytree(FIXTURE, home, dirs_exist_ok=True)
        self.profiles = home / "ProfilesV3"
        self.profile = next(p for p in self.profiles.iterdir()
                            if "Plus XL" in (p / "manifest.json").read_text(encoding="utf-8"))
        for page in (self.profile / "Profiles").iterdir():
            (page / "Images").mkdir(exist_ok=True)          # git keeps no empty folder; the real pages have one
        self.look()

    def look(self):
        """What a refusal must leave as it is."""
        self.before = layout.tree(self.profiles)

    def beside(self):
        """Nothing of the tool's own is left beside the profiles."""
        self.assertEqual(sorted(p.name for p in self.profiles.parent.iterdir()), ["Plugins", "ProfilesV3"])

    def run_it(self, command, *extra, running=(), at=None, names=None):
        """(exit code, what was printed) of one command."""
        lines, file = [], self.tmp / "layout.json"
        file.write_text(json.dumps(names or self.names), encoding="utf-8")
        where = ["--profiles-dir", str(at or self.profiles)] if at is not False else []
        programs = running if callable(running) else lambda: set(running)
        code = layout.main([command, *where, *extra], programs, self.data, file, lines.append)
        text = "\n".join(lines)
        self.assertNotIn(DEVICE, text, "the output names the device")
        return code, text

    def page(self, name):
        """(file, content) of the page with this name."""
        for file in (self.profile / "Profiles").glob("*/manifest.json"):
            content = json.loads(file.read_text(encoding="utf-8"))
            if content["Name"] == name:
                return file, content
        return None, None

    def cells(self, page, kind):
        return self.page(page)[1]["Controllers"][kind == "dial"]["Actions"]

    def change(self, page, kind, cell, to):
        """Write a cell into a page the way the app does; None empties it."""
        file, content = self.page(page)
        actions = content["Controllers"][kind == "dial"]["Actions"]
        if to is None:
            del actions[cell]
        else:
            actions[cell] = to
        file.write_bytes(layout.as_the_app_writes(content))
        self.look()

    def top(self):
        return json.loads((self.profile / "manifest.json").read_text(encoding="utf-8"))

    def refused(self, command, saying, **how):
        code, text = self.run_it(command, **how)
        self.assertEqual(code, 2, text)
        self.assertIn(saying, text)
        self.assertEqual(layout.tree(self.profiles), self.before, "a refusal wrote something")
        return text

    def applied(self):
        code, text = self.run_it("apply")
        self.assertEqual(code, 0, text)
        return text


class TheLayout(Case):
    def test_the_layout_is_the_plans(self):
        """Cell for cell against the grids above, and every stroke against the plan's tables."""
        pages = {page["name"]: page for page in self.names["pages"]}
        self.assertEqual([(name, page["add"]) for name, page in pages.items()],
                         [("Ship Power", True), ("Ship Camera", True)] + [(name, False) for name in STOCK])
        for name, rows in GRID.items():
            for kind, lines in (("keys", rows), ("dials", [DIALS[name]])):
                wanted = {"%d,%d" % (c, r): cell.strip() for r, line in enumerate(lines)
                          for c, cell in enumerate(line.split("|")) if cell.strip()}
                self.assertEqual({at: called(entry) for at, entry in pages[name][kind].items()}, wanted, name)
            for entry in pages[name]["keys"].values():
                if "stroke" in entry:
                    self.assertEqual(said(entry["stroke"]["press"]), KEYS[name][entry["stroke"]["label"]])
        for name in STOCK:
            self.assertEqual({at: called(e) for at, e in pages[name]["keys"].items()}, {"3,0": ">PIPS", "4,0": ">CAM"})
            self.assertEqual({at: called(e) for at, e in pages[name]["dials"].items()}, {"4,0": "CAM ZOOM"})
        for page in pages.values():
            self.assertEqual([page["keys"][c]["goto"] for c in ("3,0", "4,0")], ["Ship Power", "Ship Camera"])
            for stroke in (e["stroke"] for e in page["dials"].values() if "stroke" in e):
                self.assertEqual(tuple(said(stroke.get(g)) for g in ("left", "right", "push")), TURNS[stroke["label"]])
                self.assertEqual(stroke["image"], stroke["label"].lower().replace(" ", "_"))
        lamps = [pages["Ship Power"]["keys"]["%d,3" % c] for c in range(4, 8)]
        self.assertEqual([tuple(lamp["set"].values()) for lamp in lamps],
                         [("pwr_plants", "PWR PLANT"), ("pwr_coolers", "COOLERS"), ("pwr_life_support", "LIFE SUP"),
                          ("pwr_sensors", "SENSORS")])

    def faulty(self, saying, change):
        """A layout with this fault is refused, by apply and by check."""
        names = copy.deepcopy(self.names)
        change(names, names["pages"][0]["keys"]["1,1"]["stroke"])
        self.refused("apply", saying, names=names)
        self.refused("check", saying, names=names)

    def test_refusal_f4_with_alt_in_one_stroke(self):
        for alt in ("lalt", "ralt"):
            self.faulty("closes the game", lambda n, s: s["press"].update(hold=["f4", alt], key="np_add"))
            self.faulty("closes the game", lambda n, s: s["press"].update(hold=[alt], key="f4"))
        self.faulty("closes the game",
                    lambda n, s: n["pages"][2]["dials"]["4,0"]["stroke"]["push"].update(hold=["lalt", "f4"]))

    def test_refusal_a_key_or_setting_the_plugin_does_not_know(self):
        def dial(names):
            return names["pages"][0]["dials"]["0,0"]["stroke"]
        self.faulty("no key 'f9'", lambda n, s: s["press"].update(key="f9"))
        self.faulty("no key 'ralt'", lambda n, s: s["press"].update(hold=["ralt"]))
        self.faulty("no mode 'hold'", lambda n, s: s["press"].update(mode="hold"))
        self.faulty("no mode 'through'", lambda n, s: dial(n)["left"].update(mode="through"))
        self.faulty("unknown setting colour", lambda n, s: s.update(colour="red"))
        self.faulty("unknown setting hint", lambda n, s: s.update(hint="a key has none"))
        self.faulty("unknown setting wait", lambda n, s: s["press"].update(wait=1))
        self.faulty("repeat_ms", lambda n, s: s["press"].update(mode="through"))
        self.faulty("is not a file name", lambda n, s: s.update(image="../wpn"))
        self.faulty("is not a file name", lambda n, s: dial(n).update(image="WEAPONS.png"))
        self.faulty("needs press", lambda n, s: s.pop("press"))

    def test_refusal_a_layout_that_makes_no_sense(self):
        def key(at, entry):
            return lambda n, s: n["pages"][0]["keys"].update({at: entry})
        self.faulty("no such key", key("9,0", {"copy": ["Ship", "key", "8,3"]}))
        self.faulty("one of stroke, copy and goto", key("8,0", {"set": {}}))
        self.faulty("a key with an image", key("8,0", {"goto": "Ship"}))
        self.faulty("a key with an image", key("8,0", {"goto": "Ship", "image": "../tab_pips"}))
        self.faulty("a cell this layout writes", key("8,0", {"copy": ["Ship", "key", "3,0"]}))
        self.faulty("unknown name colour", lambda n, s: n["pages"][0].update(colour=1))
        self.faulty("version 2", lambda n, s: n.update(version=2))
        self.faulty("named twice", lambda n, s: n["pages"].append(copy.deepcopy(n["pages"][2])))
        self.faulty("cannot be read", lambda n, s: n.pop("pages"))


class Requirements(Case):
    def test_LR1_check_writes_nothing_and_says_what_it_would_write(self):
        code, text = self.run_it("check")
        self.assertEqual(code, 10)
        self.assertEqual(layout.tree(self.profiles), self.before)
        self.assertFalse(self.data.exists())
        lines = [line for line in text.splitlines() if re.match(r"Ship.* / (key|dial) \d,\d / ", line)]
        self.assertEqual([sum(kind in line for line in lines) for kind in (" / key ", " / dial ")], [58, 13])
        self.assertIn("Ship Power / key 1,1 / stroke WPN +", lines)
        self.assertIn("Ship Camera / key 3,0 / go to Ship Power, page 6", lines)
        self.assertIn("SC Keys (com.scmoza.sckeys) is not installed", text)
        plugin = self.profiles.parent / "Plugins" / "com.scmoza.sckeys.sdPlugin"
        plugin.mkdir()
        (plugin / "manifest.json").write_text("{}", encoding="utf-8")
        self.assertNotIn("not installed", self.run_it("check")[1])
        self.applied()
        code, text = self.run_it("check")
        self.assertEqual(code, 0, text)
        self.change("Ship Camera", "key", "1,1", None)
        code, text = self.run_it("check")
        self.assertEqual((code, text.splitlines()[0]), (10, "Ship Camera / key 1,1 / stroke CAM -"))

    def test_LR2_the_game_runs_nothing_is_written_anywhere(self):
        for command in ("apply", "undo"):
            self.refused(command, "Star Citizen is running", running=["starcitizen.exe"])
        self.assertEqual(self.run_it("check", running=["starcitizen.exe"])[0], 10)

    @unittest.skipUnless(sys.platform == "win32", "the spellings are Windows'")
    def test_LR2_the_app_runs_its_own_folder_is_refused_however_it_is_spelled(self):
        self.use(self.appdata / "Elgato" / "StreamDeck")
        real, link = str(self.profiles), self.tmp / "link"
        junction(link, self.profiles.parent)
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, HERE)
        ways = [False, real, real.upper(), real.lower(), real + "\\", real.replace("\\", "/"), real + "\\.",
                real + "\\..\\ProfilesV3", os.path.relpath(real), "\\\\?\\" + real, str(link / "ProfilesV3")]
        for way in ways:
            for command in ("apply", "undo", "remove"):
                with self.subTest(way=way, command=command):
                    self.refused(command, "app is running", at=way, running=["streamdeck.exe"])
        self.assertEqual(self.run_it("check", at=False, running=["streamdeck.exe"])[0], 10)
        self.assertEqual(self.run_it("apply", at=False)[0], 0)
        self.assertEqual(self.run_it("undo", at=False)[0], 0)
        self.assertEqual(layout.tree(self.profiles), self.before)

    def test_LR2_the_app_runs_its_profiles_folder_is_a_link_to_another_place(self):
        home = self.appdata / "Elgato" / "StreamDeck"
        junction(home / "ProfilesV3", self.profiles)
        shutil.copytree(FIXTURE / "Plugins", home / "Plugins")
        for command in ("apply", "undo", "remove"):
            self.refused(command, "app is running", at=False, running=["streamdeck.exe"])
            self.refused(command, "app is running", running=["streamdeck.exe"])

    def test_LR2_the_app_runs_a_copy_elsewhere_may_be_written(self):
        self.assertEqual(self.run_it("apply", running=["streamdeck.exe"])[0], 0)
        self.assertEqual(self.run_it("undo", running=["streamdeck.exe"])[0], 0)

    def test_LR2_what_cannot_be_told_is_refused(self):
        def no_list():
            raise OSError("no list")
        self.refused("apply", "cannot be told", running=no_list)
        self.refused("undo", "cannot be told", running=no_list)
        with mock.patch.dict(os.environ):
            del os.environ["APPDATA"]
            self.refused("apply", "app is running", running=["streamdeck.exe"])
            self.assertEqual(self.run_it("apply", at=False)[0], 2)

    def test_LR2_the_app_starts_while_the_backup_is_made(self):
        self.use(self.appdata / "Elgato" / "StreamDeck")
        answers = iter([set(), {"streamdeck.exe"}])
        self.refused("apply", "app is running", at=False, running=lambda: next(answers))
        self.beside()

    @unittest.skipUnless(sys.platform == "win32", "elsewhere the list is never read")
    def test_LR2_the_real_program_list_is_a_whole_one(self):
        self.assertIn(Path(sys.executable).name.lower(), layout.running_programs())
        with mock.patch.object(layout.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=b"")):
            self.assertRaises(OSError, layout.running_programs)

    def test_LR3_the_backup_is_whole_and_undo_gives_the_profile_back_byte_for_byte(self):
        was = layout.tree(self.profile)
        self.applied()
        self.assertNotEqual(layout.tree(self.profile), was)
        backup, = (self.data / "backup").iterdir()
        self.assertEqual(layout.tree(backup / "profile"), was)
        code, text = self.run_it("undo")
        self.assertEqual(code, 0, text)
        self.assertEqual(layout.tree(self.profiles), self.before)
        self.beside()
        self.assertIn("nothing written", self.run_it("undo")[1])

    def test_LR3_undo_takes_the_newest_backup_and_keeps_what_it_replaces(self):
        self.applied()
        first = layout.tree(self.profile)
        names = copy.deepcopy(self.names)
        names["pages"][0]["keys"]["8,2"] = {"stroke": {"label": "NEW",
                                                       "press": {"hold": [], "key": "p", "mode": "tap"}}}
        self.assertEqual(self.run_it("apply", names=names)[0], 0)
        second = layout.tree(self.profile)
        self.assertNotEqual(first, second)
        self.assertEqual(self.run_it("undo")[0], 0)
        self.assertEqual(layout.tree(self.profile), first)
        kept, = (self.data / "undone").iterdir()
        self.assertEqual(layout.tree(kept / "profile"), second)

    def test_LR3_a_backup_that_is_not_whole_is_never_put_back(self):
        self.refused("undo", "no backup")
        self.applied()
        self.look()
        backup, = (self.data / "backup").iterdir()
        page = next((backup / "profile").glob("Profiles/*/manifest.json"))
        page.write_bytes(page.read_bytes() + b" ")
        self.refused("undo", "not what it was")
        (backup / "backup.json").unlink()
        self.refused("undo", "no backup")

    def test_LR3_a_backup_of_another_folder_is_never_put_here(self):
        self.applied()
        self.use(self.tmp / "other")
        self.refused("undo", "no backup of this profiles folder")

    def test_LR3_a_copy_that_comes_out_different_stops_the_work(self):
        def bad_copy(source, target):
            layout.write_flushed(target, Path(source).read_bytes()[:-1])
        with mock.patch.object(layout, "copy_flushed", bad_copy):
            code, text = self.run_it("apply")
        self.assertEqual(code, 1, text)
        self.assertEqual(layout.tree(self.profiles), self.before)
        self.refused("undo", "no backup")

    def test_LR3_undo_makes_no_second_profile_of_the_name(self):
        self.applied()
        self.profile.rename(self.profiles / (str(uuid.uuid4()).upper() + ".sdProfile"))
        self.look()
        self.refused("undo", "installed anew")

    def test_LR3_a_backup_with_a_damaged_record_is_passed_over_and_named(self):
        self.applied()
        first, = (self.data / "backup").iterdir()
        later = first.with_name(first.name + "-later")
        shutil.copytree(first, later)
        (later / "backup.json").write_bytes(b"{")
        code, text = self.run_it("undo")
        self.assertEqual(code, 0, text)
        self.assertIn(later.name + " cannot be read, so it is passed over", text)
        self.assertEqual(layout.tree(self.profiles), self.before)

    def test_LR3_undo_looks_again_right_before_the_swap(self):
        for late in ("the app starts", "the profile changes"):
            with self.subTest(late):
                self.use(self.appdata / "Elgato" / "StreamDeck")
                self.assertEqual(self.run_it("apply", at=False)[0], 0)
                self.look()
                asked = []

                def programs():
                    asked.append(1)
                    if len(asked) == 2 and late == "the profile changes":
                        (self.profile / "late").write_bytes(b"x")
                    return {"streamdeck.exe"} if len(asked) == 2 and late == "the app starts" else set()
                code, text = self.run_it("undo", at=False, running=programs)
                self.assertEqual((code, len(asked)), (2 if late == "the app starts" else 1, 2), text)
                (self.profile / "late").unlink(missing_ok=True)
                self.assertEqual(layout.tree(self.profiles), self.before)
                shutil.rmtree(self.profiles)
                shutil.rmtree(self.data)

    def test_remove_takes_all_of_ours_out_after_any_number_of_applies(self):
        self.applied()
        names = copy.deepcopy(self.names)
        names["pages"][2]["keys"]["7,0"] = {"stroke": {"label": "NEW",
                                                       "press": {"hold": [], "key": "p", "mode": "tap"}}}
        self.assertEqual(self.run_it("apply", names=names)[0], 0)
        code, text = self.run_it("remove")          # with the layout that no longer names the last cell
        self.assertEqual(code, 0, text)
        self.assertIn("the pages Ship Power and Ship Camera", text)
        self.assertEqual(layout.tree(self.profiles), self.before)
        self.beside()
        self.assertIn("nothing written", self.run_it("remove")[1])
        self.assertEqual(self.run_it("undo")[0], 0)                      # one step back: ours are there again
        self.assertEqual(self.run_it("check", names=names)[0], 0)

    def test_remove_keeps_what_the_user_did_since(self):
        theirs = dict(self.cells("Ship", "key")["0,0"], ActionID="0b0c7c0e-0000-4000-8000-000000000001")
        self.change("Ship", "key", "5,0", theirs)
        want = layout.tree(self.profiles)
        self.change("Ship", "key", "5,0", None)
        self.applied()
        self.change("Ship", "key", "5,0", theirs)
        ours = self.cells("Ship", "key")["3,0"]
        self.change("Ship", "key", "6,0", ours)                           # moved by hand: still ours
        self.change("Ship", "key", "3,0", None)
        top = self.top()
        top["Pages"]["Current"] = layout.page_id("Ship Camera")
        (self.profile / "manifest.json").write_bytes(layout.as_the_app_writes(top))
        code, text = self.run_it("remove")
        self.assertEqual(code, 0, text)
        self.assertEqual(layout.tree(self.profiles), want)

    def test_remove_refuses_while_running_and_over_a_key_of_someone_else(self):
        self.applied()
        self.look()
        self.refused("remove", "Star Citizen is running", running={"starcitizen.exe"})
        theirs = dict(self.cells("Ship", "key")["0,0"], ActionID="0b0c7c0e-0000-4000-8000-000000000001")
        self.change("Ship Power", "key", "8,2", theirs)
        self.refused("remove", "Ship Power / key 8,2")

    def test_LR4_a_cell_of_someone_else_stops_everything(self):
        theirs = self.cells("Ship", "key")["8,0"]
        for page, kind, cell in (("Ship", "key", "4,0"), ("Ship Weapons", "key", "3,0"), ("Ship IFCS", "dial", "4,0")):
            with self.subTest(page=page, kind=kind):
                self.change(page, kind, cell, theirs)
                text = self.refused("apply", "%s / %s %s (Operator Mode)" % (page, kind, cell))
                self.refused("check", "did not make")
                self.assertEqual(text.count("Operator Mode"), 1)
                self.assertFalse(self.data.exists(), "a refused run took a backup")
                self.change(page, kind, cell, None)
        self.applied()
        self.change("Ship Power", "key", "1,1", theirs)
        self.refused("apply", "Ship Power / key 1,1 (Operator Mode)")

    def test_LR4_its_own_cell_is_written_again(self):
        self.applied()
        good = self.cells("Ship", "dial")["4,0"]
        self.assertEqual(good["ActionID"], layout.action_id("Ship", "dial", "4,0"))
        self.assertNotIn(good["ActionID"], json.dumps(good["Settings"]), "the mark is not in the settings")
        self.change("Ship", "dial", "4,0", {**good, "Settings": {"label": "old"}})
        self.assertEqual(self.run_it("check")[1].splitlines()[0], "Ship / dial 4,0 / stroke CAM ZOOM")
        self.applied()
        self.assertEqual(self.cells("Ship", "dial")["4,0"], good)

    def test_LR4_what_the_layout_does_not_name_keeps_its_bytes(self):
        was = {name: (self.page(name)[0].read_bytes(), self.page(name)[1]) for name in STOCK}
        written = {"Profiles/%s/manifest.json" % self.page(name)[0].parent.name for name in STOCK} | {"manifest.json"}
        before, top = layout.tree(self.profile), self.top()
        self.applied()
        now = layout.tree(self.profile)
        self.assertEqual({path: now[path] for path in before if path not in written},
                         {path: held for path, held in before.items() if path not in written})
        for name in STOCK:
            raw, old = was[name]
            new = self.page(name)[0].read_bytes()
            for kind, added in ((0, ("3,0", "4,0")), (1, ("4,0",))):
                cells = self.page(name)[1]["Controllers"][kind]["Actions"]
                self.assertEqual(set(cells) - set(old["Controllers"][kind]["Actions"]), set(added))
                for cell in added:             # cut our cells out of the new bytes: what is left is the old bytes
                    ours = b'"%s":%s' % (cell.encode(), layout.as_the_app_writes(cells[cell]))
                    new = new.replace(ours + b",", b"", 1) if ours + b"," in new else new.replace(b"," + ours, b"", 1)
            self.assertEqual(new, raw, name)
        after = self.top()
        del after["Pages"]["Pages"][-2:]
        self.assertEqual(after, top)

    def test_LR4_a_file_the_app_writes_in_another_way_is_refused(self):
        file, content = self.page("Ship")
        file.write_text(json.dumps(content, indent=1), encoding="utf-8")
        self.look()
        self.refused("apply", "not written the way this tool knows")

    def test_LR4_a_cell_an_earlier_layout_wrote_stays_and_is_named(self):
        self.applied()
        names = copy.deepcopy(self.names)
        del names["pages"][0]["keys"]["8,1"]
        code, text = self.run_it("check", names=names)
        self.assertEqual(code, 0)
        self.assertIn("Ship Power / key 8,1 was written by an earlier layout and stays", text)

    def test_LR5_the_pages_come_last_and_the_page_keys_follow_their_place(self):
        was = self.top()["Pages"]["Pages"]
        self.assertEqual(len(was), 5, "five pages here, nine on the deck: a tool with 10 and 11 written in fails")
        self.applied()
        pages = self.top()["Pages"]["Pages"]
        self.assertEqual(pages[:5], was)
        self.assertEqual(len(pages), 7)
        for listed, name in zip(pages[5:], ("Ship Power", "Ship Camera")):
            self.assertEqual(listed, listed.lower())
            self.assertEqual(self.page(name)[0].parent.name, listed.upper())
            self.assertTrue((self.page(name)[0].parent / "Images").is_dir())
        for page in ("Ship Power", "Ship Camera", *STOCK):
            self.assertEqual([self.cells(page, "key")[c]["Settings"] for c in ("3,0", "4,0")],
                             [{"PageIndex": 6}, {"PageIndex": 7}], page)
        # The user moves our camera page to the front in the app: the keys are put right by the next run.
        top = self.top()
        top["Pages"]["Pages"] = [pages[-1]] + pages[:-1]
        (self.profile / "manifest.json").write_bytes(layout.as_the_app_writes(top))
        self.applied()
        self.assertEqual(self.top(), top, "a page that is there is not added again")
        self.assertEqual(self.cells("Ship", "key")["4,0"]["Settings"], {"PageIndex": 1})
        self.assertEqual(self.cells("Ship Power", "key")["3,0"]["Settings"], {"PageIndex": 7})

    def test_LR5_a_page_of_ours_under_another_name_is_refused(self):
        self.applied()
        file, content = self.page("Ship Power")
        file.write_bytes(layout.as_the_app_writes({**content, "Name": "Pips"}))
        self.look()
        self.refused("apply", "has another name now")

    def test_LR5_a_page_key_is_the_apps_own_go_to_page_with_its_picture(self):
        names = copy.deepcopy(self.names)
        names["pages"][0]["keys"]["8,0"] = {"goto": "On Foot", "image": "tab_cam"}      # a stock page, and no title
        names["pages"][0]["keys"]["3,0"]["title"] = "PIPS"
        self.assertEqual(self.run_it("apply", names=names)[0], 0)
        for page, cell, image in (("Ship", "3,0", "tab_pips"), ("Ship Power", "3,0", "tab_pips_lit"),
                                  ("Ship Power", "4,0", "tab_cam"), ("Ship Camera", "4,0", "tab_cam_lit")):
            made = self.cells(page, "key")[cell]
            self.assertEqual((made["UUID"], made["Plugin"]["UUID"]),
                             ("com.elgato.streamdeck.page.goto", "com.elgato.streamdeck.page"))
            state, = made["States"]
            self.assertRegex(state["Image"], r"^Images/[0-9A-TVW]{26}Z\.png$")
            self.assertEqual((self.page(page)[0].parent / state["Image"]).read_bytes(),
                             (self.imgs / (image + ".png")).read_bytes())
        for cell, page, title in (("3,0", 6, "PIPS"), ("8,0", 5, None)):
            made = self.cells("Ship Power", "key")[cell]
            self.assertEqual((made["Settings"], made["States"][0]["ShowTitle"], made["States"][0].get("Title")),
                             ({"PageIndex": page}, title is not None, title))
        # Another picture under the same name: the next check says so, and it replaces the old one's file.
        picture = self.imgs / "tab_pips.png"
        picture.write_bytes(picture.read_bytes() + b"new")
        code, text = self.run_it("check", names=names)
        self.assertEqual((code, [line for line in text.splitlines() if " / key " in line]),
                         (10, ["%s / key 3,0 / go to Ship Power, page 6" % page for page in ("Ship Camera", *STOCK)]))
        files = len(layout.tree(self.profile))
        self.assertEqual(self.run_it("apply", names=names)[0], 0)
        self.assertEqual(len(layout.tree(self.profile)), files)
        self.assertEqual(self.run_it("check", names=names)[0], 0)

    def test_refusal_a_page_key_without_its_page_or_its_picture(self):
        self.names["pages"][0]["keys"]["8,0"] = {"goto": "Racing", "image": "tab_cam"}
        self.refused("apply", "\"Racing\" to go to is not in the profile")
        del self.names["pages"][0]["keys"]["8,0"]
        (self.imgs / "tab_cam.png").write_bytes(b"not a picture")
        self.refused("apply", "not a PNG of 144 x 144")
        (self.imgs / "tab_cam.png").unlink()
        self.refused("apply", "tab_cam.png is missing")

    def test_LR6_copies_are_the_users_own_cells(self):
        self.applied()
        ids, ship = set(), self.cells("Ship", "key")
        for page, place in (("Ship Power", 5), ("Ship Camera", 6)):
            for cell in ("0,0", "0,2", "0,3", "1,0", "2,0", "8,3"):
                made, own = self.cells(page, "key")[cell], ship[cell]
                self.assertEqual(made, {**own, "ActionID": made["ActionID"],
                                        "Settings": {**own["Settings"], "sd_page": place}})
                ids |= {made["ActionID"], own["ActionID"]}
            lit = self.cells(page, "key")["0,1"]["Settings"]
            self.assertEqual((lit["nav_also"], lit["sd_page"]), ("3,4,6,7", place))
            self.assertEqual(self.cells(page, "dial")["5,0"]["Settings"],
                             {**self.cells("Ship", "dial")["5,0"]["Settings"], "sd_page": place})
        self.assertEqual(ship["0,1"]["Settings"]["nav_also"], "3,4", "the stock tab is as it was")
        self.assertEqual(len(ids), 18, "an id is used twice")
        self.assertEqual([self.cells("Ship Power", "key")[c]["Settings"]["field_id"] for c in ("1,3", "2,3", "3,3")],
                         ["pwr_weapons", "pwr_engines", "pwr_shields"])
        # StarDeck calls the thrusters ENG; our copy reads THR, as the keys above it do, and theirs stays.
        switches = [self.cells("Ship Power", "key")[c]["Settings"] for c in ("1,3", "2,3", "3,3")]
        self.assertEqual([settings.get("label_text") for settings in switches], [None, "THR", None])
        self.assertNotIn("label_text", ship["3,1"]["Settings"])
        self.assertEqual(self.cells("Ship Power", "key")["4,3"]["Settings"],
                         {"field_id": "pwr_plants", "label_text": "PWR PLANT", "sd_page": 5,
                          "sd_profile": "StarDeck Plus XL", "see_through": True})

    def test_LR6_a_stroke_has_the_shape_of_a_stardeck_cell(self):
        self.applied()
        for page, kind, cell, like in (("Ship Power", "key", "1,1", "1,0"), ("Ship", "dial", "4,0", "5,0")):
            made, own = self.cells(page, kind)[cell], self.cells("Ship", kind)[like]
            self.assertEqual(set(made), set(own))
            self.assertEqual(made["Plugin"], {"Name": "SC Keys", "UUID": "com.scmoza.sckeys", "Version": "0.1.0.0"})
            self.assertEqual(made["UUID"], "com.scmoza.sckeys.stroke")
        self.assertEqual(self.cells("Ship Power", "key")["1,1"]["Settings"],
                         self.names["pages"][0]["keys"]["1,1"]["stroke"])

    def test_LR6_settings_are_checked_against_stardecks_own_lists(self):
        lamp, tab = (self.names["pages"][0]["keys"][cell] for cell in ("4,3", "0,0"))
        for name, value, saying in (("colour", "red", "no such setting"),
                                    ("field_id", "pwr_radar", "not one of its values"),
                                    ("label_text", "x" * 33, "longer than 32"),
                                    ("see_through", "yes", "not a boolean")):
            with mock.patch.dict(lamp["set"], {name: value}):
                self.refused("apply", saying)
        for name, value, code in (("nav_color", "role:mode", 10), ("nav_color", "#00ff00", 10),
                                  ("nav_color", "green", 2), ("nav_page", 64, 10), ("nav_page", 65, 2),
                                  ("nav_page", 0, 2), ("nav_page", "3", 2)):
            with mock.patch.dict(tab, set={name: value}):
                self.assertEqual(self.run_it("check")[0], code, value)
        next(self.profiles.parent.glob("Plugins/*/assistant/gauge.json")).unlink()
        self.refused("apply", "assistant/gauge.json")

    def test_LR6_a_source_that_is_gone_or_changed_is_refused(self):
        ship = self.cells("Ship", "key")
        someone = {"UUID": "com.someone.else"}
        for cell, to, saying in (("8,3", None, "is empty"),
                                 ("8,3", {**ship["8,3"], "Plugin": someone}, "not one of StarDeck's"),
                                 ("8,3", {**ship["8,3"], "States": [{"Image": "Images/X.png"}]}, "picture of its own"),
                                 ("0,1", ship["8,3"], "not a page tab"),
                                 ("0,1", {**ship["0,1"], "Settings": {"nav_also": "all"}}, "does not know")):
            with self.subTest(cell=cell, saying=saying):
                self.change("Ship", "key", cell, to)
                self.refused("apply", saying)
                self.change("Ship", "key", cell, ship[cell])

    def test_LR7_a_second_apply_changes_nothing(self):
        def everything():
            return {path: (path.stat().st_mtime_ns, path.is_file() and path.read_bytes())
                    for path in self.profile.rglob("*")}
        self.applied()
        now = everything()
        self.assertIn("nothing written", self.applied())
        self.assertEqual(everything(), now)
        self.assertEqual(len(list((self.data / "backup").iterdir())), 1, "nothing to write takes no backup")
        first = layout.tree(self.profile)
        self.run_it("undo")
        self.applied()
        self.assertEqual(layout.tree(self.profile), first, "the same layout gives the same bytes, ids and all")

    def test_LR7_a_run_that_fails_leaves_the_old_profile(self):
        real_rename, real_write, calls = os.rename, layout.write_flushed, []

        def disk_full(path, written):
            calls.append(path)
            if layout.NEW in str(path) and sum(layout.NEW in str(p) for p in calls) > 3:
                raise OSError(28, "No space left on device")
            real_write(path, written)

        def rename_fails(number):
            def rename(source, target):
                calls.append(source)
                if len(calls) == number:
                    raise PermissionError(13, "held")
                real_rename(source, target)
            return rename

        def spoiled(path, written):
            real_write(path, written + b" " if layout.NEW in str(path) else written)

        for what, patch in (("the disk fills up", mock.patch.object(layout, "write_flushed", disk_full)),
                            ("the old folder is held", mock.patch.object(layout.os, "rename", rename_fails(1))),
                            ("the new folder is held", mock.patch.object(layout.os, "rename", rename_fails(2))),
                            ("the new one is not as planned", mock.patch.object(layout, "write_flushed", spoiled))):
            with self.subTest(what):
                calls.clear()
                with patch:
                    code, text = self.run_it("apply")
                self.assertEqual(code, 1, text)
                self.assertIn("the profile is as it was", text)
                self.assertEqual(layout.tree(self.profiles), self.before)
                self.beside()
        self.applied()

    def test_LR7_the_profile_changes_while_the_backup_is_made(self):
        looks = []

        def programs():
            looks.append(1)
            if len(looks) == 2:
                (self.profile / "Images").mkdir()
            return set()
        code, text = self.run_it("apply", running=programs)
        self.assertEqual(code, 1, text)
        self.assertIn("something else changed the profile", text)
        self.assertIsNone(self.page("Ship Power")[0])

    def test_LR7_a_run_killed_in_the_middle_of_the_swap_is_mended_by_undo(self):
        def killed(source, target):
            os.replace(source, target)
            if str(target).endswith(layout.OLD):
                raise SystemExit("killed")
        with mock.patch.object(layout, "move", killed), self.assertRaises(SystemExit):
            self.run_it("apply")
        self.assertFalse(self.profile.exists())
        for command in ("check", "apply"):
            code, text = self.run_it(command)
            self.assertEqual(code, 2)
            self.assertIn("`undo` puts the backup back", text)
        self.assertEqual(self.run_it("undo")[0], 0)
        self.assertEqual(layout.tree(self.profiles), self.before)
        self.beside()

    def test_LR8_the_tests_use_an_invented_profile(self):
        """tearDown checks after every test that nothing under the real %APPDATA%/Elgato was opened."""
        watch("open", (os.path.join(REAL, "StreamDeck", "x"), "r"))
        self.assertEqual(len(touched), 1, "the hook sees a path there")
        touched.clear()
        devices = [json.loads(file.read_text(encoding="utf-8"))["Device"]["UUID"]
                   for file in FIXTURE.glob("ProfilesV3/*/manifest.json")]
        self.assertEqual([DEVICE in device for device in devices], [True, True])
        self.assertEqual(list(HERE.rglob("*.xml")), [], "the game lists every .xml here as a control profile")


class Refusals(Case):
    def test_refusal_the_profile_is_not_there(self):
        other = {**self.top(), "InstalledByPluginUUID": "someone"}
        (self.profile / "manifest.json").write_bytes(layout.as_the_app_writes(other))
        self.look()
        self.refused("check", "was not found")
        self.refused("apply", "was not found")
        for command in ("check", "apply", "undo"):
            self.assertIn("no such profiles folder", self.run_it(command, at=self.tmp / "nowhere")[1])

    def test_refusal_the_profile_is_there_twice(self):
        shutil.copytree(self.profile, self.profiles / "ANOTHER.sdProfile")
        self.look()
        self.refused("check", "2 times")
        self.refused("apply", "2 times")

    def test_refusal_a_stock_page_is_missing_or_there_twice(self):
        file, content = self.page("Ship Weapons")
        for name, saying in (("Renamed", "the page \"Ship Weapons\" is not in the profile"),
                             ("Ship", "2 pages named \"Ship\"")):
            file.write_bytes(layout.as_the_app_writes({**content, "Name": name}))
            self.look()
            self.refused("apply", saying)

    def test_refusal_a_page_to_copy_from_is_missing(self):
        self.names["pages"][0]["keys"]["8,0"] = {"copy": ["Racing", "key", "0,0"]}
        self.refused("apply", "the page \"Racing\", which the layout copies from")

    def test_refusal_the_profile_is_not_laid_out_as_known(self):
        file, _ = self.page("On Foot")
        held = file.read_bytes()
        file.write_bytes(b"{")
        self.look()
        self.refused("apply", "cannot be read")
        file.write_bytes(held)
        shutil.rmtree(file.parent)
        self.look()
        self.refused("apply", "not laid out as this tool knows it")

    @unittest.skipUnless(sys.platform == "win32", "a junction is Windows' own")
    def test_refusal_the_profile_is_a_link(self):
        self.applied()
        shutil.move(self.profile, self.tmp / "elsewhere")
        junction(self.profile, self.tmp / "elsewhere")
        self.look()
        self.refused("apply", "is a link")
        self.refused("undo", "is a link")
        os.rmdir(self.profile)


if __name__ == "__main__":
    unittest.main()
