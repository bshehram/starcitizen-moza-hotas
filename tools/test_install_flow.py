"""Tests for tools/scinstall/flow.py: whole runs of the installer (plan T1194, sections 7, 8.4 and 14).

    python tools/test_install_flow.py              compare each run's window with its transcript
    python tools/test_install_flow.py --write      write the transcripts again after a deliberate change; then read them

`install_fixture/transcripts/` holds what the person sees and types, whole, a file a case of `CASES`. The PC is
`install_test_support.FakeWorld`; the steps are `Steps` below, which keep the steps' contract and write down each call.
The home's own copy (`install.py --continue`) runs in the same process.
"""
import json
import sys
import unittest

import install
from install_test_support import (FIXTURE, GB, LAUNCHER_LOG, LIVE, LOCAL, PY, SOURCE, USB, FakeWorld, launched,
                                  stock_pc)
from scinstall import flow, home, screens, state
from scinstall.checks import result
from scinstall.parts import STEPS
from scinstall.world import DryWorld, Ran

TRANSCRIPTS = FIXTURE / "transcripts"
HOME = LOCAL + "\\Programs\\starcitizen-moza-hotas"
SETUP = LOCAL + "\\starcitizen-moza-hotas\\setup"
CHECK = "python -X utf8 %s\\tools\\scsdk.py check"
NOT_BUILT = {CHECK % SOURCE: [0, "scsdk: bridge: not built"], CHECK % HOME: [0, "scsdk: bridge: not built"]}
NO_TOOLS = {"files": {LOCAL + "\\Microsoft\\WinGet\\Links\\protoc.exe": None,
                      "C:\\Users\\example\\.cargo\\bin\\cargo.exe": None,
                      "C:\\Program Files (x86)\\Windows Kits\\10\\Lib\\10.0.26100.0\\um\\x64\\kernel32.lib": None},
            "runs": NOT_BUILT}
NO_MOZA = {"reg": {"HKLM\\SYSTEM\\CurrentControlSet\\Enum\\USB\\VID_346E&PID_1002\\1": None,
                   "HKLM\\SYSTEM\\CurrentControlSet\\Enum\\USB\\VID_346E&PID_1101\\1": None}}
AB6, AB9, MTQ = (USB + "VID_346E&PID_%s\\1" % one for one in ("1002", "1000", "1101"))
AB9_NO_AB6 = {"reg": {AB6: None, AB9: {}}}
PTU = "D:\\RSI\\StarCitizen\\PTU"
TWO_GAMES = {LAUNCHER_LOG: launched("LIVE", LIVE) + launched("PTU", PTU, 2), PTU + "\\Data.p4k": ""}
NO_GAME = {LAUNCHER_LOG: None, LIVE + "\\Data.p4k": None, LIVE + "\\Game.log": None}


class PowerCut(BaseException):
    """The PC is off: nothing after this runs."""


class PC(FakeWorld):
    """The fake PC, with the home's own copy of the installer in it."""

    steps = None

    def read_line(self, prompt):
        return super().read_line(prompt.rstrip(" "))

    def run(self, args, timeout, env=None, attached=False, changes=True, cwd=None, on_line=None):
        if "--continue" in args:
            self.ran.append(" ".join(args))
            if not self.is_file(args[3]):
                return Ran(2, "", "")                  # as Python answers for a script that is not there
            code = go(self, self.steps, HOME, resumed=True, answers={} if "--answers" in args else None)
            return Ran(code, "", "")
        return super().run(args, timeout, env, attached, changes, cwd, on_line)


class Steps:
    """Every step is done at once, but for `say`: {step: result, or a list with one for each try}."""

    def __init__(self, say=None, cut=None, data=160_000_000, newer=None, rows=None, windows=None):
        self.say, self.cut, self.data, self.newer, self.rows = dict(say or {}), cut, data, newer, dict(rows or {})
        self.calls, self.windows, self.whole = [], windows, True

    def setup_folder(self, world):
        return SETUP

    def data_size(self, world, record, options):
        return self.data

    def windows_folder(self, world, record, options):
        return self.windows

    def folder_size(self, world, folder):
        return 40_000_000

    def whole_setup(self, world, record):
        return self.whole and world.is_file(HOME + "\\tools\\install.py")

    def restore(self, world, record, options):
        self.restored_from = options["source"]
        return self._give("U2", world)

    def _give(self, step, world, **fields):
        self.calls.append(step)
        if step == self.cut:
            self.cut = None
            raise PowerCut
        given = self.say.get(step)
        if isinstance(given, list):
            given = given.pop(0) if len(given) > 1 else given[0]
        if isinstance(given, Exception):
            raise given
        return given or result(step, True, None, "done", **fields)

    def run(self, step, world, record, options):
        if step == "H1" and step != self.cut:
            self.pc.files[(HOME + "\\tools\\install.py").lower()] = (HOME + "\\tools\\install.py", b"")
        return self._give(step, world)

    def undo(self, world, record, options, part):
        return self._give("O." + part, world)

    def remove(self, world, record, options, parts, keep_data):
        self.kept = keep_data
        return self._give("R." + (parts[0] if parts else "all"), world, left=["Your settings stay."] if keep_data and not parts else [])

    def update_needed(self, world, record, options):
        return self.newer or result("update", True, None, "", newer=False)

    def update(self, world, record, options):
        return self._give("U1", world, stopped=["dashboard"], rebuild_bridge=False, kept=["MOZA.xml"])

    def checks(self, world, record, options):
        self.calls.append("Z2")
        built = record["bridge"] == "built"
        rows = [("bridge", "The bridge", built, "built" if built else "not built, as you chose"),
                ("telemetry", "The game", False, "Game Telemetry is off"),
                ("cockpit", "MOZA Cockpit", True, "set as force feedback needs it"),
                ("ffb", "Force feedback", True, "The game is not running. Start the game."),
                ("dashboard", "SC Dashboard", True, "running: http://127.0.0.1:47826/"),
                ("guide", "SC Guide", True, "current"),
                ("bindings", "The bindings", False, "not loaded yet, or loaded and changed since")]
        rows = [row for row in rows if built or row[0] != "telemetry"]
        chosen = {part for part, taken in record["parts"].items() if taken}
        extra = {"bridge": {"ffb", "dashboard"}, "telemetry": {"ffb", "dashboard"}, "cockpit": {"ffb"}}
        out = []
        for need, name, ok, says in rows:
            if chosen & extra.get(need, {need}):
                ok, says, *more = self.rows.get(need, (ok, says))
                out.append(result(need, ok, says, **dict({"label": name, "says": says, "known": True,
                                                          "waiting": "telemetry" if need == "ffb" else None}, **dict(*more))))
        return out


def failed(step, sentence, detail="", cause=None, **fields):
    return result(step, False, None, detail, sentence, cause=cause or sentence, **fields)


def go(world, steps, source=SOURCE, dry=False, **ways):
    world.steps, steps.pc = steps, world
    log = state.Log(world, SETUP, dry)
    inside = state.LoggedWorld(world, log)
    return flow.run(DryWorld(inside) if dry else inside, log, steps, source, **ways)


def a_pc(keys=(), **changes):
    env = {"USERNAME": "example", "COMPUTERNAME": "DESK-1"}
    return PC(stock_pc(env=env, keys=list(keys), **changes))


def installed(parts=("dashboard", "guide"), **known):
    """A PC's files with a finished run in them."""
    record = state.new_record(home=HOME, python=PY, live=LIVE, channel="LIVE", bridge="declined", finished=True,
                              date="2026-12-28T10:00:00-08:00", parts={p: True for p in parts},
                              autostart={"dashboard": True}, installed_by_setup=["Python.Python.3.15"])
    record.update(known)
    return {SETUP + "\\state.json": json.dumps(record), HOME + "\\tools\\install.py": ""}


def played(world, steps, **ways):
    """One run, as a transcript."""
    code = go(world, steps, **ways)
    return "\n".join(world.printed + ["", "(exit code %d; steps: %s)" % (code, " ".join(steps.calls) or "none")]) + "\n"


W0_RUST = failed("B1", "W0", program="Rust", address="rustup.rs")
WINGET_FAILED = failed("B1", "S12", "winget ended with 0x8A150008")
FOREIGN = dict(result("M1", True, None, "another MOZA.xml", skipped=True), sentence="again.foreign_profile")
ANOTHER = {"bindings": (False, "another MOZA.xml is there", {"copy": "changed"})}
ALL_WELL = {"telemetry": (True, "Game Telemetry is on"), "bindings": (True, "the game holds the profile", {"copy": "same"})}
PROGRAM = "%USERPROFILE%\\AppData\\Local\\Programs\\starcitizen-moza-hotas\\"
LOST = dict(result("U2", True, None, "2 missing or damaged", skipped=True, left=[
    screens.render("repair.gone", path=PROGRAM + name) for name in ("README.md", "tools\\guide.py")]), sentence="repair.lost")
PUT_BACK = result("U2", True, None, "1 put back, 1 changed", left=[
    screens.render("repair.back", path=PROGRAM + "tools\\guide.py"),
    screens.render("left.changed", path=PROGRAM + "MOZA.xml"), screens.render("repair.changed")])
NOT_NEWER = dict(result("update", True, None, "", newer=False, installed="Dec 28, 2026", offered="Dec 28, 2026"),
                 sentence="again.not_newer")


def cut_off_removal(**known):
    """What is left when a removal was cut off after the home's own Setup went."""
    files = installed(finished=False, steps=["O.dashboard", "R.all"], steps_done=["O.dashboard"], **known)
    del files[HOME + "\\tools\\install.py"]
    return files


CASES = {
    "stock-all-four": lambda: played(a_pc(["", "", "", "", "", "", "", ""], **NO_TOOLS), Steps()),
    "no-moza-gear": lambda: played(a_pc(["", "", "", "", "", ""], **NO_MOZA, runs=NOT_BUILT), Steps()),
    "ab9-no-ab6": lambda: played(a_pc([""] * 8, **AB9_NO_AB6, runs=NOT_BUILT), Steps()),
    "no-winget": lambda: played(a_pc(["", "", "", "", "", "", "s", ""], files={
        **NO_TOOLS["files"], LOCAL + "\\Microsoft\\WindowsApps\\winget.exe": None}, runs=NOT_BUILT),
        Steps({"B1": W0_RUST})),
    "winget-fails-then-retry": lambda: played(a_pc(["", "", "", "", "", "", "", ""], **NO_TOOLS),
                                              Steps({"B1": [WINGET_FAILED, result("B1", True)]})),
    "build-tools-refused": lambda: played(a_pc(["", "", "", "", "", "", "s"], **NO_TOOLS), Steps(
        {"B3": failed("B3", "S5")})),
    "game-running": lambda: played(a_pc(["2 3", "y", "", "", "", "", "s"], processes=["starcitizen.exe"],
                                        runs=NOT_BUILT),
                                   Steps({"B4": [failed("B4", "S6", cause="game_running"), result("B4", True)],
                                          "G1": failed("G1", "S6", cause="game_running")})),
    "too-little-disk": lambda: played(a_pc(free={"C:": GB // 2}), Steps()),
    "smart-app-control": lambda: played(a_pc(["", "", "", "", "", ""], runs=NOT_BUILT, reg={
        "HKLM\\SYSTEM\\CurrentControlSet\\Control\\CI\\Policy": {"VerifiedAndReputablePolicyState": 1}}), Steps()),
    "no-room-for-the-tools": lambda: played(a_pc(["1 2", "", "", "", ""], free={"C:": 5 * GB}, **NO_TOOLS), Steps()),
    "two-game-folders": lambda: played(a_pc(["3", "2", "", "", ""], files=TWO_GAMES), Steps()),
    "no-game-found": lambda: played(a_pc(["3", "C:\\Games", ""], files=NO_GAME, dirs=[]), Steps()),
    "foreign-profile": lambda: played(a_pc(["4", ""]), Steps({"M1": FOREIGN}, rows=ANOTHER)),
    "quit-in-the-middle": lambda: played(a_pc(["3", "", "", "q"]), Steps({"G1": failed("G1", "S6", cause="game_running")})),
    "in-place": lambda: played(a_pc(["3", "n", ""], files={SOURCE + "\\.git": ""}), Steps()),
    "again-check": lambda: played(a_pc([""], files=installed(("dashboard", "guide", "bindings"), bridge="built")),
                                  Steps(), source=HOME),
    "again-check-all-well": lambda: played(a_pc([""], files=installed(("ffb", "dashboard", "bindings"), bridge="built",
                                                                      joystick="off")), Steps(rows=ALL_WELL), source=HOME),
    "again-another-home": lambda: played(a_pc(["q"], files=installed()), Steps(), home="D:\\SC MOZA"),
    "again-change": lambda: played(a_pc(["2", "3 4", "", "", ""], files=installed()), Steps(), source=HOME),
    "again-repair": lambda: played(a_pc(["3", "", ""], files=installed()), Steps(), source=HOME),
    "again-remove": lambda: played(a_pc(["4", "y", "", ""], files=installed()), Steps(), source=HOME),
    "again-remove-everything": lambda: played(
        a_pc(["4", "y", "d", ""], files=installed(("ffb", "dashboard", "guide", "bindings"), bridge="built")),
        Steps(windows=LOCAL + "\\scdash"), source=HOME),
    "again-remove-cut-off": lambda: played(a_pc(["", ""], files=cut_off_removal()), Steps()),
    "again-repair-damaged": lambda: played(a_pc(["3", "", ""], files=installed()), Steps({"U2": LOST}), source=HOME),
    "again-repair-from-a-download": lambda: played(a_pc(["3", "", ""], files=installed()), Steps(
        {"U2": PUT_BACK}, newer=NOT_NEWER)),
    "again-update": lambda: played(a_pc(["", ""], files=installed(("dashboard", "guide", "bindings"))), Steps(newer=result(
        "update", True, None, "", newer=True, offered="Dec 28", installed="Dec 20"))),
}


class Transcripts(unittest.TestCase):
    maxDiff = None


def _case(name):
    def test(self):
        self.assertEqual((TRANSCRIPTS / (name + ".txt")).read_text(encoding="utf-8"), CASES[name]())
    return test


for _name in CASES:
    setattr(Transcripts, "test_" + _name.replace("-", "_"), _case(_name))


class Rules(unittest.TestCase):
    def changes_of(self, world):
        return [(how, what) for how, what in world.changed if "\\logs" not in what]

    def test_nothing_changes_before_the_last_yes(self):
        for keys, code in ((["", "", "", "n"], 3), (["q"], 3), (["", "Q"], 3), ([], 3), (["2 3", "n", "", "n"], 3)):
            with self.subTest(keys):
                world, steps = a_pc(keys), Steps()
                self.assertEqual(code, go(world, steps))
                self.assertEqual([], [c for c in self.changes_of(world) if "write-test" not in c[1]])
                self.assertEqual([], steps.calls)

    def test_a_run_cut_off_after_each_step_goes_on(self):
        whole = Steps()
        world = a_pc([""] * 8, **NO_TOOLS)
        self.assertEqual(0, go(world, whole))
        for at, step in enumerate(whole.calls):
            if step == "Z2":
                continue
            with self.subTest(step):
                steps, world = Steps(cut=step), a_pc([""] * 9, **NO_TOOLS)
                with self.assertRaises(PowerCut):
                    go(world, steps)
                before = len(world.printed)
                self.assertEqual(0, go(world, steps))
                self.assertIn("Setup was not finished on Dec 28. Go on from there? [Y/n]",
                              " ".join(world.printed[before:before + 1]))
                self.assertEqual(whole.calls[:at + 1] + whole.calls[at:], steps.calls)
                self.assertTrue(state.load(world, SETUP)["finished"])

    def test_a_copy_cut_off_in_the_middle_goes_on(self):
        """With the real H1 of `home.py`: what a cut-off copy left is not another program's folder."""
        names = ("README.md", "tools\\install.py", "tools\\guide.py", "MOZA.xml")
        files, cuts = {SOURCE + "\\" + name: name for name in names}, 0
        for cut in range(1, 9):
            with self.subTest(cut):
                world, steps = a_pc(["3", "", "", ""], files=files), Steps()
                steps.run = lambda step, world, record, options, fake=steps.run: (
                    home.copy_program(world, record, options) if step == "H1" else fake(step, world, record, options))
                write, left = world.write_bytes, [cut]

                def write_bytes(path, data, new=False, flush=False):
                    if path.lower().startswith(HOME.lower()) or path.lower().endswith("manifest.json"):
                        left[0] -= 1
                        if left[0] == 0:
                            raise PowerCut
                    write(path, data, new)

                world.write_bytes = write_bytes
                try:
                    code = go(world, steps)
                except PowerCut:
                    cuts += 1
                    world.script["keys"] = ["", "", ""]
                    code = go(world, steps)
                self.assertEqual(0, code, "\n".join(world.printed[-12:]))
                for name in files:
                    self.assertEqual(files[name].encode(), world.read_bytes(name.replace(SOURCE, HOME)))
        self.assertGreaterEqual(cuts, 4)

    def test_the_bindings_are_offered_only_with_both_devices(self):
        for gone, default in (("1101", "[1 2 3]"), ("1002", "[2 3]")):
            world = a_pc(["q"], reg={"HKLM\\SYSTEM\\CurrentControlSet\\Enum\\USB\\VID_346E&PID_%s\\1" % gone: None})
            go(world, Steps())
            self.assertIn(default + " q", world.printed)

    def test_force_feedback_is_offered_with_either_base(self):
        """Part 1's default and its note go by the AB6 or the AB9, the bindings' by the AB6 and the MTQ alone; what is
        said when all four are taken (plan T1220, R-I3 and R-I4)."""
        no_ab6, no_mtq, no_ab6_4 = (screens.TEXTS["Q1." + one] for one in ("no_ab6", "no_mtq", "no_ab6_4"))
        ab9, anyway1, anyway4 = (screens.render("Q1." + one) for one in ("ab9", "anyway1", "anyway4"))
        for there, default, note1, note4, said in (
                ((AB9, MTQ), "1 2 3", "", no_ab6_4, (ab9, anyway4)), ((AB9,), "1 2 3", "", no_mtq, (ab9, anyway4)),
                ((AB6, AB9, MTQ), "1 2 3 4", "", "", ()), ((AB6, AB9), "1 2 3", "", no_mtq, (anyway4,)),
                ((AB6, MTQ), "1 2 3 4", "", "", ()), ((AB6,), "1 2 3", "", no_mtq, (anyway4,)),
                ((MTQ,), "2 3", no_ab6, no_ab6_4, (anyway1, anyway4)), ((), "2 3", no_ab6, no_mtq, (anyway1, anyway4))):
            with self.subTest(there):
                world = a_pc(["A", "q"], reg={one: {} if one in there else None for one in (AB6, AB9, MTQ)})
                go(world, Steps())
                text = "\n".join(world.printed)
                self.assertIn(screens.render("Q1", note1=note1, note4=note4, default=default) + " A\n", text)
                self.assertEqual(said, tuple(one for one in (ab9, anyway1, anyway4) if one in text))
                self.assertLessEqual(text.count("AB9 was seen"), 1)

    def test_a_part_that_is_there_gets_no_word_about_its_base(self):
        world = a_pc(["2", "1 2", "q"], files=installed(("ffb", "dashboard"), bridge="built"), **AB9_NO_AB6)
        go(world, Steps(), HOME)
        self.assertIn("[1 2] 1 2", world.printed)
        self.assertNotIn("was seen.", "\n".join(world.printed))

    def test_the_real_joystick_step_goes_by_the_ab6(self):
        """D1 looks for itself. The dashboard's check expects the AB6: an AB9 beside the MTQ does not keep it on (R-I4)."""
        for base, off in ((AB9, True), (AB6, False)):
            world = a_pc(reg={AB6: None, AB9: None, MTQ: {}, base: {}})
            done = STEPS["D1"](world, {}, {"repo": HOME, "python": PY})
            self.assertEqual((True, off), (done["ok"], done["fields"]["off"]))
            self.assertEqual(off, world.is_file(HOME + "\\dashboard\\data\\config.json"))

    def test_a_home_that_was_deleted_is_made_again(self):
        record = {"finished": False, "steps": ["H1", "Z1", "G1", "Z2"], "steps_done": ["H1", "Z1"]}
        files = installed(("guide",), **record)
        del files[HOME + "\\tools\\install.py"]
        world, steps = a_pc(["", ""], files=files), Steps()
        self.assertEqual(0, go(world, steps))
        self.assertEqual(["H1", "Z1", "G1", "Z2"], steps.calls)

    def test_check_says_what_to_do_about_what_is_open(self):
        """W5's steps after *Check*, only the open ones; what could not be told, and what is no step, is not there."""
        telemetry, cockpit, load = 'Options, then "Comms, FOIP', "In MOZA Cockpit: on the AB6", "Then Load, pick MOZA"
        parts, later = ("ffb", "dashboard", "bindings"), (False, "checked when the game is closed", {"known": False})
        for rows, shown in ((ALL_WELL, ()), (dict(ALL_WELL, telemetry=(False, "off")), (telemetry,)),
                            (dict(ALL_WELL, cockpit=(False, "Spring is at zero")), (cockpit,)),
                            (dict(ALL_WELL, cockpit=later), ()),
                            (dict(ALL_WELL, bindings=(False, "not loaded", {"copy": "same"})), (load,)),
                            (dict(ALL_WELL, **ANOTHER), ()),
                            (dict(ALL_WELL, bindings=(False, "not there", {"copy": "missing"})), ()),
                            ({"cockpit": (False, "Spring is at zero")}, (telemetry, cockpit, load))):
            with self.subTest(rows=rows):
                world = a_pc([""], files=installed(parts, bridge="built", joystick="off"))
                self.assertEqual(0, go(world, Steps(rows=rows), HOME))
                text = "\n".join(world.printed).split("What I found:")[1]
                self.assertEqual(shown, tuple(one for one in (telemetry, cockpit, load) if one in text))
                self.assertEqual(bool(shown), "only you can do" in text)
                self.assertNotIn("Good to know", text)

    def test_the_step_in_cockpit_names_the_base_that_is_there(self):
        """After *Check*, which asks no question, and after a run; the AB6 when both are there (plan T1220, R-I5)."""
        no = {"cockpit": (False, "Spring is at zero")}
        for there, base in (((AB9,), "AB9"), ((AB6, AB9), "AB6"), ((AB6,), "AB6"), ((), "AB6")):
            for keys, checking in (([""], True), (["3", "", "", ""], False)):
                with self.subTest(there=there, checking=checking):
                    world = a_pc(keys, files=installed(("ffb",), bridge="built"),
                                 reg={one: {} if one in there else None for one in (AB6, AB9, MTQ)})
                    self.assertEqual(0, go(world, Steps(rows=no), HOME))
                    text = "\n".join(world.printed)
                    self.assertIn("In MOZA Cockpit: on the %s, force feedback mode" % base, text)
                    self.assertEqual(1, text.count("In MOZA Cockpit: on the"))

    def test_load_moza_is_not_said_beside_another_one(self):
        """Not after a run, nor in a dry run, which has no final check."""
        for dry in (False, True):
            world = a_pc(["4", "", ""])
            go(world, Steps({"M1": FOREIGN}, rows=ANOTHER), dry=dry)
            text = " ".join(" ".join(world.printed).split())
            self.assertNotIn("pick MOZA", text)
            self.assertIn("left out: another MOZA.xml is in the game's folder. To use mine: move that one away, then run "
                          "Setup, Repair", text)

    def test_a_removal_that_failed_waits_for_enter_when_its_install_cmd_is_gone(self):
        """Install.cmd keeps the window open after a failure, and *Remove* has deleted it by then."""
        busy = {"R.all": failed("R.all", "S12", "in use")}
        for there, asked in ((False, 1), (True, 0)):
            files = dict(installed(), **({HOME + "\\Install.cmd": ""} if there else {}))
            for keys, code in ((["4", "y", "", "r", "s", ""], 1), (["4", "y", "", "q", ""], 3)):
                world = a_pc(keys, files=files)
                self.assertEqual(code, go(world, Steps(busy), HOME))
                self.assertEqual(asked, "\n".join(world.printed).count("Press Enter to close."), (there, keys))

    def test_the_end_does_not_ask_for_what_is_done(self):
        """After a *Repair* with everything loaded and switched on: no step, and the bindings are not "to load"."""
        for rows, says in ((ALL_WELL, "the game has loaded them"), ({}, "load it when you like")):
            world = a_pc(["3", "", ""], files=installed(("dashboard", "bindings"), bridge="built"))
            self.assertEqual(0, go(world, Steps(rows=rows), HOME))
            text = "\n".join(world.printed)
            self.assertIn("  The bindings     ", text)
            self.assertIn(says, text)
            self.assertEqual(rows is ALL_WELL, "only you can do" not in text)

    def test_an_update_brings_the_guide_up_to_date(self):
        newer = result("update", True, None, "", newer=True, offered="Dec 28", installed="Dec 20")
        for parts, wanted in ((("guide",), ["U1", "G1", "G2", "Z2"]), (("dashboard",), ["U1", "D3", "Z2"])):
            steps = Steps(newer=newer)
            self.assertEqual(0, go(a_pc(["", ""], files=installed(parts)), steps))
            self.assertEqual(wanted, steps.calls)

    def test_repair_copies_and_updates_nothing(self):
        """Only the copy (H1) and the update (U1) can put a `.new` beside a changed file."""
        steps = Steps()
        self.assertEqual(0, go(a_pc(["3", "", ""], files=installed()), steps, HOME))
        self.assertEqual(set(), {"H1", "U1"} & set(steps.calls))

    def test_the_chosen_game_folder_is_the_one_that_is_used(self):
        for keys, live, channel in ((["3", "", "", "", ""], LIVE, "LIVE"), (["3", "2", "", "", ""], PTU, "PTU")):
            world = a_pc(keys, files=TWO_GAMES)
            self.assertEqual(0, go(world, Steps()))
            record = state.load(world, SETUP)
            self.assertEqual((live, channel), (record["live"], record["channel"]))
        typed = LIVE.replace("C:", "E:")
        world = a_pc(["3", '"%s\\"' % typed, "", "", ""], files=dict(NO_GAME, **{typed + "\\Data.p4k": ""}), dirs=[])
        self.assertEqual(0, go(world, Steps()))
        self.assertEqual((typed, "LIVE"), tuple(state.load(world, SETUP)[key] for key in ("live", "channel")))

    def test_too_little_room_for_the_tools_leaves_only_the_bridge_out(self):
        """The tools go on Windows' drive, so another home is no way out, and the parts without the bridge go on."""
        for parts, asks, said, steps_wanted in (
                ("1 2", 5, "I leave force feedback out", "H1 Z1 H2 D2 D3 D4 Z2"),
                ("2", 5, "The dashboard works without ship readings.", "H1 Z1 H2 D2 D3 D4 Z2")):
            world, steps = a_pc([parts, "y"] + [""] * asks, free={"C:": 5 * GB}, **NO_TOOLS), Steps()
            self.assertEqual(0, go(world, steps))
            text = " ".join(" ".join(world.printed).split())
            self.assertIn("need about 8 GB free on C:, and there is 5 GB.", text)
            self.assertIn(said, text)
            self.assertEqual(steps_wanted, " ".join(steps.calls))
            self.assertEqual("declined", state.load(world, SETUP)["bridge"])

    def test_another_home_than_the_recorded_one_moves_nothing(self):
        world, steps = a_pc(["", ""], files=installed()), Steps()
        self.assertEqual(0, go(world, steps, home="D:\\SC MOZA"))
        self.assertIn("Remove first", " ".join(world.printed))
        self.assertEqual(HOME, state.load(world, SETUP)["home"])
        self.assertEqual((["Z2"], []), (steps.calls, self.changes_of(world)))

    def test_a_removal_takes_a_y_and_enter_takes_nothing(self):
        for key in ("", "n", "q"):                     # the Enters after it are for a question that must not come
            world, steps = a_pc(["4", key, "", ""], files=installed()), Steps()
            self.assertEqual(3, go(world, steps, HOME))
            self.assertEqual(([], []), (self.changes_of(world), steps.calls))
        self.assertIn("Remove these? [y/N]", " ".join(world.printed))

    def test_the_data_stays_on_enter(self):
        for key, kept in (("", True), ("k", True), ("d", False)):
            steps = Steps()
            self.assertEqual(0, go(a_pc(["4", "y", key, ""], files=installed()), steps, HOME))
            self.assertIs(kept, steps.kept)
        world, steps = a_pc(["4", "y", ""], files=installed()), Steps(data=0)        # nothing to ask about
        self.assertEqual(0, go(world, steps, HOME))
        self.assertIs(True, steps.kept)

    def test_the_question_about_the_data_names_everything_that_goes(self):
        for data, windows, bridge, size in ((160_000_000, LOCAL + "\\scdash", "built", "200 MB"), (0, LOCAL + "\\scdash",
                                            "declined", "40 MB"), (1_000_000, None, "declined", "1 MB")):
            world = a_pc(["4", "y", "q"], files=installed(bridge=bridge))
            go(world, Steps(data=data, windows=windows), HOME)
            text = " ".join(" ".join(world.printed).split()).split("Remove these?")[1]
            self.assertIn("Keep what the parts have written (%s)?" % size, text)
            self.assertEqual(bool(windows), "of the two windows, %USERPROFILE%\\AppData\\Local\\scdash" in text)
            self.assertEqual(bridge == "built", "the telemetry bridge that was built there" in text)

    def test_a_removal_is_never_handed_to_the_copy_it_deletes(self):
        """From a download: a new one, and one that was cut off before and after the home's own Setup went."""
        cut = installed(finished=False, steps=["O.dashboard", "R.all"], steps_done=[])
        for files, keys, calls in ((installed(), ["4", "y", "", ""], ["O.dashboard", "R.all"]),
                                   (cut, ["", ""], ["O.dashboard", "R.all"]), (cut_off_removal(), ["", ""], ["R.all"])):
            for source in (SOURCE, HOME):
                world, steps = a_pc(keys, files=files), Steps()
                self.assertEqual(0, go(world, steps, source))
                self.assertEqual(calls, steps.calls)
                self.assertEqual([], [one for one in world.ran if "--continue" in one])
                self.assertFalse(world.is_file(SETUP + "\\state.json"))

    def test_the_answer_no_to_a_cut_off_removal(self):
        """The rest of it is not done, and what is there can be set up again."""
        world, steps = a_pc(["n", "3", "", ""], files=installed(finished=False, steps=["O.dashboard", "R.all"])), Steps()
        self.assertEqual(0, go(world, steps, HOME))
        self.assertNotIn("R.all", steps.calls)
        world, steps = a_pc(["n", "q"], files=cut_off_removal()), Steps()
        self.assertEqual(3, go(world, steps))
        self.assertEqual([], steps.calls)
        self.assertNotIn("4. Remove", "\n".join(world.printed))                  # no program there: the first run's questions

    def test_a_home_whose_own_setup_is_damaged_is_not_handed_to(self):
        """The download does the work itself: the ways of the menu, and the rest of a run that was cut off."""
        rest = installed(finished=False, steps=["U2", "Z1", "D3", "Z2"], steps_done=["U2", "Z1"])
        for files, keys, calls in ((installed(), ["3", "", ""], "U2 Z1 H2 D2 D3 D4 G1 G2 G3 Z2"),
                                   (rest, ["", ""], "D3 Z2")):
            for whole in (True, False):
                world, steps = a_pc(keys, files=files), Steps()
                steps.whole = whole
                self.assertEqual(0, go(world, steps))
                self.assertEqual(calls, " ".join(steps.calls))
                self.assertEqual(whole, any("--continue" in one for one in world.ran))

    def test_a_repair_that_was_cut_off_and_the_program_deleted_since(self):
        files = installed(finished=False, steps=["U2", "Z1", "D3", "Z2"], steps_done=["U2"])
        del files[HOME + "\\tools\\install.py"]
        world, steps = a_pc(["2", "", "", "", "", ""], files=files), Steps()
        self.assertEqual(0, go(world, steps))
        self.assertEqual("H1", steps.calls[0])
        self.assertNotIn("Go on from there", " ".join(world.printed))

    def test_repair_looks_in_the_copy_that_was_started(self):
        """Also when that copy is no newer, or the person did not want its update."""
        newer = result("update", True, None, "", newer=True, offered="Dec 28", installed="Dec 20")
        for given, keys in ((NOT_NEWER, ["3", "", ""]), (newer, ["n", "3", "", ""])):
            steps = Steps(newer=given)
            self.assertEqual(0, go(a_pc(keys, files=installed()), steps))
            self.assertEqual(("U2", SOURCE), (steps.calls[0], steps.restored_from))
        steps = Steps({"U2": LOST})
        world = a_pc(["3", "", ""], files=installed())
        self.assertEqual(1, go(world, steps, HOME))                                        # and the end says it again
        self.assertIn("The program some of its files are missing or damaged. Download the ZIP again",
                      " ".join(" ".join(world.printed).split()))
        steps = Steps()
        clone = {**installed(mode="in-place"), HOME + "\\.git": ""}
        self.assertEqual(0, go(a_pc(["3", "", ""], files=clone), steps, HOME))
        self.assertNotIn("U2", steps.calls)

    def test_what_a_step_notes_is_saved_before_it_goes_on(self):
        world, steps = a_pc(["3", "", "", ""]), Steps()

        def run(step, world, record, options, fake=steps.run):
            if step == "H2":
                options["note"]({"pending": {"env": {"SCDASH_LIVE": LIVE}}})
                raise PowerCut
            return fake(step, world, record, options)

        steps.run = run
        with self.assertRaises(PowerCut):
            go(world, steps)
        self.assertEqual({"env": {"SCDASH_LIVE": LIVE}}, state.load(world, SETUP)["pending"])
        world.script["keys"] = ["n"] + ["q"]
        go(world, Steps())
        self.assertEqual({"env": {"SCDASH_LIVE": LIVE}}, state.new_record(state.load(world, SETUP))["pending"])

    def test_a_dry_run_of_the_program_itself_changes_nothing(self):
        """`install.py --dry-run` ties the world up: a step that changes something only says so."""
        answers = "C:\\Users\\example\\a.json"
        for args, code in ((["--dry-run", "--answers", answers], 0), (["--answers", answers], 0)):
            world, steps = a_pc(files={answers: '{"parts": ["guide"]}'}), Steps()
            world.steps, steps.pc = steps, world
            steps.run = lambda step, world, record, options: (world.write_bytes("C:\\Users\\example\\x.txt", b"x"),
                                                              result(step, True))[1]
            install.main(args, world, steps)
            self.assertEqual("--dry-run" not in args, bool(world.changed), args)
            self.assertEqual("--dry-run" in args, "would: write %USERPROFILE%\\x.txt (1 bytes)" in world.printed)

    def test_no_record_is_left_after_a_removal(self):
        world = a_pc(["4", "y", "", ""], files=installed())
        self.assertEqual(0, go(world, Steps(), HOME))
        self.assertFalse(world.is_file(SETUP + "\\state.json"))

    def test_a_second_run_changes_nothing_by_itself(self):
        world, steps = a_pc(["q"], files=installed()), Steps()
        self.assertEqual(3, go(world, steps, HOME))
        self.assertEqual(([], []), (self.changes_of(world), steps.calls))

    def test_an_answers_file(self):
        data = (FIXTURE / "answers" / "dashboard-guide.json").read_bytes()
        world, steps = a_pc(runs=NOT_BUILT), Steps()
        self.assertEqual(0, go(world, steps, answers=flow.read_answers(data), dry=True))
        self.assertEqual([], world.changed)
        self.assertIn("[1 2 3 4] 2 3", world.printed)
        self.assertEqual("H1 Z1 H2 D3 D4 G1 G2 G3".split(), steps.calls)      # and no final check: it opens the base
        for bad in (b"{", b"[]", b'{"part": []}', b'{"parts": ["x"]}', b'{"start": "maybe"}', b'{"desktop": "y"}'):
            with self.assertRaises(flow.BadAnswers):
                flow.read_answers(bad)

    def test_what_waits_for_the_game_is_what_repair_does(self):
        waits = {"B4": failed("B4", "S6", cause="game_running"), "G1": failed("G1", "S6", cause="game_running")}
        world, steps = a_pc(["2 3", "y", "", "", "", "s", "s"], runs=NOT_BUILT), Steps(waits)
        self.assertEqual(1, go(world, steps))
        steps, world.script["keys"] = Steps(), ["3", "", ""]
        self.assertEqual(0, go(world, steps, HOME))
        self.assertTrue({"B4", "D3", "G1", "G2", "G3"} <= set(steps.calls))

    def test_a_failure_with_nobody_there_is_tried_once_more(self):
        for cause in ("S12", "game_running"):
            world, steps = a_pc(), Steps({"G1": failed("G1", "S12", "no", cause=cause)})
            self.assertEqual(1, go(world, steps, answers={"parts": "3"}, answers_file="D:\\a.json"))
            self.assertEqual((2, 0), (steps.calls.count("G1"), steps.calls.count("G2")))

    def test_a_restart_stops_the_run_and_the_next_one_goes_on(self):
        again = result("B3", True, None, "", restart=True, cause="S13")
        world, steps = a_pc([""] * 9, **NO_TOOLS), Steps({"B3": again})
        self.assertEqual(1, go(world, steps))
        self.assertEqual("B3", steps.calls[-1])
        self.assertEqual(0, go(world, steps))
        self.assertEqual(1, steps.calls.count("B3"))

    def test_a_step_that_raises_is_a_failure(self):
        world, steps = a_pc(["3", "", "", "", "s"]), Steps({"G2": ValueError("no \"such\" thing")})
        self.assertEqual(1, go(world, steps))
        self.assertEqual(2, steps.calls.count("G2"))


class WhatItCosts(unittest.TestCase):
    """The sizes and times of Q3 and W3 against what one clean Windows took (Sandbox run b, Dec 28, 2026; T1210)."""
    TOOK = {"H1": (64, 0.1), "B1": (593 + 109, 8 / 60), "B2": (10, 3 / 60), "B3": (2008 + 1720 + 694, 145 / 60),
            "B4": (485, 90 / 60)}                      # MB, minutes

    def test_the_figures_are_what_was_measured(self):
        for step, (disk, minutes) in self.TOOK.items():
            with self.subTest(step):
                said, least, most = flow.COST[step]
                self.assertLess(abs(said - disk), max(10, disk * 0.05))
                self.assertLessEqual(least, max(1, round(minutes + 0.5)))
                self.assertGreater(most, minutes)

    def test_in_words(self):
        for steps, words in ((("B1", "B2", "B3", "B4"), ("6 GB", "5 to 40")), (("B1", "B4"), ("1.2 GB", "3 to 15")),
                             (("B3", "B4"), ("5 GB", "4 to 30")), (("B2", "B4"), ("510 MB", "2 to 10")),
                             (("H1", "B1", "B2", "B3", "B4", "D3", "G1"), ("6 GB", "10 to 45")), (("H1", "D3"), ("60 MB", "2"))):
            self.assertEqual(flow.cost(steps), words, steps)


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
        for case, play in CASES.items():
            (TRANSCRIPTS / (case + ".txt")).write_text(play(), encoding="utf-8", newline="\n")
    else:
        unittest.main()
