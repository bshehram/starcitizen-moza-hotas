"""The logon task (BUILD-HISTORY §6 "Starts by itself" and "One way in", §7, §12 stage 4): `install`,
`uninstall`, `start` through the task, and `status`'s autostart block with the moved-interpreter
check (scdash/task.py and its commands in scdash.py).

**No test reaches the real Task Scheduler or the real Startup folder.** scdash_testlib sets
SCDASH_SCHTASKS to "refuse" on import, for this process and every process a test starts, so any
scheduler call raises task.Blocked before a program is started (`Net` proves it), and points
SCDASH_TEST_STARTUP at a temporary folder. A test that needs a scheduler names a stand-in for the
one command it runs: `schtasks_standin.py`, written into the test's own temporary folder, records
every call (its arguments, and for /Create the XML file it was given) and answers from a script
(created, refused, a read-back that differs, a run that starts the instance). Its /Query /XML
answers as the real one does on this PC [seen 2026-11-28]: single-byte text whose declaration still
says UTF-16, with the elements reordered and some added, so the read-back is compared by value. Its
/Run starts the task's own command line as its child, inside the run's job object, which the real
scheduler's start would not be [verify]. Every account and path written in this file is invented."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, service, task, winutil

INVENTED_SID = "S-1-5-21-1111111111-2222222222-3333333333-1001"
FAST = {"process_check_seconds": 2.0, "poll_seconds": 0.25, "state_save_seconds": 2.0}
T = "{%s}" % task.NS


def tearDownModule():
    h.assert_only_the_run_left()


STANDIN = r'''
import json, os, subprocess, sys
import xml.etree.ElementTree as ET

NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
here = os.path.dirname(os.path.abspath(__file__))


def load(name, default):
    try:
        with open(os.path.join(here, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(name, obj):
    with open(os.path.join(here, name + ".part"), "w", encoding="utf-8") as f:
        json.dump(obj, f)
    os.replace(os.path.join(here, name + ".part"), os.path.join(here, name))


def q(tag):
    return "{%s}%s" % (NS, tag)


def scheduler_view(text, name, readback):
    """The stored definition as the real /Query /XML gives it back: reordered, with elements added
    and one left out that equals its default, and a declaration that says UTF-16."""
    ET.register_namespace("", NS)
    root = ET.fromstring(text)
    reg = root.find(q("RegistrationInfo"))
    ET.SubElement(reg, q("URI")).text = "\\" + name
    settings = root.find(q("Settings"))
    kids = list(settings)
    for k in kids:
        settings.remove(k)
    for k in reversed(kids):
        if not (k.tag == q("Enabled") and k.text == "true"):     # absent equals its default
            settings.append(k)
    idle = ET.SubElement(settings, q("IdleSettings"))
    ET.SubElement(idle, q("StopOnIdleEnd")).text = "true"
    trig = root.find(q("Triggers"))
    root.remove(trig)
    root.insert(1, trig)
    out = '<?xml version="1.0" encoding="UTF-16"?>\r\n' + ET.tostring(root, encoding="unicode")
    if isinstance(readback, dict) and "replace" in readback:
        old, new = readback["replace"]
        out = out.replace(old, new)
    return out


def start(text):
    root = ET.fromstring(text)
    ex = root.find(q("Actions")).find(q("Exec"))
    cmd = ex.find(q("Command")).text
    args = ex.find(q("Arguments")).text or ""
    wd = ex.find(q("WorkingDirectory")).text
    flags = 0x00000008 | 0x00000200 | 0x08000000     # DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP, CREATE_NO_WINDOW
    p = subprocess.Popen('"%s" %s' % (cmd, args), cwd=wd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags)
    return p.pid


script = load("script.json", {})
tasks = load("tasks.json", {})
args = sys.argv[1:]
up = [a.upper() for a in args]


def opt(flag):
    return args[up.index(flag) + 1] if flag in up and up.index(flag) + 1 < len(args) else None


verb = up[0] if up else ""
name = opt("/TN")
call = {"argv": args}
code, out = 0, ""
if verb == "/CREATE":
    path = opt("/XML")
    call["xml_file"] = path
    call["xml_exists"] = bool(path) and os.path.isfile(path)
    raw = open(path, "rb").read() if call["xml_exists"] else b""
    call["xml_bom"] = raw[:2].hex()
    call["xml_text"] = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("latin-1")
    if script.get("create", 0):
        sys.stderr.write("ERROR: Access is denied.\n")
        code = script["create"]
    else:
        tasks[name] = call["xml_text"]
elif verb == "/QUERY":
    if name not in tasks:
        sys.stderr.write("ERROR: The system cannot find the file specified.\n")
        code = 1
    elif "/XML" in up:
        rb = script.get("readback")
        if isinstance(rb, dict) and "exit" in rb:
            code = rb["exit"]
        elif rb == "garbage":
            out = "this is not a task definition"
        else:
            out = scheduler_view(tasks[name], name, rb)
elif verb == "/DELETE":
    if script.get("delete") == "lie":
        pass                                         # says it deleted, and did not
    elif name in tasks and not script.get("delete", 0):
        del tasks[name]
    else:
        code = script.get("delete", 0) or 1
elif verb == "/RUN":
    r = script.get("run", "start")
    if name not in tasks:
        code = 1
    elif r == "start":
        call["started"] = start(tasks[name])
    elif r != "ok":
        code = int(r)
else:
    code = 2
call["code"] = code
save("tasks.json", tasks)
with open(os.path.join(here, "calls.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps(call) + "\n")
sys.stdout.buffer.write(out.encode("cp437", "replace"))
sys.exit(code)
'''


class StandIn:
    """A stand-in scheduler in a folder of its own: its script, its tasks and its record of calls."""

    def __init__(self, folder, **script):
        self.dir = Path(folder)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.program = self.dir / "schtasks_standin.py"
        self.program.write_text(STANDIN, encoding="utf-8")
        self.set(**script)

    def set(self, **script):
        (self.dir / "script.json").write_text(json.dumps(script), encoding="utf-8")

    def env(self):
        return {task.SCHTASKS_ENV: json.dumps([sys.executable, str(self.program)])}

    def calls(self):
        f = self.dir / "calls.jsonl"
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []

    def verbs(self):
        return [" ".join(a for a in c["argv"] if a.startswith("/") and len(a) < 9) for c in self.calls()]

    def tasks(self):
        f = self.dir / "tasks.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def hold(self, name, xml_text):
        """The scheduler already has this task (an earlier install, another checkout's)."""
        t = self.tasks()
        t[name] = xml_text
        (self.dir / "tasks.json").write_text(json.dumps(t), encoding="utf-8")


def cli(*args, env=None, timeout=90):
    """`python dashboard/scdash.py <args>` from the repo root, with these variables added."""
    e = dict(os.environ)
    e.pop(config.LIVE_ENV, None)
    e.update(env or {})
    return subprocess.run([sys.executable, str(h.SCRIPT)] + [str(a) for a in args], cwd=str(h.REPO),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=e)


def under(path, folder):
    p, f = os.path.normcase(os.path.abspath(str(path))), os.path.normcase(os.path.abspath(str(folder)))
    return p == f or p.startswith(f + os.sep)


class TaskCase(unittest.TestCase):
    """A temporary data folder, a temporary Startup folder and a stand-in scheduler of the test's own."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scdash-test-task-"))
        self.addCleanup(h.remove_tree, self.tmp)
        self.data = self.tmp / "data"
        self.data.mkdir()
        self.startup = self.tmp / "startup"
        self.startup.mkdir()
        self.sched = StandIn(self.tmp / "sched")
        self.name = task.task_name(self.data)
        self.port = h.free_port()

    def run_cli(self, *args, standin=True, **kw):
        env = {winutil.STARTUP_ENV: str(self.startup)}
        if standin:
            env.update(self.sched.env())
        return cli(*args, env=env, **kw)

    def install(self, *extra, **kw):
        return self.run_cli("install", "--data", self.data, *extra, **kw)

    def uninstall(self, **kw):
        return self.run_cli("uninstall", "--data", self.data, **kw)

    def status(self, standin=True):
        r = self.run_cli("status", "--data", self.data, "--port", self.port, "--json", standin=standin)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def info(self):
        p = self.data / task.INFO_NAME
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def expected_action(self):
        return task.action(self.data, task.interpreter())


# ---------------------------------------------------------------------------- the net

class Net(unittest.TestCase):
    """With the test library imported, nothing can reach System32\\schtasks.exe or the real Startup
    folder: every scheduler call is refused before a program is started."""

    def test_the_library_set_both_seams(self):
        self.assertEqual(os.environ.get(task.SCHTASKS_ENV), task.REFUSE)
        self.assertEqual(winutil.startup_folder(), Path(lib.TEST_STARTUP))
        real = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        self.assertFalse(under(winutil.startup_folder(), real), "the tests' Startup folder is not the real one")

    def test_no_scheduler_call_starts_a_program(self):
        started = []
        with mock.patch("subprocess.run", side_effect=lambda *a, **k: started.append(a)), \
                mock.patch("subprocess.Popen", side_effect=lambda *a, **k: started.append(a)):
            with self.assertRaises(task.Blocked):
                task.scheduler_argv()
            for call in (lambda: task.exists(task.NAME), lambda: task.query_xml(task.NAME),
                         lambda: task.delete(task.NAME), lambda: task.run_task(task.NAME),
                         lambda: task.create(task.NAME, "<Task/>"), lambda: task.run(["/Query"])):
                with self.assertRaises(task.Blocked):
                    call()
        self.assertEqual(started, [], "a program was started")

    def test_a_blocked_create_writes_no_file(self):
        with mock.patch("tempfile.mkstemp", side_effect=AssertionError("a definition file was made")) as mk:
            with self.assertRaises(task.Blocked):
                task.create(task.NAME, "<Task/>")
        mk.assert_not_called()

    def test_the_seam_is_what_stands_between_the_code_and_schtasks(self):
        """Without the seam the program would be System32's schtasks.exe (looked at, not run)."""
        env = dict(os.environ)
        env.pop(task.SCHTASKS_ENV)
        with mock.patch.dict(os.environ, env, clear=True):
            argv = task.scheduler_argv()
        self.assertEqual(len(argv), 1)
        self.assertEqual(Path(argv[0]).name.lower(), "schtasks.exe")
        self.assertEqual(Path(argv[0]).parent.name.lower(), "system32")
        self.assertEqual(task.task_name(config.DATA_DIR), "SC Dashboard", "the live instance's task")

    def test_a_bad_seam_value_refuses_too(self):
        for value in ("REFUSE", " refuse ", "[]", "[1]", '["", "x"]', "[not json"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {task.SCHTASKS_ENV: value}):
                with self.assertRaises(task.Blocked):
                    task.scheduler_argv()

    def test_uninstall_without_a_standin_fails_and_removes_nothing(self):
        with lib.TempDir() as d:
            data = d / "data"
            data.mkdir()
            service.write_json(data / task.INFO_NAME, {"how": "task", "name": "x", "python": sys.executable})
            sc = Path(lib.TEST_STARTUP) / task.shortcut_name(data)
            sc.write_text("not a real shortcut")
            self.addCleanup(sc.unlink, missing_ok=True)
            r = cli("uninstall", "--data", data)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("nothing was removed", r.stdout)
            self.assertTrue((data / task.INFO_NAME).exists())
            self.assertTrue(sc.exists())

    def test_install_without_a_standin_fails_and_writes_nothing(self):
        with lib.TempDir() as d:
            data = d / "data"
            r = cli("install", "--data", data)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("was not registered", r.stdout)
            self.assertFalse((data / task.INFO_NAME).exists())
            self.assertFalse((Path(lib.TEST_STARTUP) / task.shortcut_name(data)).exists(), "no fallback without a scheduler")

    def test_the_service_never_runs_the_scheduler(self):
        """Only the commands run schtasks (BUILD-HISTORY §6): no module of the package imports task.py, and
        importing the service does not load it."""
        import ast
        for f in sorted((lib.DASHBOARD / "scdash").glob("*.py")):
            if f.name == "task.py":
                continue
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    names = [a.name for a in node.names]
                    self.assertFalse(node.module in ("task", "scdash.task") or (node.module in (None, "scdash") and "task" in names),
                                     "%s imports task" % f.name)
                if isinstance(node, ast.Import):
                    self.assertNotIn("scdash.task", [a.name for a in node.names], f.name)
        code = "import sys; sys.path.insert(0, sys.argv[1]); import scdash.service; print('scdash.task' in sys.modules)"
        r = subprocess.run([sys.executable, "-c", code, str(lib.DASHBOARD)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split()[-1:], ["False"], r.stdout + r.stderr)


class RunCall(unittest.TestCase):
    """How task.run starts the scheduler, read from the call it makes (mocked: nothing is started)."""
    PROGRAM = r"X:\invented\schtasks_standin.exe"
    SEAM = json.dumps([PROGRAM, "--first"])

    def test_the_call(self):
        seen = []

        def fake(argv, **kw):
            seen.append((argv, kw))
            return subprocess.CompletedProcess(argv, 3, b"out", b"err")
        with mock.patch.dict(os.environ, {task.SCHTASKS_ENV: self.SEAM}), mock.patch("subprocess.run", side_effect=fake):
            self.assertEqual(task.run(["/Query", "/TN", "SC Dashboard"]), (3, b"out", b"err"))
        (argv, kw), = seen
        self.assertEqual(argv, [self.PROGRAM, "--first", "/Query", "/TN", "SC Dashboard"], "an argument list")
        self.assertFalse(kw.get("shell"), "never a shell")
        self.assertIs(kw.get("stdin"), subprocess.DEVNULL, "a prompt cannot wait for an answer")
        self.assertTrue(kw.get("capture_output"))
        self.assertEqual(kw.get("timeout"), task.TIMEOUT_SECONDS)
        if winutil.IS_WINDOWS:
            self.assertTrue(kw.get("creationflags", 0) & subprocess.CREATE_NO_WINDOW, "no console window")

    def test_a_timeout_or_a_missing_program_is_a_scheduler_error(self):
        for exc in (subprocess.TimeoutExpired(["x"], 30), FileNotFoundError(2, "No such file")):
            with self.subTest(exc=type(exc).__name__), mock.patch.dict(os.environ, {task.SCHTASKS_ENV: self.SEAM}), \
                    mock.patch("subprocess.run", side_effect=exc):
                with self.assertRaises(task.SchedulerError) as cm:
                    task.run(["/Query"])
                self.assertNotIsInstance(cm.exception, task.Blocked)


# ---------------------------------------------------------------------------- the definition

class Definition(unittest.TestCase):
    ACCOUNT = r"INVENTED-PC\Zed & <Co> Smith"
    COMMAND = r"C:\Invented & Sons\Py <3>\pythonw.exe"
    WORKDIR = r"D:\An Invented Repo & <stuff>\mappings"

    def xml(self, user=INVENTED_SID, command=r"C:\Invented\Python312\pythonw.exe",
            arguments=r"dashboard\scdash.py run --background", workdir=r"D:\Invented Repo\mappings"):
        return task.task_xml(user, command, arguments, workdir)

    def root(self, text):
        return ET.fromstring(text)

    def test_every_setting_of_plan_6_with_its_value(self):
        text = self.xml()
        self.assertTrue(text.startswith('<?xml version="1.0" encoding="UTF-16"?>'))
        root = self.root(text)
        self.assertEqual(root.tag, T + "Task")
        triggers = root.find(T + "Triggers")
        self.assertEqual([c.tag for c in triggers], [T + "LogonTrigger"], "one trigger, at logon")
        lt = triggers.find(T + "LogonTrigger")
        self.assertEqual(lt.find(T + "UserId").text, INVENTED_SID, "it names the registering user")
        rep = lt.find(T + "Repetition")
        self.assertEqual(rep.find(T + "Interval").text, "PT5M")
        self.assertIsNone(rep.find(T + "Duration"), "no end to the repetition")
        self.assertEqual(rep.find(T + "StopAtDurationEnd").text, "false")
        self.assertEqual(lt.find(T + "Enabled").text, "true")
        pr = root.find(T + "Principals")
        self.assertEqual(len(list(pr)), 1)
        p = pr.find(T + "Principal")
        self.assertEqual(p.find(T + "UserId").text, INVENTED_SID)
        self.assertEqual(p.find(T + "LogonType").text, "InteractiveToken")
        self.assertEqual(p.find(T + "RunLevel").text, "LeastPrivilege")
        s = root.find(T + "Settings")
        for tag, want in (("ExecutionTimeLimit", "PT0S"), ("DisallowStartIfOnBatteries", "false"),
                          ("StopIfGoingOnBatteries", "false"), ("MultipleInstancesPolicy", "IgnoreNew"),
                          ("AllowStartOnDemand", "true"), ("Enabled", "true")):
            self.assertEqual(s.find(T + tag).text, want, tag)
        acts = root.find(T + "Actions")
        self.assertEqual([c.tag for c in acts], [T + "Exec"], "one action")
        self.assertEqual(acts.get("Context"), p.get("id"))
        ex = acts.find(T + "Exec")
        self.assertEqual(ex.find(T + "Command").text, r"C:\Invented\Python312\pythonw.exe")
        self.assertEqual(ex.find(T + "Arguments").text, r"dashboard\scdash.py run --background")
        self.assertEqual(ex.find(T + "WorkingDirectory").text, r"D:\Invented Repo\mappings")

    def test_a_path_and_an_account_with_amp_lt_and_spaces_come_back_intact(self):
        args = r'dashboard\scdash.py run --background --data "E:\Data & <Co>\x"'
        root = self.root(self.xml(user=self.ACCOUNT, command=self.COMMAND, arguments=args, workdir=self.WORKDIR))
        self.assertEqual(root.find("%sTriggers/%sLogonTrigger/%sUserId" % (T, T, T)).text, self.ACCOUNT)
        self.assertEqual(root.find("%sPrincipals/%sPrincipal/%sUserId" % (T, T, T)).text, self.ACCOUNT)
        ex = root.find("%sActions/%sExec" % (T, T))
        self.assertEqual(ex.find(T + "Command").text, self.COMMAND)
        self.assertEqual(ex.find(T + "Arguments").text, args)
        self.assertEqual(ex.find(T + "WorkingDirectory").text, self.WORKDIR)

    def test_the_definition_reads_as_intended(self):
        args = r"dashboard\scdash.py run --background"
        text = task.task_xml(self.ACCOUNT, self.COMMAND, args, self.WORKDIR)
        want = task.intended(self.ACCOUNT, self.COMMAND, args, self.WORKDIR)
        self.assertEqual(set(want), {w for w, _, _ in task.FIELDS})
        self.assertEqual(task.fields(text), want)
        self.assertEqual(task.verify(want, text.encode("utf-16")), [])

    def test_the_action_for_the_checkouts_own_data_folder(self):
        act = task.action(config.DATA_DIR, Path(r"C:\Invented\pythonw.exe"))
        self.assertEqual(act["arguments"], r"dashboard\scdash.py run --background", "no --data for the default")
        self.assertEqual(os.path.normcase(act["workdir"]), os.path.normcase(str(config.REPO_ROOT.resolve())))
        self.assertTrue(Path(act["script"]).is_file())
        self.assertEqual(Path(act["workdir"]) / "dashboard" / "scdash.py", Path(act["script"]))
        self.assertEqual(act["command"], r"C:\Invented\pythonw.exe")

    def test_another_data_folder_adds_data(self):
        with lib.TempDir() as d:
            folder = d / "a data folder"
            act = task.action(folder, Path(r"C:\Invented\pythonw.exe"))
            self.assertEqual(act["arguments"], r'dashboard\scdash.py run --background --data "%s"' % folder.resolve())
            self.assertTrue(task.task_name(folder).startswith("SC Dashboard "))

    def test_a_percent_sign_is_refused(self):
        with lib.TempDir() as d:
            with self.assertRaises(ValueError):
                task.action(d / "50%done", Path(r"C:\Invented\pythonw.exe"))
            with self.assertRaises(ValueError, msg="the scheduler's own $(Arg0) variables (T051 F5)"):
                task.action(d / "x$(Arg0)", Path(r"C:\Invented\pythonw.exe"))
            with self.assertRaises(ValueError):
                task.action(config.DATA_DIR, Path(r"C:\Invented$(Arg1)\pythonw.exe"))
            with self.assertRaises(ValueError):
                task.action(config.DATA_DIR, Path(r"C:\%PATH%\pythonw.exe"))

    def test_names(self):
        self.assertEqual(task.task_name(config.DATA_DIR), "SC Dashboard")
        self.assertEqual(task.task_name(config.DATA_DIR / "sub" / ".."), "SC Dashboard")
        with lib.TempDir() as d:
            a, b = task.task_name(d / "one"), task.task_name(d / "two")
            self.assertRegex(a, r"^SC Dashboard [0-9a-f]{8}$")
            self.assertNotEqual(a, b, "each data folder its own task")
            self.assertEqual(task.task_name(str(d / "one").upper()), a, "Windows' letter case does not count")
            self.assertEqual(task.shortcut_name(d / "one"), a + " service.lnk")
        self.assertEqual(task.shortcut_name(config.DATA_DIR), "SC Dashboard service.lnk")

    def test_the_interpreter_is_pythonw_beside_the_running_python(self):
        with lib.TempDir() as d:
            self.assertIsNone(task.interpreter(d / "python.exe"), "none beside: none")
            (d / "pythonw.exe").write_bytes(b"")
            self.assertEqual(task.interpreter(d / "python.exe"), d / "pythonw.exe")


# ---------------------------------------------------------------------------- reading it back

class ReadBack(unittest.TestCase):
    """The read-back is compared by value: the scheduler reorders and adds elements and sends
    single-byte text that says UTF-16 [seen]."""
    ARGS = r"dashboard\scdash.py run --background"
    CMD = r"C:\Invented\Python312\pythonw.exe"
    WD = r"D:\Invented Repo\mappings"

    def setUp(self):
        self.text = task.task_xml(INVENTED_SID, self.CMD, self.ARGS, self.WD)
        self.want = task.intended(INVENTED_SID, self.CMD, self.ARGS, self.WD)

    def scheduler(self, text=None):
        """What the real /Query /XML would send for `text`: run the stand-in's own view of it."""
        ns = {"__file__": "standin.py"}
        exec(compile(STANDIN.split("\nscript = load(")[0], "standin", "exec"), ns)    # its functions only
        return ns["scheduler_view"](text or self.text, "Invented", None).encode("cp437")

    def test_the_schedulers_own_shape_agrees(self):
        raw = self.scheduler()
        self.assertNotIn(b"\x00", raw)
        self.assertTrue(raw.startswith(b'<?xml version="1.0" encoding="UTF-16"?>'))
        self.assertNotEqual(raw.decode("cp437").replace("\r\n", "\n"), self.text, "the stand-in changes the text")
        self.assertEqual(task.verify(self.want, raw), [])
        self.assertEqual(task.verify(self.want, self.text.encode("utf-16")), [])

    def test_each_setting_that_differs_alone_is_named(self):
        cases = [
            ("Triggers/LogonTrigger/Repetition/Interval", "<Interval>PT5M</Interval>", "<Interval>PT10M</Interval>"),
            ("Triggers/LogonTrigger/Repetition/Duration", "<StopAtDurationEnd>", "<Duration>P1D</Duration><StopAtDurationEnd>"),
            ("Triggers/LogonTrigger/Repetition/StopAtDurationEnd", "<StopAtDurationEnd>false", "<StopAtDurationEnd>true"),
            ("Triggers/LogonTrigger/Enabled", "<Enabled>true</Enabled>\n      <UserId>", "<Enabled>false</Enabled>\n      <UserId>"),
            ("Triggers/LogonTrigger/UserId", "<UserId>%s</UserId>\n    </LogonTrigger>" % INVENTED_SID,
             "<UserId>S-1-5-21-9-9-9-1002</UserId>\n    </LogonTrigger>"),
            ("Principals/Principal/UserId", "<UserId>%s</UserId>\n      <LogonType>" % INVENTED_SID,
             "<UserId>S-1-5-21-9-9-9-1002</UserId>\n      <LogonType>"),
            ("Principals/Principal/LogonType", "InteractiveToken", "Password"),
            ("Principals/Principal/RunLevel", "LeastPrivilege", "HighestAvailable"),
            ("Settings/ExecutionTimeLimit", "<ExecutionTimeLimit>PT0S", "<ExecutionTimeLimit>PT72H"),
            ("Settings/DisallowStartIfOnBatteries", "<DisallowStartIfOnBatteries>false", "<DisallowStartIfOnBatteries>true"),
            ("Settings/StopIfGoingOnBatteries", "<StopIfGoingOnBatteries>false", "<StopIfGoingOnBatteries>true"),
            ("Settings/MultipleInstancesPolicy", "IgnoreNew", "Parallel"),
            ("Settings/AllowStartOnDemand", "<AllowStartOnDemand>true", "<AllowStartOnDemand>false"),
            ("Settings/Enabled", "<Enabled>true</Enabled>\n  </Settings>", "<Enabled>false</Enabled>\n  </Settings>"),
            ("Actions/Exec/Command", self.CMD, r"C:\Invented\Python313\pythonw.exe"),
            ("Actions/Exec/Arguments", "run --background", "run"),
            ("Actions/Exec/WorkingDirectory", self.WD, r"D:\Elsewhere"),
            ("Triggers", "<Triggers>", "<Triggers><BootTrigger/>"),
            ("Actions", "</Exec>", "</Exec><Exec><Command>x.exe</Command></Exec>"),
        ]
        self.assertEqual({c[0] for c in cases}, {w for w, _, _ in task.FIELDS}, "every field has a case")
        for where, old, new in cases:
            with self.subTest(where=where):
                self.assertEqual(self.text.count(old), 1, old)
                changed = self.text.replace(old, new)
                diffs = task.verify(self.want, self.scheduler(changed))
                self.assertEqual([d[0] for d in diffs], [where])

    def test_an_absent_element_counts_as_its_default(self):
        for tag, default_differs in (("ExecutionTimeLimit", True), ("DisallowStartIfOnBatteries", True),
                                     ("StopIfGoingOnBatteries", True), ("MultipleInstancesPolicy", False),
                                     ("AllowStartOnDemand", False), ("RunLevel", False)):
            with self.subTest(tag=tag):
                lines = [ln for ln in self.text.splitlines() if "<%s>" % tag not in ln]
                diffs = task.verify(self.want, "\n".join(lines).encode("utf-16"))
                self.assertEqual(bool(diffs), default_differs, diffs)

    def test_an_account_given_back_by_name(self):
        changed = self.text.replace("<UserId>%s</UserId>" % INVENTED_SID, r"<UserId>INVENTED-PC\zed</UserId>")
        lookup = {r"INVENTED-PC\zed": INVENTED_SID.lower(), r"INVENTED-PC\other": "S-1-5-21-9-9-9-1002"}
        with mock.patch.object(winutil, "account_sid", side_effect=lambda n: lookup.get(n)):
            self.assertEqual(task.verify(self.want, changed.encode("utf-16")), [])
            other = self.text.replace("<UserId>%s</UserId>" % INVENTED_SID, r"<UserId>INVENTED-PC\other</UserId>")
            self.assertEqual(len(task.verify(self.want, other.encode("utf-16"))), 2)

    def test_a_quoted_command_in_another_letter_case_is_the_same(self):
        changed = self.text.replace(self.CMD, '"%s"' % self.CMD.upper())
        self.assertEqual(task.verify(self.want, changed.encode("utf-16")), [])

    def test_text_that_is_no_definition(self):
        for raw in (b"", b"ERROR: nope", b"<NotATask/>"):
            with self.subTest(raw=raw):
                diffs = task.verify(self.want, raw)
                self.assertEqual([d[0] for d in diffs], ["the definition"])

    def test_durations(self):
        self.assertEqual(task.seconds("PT0S"), 0)
        self.assertEqual(task.seconds("PT72H"), 72 * 3600)
        self.assertEqual(task.seconds("pt5m"), 300)
        self.assertEqual(task.seconds("P1DT2H47M"), 86400 + 2 * 3600 + 47 * 60)
        self.assertIsNone(task.seconds(""))
        self.assertIsNone(task.seconds(None))
        self.assertEqual(task.seconds("P"), "P")
        self.assertEqual(task.seconds("soon"), "soon")


# ---------------------------------------------------------------------------- install

class Install(TaskCase):
    def test_it_registers_reads_back_and_writes_task_json(self):
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.sched.calls()
        self.assertEqual(self.sched.verbs(), ["/Query /TN /XML", "/Create /TN /XML /F", "/Query /TN /XML"])
        create = calls[1]
        self.assertEqual(create["argv"], ["/Create", "/TN", self.name, "/XML", create["xml_file"], "/F"])
        self.assertTrue(create["xml_exists"], "the file was there when schtasks read it")
        self.assertEqual(create["xml_bom"], "fffe", "UTF-16 with a byte-order mark")
        self.assertFalse(os.path.exists(create["xml_file"]), "and removed afterwards")
        self.assertFalse(under(create["xml_file"], h.REPO), "never under the repo")
        self.assertTrue(under(create["xml_file"], tempfile.gettempdir()), "in the user's temporary folder")
        act = self.expected_action()
        got = task.fields(create["xml_text"])
        self.assertEqual(task.compare(task.intended(winutil.current_user_sid(), act["command"], act["arguments"],
                                                    act["workdir"]), got), [])
        self.assertIn('--data %s' % subprocess.list2cmdline([str(self.data.resolve())]), got["Actions/Exec/Arguments"])
        self.assertEqual(Path(got["Actions/Exec/Command"]).name.lower(), "pythonw.exe")
        info = self.info()
        for key in ("name", "how", "python", "script", "workdir", "installed"):
            self.assertIn(key, info)
        self.assertEqual((info["name"], info["how"]), (self.name, "task"))
        self.assertEqual(info["python"], act["command"])
        self.assertTrue(Path(info["script"]).is_file())
        self.assertIn("every setting is as intended", r.stdout)
        self.assertIn("next sign-in", r.stdout)
        self.assertIn("uninstall --data", r.stdout)
        shown = [ln for ln in r.stdout.splitlines() if ln.startswith(("  Runs ", "  In "))]
        self.assertEqual(len(shown), 2, r.stdout)
        for ln in shown:
            self.assertNotIn(os.path.normcase(str(Path.home())), os.path.normcase(ln), "the profile folder is not shown in clear")

    def test_a_second_install_leaves_one_task(self):
        for _ in range(2):
            r = self.install()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list(self.sched.tasks()), [self.name])
        creates = [c for c in self.sched.calls() if c["argv"][0] == "/Create"]
        self.assertEqual(len(creates), 2)
        self.assertTrue(all(c["argv"][-1] == "/F" for c in creates), "each replaces")

    def test_a_read_back_that_differs_in_one_setting_fails_and_says_which(self):
        self.sched.set(readback={"replace": ["<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>",
                                             "<ExecutionTimeLimit>PT72H</ExecutionTimeLimit>"]})
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Settings/ExecutionTimeLimit", r.stdout)
        self.assertIn('intended "PT0S"; the scheduler has "PT72H"', r.stdout)
        self.assertNotIn("Settings/DisallowStartIfOnBatteries", r.stdout, "only the one that differs")
        self.assertEqual(self.sched.tasks(), {}, "removed again")
        self.assertIn("/Delete /TN /F", self.sched.verbs())
        self.assertIsNone(self.info())

    def test_a_reinstall_that_differs_takes_the_task_json_of_the_removed_task_with_it(self):
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(self.info()["how"], "task")
        self.sched.set(readback={"replace": ["<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>",
                                             "<ExecutionTimeLimit>PT72H</ExecutionTimeLimit>"]})
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.sched.tasks(), {})
        self.assertIsNone(self.info(), "no task.json naming a task that is gone")

    def test_task_json_is_never_written_through_a_link(self):
        target = self.tmp / "elsewhere.json"
        target.write_text("{}", encoding="utf-8")
        try:
            os.symlink(target, self.data / task.INFO_NAME)
        except (OSError, NotImplementedError):
            self.skipTest("this account cannot make a symbolic link (on Windows it needs a privilege)")
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("could not be written", r.stdout)
        self.assertEqual(target.read_text(encoding="utf-8"), "{}")

    def test_a_read_back_that_is_no_definition_fails(self):
        self.sched.set(readback="garbage")
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("the definition", r.stdout)
        self.assertEqual(self.sched.tasks(), {})
        self.assertIsNone(self.info())

    def test_a_read_back_refused_fails(self):
        self.sched.set(readback={"exit": 1})
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("the read-back", r.stdout)
        self.assertEqual(self.sched.tasks(), {})

    def test_access_denied_writes_the_startup_shortcut(self):
        self.sched.set(create=1)
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("refused the logon task (schtasks exit 1: ERROR: Access is denied.)", r.stdout)
        self.assertIn("Startup folder", r.stdout)
        self.assertIn("no five-minute relaunch", r.stdout)
        sc = self.startup / task.shortcut_name(self.data)
        self.assertTrue(sc.is_file(), r.stdout)
        lnk = winutil.read_shortcut(sc)
        act = self.expected_action()
        self.assertEqual(os.path.normcase(lnk["target"]), os.path.normcase(act["command"]))
        self.assertEqual(lnk["arguments"], act["arguments"])
        self.assertEqual(os.path.normcase(lnk["workdir"]), os.path.normcase(act["workdir"]))
        info = self.info()
        self.assertEqual(info["how"], "startup")
        self.assertEqual(Path(info["shortcut"]), sc)
        self.assertEqual(self.sched.tasks(), {})
        self.assertFalse((Path(lib.TEST_STARTUP) / task.shortcut_name(self.data)).exists(), "only in the folder named")

    def test_refused_while_an_earlier_task_stands_changes_nothing(self):
        act = self.expected_action()
        self.sched.hold(self.name, task.task_xml(INVENTED_SID, act["command"], act["arguments"], act["workdir"]))
        self.sched.set(create=1)
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("unchanged", r.stdout)
        self.assertEqual(list(self.startup.iterdir()), [])
        self.assertIsNone(self.info())

    def test_print_changes_nothing(self):
        for standin in (True, False):
            with self.subTest(standin=standin):
                r = self.install("--print", standin=standin)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                got = task.fields(r.stdout)
                self.assertEqual(got["Settings/ExecutionTimeLimit"], "PT0S")
                self.assertEqual(got["Triggers/LogonTrigger/Repetition/Interval"], "PT5M")
                self.assertEqual(got["Principals/Principal/LogonType"], "InteractiveToken")
        self.assertEqual(self.sched.calls(), [], "the scheduler was not asked")
        self.assertIsNone(self.info())
        self.assertEqual(list(self.startup.iterdir()), [])

    def test_another_checkouts_task_is_left_alone(self):
        other = self.tmp / "another checkout"
        (other / "dashboard").mkdir(parents=True)
        (other / "dashboard" / "scdash.py").write_text("# another copy of the repo\n")
        self.sched.hold(self.name, task.task_xml(INVENTED_SID, r"C:\Invented\pythonw.exe",
                                                 r"dashboard\scdash.py run --background", str(other)))
        for run in (self.install, self.uninstall):
            with self.subTest(run=run.__name__):
                r = run()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("another copy of this repo", r.stdout)
        self.assertEqual(list(self.sched.tasks()), [self.name], "still there")
        self.assertNotIn("/Create /TN /XML /F", self.sched.verbs())
        self.assertNotIn("/Delete /TN /F", self.sched.verbs())

    def test_a_task_of_our_name_that_is_not_a_dashboards_is_left_alone(self):
        """T051 F1: it was replaced by install and deleted by uninstall, exit 0, no word."""
        self.sched.hold(self.name, task.task_xml(INVENTED_SID, r"C:\Other Tool\tool.exe", "/sync --quiet",
                                                 r"C:\Other Tool"))
        for run in (self.install, self.uninstall):
            with self.subTest(run=run.__name__):
                r = run()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("not a dashboard's task: it runs C:\\Other Tool\\tool.exe", r.stdout)
        self.assertIn("tool.exe", self.sched.tasks()[self.name], "still there, unchanged")
        self.assertNotIn("/Create /TN /XML /F", self.sched.verbs())
        self.assertNotIn("/Delete /TN /F", self.sched.verbs())

    def test_a_task_of_our_name_that_cannot_be_read_is_left_alone(self):
        """T051 F2: it was replaced, failed the read-back and was deleted."""
        act = self.expected_action()
        self.sched.hold(self.name, task.task_xml(INVENTED_SID, act["command"], act["arguments"], act["workdir"]))
        self.sched.set(readback="garbage")
        for run in (self.install, self.uninstall):
            with self.subTest(run=run.__name__):
                r = run()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("cannot be read back", r.stdout)
        self.assertEqual(list(self.sched.tasks()), [self.name])
        self.assertEqual(self.sched.verbs(), ["/Query /TN /XML", "/Query /TN /XML"], "nothing but the two looks")

    def test_a_dashboard_task_with_quoted_arguments_is_ours(self):
        act = self.expected_action()
        self.sched.hold(self.name, task.task_xml(INVENTED_SID, act["command"], '"dashboard\\scdash.py" run --background',
                                                 act["workdir"]))
        self.assertIsNone(task.left_alone(self.sched.tasks()[self.name].encode("utf-16"), act["workdir"]))
        self.assertIsNotNone(task.left_alone(task.task_xml(INVENTED_SID, "x.exe", "dashboard\\scdash.pyc run",
                                                           act["workdir"]).encode("utf-16"), act["workdir"]))

    def test_a_task_left_by_a_moved_repo_is_replaced(self):
        self.sched.hold(self.name, task.task_xml(INVENTED_SID, r"C:\Invented\pythonw.exe",
                                                 r"dashboard\scdash.py run --background", str(self.tmp / "gone")))
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(task.workdir_of(self.sched.tasks()[self.name].encode("utf-16")), self.expected_action()["workdir"])

    def test_a_task_replaces_an_earlier_startup_shortcut(self):
        self.sched.set(create=1)
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(len(list(self.startup.iterdir())), 1)
        self.sched.set()
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Removed the Startup shortcut", r.stdout)
        self.assertEqual(list(self.startup.iterdir()), [])
        self.assertEqual(self.info()["how"], "task")


# ---------------------------------------------------------------------------- uninstall

class Uninstall(TaskCase):
    def test_task_present(self):
        self.assertEqual(self.install().returncode, 0)
        r = self.uninstall()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('Removed the logon task "%s"' % self.name, r.stdout)
        self.assertIn("keeps running: `stop` stops it", r.stdout)
        self.assertEqual(self.sched.tasks(), {})
        self.assertIsNone(self.info())
        self.assertIn("/Delete /TN /F", self.sched.verbs())

    def test_nothing_to_remove(self):
        r = self.uninstall()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Nothing to remove", r.stdout)
        self.assertNotIn("/Delete /TN /F", self.sched.verbs())

    def test_startup_shortcut_present(self):
        self.sched.set(create=1)
        self.assertEqual(self.install().returncode, 0)
        r = self.uninstall()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Removed the Startup shortcut", r.stdout)
        self.assertEqual(list(self.startup.iterdir()), [])
        self.assertIsNone(self.info())

    def test_a_shortcut_named_in_task_json_is_removed_only_when_it_is_ours(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        ours, theirs = elsewhere / task.shortcut_name(self.data), elsewhere / "Something Else.lnk"
        ours.write_text("x")
        theirs.write_text("x")
        for p in (ours, theirs):
            service.write_json(self.data / task.INFO_NAME, {"how": "startup", "shortcut": str(p)})
            r = self.uninstall()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(ours.exists())
        self.assertTrue(theirs.exists(), "a file of another name is never removed")

    def test_a_delete_that_says_yes_and_did_nothing_is_seen(self):
        """T051 N14: the delete is checked with a /Query, not only by its exit code."""
        self.assertEqual(self.install().returncode, 0)
        self.sched.set(delete="lie")
        r = self.uninstall()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Could not remove the logon task", r.stdout)
        self.assertIsNotNone(self.info())
        self.assertEqual(self.sched.verbs()[-2:], ["/Delete /TN /F", "/Query /TN"])

    def test_an_undo_that_says_yes_and_did_nothing_is_said(self):
        self.sched.set(delete="lie", readback={"replace": ["<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>",
                                                           "<ExecutionTimeLimit>PT72H</ExecutionTimeLimit>"]})
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("could not be removed again", r.stdout)
        self.assertIn("run `uninstall`", r.stdout)

    def test_a_delete_that_fails_keeps_task_json(self):
        self.assertEqual(self.install().returncode, 0)
        self.sched.set(delete=1)
        r = self.uninstall()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Could not remove the logon task", r.stdout)
        self.assertIsNotNone(self.info(), "kept for the next try")


# ---------------------------------------------------------------------------- start through the task

class StartThroughTheTask(TaskCase):
    """`start` asks the scheduler (`/Run`) when the task is installed, so the scheduler knows the
    instance. The stand-in's /Run starts the task's own command line, so the instance it starts has
    only --data: its port, log and game process come from its config.json."""

    def setUp(self):
        super().setUp()
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)
        self.data = self.inst.data
        self.data.mkdir(parents=True)
        self.name = task.task_name(self.data)
        self.port = self.inst.port
        self.inst.write_log(h.log_bytes())
        service.write_json(self.data / "config.json", dict(FAST, port=self.port, live=str(self.inst.dir),
                                                           game_process="nosuchgame_%d.exe" % os.getpid()))
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def start(self, *extra):
        return self.run_cli("start", "--data", self.data, *extra)

    def run_pid(self):
        rj = service.read_json(self.data / "run.json")
        return rj["pid"] if rj else None

    def test_the_scheduler_is_asked_and_no_second_instance_is_started(self):
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('Started through the logon task "%s"' % self.name, r.stdout)
        runs = [c for c in self.sched.calls() if c["argv"][0] == "/Run"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["argv"], ["/Run", "/TN", self.name])
        self.assertEqual(self.run_pid(), runs[0]["started"], "the instance is the one the scheduler started")
        h.wait_until(lambda: h.state(self.port), 15)
        log = (self.data / "service.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("listening on"), 1, "one instance came up, not a second one started directly")
        r = self.start()
        self.assertIn("Already running", r.stdout)
        self.assertEqual(len([c for c in self.sched.calls() if c["argv"][0] == "/Run"]), 1)

    def test_the_stop_marker_is_removed_first(self):
        service.write_json(self.data / "stopped.json", {"stopped": "test"})
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(r.stdout.index("Removed the stop marker"), r.stdout.index("Started through the logon task"))
        self.assertFalse((self.data / "stopped.json").exists())

    def test_an_override_starts_it_directly(self):
        r = self.start("--port", self.port)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Starting it directly, not through the logon task, which runs without --port", r.stdout)
        self.assertNotIn("/Run /TN", self.sched.verbs())
        self.assertIn("Started: pid", r.stdout)

    def test_base_is_an_override_too(self):
        r = self.start("--base", "0,255,0")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("which runs without --base", r.stdout)
        self.assertNotIn("/Run /TN", self.sched.verbs())

    def test_the_name_in_task_json_is_not_used(self):
        """data/task.json is writable by every account (BUILD-HISTORY §8): the name comes from the folder."""
        info = self.info()
        info["name"] = "Someone Else's Task"
        service.write_json(self.data / task.INFO_NAME, info)
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        runs = [c["argv"] for c in self.sched.calls() if c["argv"][0] == "/Run"]
        self.assertEqual(runs, [["/Run", "/TN", self.name]])

    def test_a_refused_run_falls_back_and_says_so(self):
        self.sched.set(run=1)
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("refused to run the logon task", r.stdout)
        self.assertIn("does not know this instance", r.stdout)
        self.assertIn("Started: pid", r.stdout)
        self.assertIn("/Run /TN", self.sched.verbs())

    def test_a_task_the_scheduler_lost_starts_directly(self):
        (self.sched.dir / "tasks.json").write_text("{}", encoding="utf-8")
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("the scheduler does not have it", r.stdout)
        self.assertNotIn("/Run /TN", self.sched.verbs())

    def test_a_moved_interpreter_starts_directly(self):
        info = self.info()
        info["python"] = str(self.tmp / "Python999" / "pythonw.exe")
        service.write_json(self.data / task.INFO_NAME, info)
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("points at a Python that is no longer there", r.stdout)
        self.assertNotIn("/Run /TN", self.sched.verbs())

    def test_a_run_taken_that_starts_nothing_falls_back_to_a_direct_start(self):
        """T051 F3: the scheduler takes /Run (exit 0) and starts nothing; nothing holds the lock."""
        self.sched.set(run="ok")
        r = self.start("--wait", "3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("nothing holds the instance's lock: starting directly", r.stdout)
        self.assertIn("Started: pid", r.stdout)
        self.assertTrue(service.instance_info(service.Paths(self.data), self.port)["healthy"])

    def test_an_instance_that_holds_its_lock_but_does_not_answer_is_not_doubled(self):
        block = self.data / "run.json"
        block.mkdir()                                     # its run.json cannot be written: no answer
        (block / "keep").write_text("a folder where run.json goes")
        self.addCleanup(shutil.rmtree, block, True)       # runs before the instance's clean-up
        r = self.start("--wait", "6")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("but it did not answer within 6 s", r.stdout)
        self.assertNotIn("starting directly", r.stdout)
        self.assertTrue(service.Paths(self.data).lock().held_elsewhere(), "the one the scheduler started")

    def test_a_program_on_the_port_is_said(self):
        import http.server
        import socketserver
        import threading
        srv = socketserver.TCPServer(("127.0.0.1", self.port), http.server.BaseHTTPRequestHandler)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        self.sched.set(run="ok")
        r = self.start("--wait", "2")
        self.assertEqual(r.returncode, service.EXIT_PORT, r.stdout + r.stderr)
        self.assertIn("is taken by another program", r.stdout)

    def test_a_startup_shortcut_install_never_asks_the_scheduler(self):
        """T051 N13."""
        self.assertEqual(self.uninstall().returncode, 0)
        self.sched.set(create=1)
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(self.info()["how"], "startup")
        before = len(self.sched.calls())
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Started: pid", r.stdout)
        self.assertEqual(self.sched.calls()[before:], [], "no /Query and no /Run")

    def test_the_blocked_scheduler_starts_directly(self):
        r = self.run_cli("start", "--data", self.data, standin=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("The scheduler could not be asked", r.stdout)
        self.assertIn("Started: pid", r.stdout)


# ---------------------------------------------------------------------------- status

class Status(TaskCase):
    def text(self, standin=True):
        r = self.run_cli("status", "--data", self.data, "--port", self.port, standin=standin)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [ln for ln in r.stdout.splitlines() if ln.startswith("  Autostart ")]

    def test_not_installed(self):
        a = self.status()["autostart"]
        self.assertFalse(a["installed"])
        self.assertIsNone(a["how"])
        self.assertEqual(self.text(), ["  Autostart not installed (`install` registers the logon task)"])
        self.assertEqual(self.sched.calls(), [], "nothing to ask the scheduler about")

    def test_the_task(self):
        self.assertEqual(self.install().returncode, 0)
        before = len(self.sched.calls())
        a = self.status()["autostart"]
        self.assertEqual((a["installed"], a["how"], a["registered"], a["problems"]), (True, "task", True, []))
        self.assertTrue(a["python_present"] and a["script_present"])
        self.assertEqual(self.sched.verbs()[before:], ["/Query /TN"])
        line = self.text()
        self.assertEqual(len(line), 1)
        self.assertIn('the logon task "%s" (registered; installed ' % self.name, line[0])

    def test_the_task_the_scheduler_lost(self):
        self.assertEqual(self.install().returncode, 0)
        (self.sched.dir / "tasks.json").write_text("{}", encoding="utf-8")
        a = self.status()["autostart"]
        self.assertIs(a["registered"], False)
        self.assertTrue(any("does not have it" in p for p in a["problems"]), a)
        self.assertIn("`install` registers it again", self.text()[0])

    def test_the_startup_shortcut(self):
        self.sched.set(create=1)
        self.assertEqual(self.install().returncode, 0)
        a = self.status()["autostart"]
        self.assertEqual((a["how"], a["shortcut_present"], a["problems"]), ("startup", True, []))
        self.assertIn("no five-minute relaunch", self.text()[0])
        (self.startup / task.shortcut_name(self.data)).unlink()
        a = self.status()["autostart"]
        self.assertIs(a["shortcut_present"], False)
        self.assertIn("the Startup shortcut is gone", self.text()[0])

    def test_the_interpreter_gone(self):
        self.assertEqual(self.install().returncode, 0)
        info = self.info()
        gone = Path.home() / "AppData" / "Local" / "Programs" / "Python" / "Python999" / "pythonw.exe"
        self.assertFalse(gone.exists())
        info["python"] = str(gone)
        service.write_json(self.data / task.INFO_NAME, info)
        a = self.status()["autostart"]
        self.assertIs(a["python_present"], False)
        self.assertTrue(a["python"].startswith("%USERPROFILE%"), a["python"])
        self.assertTrue(any("Python that is no longer there" in p and "`install` repairs it" in p for p in a["problems"]))
        line = self.text()[0]
        self.assertIn("points at a Python that is no longer there (%USERPROFILE%", line)
        home = os.path.normcase(str(Path.home()))
        self.assertNotIn(home, os.path.normcase(line), "no path with the profile folder in clear")
        for key in ("python", "script", "shortcut"):
            self.assertNotIn(home, os.path.normcase(a[key] or ""), key)
        for p in a["problems"]:
            self.assertNotIn(home, os.path.normcase(p))

    def test_a_blocked_scheduler_is_said(self):
        self.assertEqual(self.install().returncode, 0)
        a = self.status(standin=False)["autostart"]
        self.assertIsNone(a["registered"])
        self.assertIn("could not be asked", a["scheduler_note"])

    def test_a_damaged_task_json_is_not_installed(self):
        (self.data / task.INFO_NAME).write_text("{not json", encoding="utf-8")
        self.assertFalse(self.status()["autostart"]["installed"])
        service.write_json(self.data / task.INFO_NAME, {"how": "something", "installed": "garbage"})
        self.assertFalse(self.status()["autostart"]["installed"])
        service.write_json(self.data / task.INFO_NAME, {"how": "startup", "installed": "not a time"})
        self.assertIn("the Startup shortcut", self.text()[0])


# ---------------------------------------------------------------------------- winutil

@unittest.skipUnless(winutil.IS_WINDOWS, "Windows only")
class Account(unittest.TestCase):
    def test_the_sid_comes_from_the_token(self):
        sid = winutil.current_user_sid()
        self.assertRegex(sid, r"^S-1-5-21-\d+-\d+-\d+-\d+$")
        self.assertIsNone(winutil.account_sid("no-such-account-%d" % os.getpid()))
        self.assertIsNone(winutil.account_sid(""))
        name = os.environ.get("USERNAME")
        if name:
            self.assertEqual(winutil.account_sid(name), sid, "the account's own name gives the same SID")

    def test_the_startup_folder_without_the_seam(self):
        env = dict(os.environ)
        env.pop(winutil.STARTUP_ENV)
        with mock.patch.dict(os.environ, env, clear=True):
            real = winutil.startup_folder()               # read, nothing written
        self.assertEqual(real.name, "Startup")
        self.assertEqual(winutil.startup_folder(), Path(lib.TEST_STARTUP))


if __name__ == "__main__":
    unittest.main()
