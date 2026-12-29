"""Tests for tools/scinstall/checks.py, world.py and tools/install.py (plan T1194, stage 2).

    python tools/test_install_checks.py

The checks run on invented PCs (`install_test_support.FakeWorld`): each one with the thing there and not there.
`DryWorld` is shown to change nothing, one call a changing method. `RealWorld` works in a temporary folder and
starts this Python alone; the registry and Windows' broadcast are stand-ins there, so no test touches the user's own.
"""
import contextlib
import importlib.util
import io
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from install_test_support import (CARGO, GB, LAUNCHER_LOG, LIVE, LOCAL, PROBE, PROFILE, PY, SOURCE, USB, VSWHERE, X86,
                                  FakeWorld, launched, overlaid, stock_pc)
from scinstall import checks
from scinstall import world as w
from scinstall.checks import look

HERE = Path(__file__).resolve().parent
CORE = "HKCU\\Software\\Python\\PythonCore\\"
MACHINE = "HKLM\\Software\\Python\\PythonCore\\"
POLICY = "HKLM\\SYSTEM\\CurrentControlSet\\Control\\CI\\Policy"
LINKS = LOCAL + "\\Microsoft\\WinGet\\Links\\protoc.exe"
KIT = X86 + "\\Windows Kits\\10\\Lib\\10.0.26100.0\\um\\x64\\kernel32.lib"
BRIDGE = "python -X utf8 " + SOURCE + "\\tools\\scsdk.py check"
WINGET = LOCAL + "\\Microsoft\\WindowsApps\\winget.exe"
WITH_AB9 = {"reg": {USB + "VID_346E&PID_1000\\1": {}}}       # the stock PC has an AB6 alone: every need is met with both
SHAPE = {"id", "ok", "found", "detail", "sentence", "fields"}


def load_install():
    spec = importlib.util.spec_from_file_location("install_entry", HERE / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pythons(*installed):
    """Changes for `stock_pc`: these Pythons alone, each (registry key, path, version, bits, pythonw?)."""
    reg, files, runs = {CORE + "3.15\\InstallPath": None}, {PY: None}, {}
    for key, path, version, bits, windowed in installed:
        folder = path[:-len("python.exe")]
        reg[key + "\\InstallPath"] = {"": folder}
        files[path] = ""
        if windowed:
            files[folder + "pythonw.exe"] = ""
        runs[path + " " + PROBE] = "%s %d\r\n" % (version, bits)
    return {"reg": reg, "files": files, "runs": runs}


class Case(unittest.TestCase):
    def one(self, need, live=None, for_bridge=False, home=None, **changes):
        world = FakeWorld(stock_pc(**changes))
        found = look(world, SOURCE, home, live, for_bridge)[need]
        self.assertEqual([], world.changed)
        self.assertEqual(SHAPE, set(found))
        self.assertIsInstance(found["fields"], dict)
        return found


class EveryNeed(Case):
    def test_all_there(self):
        world = FakeWorld(stock_pc(**WITH_AB9))
        found = look(world, SOURCE)
        self.assertEqual(list(checks.NEEDED_BY), list(found))
        for need, one in found.items():
            self.assertTrue(one["ok"], one)
            self.assertIsNone(one["sentence"])
            self.assertEqual(SHAPE, set(one))
        self.assertEqual({
            "windows": "Windows 11, build 26300, 64-bit", "powershell": "5.1.26100.10248", "winget": "1.30.320",
            "python": "3.15.3", "zstandard": "built in", "pillow": "13.0.0", "game": "LIVE in " + LIVE,
            "browser": "Microsoft Edge 159.0.4402.78", "disk": "C: 140 GB", "rust": "1.100.1", "protoc": "36.2",
            "cpp": "C++ tools 18.13.12514.329, Windows SDK 10.0.26100.0", "bridge": "built", "ab6": "seen",
            "ab9": "seen", "mtq": "seen", "cockpit": "running", "smart_app_control": "evaluation",
            "game_closed": "closed",
        }, {need: one["found"] for need, one in found.items()})
        self.assertEqual([], world.changed)

    def test_each_one_missing(self):
        """(what is taken away, the sentence): nothing else turns red but what rests on it."""
        gone = {
            "windows": ({"windows": [18363, 64]}, "S1", ()),
            "powershell": ({"runs": {"powershell -NoLogo*": [None, "missing"]}}, None, ()),
            "winget": ({"files": {WINGET: None}}, "W0", ()),
            "python": (pythons(), None, ("pillow", "zstandard", "bridge")),
            "pillow": ({"runs": {"python -m pip show Pillow": [1, "WARNING: Package(s) not found: Pillow"]}}, None, ()),
            "game": ({"files": {LAUNCHER_LOG: None}}, None, ()),
            "browser": ({"files": {X86 + "\\Microsoft\\Edge\\Application\\msedge.exe": None}}, None, ()),
            "disk": ({"free": {"C:": GB - 1}}, "S4", ()),
            "rust": ({"files": {CARGO + "cargo.exe": None}}, None, ()),
            "protoc": ({"files": {LINKS: None}}, None, ()),
            "cpp": ({"files": {VSWHERE: None}}, None, ()),
            "bridge": ({"runs": {BRIDGE: "scsdk: sc-5.0.4 (0123456789ab), 5 files, bridge: not built\n"}}, None, ()),
            "ab6": ({"reg": {USB + "VID_346E&PID_1002\\1": None}}, None, ()),
            "ab9": ({"reg": {USB + "VID_346E&PID_1000\\1": None}}, None, ()),
            "mtq": ({"reg": {USB + "VID_346E&PID_1101\\1": None}}, None, ()),
            "cockpit": ({"processes": ["explorer.exe"]}, None, ()),
            "smart_app_control": ({"reg": {POLICY: {"VerifiedAndReputablePolicyState": 1}}}, "S9", ()),
            "game_closed": ({"processes": ["mozadeviceservice.exe", "StarCitizen.exe"]}, "S6", ()),
        }
        self.assertEqual(set(checks.NEEDED_BY) - {"zstandard"}, set(gone))      # its own test: this Python has it
        for need, (changes, sentence, more) in gone.items():
            with self.subTest(need):
                pc = overlaid(stock_pc(**WITH_AB9), changes)
                if need == "game":
                    pc["files"].pop(LIVE + "\\Data.p4k")
                    pc["files"].pop(LIVE + "\\Game.log")
                world = FakeWorld(pc)
                found = look(world, SOURCE)
                self.assertEqual({need, *more}, {n for n, one in found.items() if not one["ok"]})
                self.assertEqual(sentence, found[need]["sentence"])
                self.assertEqual([], world.changed)
                for line in checks.rows(world, found):
                    self.assertLessEqual(len(line), 78)
                if sentence:                              # the sentence can be filled from the result
                    fields = dict(found[need]["fields"], program="Python", address="python.org/downloads")
                    wanted = checks.screens.fields_of(sentence)
                    checks.screens.render(sentence, **{n: fields[n] for n in wanted})


class Bases(unittest.TestCase):
    """The base force feedback plays on, an AB6 or an AB9 (plan T1220, 5.10): what Windows has listed, the word for it,
    and W2's one line for the devices."""

    AB6, AB9, MTQ = "VID_346E&PID_1002", "VID_346E&PID_1000", "VID_346E&PID_1101"

    def test_every_mix_of_the_three_devices(self):
        ab6, ab9, mtq = self.AB6, self.AB9, self.MTQ
        for there, word, line in (((ab9, mtq), "AB9", "MOZA AB9: seen    MOZA MTQ: seen"),
                                  ((ab9,), "AB9", "MOZA AB9: seen    MOZA MTQ: not seen"),
                                  ((ab6, ab9, mtq), "AB6", "MOZA AB6: seen    MOZA MTQ: seen"),
                                  ((ab6, ab9), "AB6", "MOZA AB6: seen    MOZA MTQ: not seen"),
                                  ((ab6, mtq), "AB6", "MOZA AB6: seen    MOZA MTQ: seen"),
                                  ((ab6,), "AB6", "MOZA AB6: seen    MOZA MTQ: not seen"),
                                  ((mtq,), None, "MOZA AB6: not seen    MOZA MTQ: seen"),
                                  ((), None, "MOZA AB6: not seen    MOZA MTQ: not seen")):
            with self.subTest(there):
                world = FakeWorld(stock_pc(reg={USB + one + "\\1": {} if one in there else None
                                                for one in (ab6, ab9, mtq)}))
                found = look(world, SOURCE)
                self.assertEqual({"ab6": ab6 in there, "ab9": ab9 in there, "mtq": mtq in there},
                                 {need: found[need]["ok"] for need in ("ab6", "ab9", "mtq")})
                self.assertEqual("seen" if ab9 in there else None, found["ab9"]["found"])
                self.assertEqual(word, checks.base_word(found))
                lines = checks.rows(world, found)
                self.assertEqual(["  " + line], [one for one in lines if re.search("AB[69]|MTQ", one)])
                self.assertEqual(len(found) - 2, len(lines))
                self.assertEqual([], world.changed)

    def test_which_parts_need_which_base(self):
        self.assertEqual(((checks.FFB, checks.BINDINGS), (checks.FFB,), (checks.BINDINGS,)),
                         tuple(checks.NEEDED_BY[need] for need in ("ab6", "ab9", "mtq")))


class Python(Case):
    def test_the_stores_python_is_refused_and_never_started(self):
        store = LOCAL + "\\Microsoft\\WindowsApps\\python.exe"
        world = FakeWorld(stock_pc(**pythons((CORE + "3.15", store, "3.15.3", 64, True))))
        found = checks.python(world)
        self.assertFalse(found["ok"])
        self.assertIn("Store", found["detail"])
        self.assertEqual([], world.ran)

    def test_refused(self):
        path = "C:\\Python\\python.exe"
        for version, bits, windowed, why in (("3.11.9", 64, True, "older"), ("3.15.3", 32, True, "32-bit"),
                                             ("3.15.3", 64, False, "pythonw"), ("2.7.18", 64, True, "older")):
            found = self.one("python", **pythons((CORE + "X", path, version, bits, windowed)))
            self.assertFalse(found["ok"], version)
            self.assertIn(why, found["detail"])
        oldest = FakeWorld(stock_pc(**pythons((CORE + "X", path, "3.12.0", 64, True))))
        self.assertTrue(checks.python(oldest)["ok"])

    def test_one_that_does_not_answer_and_one_that_is_gone(self):
        changes = pythons((CORE + "3.14", "C:\\P\\python.exe", "", 64, True))
        changes["runs"]["C:\\P\\python.exe " + PROBE] = [1, "Fatal Python error"]
        self.assertFalse(self.one("python", **changes)["ok"])
        changes = pythons((CORE + "3.14", "C:\\P\\python.exe", "3.14.0", 64, True))
        changes["files"]["C:\\P\\python.exe"] = None
        self.assertFalse(self.one("python", **changes)["ok"])

    def test_the_newest_wins_wherever_it_is_registered(self):
        found = self.one("python", **pythons((CORE + "3.12", "C:\\P312\\python.exe", "3.12.10", 64, True),
                                             (MACHINE + "3.15", "C:\\P315\\python.exe", "3.15.3", 64, True),
                                             (CORE + "3.9", "C:\\P39\\python.exe", "3.9.13", 64, True)))
        self.assertEqual("3.15.3", found["found"])
        self.assertEqual("C:\\P315\\python.exe", found["fields"]["path"])

    def test_zstandard_is_asked_of_an_older_python_only(self):
        old = pythons((CORE + "3.12", "C:\\P312\\python.exe", "3.12.10", 64, True))
        old["runs"]["C:\\P312\\python.exe -m pip show zstandard"] = "Name: zstandard\r\nVersion: 0.25.0\r\n"
        self.assertEqual("0.25.0", self.one("zstandard", **old)["found"])
        old["runs"]["C:\\P312\\python.exe -m pip show zstandard"] = [1, "WARNING: Package(s) not found: zstandard"]
        self.assertFalse(self.one("zstandard", **old)["ok"])
        self.assertEqual("built in", self.one("zstandard")["found"])


class Game(Case):
    PTU, NEW_PTU = "D:\\RSI\\StarCitizen\\PTU", "D:\\Games (x86)\\StarCitizen\\PTU"

    def files(self, *folders, log=None):
        files = {folder + "\\Data.p4k": "" for folder in folders}
        files.update({LIVE + "\\Data.p4k": None, LIVE + "\\Game.log": None} if LIVE not in folders else {})
        files[LAUNCHER_LOG] = log
        return files

    def test_the_log_names_live_and_two_ptu_folders(self):
        """The newest line of each channel counts, and LIVE comes first whichever was started last."""
        log = (launched("LIVE", LIVE, 1) + launched("PTU", self.PTU, 2) + "something else\r\n"
               + launched("PTU", self.NEW_PTU, 3))
        found = self.one("game", files=self.files(LIVE, self.PTU, self.NEW_PTU, log=log))
        self.assertEqual([("LIVE", LIVE), ("PTU", self.NEW_PTU)], found["fields"]["places"])
        self.assertEqual(LIVE, found["fields"]["folder"])

    def test_a_folder_in_the_log_that_is_gone(self):
        log = launched("LIVE", LIVE) + launched("PTU", self.PTU)
        self.assertEqual([("LIVE", LIVE)], self.one("game", files=self.files(LIVE, log=log))["fields"]["places"])

    def test_no_log_at_all(self):
        self.assertEqual([("LIVE", LIVE)], self.one("game", files=self.files(LIVE))["fields"]["places"])
        found = self.one("game", files=self.files())
        self.assertFalse(found["ok"])
        self.assertEqual([], found["fields"]["places"])

    def test_the_variable_the_flag_and_the_own_place(self):
        files = self.files(LIVE, self.PTU, self.NEW_PTU, log=launched("LIVE", LIVE))
        named = {"env": {"SCDASH_LIVE": self.PTU}}
        self.assertEqual(self.PTU, self.one("game", files=files, **named)["fields"]["folder"])
        user = {"reg": {w.USER_ENV_KEY: {"SCDASH_LIVE": self.PTU}}}
        self.assertEqual(self.PTU, self.one("game", files=files, **user)["fields"]["folder"])
        self.assertEqual(self.NEW_PTU, self.one("game", live=self.NEW_PTU + "\\", files=files, **named)["fields"]["folder"])
        gone = {"env": {"SCDASH_LIVE": "E:\\Old"}}
        self.assertEqual(LIVE, self.one("game", files=files, **gone)["fields"]["folder"])
        self.assertFalse(self.one("game", live="E:\\Old", files=files)["ok"])
        world = FakeWorld(stock_pc(files=files))
        self.assertEqual([("PTU", self.PTU)],
                         checks.find_games(world, source=self.PTU + "\\USER\\Client\\0\\Controls\\Mappings"))

    def test_running_and_not_known(self):
        self.assertEqual("running", self.one("game_closed", processes=["starcitizen.exe"])["found"])
        found = self.one("game_closed", processes=None)
        self.assertEqual((False, None), (found["ok"], found["sentence"]))


class BridgeTools(Case):
    def test_protoc_in_links_in_packages_and_on_path(self):
        package = LOCAL + "\\Microsoft\\WinGet\\Packages\\Google.Protobuf_Microsoft.Winget.Source_abc\\bin\\protoc.exe"
        other = "C:\\Tools\\protoc.exe"
        self.assertEqual(LINKS, self.one("protoc", files={package: "", other: ""})["fields"]["path"])
        self.assertEqual(package, self.one("protoc", files={LINKS: None, package: ""})["fields"]["path"])
        path = {"env": {"PATH": ".;C:\\Tools"}}
        self.assertEqual(other, self.one("protoc", files={LINKS: None, other: ""}, **path)["fields"]["path"])

    def test_visual_studio_with_and_without_an_sdk(self):
        self.assertTrue(self.one("cpp")["ok"])
        found = self.one("cpp", files={KIT: None})
        self.assertEqual((False, "C++ tools 18.13.12514.329, Windows SDK none"), (found["ok"], found["found"]))
        found = self.one("cpp", runs={"vswhere *": ""})
        self.assertEqual((False, "C++ tools none, Windows SDK 10.0.26100.0"), (found["ok"], found["found"]))
        newer = KIT.replace("26100", "28000")
        self.assertEqual("10.0.28000.0", self.one("cpp", files={newer: ""})["fields"]["sdk"])

    def test_vswhere_is_asked_for_the_c_tools(self):
        world = FakeWorld(stock_pc())
        checks.cpp(world)
        self.assertEqual([VSWHERE + " -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 "
                          "-property installationVersion"], world.ran)

    def test_rust_old_silent_and_in_cargo_home(self):
        found = self.one("rust", runs={"rustc --version": "rustc 1.87.0 (abc 2025-05-09)\n"})
        self.assertEqual((False, "1.87.0", True), (found["ok"], found["found"], found["fields"]["old"]))
        self.assertTrue(self.one("rust", runs={"rustc --version": "rustc 1.88.0 (abc 2025-06-23)\n"})["ok"])
        found = self.one("rust", runs={"rustc --version": [1, "error: no default toolchain configured"]})
        self.assertEqual((False, None, False), (found["ok"], found["found"], found["fields"]["old"]))
        moved = {"env": {"CARGO_HOME": "D:\\cargo"}, "files": {"D:\\cargo\\bin\\cargo.exe": "", CARGO + "cargo.exe": None,
                                                              "D:\\cargo\\bin\\rustc.exe": ""}}
        self.assertEqual("D:\\cargo\\bin\\cargo.exe", self.one("rust", **moved)["fields"]["path"])

    def test_asking_rust_for_its_version_fetches_none(self):
        world = FakeWorld(stock_pc())
        checks.rust(world)
        self.assertEqual([{"RUSTUP_AUTO_INSTALL": "0"}] * 2, world.ran_env)

    def test_the_bridge(self):
        found = self.one("bridge", runs={BRIDGE: [1, "BUILD-HASH scbridge.exe is another file\n"]})
        self.assertEqual((False, True), (found["ok"], found["fields"]["fault"]))
        found = self.one("bridge", runs={BRIDGE: [1, "HASH-DIFF x\nscsdk: bridge: built\n"]})
        self.assertFalse(found["ok"])

    def test_the_bridge_of_the_home_when_the_program_is_there(self):
        home = LOCAL + "\\Programs\\starcitizen-moza-hotas"
        runs = {"python -X utf8 " + home + "\\tools\\scsdk.py check": "scsdk: x, bridge: not built\n"}
        self.assertFalse(self.one("bridge", files={home + "\\tools\\scsdk.py": ""}, runs=runs)["ok"])
        for git in ({"files": {SOURCE + "\\.git": "gitdir: elsewhere", home + "\\tools\\scsdk.py": ""}},
                    {"files": {SOURCE + "\\.git\\HEAD": "", home + "\\tools\\scsdk.py": ""}}):
            self.assertTrue(self.one("bridge", **git)["ok"])          # a clone is used in place


class Pc(Case):
    def test_windows(self):
        for build, bits, ok, name in ((26300, 64, True, "Windows 11"), (22000, 64, True, "Windows 11"),
                                      (19045, 64, True, "Windows 10"), (19044, 64, False, "Windows 10"),
                                      (19045, 32, False, "Windows 10"), (9600, 64, False, "an older Windows")):
            found = self.one("windows", windows=[build, bits])
            self.assertEqual((ok, name), (found["ok"], found["fields"]["name"]), (build, bits))

    def test_smart_app_control(self):
        for state, ok, words in ((0, True, "off"), (1, False, "on"), (2, True, "evaluation"),
                                 (None, True, "not on this Windows")):
            reg = {POLICY: {"VerifiedAndReputablePolicyState": state} if state is not None else {}}
            found = self.one("smart_app_control", reg=reg)
            self.assertEqual((ok, words), (found["ok"], found["found"]))
            self.assertEqual(None if ok else "S9", found["sentence"])

    def test_disk(self):
        self.assertTrue(self.one("disk", free={"C:": 7 * GB})["ok"])
        found = self.one("disk", for_bridge=True, free={"C:": 7 * GB})
        self.assertEqual((False, "C:", 7, 8, "D:"), (found["ok"],) + tuple(found["fields"][n] for n in (
            "drive", "free", "need", "other")))
        self.assertTrue(self.one("disk", for_bridge=True, free={"C:": 8 * GB})["ok"])
        found = self.one("disk", home="D:\\SC", free={"C:": 100 * GB, "D:": GB // 2})
        self.assertEqual((False, "D:", 1, "E:"), (found["ok"],) + tuple(found["fields"][n] for n in (
            "drive", "need", "other")))
        self.assertTrue(self.one("disk", free={})["ok"])            # not known is not too little

    def test_browser_chrome_and_either_program_files(self):
        gone = {X86 + "\\Microsoft\\Edge\\Application\\msedge.exe": None}
        for folder in ("C:\\Program Files", X86):
            chrome = folder + "\\Google\\Chrome\\Application\\chrome.exe"
            self.assertEqual("Google Chrome", self.one("browser", files={**gone, chrome: ""})["found"])
        edge = "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe"
        self.assertEqual(edge, self.one("browser", files={**gone, edge: ""})["fields"]["path"])

    def test_winget_on_path_first(self):
        found = self.one("winget", env={"PATH": "D:\\Tools"}, files={"D:\\Tools\\winget.exe": ""})
        self.assertEqual("D:\\Tools\\winget.exe", found["fields"]["path"])

    def test_the_write_test(self):
        mappings = LIVE + "\\user\\client\\0\\controls\\mappings"
        world = FakeWorld(stock_pc())
        before = dict(world.files)
        self.assertTrue(checks.mappings_writable(world, LIVE)["ok"])
        self.assertEqual(before, world.files)
        self.assertEqual([("write_bytes", mappings + "\\" + checks.WRITE_TEST),
                          ("remove_file", mappings + "\\" + checks.WRITE_TEST)], world.changed)
        self.assertNotIn(".xml", checks.WRITE_TEST)
        found = checks.mappings_writable(FakeWorld(stock_pc(held=[mappings + "\\" + checks.WRITE_TEST])), LIVE)
        self.assertEqual((False, "S11.game", mappings), (found["ok"], found["sentence"], found["fields"]["folder"]))
        there = FakeWorld(stock_pc(files={mappings + "\\" + checks.WRITE_TEST: "somebody's"}))
        self.assertFalse(checks.mappings_writable(there, LIVE)["ok"])
        self.assertTrue(there.is_file(mappings + "\\" + checks.WRITE_TEST))

    def test_a_write_test_that_was_cut_off(self):
        """The empty file of that name goes, in each folder it may have been made in; no other one does."""
        game = LIVE + "\\user\\client\\0"
        left = [folder + "\\" + checks.WRITE_TEST for folder in (game, game + "\\controls\\mappings")]
        others = {game + "\\controls\\" + checks.WRITE_TEST: "Sam's",
                  game + "\\controls\\mappings\\sc-moza.tmp": ""}
        world = FakeWorld(stock_pc(files={**dict.fromkeys(left, ""), **others}))
        self.assertTrue(checks.mappings_writable(world, LIVE)["ok"])
        self.assertEqual([False, False, True, True], [world.is_file(path) for path in (*left, *others)])
        world = FakeWorld(stock_pc(files={left[1]: ""}, links={left[1]: "C:\\x"}))
        checks.mappings_writable(world, LIVE)
        self.assertNotIn(("remove_file", left[1]), world.changed)

    def test_the_write_test_where_the_folder_is_not_made_yet(self):
        world = FakeWorld(stock_pc(dirs=[LIVE + "\\user\\client\\0"]))
        self.assertEqual(LIVE + "\\user\\client\\0", checks.mappings_writable(world, LIVE)["fields"]["folder"])
        world = FakeWorld(stock_pc(dirs=[]))
        self.assertFalse(checks.mappings_writable(world, LIVE)["ok"])
        self.assertEqual([], world.changed)


class Table(unittest.TestCase):
    def test_the_table_of_a_full_pc(self):
        world = FakeWorld(stock_pc())
        self.assertEqual("""\
  Windows 11, 64-bit                      ok
  Windows PowerShell 5.1.26100.10248      ok
  winget 1.30.320 (installs programs)     ok
  Python 3.15.3                           ok
  zstandard (a Python package)            not needed with this Python
  Pillow 13.0.0 (a Python package)        ok
  Star Citizen: LIVE in C:\\...\\LIVE       ok
  Microsoft Edge                          ok
  Free space on C: 140 GB                 ok
  Rust 1.100.1 (for the bridge)           ok
  Protobuf 36.2 (for the bridge)          ok
  C++ build tools (for the bridge)        ok
  The telemetry bridge                    built
  MOZA AB6: seen    MOZA MTQ: seen
  MOZA Cockpit                            running
  Smart App Control is not on             ok
  Star Citizen is closed                  ok""".split("\n"), checks.rows(world, look(world, SOURCE)))

    def test_the_table_of_an_empty_pc(self):
        """Nothing is there at all: every need has a row, and no check falls over."""
        world = FakeWorld({"windows": [19044, 64], "processes": None, "runs": {"*": [None, "missing"]},
                           "env": {"USERPROFILE": PROFILE}})
        found = look(world, SOURCE)
        lines = checks.rows(world, found)
        self.assertEqual(len(found) - 2, len(lines))
        self.assertIn("  Windows 10, 64-bit                      too old for this", lines)
        self.assertIn("  MOZA AB6: not seen    MOZA MTQ: not seen", lines)
        self.assertEqual({"smart_app_control", "disk"}, {n for n, one in found.items() if one["ok"]})


# -- the world -----------------------------------------------------------------------------------

CHANGING = {                             # one call of each changing method
    "run": (["C:\\x\\winget.exe", "install", "--id", "Rustlang.Rustup"], 10),
    "write_bytes": (PROFILE + "\\a.txt", b"abc"), "replace": (PROFILE + "\\a.txt", PROFILE + "\\b.txt"),
    "remove_file": (PROFILE + "\\a.txt",), "make_dir": (PROFILE + "\\new",), "remove_dir": (PROFILE + "\\new",),
    "set_user_env": ("SCDASH_LIVE", LIVE), "remove_user_env": ("SCDASH_LIVE",),
    "write_shortcut": (PROFILE + "\\Desktop\\Setup.lnk", SOURCE + "\\Install.cmd"),
}
LOOKING = {
    "windows": (), "this_python": (), "env": ("LOCALAPPDATA",), "reg_exists": (USB + "VID_346E&PID_1002",),
    "reg_subkeys": ("HKCU\\Software\\Python\\PythonCore",), "is_file": (PY,), "is_dir": (LIVE,),
    "reg_value": (POLICY, "VerifiedAndReputablePolicyState"), "is_link": (LIVE,), "real_path": (LIVE,),
    "list_dir": (LIVE,), "read_bytes": (LAUNCHER_LOG,), "file_size": (LAUNCHER_LOG,), "free_bytes": (LIVE,),
    "processes": (), "now": (), "monotonic": (), "sleep": (1,), "print_line": ("a",), "read_line": ("b",),
}


class DryRun(unittest.TestCase):
    def test_every_changing_method_is_said_and_not_done(self):
        self.assertEqual(set(w.CHANGES), set(CHANGING))
        world = FakeWorld(stock_pc(runs={"*": ""}))
        before = (dict(world.files), dict(world.dirs), world.env_of_user())
        dry = w.DryWorld(world)
        for name, args in CHANGING.items():
            with self.subTest(name):
                printed = len(world.printed)
                getattr(dry, name)(*args)
                self.assertEqual(printed + 1, len(world.printed))
                self.assertTrue(world.printed[-1].startswith("would: "), world.printed[-1])
                self.assertNotIn(PROFILE, world.printed[-1])
        self.assertEqual(([], []), (world.changed, world.ran))
        self.assertEqual(before, (world.files, world.dirs, world.env_of_user()))
        self.assertIn("would: run C:\\x\\winget.exe install --id Rustlang.Rustup", world.printed)

    def test_every_look_goes_through(self):
        self.assertEqual(set(w.READS), set(LOOKING))
        for name, args in LOOKING.items():
            with self.subTest(name):
                self.assertEqual(getattr(FakeWorld(stock_pc(keys=["x"])), name)(*args),
                                 getattr(w.DryWorld(FakeWorld(stock_pc(keys=["x"]))), name)(*args))
        self.assertTrue(w.DryWorld(FakeWorld(stock_pc())).is_file(PY))

    def test_a_reading_run_goes_through(self):
        world = FakeWorld(stock_pc())
        ran = w.DryWorld(world).run([CARGO + "cargo.exe", "--version"], 10, changes=False)
        self.assertEqual("cargo 1.100.1 (abcdef012 2026-11-20)", ran.out)
        self.assertEqual([], world.changed)

    def test_a_change_with_no_words_is_refused(self):
        class NewWorld(FakeWorld):
            def format_drive(self):
                self.changed.append("format_drive")
        world = NewWorld(stock_pc())
        with self.assertRaises(AttributeError):
            w.DryWorld(world).format_drive()
        with self.assertRaises(w.NotInADryRun):
            w._refused("format_drive")(w.DryWorld(world))
        self.assertEqual([], world.changed)

    def test_every_method_is_marked_or_made_of_marked_ones(self):
        made = {"say", "say_over", "ask", "shown", "profile_folders", "user_env", "which", "system32", "folders_like",
                "is_running"}
        public = {n for n in vars(w.World) if not n.startswith("_")}
        self.assertEqual(public, set(w.READS) | set(w.CHANGES) | made)
        for name in w.READS + w.CHANGES:
            self.assertIn(name, vars(w.RealWorld), name)
            self.assertIn(name, vars(w.DryWorld), name)
        self.assertEqual(set(), made & set(vars(w.DryWorld)))


class Commands(unittest.TestCase):
    def test_a_change_cannot_be_passed_off_as_a_look(self):
        py, tool = PY, SOURCE + "\\tools\\scsdk.py"
        for args in ([WINGET, "install", "--version"], [WINGET, "install"], [CARGO + "cargo.exe", "build"],
                     [py, tool, "build"], [py, "-m", "pip", "install", "zstandard"], [py, "-c", "print()"],
                     [py, SOURCE + "\\ffb\\scffb.py", "stop"], [py, SOURCE + "\\ffb\\scffb.py", "sdk", "fetch"],
                     [py, SOURCE + "\\dashboard\\scdash.py", "start"], [py], [py, "-X", "utf8"],
                     ["C:\\Windows\\System32\\schtasks.exe", "/Run", "/TN", "scffb"],
                     ["C:\\Windows\\System32\\cmd.exe", "/c", "ver"],
                     ["C:\\Windows\\System32\\powershell.exe", "-Command", "Remove-Item x"]):
            self.assertFalse(w.only_reads(args), args)
            for world in (FakeWorld(stock_pc(runs={"*": ""})), w.DryWorld(FakeWorld(stock_pc(runs={"*": ""}))),
                          w.RealWorld()):
                with self.assertRaises(ValueError):
                    world.run(args, 1, changes=False)

    def test_the_looks_of_the_plan(self):
        for args in ([PY, SOURCE + "\\tools\\scsdk.py", "check"], [PY, SOURCE + "\\ffb\\scffb.py", "status", "--json"],
                     [PY, SOURCE + "\\ffb\\scffb.py", "probe"], [PY, SOURCE + "\\dashboard\\scdash.py", "status"],
                     [PY, SOURCE + "\\ffb\\scffb.py", "sdk", "verify"], [PY, SOURCE + "\\tools\\guide.py", "check"],
                     [PY, "-X", "utf8", SOURCE + "\\tools\\validate_actionmaps.py"],
                     [SOURCE + "\\scsdk\\bin\\scbridge.exe", "facts", "--live", LIVE],
                     ["C:\\Windows\\System32\\schtasks.exe", "/Query", "/TN", "scffb"]):
            self.assertTrue(w.only_reads(args), args)

    def test_a_program_is_a_full_path_and_a_command_a_list(self):
        for args in (["winget", "--version"], ["\\winget.exe", "--version"], ["C:winget.exe", "--version"],
                     [".\\winget.exe", "--version"], [], "winget --version"):
            with self.assertRaises(ValueError):
                w.checked_args(args, False)
        world = FakeWorld({"env": {"PATH": ".;;tools;\"C:\\With Blanks\";C:\\x"}, "files": {
            "C:\\With Blanks\\protoc.exe": "", "C:\\x\\protoc.exe": "", ".\\protoc.exe": "", "tools\\protoc.exe": ""}})
        self.assertEqual("C:\\With Blanks\\protoc.exe", world.which("protoc"))
        self.assertIsNone(world.which("cargo"))


class Shown(unittest.TestCase):
    def shown(self, text, **env):
        return FakeWorld({"env": {"USERPROFILE": PROFILE, **env}}).shown(text)

    def test_the_profile_in_every_form(self):
        for text, want in ((PROFILE + "\\x", "%USERPROFILE%\\x"), ("at " + PROFILE, "at %USERPROFILE%"),
                           ("c:/users/EXAMPLE/x", "%USERPROFILE%/x"), (PROFILE + ".", "%USERPROFILE%."),
                           ("\"" + PROFILE.replace("\\", "\\\\") + "\\\\x\"", "\"%USERPROFILE%\\\\x\""),
                           (PROFILE + " and " + PROFILE + "\\y", "%USERPROFILE% and %USERPROFILE%\\y"),
                           (PROFILE + "2\\x", PROFILE + "2\\x"), (PROFILE + ".old\\x", PROFILE + ".old\\x")):
            self.assertEqual(want, self.shown(text))

    def test_the_short_form_in_temp(self):
        temp = "C:\\Users\\EXAMPL~1\\AppData\\Local\\Temp"
        self.assertEqual("%USERPROFILE%\\AppData\\Local\\Temp\\a", self.shown(temp + "\\a", TEMP=temp))

    def test_no_profile_and_a_drive_as_profile(self):
        self.assertEqual("C:\\x", self.shown("C:\\x", USERPROFILE="C:\\"))
        self.assertEqual("C:\\x", self.shown("C:\\x", USERPROFILE=""))

    def test_say_and_ask_go_through_it(self):
        world = FakeWorld(stock_pc(keys=["  y "]))
        world.say("one\n" + PROFILE + "\\x")
        self.assertEqual("y", world.ask(PROFILE + "? [Y/n]"))
        self.assertIsNone(world.ask("more?"))
        self.assertNotIn("example", "\n".join(world.printed))
        self.assertEqual(4, len(world.printed))


@unittest.skipUnless(sys.platform == "win32", "RealWorld is Windows only")
class Real(unittest.TestCase):
    def setUp(self):
        self.world = w.RealWorld()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def run_code(self, code, timeout=30, **more):
        return self.world.run([sys.executable, "-c", code], timeout, **more)

    def test_files(self):
        a, b = os.path.join(self.folder, "a"), os.path.join(self.folder, "new", "b")
        self.world.write_bytes(a, b"1\r\n", new=True)
        with self.assertRaises(FileExistsError):
            self.world.write_bytes(a, b"2", new=True)
        self.assertEqual(b"1\r\n", self.world.read_bytes(a))
        self.world.make_dir(os.path.dirname(b))
        self.world.make_dir(os.path.dirname(b))
        with mock.patch.object(w.os, "fsync", side_effect=os.fsync) as flushed:
            self.world.write_bytes(b, b"old")
            self.assertEqual(0, flushed.call_count)
            self.world.write_bytes(b, b"old", flush=True)
            self.assertEqual(1, flushed.call_count)
        self.world.replace(a, b)
        self.assertEqual((b"1\r\n", False), (self.world.read_bytes(b), self.world.is_file(a)))
        with self.assertRaises(OSError):
            self.world.remove_dir(os.path.dirname(b))
        self.world.remove_file(b)
        self.world.remove_dir(os.path.dirname(b))
        self.assertEqual([], self.world.list_dir(self.folder))
        self.assertEqual([], self.world.list_dir(b))
        self.assertGreater(self.world.free_bytes(os.path.join(self.folder, "not", "there")), 0)
        self.assertIsNone(self.world.free_bytes("\\\\?\\nowhere\\x"))

    def test_a_run(self):
        ran = self.run_code("import sys; print('one'); print('two', file=sys.stderr); sys.exit(3)")
        self.assertEqual((3, {"one", "two"}, ""), (ran.code, set(ran.out.split("\n")), ran.why))
        ran = self.run_code("import os; print(os.environ['PROTOC'], os.environ['PYTHONUTF8'])", env={"PROTOC": "x y"})
        self.assertEqual("x y 1", ran.out)
        self.assertEqual("missing", self.world.run([os.path.join(self.folder, "no.exe")], 5).why)

    def test_a_look_writes_no_bytecode(self):
        with mock.patch.object(w, "only_reads", return_value=True):
            ran = self.run_code("import sys; print(sys.dont_write_bytecode)", changes=False)
        self.assertEqual("True", ran.out)
        self.assertEqual("False", self.run_code("import sys; print(sys.dont_write_bytecode)",
                                                env={"PYTHONDONTWRITEBYTECODE": ""}).out)

    def test_lines_and_ticks_as_they_come(self):
        heard = []
        code = "import time; print('a', flush=True); time.sleep(2.5); print('b')"
        self.assertEqual("a\nb", self.run_code(code, on_line=heard.append).out)
        self.assertEqual(["a", "b"], [line for line in heard if line is not None])
        self.assertIn(None, heard[1:-1])

    def test_the_time_is_up(self):
        """The program and the one it started are both ended, and what it said until then is kept."""
        note = os.path.join(self.folder, "alive")
        child = "import time\nfor n in range(80):\n open(%r, 'w').write(str(n)); time.sleep(0.1)" % note
        code = "import subprocess, sys, time; print('said', flush=True); " \
               "subprocess.Popen([sys.executable, '-c', %r]); time.sleep(20)" % child
        start = time.monotonic()
        ran = self.run_code(code, timeout=2)
        self.assertEqual((None, "said", "timeout"), tuple(ran))
        self.assertLess(time.monotonic() - start, 12)
        time.sleep(0.5)
        before = Path(note).read_text()
        time.sleep(0.5)
        self.assertEqual(before, Path(note).read_text())

    def test_a_service_left_running_does_not_hold_the_run(self):
        """What a `start` command does: its child keeps the output open for longer than the command lives."""
        code = "import subprocess, sys; print('started', flush=True); " \
               "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'])"
        start = time.monotonic()
        self.assertEqual((0, "started", ""), tuple(self.run_code(code)))
        self.assertLess(time.monotonic() - start, 6)

    def test_the_registry_is_read(self):
        self.assertTrue(self.world.reg_exists("HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion"))
        self.assertFalse(self.world.reg_exists("HKLM\\SOFTWARE\\No Such Key Here"))
        self.assertIsNone(self.world.reg_value("HKLM\\SOFTWARE\\No Such Key Here", "x"))
        self.assertEqual([], self.world.reg_subkeys("HKLM\\SOFTWARE\\No Such Key Here"))
        self.assertIn("CurrentVersion", self.world.reg_subkeys("HKLM\\SOFTWARE\\Microsoft\\Windows NT"))
        build = self.world.reg_value("HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion", "CurrentBuildNumber")
        self.assertEqual((int(build), 64), self.world.windows())

    def test_the_users_variable_with_a_stand_in_registry(self):
        """The real registry is not opened, and no message goes to the running programs."""
        reg = mock.MagicMock()
        with mock.patch.object(w, "winreg", reg), mock.patch.object(w, "_tell_windows") as tell:
            self.world.set_user_env("SCDASH_LIVE", LIVE)
            self.assertEqual("Environment", reg.CreateKeyEx.call_args.args[1])
            self.assertEqual(("SCDASH_LIVE", 0, reg.REG_SZ, LIVE), reg.SetValueEx.call_args.args[1:])
            self.world.remove_user_env("SCDASH_LIVE")
            self.assertEqual("SCDASH_LIVE", reg.DeleteValue.call_args.args[1])
            self.assertEqual(2, tell.call_count)
            reg.OpenKeyEx.side_effect = FileNotFoundError
            self.world.remove_user_env("SCDASH_LIVE")
            self.assertEqual(2, tell.call_count)

    def test_a_shortcut(self):
        path = os.path.join(self.folder, "Setup.lnk")
        self.world.write_shortcut(path, sys.executable, ["-c", "a b"], self.folder, "words")
        read = w._winutil().read_shortcut(path)
        self.assertEqual(("-c \"a b\"", "words"), (read["arguments"], read["description"]))

    def test_the_processes(self):
        self.assertIn("explorer.exe", self.world.processes())
        self.assertTrue(self.world.is_running(os.path.basename(sys.executable)))


class Entry(unittest.TestCase):
    def setUp(self):
        self.install = load_install()

    def main(self, *args, world=None):
        world = world or FakeWorld(stock_pc())
        source = mock.patch.object(self.install, "check",
                                   lambda dry, given, real=self.install.check: real(dry, given, SOURCE))
        with source:
            code = self.install.main(list(args), world)
        self.assertEqual([], world.changed)
        return code, world.printed

    def test_check(self):
        for args in (("--check",), ("--dry-run", "--check"), ("--bootstrap", "--check")):
            code, printed = self.main(*args)
            self.assertEqual(0, code)
            self.assertEqual(len(checks.NEEDED_BY) - 1, len(printed))
            self.assertEqual("  Windows 11, 64-bit                      ok", printed[0])
            self.assertTrue(printed[-1].endswith("tried only when you choose part 4"))

    def test_check_is_a_dry_run(self):
        with mock.patch.object(self.install.checks, "look", side_effect=lambda world, *a: world.remove_file("C:\\x")):
            with mock.patch.object(self.install.checks, "rows", return_value=[]):
                code, printed = self.main("--check")
        self.assertEqual("would: delete C:\\x", printed[0])

    def test_check_with_things_missing_is_still_done(self):
        self.assertEqual(0, self.main("--check", world=FakeWorld(stock_pc(processes=["starcitizen.exe"])))[0])

    def test_a_download_that_is_not_whole(self):
        """A module of the steps is missing: one sentence and nothing done. One missing inside a module is a fault."""
        there = self.install.importlib.import_module
        for name in ("home", "prereqs", "parts"):
            for gone, args in (("scinstall." + name, ()), ("scinstall." + name, ("--dry-run", "--home", "D:\\SC"))):
                def load(wanted, gone=gone):
                    if wanted == gone:
                        raise ModuleNotFoundError("No module named '%s'" % gone, name=gone)
                    return there(wanted)

                with self.subTest(gone=gone, args=args), mock.patch.object(self.install.importlib, "import_module", load):
                    world = FakeWorld(stock_pc())
                    code, printed = self.main(*args, world=world)
                    self.assertEqual((2, []), (code, world.changed))
                    self.assertTrue(printed[0].startswith("A file of this program is missing."), printed)
        inside = ModuleNotFoundError("No module named 'json5'", name="json5")
        with mock.patch.object(self.install.importlib, "import_module", side_effect=inside):
            self.assertRaises(ModuleNotFoundError, self.install.modules)

    def test_what_it_does_not_know(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as end:
            self.install.main(["--chek"], FakeWorld(stock_pc()))
        self.assertEqual(2, end.exception.code)

    def test_home_and_live(self):
        world = FakeWorld(stock_pc(files={"D:\\Game\\LIVE\\Game.log": ""}, free={"D:": 5 * GB}))
        _, printed = self.main("--check", "--live", "D:\\Game\\LIVE", "--home", "D:\\SC", world=world)
        self.assertIn("  Free space on D: 5 GB                   ok", printed)
        self.assertIn("  Star Citizen: LIVE in D:\\Game\\LIVE      ok", printed)

    def test_an_older_python_is_told(self):
        with mock.patch.object(self.install.sys, "version_info", (3, 11, 9)):
            code, printed = self.main("--check")
        self.assertEqual(2, code)
        self.assertIn("3.11.9", " ".join(printed))


class Overlay(unittest.TestCase):
    def test_what_a_run_brings(self):
        """The support's own promise to the later stages: an install that brings a program."""
        world = FakeWorld(overlaid(stock_pc(files={LINKS: None}), {"runs": {
            "winget install *": {"then": {"files": {LINKS: ""}}}, "winget --version": (["1", ""], "v2.0")}}))
        self.assertFalse(checks.protoc(world)["ok"])
        world.run([WINGET, "install", "--id", "Google.Protobuf"], 10, attached=True)
        self.assertTrue(checks.protoc(world)["ok"])
        with self.assertRaises(AssertionError):
            world.run(["C:\\x\\unknown.exe"], 1)


if __name__ == "__main__":
    unittest.main()
