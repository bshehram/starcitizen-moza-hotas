"""Tests for tools/scinstall/parts.py: each part's steps, the check afterwards, taking a part away (plan T1194, stage 5 C).

    python tools/test_install_parts.py

Every step runs on an invented PC (`install_test_support.FakeWorld`) that plays the repo's own commands and
`schtasks`: nothing is started, stopped, scheduled, opened or written on this one. What the commands print is written
after their own words, and `TheRealWords` holds the two together: it reads the repo's scripts, never runs them.
"""
import ast
import copy
import importlib.util
import json
import re
import struct
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

from install_test_support import LIVE, LOCAL, PROFILE, PY, SOURCE, USB, FakeWorld, fold, stock_pc
from scinstall import checks, parts, screens
from scinstall import world as w

ROOT = Path(__file__).resolve().parent.parent
HOME = LOCAL + "\\Programs\\starcitizen-moza-hotas"
CLONE = "D:\\Games\\moza clone"
OTHER = "C:\\Users\\example\\Downloads\\an older copy"
PYW = PY.replace("python.exe", "pythonw.exe")
MENU = PROFILE + "\\AppData\\Roaming\\Microsoft\\Windows\\Start Menu\\Programs\\SC MOZA"
DESKTOP = PROFILE + "\\Desktop"
STARTUP = PROFILE + "\\AppData\\Roaming\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\SC Dashboard.lnk"
FFB_LINK = MENU + "\\Start force feedback.lnk"
CONFIG = HOME + "\\dashboard\\data\\config.json"
SAVED = LIVE + "\\user\\client\\0\\Profiles\\default\\actionmaps.xml"
IN_GAME = LIVE + "\\user\\client\\0\\controls\\mappings\\MOZA.xml"
AB6, MTQ = USB + "VID_346E&PID_1002\\1", USB + "VID_346E&PID_1101\\1"
GAME_ON = {"processes": ["explorer.exe", "mozadeviceservice.exe", "starcitizen.exe"]}
PARTS = ("ffb", "dashboard", "guide", "bindings")

# Section 7.3 of the plan, word for word: what each step runs to change something, in order.
FOLDER = "<Start menu folder>"
PLAN = {
    "F1": [],
    "F2": ["python ffb/scffb.py install", "schtasks /Run /TN scffb"],
    "F3": [],
    "D1": [],
    "D2": ["python dashboard/scdash.py install"],
    "D3": ["python dashboard/scdash.py start"],
    "D4": ["python dashboard/scdash.py open", "python dashboard/scdash.py shortcut --folder " + FOLDER,
           "python dashboard/scdash.py shortcut --desktop"],
    "G1": ["python tools/guide.py kb build"],
    "G2": ["python tools/guide.py build"],
    "G3": ["python tools/guide_window.py open", "python tools/guide_window.py shortcut --folder " + FOLDER,
           "python tools/guide_window.py shortcut --desktop"],
}
VERIFY = "python ffb/scffb.py sdk verify"
FFB_STATUS, PROBE = "python ffb/scffb.py status --json", "python ffb/scffb.py probe"
STATUS = "python dashboard/scdash.py status"
TABLES, CHECK = "python tools/guide.py status", "python tools/guide.py check"
VALIDATE = "python tools/validate_actionmaps.py"
QUERY = "schtasks /Query /TN scffb /XML"
FACTS = "scsdk\\bin\\scbridge.exe facts --live <game>"
BRIDGE = "python tools/scsdk.py check"

NO_FFB = "scffb: no service is running\nscffb: the logon task is not registered\n"
NO_TASK = [1, "ERROR: The system cannot find the file specified.\r\n"]
TASK_LINE = 'the logon task "SC Dashboard" (registered; installed Dec 28, 11:00 AM)'
GAME_OFF, BRIDGE_OFF = "idle: the game is not running", "idle (game not running); sdk ?; frames 0; exits 0"
STARTUP_LINE = ("the Startup shortcut %USERPROFILE%\\AppData\\Roaming\\Microsoft\\Windows\\Start Menu\\Programs\\Startup"
                "\\SC Dashboard.lnk (no five-minute relaunch; installed Dec 28, 11:00 AM)")
NO_START = "not installed (`install` registers the logon task)"
ADDRESS = "http://127.0.0.1:47826/"
NO_TABLES = ("Installed build: 5.0.205.51942 (change 1, branch sc-alpha-5.0.0)\nTables (x):\n  ships              missing\n"
             "Store: none yet (x)\nNot built yet. python tools/guide.py kb build\nThen: python tools/guide.py build\n")
CURRENT = "check: app data current, 120 file(s)\n"
NOT_BUILT = [1, "check: there are no game tables yet. python tools/guide.py kb build\n"]
BASE_GOOD = {"mode": "integrated", "work_mode": "force_feedback", "ffb_on": True, "spring": 75.0}
PROFILE_ACCEPTED = "The game holds exactly what MOZA.xml declares.\n"


def cmd(line, repo=HOME):
    """A command of the plan as the list a program is started with."""
    words = [{"@": MENU, "<game>": LIVE}.get(word, word) for word in line.replace(FOLDER, "@").split(" ")]
    if words[0] == "python":
        return [PY, "-X", "utf8", repo + "\\" + words[1].replace("/", "\\")] + words[2:]
    return [("C:\\Windows\\System32\\schtasks.exe" if words[0] == "schtasks" else repo + "\\" + words[0])] + words[1:]


def key(line, repo=HOME):
    """The same as a key of FakeWorld's `runs`."""
    return " ".join(cmd(line, repo))


def lnk(target, arguments, folder, identity=False):
    """What a .lnk holds, as far as anybody here looks: the target in the PC's code page, the folder and the arguments
    in UTF-16 with their length in front, and with a taskbar identity the property set that is named by its GUID."""
    def wide(text):
        return struct.pack("<H", len(text)) + text.encode("utf-16-le")
    mark = uuid.UUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3").bytes_le + wide("SCDash.Example")
    return b"L\0\0\0" + target.encode("cp1252", "replace") + b"\0" + wide(folder) + wide(arguments) + mark * identity


def xml(folder, program=PYW):
    return ('<?xml version="1.0" encoding="UTF-16"?>\r\n<Task>\r\n  <Actions Context="Author">\r\n    <Exec>\r\n'
            "      <Command>%s</Command>\r\n      <Arguments>ffb\\scffb.py run --background</Arguments>\r\n"
            "      <WorkingDirectory>%s</WorkingDirectory>\r\n    </Exec>\r\n  </Actions>\r\n</Task>\r\n"
            % (program, folder))


def ffb_says(state, why="", third=None, **more):
    return json.dumps(dict({"schema": 1, "state": state, "why": why, "sources": {"stream_why": third}, "notes": []},
                           **more), indent=1) + "\n"


def dashboard_says(autostart, running=True, log="idle, at byte 12", telemetry=GAME_OFF, bridge=BRIDGE_OFF):
    if not running:
        return "Not running (data C:\\x).\n  Taskbar   no shortcut\n  Autostart %s\n" % autostart
    return ("Running: pid 4321, %s, up 5 s (serve mode)\n  Game      not running\n"
            "  Log       C:\\Games\\StarCitizen\\LIVE\\Game.log (%s)\n  Session   None, 0 events, last at -\n"
            "  Telemetry %s\n  Source    sdk (CIG's bridge feeds the page)\n"
            "  Bridge    %s\n  Taskbar   no shortcut\n  Autostart %s\n" % (ADDRESS, log, telemetry, bridge, autostart))


def tables(*states):
    """`guide.py status` for tables in these states."""
    rows = "".join("  table%-13d %s\n" % (n, "missing" if s == "missing" else "5.0.205.51942 2026-12-28  " + s)
                   for n, s in enumerate(states))
    stale = ", ".join("table%d" % n for n, s in enumerate(states) if s != "current") or "nothing"
    return ("Installed build: 5.0.205.51942 (change 1, branch sc-alpha-5.0.0)\nTables (x):\n" + rows +
            "Store: none yet (x)\nStale: %s\n" % stale)


def base_says(**info):
    return json.dumps({"game_running": False, "sdk": {"info": dict({"model": "AB6"}, **info)}, "knob": 1}, indent=2) + "\n"


def facts(found, **more):
    return json.dumps({"t": "facts", "profile": "found", "modified_unix_ms": 1,
                       "passphrase": dict({"found": found, "source": "profile", "length": 21}, **more)}) + "\n"


class Pc(FakeWorld):
    """A FakeWorld with shortcuts as they are, files that cannot be read (`unreadable`), and every command kept
    as it was given: `calls` [(the list, its timeout, its other arguments)]."""

    def __init__(self, script):
        super().__init__(script)
        self.calls, self.links = [], []

    def run(self, args, timeout, **ways):
        self.calls.append((list(args), timeout, ways))
        return super().run(args, timeout, **ways)

    def made(self):
        return [args for args, _, ways in self.calls if ways.get("changes", True)]

    def looked(self):
        return [args for args, _, ways in self.calls if not ways.get("changes", True)]

    def forget(self):
        self.calls, self.links, self.changed, self.printed = [], [], [], []

    def lay(self, **changes):
        """Lay a script over this PC, as time does."""
        self._keep()
        self._take(changes)

    def read_bytes(self, path):
        if fold(path) in {fold(p) for p in self.script.get("unreadable", ())}:
            raise PermissionError(13, "Permission denied", path)
        return super().read_bytes(path)

    def write_shortcut(self, path, target, arguments=(), folder=None, description="", icon=None):
        super().write_shortcut(path, target, arguments, folder, description, icon)
        self.links.append((path, target, tuple(arguments), folder, description))
        self.files[fold(path)] = (path, lnk(target, w.command_words(arguments), folder or ""))


def windows_runs(script, name, own, repo):
    """What a window's `open` and `shortcut` give, with the window open: the two files, with an identity."""
    path = repo + "\\" + script.replace("/", "\\")
    made = lnk(PYW, '"%s" open' % path, repo, True)
    menu, own, desktop = MENU + "\\" + name, repo + "\\" + own + "\\" + name, DESKTOP + "\\" + name
    return {key("python %s open" % script, repo): "Opened.\n",
            key("python %s shortcut --folder %s" % (script, FOLDER), repo):
                {"out": "Wrote %s\nTaskbar identity: SCDash.Example\n" % menu, "then": {"files": {menu: made}}},
            key("python %s shortcut --desktop" % script, repo):
                {"out": "Wrote %s\nWrote %s\nTaskbar identity: SCDash.Example\n" % (own, desktop),
                 "then": {"files": {own: made, desktop: made}}}}


def fresh(repo=HOME, **changes):
    """The PC right after the copy and the bridge: no part is set up yet, neither MOZA device is there, the game is
    closed. Every command works."""
    def now(line, answer):
        return {"runs": {key(line, repo): answer}}

    files = {repo + "\\" + name: "" for name in (
        "ffb\\scffb.py", "ffb\\sdk\\MOZA_SDK.dll", "dashboard\\scdash.py", "tools\\guide.py", "tools\\guide_window.py",
        "tools\\validate_actionmaps.py", "tools\\scsdk.py", "scsdk\\bin\\scbridge.exe")}
    files[repo + "\\MOZA.xml"] = files[IN_GAME] = "<ActionMaps/>"
    runs = {
        key(VERIFY, repo): "ok  MOZA_SDK.dll  12345 bytes  sha256 00ff\n",
        key(FFB_STATUS, repo): NO_FFB, key(QUERY): NO_TASK,
        key(PLAN["F2"][0], repo): {"out": 'scffb: registered the logon task "scffb".\n', "then": now(QUERY, xml(repo))},
        key(PLAN["F2"][1]): {"out": "SUCCESS\r\n", "then": now(FFB_STATUS, ffb_says("idle"))},
        key("python ffb/scffb.py stop", repo): {"out": "scffb: stopped\n", "then": now(FFB_STATUS, NO_FFB)},
        key("python ffb/scffb.py uninstall", repo): {"out": "scffb: removed\n", "then": now(QUERY, NO_TASK)},
        key(PROBE, repo): base_says(**BASE_GOOD),
        key(STATUS, repo): dashboard_says(NO_START, running=False),
        key(PLAN["D2"][0], repo): {"out": 'Registered the logon task "SC Dashboard".\n',
                                   "then": now(STATUS, dashboard_says(TASK_LINE, running=False))},
        key(PLAN["D3"][0], repo): {"out": "Started.\n", "then": now(STATUS, dashboard_says(TASK_LINE))},
        key("python dashboard/scdash.py stop", repo): "Stopped.\n",
        key("python dashboard/scdash.py uninstall", repo): {
            "out": 'Removed the logon task "SC Dashboard".\n',
            "then": now(STATUS, dashboard_says(NO_START, running=False))},
        key(TABLES, repo): NO_TABLES, key(CHECK, repo): NOT_BUILT,
        key(PLAN["G1"][0], repo): {"out": "kb build: 40 tables\n", "then": now(TABLES, tables("current", "current"))},
        key(PLAN["G2"][0], repo): {"out": "build: 120 files\n" + CURRENT, "then": now(CHECK, CURRENT)},
        key(VALIDATE, repo): PROFILE_ACCEPTED,
        key(FACTS, repo): facts(True),
        key(BRIDGE, repo): "scsdk: sc-5.0.4 (0123456789ab), 5 files, bridge: built\n",
        **windows_runs("dashboard/scdash.py", "SC Dashboard.lnk", "dashboard", repo),
        **windows_runs("tools/guide_window.py", "SC Guide.lnk", "guide\\data", repo),
    }
    script = stock_pc(files=files, runs=runs)
    pc = Pc(dict(script, reg={k: v for k, v in script["reg"].items() if k not in (AB6, MTQ)}))
    if changes:
        pc.lay(**changes)
    return pc


def options(**changes):
    made = {"source": SOURCE, "repo": HOME, "python": PY, "live": LIVE, "in_place": False, "protoc": None,
            "parts": dict.fromkeys(PARTS, True), "autostart": {"ffb": True, "dashboard": True}, "desktop": True}
    made.update(changes)
    return made


def only(*chosen):
    return {part: part in chosen for part in PARTS}


def one_line(text):
    return " ".join(text.split())


def sentence(result):
    """The words the flow shows for a failure, made of nothing but the result."""
    text_id = "S6" if result["fields"]["cause"] == "game_running" else result["fields"]["cause"]
    assert result["sentence"] == text_id, result
    return one_line(screens.render(text_id, **{name: result["fields"][name] for name in screens.fields_of(text_id)}))


class Case(unittest.TestCase):
    maxDiff = None

    def step(self, name, pc, record=None, **given):
        """Run a step. It leaves its record and its options as they were, and what it says fits its outcome."""
        record = {"shortcuts": []} if record is None else record
        given = options(**dict({"autostart": {}} if name == "F3" else {}, **given))
        before = copy.deepcopy((record, given))
        result = parts.STEPS[name](pc, record, given)
        self.assertEqual((record, given), before)
        self.assertEqual(result["id"], name)
        self.assertEqual(set(result), {"id", "ok", "found", "detail", "sentence", "fields"})
        if not result["ok"]:
            said = sentence(result)
            self.assertTrue(said.endswith((".", ".)")), said)
            self.assertNotIn(PROFILE.lower(), said.lower())
        return result

    def undo(self, part, pc, record=None, **given):
        record = {"steps_done": ["H1", "F1", "F2", "D1", "D2", "D3", "D4", "G1", "M1", "Z1"]} if record is None else record
        before = copy.deepcopy(record)
        result = parts.undo(pc, record, options(**given), part)
        self.assertEqual(record, before)
        self.assertIsInstance(result["fields"]["left"], list)
        if not result["ok"]:
            sentence(result)
        return result

    def rows(self, pc, **given):
        """`checks` as {id: result}; it changes nothing and every row can be printed."""
        given = options(**given)
        before = copy.deepcopy(given)
        found = parts.checks(pc, {"shortcuts": []}, given)
        self.assertEqual((given, pc.changed, pc.made()), (before, [], []))
        for one in found:
            fields = one["fields"]
            for text in (fields["label"], fields["says"]):
                self.assertTrue(text and text == one_line(text), one)
        self.assertEqual(len({one["id"] for one in found}), len(found))
        return {one["id"]: one for one in found}

    def commands(self, step):
        return [cmd(line) for line in PLAN[step]]


class EveryStep(Case):
    def test_the_modules_steps_are_the_plans(self):
        self.assertEqual(list(parts.STEPS), list(PLAN))

    def test_fresh_each_step_runs_the_plans_commands(self):
        for step in PLAN:
            for repo, in_place in ((HOME, False), (CLONE, True)):
                with self.subTest(step=step, repo=repo):
                    pc = fresh(repo)
                    result = self.step(step, pc, repo=repo, in_place=in_place)
                    self.assertTrue(result["ok"], result)
                    self.assertNotIn("skipped", result["fields"])
                    self.assertNotEqual(result["detail"], "dry run")
                    self.assertEqual(pc.made(), [cmd(line, repo) for line in PLAN[step]])

    def test_each_command_has_the_games_folder_the_copys_folder_and_a_timeout(self):
        """R13, and "with SCDASH_LIVE in the environment of every command"."""
        for step in PLAN:
            pc = fresh()
            self.step(step, pc)
            for args, timeout, ways in pc.calls:
                with self.subTest(args=args):
                    self.assertEqual(ways["env"], {"SCDASH_LIVE": LIVE})
                    self.assertEqual(ways["cwd"], HOME)
                    self.assertTrue(60 <= timeout <= 3600, timeout)
        pc = fresh()
        self.step("G1", pc)
        self.assertEqual(pc.calls[-1][1], 3600)         # it takes minutes here, on a slow disk many more

    def test_no_game_folder_no_variable(self):
        pc = fresh()
        self.step("D3", pc, live=None)
        self.assertEqual(pc.ran_env, [{}] * len(pc.ran))

    def test_a_dry_run_says_the_same_commands_and_changes_nothing(self):
        for step in PLAN:
            with self.subTest(step=step):
                pc = fresh()
                result = self.step(step, w.DryWorld(pc))
                self.assertTrue(result["ok"])
                self.assertEqual((pc.changed, pc.made(), pc.elapsed), ([], [], 0))
                self.assertNotIn("record", result["fields"])
                said = [line for line in pc.printed if line.startswith("would: run ")]
                self.assertEqual(said, ["would: run " + pc.shown(w.command_words(args)) for args in self.commands(step)])
                self.assertEqual(*(result["found"], "verified") if step == "F1" else (result["detail"], "dry run"))
        self.assertTrue(parts.is_dry(type("Log", (), {"__init__": lambda self, world: setattr(self, "world", world)})(
            w.DryWorld(fresh()))))

    def test_a_dry_run_before_the_copy_is_made(self):
        pc = Pc(stock_pc(runs={key(QUERY): NO_TASK}))
        for step in PLAN:
            with self.subTest(step=step):
                self.assertTrue(self.step(step, w.DryWorld(pc))["ok"])
        self.assertEqual((pc.changed, pc.made(), pc.looked()), ([], [], [cmd(QUERY)]))       # whose the task is

    def test_done_already_nothing_is_run_again(self):
        """R14; the shortcuts are named again, so that a record that was lost has them (R17)."""
        for step in PLAN:
            with self.subTest(step=step):
                pc = fresh()
                first = self.step(step, pc)
                pc.forget()
                again = self.step(step, pc)
                self.assertTrue(again["ok"])
                self.assertEqual(*(again["found"], "verified") if step == "F1" else (again["detail"], "already"))
                self.assertEqual((pc.made(), pc.changed), ([], []))
                self.assertEqual(*[sorted(one["fields"].get("record", {}).get("shortcuts", [])) for one in (first, again)])
                self.assertIsNot(again["fields"].get("window"), False)

    def test_the_whole_way_there_and_back(self):
        pc, record = fresh(), {"shortcuts": [], "steps_done": []}
        for step in PLAN:
            result = self.step(step, pc, record, autostart={"ffb": True, "dashboard": True})
            self.assertTrue(result["ok"], result)
            record.update(result["fields"].get("record", {}))
            record["steps_done"].append(step)
        self.assertEqual(record["shortcuts"], [
            MENU + "\\SC Dashboard.lnk", HOME + "\\dashboard\\SC Dashboard.lnk", DESKTOP + "\\SC Dashboard.lnk",
            MENU + "\\SC Guide.lnk", HOME + "\\guide\\data\\SC Guide.lnk", DESKTOP + "\\SC Guide.lnk"])
        pc.lay(files={SAVED: "<ActionMaps/>"})
        pc.forget()
        self.assertEqual([one["id"] for one in self.rows(pc).values() if not one["ok"]], [])
        for part in PARTS:
            result = self.undo(part, pc, record)
            self.assertTrue(result["ok"])
            record.update(result["fields"]["record"])
        self.assertEqual(record["steps_done"], [])
        self.assertEqual(self.step("F2", pc)["detail"], "set up")         # all of it is gone: both are set up anew
        self.assertEqual(self.step("D2", pc)["detail"], TASK_LINE)

    FAILURES = (
        ([1, "Something.\n  It did not go well (12).\n\n"], "S12", "It did not go well (12)"),
        ([7, ""], "S12", "it ended with 7 and gave no reason"),
        ([None, "missing"], "S12", "Windows did not start python.exe"),
        ([None, "timeout"], "S12", "it took longer than %d minutes"),
        ({"code": None, "why": "failed", "out": "[WinError 8] Not enough memory"}, "S12", "Windows did not start python.exe"),
        ([None, "denied"], "S7", "blocked %USERPROFILE%\\AppData\\Local\\Programs\\Python\\Python315\\python.exe"),
        ({"code": None, "why": "failed", "out": "[WinError 225] The file contains a virus"}, "S7",
         "blocked %USERPROFILE%\\AppData\\Local\\Programs\\Python\\Python315\\python.exe"))

    def test_each_command_of_each_step_failing_in_each_way_ends_in_one_sentence(self):
        for step in PLAN:
            for line in PLAN[step] or [VERIFY] * (step == "F1"):
                for answer, text_id, words in self.FAILURES:
                    with self.subTest(line=line, answer=answer):
                        pc = fresh(runs={key(line): answer})
                        result = self.step(step, pc)
                        self.assertFalse(result["ok"])
                        self.assertEqual(result["sentence"], text_id)
                        if line.startswith("schtasks"):
                            words = words.replace("%USERPROFILE%\\AppData\\Local\\Programs\\Python\\Python315\\python.exe",
                                                  "C:\\Windows\\System32\\schtasks.exe").replace("python", "schtasks")
                        minutes = {"G1": 60, "G2": 30}.get(step, 3)
                        self.assertIn(words % minutes if "%d" in words else words, sentence(result))
                        if text_id == "S12":
                            title = re.sub(r" \(.*\)$", "", screens.TEXTS["step." + step])
                            self.assertTrue(sentence(result).startswith(title + " did not work: "), sentence(result))
                        self.assertTrue(result["detail"])

    def test_a_look_that_fails_in_any_way_is_no_crash(self):
        """What a look cannot tell is set up again; it never stops the step with an error of Python's."""
        looks = {"F2": (FFB_STATUS, QUERY), "D2": (STATUS,), "D3": (STATUS,), "G1": (TABLES,), "G2": (CHECK,)}
        for step, lines in looks.items():
            for line in lines:
                for answer, _, _ in self.FAILURES:
                    with self.subTest(line=line, answer=answer):
                        pc = fresh(runs={key(line): answer})
                        self.step(step, pc)
                        self.assertIn(cmd(PLAN[step][0]), pc.made())


class ForceFeedback(Case):
    def test_f1_the_file_is_the_pinned_one(self):
        pc = fresh()
        result = self.step("F1", pc)
        self.assertEqual((result["ok"], pc.changed), (True, []))
        self.assertEqual(pc.looked(), [cmd(VERIFY)])

    def test_f1_another_file(self):
        pc = fresh(runs={key(VERIFY): [4, "sdk verify: MOZA_SDK.dll is not the pinned file\n"]})
        self.assertEqual(sentence(self.step("F1", pc)),
                         "Checking MOZA's own SDK file did not work: sdk verify: MOZA_SDK.dll is not the pinned file. "
                         "The whole output is in the log.")

    def test_f1_the_antivirus_took_the_file(self):
        for name in ("\\ffb\\sdk\\MOZA_SDK.dll", "\\ffb\\scffb.py"):
            pc = fresh(files={HOME + name: None})
            result = self.step("F1", pc)
            self.assertEqual((result["sentence"], pc.ran), ("S7", []))
            self.assertIn("blocked %USERPROFILE%\\AppData\\Local\\Programs\\starcitizen-moza-hotas" + name + ".",
                          sentence(result))

    def ready(self, query=xml(HOME), said=ffb_says("waiting", "cockpit")):
        return fresh(runs={key(QUERY): query, key(FFB_STATUS): said})

    def test_f2_already(self):
        for folder, program in ((HOME, PYW), (HOME.upper() + "\\", PYW.upper())):
            pc = self.ready(xml(folder, program))
            self.assertEqual(self.step("F2", pc)["detail"], "already")
            self.assertEqual(pc.changed, [])

    def test_f2_is_set_up_again_when_anything_of_it_is_not_right(self):
        for why, pc in (("another copy's task", self.ready(xml(OTHER))),
                        ("a longer folder", self.ready(xml(HOME + "-old"))),
                        ("another Python", self.ready(xml(HOME, PYW.replace("Python315", "Python312")))),
                        ("a task that shows a window", self.ready(xml(HOME, PY))),
                        ("no task", self.ready(NO_TASK)), ("a task with no program", self.ready("<Task></Task>")),
                        ("no service", self.ready(said=NO_FFB)),
                        ("no answer to read", self.ready(said=[1, "scffb: the status file is not readable\n"])),
                        ("an answer with no state", self.ready(said='{"schema": 1, "state": null}\n'))):
            with self.subTest(why):
                self.assertEqual(self.step("F2", pc)["detail"], "set up")
                self.assertEqual(pc.made(), self.commands("F2"))

    def test_f2_another_copys_task_is_left_as_it_is(self):
        """Its command would write over it: the task's name is the same for every copy (review T1206, F2)."""
        for name in ("an older copy", "Zoë's copy"):                 # the second does not arrive whole: nobody can look
            theirs = "C:\\Users\\example\\Downloads\\" + name
            for world, state in ((lambda pc: pc, NO_FFB), (lambda pc: pc, ffb_says("idle")), (w.DryWorld, NO_FFB)):
                pc = fresh(files={theirs + "\\ffb\\scffb.py": ""} if name.isascii() else {}, runs={
                    key(QUERY): xml(theirs.replace("ë", "\ufffd")), key(FFB_STATUS): state})
                with self.subTest(name, world=world, state=state[:20]):
                    result = self.step("F2", world(pc))
                    self.assertEqual((pc.made(), pc.changed, pc.printed), ([], [], []))
                    self.assertEqual((result["ok"], result["fields"]["skipped"], result["fields"]["cause"]), (True, True, "F2.other"))
                    self.assertEqual(result["fields"]["folder"], pc.shown(theirs.replace("ë", "\ufffd")))
                    self.assertEqual(result["fields"]["why"], "another copy of this program starts it")
                    self.assertIn("scffb.py uninstall", screens.render("F2.other", folder=result["fields"]["folder"]))

    def test_f2_a_task_of_another_program_is_left_as_it_is(self):
        for folder in (HOME, ""):
            theirs = xml(folder, "C:\\Tools\\other.exe").replace("ffb\\scffb.py run --background", "/quiet")
            pc = self.ready(theirs)
            result = self.step("F2", pc)
            self.assertEqual((pc.made(), result["fields"]["cause"], result["fields"]["program"]), ([], "F2.foreign", "C:\\Tools\\other.exe"))
            self.assertTrue(result["fields"]["skipped"])

    def test_f2_this_copy_by_another_name_is_no_other_copy(self):
        pc = self.ready(xml("C:\\Users\\EXAMPL~1\\copy"))
        pc.lay(files={"C:\\Users\\EXAMPL~1\\copy\\ffb\\scffb.py": ""})
        with mock.patch.object(pc, "real_path", lambda path: path.replace("C:\\Users\\EXAMPL~1\\copy", HOME)):
            self.assertEqual(self.step("F2", pc)["detail"], "set up")

    def test_f2_a_japanese_name(self):
        """In the code page of a Japanese PC half a letter may be a backslash or another plain letter."""
        home = "D:\\表 ソフト ア\\moza"
        printed = home.encode("cp932").decode("utf-8", "replace")
        self.assertEqual((printed.count("\\"), printed.count("A")), (4, 1))
        pc = fresh(home, runs={key(QUERY): xml(printed), key(FFB_STATUS, home): ffb_says("idle")})
        said = parts.as_printed
        with mock.patch.object(parts, "as_printed", lambda path: said(path, "cp932")):
            self.assertEqual(self.step("F2", pc, repo=home)["detail"], "already")
            self.assertFalse(parts.same_path(printed, home + " 2"))
        self.assertEqual(said("D:\\moza", "no such codec"), "D:\\moza")

    def test_f2_names_that_schtasks_cannot_print(self):
        """It prints in the console's old code page, where a letter may be another one, or a question mark."""
        for name, printed in (("Zoë", "Zo?"), ("Zoë", "Zo\u2030"), ("Zoë", "Zoë"), ("R&D", "R&amp;D")):
            home = "C:\\Users\\%s\\starcitizen-moza-hotas" % name
            pc = fresh(home, runs={key(QUERY): xml("C:\\Users\\%s\\starcitizen-moza-hotas" % printed),
                                   key(FFB_STATUS, home): ffb_says("idle")})
            with self.subTest(printed):
                self.assertEqual(self.step("F2", pc, repo=home)["detail"], "already")
        for one, other in (("C:\\Users\\Sam", "C:\\Users\\Samantha"), ("C:\\Users\\Zoë", "C:\\Users\\Zo"),
                           ("C:\\Users\\Zoë\\a", "C:\\Users\\Zoë\\b"), ("C:\\Users\\Sam", "")):
            self.assertFalse(parts.same_path(one, other) or parts.same_path(other, one), (one, other))

    def test_f2_waits_for_the_first_answer(self):
        pc = fresh()
        pc.script["runs"][key(PLAN["F2"][1])]["then"]["runs"][key(FFB_STATUS)] = (NO_FFB,) * 20 + (ffb_says("idle"),)
        self.assertEqual(self.step("F2", pc)["found"], "idle")
        self.assertEqual(pc.elapsed, 20)

    def test_f2_no_answer(self):
        pc = fresh()
        pc.script["runs"][key(PLAN["F2"][1])]["then"] = {}
        result = self.step("F2", pc)
        self.assertEqual(sentence(result), "Setting force feedback to start at sign-in did not work: it was started, but it "
                                           "does not answer yet. The whole output is in the log.")
        self.assertEqual(pc.elapsed, 30)

    def test_f2_and_f3_are_each_others_other_way(self):
        for step, autostart in (("F2", {}), ("F2", {"ffb": False, "dashboard": True}), ("F3", {"ffb": True})):
            pc = fresh()
            result = self.step(step, pc, autostart=autostart)
            self.assertEqual((result["ok"], result["fields"], result["detail"]), (True, {"skipped": True}, "not chosen"))
            self.assertEqual((pc.ran, pc.changed), ([], []))

    def test_f3_makes_the_shortcut_and_starts_nothing(self):
        pc = fresh()
        result = self.step("F3", pc, {"shortcuts": ["C:\\x\\Setup.lnk"]})
        self.assertEqual(pc.links, [(FFB_LINK, PYW, ("ffb\\scffb.py", "run", "--background"), HOME,
                                     "Starts force feedback for Star Citizen")])
        self.assertEqual((pc.ran, result["found"]), ([], FFB_LINK))
        self.assertEqual(result["fields"], {"record": {"shortcuts": ["C:\\x\\Setup.lnk", FFB_LINK]}})

    def test_f3_a_shortcut_of_another_copy_or_another_python_is_written_over(self):
        for target, folder in ((PYW, OTHER), (PYW.replace("Python315", "Python312"), HOME), (PYW, HOME[:-1])):
            pc = fresh(files={FFB_LINK: lnk(target, "ffb\\scffb.py run --background", folder)})
            self.assertEqual(self.step("F3", pc)["detail"], "written")
            self.assertEqual(len(pc.links), 1)

    def test_f3_it_cannot_be_written(self):
        for held in (FFB_LINK, MENU):
            result = self.step("F3", fresh(held=[held]))
            self.assertIn("Making the shortcut that starts force feedback did not work: %USERPROFILE%\\AppData\\Roaming"
                          "\\Microsoft\\Windows\\Start Menu\\Programs\\SC MOZA\\Start force feedback.lnk could not be "
                          "written.", sentence(result))
            self.assertNotIn("record", result["fields"])

    def test_f3_it_is_gone_right_away(self):
        pc = fresh()
        pc.write_shortcut = lambda *args, **more: None
        self.assertIn("could not be written", sentence(self.step("F3", pc)))


class JoystickCheck(Case):
    OWN = (b'{"theme": "dark"}', b"", b"not a config", b'{"joysticks": {}}', b'{"joysticks": {"expected": "none"}}', b"[1]")

    def load(self, data):
        """The dashboard's own reading of the file: (the joysticks it expects, its notes)."""
        sys.path.insert(0, str(ROOT / "dashboard"))
        try:
            from scdash import config
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "config.json").write_bytes(data)
            settings, notes = config.load_settings(folder)
        return settings["joysticks"]["expected"], notes

    def test_neither_device_or_one_writes_the_file(self):
        for seen in ({}, {AB6: {}}, {MTQ: {}}):
            pc = fresh(reg=seen)
            result = self.step("D1", pc)
            self.assertEqual((result["ok"], result["detail"], result["fields"]),
                             (True, "written", {"off": True, "yours": False}))
            self.assertEqual(json.loads(pc.read_bytes(CONFIG)), {"joysticks": {"expected": []}})
            self.assertEqual(self.load(pc.read_bytes(CONFIG)), ([], []))
            self.assertEqual(self.load(b"{}")[1], [])
            self.assertNotEqual(self.load(b"{}")[0], [])

    def test_both_devices_leave_the_check_on(self):
        pc = fresh(reg={AB6: {}, MTQ: {}})
        result = self.step("D1", pc)
        self.assertEqual((result["ok"], result["detail"]), (True, "both MOZA devices were seen on this PC"))
        self.assertEqual(result["fields"], {"skipped": True, "off": False, "yours": False})       # nothing was turned off
        self.assertEqual(pc.changed, [])

    def test_a_file_that_is_there_is_never_touched(self):
        """R8."""
        listed = b'\xef\xbb\xbf{"joysticks": {"expected": [{"name": "Example Stick"}]}}'
        for both in ({}, {AB6: {}, MTQ: {}}):
            for data in self.OWN + (listed, parts.NO_JOYSTICKS):
                with self.subTest(data=data, both=bool(both)):
                    pc = fresh(files={CONFIG: data}, reg=both)
                    result = self.step("D1", pc)
                    self.assertEqual((result["ok"], result["detail"]), (True, "already"))
                    self.assertEqual((pc.read_bytes(CONFIG), pc.changed), (data, []))
                    self.assertEqual(result["fields"], {"off": data == parts.NO_JOYSTICKS,
                                                        "yours": not both and data in self.OWN})

    def test_a_file_that_cannot_be_read_is_left_alone(self):
        pc = fresh(files={CONFIG: '{"theme": "dark"}'}, unreadable=[CONFIG])
        result = self.step("D1", pc)
        self.assertEqual((result["ok"], result["fields"]), (True, {"off": False, "yours": True}))
        self.assertEqual(pc.changed, [])

    def test_one_that_comes_at_that_moment_is_left_alone(self):
        pc = fresh()
        pc.make_dir = lambda path: pc.files.update({fold(CONFIG): (CONFIG, b"theirs")})
        self.assertFalse(self.step("D1", pc)["ok"])
        self.assertEqual(pc.read_bytes(CONFIG), b"theirs")

    def test_it_cannot_be_written(self):
        for held in (CONFIG, HOME + "\\dashboard\\data"):
            self.assertIn("Turning off the dashboard's joystick check did not work: %USERPROFILE%\\AppData\\Local\\Programs"
                          "\\starcitizen-moza-hotas\\dashboard\\data\\config.json could not be written.",
                          sentence(self.step("D1", fresh(held=[held]))))


class Dashboard(Case):
    def test_d2_the_startup_shortcut_where_windows_refuses_the_task(self):
        pc = fresh()
        pc.script["runs"][key(PLAN["D2"][0])] = {
            "out": "The scheduler refused the logon task (schtasks exit 1: x).\nWrote a shortcut in your Startup folder "
                   "instead: x\n",
            "then": {"runs": {key(STATUS): dashboard_says(STARTUP_LINE, running=False)}}}
        for _ in range(2):                               # the second time it asks for the task again: it is the better way
            result = self.step("D2", pc)
            self.assertEqual((result["ok"], result["found"], result["detail"]), (True, "startup", STARTUP_LINE))
        self.assertEqual(pc.made(), self.commands("D2") * 2)

    def test_d2_a_start_with_a_fault_is_set_up_again(self):
        gone = TASK_LINE + ": data/task.json names the task, but the scheduler does not have it: `install` registers it again"
        old = TASK_LINE + ": the task points at a Python that is no longer there (C:\\old\\pythonw.exe): `install` repairs it"
        unasked = 'the logon task "SC Dashboard" (the scheduler could not be asked: x; installed Dec 28, 11:00 AM)'
        for line in (gone, old, unasked, NO_START, STARTUP_LINE + ": the Startup shortcut is gone: `install` writes it again"):
            with self.subTest(line):
                pc = fresh(runs={key(STATUS): dashboard_says(line)})
                self.assertEqual(self.step("D2", pc)["found"], "task")
                self.assertEqual(pc.made(), self.commands("D2"))
                pc.script["runs"][key(STATUS)] = dashboard_says(line)
                pc.script["runs"][key(PLAN["D2"][0])] = "Registered.\n"
                self.assertIn("did not work: " + line, sentence(self.step("D2", pc)))

    def test_d2_another_copys_task_is_left_as_it_is(self):
        line = ('A task named "SC Dashboard" is already registered, and it runs the dashboard of another copy of this repo '
                "(C:\\x). It is left as it is, and nothing was changed: run `uninstall` in that copy.")
        pc = fresh(runs={key(PLAN["D2"][0]): [1, line + "\n"]})
        self.assertEqual(sentence(self.step("D2", pc)), "Setting SC Dashboard to start at sign-in did not work: " + line +
                         " The whole output is in the log.")

    def test_d2_not_chosen(self):
        pc = fresh()
        self.assertEqual(self.step("D2", pc, autostart={"ffb": True})["fields"], {"skipped": True})
        self.assertEqual(pc.ran, [])

    def test_d3_running_and_started(self):
        pc = fresh(runs={key(STATUS): dashboard_says(NO_START)})
        result = self.step("D3", pc)
        self.assertEqual((result["found"], result["detail"], pc.made()), (ADDRESS, "already", []))
        result = self.step("D3", fresh())
        self.assertEqual((result["found"], result["detail"]), (ADDRESS, "started"))

    def test_d3_the_port_is_taken(self):
        said = ('Not started: port 47826 is taken by another program, not this dashboard (it answered). Set "port" in x to '
                "another number.")
        result = self.step("D3", fresh(runs={key(PLAN["D3"][0]): [3, said + "\n"]}))
        self.assertEqual(sentence(result), "Starting SC Dashboard did not work: %s The whole output is in the log." % said)

    def test_d3_it_never_answers(self):
        hung = "Running but not answering: pid 5, port 47826 (data x). It is this dashboard's own process.\n"
        for said in (hung, dashboard_says(NO_START, running=False), [1, ""]):
            pc = fresh(runs={key(STATUS): said, key(PLAN["D3"][0]): "Started.\n"})
            self.assertIn("it was started, but it does not answer yet", sentence(self.step("D3", pc)))
            self.assertEqual(pc.made(), self.commands("D3"))


class Windows(Case):
    """D4 and G3, which are the same but for the script, the name and the part's own folder."""
    KINDS = (("D4", "SC Dashboard.lnk", HOME + "\\dashboard"), ("G3", "SC Guide.lnk", HOME + "\\guide\\data"))

    def each(self):
        for step, name, own in self.KINDS:
            opened, to_menu, to_desktop = PLAN[step]
            with self.subTest(step=step):
                yield step, [opened, to_menu, to_desktop], [MENU + "\\" + name, own + "\\" + name, DESKTOP + "\\" + name]

    def unmarked(self, step, lines, links, **more):
        """A PC whose window is not there: the shortcuts come without an identity, exit 3."""
        script = {"D4": "\\dashboard\\scdash.py", "G3": "\\tools\\guide_window.py"}[step]
        bare = lnk(PYW, '"%s" open' % (HOME + script), HOME)
        menu, own, desktop = links
        said = "The shortcut has no taskbar identity: no window is open.\nOpen the window, then pin.\n"
        return fresh(runs={key(lines[1]): {"code": 3, "out": "Wrote %s\n%s" % (menu, said), "then": {"files": {menu: bare}}},
                           key(lines[2]): {"code": 3, "out": "Wrote %s\nWrote %s\n%s" % (own, desktop, said),
                                           "then": {"files": {own: bare, desktop: bare}}}}, **more)

    def test_opened_and_recorded(self):
        for step, lines, links in self.each():
            pc = fresh()
            result = self.step(step, pc, {"shortcuts": [links[0].upper(), "C:\\x\\Setup.lnk"]})
            self.assertEqual((result["found"], result["detail"]), (links[0], "opened"))
            self.assertEqual(result["fields"], {"window": True, "record": {
                "shortcuts": [links[0].upper(), "C:\\x\\Setup.lnk"] + links[1:]}})
            self.assertEqual(pc.elapsed, 0)

    def test_the_shortcuts_are_noted_before_the_first_is_written(self):
        """A run that is cut off between the two leaves no shortcut that the record does not know."""
        for step, _, links in self.each():
            pc, noted = fresh(), []
            self.step(step, pc, note=lambda known: noted.append((known["shortcuts"], " ".join(pc.ran))))
            (known, ran), = noted
            self.assertEqual(sorted(links), sorted(known))
            self.assertNotIn(" shortcut ", ran)

    def test_no_desktop_shortcut_unless_asked(self):
        for step, lines, links in self.each():
            pc = fresh()
            result = self.step(step, pc, desktop=False)
            self.assertEqual(pc.made(), [cmd(line) for line in lines[:2]])
            self.assertEqual(result["fields"]["record"], {"shortcuts": links[:1]})
            self.assertEqual(self.step(step, pc, desktop=False)["detail"], "already")
            self.assertEqual(self.step(step, pc)["detail"], "opened")            # asked for later: it is made then

    def test_beside_the_game_no_window_opens(self):
        """The game running, or nobody knows: only the shortcuts, and they wait for their identity."""
        for running in (GAME_ON, {"processes": None}):
            for step, lines, links in self.each():
                pc = self.unmarked(step, lines, links, **running)
                result = self.step(step, pc)
                self.assertEqual(pc.made(), [cmd(line) for line in lines[1:]])
                self.assertEqual((result["ok"], result["fields"]["window"], pc.elapsed), (True, False, 0))
                self.assertEqual(result["fields"]["record"], {"shortcuts": links})
                pc.forget()
                again = self.step(step, pc)
                self.assertEqual((again["detail"], again["fields"]["window"], pc.made()), ("already", False, []))
                pc.lay(processes=["explorer.exe"], runs=fresh().script["runs"])
                self.assertEqual((self.step(step, pc)["fields"]["window"], pc.made()), (True, [cmd(li) for li in lines]))

    def test_with_every_shortcut_right_it_is_done_whatever_runs(self):
        for step, lines, links in self.each():
            pc = fresh()
            self.step(step, pc)
            pc.lay(**GAME_ON)
            self.assertEqual(self.step(step, pc)["fields"]["window"], True)

    def test_the_window_needs_a_moment(self):
        for step, lines, links in self.each():
            pc = self.unmarked(step, lines, links)
            good = fresh().script["runs"]
            for line in lines[1:]:
                bare = pc.script["runs"][key(line)]
                pc.script["runs"][key(line)] = (bare, bare, good[key(line)])
            self.assertEqual(self.step(step, pc)["detail"], "opened")
            self.assertEqual(pc.elapsed, 8)
            self.assertEqual(pc.made(), [cmd(line) for line in lines[:1] + lines[1:2] * 3 + lines[2:] * 3])
            self.assertEqual(self.step(step, pc)["detail"], "already")

    def test_a_window_that_gives_no_identity_is_no_failure(self):
        for step, lines, links in self.each():
            pc = self.unmarked(step, lines, links)
            result = self.step(step, pc)
            self.assertEqual((result["ok"], result["detail"]), (True, "opened"))
            self.assertEqual(pc.made(), [cmd(line) for line in lines[:1] + lines[1:2] * 4 + lines[2:] * 4])
            pc.forget()
            self.step(step, pc)
            self.assertIn(cmd(lines[0]), pc.made())                               # *Repair* tries for it again

    def test_the_window_does_not_open_and_the_shortcuts_are_written(self):
        for step, lines, links in self.each():
            pc = self.unmarked(step, lines, links)
            pc.script["runs"][key(lines[0])] = [1, "No browser to show the dashboard in.\n"]
            result = self.step(step, pc)
            self.assertIn("No browser to show the dashboard in. The whole output", sentence(result))
            self.assertEqual(result["fields"]["record"], {"shortcuts": links})
            self.assertEqual((pc.made(), pc.elapsed), ([cmd(line) for line in lines], 0))

    def test_windows_refuses_the_desktop(self):
        for step, lines, links in self.each():
            menu, own, desktop = links
            out = "Wrote %s\nCould not write %s ([WinError 5] Access is denied).\n" % (own, desktop)
            result = self.step(step, fresh(runs={key(lines[2]): [1, out]}))
            self.assertEqual(sentence(result), one_line(screens.TEXTS["S8"]))
            self.assertEqual(result["fields"]["record"], {"shortcuts": [menu, own]})

    def test_what_is_refused_elsewhere_is_not_called_the_desktop(self):
        for step, lines, links in self.each():
            menu, own, _ = links
            for line, path in ((lines[1], menu), (lines[2], own)):
                result = self.step(step, fresh(runs={key(line): [1, "Could not write %s ([Errno 13] Denied).\n" % path]}))
                self.assertEqual(result["sentence"], "S12")
                self.assertIn("Could not write %USERPROFILE%", sentence(result))

    def test_a_shortcut_that_is_gone_right_away(self):
        for step, lines, links in self.each():
            result = self.step(step, fresh(runs={key(lines[1]): "Wrote %s\nTaskbar identity: x\n" % links[0]}))
            self.assertIn("SC MOZA\\%s could not be written." % links[0].rsplit("\\", 1)[1], sentence(result))

    def test_a_shortcut_of_another_copy_or_python_is_no_already(self):
        for step, lines, links in self.each():
            for old, new in ((HOME, OTHER), ("Python315", "Python312")):
                pc = fresh()
                self.step(step, pc)
                for coding in ("utf-16-le", "cp1252"):
                    pc.lay(files={p: pc.read_bytes(p).replace(old.encode(coding), new.encode(coding)) for p in links[2:]})
                pc.forget()
                self.assertEqual(self.step(step, pc)["detail"], "opened")

    def test_another_copys_desktop_shortcut_stays(self):
        """Review T1206, F2: `shortcut --desktop` writes over it, and *Remove* would delete it then."""
        for step, lines, links in self.each():
            script = {"D4": "\\dashboard\\scdash.py", "G3": "\\tools\\guide_window.py"}[step]
            for target in (OTHER, "\\\\server\\share\\Zoë"):
                theirs = lnk(PYW, '"%s%s" open' % (target, script), target)
                pc = fresh(files={links[2]: theirs, target + script: ""})
                with self.subTest(step=step, target=target):
                    said = "The Desktop shortcut %s: it opens another copy of this program, in %s." % (
                        links[2].rsplit("\\", 1)[1][:-4], pc.shown(target))
                    result = self.step(step, pc)
                    self.assertEqual((pc.made(), pc.read_bytes(links[2])), ([cmd(line) for line in lines[:2]], theirs))
                    self.assertEqual((result["ok"], result["fields"]["left"]), (True, [said]))
                    self.assertEqual(result["fields"]["record"], {"shortcuts": links[:1]})       # *Remove* leaves it too
                    again = self.step(step, pc)
                    self.assertEqual((again["detail"], again["fields"]["left"]), ("already", [said]))
                    self.assertNotIn("left", self.step(step, pc, desktop=False)["fields"])

    def test_a_desktop_shortcut_that_opens_no_copy_is_written_over(self):
        for step, lines, links in self.each():
            script = {"D4": "\\dashboard\\scdash.py", "G3": "\\tools\\guide_window.py"}[step]
            for held in (lnk(PYW, '"%s%s" open' % (OTHER, script), OTHER), b"", lnk("C:\\x.exe", "", "C:\\")):
                pc = fresh(files={links[2]: held})                   # that copy is gone; an empty file; no copy at all
                with self.subTest(step=step, held=held[:9]):
                    self.assertNotIn("left", self.step(step, pc)["fields"])
                    self.assertEqual(pc.made(), [cmd(line) for line in lines])

    def test_in_place_a_shortcut_the_clone_had_stays_the_persons(self):
        for (step, name, _), own in zip(self.KINDS, ("dashboard", "guide\\data")):
            own = CLONE + "\\" + own + "\\" + name
            for had in (False, True):
                with self.subTest(step=step, had=had):
                    pc = fresh(CLONE, files={own: "theirs"} if had else {})
                    record = self.step(step, pc, repo=CLONE, in_place=True)["fields"]["record"]
                    self.assertEqual(record["shortcuts"], [MENU + "\\" + name] + [own] * (not had) + [DESKTOP + "\\" + name])
                    again = self.step(step, pc, repo=CLONE, in_place=True)
                    self.assertEqual(again["detail"], "already")              # which one the clone had nobody knows now
                    self.assertNotIn(own, again["fields"]["record"]["shortcuts"])

    def test_the_desktop_onedrive_moved(self):
        moved = PROFILE + "\\OneDrive\\Desktop"
        for step, lines, links in self.each():
            pc = fresh(reg={"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Shell Folders": {"Desktop": moved}})
            self.step(step, pc)
            self.assertEqual(self.step(step, pc)["detail"], "opened")             # none is on the Desktop Windows names
            pc.lay(files={links[2].replace(DESKTOP, moved): pc.read_bytes(links[2])})
            self.assertEqual(self.step(step, pc)["detail"], "already")


class Guide(Case):
    STALE = "STALE: from build 5.0.205.33738"

    def test_g1_reads_the_game_when_it_or_the_program_changed(self):
        for states in (["missing", "current"], [self.STALE, self.STALE], ["STALE: its code changed since", "current"],
                       [self.STALE + "; its code changed since"]):
            with self.subTest(states):
                pc = fresh(runs={key(TABLES): tables(*states)})
                self.assertEqual(self.step("G1", pc)["found"], "built")
                self.assertEqual(pc.made(), self.commands("G1"))

    def test_g1_needs_the_game_closed(self):
        pc = fresh(**GAME_ON)
        result = self.step("G1", pc)
        self.assertEqual((result["ok"], result["fields"]["cause"], pc.made()), (False, "game_running", []))
        self.assertEqual(sentence(result), one_line(screens.TEXTS["S6"]))
        self.assertEqual(self.step("G1", w.DryWorld(pc))["detail"], "dry run")   # that only says what it would do
        said = "kb build: Star Citizen is running, so Data.p4k is not opened. Run it again with the game closed.\n"
        result = self.step("G1", fresh(runs={key(PLAN["G1"][0]): [3, said]}))     # it started in between
        self.assertEqual((result["fields"]["cause"], result["sentence"]), ("game_running", "S6"))

    def test_g1_current_tables_need_nothing_closed(self):
        pc = fresh(runs={key(TABLES): tables("current")}, **GAME_ON)
        self.assertEqual((self.step("G1", pc)["detail"], pc.made()), ("already", []))

    def test_g1_nobody_knows_whether_the_game_runs(self):
        """The command refuses then too, and the person is not told of a game that may not run."""
        said = "kb build: the process list could not be read, so Data.p4k is not opened. Run it again with the game closed.\n"
        result = self.step("G1", fresh(processes=None, runs={key(PLAN["G1"][0]): [3, said]}))
        self.assertEqual(result["fields"]["cause"], "S12")
        self.assertIn("the process list could not be read", sentence(result))

    def test_g2_after_a_patch_it_lists_what_changed_first(self):
        """G1 left the tables of the build before; without the list the guide's Changes page stays empty."""
        diff = "python tools/guide.py kb diff"
        for answer, ok in (("kb diff: live 1 -> live 2, 40 table(s) compared\n", True), ([2, "kb diff: no game tables\n"], True),
                           ([1, "Traceback\n"], False)):
            with self.subTest(answer=answer):
                pc = fresh(runs={key(diff): answer}, files={HOME + "\\guide\\data\\game\\prev\\armor.json": "{}"})
                self.assertEqual(self.step("G2", pc)["ok"], ok)
                self.assertEqual(pc.made(), [cmd(diff)] + (self.commands("G2") if ok else []))

    def test_g2_the_check_after_the_build_decides(self):
        pc = fresh(runs={key(PLAN["G2"][0]): "build: 120 files\n"})
        self.assertIn("did not work: check: there are no game tables yet", sentence(self.step("G2", pc)))
        for answer in ([1, "check: 2 problem(s)\n"], [0, "check: 2 problem(s)\n"], [1, CURRENT], [0, ""]):
            with self.subTest(answer=answer):
                self.assertFalse(self.step("G2", fresh(runs={key(CHECK): answer, key(PLAN["G2"][0]): "x\n"}))["ok"])


FFB_ROWS = {                              # (state, why, the stream's why): is the set-up right, what W6 waits for
    ("idle", "", ""): (True, None),
    ("waiting", "stream", "no bridge"): (False, None), ("waiting", "stream", "no game folder"): (False, None),
    ("waiting", "stream", "off in game"): (False, "telemetry"), ("waiting", "stream", "refused"): (False, "telemetry"),
    ("waiting", "stream", ""): (True, None), ("waiting", "rig", ""): (False, None),
    ("waiting", "cockpit", ""): (False, "cockpit"), ("waiting", "base", ""): (False, "cockpit"),
    ("waiting", "base mode", ""): (False, "cockpit"), ("waiting", "sdk file", ""): (False, None),
    ("ready", "not seated", ""): (True, None), ("ready", "not pilot", ""): (True, None),
    ("ready", "not a spaceship", ""): (True, None), ("ready", "game not in front", ""): (True, None),
    ("ready", "no fresh data", ""): (True, None), ("active", "", ""): (True, None), ("off", "settings", ""): (False, None),
    ("off", "settings", "invalid"): (False, None),      # the third word here: the settings file cannot be read
    ("fault", "base faults", ""): (False, None), ("fault", "sdk file changed", ""): (False, None),
}


def ffb_table():
    """The table "When you feel nothing" of ffb/README.md: [(state, why, the stream's why, what it means)]."""
    text = (ROOT / "ffb" / "README.md").read_text(encoding="utf-8")
    text = text.split("\n## When you feel nothing\n", 1)[1].split("\n## ", 1)[0]
    rows, state, why = [], "", ""
    for line in [line for line in text.split("\n") if line.startswith("|")][2:]:
        first, second, means, _ = [cell.strip() for cell in line.strip()[1:-1].split("|")]
        words = re.findall("`([^`]+)`", second)
        means = re.sub("[*`]", "", means)
        if first:
            state = first.strip("`")
            for why in words or [""]:
                rows.append((state, "" if state == "off" else why, "invalid" if "settings file" in second else "", means))
        else:
            rows.extend(("waiting", "stream", third, means) for third in words or [""])
    return rows


class Checks(Case):
    def test_the_rows_in_the_plans_order(self):
        needs = ["windows", "powershell", "python", "zstandard", "game", "browser", "disk"]
        dashboard = ["dashboard", "dashboard_log", "dashboard_signin", "dashboard_telemetry", "dashboard_bridge"]
        no_browser = [n for n in needs if n not in ("zstandard", "browser")]
        for chosen, ids in ((PARTS, needs + ["bridge", "telemetry", "cockpit", "ffb"] + dashboard + ["guide", "bindings"]),
                            (["ffb"], no_browser + ["bridge", "telemetry", "cockpit", "ffb"]),
                            (["dashboard"], needs + ["bridge", "telemetry"] + dashboard), (["guide"], needs + ["guide"]),
                            (["bindings"], no_browser + ["bindings"])):
            with self.subTest(chosen=chosen):
                pc = fresh(runs={key(STATUS): dashboard_says(TASK_LINE)})
                found = self.rows(pc, parts=only(*chosen))
                self.assertEqual(list(found), ids)
                if chosen is not PARTS:
                    self.assertEqual({one["fields"]["part"] for one in found.values()} - {"all", "bridge"}, set(chosen))

    def test_a_missing_need_is_a_row_in_its_words(self):
        gone = {"windows": ({"windows": [17763, 64]}, "Windows 10"), "powershell": ({"runs": {"powershell -NoLogo*": [1, ""]}}, "not found"),
                "game": ({"files": {LIVE + "\\Data.p4k": None, LIVE + "\\Game.log": None}}, "not found"),
                "browser": ({"env": {"ProgramFiles(x86)": "C:\\none", "ProgramFiles": "C:\\none"}}, "not found"),
                "disk": ({"free": {"C:": 5}}, "This needs about 1 GB free on C:; there is 0 GB."),
                "smart_app_control": ({"reg": {"HKLM\\SYSTEM\\CurrentControlSet\\Control\\CI\\Policy": {
                    "VerifiedAndReputablePolicyState": 1}}}, "")}
        for need, (change, words) in gone.items():
            with self.subTest(need):
                self.assertTrue(self.rows(fresh()).get(need, {"ok": True})["ok"])
                one = self.rows(fresh(**change))[need]
                self.assertFalse(one["ok"])
                self.assertIn(words, one["fields"]["label"] + " " + one["fields"]["says"])

    def test_the_bridge(self):
        for said, ok, words in (([0, "x, bridge: built\n"], True, "built"),
                                ([0, "x, bridge: not built\n"], False,
                                 "not built: run Setup, choose Change, and answer Y to the bridge"),
                                ([1, "x, bridge: the file changed\n"], False,
                                 "not as it should be: run Setup, choose Change, and answer Y to the bridge")):
            one = self.rows(fresh(runs={key(BRIDGE): said}))["bridge"]
            self.assertEqual((one["ok"], one["fields"]["says"]), (ok, words))

    def test_a_bridge_the_person_did_not_want_is_no_fault(self):
        """The dashboard alone, without the bridge: said so, and nothing about the option only the bridge can read."""
        no_bridge, wanted = {key(BRIDGE): "x, bridge: not built\n"}, "not built: run Setup"
        for bridge, chosen, says, telemetry in (("declined", ["dashboard"], "not built, as you chose", False),
                                                ("not-asked", ["dashboard"], "not built, as you chose", False),
                                                ("failed", ["dashboard"], wanted, True), ("built", ["dashboard"], wanted, True),
                                                ("declined", ["ffb", "dashboard"], wanted, True)):
            with self.subTest(bridge=bridge, chosen=chosen):
                rows = {one["id"]: one for one in parts.checks(fresh(runs=no_bridge), {"bridge": bridge},
                                                               options(parts=only(*chosen)))}
                self.assertTrue(rows["bridge"]["fields"]["says"].startswith(says), rows["bridge"])
                self.assertEqual("telemetry" in rows, telemetry)
        rows = parts.checks(fresh(), {"bridge": "declined"}, options(parts=only("dashboard")))
        self.assertIn("telemetry", [one["id"] for one in rows])             # built since, by hand

    def telemetry(self, answer, **given):
        return self.rows(fresh(runs={key(FACTS): answer}), **given)["telemetry"]

    def test_the_games_telemetry_option(self):
        one = self.telemetry(facts(True))
        self.assertEqual((one["ok"], one["fields"]["says"], one["fields"]["known"]), (True, "Game Telemetry is on", True))
        one = self.telemetry(facts(False))
        self.assertEqual((one["ok"], one["fields"]["known"]), (False, True))
        self.assertEqual(one["fields"]["says"], "In the game: Options, then \"Comms, FOIP, VR & Head Tracking\", set Game "
                                                "Telemetry to Yes. Leave Game Telemetry Actions off. Then quit.")

    def test_the_games_telemetry_option_not_known(self):
        unknown = ([1, facts(True)], [0, ""], [0, "[]"], [0, '{"passphrase": "secret words"}'], [0, facts("yes")],
                   [0, facts(1)], [None, "timeout"], [None, "missing"])
        cases = [self.telemetry(answer) for answer in unknown] + [self.telemetry(facts(True), live=None)]
        for one in cases:
            self.assertEqual((one["ok"], one["fields"]["known"]), (False, False), one)
            self.assertEqual(one["fields"]["says"], "Game Telemetry: not known, the game's settings could not be read")
        for said in ("x, bridge: not built\n", [1, "x, bridge: the file changed\n"]):
            pc = fresh(runs={key(BRIDGE): said})
            one = self.rows(pc)["telemetry"]
            self.assertEqual((one["ok"], one["fields"]["known"]), (False, False))
            self.assertEqual(one["fields"]["says"], "Game Telemetry: not known, the bridge has to be built to read it")
            self.assertNotIn(cmd(FACTS), pc.looked())        # a bridge that is not as it should be is not started

    def test_what_the_facts_say_stays_in_them(self):
        """R4: of all that `scbridge facts` prints only `found` is ever in a result."""
        for answer in (facts(True, source="SECRET", length=987654), facts(False, invalid="SECRET 987654"),
                       [1, "SECRET 987654\n"], '{"passphrase": "SECRET 987654"}\n', "SECRET 987654\n"):
            pc = fresh(runs={key(FACTS): answer})
            told = repr(self.rows(pc)) + repr(pc.printed)
            self.assertIn(cmd(FACTS), pc.looked())
            for word in ("SECRET", "987654"):
                self.assertNotIn(word, told)

    def cockpit(self, answer, **changes):
        pc = fresh(runs={key(PROBE): answer}, **changes)
        return self.rows(pc)["cockpit"], pc

    def test_moza_cockpit(self):
        for info in (BASE_GOOD, dict(BASE_GOOD, mode="telemetry", spring=1)):
            one, _ = self.cockpit(base_says(**info))
            self.assertEqual((one["ok"], one["fields"]["says"]), (True, "set as force feedback needs it"))
        mode, work = "the force feedback mode is not Integrated or Telemetry", "the work mode is not force feedback"
        off, spring, unread = "force feedback is off", "Spring is at zero", "not every setting of the base could be read"
        for change, words in (({"mode": "directinput"}, [mode]), ({"work_mode": "force_induction"}, [work]),
                              ({"ffb_on": False}, [off]), ({"spring": 0.0}, [spring]),
                              ({"mode": "directinput", "ffb_on": False, "spring": 0}, [mode, off, spring]),
                              ({"mode": None}, [unread]), ({"spring": None, "ffb_on": None}, [unread]),
                              ({"spring": None, "work_mode": "force_induction"}, [work, unread])):
            with self.subTest(change):
                one, _ = self.cockpit(base_says(**dict(BASE_GOOD, **change)))
                self.assertEqual((one["ok"], one["fields"]["known"]), (False, True))
                said = one["fields"]["says"].split("; ")
                self.assertEqual([[text for text in (mode, work, off, spring, unread) if part.startswith(text)]
                                  for part in said], [[text] for text in words])

    def test_moza_cockpit_when_it_cannot_be_asked(self):
        for changes, words, known in (
                (GAME_ON, "checked when the game is closed", False),
                ({"processes": None}, "checked when the game is closed", False),
                ({"processes": ["explorer.exe"]}, "not running: start it, then check again", True)):
            one, pc = self.cockpit(base_says(**BASE_GOOD), **changes)
            self.assertEqual((one["ok"], one["fields"]["says"], one["fields"]["known"]), (False, words, known))
            self.assertNotIn(cmd(PROBE), pc.looked())        # beside the game nobody opens the base
        for answer in ([1, '{"sdk": {"error": "x", "devices": []}}'], [1, '{"error": "x"}'], [2, ""], [None, "timeout"]):
            one, _ = self.cockpit(answer)
            self.assertTrue(one["fields"]["says"].startswith("the base did not answer"), one)

    def ffb(self, answer, **given):
        return self.rows(fresh(runs={key(FFB_STATUS): answer}), **given)["ffb"]

    def test_force_feedback_every_row_of_its_guides_table(self):
        table = ffb_table()
        rows = [row for row in table if row[0] not in ("*(no service is running)*",)
                and not row[3].startswith("No telemetry from the game.")]
        self.assertEqual({(state, why or ("settings" if state == "off" else ""), third) for state, why, third, _ in rows},
                         set(FFB_ROWS))
        self.assertEqual(len(rows), len(FFB_ROWS))
        for state, why, third, means in rows:
            why = "settings" if state == "off" else why
            with self.subTest(state=state, why=why, third=third):
                one = self.ffb(ffb_says(state, why, settings=third) if state == "off" else
                               ffb_says(state, why, third or None))
                right, waits = FFB_ROWS[state, why, third]
                self.assertEqual(one["ok"], right)
                self.assertEqual(one["fields"]["waiting"], waits)
                self.assertTrue(one["fields"]["says"].startswith(means + " "), (one["fields"]["says"], means))
                self.assertTrue(one["fields"]["says"][len(means):].strip().rstrip("."))         # and what to do
        self.assertEqual([row[3] for row in table if row not in rows],
                         ["It is not started.", "No telemetry from the game. A third word in the brackets says why:"])

    def test_force_feedback_not_started(self):
        for asked, words in ((True, "It is not started. Run Setup, Repair: that starts it."), (False, "It is not started. Start "
                             "it from the Start menu: SC MOZA, Start force feedback.")):
            one = self.ffb(NO_FFB, autostart={"ffb": asked})
            self.assertEqual((one["ok"], one["fields"]["says"]), (False, words))

    def test_force_feedback_an_answer_nobody_knows(self):
        for answer, words in ((ffb_says("ready", "internal error"), 'It answers "ready, internal error", which this Setup does'),
                              (ffb_says("dancing"), 'It answers "dancing"'), ("scffb: hm\n", 'It answers "scffb: hm"'),
                              ([1, "scffb: the status file is not readable\n"], 'It answers "scffb: the status file is not'),
                              ([None, "timeout"], 'It answers "timeout"'), ([0, ""], 'It answers "nothing"'),
                              ('{"state": 5}\n', "It answers"),
                              (ffb_says("waiting", "stream", "new word"), "No telemetry from the game: new word. Its guide")):
            with self.subTest(answer=answer):
                one = self.ffb(answer)
                self.assertFalse(one["ok"])
                self.assertTrue(one["fields"]["says"].startswith(words), one["fields"]["says"])
        for odd in ({"sources": None}, {"sources": {"stream_why": 5}}):
            self.assertTrue(self.ffb(ffb_says("waiting", "stream", **odd))["ok"])
        self.assertTrue(self.ffb(ffb_says("idle", None))["ok"])

    def test_force_feedback_waits_for_what_the_other_rows_found(self):
        idle = {key(FFB_STATUS): ffb_says("idle")}
        for runs, changes, waits in (({}, {}, None), ({key(FACTS): facts(False)}, {}, "telemetry"),
                                     ({key(FACTS): [1, ""]}, {}, None), ({}, {"processes": []}, "cockpit"), ({}, GAME_ON, None),
                                     ({key(PROBE): base_says(**dict(BASE_GOOD, spring=0))}, {}, "cockpit"),
                                     ({key(FFB_STATUS): ffb_says("waiting", "base"), key(FACTS): facts(False)}, {}, "cockpit")):
            one = self.rows(fresh(runs=dict(idle, **runs), **changes))["ffb"]
            self.assertEqual(one["fields"]["waiting"], waits)

    def test_the_dashboard(self):
        found = self.rows(fresh(runs={key(STATUS): dashboard_says(TASK_LINE)}))
        one = found["dashboard"]
        self.assertEqual((one["ok"], one["fields"]["says"], one["fields"]["address"]), (True, "running: " + ADDRESS, ADDRESS))
        self.assertEqual({name: found["dashboard_" + name]["fields"]["says"] for name in ("log", "signin", "telemetry", "bridge")},
                         {"log": "reads C:\\...\\LIVE\\Game.log", "signin": "by itself when you sign in to Windows",
                          "telemetry": "waiting for the game", "bridge": "waiting for the game"})
        self.assertEqual({name: found["dashboard_" + name]["detail"] for name in ("log", "signin", "telemetry", "bridge")},
                         {"log": "C:\\Games\\StarCitizen\\LIVE\\Game.log (idle, at byte 12)", "signin": TASK_LINE,
                          "telemetry": GAME_OFF, "bridge": BRIDGE_OFF})         # the line itself, for Setup's log
        found = self.rows(fresh())
        self.assertEqual((found["dashboard"]["ok"], found["dashboard"]["fields"]["says"], found["dashboard"]["fields"]["address"]),
                         (False, "not running: run Setup, Repair", None))
        self.assertNotIn("dashboard_log", found)
        self.assertFalse(self.rows(fresh(runs={key(STATUS): [2, dashboard_says(TASK_LINE)]}))["dashboard"]["ok"])

    def test_the_dashboards_lines_in_words_for_one_who_never_saw_them(self):
        """T1210: until then Check showed "(waiting, at byte 0)" and "sdk ?; frames 0; exits 0" on a new PC."""
        waits = "waiting for the game"
        for given, name, says in (({"log": "waiting, at byte 0"}, "log", waits), ({"log": "missing, at byte 0"}, "log", waits),
                                  ({"log": "read, at byte 9"}, "log", "reads C:\\...\\LIVE\\Game.log"),
                                  ({"log": "dancing"}, "log", "C:\\Games\\StarCitizen\\LIVE\\Game.log (dancing)"),
                                  ({"telemetry": "streaming on port 2942"}, "telemetry", "streaming on port 2942"),
                                  ({"bridge": "ready; sdk sc-5.0.4; frames 9; exits 0"}, "bridge",
                                   "ready; sdk sc-5.0.4; frames 9; exits 0")):
            with self.subTest(given):
                one = self.rows(fresh(runs={key(STATUS): dashboard_says(TASK_LINE, **given)}))["dashboard_" + name]
                self.assertEqual((one["ok"], one["fields"]["says"]), (True, says))

    def test_without_a_bridge_nothing_is_said_of_what_only_it_reads(self):
        for said, there in (("x, bridge: built\n", True), ("x, bridge: not built\n", False), ([1, "x, bridge: the file changed\n"], False)):
            for bridge in ("declined", "not-asked", "failed"):
                with self.subTest(said=said, bridge=bridge):
                    pc = fresh(runs={key(BRIDGE): said, key(STATUS): dashboard_says(TASK_LINE)})
                    found = [one["id"] for one in parts.checks(pc, {"bridge": bridge}, options(parts=only("dashboard")))]
                    self.assertEqual([one for one in found if one.startswith("dashboard")], ["dashboard", "dashboard_log",
                                     "dashboard_signin"] + ["dashboard_telemetry", "dashboard_bridge"] * there)

    def test_the_dashboards_start_at_signin(self):
        by_itself = "by itself when you sign in to Windows"
        fault = TASK_LINE + ": data/task.json names the task, but the scheduler does not have it: `install` registers it again"
        missing, by_hand = "not set to start at sign-in: run Setup, Repair", "not at sign-in, as you chose"
        for line, asked, ok, words in ((TASK_LINE, True, True, by_itself), (STARTUP_LINE, True, True, by_itself),
                                       (NO_START, True, False, missing), (fault, True, False, missing),
                                       (NO_START, False, True, by_hand), (TASK_LINE, False, True, by_itself)):
            one = self.rows(fresh(runs={key(STATUS): dashboard_says(line)}), autostart={"dashboard": asked})["dashboard_signin"]
            self.assertEqual((one["ok"], one["fields"]["says"]), (ok, words))

    def test_the_guide(self):
        patched, older = tables(Guide.STALE, "current"), tables("STALE: its code changed since")
        for status, check, ok, words in (
                (tables("current"), CURRENT, True, "current"),
                (patched, CURRENT, False, "the game was patched since: run Setup, Repair"),
                (older, CURRENT, False, "made by an older version of this program: run Setup, Repair"),
                (tables(Guide.STALE + "; its code changed since"), CURRENT, False, "the game was patched since: run Setup, Repair"),
                (tables("current"), [1, "check: 2 problem(s)\n"], False, "not built, or not whole: run Setup, Repair"),
                (tables("missing", "current"), CURRENT, False, "not built, or not whole: run Setup, Repair"),
                (NO_TABLES, NOT_BUILT, False, "not built, or not whole: run Setup, Repair"),
                ([None, "timeout"], CURRENT, False, "not built, or not whole: run Setup, Repair")):
            one = self.rows(fresh(runs={key(TABLES): status, key(CHECK): check}))["guide"]
            self.assertEqual((one["ok"], one["fields"]["says"]), (ok, words))

    def test_the_bindings(self):
        differs, saved = [1, "2 MISMATCH\n"], {SAVED: "<ActionMaps/>"}
        no, changed = "not loaded yet, or loaded and changed since", ("the MOZA.xml in the game's folder is another one, or was changed "
                                                                     "since. To use mine: move it away, then run Setup, Repair")
        missing = "MOZA.xml is not in the game's folder: run Setup, Repair"
        for files, answer, ok, copied, words in (
                (saved, PROFILE_ACCEPTED, True, "same", "the game holds the profile"), (saved, differs, False, "same", no),
                ({}, PROFILE_ACCEPTED, False, "same", no),
                ({IN_GAME: "<ActionMaps>mine</ActionMaps>"}, differs, False, "changed", changed),
                (dict(saved, **{IN_GAME: "mine"}), PROFILE_ACCEPTED, True, "changed", "the game holds the profile"),
                ({IN_GAME: None}, differs, False, "missing", missing)):
            with self.subTest(files=files, answer=answer):
                pc = fresh(files=files, runs={key(VALIDATE): answer})
                one = self.rows(pc)["bindings"]
                self.assertEqual((one["ok"], one["fields"]["copy"], one["fields"]["says"]), (ok, copied, words))
                self.assertEqual(cmd(VALIDATE) in pc.looked(), SAVED in files)       # nothing to ask before a first save
        self.assertFalse(self.rows(fresh(), live=None)["bindings"]["ok"])

    def test_bindings_that_cannot_be_read(self):
        both = [IN_GAME, HOME + "\\MOZA.xml"]
        for paths in (both[:1], both[1:], both):
            one = self.rows(fresh(unreadable=paths))["bindings"]
            self.assertEqual((one["ok"], one["fields"]["copy"]), (False, "changed"))


class Undo(Case):
    STOP, UNINSTALL = "python ffb/scffb.py stop", "python ffb/scffb.py uninstall"
    D_STOP, D_UNINSTALL = "python dashboard/scdash.py stop", "python dashboard/scdash.py uninstall"

    def test_each_part(self):
        for part, lines, kept in (("ffb", [self.STOP, self.UNINSTALL], ["H1", "D1", "D2", "D3", "D4", "G1", "M1", "Z1"]),
                                  ("dashboard", [self.D_STOP, self.D_UNINSTALL], ["H1", "F1", "F2", "G1", "M1", "Z1"]),
                                  ("guide", [], ["H1", "F1", "F2", "D1", "D2", "D3", "D4", "M1", "Z1"]),
                                  ("bindings", [], ["H1", "F1", "F2", "D1", "D2", "D3", "D4", "G1", "Z1"])):
            with self.subTest(part):
                pc = fresh(runs={key(QUERY): xml(HOME)})
                result = self.undo(part, pc)
                self.assertEqual((result["ok"], result["fields"]), (True, {"record": {"steps_done": kept}, "left": []}))
                self.assertEqual(pc.made(), [cmd(line) for line in lines])
                for _, timeout, ways in pc.calls:
                    self.assertEqual((ways["env"], ways["cwd"], timeout), ({"SCDASH_LIVE": LIVE}, HOME, 180))

    def test_a_dry_run(self):
        pc = fresh(runs={key(QUERY): xml(HOME)})
        for part, lines in (("ffb", [self.STOP, self.UNINSTALL]), ("dashboard", [self.D_STOP, self.D_UNINSTALL])):
            self.assertEqual(self.undo(part, w.DryWorld(pc))["detail"], "dry run")
            self.assertEqual(pc.printed, ["would: run " + pc.shown(w.command_words(cmd(line))) for line in lines])
            pc.printed.clear()
        self.assertEqual(pc.changed, [])

    def test_the_other_copys_force_feedback_task_stays(self):
        for folder in (OTHER, HOME + " 2", HOME[:-1]):
            pc = fresh(runs={key(QUERY): xml(folder)})
            result = self.undo("ffb", pc)
            self.assertTrue(result["ok"])
            self.assertEqual(result["fields"]["left"], ["The logon task scffb: it starts another copy of this program."])
            self.assertEqual(pc.made(), [cmd(self.STOP)])

    def test_this_copys_task_goes_whatever_python_it_names(self):
        for query in (xml(HOME, "C:\\old\\pythonw.exe"), NO_TASK):
            pc = fresh(runs={key(QUERY): query})
            self.assertEqual(self.undo("ffb", pc)["fields"]["left"], [])
            self.assertEqual(pc.made(), [cmd(self.STOP), cmd(self.UNINSTALL)])

    def test_the_dashboards_startup_shortcut_goes_too(self):
        """`scdash.py uninstall` takes the task and the Startup shortcut, so it is run whatever `status` says."""
        for line in (STARTUP_LINE, NO_START):
            pc = fresh(files={STARTUP: "x"}, runs={
                key(STATUS): dashboard_says(line),
                key(self.D_UNINSTALL): {"out": "Removed the Startup shortcut x.\n", "then": {"files": {STARTUP: None}}}})
            self.assertTrue(self.undo("dashboard", pc)["ok"])
            self.assertFalse(pc.is_file(STARTUP))

    def test_the_other_copys_dashboard_task_stays(self):
        said = 'The task named "SC Dashboard" is not removed: it runs the dashboard of another copy. Nothing was removed.\n'
        result = self.undo("dashboard", fresh(runs={key(self.D_UNINSTALL): [1, said]}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["fields"]["left"], ["The logon task SC Dashboard: it starts another copy of this program."])

    def test_what_fails_is_said_and_stops_there(self):
        for part, line, said, after in (
                ("ffb", self.STOP, "scffb: the service did not stop in time", []),
                ("ffb", self.UNINSTALL, 'scffb: the logon task "scffb" was not removed (x)', []),
                ("dashboard", self.D_STOP, "It did not stop.", []),
                ("dashboard", self.D_UNINSTALL, 'Could not remove the logon task "SC Dashboard" (schtasks exit 1: x)', [])):
            with self.subTest(line):
                pc = fresh(runs={key(QUERY): xml(HOME), key(line): [1, said + "\n"]})
                result = self.undo(part, pc)
                self.assertFalse(result["ok"])
                self.assertEqual(sentence(result), "Taking %s's service away did not work: %s. The whole output is in the log."
                                 % ({"ffb": "force feedback", "dashboard": "SC Dashboard"}[part], said.rstrip(".")))
                self.assertNotIn("record", result["fields"])
                self.assertEqual(pc.made()[-1], cmd(line))
        self.assertFalse(self.undo("dashboard", fresh(runs={key(self.D_UNINSTALL): [2, 'The task named "x"\n']}))["ok"])


class Remove(Case):
    """`remove`: the parts' own windows closed first, then `home.remove`."""
    D, G, SIDE = ("python dashboard/scdash.py close", "python tools/guide_window.py close",
                  "python tools/guide_window.py close --side")
    BROWSER = LOCAL + "\\scdash"

    def pc(self, repo=HOME, task=NO_TASK, close=0, **changes):
        query = " ".join(["C:\\Windows\\System32\\schtasks.exe", "/Query", "/TN", "SC Dashboard", "/XML"])
        runs = {query: task, **{key(line, repo): [close, "It said something.\n"] for line in (self.D, self.G, self.SIDE)}}
        files = {self.BROWSER + "\\browser\\Default\\Affiliation Database": "x"}
        return fresh(repo, runs=runs, files={**files, **changes.pop("files", {})}, **changes)

    def remove(self, pc, chosen=None, keep=False, left=(), ok=True, **given):
        """(what home.remove got as `windows_stay`, what is left). home.remove is played, and nothing runs after it."""
        got, before = [], options(**given)
        kept = copy.deepcopy(before)

        def played(world, record, ways, parts_, keep_data):
            got.append((ways.pop("windows_stay"), ways, parts_, keep_data, len(pc.calls)))
            return checks.result("remove", ok, None, "removed", None if ok else "remove.busy", left=list(left), record={"a": 1})
        with mock.patch.object(parts.home, "remove", played):
            result = parts.remove(pc, {"shortcuts": []}, before, chosen, keep)
        self.assertEqual(before, kept)
        self.assertEqual((result["ok"], result["fields"]["record"]), (ok, {"a": 1}))
        (stay, ways, parts_, keep_data, calls), = got
        self.assertEqual((ways, parts_, keep_data, calls), (kept, chosen, keep, len(pc.calls)))
        return stay, result["fields"]["left"]

    def test_the_windows_of_what_goes_are_closed_first(self):
        for chosen, lines in ((None, [self.D, self.G, self.SIDE]), (["dashboard"], [self.D]), (["guide"], [self.G, self.SIDE]),
                              (["ffb"], []), (["bindings"], []), (["desktop"], [])):
            for keep in (True, False):
                pc = self.pc()
                with self.subTest(chosen, keep=keep):
                    self.assertEqual(self.remove(pc, chosen, keep, left=["a line"]), ([], ["a line"]))
                    self.assertEqual(pc.made(), [cmd(line) for line in lines])

    def test_a_window_that_stays_open_stops_nothing(self):
        """What is in use then is home.remove's to say, in its own sentence."""
        for close in (1, 2, {"code": None, "why": "timeout"}):
            pc = self.pc(close=close) if isinstance(close, int) else self.pc()
            self.assertEqual(self.remove(pc, ok=False), ([], []))
            self.assertEqual(len(pc.made()), 3)

    def test_a_program_that_is_half_gone(self):
        """A removal that was cut off, gone on with from the downloaded folder: that one's commands do it."""
        source = {SOURCE + "\\dashboard\\scdash.py": "", SOURCE + "\\tools\\guide_window.py": ""}
        pc = self.pc(repo=SOURCE, files=source)
        self.remove(pc)                                          # the home's own scripts are not there
        self.assertEqual(pc.made(), [cmd(line, SOURCE) for line in (self.D, self.G, self.SIDE)])
        pc = Pc(stock_pc(files={}, runs={key(QUERY).replace("scffb", "SC Dashboard"): NO_TASK}))
        self.assertEqual(self.remove(pc), ([], []))
        self.assertEqual(pc.made(), [])

    def test_a_dry_run(self):
        pc = self.pc()
        parts.remove(w.DryWorld(pc), {"shortcuts": [], "home": HOME}, options(), ["guide"], True)
        self.assertEqual(pc.printed[:2], ["would: run " + pc.shown(w.command_words(cmd(line))) for line in (self.G, self.SIDE)])
        self.assertEqual((pc.changed, pc.made()), ([], []))

    def test_another_copys_windows_stay_open_and_the_folder_with_them(self):
        said = ["%LOCALAPPDATA%\\scdash: another copy of this program uses it for its windows."]
        both, roaming = ["dashboard", "guide"], PROFILE + "\\AppData\\Roaming\\"
        link = {"dashboard": lnk(PYW, '"%s\\dashboard\\scdash.py" open' % OTHER, OTHER),
                "guide": lnk(PYW, '"%s\\tools\\guide_window.py" open --side' % OTHER, OTHER)}
        there = {OTHER + "\\dashboard\\scdash.py": "", OTHER + "\\tools\\guide_window.py": ""}
        cases = [("dashboard", {"task": xml(OTHER)}, {})]
        cases += [(part, {}, {folder + "\\Any name.lnk": link[part]}) for part in both for folder in (
            DESKTOP, roaming + parts.PINNED, roaming + parts.PROGRAMS, roaming + parts.PROGRAMS + "\\Startup")]
        for part, more, files in cases:
            pc = self.pc(files={**there, **files}, **more)
            with self.subTest(part, files=list(files)):
                self.assertIsNone(parts.windows_folder(pc, {}, options()))
                pc.forget()
                stay, left = self.remove(pc)
                self.assertEqual((stay, [one.replace(pc.shown(self.BROWSER), "%LOCALAPPDATA%\\scdash") for one in left]), (both, said))
                self.assertEqual(pc.made(), [cmd(line) for line in ([self.G, self.SIDE] if part == "dashboard" else [self.D])])
                self.assertEqual(self.remove(pc, keep=True), (both, []))         # the folder stays anyway: no word of it
        pc = self.pc(close=3)                                    # `close` itself met another copy's dashboard
        self.assertEqual(self.remove(pc)[0], both)

    def test_what_is_no_other_copys_use(self):
        mine = lnk(PYW, '"%s\\dashboard\\scdash.py" open' % HOME, HOME)
        gone = lnk(PYW, '"%s\\dashboard\\scdash.py" open' % OTHER, OTHER)
        text = '"%s\\dashboard\\scdash.py" open' % OTHER
        for why, more in (("nothing there", {}), ("this copy's task", {"task": xml(HOME)}), ("a copy that is gone", {"task": xml(OTHER)}),
                          ("this copy's shortcut", {"files": {DESKTOP + "\\a.lnk": mine}}),
                          ("a shortcut to nothing", {"files": {DESKTOP + "\\a.lnk": gone}}),
                          ("no shortcut", {"files": {DESKTOP + "\\a.txt": text, OTHER + "\\dashboard\\scdash.py": ""}})):
            pc = self.pc(**more)
            with self.subTest(why):
                self.assertEqual(parts.windows_folder(pc, {}, options()), self.BROWSER)
                self.assertEqual(self.remove(pc), ([], []))
        self.assertIsNone(parts.windows_folder(fresh(runs={key(QUERY).replace("scffb", "SC Dashboard"): NO_TASK}), {}, options()))


class TheRealWords(unittest.TestCase):
    """What parts.py reads, and what the tests above play, is what the repo's scripts print."""

    def source(self, name):
        return (ROOT / name).read_text(encoding="utf-8")

    def test_the_words_stand_in_the_scripts(self):
        for name, words in (("ffb/scffb/service.py", ['print("scffb: no service is running")', '"stream_why": self.stream_why']),
                            ("ffb/scffb/moza.py", ['0: "force_feedback"', '"integrated"', '"telemetry"', 'out["ffb_on"]']),
                            ("ffb/scffb/probe.py", ['result["sdk"] = _read_base', 'out["info"] = mb.open()']),
                            ("dashboard/scdash.py", ['print("Wrote %s" % path)', 'print("Could not write %s (%s)." % (path, e))',
                                                     'print("Running: pid %d, http://127.0.0.1:%d/, up', '"  Autostart %s"',
                                                     'print("  Log       %s (', 'print("  Telemetry %s"', "        return 3",
                                                     "print('The task named \"%s\" is not removed: %s."]),
                            ("tools/guide_window.py", ['print("Wrote %s" % path)',
                                                       'print("Could not write %s (%s)." % (path, e))', "    return 3"]),
                            ("tools/guide.py", ["print('Stale: %s' % (', '.join(stale) if stale else 'nothing'))", "        return 3",
                                                "'from build %s'", "print('  %-18s missing' % table)", "'STALE: '",
                                                "'the process list could not be read'"]),
                            ("tools/scguide/compile.py", ["'app data current, %d file(s)'"]),
                            ("scsdk/bridge/src/profile.rs", ['"passphrase": {"found": found'])):
            text = self.source(name)
            for word in words:
                with self.subTest(name=name, word=word):
                    self.assertIn(word, text)

    def test_every_state_of_the_service_has_an_answer(self):
        def value(name, wanted):
            for node in ast.parse(self.source(name)).body:
                if isinstance(node, ast.Assign) and wanted in [getattr(t, "id", None) for t in node.targets]:
                    return node.value
        says = {ast.literal_eval(k) for k in value("ffb/scffb/service.py", "SAYS").keys}
        self.assertEqual(says - {answer[:2] for answer in parts.FFB_ANSWERS}, {("ready", "internal error")})
        whys = ast.literal_eval(value("ffb/scffb/sources.py", "STREAM_WHYS")) + tuple(
            ast.literal_eval(value("ffb/scffb/sources.py", name)) for name in ("NO_BRIDGE", "NO_FOLDER"))
        self.assertEqual(set(whys), {third for _, _, third in parts.FFB_ANSWERS} - {""})

    def cli(self):
        """dashboard/scdash.py itself: the words Setup reads out of its `status`."""
        sys.path.insert(0, str(ROOT / "dashboard"))
        try:
            spec = importlib.util.spec_from_file_location("scdash_cli_for_the_installer", ROOT / "dashboard" / "scdash.py")
            cli = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cli)
        finally:
            sys.path.pop(0)
        return cli

    def test_the_dashboards_own_words_with_the_game_off(self):
        """What a new PC's `status` says of the stream and the bridge, and the four states of its log."""
        cli = self.cli()
        said = cli._telemetry_words({"condition": "idle", "reader": {"bridge": {"state": "idle", "reason": "game not running",
                                     "frames": 0, "exits": 0}}}).split("\n")
        self.assertEqual((said[0], said[-1]), (GAME_OFF, "  Bridge    " + BRIDGE_OFF))
        self.assertTrue(all(line.startswith(parts.NO_GAME_YET) for line in (GAME_OFF, BRIDGE_OFF)))
        states = set(re.findall(r'return "(\w+)"', self.source("dashboard/scdash/tail.py")))
        self.assertEqual(states, {"missing", "waiting", "idle", "read"})
        self.assertIn('print("  Log       %s (%s, at byte %s)"', self.source("dashboard/scdash.py"))
        for state in states:
            self.assertTrue(parts.log_words("C:\\x\\Game.log (%s, at byte 0)" % state), state)

    def test_the_dashboards_own_words_for_its_start(self):
        cli = self.cli()
        task = {"installed": True, "how": "task", "name": "SC Dashboard", "registered": True, "problems": [],
                "installed_at": "2026-12-28T19:00:00Z", "shortcut": "C:\\x\\SC Dashboard.lnk"}
        for change, kind in (({}, "task"), ({"installed_at": None}, "task"), ({"how": "startup"}, "startup"),
                             ({"installed": False}, None), ({"registered": False, "problems": ["x"]}, None),
                             ({"problems": ["the task points at a Python that is no longer there"]}, None),
                             ({"registered": None, "scheduler_note": "the scheduler could not be asked: x"}, None),
                             ({"how": "startup", "problems": ["the Startup shortcut is gone"]}, None)):
            line = cli._autostart_words(dict(task, **change), lambda t: "Dec 28, 11:00 AM")
            self.assertEqual(parts.signin_of({"Autostart": line}), kind, line)
        self.assertEqual(cli._autostart_words(task, lambda t: "Dec 28, 11:00 AM"), TASK_LINE)


if __name__ == "__main__":
    unittest.main()
