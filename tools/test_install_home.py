#!/usr/bin/env python3
"""Tests for the program's folder, its update and its removal (plan T1194, sections 8.1 to 8.4, stage 4).

    python tools/test_install_home.py

The files are real, in a temporary folder outside the repo; the user's variables, the registry and the programs are
invented. `TempWorld` refuses every write outside its own folder, so a test that fails cannot harm the PC, and the
tests that hand the module a forged record see the refusal as a failure. Shortcuts are real `.lnk` files. The tests
of real files need Windows and are skipped elsewhere; those on `FakeWorld` run anywhere.
"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from install_test_support import LIVE, LOCAL, PROFILE, PY, SOURCE, FakeWorld, stock_pc
from scinstall import home as h
from scinstall import screens
from scinstall import world as w

WINDOWS = os.name == "nt"
MAPPINGS = "user\\client\\0\\controls\\mappings"
OLD, NEWER, NEWEST = ("0123abcd" * 5, "2026-12-20T10:00:00-08:00"), ("4567abcd" * 5, "2026-12-28T10:00:00-08:00"), \
    ("89ababcd" * 5, "2026-12-28T18:30:00Z")
NONE_RUNS = {"scdash.py": w.Ran(0, "Not running (data x).", ""),
             "scffb.py": w.Ran(0, "scffb: no service is running", "")}
OPTIONS = {"in_place": False, "python": PY, "parts": {}, "autostart": {}, "desktop": False, "protoc": None}


class CutOff(BaseException):
    """The window was closed: nothing after this happens."""


class TempWorld(w.RealWorld):
    """Real files under one temporary folder, and nothing else of this PC."""

    def __init__(self, root):
        super().__init__()
        self.root, self.registry, self.answers = root, {}, {}
        self.printed, self.ran, self.changed = [], [], []
        self.cut_after, self.watch, self.most_profiles, self.refuse = None, None, 0, ()

    def env(self, name):
        user = self.root + "\\Users\\example"
        return {"USERPROFILE": user, "LOCALAPPDATA": user + "\\AppData\\Local", "SystemDrive": "C:",
                "APPDATA": user + "\\AppData\\Roaming", "TEMP": user + "\\AppData\\Local\\Temp"}.get(name)

    def reg_value(self, key, name):
        return self.registry.get((key, name))

    def set_user_env(self, name, value):
        self.registry[(w.USER_ENV_KEY, name)] = value

    def remove_user_env(self, name):
        self.registry.pop((w.USER_ENV_KEY, name), None)

    def print_line(self, text):
        self.printed.append(text)

    def run(self, args, timeout, env=None, attached=False, changes=True, cwd=None, on_line=None):
        args = w.checked_args(args, changes)
        self.ran.append((" ".join(args), env, cwd))
        script, runs = os.path.basename(args[-2]), w.Ran(0, "Stopped (pid 1).", "")
        return self.answers.get(script + " " + args[-1], self.answers.get(script, runs))

    def _change(self, name, path, *args, **kwargs):
        target = args[0] if name == "replace" else path
        if not (os.path.abspath(target).lower() + "\\").startswith(self.root.lower() + "\\"):
            raise AssertionError("%s outside the test's folder: %s" % (name, target))
        if self.cut_after is not None:
            if self.cut_after == 0:
                raise CutOff()
            self.cut_after -= 1
        self.changed.append((name, target))
        if any(target.lower().endswith(one.lower()) for one in self.refuse):
            raise PermissionError(13, "Permission denied", target)
        getattr(w.RealWorld, name)(self, path, *args, **kwargs)
        if self.watch and os.path.isdir(self.watch):
            count = sum(n.lower().endswith(".xml") for n in os.listdir(self.watch))
            self.most_profiles = max(self.most_profiles, count)

    def write_bytes(self, path, data, new=False, flush=False):
        self._change("write_bytes", path, data, new=new, flush=flush)

    def replace(self, source, target):
        self._change("replace", source, target)

    def remove_file(self, path):
        self._change("remove_file", path)

    def make_dir(self, path):
        self._change("make_dir", path)

    def remove_dir(self, path):
        self._change("remove_dir", path)

    def write_shortcut(self, path, target, arguments=(), folder=None, description="", icon=None):
        self._change("write_shortcut", path, target, arguments, folder, description, icon)


def program(stamp, **changes):
    """The files of an invented version of the program; a change of None takes one out."""
    files = {"Install.cmd": "@echo off\r\n", "MOZA.xml": "<ActionMaps/>\r\n", "README.md": "# Read me\n",
             "tools/install.py": "print('hello')\n", "tools/scinstall/VERSION": "%s %s\n" % stamp,
             "tools/scsdk.py": "# sdk\n", "dashboard/scdash.py": "# dashboard\n", "ffb/scffb.py": "# ffb\n",
             "cards/MOZA_MTQ_ref.png": "\x89PNG", "guide/app/index.html": "<html>", "old.txt": "of the old version\n",
             "deep/er/old.txt": "too\n", "scsdk/sdk_manifest.json": "{}\n", "scsdk/bridge/Cargo.toml": "[package]\n"}
    files.update({name.replace("__", "/").replace("_DOT_", "."): text for name, text in changes.items()})
    return {name: text.encode("utf-8") for name, text in files.items() if text is not None}


@unittest.skipUnless(WINDOWS, "real files are tested on Windows")
class RealFiles(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="sc-moza-test-"))
        self.addCleanup(self.clean)
        self.world = TempWorld(self.root)
        self.home = self.world.env("LOCALAPPDATA") + "\\Programs\\starcitizen-moza-hotas"
        self.source = self.root + "\\Downloads\\one"
        self.live = self.root + "\\Games\\LIVE"
        self.mappings = self.live + "\\" + MAPPINGS
        os.makedirs(self.live + "\\user\\client\\0")
        self.record = {"home": self.home, "live": self.live, "env": {}, "shortcuts": [], "profile_copy": None,
                       "parts": {"ffb": True, "dashboard": True, "guide": True, "bindings": True}, "bridge": "built"}
        self.options = dict(OPTIONS, source=self.source, repo=self.home, live=self.live, note=self.note)
        self.write(self.source, program(OLD))

    def clean(self):
        for folder, folders, _ in os.walk(self.root):
            for name in folders:
                if os.path.isjunction(os.path.join(folder, name)):
                    os.rmdir(os.path.join(folder, name))         # before rmtree, whatever that does with one
        shutil.rmtree(self.root)

    # helpers

    def note(self, known):
        """What the flow does with what a step says it is about to do: it is saved at once."""
        self.record.update(json.loads(json.dumps(known)))

    def write(self, folder, files):
        for name, data in files.items():
            path = Path(folder, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)

    def tree(self, folder):
        """{name: bytes} of the files really there, links not followed."""
        found = {}
        for at, folders, names in os.walk(folder):
            folders[:] = [n for n in folders if not os.path.isjunction(os.path.join(at, n))]
            for name in names:
                path = Path(at, name)
                found[path.relative_to(folder).as_posix()] = path.read_bytes()
        return found

    def manifest(self):
        return json.loads(Path(h.manifest_path(self.world)).read_bytes())

    def junction(self, link, target):
        import _winapi
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.makedirs(target, exist_ok=True)
        _winapi.CreateJunction(target, link)

    def step(self, name, **changes):
        """Run a step the way the flow does: merge what it wants recorded."""
        out = h.STEPS[name](self.world, dict(self.record), dict(self.options, **changes))
        self.record.update(out["fields"].get("record", {}))
        return out

    def ok(self, out):
        self.assertTrue(out["ok"], out)
        return out

    def from_newer(self, stamp=NEWER, **changes):
        """The options of a run from another downloaded copy, which is written first."""
        source = self.root + "\\Downloads\\" + stamp[0][:4]
        self.write(source, program(stamp, **changes))
        self.options["source"] = source
        return source

    def remove(self, parts=None, keep_data=True):
        out = h.remove(self.world, dict(self.record), self.options, parts, keep_data)
        self.record.update(out["fields"]["record"])
        return out


class Copy(RealFiles):
    def test_every_file_is_copied_and_recorded(self):
        self.write(self.source,
                   {"dashboard/data/config.json": "{}", "ffb/data/x": "1", "guide/data/user/state.json": "{}",
                                 "scsdk/bin/scbridge.exe": "MZ", ".git/HEAD": "ref", "tools/__pycache__/a.pyc": "x"})
        out = self.ok(self.step("H1"))
        self.assertEqual(program(OLD), self.tree(self.home))
        manifest = self.manifest()
        self.assertEqual({n: h.sha(d) for n, d in program(OLD).items()}, manifest["files"])
        self.assertEqual({"schema": 1, "commit": OLD[0], "date": OLD[1]},
                         {k: v for k, v in manifest.items() if k != "files"})
        self.assertEqual((14, 0, []), tuple(out["fields"][k] for k in ("written", "deleted", "kept")))

    def test_twice_changes_nothing(self):
        self.ok(self.step("H1"))
        self.world.changed.clear()
        out = self.ok(self.step("H1"))
        self.assertEqual("already", out["detail"])
        self.assertEqual([], self.world.changed)

    def test_a_missing_file_comes_back(self):
        self.ok(self.step("H1"))
        os.remove(self.home + "\\README.md")
        self.ok(self.step("H1"))
        self.assertEqual(program(OLD), self.tree(self.home))

    def test_the_copy_does_not_carry_the_mark_of_a_download(self):
        with open(self.source + "\\Install.cmd:Zone.Identifier", "w") as f:
            f.write("[ZoneTransfer]\nZoneId=3\n")
        self.ok(self.step("H1"))
        self.assertTrue(os.path.exists(self.source + "\\Install.cmd:Zone.Identifier"))
        self.assertFalse(os.path.exists(self.home + "\\Install.cmd:Zone.Identifier"))

    def test_another_version_is_not_put_over_the_installed_one_without_a_question(self):
        self.ok(self.step("H1"))
        self.from_newer(README_DOT_md="# New\n")
        self.world.changed.clear()
        self.assertTrue(self.ok(self.step("H1"))["detail"].startswith("already"))
        self.assertEqual([], self.world.changed)
        os.remove(self.home + "\\tools\\install.py")             # but a home that is no program any more is filled
        self.ok(self.step("H1"))
        self.assertEqual(NEWER[0], self.manifest()["commit"])
        self.assertEqual(b"# New\n", self.tree(self.home)["README.md"])

    def test_a_folder_with_other_files_is_refused_before_anything_is_written(self):
        self.write(self.home, {"README.md": "Samantha's own notes"})
        out = self.step("H1")
        self.assertEqual((False, "home.taken", "home.taken"), (out["ok"], out["sentence"], out["fields"]["cause"]))
        self.assertEqual({"README.md": b"Samantha's own notes"}, self.tree(self.home))
        self.assertEqual([], self.world.changed)
        self.assertEqual("README.md", out["fields"]["file"])

    def test_places_the_program_cannot_go(self):
        self.write(self.root + "\\clone", {".git": "gitdir: x"})
        os.makedirs(self.root + "\\Games\\PTU\\" + MAPPINGS)
        for home, sentence in ((self.live + "\\tools", "S11.home"), (self.mappings, "S11.home"),
                               (self.root + "\\Games\\PTU\\" + MAPPINGS + "\\x", "S11.home"), ("SCMOZA", "S11.home"),
                               (self.source, "home.same"), (self.source + "\\in", "home.same"),
                               (self.root + "\\clone", "home.taken")):
            with self.subTest(home[len(self.root):]):
                out = h.copy_program(self.world, dict(self.record, home=home), self.options)
                self.assertEqual((False, sentence), (out["ok"], out["sentence"]))
                self.assertIs(False, out["fields"]["retry"])
        self.assertEqual([], self.world.changed)

    def test_a_home_that_is_a_link_into_the_games_folder(self):
        self.junction(self.root + "\\looks-harmless", self.mappings)
        out = h.copy_program(self.world, dict(self.record, home=self.root + "\\looks-harmless"), self.options)
        self.assertEqual("S11.home", out["sentence"])
        self.assertEqual([], os.listdir(self.mappings))

    def test_a_home_behind_a_link_elsewhere_is_fine(self):
        self.junction(self.home, self.root + "\\other-drive\\programs")
        self.ok(self.step("H1"))
        self.assertEqual(program(OLD), self.tree(self.root + "\\other-drive\\programs"))

    def test_a_link_in_the_home_is_not_followed(self):
        self.ok(self.step("H1"))
        shutil.rmtree(self.home + "\\cards")
        self.write(self.root + "\\elsewhere", {"MOZA_MTQ_ref.png": "\x89PNG", "mine.txt": "Sam's"})
        before = self.tree(self.root + "\\elsewhere")
        self.junction(self.home + "\\cards", self.root + "\\elsewhere")
        self.from_newer(cards__MOZA_MTQ_ref_DOT_png="new", README_DOT_md="# New\n")
        out = self.ok(h.update(self.world, self.record, self.options))
        self.assertEqual(before, self.tree(self.root + "\\elsewhere"))
        self.assertEqual(1, len(out["fields"]["left"]))
        self.assertNotIn("cards/MOZA_MTQ_ref.png", self.manifest()["files"])
        self.remove(keep_data=False)
        self.assertEqual(before, self.tree(self.root + "\\elsewhere"))
        self.assertTrue(os.path.isjunction(self.home + "\\cards"))

    def test_cut_off_after_every_change_in_turn(self):
        """The window is closed after each change of the copy in turn. The next run, from the same copy or from a
        newer one, goes on, and leaves exactly one version."""
        self.ok(self.step("H1"))
        changes = len(self.world.changed)
        newer = self.from_newer(README_DOT_md="# New\n", old_DOT_txt=None)
        sources = ((self.root + "\\Downloads\\one", program(OLD)), (newer, self.tree(newer)))
        self.assertGreater(changes, 30)
        for cut in range(changes):
            for source, want in sources:
                shutil.rmtree(self.home)
                shutil.rmtree(h.setup_folder(self.world))
                self.options["source"] = sources[0][0]
                self.world.cut_after = cut
                with self.assertRaises(CutOff):
                    self.step("H1")
                self.world.cut_after = None
                self.options["source"] = source
                if os.path.isfile(h.manifest_path(self.world)):
                    self.assertFalse(h.update_needed(self.world, self.record, self.options)["fields"]["newer"])
                self.ok(self.step("H1"))
                self.assertEqual(want, self.tree(self.home), cut)
                self.assertEqual({n: h.sha(d) for n, d in want.items()}, self.manifest()["files"])
                self.assertNotIn("pending", self.manifest())

    def test_a_cut_off_copy_can_be_removed(self):
        self.world.cut_after = 20
        with self.assertRaises(CutOff):
            self.step("H1")
        self.world.cut_after = None
        self.assertGreater(len(self.tree(self.home)), 3)
        self.ok(self.remove())
        self.assertFalse(os.path.exists(self.home))
        self.assertFalse(os.path.exists(h.manifest_path(self.world)))

    def test_a_file_that_cannot_be_written(self):
        self.world.refuse = ("README.md",)
        out = self.step("H1")
        self.assertEqual(("S7", self.home + "\\README.md"), (out["sentence"], out["fields"]["file"]))
        self.assertFalse([n for n in self.tree(self.home) if n.endswith(h.TEMP)])
        self.world.refuse = ()
        self.ok(self.step("H1"))
        self.assertEqual(program(OLD), self.tree(self.home))

    def test_a_folder_that_cannot_be_written(self):
        self.world.refuse = (h.TEMP, ".tmp")
        self.assertEqual("S11.home", self.step("H1")["sentence"])

    def test_a_file_taken_away_right_after_it_was_written(self):
        class Antivirus(TempWorld):
            def replace(self, source, target):
                super().replace(source, target)
                if target.endswith("scsdk.py"):
                    os.remove(target)
        self.world = Antivirus(self.root)
        out = self.step("H1")
        self.assertEqual(("S7", self.home + "\\tools\\scsdk.py"), (out["sentence"], out["fields"]["file"]))
        self.assertIn("pending", self.manifest())

    def test_a_full_drive(self):
        class Full(TempWorld):
            def write_bytes(self, path, data, new=False, flush=False):
                if path.endswith("README.md" + h.TEMP):
                    raise OSError(28, "No space left on device", path)
                super().write_bytes(path, data, new, flush)

            def free_bytes(self, path):
                return 0
        self.world = Full(self.root)
        out = self.step("H1")
        self.assertEqual("S4", out["sentence"])
        screens.render("S4", **{name: out["fields"][name] for name in screens.fields_of("S4")})

    def test_started_from_the_home(self):
        self.ok(self.step("H1"))
        self.assertEqual("already", self.ok(self.step("H1", source=self.home))["detail"])
        os.remove(self.home + "\\README.md")
        out = self.step("H1", source=self.home)
        self.assertEqual(("S7", self.home + "\\README.md"), (out["sentence"], out["fields"]["file"]))
        os.remove(h.manifest_path(self.world))
        self.assertEqual("home.same", self.step("H1", source=self.home)["sentence"])

    def test_dry_run(self):
        """One line, and nothing on the disk."""
        before = self.tree(self.root)
        out = h.copy_program(w.DryWorld(self.world), self.record, self.options)
        self.assertEqual((True, "dry run"), (out["ok"], out["detail"]))
        self.assertEqual(before, self.tree(self.root))
        self.assertEqual(["would: put 14 files in %USERPROFILE%\\AppData\\Local\\Programs\\starcitizen-moza-hotas"],
                         self.world.printed)


class Update(RealFiles):
    def setUp(self):
        super().setUp()
        self.ok(self.step("H1"))
        self.write(self.home, {"dashboard/data/config.json": "mine", "guide/data/user/state.json": "mine"})

    def update(self):
        out = h.update(self.world, dict(self.record), self.options)
        self.record.update(out["fields"].get("record", {}))
        return out

    def test_the_cases_of_the_plan(self):
        """README unchanged: replaced. MOZA.xml changed by the person: kept, the new one beside it. old.txt gone from
        the new version: deleted. deep/er/old.txt gone and changed: kept. new.txt new. The data: not touched."""
        self.write(self.home, {"MOZA.xml": "Sam's bindings", "deep/er/old.txt": "Sam's words"})
        self.from_newer(README_DOT_md="# New\n", MOZA_DOT_xml="<ActionMaps new/>", old_DOT_txt=None,
                        deep__er__old_DOT_txt=None, new_DOT_txt="new")
        out = self.ok(self.update())
        self.assertEqual(["MOZA.xml"], out["fields"]["kept"])
        self.assertEqual("You changed MOZA.xml: I kept yours; the new one is MOZA.xml.new",
                         screens.render("again.kept_yours", name=out["fields"]["kept"][0]))
        new = program(NEWER, README_DOT_md="# New\n", old_DOT_txt=None, new_DOT_txt="new",
                      MOZA_DOT_xml="Sam's bindings", deep__er__old_DOT_txt="Sam's words")
        new.update({"MOZA.xml.new": b"<ActionMaps new/>", "dashboard/data/config.json": b"mine",
                    "guide/data/user/state.json": b"mine"})
        self.assertEqual(new, self.tree(self.home))
        manifest = self.manifest()
        self.assertEqual(NEWER, (manifest["commit"], manifest["date"]))
        self.assertNotIn("deep/er/old.txt", manifest["files"])
        self.assertNotIn("old.txt", manifest["files"])
        self.assertEqual(h.sha(b"<ActionMaps new/>"), manifest["files"]["MOZA.xml.new"])

    def test_the_new_form_is_brought_up_to_date_and_goes_when_it_is_taken(self):
        self.write(self.home, {"MOZA.xml": "Sam's bindings"})
        self.from_newer(MOZA_DOT_xml="two")
        self.ok(self.update())
        self.from_newer(NEWEST, MOZA_DOT_xml="three")
        self.assertEqual(["MOZA.xml"], self.ok(self.update())["fields"]["kept"])
        self.assertEqual((b"Sam's bindings", b"three"),
                         tuple(self.tree(self.home)[n] for n in ("MOZA.xml", "MOZA.xml.new")))
        os.replace(self.home + "\\MOZA.xml.new", self.home + "\\MOZA.xml")       # the person takes the new one
        self.assertEqual("already", self.ok(self.step("H1", source=self.home))["detail"])
        later = ("cdefabcd" * 5, "2027-01-05T08:00:00+01:00")
        self.from_newer(later, MOZA_DOT_xml="four")
        self.assertEqual([], self.ok(self.update())["fields"]["kept"])
        self.assertEqual(b"four", self.tree(self.home)["MOZA.xml"])
        self.assertNotIn("MOZA.xml.new", self.tree(self.home))

    def test_a_changed_file_that_is_the_same_in_the_new_version_gets_no_new_one(self):
        """Its hash in the manifest is the new version's: there is nothing new to put beside it."""
        self.write(self.home, {"MOZA.xml": "Sam's bindings", "README.md": "Sam's words"})
        self.from_newer(README_DOT_md="# New\n")
        self.assertEqual(["README.md"], self.ok(self.update())["fields"]["kept"])
        tree = self.tree(self.home)
        self.assertEqual((b"Sam's bindings", b"Sam's words", b"# New\n"),
                         tuple(tree[n] for n in ("MOZA.xml", "README.md", "README.md.new")))
        self.assertNotIn("MOZA.xml.new", tree)
        # A later version without a newer README: the `.new` of the last update stays, and stays Setup's own ...
        self.from_newer(NEWEST, README_DOT_md="# New\n", new_DOT_txt="new")
        self.assertEqual([], self.ok(self.update())["fields"]["kept"])
        self.assertEqual(b"# New\n", self.tree(self.home)["README.md.new"])
        self.assertEqual(h.sha(b"# New\n"), self.manifest()["files"]["README.md.new"])
        # ... and one the person deleted is not made again.
        os.remove(self.home + "\\README.md.new")
        self.from_newer(("cdefabcd" * 5, "2027-01-05T08:00:00+01:00"), README_DOT_md="# New\n")
        self.assertEqual([], self.ok(self.update())["fields"]["kept"])
        self.assertNotIn("README.md.new", self.tree(self.home))
        self.assertEqual(b"Sam's words", self.tree(self.home)["README.md"])

    def test_the_same_version_once_more_writes_no_new_one(self):
        self.write(self.home, {"MOZA.xml": "Sam's bindings"})
        out = self.ok(self.step("H1"))
        self.assertEqual(([], 0), (out["fields"]["kept"], out["fields"]["written"]))
        self.assertNotIn("MOZA.xml.new", self.tree(self.home))

    def test_a_new_file_of_the_persons_own_is_not_replaced(self):
        self.write(self.home, {"MOZA.xml": "Sam's", "MOZA.xml.new": "Sam's too", "notes.txt": "Sam's"})
        self.from_newer(MOZA_DOT_xml="two", notes_DOT_txt="ours")
        out = self.ok(self.update())
        self.assertEqual(["MOZA.xml", "notes.txt"], out["fields"]["kept"])
        tree = self.tree(self.home)
        self.assertEqual((b"Sam's", b"Sam's too", b"Sam's", b"ours"),
                         tuple(tree[n] for n in ("MOZA.xml", "MOZA.xml.new", "notes.txt", "notes.txt.new")))
        self.assertNotIn("MOZA.xml.new", self.manifest()["files"])

    def test_a_file_that_only_changed_the_case_of_its_name(self):
        self.from_newer(README_DOT_md=None, readme_DOT_MD="# New\n")
        self.ok(self.update())
        found = {n.lower(): d for n, d in self.tree(self.home).items()}
        self.assertEqual(b"# New\n", found["readme.md"])

    def test_a_manifest_that_lies(self):
        """A manifest that names the data, a place above the home, or a file with a wrong hash."""
        self.write(self.root, {"outside.txt": "x"})
        self.write(self.home, {"precious.txt": "Sam's"})
        manifest, up = self.manifest(), "/".join([".."] * 6)
        for name in ("dashboard/data/config.json", "guide/data/user/state.json", up + "/outside.txt",
                     "tools/../precious.txt", "C:/Windows/notepad.exe", "\\precious.txt", "/precious.txt"):
            manifest["files"][name] = h.sha(b"x") if "outside" in name else h.sha(b"mine")
        manifest["files"]["precious.txt"] = h.sha(b"not this")
        manifest["files"]["tools/../precious.txt"] = h.sha(b"Sam's")
        self.write(h.setup_folder(self.world), {"manifest.json": json.dumps(manifest)})
        self.from_newer()
        self.ok(self.update())
        tree = self.tree(self.home)
        self.assertEqual((b"mine", b"mine", b"Sam's"),
                         tuple(tree[n] for n in ("dashboard/data/config.json", "guide/data/user/state.json",
                                                 "precious.txt")))
        self.assertTrue(os.path.exists(self.root + "\\outside.txt"))

    def test_older_or_equal_updates_nothing_and_says_so(self):
        again = self.from_newer((OLD[0], OLD[1]))
        self.assertNotEqual(self.home, again)
        for stamp in (OLD, ("ffff" * 10, "2026-12-19T00:00:00+00:00")):
            self.from_newer(stamp, README_DOT_md="# Other\n")
            self.world.changed.clear()
            for out in (h.update_needed(self.world, self.record, self.options), self.update()):
                self.assertEqual((True, False, "again.not_newer"), (out["ok"], out["fields"]["newer"], out["sentence"]))
                screens.render("again.not_newer", **{n: out["fields"][n] for n in ("offered", "installed")})
            self.assertEqual(([], []), (self.world.changed, self.world.ran))

    def test_dates_are_compared_as_moments_and_shown_as_words(self):
        self.from_newer((NEWER[0], "2026-12-20T18:00:01Z"))       # one second after 10:00 AM in California
        out = h.update_needed(self.world, self.record, self.options)
        self.assertTrue(out["fields"]["newer"])
        self.assertIn(", ", out["fields"]["offered"])
        self.assertRegex(out["fields"]["offered"], r"^Dec 20, 2026, \d{1,2}:\d\d [AP]M$")
        self.from_newer(NEWEST)
        self.assertRegex(h.update_needed(self.world, self.record, self.options)["fields"]["offered"],
                         r"^Dec 2[89], 2026$")
        self.from_newer(("$Format:%H", "%cI$"))                    # a copy that does not say its version
        self.assertFalse(h.update_needed(self.world, self.record, self.options)["fields"]["newer"])

    def test_the_services_are_stopped_first_and_named(self):
        self.world.answers["scffb.py"] = w.Ran(0, "scffb: no service is running", "")
        self.from_newer(README_DOT_md="# New\n")
        self.world.changed.clear()
        out = self.ok(self.update())
        self.assertEqual(["dashboard"], out["fields"]["stopped"])
        self.assertEqual([(" ".join([PY, "-X", "utf8", self.home + one, word]), {"SCDASH_LIVE": self.live}, self.home)
                          for word in ("status", "stop") for one in ("\\dashboard\\scdash.py", "\\ffb\\scffb.py")],
                         self.world.ran)

    def test_what_it_stops_and_builds_again_is_written_down_before_the_first_stop(self):
        self.world.answers = {"scffb.py status": w.Ran(0, "scffb: no service is running", "")}
        self.from_newer(scsdk__bridge__Cargo_DOT_toml="new")
        run = self.world.run

        def cut(args, *more, **ways):
            if args[-1] == "stop":
                raise CutOff
            return run(args, *more, **ways)

        self.world.run = cut
        with self.assertRaises(CutOff):
            self.update()
        self.assertEqual({"update": {"stopped": ["dashboard"], "bridge": True}}, self.record["pending"])
        self.world.run, self.world.answers = run, NONE_RUNS
        out = self.ok(self.update())
        self.assertEqual((["dashboard"], True, {}), (out["fields"]["stopped"], out["fields"]["rebuild_bridge"],
                                                     self.record["pending"]))

    def test_a_record_edited_by_hand_starts_nothing_else(self):
        self.record["pending"] = {"update": {"stopped": ["guide", 3, "x.exe"], "bridge": "yes"}}
        self.from_newer()
        self.world.answers = NONE_RUNS
        out = self.ok(self.update())
        self.assertEqual(([], False), (out["fields"]["stopped"], out["fields"]["rebuild_bridge"]))

    def test_a_damaged_file_is_no_change_of_the_persons(self):
        """Empty, or only zeros, as a power cut leaves it: written again, also when it is the same in both versions.
        A file with anything in it stays, and so does an empty one of the person's own."""
        self.write(self.home, {"README.md": "\0" * 12, "MOZA.xml": "", "ffb/scffb.py": "\0x", "new.txt": "",
                               "mine.txt": ""})
        self.from_newer(README_DOT_md="# New\n", new_DOT_txt="new")
        out = self.ok(self.update())
        self.assertEqual(["new.txt"], out["fields"]["kept"])            # it was there before the program had one
        tree = self.tree(self.home)
        for name, data in (("README.md", b"# New\n"), ("MOZA.xml", program(OLD)["MOZA.xml"]), ("ffb/scffb.py", b"\0x"),
                           ("new.txt", b""), ("new.txt.new", b"new"), ("mine.txt", b"")):
            self.assertEqual(data, tree[name], name)

    def test_only_the_installed_parts_are_stopped(self):
        self.record["parts"] = {"ffb": False, "dashboard": False, "guide": True, "bindings": False}
        self.from_newer()
        self.assertEqual([], self.ok(self.update())["fields"]["stopped"])
        self.assertEqual([], self.world.ran)

    def test_a_service_that_does_not_stop(self):
        """Nothing is replaced under a running service, and the one that did stop is still named later."""
        before = self.tree(self.home)
        self.world.answers["scffb.py"] = w.Ran(1, "x\nscffb: the service did not stop in time", "")
        self.from_newer(README_DOT_md="# New\n")
        out = self.update()
        self.assertEqual(("S12", "scffb: the service did not stop in time"), (out["sentence"], out["fields"]["line"]))
        self.assertEqual(before, self.tree(self.home))
        self.assertEqual("already", self.ok(self.step("H1", source=self.home))["detail"])     # not half an update
        self.world.answers = {"scdash.py": w.Ran(0, "Not running. It stays stopped until `start`.", ""),
                              "scffb.py": w.Ran(0, "scffb: stopped", "")}
        self.assertEqual(["dashboard", "ffb"], self.ok(self.update())["fields"]["stopped"])

    def test_the_bridge_is_built_again_only_when_its_source_changed(self):
        self.from_newer(README_DOT_md="# New\n")
        self.assertIs(False, self.ok(self.update())["fields"]["rebuild_bridge"])
        self.from_newer(NEWEST, scsdk__bridge__Cargo_DOT_toml="[package] new\n")
        self.assertIs(True, self.ok(self.update())["fields"]["rebuild_bridge"])
        self.from_newer(("cdefabcd" * 5, "2027-01-05T08:00:00Z"))
        self.record["bridge"] = "declined"
        self.assertIs(False, self.ok(self.update())["fields"]["rebuild_bridge"])

    def test_cut_off_after_every_change_in_turn(self):
        """The update is cut off after each of its changes in turn, the stop of the dashboard among them. The home alone
        cannot finish it and says so; the same copy or a newer one can, and still knows the service it has to start and
        that the bridge changed: also when the update was whole and only the flow had not written it down."""
        self.write(self.home, {"MOZA.xml": "Sam's"})
        saved, setup = self.root + "\\saved", h.setup_folder(self.world)
        shutil.copytree(self.home, saved)
        shutil.copytree(setup, saved + "-setup")
        newer = self.from_newer(README_DOT_md="# New\n", MOZA_DOT_xml="two", old_DOT_txt=None,
                                scsdk__bridge__Cargo_DOT_toml="new")
        newest = self.from_newer(NEWEST, README_DOT_md="# Newest\n", MOZA_DOT_xml="three", more_DOT_txt="1",
                                 scsdk__bridge__Cargo_DOT_toml="new")
        self.options["source"] = newer
        self.world.changed.clear()
        self.world.answers = {"scffb.py": w.Ran(0, "scffb: no service is running", "")}
        self.ok(self.update())
        changes = len(self.world.changed)
        self.assertGreater(changes, 15)
        for cut in range(changes + 1):
            for source in (newer, newest):
                shutil.rmtree(self.home)
                shutil.rmtree(setup)
                shutil.copytree(saved, self.home)
                shutil.copytree(saved + "-setup", setup)
                self.world.answers = {"scffb.py": w.Ran(0, "scffb: no service is running", "")}
                self.world.cut_after, self.options["source"] = cut, newer
                self.record.pop("pending", None)
                if cut < changes:
                    with self.assertRaises(CutOff):
                        self.update()
                else:                                                 # the last change was made; its record was not
                    self.ok(h.update(self.world, dict(self.record), self.options))
                self.world.cut_after = None
                self.world.answers["scdash.py"] = w.Ran(0, "Not running (removed a stale run.json).", "")
                if h.unfinished(h.read_manifest(self.world)):
                    here = dict(self.options, source=self.home)
                    for out in (h.update_needed(self.world, self.record, here),
                                h.copy_program(self.world, self.record, here)):
                        self.assertEqual((False, "again.cut_off"), (out["ok"], out["sentence"]))
                self.options["source"] = source
                out = self.ok(self.update())
                want = self.tree(source)
                want.update({"MOZA.xml": b"Sam's", "MOZA.xml.new": want["MOZA.xml"],
                             "guide/data/user/state.json": b"mine",
                             "dashboard/data/config.json": b"mine"})
                self.assertEqual(want, self.tree(self.home), cut)
                self.assertTrue(out["fields"]["rebuild_bridge"])
                if cut < changes or source == newest:
                    self.assertEqual(["MOZA.xml"], out["fields"]["kept"])
                self.assertNotIn("pending", self.manifest())
                self.assertEqual((["dashboard"], {}), (out["fields"]["stopped"], self.record["pending"]))

    def test_dry_run(self):
        self.from_newer(README_DOT_md="# New\n", old_DOT_txt=None)
        before = self.tree(self.root)
        out = h.update(w.DryWorld(self.world), self.record, self.options)
        self.assertEqual((True, "dry run"), (out["ok"], out["detail"]))
        self.assertEqual((before, {"status"}), (self.tree(self.root), {one[0].split()[-1] for one in self.world.ran}))
        self.assertEqual(4, len(self.world.printed), self.world.printed)
        self.assertTrue(all(one.startswith("would: ") for one in self.world.printed))


class Restore(RealFiles):
    """U2, the first step of *Repair* (section 8.4)."""

    def setUp(self):
        super().setUp()
        self.ok(self.step("H1"))
        self.kept = self.manifest()

    def restore(self, world=None, **changes):
        self.world.changed.clear()
        out = h.restore(world or self.world, dict(self.record), dict(self.options, **changes))
        self.said = " ".join(" ".join(out["fields"].get("left", [])).split())
        return self.ok(out)

    def test_nothing_is_wrong(self):
        for source in (self.source, self.home):
            self.assertEqual(("already", ""), (self.restore(source=source)["detail"], self.said))
            self.assertEqual([], self.world.changed)

    def break_some(self):
        os.remove(self.home + "\\README.md")
        shutil.rmtree(self.home + "\\cards")
        self.write(self.home, {"tools/install.py": "\0" * 40, "ffb/scffb.py": "", "MOZA.xml": "Sam's bindings"})

    def test_a_download_of_the_same_version_puts_the_files_back(self):
        """Gone, empty or only zeros: put back. Changed: named, and left as it is (R16)."""
        self.break_some()
        out = self.restore()
        self.assertEqual({**program(OLD), "MOZA.xml": b"Sam's bindings"}, self.tree(self.home))
        self.assertEqual((None, self.kept), (out["sentence"], self.manifest()))
        self.assertNotIn("skipped", out["fields"])
        for name in ("README.md", "cards\\MOZA_MTQ_ref.png", "tools\\install.py", "ffb\\scffb.py"):
            self.assertIn(name + ": put back.", self.said)
        self.assertIn("MOZA.xml: changed since Setup put it there. I left the changed files as they are.", self.said)
        os.remove(self.home + "\\MOZA.xml")                       # the way back that the last line names
        self.restore()
        self.assertEqual(program(OLD), self.tree(self.home))

    def test_from_the_home_the_files_are_named_and_the_way_is_said(self):
        self.break_some()
        before = self.tree(self.root)
        out = self.restore(source=self.home)
        self.assertEqual((True, "repair.lost"), (out["fields"]["skipped"], out["sentence"]))
        self.assertIn("Download the ZIP again", screens.TEXTS["repair.lost"])
        for name in ("README.md", "cards\\MOZA_MTQ_ref.png", "tools\\install.py", "ffb\\scffb.py"):
            self.assertIn(name + ": missing or damaged.", self.said)
        self.assertEqual((before, []), (self.tree(self.root), self.world.changed))

    def test_from_another_version_only_the_very_same_file_comes_back(self):
        self.break_some()
        out = self.restore(source=self.from_newer(README_DOT_md="# New\n"))
        self.assertEqual("repair.lost", out["sentence"])
        self.assertIn("README.md: missing or damaged.", self.said)
        self.assertNotIn("README.md", self.tree(self.home))
        self.assertEqual(program(OLD)["ffb/scffb.py"], self.tree(self.home)["ffb/scffb.py"])

    def test_many_files_are_counted(self):
        for name in program(OLD):
            os.remove(self.home + "\\" + name.replace("/", "\\"))
        self.restore(source=self.home)
        self.assertIn("6 more files are missing or damaged.", self.said)

    def test_the_new_form_that_the_person_deleted_is_no_fault(self):
        self.write(self.home, {"MOZA.xml": "Sam's bindings"})
        self.from_newer(MOZA_DOT_xml="new")
        self.ok(h.update(self.world, self.record, self.options))
        os.remove(self.home + "\\MOZA.xml.new")
        self.assertIsNone(self.restore()["sentence"])
        self.assertNotIn("MOZA.xml.new", self.tree(self.home))

    def test_a_list_that_is_gone(self):
        """Without the manifest the home alone cannot tell; a whole copy makes the list again when nothing differs, and
        an empty file is somebody's then."""
        os.remove(h.manifest_path(self.world))
        self.assertEqual("repair.lost", self.restore(source=self.home)["sentence"])
        self.restore()
        self.assertEqual(self.kept, self.manifest())
        os.remove(h.manifest_path(self.world))
        self.write(self.home, {"README.md": ""})
        out = h.restore(self.world, dict(self.record), self.options)
        self.assertEqual((False, "home.taken", b""), (out["ok"], out["sentence"], self.tree(self.home)["README.md"]))

    def test_an_update_that_was_cut_off(self):
        h.write_manifest(self.world, h.marked(self.kept, {"README.md": b"x"}))
        self.assertEqual("again.cut_off", self.restore()["sentence"])

    def test_a_file_that_cannot_be_written(self):
        os.remove(self.home + "\\README.md")
        self.world.refuse = ("README.md",)
        out = h.restore(self.world, dict(self.record), self.options)
        self.assertEqual((False, "S7"), (out["ok"], out["sentence"]))

    def test_dry_run_and_clone(self):
        self.break_some()
        before = self.tree(self.root)
        self.restore(world=w.DryWorld(self.world))
        self.assertEqual((before, []), (self.tree(self.root), self.world.changed))
        self.assertIn("would: ", " ".join(self.world.printed))
        self.assertTrue(h.restore(self.world, self.record, dict(self.options, in_place=True))["fields"]["skipped"])

    def test_whether_the_homes_own_setup_can_run(self):
        self.assertTrue(h.whole_setup(self.world, self.record))
        self.write(self.home, {"README.md": "", "tools/install.py": "# Sam's own\n"})     # not Setup's, not damage
        self.assertTrue(h.whole_setup(self.world, self.record))
        self.write(self.home, {"tools/scinstall/VERSION": "\0\0"})
        self.assertFalse(h.whole_setup(self.world, self.record))
        self.ok(h.restore(self.world, dict(self.record), self.options))
        os.remove(self.home + "\\tools\\install.py")
        self.assertFalse(h.whole_setup(self.world, self.record))


class ProfileCopy(RealFiles):
    def setUp(self):
        super().setUp()
        self.ok(self.step("H1"))
        self.world.watch = self.mappings
        self.path = self.mappings + "\\MOZA.xml"

    def test_no_file_there(self):
        self.ok(self.step("M1"))
        self.assertEqual({"MOZA.xml": program(OLD)["MOZA.xml"]}, self.tree(self.mappings))
        self.assertEqual({"path": self.path, "sha256": h.sha(program(OLD)["MOZA.xml"])}, self.record["profile_copy"])
        self.assertEqual(1, self.world.most_profiles)
        self.world.changed.clear()
        self.assertEqual("already", self.ok(self.step("M1"))["detail"])
        self.assertEqual([], self.world.changed)

    def test_our_own_unchanged_copy_is_replaced(self):
        self.ok(self.step("M1"))
        self.write(self.home, {"MOZA.xml": "<ActionMaps new/>"})
        self.ok(self.step("M1"))
        self.assertEqual({"MOZA.xml": b"<ActionMaps new/>"}, self.tree(self.mappings))
        self.assertEqual(h.sha(b"<ActionMaps new/>"), self.record["profile_copy"]["sha256"])
        self.assertEqual(1, self.world.most_profiles)

    def test_one_byte_makes_it_foreign(self):
        ours = program(OLD)["MOZA.xml"]
        self.ok(self.step("M1"))
        for recorded in (True, False):
            for theirs in (ours + b" ", ours[:-1] + b"\r", b""):
                with self.subTest(recorded=recorded, theirs=theirs):
                    self.write(self.mappings, {"MOZA.xml": theirs})
                    if not recorded:
                        self.record["profile_copy"] = None
                    before = dict(self.record)
                    out = self.step("M1")
                    self.assertEqual((True, True, "again.foreign_profile"),
                                     (out["ok"], out["fields"]["skipped"], out["sentence"]))
                    self.assertEqual({"MOZA.xml": theirs}, self.tree(self.mappings))
                    self.assertEqual(before, self.record)
        self.assertEqual(1, self.world.most_profiles)

    def test_the_same_file_put_there_by_the_person_stays_theirs(self):
        self.write(self.mappings, {"MOZA.xml": program(OLD)["MOZA.xml"]})
        self.ok(self.step("M1"))
        self.assertIsNone(self.record["profile_copy"])
        self.ok(self.remove())
        self.assertTrue(os.path.exists(self.path))

    def test_a_copy_that_was_made_and_not_recorded_any_more(self):
        """The run was cut off between the copy and the record of an update: still ours."""
        self.ok(self.step("M1"))
        self.write(self.home, {"MOZA.xml": "two"})
        h.copy_profile(self.world, self.record, self.options)    # its record is lost
        self.ok(self.step("M1"))
        self.write(self.home, {"MOZA.xml": "three"})
        self.assertNotIn("skipped", self.ok(self.step("M1"))["fields"])
        self.assertEqual({"MOZA.xml": b"three"}, self.tree(self.mappings))

    def each_cut(self, step, **changes):
        """The record as each cut of a step leaves it, from the first change to the one after which only the flow's
        own save is missing."""
        before, tree = json.dumps(self.record), self.tree(self.root)
        for cut in range(20):
            for name in set(self.tree(self.root)) - set(tree):
                os.remove(os.path.join(self.root, name))
            self.write(self.root, tree)
            self.record, self.world.cut_after = json.loads(before), cut
            try:
                h.STEPS[step](self.world, json.loads(before), dict(self.options, **changes))
                last = True
            except CutOff:
                last = False
            self.world.cut_after = None
            yield cut
            if last:
                return
        self.fail("the step did not end")

    def test_a_cut_between_the_copy_and_its_record(self):
        """The next run knows the copy, and *Remove* takes it away: a first one, one over an older copy of ours, and
        one in another channel's folder, whose first copy goes too."""
        ptu, others = self.root + "\\Games\\PTU", {"layout_example_exported.xml": b"Samantha's"}
        os.makedirs(ptu + "\\user\\client\\0")
        self.write(self.mappings, others)
        for start, remove in ((one, way) for one in ("first", "over", "channel") for way in (True, False)):
            live = ptu if start == "channel" else self.live
            shutil.rmtree(self.home, ignore_errors=True)
            shutil.rmtree(h.setup_folder(self.world))
            for folder in (self.mappings, ptu + "\\" + MAPPINGS):
                if os.path.exists(folder + "\\MOZA.xml"):
                    os.remove(folder + "\\MOZA.xml")
            self.record.update(profile_copy=None, pending={})
            self.ok(self.step("H1"))
            if start != "first":
                self.ok(self.step("M1"))
                self.write(self.home, {"MOZA.xml": "two"})
            for cut in self.each_cut("M1", live=live):
                with self.subTest(start=start, remove=remove, cut=cut):
                    if remove:
                        self.assertNotIn(MAPPINGS, "".join(self.ok(self.remove())["fields"]["left"]))
                    else:
                        self.assertNotIn("skipped", self.ok(self.step("M1", live=live))["fields"])
                        self.assertEqual(self.tree(self.home)["MOZA.xml"],
                                         self.tree(live + "\\" + MAPPINGS)["MOZA.xml"])
                        self.assertEqual({}, self.record["pending"])
                    left = [n for n in self.tree(self.root + "\\Games") if n.endswith(("MOZA.xml", h.TEMP))]
                    self.assertEqual(0 if remove else 1, len(left), left)
                    self.assertEqual(others, {n: d for n, d in self.tree(self.mappings).items() if n in others})

    def test_a_copy_the_person_makes_after_ours_failed_is_theirs(self):
        self.world.refuse = ("MOZA.xml" + h.TEMP,)
        self.assertEqual("S11.game", self.step("M1")["sentence"])
        self.world.refuse = ()
        self.write(self.mappings, {"MOZA.xml": program(OLD)["MOZA.xml"]})                    # as S11.game says
        self.ok(self.step("M1"))
        self.ok(self.remove())
        self.assertTrue(os.path.exists(self.path))

    def test_theirs_in_the_place_that_was_only_written_down(self):
        """Cut off before the copy; then the person puts their own there: it stays, and nothing false is said of it."""
        self.write(self.mappings, {"MOZA.xml": "Sam's"})
        self.record["pending"] = {"profile_copy": {"path": self.path, "sha256": h.sha(program(OLD)["MOZA.xml"])}}
        self.assertEqual("again.foreign_profile", self.step("M1")["sentence"])
        self.assertEqual([], self.ok(self.remove())["fields"]["left"])
        self.assertEqual({"MOZA.xml": b"Sam's"}, self.tree(self.mappings))

    def test_a_pending_copy_edited_by_hand_deletes_nothing_elsewhere(self):
        self.write(self.root, {"mine/MOZA.xml": "x", "mine/notes.txt": "x"})
        for path in (self.root + "\\mine\\MOZA.xml", self.root + "\\mine\\notes.txt", "MOZA.xml", 3, None):
            self.record["pending"] = {"profile_copy": {"path": path, "sha256": h.sha(b"x")}, "env": 3}
            self.ok(self.remove())
        self.record["pending"] = {"profile_copy": "x"}
        self.ok(self.remove())
        self.assertEqual({"MOZA.xml": b"x", "notes.txt": b"x"}, self.tree(self.root + "\\mine"))

    def test_an_older_copy_the_person_put_in_another_channel_is_theirs(self):
        """It has the very hash that is recorded, but for another folder: not Setup's (R6)."""
        ptu = self.root + "\\Games\\PTU"
        self.ok(self.step("M1"))
        self.write(ptu + "\\" + MAPPINGS, {"MOZA.xml": program(OLD)["MOZA.xml"]})
        self.write(self.home, {"MOZA.xml": "two"})
        self.assertEqual("again.foreign_profile", self.step("M1", live=ptu)["sentence"])
        self.assertEqual({"MOZA.xml": program(OLD)["MOZA.xml"]}, self.tree(ptu + "\\" + MAPPINGS))
        self.assertTrue(os.path.exists(self.path))

    def test_dry_run_before_the_program_is_there(self):
        """The dry copy did not write the program's folder, and a dry update left the old one: what would be copied is
        the source's, unless the person changed theirs."""
        def dry():
            self.world.printed.clear()
            out = self.ok(h.STEPS["M1"](w.DryWorld(self.world), dict(self.record), self.options))
            return out["detail"], [one for one in self.world.printed if "would: write" in one]

        self.write(self.source, {"MOZA.xml": "one and two"})
        self.assertIn("(11 bytes)", dry()[1][0])                     # the home has the older one
        os.remove(self.home + "\\MOZA.xml")
        self.assertIn("(11 bytes)", dry()[1][0])
        self.write(self.home, {"MOZA.xml": "Sam's"})
        self.assertIn("(5 bytes)", dry()[1][0])
        self.assertEqual({}, self.tree(self.live))

    def test_another_copy_in_a_folder_below(self):
        """The game lists profiles from subfolders too: the downloaded copy itself may lie there (R7)."""
        self.write(self.mappings, {"one/two/MOZA.xml": "x", "layout_example_exported.xml": "y"})
        before = self.tree(self.mappings)
        self.assertEqual("again.foreign_profile", self.step("M1")["sentence"])
        self.assertEqual(before, self.tree(self.mappings))
        os.replace(self.mappings + "\\one", self.mappings + "\\.one")            # the game passes these over
        self.assertIsNone(self.ok(self.step("M1"))["sentence"])

    def test_the_game_has_no_folder_yet(self):
        os.rmdir(self.live + "\\user\\client\\0")
        out = self.step("M1")
        self.assertEqual((False, "M1.no_folder"), (out["ok"], out["sentence"]))
        self.assertEqual([], os.listdir(self.live + "\\user\\client"))

    def test_a_folder_that_cannot_be_written(self):
        self.world.refuse = ("MOZA.xml" + h.TEMP,)
        out = self.step("M1")
        self.assertEqual(("S11.game", self.mappings), (out["sentence"], out["fields"]["folder"]))
        self.assertEqual({}, self.tree(self.mappings))

    def test_a_link_named_moza_xml(self):
        self.junction(self.path, self.root + "\\elsewhere")
        self.assertEqual("again.foreign_profile", self.step("M1")["sentence"])

    def test_the_other_channel(self):
        """The person plays another channel now: the copy moves with the choice, unless the old one was changed."""
        ptu = self.root + "\\Games\\PTU"
        for changed in (False, True):
            os.makedirs(ptu + "\\user\\client\\0", exist_ok=True)
            self.ok(self.step("M1", live=self.live))
            if changed:
                self.write(self.mappings, {"MOZA.xml": "Sam's"})
            self.ok(self.step("M1", live=ptu))
            self.assertEqual(changed, os.path.exists(self.path))
            self.assertEqual(ptu + "\\" + MAPPINGS + "\\MOZA.xml", self.record["profile_copy"]["path"])
            shutil.rmtree(ptu)

    def test_no_game(self):
        out = h.copy_profile(self.world, dict(self.record, live=None), dict(self.options, live=None))
        self.assertEqual((True, True, None), (out["ok"], out["fields"]["skipped"], out["sentence"]))

    def test_a_link_with_the_temporary_name_is_not_written_through(self):
        os.makedirs(self.mappings)
        self.write(self.root, {"precious.txt": "Sam's"})
        os.link(self.root + "\\precious.txt", self.path + h.TEMP)
        self.ok(self.step("M1"))
        self.assertEqual(b"Sam's", Path(self.root, "precious.txt").read_bytes())
        self.assertEqual(["MOZA.xml"], os.listdir(self.mappings))


class Shortcuts(RealFiles):
    def setUp(self):
        super().setUp()
        self.menu = h.start_menu_folder(self.world)

    def read(self, path):
        return w._winutil().read_shortcut(path)

    def test_setup_and_the_cards(self):
        self.ok(self.step("H1"))
        self.ok(self.step("Z1"))
        self.ok(self.step("M2"))
        self.assertEqual([self.menu + "\\Setup.lnk", self.menu + "\\Button cards.lnk"], self.record["shortcuts"])
        setup, cards = map(self.read, self.record["shortcuts"])
        self.assertEqual((self.home + "\\Install.cmd", self.home + "\\cards"), (setup["target"], cards["target"]))
        self.assertEqual(self.world.env("USERPROFILE"), setup["workdir"])        # never the home: see `setup_shortcut`
        self.world.changed.clear()
        self.assertEqual("already", self.ok(self.step("Z1"))["detail"])
        self.assertEqual([], self.world.changed)
        self.assertEqual(2, len(self.record["shortcuts"]))

    def test_a_shortcut_is_in_the_record_before_it_is_there(self):
        self.world.cut_after = 1                                    # the folder is made, the shortcut is not
        with self.assertRaises(CutOff):
            self.step("Z1")
        self.assertEqual([h.start_menu_folder(self.world) + "\\Setup.lnk"], self.record["shortcuts"])

    def test_a_shortcut_to_an_earlier_folder_is_written_again(self):
        self.ok(self.step("H1"))
        self.world.make_dir(self.menu)
        self.world.write_shortcut(self.menu + "\\Setup.lnk", self.home + "-2\\Install.cmd")
        self.ok(self.step("Z1"))
        self.assertEqual(self.home + "\\Install.cmd", self.read(self.menu + "\\Setup.lnk")["target"])

    def test_names_place_reads_real_shortcuts(self):
        """The place in the target, the arguments or "Start in", with a space, an `&` and letters of another
        alphabet in it, and never for a folder whose name only begins the same."""
        for name in ("starcitizen-moza-hotas", "SC & MOZA \u00e9", "\u041f\u0440\u0438\u0432\u0435\u0442"):
            place, link = self.root + "\\" + name, self.root + "\\x.lnk"
            self.write(place, {"Install.cmd": "", "a/b.py": ""})
            self.write(place + "-2", {"Install.cmd": ""})
            ways = {"target": (place + "\\Install.cmd",), "folder": (place + "\\a",),
                    "arguments": (os.sys.executable, [place + "\\a\\b.py", "open"]),
                    "start in": (os.sys.executable, ["x" * 70], place)}        # 70 is the letter "F" in the file
            for way, args in ways.items():
                with self.subTest(name=ascii(name), way=way):
                    self.world.write_shortcut(link, *args)
                    self.assertTrue(h.names_place(self.world, link, place))
                    self.assertTrue(h.names_place(self.world, link, place.upper().replace("\\", "/")))
                    self.assertFalse(h.names_place(self.world, link, place + "-2"))
                    self.assertFalse(h.names_place(self.world, link, place[:-1]))
            self.world.write_shortcut(link, place + "-2\\Install.cmd", (), place + "-2")
            self.assertFalse(h.names_place(self.world, link, place))


class Remove(RealFiles):
    def install(self):
        """Everything Setup leaves on a PC, the parts' own files and shortcuts too."""
        for name in ("H1", "Z1", "H2", "M1", "M2"):
            self.ok(self.step(name))
        desktop, menu = self.world.env("USERPROFILE") + "\\Desktop", h.start_menu_folder(self.world)
        self.world.make_dir(desktop)
        for path, script in ((desktop + "\\SC Dashboard.lnk", "dashboard\\scdash.py"),
                             (menu + "\\SC Dashboard.lnk", "dashboard\\scdash.py"),
                             (menu + "\\SC Guide.lnk", "tools\\install.py"),
                             (desktop + "\\SC Guide.lnk", "tools\\install.py"),
                             (menu + "\\Start force feedback.lnk", "ffb\\scffb.py")):
            self.world.write_shortcut(path, os.sys.executable, [self.home + "\\" + script, "open"], self.home)
            self.record["shortcuts"].append(path)
        self.local, self.menu, self.desktop = self.world.env("LOCALAPPDATA"), menu, desktop
        self.write(self.home, {"dashboard/data/log.txt": "12345", "ffb/data/x/y.txt": "123", "guide/data/a": "12",
                               "scsdk/bin/scbridge.exe": "MZ", "tools/__pycache__/install.cpython-315.pyc": "x",
                               "tools/__pycache__/scsdk.cpython-312.pyc": "x"})
        self.write(self.local, {"scdash/browser/Local State": "{}", "scdash/guide/Local State": "{}",
                                "Temp/scsdk-bridge-target/release/x.d": "x", "Temp/other.txt": "x"})
        self.write(self.world.env("USERPROFILE"), {"Desktop/Samantha.lnk": "her own"})

    def test_a_recorded_file_that_is_no_shortcut(self):
        self.write(self.desktop, {"notes.txt": "the program is in " + self.home})
        self.record["shortcuts"].append(self.desktop + "\\notes.txt")
        self.assertEqual(1, len(self.ok(self.remove(keep_data=False))["fields"]["left"]))
        self.assertTrue(os.path.exists(self.desktop + "\\notes.txt"))

    def setUp(self):
        super().setUp()
        self.install()

    def test_everything_and_the_data(self):
        self.assertEqual(12, h.data_size(self.world, self.record, self.options))
        out = self.ok(self.remove(keep_data=False))
        self.assertEqual([], out["fields"]["left"])
        for path in (self.home, self.menu, self.local + "\\scdash", self.local + "\\Temp\\scsdk-bridge-target",
                     h.manifest_path(self.world)):
            self.assertFalse(os.path.exists(path), path)
        self.assertEqual({"Samantha.lnk": b"her own"}, self.tree(self.desktop))
        self.assertEqual({}, self.tree(self.mappings))
        self.assertTrue(os.path.exists(self.local + "\\Temp\\other.txt"))
        self.assertIsNone(self.world.user_env("SCDASH_LIVE"))
        self.assertEqual(([], {}, None), tuple(self.record[k] for k in ("shortcuts", "env", "profile_copy")))
        self.assertEqual(program(OLD).keys(), {n for n in self.tree(self.source)})

    def test_what_a_cut_off_build_left_under_program_data(self):
        data = self.root + "\\ProgramData"
        ours, others = "scsdk-build-0123456789abcdef", ("scsdk-build-0123456789abcdef-kept", "scsdk-build-x")
        self.write(data, {ours + "/target/release/x.d": "x", others[0] + "/a": "1", others[1] + "/a": "1"})
        env = self.world.env
        self.world.env = lambda name: data if name == "ProgramData" else env(name)
        with open(data + "\\" + ours + "\\in-use", "xb"):              # another person's build: it stays, and so be it
            out = self.ok(self.remove())
            self.assertNotIn("scsdk-build", str(out["fields"]["left"]))
            self.assertEqual({ours, *others}, set(os.listdir(data)))
        self.install()
        self.ok(self.remove())
        self.assertEqual(set(others), set(os.listdir(data)))

    def test_everything_but_the_data(self):
        out = self.ok(self.remove())
        self.assertEqual({"dashboard/data/log.txt", "ffb/data/x/y.txt", "guide/data/a", "scsdk/bin/scbridge.exe"},
                         set(self.tree(self.home)))
        self.assertEqual(["%USERPROFILE%\\AppData\\Local\\Programs\\starcitizen-moza-hotas: your settings, "
                          "recordings and the Guide's data."],
                          [one.replace("\n", " ") for one in out["fields"]["left"]])
        self.assertFalse(os.path.exists(h.manifest_path(self.world)))
        self.assertTrue(os.path.exists(self.local + "\\scdash\\browser\\Local State"))
        self.assertFalse(os.path.exists(self.home + "\\cards"))
        self.ok(self.step("H1"))                                  # and it can be set up again over the kept data
        self.ok(self.remove())                                    # twice is fine

    def test_what_the_person_changed_or_added_stays(self):
        self.write(self.home,
                   {"README.md": "Sam's", "cards/my-own.txt": "Sam's", "tools/__pycache__/sam.cpython-315.pyc": "x"})
        self.write(self.mappings, {"MOZA.xml": "Sam's"})
        self.world.write_shortcut(self.menu + "\\SC Guide.lnk", self.root + "\\Downloads\\one\\Install.cmd")
        self.world.registry[(w.USER_ENV_KEY, "SCDASH_LIVE")] = "D:\\Another\\LIVE"
        left = [one.replace("\n", " ") for one in self.ok(self.remove(keep_data=False))["fields"]["left"]]
        self.assertEqual({"README.md", "cards/my-own.txt", "tools/__pycache__/sam.cpython-315.pyc"},
                         set(self.tree(self.home)))
        self.assertEqual({"MOZA.xml": b"Sam's"}, self.tree(self.mappings))
        self.assertEqual(["SC Guide.lnk"], os.listdir(self.menu))
        self.assertEqual("D:\\Another\\LIVE", self.world.user_env("SCDASH_LIVE"))
        self.assertEqual(5, len(left), left)
        for words in ("SC Guide.lnk", "MOZA.xml", "SCDASH_LIVE", "README.md", "other files in it"):
            self.assertEqual(1, sum(words in one for one in left), words)
        self.assertEqual(([], {}, None), tuple(self.record[k] for k in ("shortcuts", "env", "profile_copy")))

    def test_many_changed_files_are_counted(self):
        for name in program(OLD):
            self.write(self.home, {name: "Sam's"})
        left = self.ok(self.remove(keep_data=False))["fields"]["left"]
        self.assertEqual(8 + 1 + 1, len(left))
        self.assertTrue(left[8].startswith("6 more files"))

    def test_a_forged_record_deletes_nothing_elsewhere(self):
        """The record and the manifest name Windows' Notepad, a place above the home and a folder behind a junction.
        `TempWorld` fails the test at the first write outside its folder."""
        self.write(self.root, {"outside.txt": "x", "Desktop.lnk": self.home, "other/MOZA.xml": "<ActionMaps/>\r\n",
                               "elsewhere/file.txt": "x", "elsewhere/data/file.txt": "x",
                               "elsewhere/__pycache__/a.cpython-315.pyc": "x"})
        self.junction(self.home + "\\linked", self.root + "\\elsewhere")
        shutil.rmtree(self.home + "\\ffb\\data")
        self.junction(self.home + "\\ffb\\data", self.root + "\\elsewhere")
        shutil.rmtree(self.home + "\\guide")
        self.junction(self.home + "\\guide", self.root + "\\elsewhere")
        outside = {n: self.tree(self.root + "\\" + n) for n in ("other", "elsewhere", "Downloads")}
        manifest = self.manifest()
        for name in ("../../../../../../outside.txt", "linked/file.txt", "linked/a.py", "C:/Windows/notepad.exe",
                     "guide/data/file.txt"):
            manifest["files"][name] = h.sha(b"x")
        notepad = "C:\\Windows\\notepad.exe"
        manifest["files"]["C:/Windows/notepad.exe"] = h.sha(Path(notepad).read_bytes())
        self.write(h.setup_folder(self.world), {"manifest.json": json.dumps(manifest)})
        for copied in ({"path": "C:/Windows/notepad.exe", "sha256": h.sha(Path(notepad).read_bytes())},
                       {"path": self.root + "\\other\\MOZA.xml", "sha256": h.sha(b"<ActionMaps/>\r\n")}):
            self.record.update(shortcuts=["C:/Windows/notepad.exe", self.root + "\\Desktop.lnk",
                                          self.root + "\\outside.txt",
                                          self.desktop + "\\..\\..\\..\\Desktop.lnk", "Setup.lnk"],
                               profile_copy=copied, env={"SCDASH_LIVE": self.live, "PATH": "C:\\Windows"})
            out = self.ok(self.remove(keep_data=False))
            self.assertIn("C:\\Windows\\notepad.exe: Setup did not put it there.", out["fields"]["left"])
        self.assertTrue(os.path.exists(notepad))
        self.assertTrue(os.path.exists(self.root + "\\Desktop.lnk"))
        self.assertTrue(os.path.exists(self.root + "\\outside.txt"))
        self.assertEqual(outside, {n: self.tree(self.root + "\\" + n) for n in outside})
        self.assertEqual({"linked", "guide"}, set(os.listdir(self.home)))        # the two links, and what they lead to
        self.assertFalse(os.path.lexists(self.home + "\\ffb\\data"))  # the link alone went

    def test_a_recorded_empty_folder_elsewhere_stays(self):
        os.makedirs(self.root + "\\empty")
        manifest = self.manifest()
        manifest["files"]["../../../../../../empty/x.txt"] = h.sha(b"x")
        self.write(h.setup_folder(self.world), {"manifest.json": json.dumps(manifest)})
        self.ok(self.remove(keep_data=False))
        self.assertTrue(os.path.isdir(self.root + "\\empty"))

    def test_a_file_in_use(self):
        """The first try names it, keeps the record of it, the manifest and Setup itself with its shortcut, so that
        the person can end the work from the Start menu; the next one does."""
        self.world.refuse = ("dashboard\\scdash.py", "Setup.lnk")
        out = self.remove(keep_data=False)
        self.assertEqual((False, "remove.busy", self.home + "\\dashboard\\scdash.py"),
                         (out["ok"], out["sentence"], out["fields"]["file"]))
        self.assertEqual([self.menu + "\\Setup.lnk"], self.record["shortcuts"])
        self.assertEqual(["Install.cmd", "dashboard/scdash.py", "tools/install.py", "tools/scinstall/VERSION"],
                         sorted(self.tree(self.home)))
        self.assertTrue(h.whole_setup(self.world, self.record))
        self.world.refuse = ("Setup.lnk",)
        self.assertEqual(self.menu + "\\Setup.lnk", self.remove(keep_data=False)["fields"]["file"])
        self.assertTrue(os.path.exists(self.home + "\\Install.cmd"))
        self.world.refuse = ()
        self.ok(self.remove(keep_data=False))
        self.assertFalse(os.path.exists(self.home))
        self.assertEqual([], self.record["shortcuts"])

    def test_a_damaged_file_goes_too(self):
        """Only zeros, or nothing: what a power cut left of a file of Setup's. Anything else stays the person's."""
        self.write(self.home, {"README.md": "\0\0\0", "ffb/scffb.py": "", "MOZA.xml": "Sam's", "empty.txt": ""})
        self.ok(self.remove(keep_data=False))
        self.assertEqual({"MOZA.xml": b"Sam's", "empty.txt": b""}, self.tree(self.home))

    def test_cut_off_after_every_change_in_turn(self):
        """Another copy of Setup ends the removal from wherever it was cut off. Until the last few files are gone, the
        home's own Setup and its shortcut are whole, so that the Start menu does it as well."""
        self.write(self.home, {"MOZA.xml": "Sam's"})
        saved, record, registry = self.tree(self.root), json.dumps(self.record), dict(self.world.registry)
        links = [path for path in self.record["shortcuts"]]

        def again():
            shutil.rmtree(self.root + "\\Users")
            self.write(self.root, saved)
            self.record, self.world.registry = json.loads(record), dict(registry)

        for keep in (True, False):
            again()
            self.world.changed.clear()
            self.ok(self.remove(keep_data=keep))
            changes, want = len(self.world.changed), self.tree(self.root)
            self.assertEqual([], [path for path in links if os.path.exists(path)])
            for cut in range(changes):
                again()
                self.world.cut_after = cut
                with self.assertRaises(CutOff):
                    self.remove(keep_data=keep)
                self.world.cut_after = None
                link = os.path.exists(self.menu + "\\Setup.lnk")
                self.assertTrue(h.whole_setup(self.world, self.record) or not link, cut)
                self.assertTrue(link or cut >= changes - 14, cut)
                self.ok(self.remove(keep_data=keep))
                self.assertEqual(want, self.tree(self.root), cut)
                self.assertFalse(os.path.exists(h.manifest_path(self.world)))

    def test_a_write_test_that_was_cut_off_goes_too(self):
        """Only the empty file of that name."""
        name = h.write_test.__globals__["WRITE_TEST"]
        self.write(self.home, {name: ""})
        self.write(self.live, {"user/client/0/" + name: "", MAPPINGS.replace("\\", "/") + "/" + name: "Sam's",
                               "user/client/0/another.tmp": ""})
        self.ok(self.remove(keep_data=False))
        self.assertFalse(os.path.exists(self.home))
        self.assertEqual({"user/client/0/another.tmp": b"", MAPPINGS.replace("\\", "/") + "/" + name: b"Sam's"},
                         {n: d for n, d in self.tree(self.live).items() if n.endswith(".tmp")})

    def test_windows_that_another_copy_uses(self):
        for stay, left in ((["dashboard"], ["browser/Local State"]), (["guide", "dashboard"],
                           ["browser/Local State", "guide/Local State"]), ([], None)):
            self.write(self.local, {"scdash/browser/Local State": "{}", "scdash/guide/Local State": "{}"})
            self.options["windows_stay"] = stay
            self.ok(self.remove(keep_data=False))
            self.assertEqual(left or [], sorted(self.tree(self.local + "\\scdash")))
            self.assertEqual(bool(left), os.path.exists(self.local + "\\scdash"))

    def test_a_home_someone_stands_in(self):
        self.world.refuse = ("starcitizen-moza-hotas",)
        out = self.ok(self.remove(keep_data=False))
        self.assertEqual(1, len(out["fields"]["left"]))
        self.assertIn("something still uses it", " ".join(out["fields"]["left"][0].split()))

    def test_one_part(self):
        """*Change*: only what belongs to the part; the program, the variable and the others stay."""
        before = self.tree(self.home)
        for parts, gone in ((["dashboard"], ["dashboard/data/log.txt"]), (["bindings"], []),
                            (["ffb"], ["ffb/data/x/y.txt"])):
            self.ok(self.remove(parts, keep_data=False))
            for name in gone:
                del before[name]
            self.assertEqual(before, self.tree(self.home))
        self.assertEqual({"SC Guide.lnk", "Setup.lnk"}, set(os.listdir(self.menu)))
        self.assertEqual({"SC Guide.lnk", "Samantha.lnk"}, set(os.listdir(self.desktop)))
        self.assertEqual({}, self.tree(self.mappings))
        self.assertIsNone(self.record["profile_copy"])
        self.assertEqual(self.live, self.world.user_env("SCDASH_LIVE"))
        self.assertEqual({"guide/Local State"}, set(self.tree(self.local + "\\scdash")))
        self.assertEqual(3, len(self.record["shortcuts"]))
        self.assertEqual({"SCDASH_LIVE": self.live}, self.record["env"])
        self.ok(self.remove(["guide"], keep_data=True))
        self.assertIn("guide/data/a", self.tree(self.home))
        self.assertIn("tools/install.py", self.tree(self.home))

    def test_the_desktop_alone(self):
        self.ok(self.remove(["desktop"], True))
        self.assertEqual(["Samantha.lnk"], os.listdir(self.desktop))
        self.assertEqual(5, len(os.listdir(self.menu)))
        self.assertEqual(5, len(self.record["shortcuts"]))

    def test_a_desktop_that_windows_moved(self):
        moved = self.root + "\\Users\\example\\OneDrive\\Desktop"
        self.world.registry[(h.SHELL_FOLDERS, "Desktop")] = moved
        self.world.make_dir(moved)
        self.world.write_shortcut(moved + "\\SC Guide.lnk", os.sys.executable, [self.home + "\\tools\\x.py"], self.home)
        self.record["shortcuts"].append(moved + "\\SC Guide.lnk")
        self.ok(self.remove(["desktop"], True))
        self.assertEqual([], os.listdir(moved))

    def test_dry_run(self):
        before, record = self.tree(self.root), dict(self.record)
        out = h.remove(w.DryWorld(self.world), record, self.options, None, False)
        self.assertEqual((True, "dry run"), (out["ok"], out["detail"]))
        self.assertEqual(before, self.tree(self.root))
        self.assertEqual(self.live, self.world.user_env("SCDASH_LIVE"))
        self.assertLess(len(self.world.printed), 20)
        self.assertIn("would: delete the program's 14 files in %USERPROFILE%\\AppData\\Local\\Programs\\"
                      "starcitizen-moza-hotas", self.world.printed)


class InPlace(RealFiles):
    """A Git clone (R19): nothing copied, no manifest, no file of it deleted."""

    def setUp(self):
        super().setUp()
        self.clone = self.root + "\\code\\clone"
        self.write(self.clone, program(("$Format:%H", "%cI$")))
        self.write(self.clone,
                   {".git/HEAD": "ref: x", "dashboard/data/config.json": "mine", "scsdk/bin/scbridge.exe": "MZ"})
        self.options.update(in_place=True, source=self.clone, repo=self.clone)
        self.record.pop("home")

    def test_every_step_and_remove(self):
        before = self.tree(self.clone)
        out = self.ok(self.step("H1"))
        self.assertEqual((True, None), (out["fields"]["skipped"], out["sentence"]))
        for name in ("Z1", "H2", "M1", "M2"):
            self.ok(self.step(name))
        self.assertFalse(h.update_needed(self.world, self.record, self.options)["fields"]["newer"])
        self.assertFalse(self.ok(h.update(self.world, self.record, self.options))["fields"]["newer"])
        self.assertFalse(os.path.exists(h.manifest_path(self.world)))
        self.write(self.world.env("LOCALAPPDATA"), {"scdash/browser/Local State": "{}"})
        # even with a manifest of the clone's own files at hand
        self.write(h.setup_folder(self.world), {"manifest.json": json.dumps(
            {"schema": 1, "commit": "", "date": "", "files": {n: h.sha(d) for n, d in before.items()}})})
        self.assertEqual([], self.ok(self.remove(keep_data=False))["fields"]["left"])
        self.assertEqual(before, self.tree(self.clone))
        self.assertTrue(os.path.exists(self.world.env("LOCALAPPDATA") + "\\scdash\\browser\\Local State"))
        self.assertEqual({}, self.tree(self.mappings))
        self.assertFalse(os.path.exists(h.start_menu_folder(self.world)))
        self.assertIsNone(self.world.user_env("SCDASH_LIVE"))

    def test_the_clone_is_the_games_own_folder(self):
        self.write(self.mappings, self.tree(self.clone))
        self.options.update(source=self.mappings, repo=self.mappings)
        before = self.tree(self.mappings)
        for name in ("H2", "M1"):
            self.assertTrue(self.ok(self.step(name))["detail"].startswith("already"))
        self.assertIsNone(self.world.user_env("SCDASH_LIVE"))
        self.record["profile_copy"] = {"path": self.mappings + "\\MOZA.xml", "sha256": h.sha(before["MOZA.xml"])}
        self.ok(self.remove(keep_data=False))
        self.assertEqual(before, self.tree(self.mappings))

    def test_a_home_that_became_a_clone(self):
        """The run says "copy", but a `.git` lies in the home: no file of it is deleted either."""
        before = self.tree(self.clone)
        self.options.update(in_place=False)
        self.record["home"] = self.clone
        self.write(h.setup_folder(self.world), {"manifest.json": json.dumps(
            {"schema": 1, "commit": "", "date": "", "files": {n: h.sha(d) for n, d in before.items()}})})
        self.ok(self.remove(keep_data=False))
        self.assertEqual(before, self.tree(self.clone))


class Invented(unittest.TestCase):
    """What needs no real file: the variable, the version, the names, the texts."""

    HOME = LOCAL + "\\Programs\\starcitizen-moza-hotas"

    def setUp(self):
        self.record = {"home": self.HOME, "live": LIVE, "env": {}, "shortcuts": [], "parts": {}, "profile_copy": None}
        self.options = dict(OPTIONS, source=SOURCE, repo=self.HOME, live=LIVE)

    def test_the_variable(self):
        world = FakeWorld(stock_pc())
        out = h.tell_where_the_game_is(world, self.record, self.options)
        self.assertEqual({"env": {"SCDASH_LIVE": LIVE}, "pending": {}}, out["fields"]["record"])
        self.assertEqual(LIVE, world.user_env("SCDASH_LIVE"))
        self.record.update(out["fields"]["record"])
        self.assertEqual("already", h.tell_where_the_game_is(world, self.record, self.options)["detail"])
        self.assertEqual([("set_user_env", "SCDASH_LIVE")], world.changed)
        out = h.remove(world, self.record, self.options, None, True)
        self.assertEqual({}, out["fields"]["record"]["env"])
        self.assertIsNone(world.user_env("SCDASH_LIVE"))

    def test_a_variable_that_was_set_and_not_recorded(self):
        """The run was cut off right after it was set, or right before: the next run and *Remove* know it."""
        coming = dict(self.record, pending={"env": {"SCDASH_LIVE": LIVE}})
        world = FakeWorld(stock_pc())
        saved = []
        h.tell_where_the_game_is(world, self.record, dict(self.options, note=lambda known: saved.append(
            (known, world.user_env("SCDASH_LIVE")))))
        self.assertEqual([({"pending": coming["pending"]}, None)], saved)                 # written down before
        out = h.tell_where_the_game_is(world, coming, self.options)
        self.assertEqual({"env": {"SCDASH_LIVE": LIVE}, "pending": {}}, out["fields"]["record"])
        out = h.remove(world, coming, self.options, None, True)
        self.assertIsNone(world.user_env("SCDASH_LIVE"))
        self.assertEqual(({}, {}), (out["fields"]["record"]["env"], out["fields"]["record"]["pending"]))
        theirs = FakeWorld(stock_pc(reg={w.USER_ENV_KEY: {"SCDASH_LIVE": "D:\\Sam"}}))
        h.remove(theirs, coming, self.options, None, True)
        self.assertEqual("D:\\Sam", theirs.user_env("SCDASH_LIVE"))
        out = h.tell_where_the_game_is(FakeWorld(stock_pc(reg={w.USER_ENV_KEY: {"SCDASH_LIVE": LIVE}})), self.record,
                                       self.options)
        self.assertNotIn("record", out["fields"])                                      # nothing pending: the person's

    def test_the_manifest_is_on_the_disk_before_it_takes_the_old_ones_place(self):
        world, seen = FakeWorld(stock_pc()), []
        write, replace = world.write_bytes, world.replace
        world.write_bytes = lambda path, data, **ways: (seen.append(("write", ways["flush"])), write(path, data, **ways))
        world.replace = lambda one, other: (seen.append(("replace", other)), replace(one, other))
        h.write_manifest(world, {"schema": 1, "commit": "", "date": "", "files": {}})
        self.assertEqual([("write", True), ("replace", h.manifest_path(world))], seen)

    def test_a_variable_the_person_changed_or_had_before(self):
        world = FakeWorld(stock_pc(reg={w.USER_ENV_KEY: {"SCDASH_LIVE": LIVE.replace("\\", "/").upper() + "/"}}))
        out = h.tell_where_the_game_is(world, self.record, self.options)
        self.assertEqual("already", out["detail"])                # the person's own words for the same folder
        self.assertNotIn("record", out["fields"])
        for recorded in ({}, {"SCDASH_LIVE": LIVE}):
            out = h.remove(world, dict(self.record, env=recorded), self.options, None, True)
            self.assertIsNotNone(world.user_env("SCDASH_LIVE"))
            self.assertEqual(len(recorded), len(out["fields"]["left"]))
        self.assertNotIn(("remove_user_env", "SCDASH_LIVE"), world.changed)

    def test_no_game_and_a_registry_that_refuses(self):
        world = FakeWorld(stock_pc())
        out = h.tell_where_the_game_is(world, dict(self.record, live=None), dict(self.options, live=None))
        self.assertEqual((True, True, []), (out["ok"], out["fields"]["skipped"], world.changed))

        class Refusing(FakeWorld):
            def set_user_env(self, name, value):
                raise PermissionError(5, "Access is denied")
        out = h.tell_where_the_game_is(Refusing(stock_pc()), self.record, self.options)
        self.assertEqual("S12", out["sentence"])
        screens.render("S12", **{name: out["fields"][name] for name in screens.fields_of("S12")})

    def test_the_version(self):
        path = SOURCE + "\\tools\\scinstall\\VERSION"
        for text, want in (("%s %s\n" % NEWER, NEWER), ("$Format:%H %cI$\n", ("", "")), ("", ("", "")),
                           ("0123abc yesterday", ("", "")), ("%s %s" % NEWEST, NEWEST)):
            self.assertEqual(want, h.version(FakeWorld(stock_pc(files={path: text})), SOURCE), text)
        self.assertEqual(("", ""), h.version(FakeWorld(stock_pc()), SOURCE))

    def test_the_dates(self):
        world = FakeWorld(stock_pc())                             # its clock is in California
        self.assertEqual(["Dec 20, 2026", "Dec 28, 2026"], h.dates_in_words(world, OLD[1], NEWER[1]))
        self.assertEqual(["Dec 28, 2026, 10:00 AM", "Dec 28, 2026, 10:30 AM"],
                         h.dates_in_words(world, NEWER[1], NEWEST[1]))
        self.assertEqual(["Dec 1, 2026, 9:05 PM", "Dec 1, 2026, 12:30 AM"],
                         h.dates_in_words(world, "2026-12-02T05:05:00Z", "2026-12-01T00:30:00-08:00"))
        self.assertEqual(["?", "Dec 28, 2026"], h.dates_in_words(world, "", NEWER[1]))

    def test_names_that_lead_elsewhere(self):
        for name in ("a", "a/b.txt", ".gitattributes", "a b/c&d.txt", "dashboard/database.txt", ".github/x.yml",
                     "\u00e9/x"):
            self.assertEqual(self.HOME + "\\" + name.replace("/", "\\"), h.full_path(self.HOME, name))
        for name in ("", ".", "..", "../a", "a/../b", "a/..", "a//b", "/a", "a/", "\\a", "a\\b", "C:/a", "C:a", "a:b",
                     "a.",
                     "a ", "a/. /b", "a\x00b", "a?", ".git", ".git/HEAD", "Dashboard/Data/x", "scsdk/bin/scbridge.exe",
                     "guide/data", "ffb/data/x"):
            self.assertIsNone(h.full_path(self.HOME, name), name)

    def test_a_manifest_that_cannot_be_used(self):
        good = {"schema": 1, "commit": "a", "date": "b", "files": {"a.txt": h.sha(b"x"), "b.txt": 3, "c.txt": "short"}}
        world = FakeWorld(stock_pc())
        path = h.manifest_path(world)
        for text in ("", "{", "[]", "3", '{"schema": 2, "files": {}}', '{"schema": 1, "files": []}', "[" * 100000):
            self.assertIsNone(h.read_manifest(FakeWorld(stock_pc(files={path: text}))), text[:20])
        read = h.read_manifest(FakeWorld(stock_pc(files={path: json.dumps(good)})))
        self.assertEqual({"a.txt": h.sha(b"x")}, read["files"])
        good["pending"] = {"files": {"a.txt": [h.sha(b"y"), 1], "b.txt": "x"}}
        read = h.read_manifest(FakeWorld(stock_pc(files={path: json.dumps(good)})))
        self.assertEqual({"files": {"a.txt": [h.sha(b"y")]}}, read["pending"])
        self.assertEqual({"a.txt": {h.sha(b"x"), h.sha(b"y")}}, h.ours(read))

    def test_the_places(self):
        world = FakeWorld(stock_pc())
        self.assertEqual(LOCAL + "\\starcitizen-moza-hotas\\setup\\manifest.json", h.manifest_path(world))
        self.assertEqual(PROFILE + "\\AppData\\Roaming\\Microsoft\\Windows\\Start Menu\\Programs\\SC MOZA",
                         h.start_menu_folder(world))
        self.assertEqual({"H1", "H2", "M1", "M2", "Z1"}, set(h.STEPS))

    def test_the_small_steps_in_a_dry_run(self):
        world = FakeWorld(stock_pc())
        for step in ("H2", "M2", "Z1"):
            out = h.STEPS[step](w.DryWorld(world), self.record, self.options)
            self.assertEqual((True, "dry run"), (out["ok"], out["detail"]))
        self.assertEqual([], world.changed)
        self.assertTrue(world.printed)


if __name__ == "__main__":
    unittest.main()
