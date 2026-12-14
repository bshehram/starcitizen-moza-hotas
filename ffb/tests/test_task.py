"""The logon task (plan T693 stage T1; R19, R35): the definition, the scheduler seam, and `install`,
`uninstall` and `installed()` through a stand-in scheduler.

No test reaches the real scheduler. The fence (SCFFB_TEST, set by scffb_testlib on import) makes
every call raise when no stand-in is named; the tests here either prove that refusal or name a
stand-in, a Python script in a temporary folder (SCFFB_SCHTASKS as a JSON list), which records the
argument lists it was given and keeps a copy of each definition file it was handed. The definition's
temporary file is made in a temporary folder of the test's own (tempfile.tempdir), so a file left
behind would be seen."""
import ast
import getpass
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest import mock

import scffb_testlib as tl

from scffb import task  # noqa: E402

ROOT = tl.FFB.parent
DASHBOARD = ROOT / "dashboard"
if str(DASHBOARD) not in sys.path:
    sys.path.insert(0, str(DASHBOARD))

FAKE_SID = "S-1-5-21-1000-2000-3000-1001"
FAKE_PYW = r"C:\Py & <Co>\pythonw.exe"         # a path with spaces and XML's special characters
ARGUMENTS = "ffb\\scffb.py run --background --trace"
SID_RE = re.compile(r"S-1-\d+(?:-\d+)+")
Q = {"t": task.NS}

STUB = r'''
import json, os, shutil, sys, time
args = sys.argv[1:]
with open(os.environ["SCFFB_STUB_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\n")
if "/XML" in args:
    keep = os.environ["SCFFB_STUB_KEEP"]
    shutil.copyfile(args[args.index("/XML") + 1], os.path.join(keep, "%d.xml" % len(os.listdir(keep))))
time.sleep(float(os.environ.get("SCFFB_STUB_SLEEP") or 0))
sys.stdout.write(os.environ.get("SCFFB_STUB_SAY", ""))
codes = json.loads(os.environ.get("SCFFB_STUB_CODES") or "{}")
sys.exit(int(codes.get(args[0] if args else "", 0)))
'''


def load_entry():
    spec = importlib.util.spec_from_file_location("scffb_entry_task", str(tl.FFB / "scffb.py"))
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    return entry


ENTRY = load_entry()


def main(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = ENTRY.main(list(argv))
    return code, out.getvalue()


def dashboard_task_name():
    """The dashboard's task name, read from its module's text (never imported here)."""
    tree = ast.parse((DASHBOARD / "scdash" / "task.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "NAME" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("no NAME in the dashboard's task module")


class DefinitionChecks:
    """The six settings of the brief, and the action, read from a parsed definition."""

    def check_definition(self, root, user, command, workdir):
        self.assertEqual(root.tag, "{%s}Task" % task.NS)
        f = lambda path: root.find(path, Q)  # noqa: E731
        text = lambda path: (f(path).text if f(path) is not None else None)  # noqa: E731
        # 1. A logon trigger for the user's own account, repeating every five minutes with no end.
        self.assertEqual([c.tag for c in f("t:Triggers")], ["{%s}LogonTrigger" % task.NS])
        self.assertEqual(text("t:Triggers/t:LogonTrigger/t:UserId"), user)
        self.assertEqual(text("t:Triggers/t:LogonTrigger/t:Enabled"), "true")
        self.assertEqual(text("t:Triggers/t:LogonTrigger/t:Repetition/t:Interval"), "PT5M")
        self.assertIsNone(f("t:Triggers/t:LogonTrigger/t:Repetition/t:Duration"))
        self.assertEqual(text("t:Triggers/t:LogonTrigger/t:Repetition/t:StopAtDurationEnd"), "false")
        # 2. The same account, an interactive token, least privilege.
        self.assertEqual(len(root.findall("t:Principals/t:Principal", Q)), 1)
        self.assertEqual(text("t:Principals/t:Principal/t:UserId"), user)
        self.assertEqual(text("t:Principals/t:Principal/t:LogonType"), "InteractiveToken")
        self.assertEqual(text("t:Principals/t:Principal/t:RunLevel"), "LeastPrivilege")
        # 3. No execution time limit.
        self.assertEqual(text("t:Settings/t:ExecutionTimeLimit"), "PT0S")
        # 4. Both battery settings false.
        self.assertEqual(text("t:Settings/t:DisallowStartIfOnBatteries"), "false")
        self.assertEqual(text("t:Settings/t:StopIfGoingOnBatteries"), "false")
        # 5. IgnoreNew for a second instance.
        self.assertEqual(text("t:Settings/t:MultipleInstancesPolicy"), "IgnoreNew")
        self.assertEqual(text("t:Settings/t:Enabled"), "true")
        # 6. One action: pythonw.exe, the entry script relative to the repo root, the repo root.
        self.assertEqual([c.tag for c in f("t:Actions")], ["{%s}Exec" % task.NS])
        self.assertEqual(text("t:Actions/t:Exec/t:Command"), command)
        self.assertEqual(text("t:Actions/t:Exec/t:Arguments"), ARGUMENTS)
        self.assertEqual(text("t:Actions/t:Exec/t:WorkingDirectory"), workdir)


class Definition(DefinitionChecks, unittest.TestCase):

    def test_R35_definition_parses_and_holds_the_six_settings(self):
        workdir = r"C:\Program Files\R & D <x>\repo"
        xml_text = task.task_xml(FAKE_SID, FAKE_PYW, ARGUMENTS, workdir)
        self.assertTrue(xml_text.startswith('<?xml version="1.0" encoding="UTF-16"?>'))
        self.check_definition(ET.fromstring(xml_text.encode("utf-16")), FAKE_SID, FAKE_PYW, workdir)

    def test_every_value_is_escaped(self):
        hostile = "a</Command><Command>b & c"
        xml_text = task.task_xml(hostile, hostile, hostile, hostile, description=hostile)
        root = ET.fromstring(xml_text.encode("utf-16"))
        self.assertEqual(len(root.findall("t:Actions/t:Exec/t:Command", Q)), 1)
        for path in ("t:Actions/t:Exec/t:Command", "t:Actions/t:Exec/t:Arguments",
                     "t:Actions/t:Exec/t:WorkingDirectory", "t:Principals/t:Principal/t:UserId",
                     "t:Triggers/t:LogonTrigger/t:UserId", "t:RegistrationInfo/t:Description"):
            self.assertEqual(root.find(path, Q).text, hostile, path)

    def test_action_keeps_the_repo_path_out_of_the_arguments(self):
        root = Path(tempfile.gettempdir()) / "a folder with spaces"
        act = task.action(Path(FAKE_PYW), root)
        self.assertEqual(act, {"command": FAKE_PYW, "arguments": ARGUMENTS, "workdir": str(root.resolve())})
        self.assertEqual(task.action(Path(FAKE_PYW))["workdir"], str(ROOT.resolve()))

    def test_paths_the_task_cannot_carry_are_refused(self):
        for bad in ("C:\\50%\\pythonw.exe", "C:\\$(Arg0)\\pythonw.exe", "C:\\a\x01b\\pythonw.exe"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                task.action(Path(bad), ROOT)
            with self.assertRaises(ValueError, msg=repr(bad)):
                task.action(Path(FAKE_PYW), bad.replace("pythonw.exe", "repo"))

    def test_interpreter_is_pythonw_beside_the_running_python_or_none(self):
        folder = Path(tempfile.mkdtemp(prefix="scffb-task-test-"))
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "python.exe").write_bytes(b"")
        self.assertIsNone(task.interpreter(folder / "python.exe"))
        (folder / "pythonw.exe").write_bytes(b"")
        self.assertEqual(task.interpreter(folder / "python.exe"), folder / "pythonw.exe")

    def test_the_name_cannot_be_confused_with_the_dashboards(self):
        dash = dashboard_task_name()
        self.assertEqual(dash, "SC Dashboard")
        self.assertEqual(task.NAME, "scffb")
        mine, theirs = task.NAME.casefold(), dash.casefold()     # the scheduler's names ignore case
        self.assertNotEqual(mine, theirs)
        # The dashboard's other tasks are "SC Dashboard <8 hex digits>": neither name starts the other.
        self.assertFalse(mine.startswith(theirs) or theirs.startswith(mine))


class Seam(unittest.TestCase):
    """R19: with SCFFB_TEST set and no stand-in named, every call raises before anything is
    started or written."""

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.dict(os.environ, {task.TEST_ENV: "1"}))
        os.environ.pop(task.SCHTASKS_ENV, None)
        self.started = []
        record = lambda *a, **k: self.started.append((a, k)) or self.fail("a program was started")  # noqa: E731
        stack.enter_context(mock.patch("subprocess.run", side_effect=record))
        stack.enter_context(mock.patch("subprocess.Popen", side_effect=record))
        self.accounts = []
        stack.enter_context(mock.patch.object(task, "account",
                                              side_effect=lambda: self.accounts.append(1) or FAKE_SID))
        self.defs = tempfile.mkdtemp(prefix="scffb-task-defs-")
        self.addCleanup(shutil.rmtree, self.defs, True)
        stack.enter_context(mock.patch.object(tempfile, "tempdir", self.defs))

    def assert_nothing_happened(self):
        self.assertEqual(self.started, [])
        self.assertEqual(self.accounts, [])
        self.assertEqual(os.listdir(self.defs), [])

    def test_R19_every_call_raises_under_the_fence_with_no_stand_in(self):
        for value in (None, "", "   "):
            if value is not None:
                os.environ[task.SCHTASKS_ENV] = value
            for call in (task.install, task.uninstall, task.installed, lambda: task.create("<x/>"),
                         lambda: task.run(["/Query", "/TN", task.NAME]), task.scheduler_argv):
                with self.assertRaises(task.Blocked, msg=repr(value)):
                    call()
        self.assert_nothing_happened()

    @unittest.skipUnless(task.IS_WINDOWS, "the commands are a Windows feature")
    def test_R19_the_commands_under_the_fence_say_so_and_start_nothing(self):
        for command in ("install", "uninstall"):
            code, out = main(command)
            self.assertEqual(code, 1, command)
            self.assertIn("not registered" if command == "install" else "not removed", out)
            self.assertIn(task.TEST_ENV, out)
        self.assert_nothing_happened()

    def test_stand_in_values(self):
        os.environ[task.SCHTASKS_ENV] = json.dumps(["C:\\py\\python.exe", "stub.py"])
        self.assertEqual(task.scheduler_argv(), ["C:\\py\\python.exe", "stub.py"])
        os.environ[task.SCHTASKS_ENV] = "C:\\stand in\\schtasks.exe"
        self.assertEqual(task.scheduler_argv(), ["C:\\stand in\\schtasks.exe"])
        for bad in ("[1", "[]", '[""]', "[1, 2]", '["a", null]', '[{"a": 1}]'):
            os.environ[task.SCHTASKS_ENV] = bad
            with self.assertRaises(task.Blocked, msg=bad):
                task.scheduler_argv()
            with self.assertRaises(task.Blocked, msg=bad):
                task.install()
        self.assert_nothing_happened()

    def test_without_the_fence_it_is_system32s_schtasks_by_full_path(self):
        os.environ.pop(task.TEST_ENV)
        os.environ["SystemRoot"] = r"D:\Win dows"
        self.assertEqual(task.scheduler_argv(), [str(Path(r"D:\Win dows") / "System32" / "schtasks.exe")])
        self.assert_nothing_happened()


class StandIn(DefinitionChecks, unittest.TestCase):
    """install, uninstall and installed() against a stand-in scheduler (R35 through the seam)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-task-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        stub = self.tmp / "schtasks_stub.py"
        stub.write_text(STUB, encoding="utf-8")
        self.log, self.keep, self.defs = self.tmp / "calls.jsonl", self.tmp / "keep", self.tmp / "defs"
        self.keep.mkdir()
        self.defs.mkdir()
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.dict(os.environ, {
            task.TEST_ENV: "1",
            task.SCHTASKS_ENV: json.dumps([sys.executable, str(stub)]),
            "SCFFB_STUB_LOG": str(self.log), "SCFFB_STUB_KEEP": str(self.keep),
            "SCFFB_STUB_CODES": "", "SCFFB_STUB_SAY": "", "SCFFB_STUB_SLEEP": ""}))
        stack.enter_context(mock.patch.object(tempfile, "tempdir", str(self.defs)))
        self.stack = stack

    def fake_account_and_python(self):
        self.stack.enter_context(mock.patch.object(task, "account", return_value=FAKE_SID))
        self.stack.enter_context(mock.patch.object(task, "interpreter",
                                                   side_effect=lambda executable=None: Path(FAKE_PYW)))

    def codes(self, **by_verb):
        os.environ["SCFFB_STUB_CODES"] = json.dumps({"/" + k: v for k, v in by_verb.items()})

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def kept(self):
        return sorted(self.keep.iterdir())

    def check_install_calls(self):
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(calls[0][:4] + calls[0][5:], ["/Create", "/TN", "scffb", "/XML", "/F"])
        path = Path(calls[0][4])
        self.assertEqual(path.parent, self.defs)
        self.assertTrue(path.name.startswith(task.TEMP_PREFIX) and path.suffix == ".xml", path.name)
        self.assertEqual(os.listdir(self.defs), [], "the definition's file was left behind")
        return path

    def test_R35_install_hands_schtasks_the_definition(self):
        self.fake_account_and_python()
        repo = self.tmp / "a repo with spaces & an ampersand"      # as the real one has spaces
        repo.mkdir()
        act = task.install(repo_root=repo)
        self.check_install_calls()
        self.assertEqual(act, {"command": FAKE_PYW, "arguments": ARGUMENTS, "workdir": str(repo.resolve())})
        (kept,) = self.kept()
        raw = kept.read_bytes()
        self.assertEqual(raw[:2], b"\xff\xfe", "UTF-16 with a byte-order mark, as its declaration says")
        self.check_definition(ET.fromstring(raw), FAKE_SID, FAKE_PYW, str(repo.resolve()))

    @unittest.skipUnless(task.IS_WINDOWS, "the commands are a Windows feature")
    def test_R35_install_command_through_the_entry_script(self):
        self.fake_account_and_python()
        code, out = main("install")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith('scffb: registered the logon task "scffb".'), out)
        self.check_install_calls()
        self.check_definition(ET.fromstring(self.kept()[0].read_bytes()), FAKE_SID, FAKE_PYW,
                              str(ROOT.resolve()))

    def test_install_refused_by_the_scheduler(self):
        self.fake_account_and_python()
        self.codes(Create=1)
        os.environ["SCFFB_STUB_SAY"] = "ERROR: Access is denied.\r\n"
        with self.assertRaises(task.Refused) as caught:
            task.install()
        self.assertEqual((caught.exception.code, caught.exception.words), (1, "ERROR: Access is denied."))
        self.check_install_calls()
        if task.IS_WINDOWS:
            code, out = main("install")
            self.assertEqual(code, 1)
            self.assertIn("not registered (schtasks exit 1: ERROR: Access is denied.)", out)
            self.assertEqual(os.listdir(self.defs), [])

    def test_install_with_no_pythonw_registers_nothing(self):
        self.stack.enter_context(mock.patch.object(task, "account", return_value=FAKE_SID))
        self.stack.enter_context(mock.patch.object(task, "interpreter", return_value=None))
        with self.assertRaises(ValueError):
            task.install()
        self.assertEqual(self.calls(), [])
        if task.IS_WINDOWS:
            code, out = main("install")
            self.assertEqual(code, 1)
            self.assertIn("no pythonw.exe", out)
        self.assertEqual(self.calls(), [])

    def test_R35_uninstall_of_a_registered_task(self):
        self.assertTrue(task.uninstall())
        self.assertEqual(self.calls(), [["/Query", "/TN", "scffb"], ["/Delete", "/TN", "scffb", "/F"]])
        if task.IS_WINDOWS:
            code, out = main("uninstall")
            self.assertEqual(code, 0)
            self.assertIn('removed the logon task "scffb"', out)

    def test_uninstall_with_no_task_removes_nothing(self):
        self.codes(Query=1)
        self.assertFalse(task.uninstall())
        self.assertEqual(self.calls(), [["/Query", "/TN", "scffb"]])
        if task.IS_WINDOWS:
            code, out = main("uninstall")
            self.assertEqual(code, 0)
            self.assertIn("nothing to remove", out)

    def test_uninstall_refused_by_the_scheduler(self):
        self.codes(Delete=1)
        with self.assertRaises(task.Refused):
            task.uninstall()
        if task.IS_WINDOWS:
            code, out = main("uninstall")
            self.assertEqual(code, 1)
            self.assertIn("not removed (schtasks exit 1", out)

    def test_installed_is_judged_by_the_exit_code(self):
        os.environ["SCFFB_STUB_SAY"] = "ERROR: something in the user's language"
        self.assertTrue(task.installed())
        self.codes(Query=1)
        os.environ["SCFFB_STUB_SAY"] = "SUCCESS: words are never read"
        self.assertFalse(task.installed())
        self.assertEqual(self.calls(), [["/Query", "/TN", "scffb"]] * 2)

    def test_a_scheduler_that_does_not_answer_in_time(self):
        os.environ["SCFFB_STUB_SLEEP"] = "20"
        with self.assertRaises(task.SchedulerError) as caught:
            task.run(["/Query", "/TN", "scffb"], timeout=1.0)
        self.assertNotIsInstance(caught.exception, task.Blocked)

    def test_a_scheduler_that_cannot_be_started(self):
        os.environ[task.SCHTASKS_ENV] = str(self.tmp / "no such program.exe")
        with self.assertRaises(task.SchedulerError) as caught:
            task.installed()
        self.assertNotIsInstance(caught.exception, task.Blocked)

    def test_how_schtasks_is_run(self):
        seen = []

        def fake_run(argv, **kw):
            seen.append((argv, kw))
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        with mock.patch.object(task.subprocess, "run", side_effect=fake_run):
            task.installed()
        ((argv, kw),) = seen
        self.assertEqual(argv, [sys.executable, str(self.tmp / "schtasks_stub.py"), "/Query", "/TN", "scffb"])
        self.assertIs(kw["stdin"], subprocess.DEVNULL)
        self.assertTrue(kw["capture_output"])
        self.assertEqual(kw["timeout"], task.TIMEOUT_SECONDS)
        self.assertNotIn("shell", kw)
        if task.IS_WINDOWS:
            self.assertEqual(kw["creationflags"], subprocess.CREATE_NO_WINDOW)

    @unittest.skipUnless(task.IS_WINDOWS and task.interpreter() is not None,
                         "the real account and pythonw.exe are read on Windows")
    def test_the_account_is_a_sid_and_nothing_printed_names_it(self):
        """The real account() and interpreter(), through the stand-in: the definition holds a SID,
        and the console output holds no SID, no account name and no home folder. No value is put
        in an assertion's message."""
        code, out = main("install")
        self.assertEqual(code, 0)
        user = ET.fromstring(self.kept()[0].read_bytes()).find("t:Principals/t:Principal/t:UserId", Q).text
        self.assertTrue(SID_RE.fullmatch(user or ""), "the account is not given as a SID")
        self.assertFalse(SID_RE.search(out), "a SID is in the output")
        name = getpass.getuser()
        if len(name) >= 3:
            self.assertFalse(name.casefold() in out.casefold(), "the account's name is in the output")
        self.assertFalse(str(Path.home()).casefold() in out.casefold(), "the home folder is in the output")


class Imports(unittest.TestCase):

    def test_the_service_does_not_import_the_task_module(self):
        code = ("import sys; sys.path[:0] = [%r, %r]; import scffb.service; "
                "print('scffb.task' in sys.modules)" % (str(tl.FFB), str(DASHBOARD)))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "False"), out.stderr)

    def test_the_entry_script_dispatches_both_commands_here(self):
        for name, func in (("install", task.cmd_install), ("uninstall", task.cmd_uninstall)):
            self.assertEqual(ENTRY.COMMANDS[name][0], "scffb.task")
            args = ENTRY.build_parser(name).parse_args([name])
            self.assertIs(args.func, func)


if __name__ == "__main__":
    unittest.main()
