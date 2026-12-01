"""Stage 4b-A: the pseudo-console, the job and the process (scdash/terminal.py and the "terminal"
block of scdash/winutil.py).

Every program these tests start is `terminal_standin.py`, run with python.exe; the real `claude`
is never started (its hooks would register a session in this repo). Nothing they start shows a
window: the stand-in lives in a pseudo-console, its detached child has no console, and the helper
parent is pythonw. Every Session is stopped in a `finally`, and every helper parent is ended
through its own Popen handle. The stand-in's two children sleep 60 s at most, so even a test that
fails while the job does not hold them leaves nothing for long.

The service's own case: the first six checks, and the priority check, also run inside a helper
parent started the way `service.launch_background()` starts the service (pythonw, no console, the
three standard handles on the null device, DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP |
CREATE_NO_WINDOW, below-normal priority). The helper is this file, run as a script; it writes what
it saw to a JSON file in a temporary folder. Without breakaway: the test run may be in a job that
forbids it (test_service_helpers.contain_the_run).

Which test fails when one of the brief's rules is taken out (each seen failing, 2026-11-28):
rule 1 (STARTF_USESTDHANDLES) the helper's `terminal` check; rule 2 (Ctrl+C handling restored)
the helper's `ctrl_c` check; rule 3 (the job from birth) `TheTree`; rule 4 (the exit from the
process handle) `exit_code` in both places; rule 5 (the console never closed on the reader's
thread) `TheReaderThread`. Also: the quiet wait after the program's end, `exit_code` (in 6 of 8
runs: the last line is lost only when the console host is slow to draw it). The review's (T040)
mutations are caught by `NothingTypedOrShownIsLogged`, `TheTree`, `StartFaults`, `Resizing` and
`ComposeBrief`; two of them are equivalent (dashboard/CLAUDE.md, "Stage 4b-A")."""
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unittest
import uuid
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
from scdash import terminal, winutil

STANDIN = lib.TESTS / "terminal_standin.py"
PYTHON = str(Path(sys.executable).with_name("python.exe")) if winutil.IS_WINDOWS else sys.executable
ON_WINDOWS = winutil.pseudo_console_available()
CONSOLE_HOSTS = ("conhost.exe", "openconsole.exe")


# ---------------------------------------------------------------------------------- helpers

class Run:
    """One Session of the stand-in, with its output collected. A context manager: stopped and its
    folder removed on the way out, whatever happened."""

    def __init__(self, mode="raw", code=None, cols=80, rows=24, priority="normal", program=None, arguments=None,
                 env=None, on_output=None, start=True, log=None):
        self.autostart = start
        self.dir = tempfile.mkdtemp(prefix="scdash-term-")
        self.report_path = os.path.join(self.dir, "report.json")
        env = dict(os.environ if env is None else env)
        env["SCDASH_STANDIN_REPORT"] = self.report_path
        if arguments is None:
            arguments = [str(STANDIN), mode] + ([str(code)] if code is not None else [])
        self.out = bytearray()
        self.lock = threading.Lock()
        self.exits = []
        self.exited = threading.Event()
        self.out_at_exit = None
        self.extra = on_output
        self.session = terminal.Session(program or PYTHON, arguments, self.dir, env, cols, rows, priority,
                                        self._output, self._exit, log=log)

    def _output(self, data):
        with self.lock:
            self.out += data
        if self.extra:
            self.extra(self, data)

    def _exit(self, code, seconds):
        with self.lock:
            self.out_at_exit = len(self.out)
            self.exits.append((code, seconds, time.time()))
        self.exited.set()

    def start(self):
        self.hosts_before = set(console_hosts(os.getpid()))
        self.session.start()
        return self

    def hosts(self):
        """The console hosts this run's start added under this process (a console program started
        from a shell has a host of its own as a child too)."""
        return identities([p for p in console_hosts(os.getpid()) if p not in self.hosts_before])

    def __enter__(self):
        return self.start() if self.autostart else self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        try:
            self.session.stop()
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)

    def text(self, start=0):
        with self.lock:
            return bytes(self.out[start:])

    def mark(self):
        with self.lock:
            return len(self.out)

    def wait_for(self, needle, seconds=10.0, start=0):
        end = time.monotonic() + seconds
        while True:
            i = self.text().find(needle, start)
            if i >= 0 or time.monotonic() >= end:
                return i
            time.sleep(0.01)

    def keys(self, start=0):
        return [k.decode() for k in re.findall(rb"KEY ([0-9a-f]+)\r", self.text(start))]

    def report(self, seconds=10.0):
        end = time.monotonic() + seconds
        while True:
            try:
                with open(self.report_path, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                if time.monotonic() >= end:
                    raise AssertionError("the stand-in wrote no report")
                time.sleep(0.02)

    def kids(self):
        self.wait_for(b"KIDS ", 10)
        m = re.search(rb"KIDS (\d+) (\d+)\r", self.text())
        if not m:
            raise AssertionError("the stand-in did not say which children it started")
        return int(m.group(1)), int(m.group(2))


def identities(pids):
    """(pid, creation time) of each live pid, read from the process table (no handle opened)."""
    table = {pid: created for pid, _name, created in winutil.process_table()}
    return [(pid, table[pid]) for pid in pids if pid in table]


def alive(idents):
    """The identities of `idents` that are still running: the same pid with the same creation time."""
    table = {(pid, created) for pid, _name, created in winutil.process_table()}
    return [i for i in idents if i in table]


def children(parent):
    """[(pid, exe name)] of the processes whose parent is `parent`, from a Toolhelp snapshot."""
    snap = winutil._CreateToolhelp32Snapshot(winutil._TH32CS_SNAPPROCESS, 0)
    out = []
    try:
        entry = winutil._PROCESSENTRY32W()
        entry.dwSize = winutil.ctypes.sizeof(entry)
        ok = winutil._Process32FirstW(snap, winutil.ctypes.byref(entry))
        while ok:
            if entry.th32ParentProcessID == parent:
                out.append((entry.th32ProcessID, entry.szExeFile))
            ok = winutil._Process32NextW(snap, winutil.ctypes.byref(entry))
    finally:
        winutil._CloseHandle(snap)
    return out


def console_hosts(parent):
    return [pid for pid, name in children(parent) if name.lower() in CONSOLE_HOSTS]


def handles():
    """This process's handle count once the garbage collector has run. On Windows CPython backs
    each lock with a kernel semaphore, and a test's Run and its Session point at each other, so
    their locks wait for the cyclic collector: without it the count swings by dozens either way
    [seen 2026-11-28: +44, -55, -11 over 30 runs; with it 190 before and 190 after, by type]."""
    import gc
    gc.collect()
    return winutil.handle_count()


def wait_gone(idents, seconds):
    end = time.monotonic() + seconds
    while True:
        left = alive(idents)
        if not left or time.monotonic() >= end:
            return left
        time.sleep(0.05)


# ---------------------------------------------------------------------------------- the scenarios
# Each runs in this process or in the helper parent, and returns what it saw as plain data; the
# checks below are the same for both.

def scenario_terminal():
    """1. A terminal on all three streams, at the size asked for (and the color line, printed)."""
    with Run("raw", cols=83, rows=27) as r:
        ready = r.wait_for(b"READY") >= 0
        rep = r.report()
        out = r.text()
        return {"ready": ready, "tty": rep["tty"], "console": rep["console"], "size": rep["size"],
                "red": b"\x1b[31mRED" in out, "rgb": b"38;2;215;119;87" in out and b"48;2;61;1;0" in out,
                "box": "\u250c\u2500\u2510".encode() in out}


def scenario_keys():
    """2. 2,000 keys written one by one come back in order."""
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    sent = [alphabet[i % len(alphabet)] for i in range(2000)]
    with Run("raw") as r:
        r.wait_for(b"READY")
        start = r.mark()
        refused = sum(1 for ch in sent if not r.session.write(ch.encode()))
        end = time.monotonic() + 30
        while len(r.keys(start)) < len(sent) and time.monotonic() < end:
            time.sleep(0.05)
        got = r.keys(start)
    want = [ch.encode().hex() for ch in sent]
    first_wrong = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b), None)
    return {"sent": len(sent), "refused": refused, "got": len(got), "first_wrong": first_wrong}


def scenario_unicode():
    """3. Non-ASCII both ways: typed and printed."""
    typed = ["\u00e9", "\u2603", "\U0001F600"]
    with Run("raw") as r:
        r.wait_for(b"READY")
        start = r.mark()
        for ch in typed:
            r.session.write(ch.encode("utf-8"))
        end = time.monotonic() + 10
        while len(r.keys(start)) < len(typed) and time.monotonic() < end:
            time.sleep(0.02)
        return {"typed": [ch.encode().hex() for ch in typed], "got": r.keys(start),
                "printed": "\u00e9 \u2603 \U0001F600".encode() in r.text()}


def scenario_resize():
    """4. A resize reaches the stand-in, held to the bounds."""
    with Run("raw", cols=80, rows=24) as r:
        r.wait_for(b"READY")
        first = r.session.resize(101, 33)
        seen = r.wait_for(b"SIZE 101 33", 5) >= 0
        clamped = r.session.resize(5, 1000)
        seen_clamped = r.wait_for(b"SIZE 20 200", 5) >= 0
        return {"first": list(first), "seen": seen, "clamped": list(clamped), "seen_clamped": seen_clamped}


def scenario_ctrl_c():
    """5. Ctrl+C: a key for a raw-mode program, an interrupt for a cooked-mode one."""
    with Run("raw") as r:
        r.wait_for(b"READY")
        start = r.mark()
        r.session.write(b"\x03")
        raw_key = r.wait_for(b"KEY 03\r", 5, start) >= 0
    with Run("cooked") as r:
        r.wait_for(b"READY")
        r.session.write(b"\x03")
        interrupted = r.wait_for(b"INTERRUPTED", 5) >= 0
        r.exited.wait(5)
        code = r.exits[0][0] if r.exits else None
    return {"raw_key": raw_key, "interrupted": interrupted, "cooked_exit": code}


def scenario_exit_code():
    """6. The exit code through on_exit within half a second, after the last output."""
    with Run("raw", code=42) as r:
        r.wait_for(b"READY")
        r.session.write(b"X")
        r.exited.wait(5)
        out = r.text()
        m = re.search(rb"BYE (\d+\.\d+)\r\n", out)
        exits = list(r.exits)
        return {"exits": [[c, round(s, 3)] for c, s, _ in exits],
                "delay": round(exits[0][2] - float(m.group(1)), 3) if exits and m else None,
                "bye_before_exit": bool(m) and r.out_at_exit is not None and m.end() <= r.out_at_exit,
                "stopped": r.session.stopped}


def scenario_priority():
    """11. The priority class asked for, both ways."""
    out = {}
    for name in ("normal", "below_normal"):
        with Run("raw", priority=name) as r:
            out[name] = r.report()["priority"]
    return out


def scenario_kids_wait(out_path):
    """8, in the helper: a stand-in with its two children, then wait to be killed."""
    r = Run("raw")
    r.start()
    r.wait_for(b"READY")
    r.session.write(b"K")
    attached, detached = r.kids()
    write_json(out_path, {"ready": True, "standin": r.session.pid, "attached": attached, "detached": detached})
    time.sleep(120)


SCENARIOS = {"terminal": scenario_terminal, "keys": scenario_keys, "unicode": scenario_unicode,
             "resize": scenario_resize, "ctrl_c": scenario_ctrl_c, "exit_code": scenario_exit_code,
             "priority": scenario_priority}


def write_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def check_terminal(tc, o):
    tc.assertTrue(o["ready"])
    tc.assertEqual(o["tty"], {"stdin": True, "stdout": True, "stderr": True})
    tc.assertEqual(o["console"], {"stdin": True, "stdout": True, "stderr": True})
    tc.assertEqual(o["size"], [83, 27])
    tc.assertTrue(o["red"] and o["rgb"] and o["box"], o)


def check_keys(tc, o):
    tc.assertEqual(o["refused"], 0)
    tc.assertEqual(o["got"], o["sent"])
    tc.assertIsNone(o["first_wrong"])


def check_unicode(tc, o):
    tc.assertEqual(o["got"], o["typed"])
    tc.assertTrue(o["printed"])


def check_resize(tc, o):
    tc.assertEqual(o["first"], [101, 33])
    tc.assertTrue(o["seen"])
    tc.assertEqual(o["clamped"], [20, 200])
    tc.assertTrue(o["seen_clamped"])


def check_ctrl_c(tc, o):
    tc.assertTrue(o["raw_key"], "Ctrl+C did not reach a raw-mode program as a key")
    tc.assertTrue(o["interrupted"], "Ctrl+C did not interrupt a cooked-mode program")
    tc.assertEqual(o["cooked_exit"], 9)


def check_exit_code(tc, o):
    tc.assertEqual(len(o["exits"]), 1, o)
    tc.assertEqual(o["exits"][0][0], 42)
    tc.assertIsNotNone(o["delay"])
    tc.assertLessEqual(o["delay"], 0.5)
    tc.assertTrue(o["bye_before_exit"], "on_exit came before the program's last output")
    tc.assertFalse(o["stopped"])


def check_priority(tc, o):
    tc.assertEqual(o, {"normal": "normal", "below_normal": "below_normal"})


def start_helper(out_path, scenarios):
    """The helper parent, started as service.launch_background() starts the service (without
    breakaway: see the module's docstring)."""
    pyw = Path(sys.executable).with_name("pythonw.exe")
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    return subprocess.Popen([str(pyw if pyw.exists() else sys.executable), str(Path(__file__).resolve()), "helper",
                             out_path, scenarios], cwd=str(lib.TESTS), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags)


def end_helper(proc, seconds=15.0):
    if proc.poll() is None:
        proc.kill()
        try:
            proc.wait(seconds)
        except subprocess.TimeoutExpired:
            raise AssertionError("helper %d did not end" % proc.pid) from None


def read_json(path, until=None, seconds=120.0):
    end = time.monotonic() + seconds
    while True:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if until is None or until(data):
                return data
        except (OSError, ValueError):
            pass
        if time.monotonic() >= end:
            raise AssertionError("the helper wrote no result in %s s" % seconds)
        time.sleep(0.05)


# ---------------------------------------------------------------------------------- the tests

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class InThisProcess(unittest.TestCase):
    """The first six checks, and the priority, with this test run as the parent."""

    def test_1_a_terminal_at_the_size_asked_for(self):
        check_terminal(self, scenario_terminal())

    def test_2_two_thousand_keys_in_order(self):
        check_keys(self, scenario_keys())

    def test_3_non_ascii_both_ways(self):
        check_unicode(self, scenario_unicode())

    def test_4_a_resize_reaches_the_program(self):
        check_resize(self, scenario_resize())

    def test_5_ctrl_c(self):
        check_ctrl_c(self, scenario_ctrl_c())

    def test_6_the_exit_code_after_the_last_output(self):
        check_exit_code(self, scenario_exit_code())

    def test_11_priority_both_ways(self):
        check_priority(self, scenario_priority())


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class ThroughTheServicesParent(unittest.TestCase):
    """The same checks with a parent started the way the service is: no console, null standard
    handles, its own process group, below normal. Rules 1 and 2 only show here."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="scdash-term-helper-")
        out = os.path.join(cls.dir, "result.json")
        proc = start_helper(out, ",".join(SCENARIOS))
        try:
            cls.result = read_json(out, lambda d: d.get("done"), 180)
        finally:
            end_helper(proc)
            shutil.rmtree(cls.dir, ignore_errors=True)

    def scenario(self, name):
        o = self.result[name]
        if "error" in o:
            self.fail("in the helper: %s" % o["error"])
        return o

    def test_the_helper_is_the_services_case(self):
        p = self.result["parent"]
        self.assertFalse(p["has_console"])
        self.assertTrue(p["below_normal"])
        self.assertEqual(p["stdout"], "not a console")

    def test_1_a_terminal_at_the_size_asked_for(self):
        check_terminal(self, self.scenario("terminal"))

    def test_2_two_thousand_keys_in_order(self):
        check_keys(self, self.scenario("keys"))

    def test_3_non_ascii_both_ways(self):
        check_unicode(self, self.scenario("unicode"))

    def test_4_a_resize_reaches_the_program(self):
        check_resize(self, self.scenario("resize"))

    def test_5_ctrl_c(self):
        check_ctrl_c(self, self.scenario("ctrl_c"))

    def test_6_the_exit_code_after_the_last_output(self):
        check_exit_code(self, self.scenario("exit_code"))

    def test_11_priority_both_ways_from_a_below_normal_parent(self):
        check_priority(self, self.scenario("priority"))


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class TheTree(unittest.TestCase):
    """7 and 8: the program, a child attached to its console and a detached child, all gone."""

    def test_7_stop_ends_the_whole_tree(self):
        with Run("raw") as r:
            r.wait_for(b"READY")
            self.assertTrue(winutil.process_in_job(r.session._process, r.session._job))
            r.session.write(b"K")
            idents = identities([r.session.pid] + list(r.kids()))
            self.assertEqual(len(idents), 3)
            self.assertEqual(r.session.stats()["processes"], 3)
            hosts = r.hosts()
            self.assertEqual(len(hosts), 1)
            t = time.monotonic()
            self.assertTrue(r.session.stop())
            took = time.monotonic() - t
            self.assertEqual(len(r.exits), 1, "stop() returned before on_exit was called")
            self.assertEqual(wait_gone(idents + hosts, 2.0 - took), [])
            self.assertLess(took, 2.0)
            self.assertTrue(r.session.stopped)
            self.assertEqual(r.session.stats()["processes"], 0)
            self.assertTrue(r.session.stop())                 # again: at once
            stopped = threading.Event()
            threading.Thread(target=lambda: (r.session.stop(), stopped.set()), daemon=True).start()
            self.assertTrue(stopped.wait(1))                  # and from another thread

    def test_the_job_allows_no_breakaway(self):
        """Its one limit is kill-on-close: no JOB_OBJECT_LIMIT_BREAKAWAY_OK (0x800) or silent breakaway
        (0x1000), so a child asking to break away is refused. Read from the job itself: a breakaway
        test from a child would pass anyway while the test run sits in a job of its own that forbids
        it (test_service_helpers.contain_the_run)."""
        with Run("raw") as r:
            r.wait_for(b"READY")
            info = winutil._JOB_EXTENDED_LIMIT()
            self.assertTrue(winutil._QueryInformationJobObject(r.session._job, winutil._JOB_EXTENDED_LIMIT_CLASS,
                                                               winutil.ctypes.byref(info),
                                                               winutil.ctypes.sizeof(info), None))
            self.assertEqual(info.BasicLimitInformation.LimitFlags, winutil._JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)

    def test_what_the_program_leaves_behind_ends_with_it(self):
        with Run("raw", code=5) as r:
            r.wait_for(b"READY")
            r.session.write(b"K")
            kids = identities(list(r.kids()))
            self.assertEqual(len(kids), 2)
            r.session.write(b"X")                             # the program ends; its two children do not
            self.assertTrue(r.exited.wait(5))
            self.assertEqual(r.exits[0][0], 5)
            self.assertEqual(wait_gone(kids, 1.0), [])
            self.assertFalse(r.session.stopped)

    def test_8_the_parent_killed(self):
        d = tempfile.mkdtemp(prefix="scdash-term-helper-")
        out = os.path.join(d, "result.json")
        proc = start_helper(out, "kids_wait")
        try:
            got = read_json(out, lambda x: x.get("ready"), 60)
            idents = identities([got["standin"], got["attached"], got["detached"]])
            hosts = identities(console_hosts(proc.pid))
            self.assertEqual(len(idents), 3)
            self.assertEqual(len(hosts), 1)
            proc.kill()                                       # the service "crashes"
            proc.wait(10)
            self.assertEqual(wait_gone(idents + hosts, 2.0), [])
        finally:
            end_helper(proc)
            shutil.rmtree(d, ignore_errors=True)


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class TheReaderThread(unittest.TestCase):
    """Rule 5: the pseudo-console is never closed on the thread that reads its screen, even when
    on_output itself calls stop(); and stop() from on_output still returns with the tree gone."""

    def test_stop_from_on_output(self):
        closes = []
        real = winutil.close_pseudo_console

        def recording(console):
            closes.append(threading.current_thread().name)
            return real(console)

        result = {}

        def on_output(run, data):
            if b"READY" in run.text() and "stopped" not in result:
                result["stopped"] = None
                t = time.monotonic()
                result["stopped"] = run.session.stop()
                result["took"] = time.monotonic() - t
                result["thread"] = threading.current_thread().name

        with mock.patch.object(winutil, "close_pseudo_console", recording):
            r = Run("raw", on_output=on_output)
            try:
                r.start()
                self.assertTrue(r.exited.wait(10), "the run did not end")
                pid = r.session.pid
            finally:
                r.close()
        self.assertEqual(result.get("stopped"), True)
        self.assertLess(result["took"], 1.0, "stop() from on_output waited (for the finisher?)")
        self.assertEqual(result.get("thread"), "terminal-reader")
        self.assertEqual(closes, ["terminal-finisher"])
        self.assertEqual(alive(identities([pid])), [])

    def test_a_natural_end_closes_on_the_finisher(self):
        closes = []
        real = winutil.close_pseudo_console
        with mock.patch.object(winutil, "close_pseudo_console",
                               lambda c: (closes.append(threading.current_thread().name), real(c))):
            with Run("exit", code=4) as r:
                self.assertTrue(r.exited.wait(10))
        self.assertEqual(closes, ["terminal-finisher"])
        self.assertEqual(r.exits[0][0], 4)


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class Resizing(unittest.TestCase):
    """Sizes are applied on the writer's thread, the newest one winning (T040 findings 3 and 4)."""

    def test_a_resize_in_flight_finishes_before_the_close(self):
        """The finisher takes the console's handle out under the console's lock, so a resize that
        is inside Windows (here: slowed down) is over before the handle is closed."""
        events = []
        real_resize, real_close = winutil.resize_pseudo_console, winutil.close_pseudo_console
        started = threading.Event()

        def slow_resize(console, cols, rows):
            events.append("resize")
            started.set()
            time.sleep(0.4)
            real_resize(console, cols, rows)
            events.append("resized")

        def close(console):
            events.append("close")
            real_close(console)

        with mock.patch.object(winutil, "resize_pseudo_console", slow_resize), \
                mock.patch.object(winutil, "close_pseudo_console", close):
            with Run("raw") as r:
                r.wait_for(b"READY")
                r.session.resize(90, 30)
                self.assertTrue(started.wait(5))
                t = time.monotonic()
                self.assertTrue(r.session.stop())             # with the resize still inside "Windows"
                self.assertLess(time.monotonic() - t, 2.0)
        self.assertEqual(events, ["resize", "resized", "close"])

    def test_a_resize_during_start_is_applied(self):
        """T040 finding 3: a size asked for while start() runs reached nothing."""
        real = winutil.start_in_pseudo_console
        holder = {}

        def start_with_a_resize(*a, **k):
            out = real(*a, **k)
            holder["run"].session.resize(101, 33)             # as the page's first size post would
            return out

        with mock.patch.object(winutil, "start_in_pseudo_console", start_with_a_resize):
            r = holder["run"] = Run("raw", cols=80, rows=24)
            try:
                r.start()
                r.wait_for(b"READY")
                # Applied before the program first looked (its report says so), or after (it prints it).
                seen = r.report()["size"] == [101, 33] or r.wait_for(b"SIZE 101 33", 5) >= 0
                self.assertTrue(seen, "the size asked for during start() was lost")
            finally:
                r.close()

    def test_a_size_asked_for_before_the_start(self):
        with Run("raw", cols=80, rows=24, start=False) as r:
            self.assertEqual(r.session.resize(91, 31), (91, 31))
            r.start()
            self.assertEqual(r.report()["size"], [91, 31])

    def test_a_storm_with_a_stalled_reader_cannot_wedge_stop(self):
        """T040 finding 4: the reader held in on_output, the program flooding, 2,000 resizes; then
        stop() returns true within 5 s with the program gone, and no resize() call blocks."""
        hold, held = threading.Event(), threading.Event()

        def on_output(run, data):
            if run.flooding and not hold.is_set():
                held.set()
                hold.wait(30)

        quiet = logging.getLogger("scdash.terminal.storm-test")    # its expected warnings stay out of the run
        quiet.propagate = False
        quiet.addHandler(logging.NullHandler())
        r = Run("raw", on_output=on_output, log=quiet)
        r.flooding = False
        try:
            r.start()
            r.wait_for(b"READY")
            pid = identities([r.session.pid])
            r.flooding = True
            r.session.write(b"F")
            self.assertTrue(held.wait(5))
            slowest = [0.0]

            def storm():
                for i in range(2000):
                    t = time.monotonic()
                    r.session.resize(40 + i % 300, 10 + i % 150)
                    slowest[0] = max(slowest[0], time.monotonic() - t)
            stormer = threading.Thread(target=storm, daemon=True)
            stormer.start()
            stormer.join(10)
            self.assertFalse(stormer.is_alive(), "resize() blocked")
            self.assertLess(slowest[0], 0.1)
            result = {}
            stopper = threading.Thread(target=lambda: result.update(ok=r.session.stop(timeout=4),
                                                                    t=time.monotonic()), daemon=True)
            t0 = time.monotonic()
            stopper.start()
            stopper.join(6)
            self.assertFalse(stopper.is_alive(), "stop() did not return")
            self.assertTrue(result["ok"])
            self.assertLess(result["t"] - t0, 5.0)
            self.assertEqual(wait_gone(pid, 1.0), [])
        finally:
            hold.set()
            r.close()


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class StartFaults(unittest.TestCase):
    """What the review's mutations showed untested (T040 finding 5)."""

    def test_stop_while_start_runs(self):
        """stop() from another thread while start() is inside CreateProcessW: the run is ended once
        start() has it, and stop() returns true with the program gone."""
        real = winutil.start_in_pseudo_console
        holder, result = {}, {}

        def start_and_stop(*a, **k):
            out = real(*a, **k)
            t = threading.Thread(target=lambda: result.update(ok=holder["run"].session.stop()), daemon=True)
            t.start()
            end = time.monotonic() + 5
            while not holder["run"].session.stopped and time.monotonic() < end:
                time.sleep(0.005)
            holder["thread"] = t
            return out

        with mock.patch.object(winutil, "start_in_pseudo_console", start_and_stop):
            r = holder["run"] = Run("raw", start=False)
            try:
                r.start()
                pid = identities([r.session.pid])
                holder["thread"].join(6)
                self.assertEqual(result.get("ok"), True)
                self.assertEqual(wait_gone(pid, 1.0), [])
                self.assertEqual(len(r.exits), 1)
            finally:
                r.close()

    def test_a_thread_that_cannot_be_made(self):
        hosts = set(console_hosts(os.getpid()))
        real = threading.Thread.start

        def start(thread):
            if thread.name == "terminal-writer":
                raise RuntimeError("can't start new thread")
            return real(thread)

        r = Run("raw", start=False)
        try:
            with mock.patch.object(threading.Thread, "start", start):
                with self.assertRaises(terminal.TerminalError) as caught:
                    r.start()
            self.assertIn("no thread could be made", str(caught.exception))
            pid = r.session.pid
            self.assertIsNotNone(pid)
            self.assertEqual(wait_gone([i for i in identities([pid])], 2.0), [])
            end = time.monotonic() + 2
            while set(console_hosts(os.getpid())) - hosts and time.monotonic() < end:
                time.sleep(0.05)
            self.assertEqual(set(console_hosts(os.getpid())) - hosts, set())
            self.assertIsNone(r.session._job)
            self.assertTrue(r.session.stop())
        finally:
            r.close()

    def test_a_nul_or_a_short_path_never_reaches_windows(self):
        for program, args, words in ((PYTHON, [str(STANDIN), "raw", "x\0y"], "NUL"),
                                     ("python.exe", [str(STANDIN), "raw"], "full path")):
            with self.subTest(program=program):
                r = Run(program=program, arguments=args, start=False)
                try:
                    with self.assertRaises(terminal.TerminalError) as caught:
                        r.start()
                    self.assertIn(words, str(caught.exception))
                    self.assertNotIn("\0", str(caught.exception))
                finally:
                    r.close()

    def test_no_handle_is_inherited(self):
        """CreateProcessW with bInheritHandles false: an inheritable event of this process is not the
        same object under the same value in the program."""
        k32 = winutil.ctypes.WinDLL("kernel32", use_last_error=True)
        from ctypes import wintypes

        class SA(winutil.ctypes.Structure):
            _fields_ = [("n", wintypes.DWORD), ("sd", winutil.ctypes.c_void_p), ("inherit", wintypes.BOOL)]
        k32.CreateEventW.restype = wintypes.HANDLE
        k32.CreateEventW.argtypes = [winutil.ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        sa = SA(winutil.ctypes.sizeof(SA), None, True)
        name = "Local\\scdash-test-probe-%s" % uuid.uuid4().hex
        event = k32.CreateEventW(winutil.ctypes.byref(sa), True, False, name)
        self.assertTrue(event)
        try:
            env = dict(os.environ)
            env["SCDASH_STANDIN_PROBE"] = "%d:%s" % (event, name)
            with Run("raw", env=env) as r:
                rep = r.report()
            self.assertIs(rep["inherited"], False)
        finally:
            winutil._CloseHandle(event)


class CapturedLog(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.texts = []

    def emit(self, record):
        text = record.getMessage()
        if record.exc_info:
            text += logging.Formatter().formatException(record.exc_info)
        self.texts.append(text)


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class NothingTypedOrShownIsLogged(unittest.TestCase):
    """Rule 8: a marker that is typed, shown and put in a callback's exception reaches no log
    record, at any level, through the session's logger or the module's."""

    MARKER = "zq7Marker4b"

    def test_the_marker_is_in_no_record(self):
        capture = CapturedLog()
        loggers = [logging.getLogger("scdash.terminal"), logging.getLogger("scdash.terminal.test-run")]
        old = [(lg, lg.level) for lg in loggers]
        for lg in loggers:
            lg.setLevel(logging.DEBUG)
            lg.addHandler(capture)
        try:
            def on_output(run, data):
                raise ValueError("a callback fault with %s in it" % self.MARKER)
            argv = terminal.command(PYTHON, None, str(uuid.uuid4()), False, [], lead=[str(STANDIN), "raw", self.MARKER])
            with Run(program=argv[0], arguments=argv[1:], on_output=on_output, log=loggers[1]) as r:
                self.assertGreaterEqual(r.wait_for(self.MARKER.encode()), 0)     # shown
                start = r.mark()
                r.session.write(self.MARKER.encode())                           # typed
                end = time.monotonic() + 5
                while len(r.keys(start)) < len(self.MARKER) and time.monotonic() < end:
                    time.sleep(0.02)
                r.session.resize(90, 30)
        finally:
            for lg, level in old:
                lg.removeHandler(capture)
                lg.setLevel(level)
        self.assertTrue(any("started" in t for t in capture.texts), capture.texts)
        self.assertTrue(any("on_output raised ValueError" in t for t in capture.texts), capture.texts)
        self.assertEqual([t for t in capture.texts if self.MARKER.lower() in t.lower()], [])


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class Leftovers(unittest.TestCase):
    """9, 10 and 13."""

    def test_9_thirty_starts_and_stops_leave_the_handle_count(self):
        def once():
            with Run("raw") as r:
                self.assertGreaterEqual(r.wait_for(b"READY"), 0)
        for _ in range(3):                                    # the first runs allocate for good
            once()
        before = handles()
        for _ in range(30):
            once()
        after = handles()
        self.assertLessEqual(after - before, 2, "%d handles before, %d after" % (before, after))
        end = time.monotonic() + 2
        while any(t.name.startswith("terminal-") for t in threading.enumerate()) and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual([t.name for t in threading.enumerate() if t.name.startswith("terminal-")], [])

    def test_10_write_never_blocks_and_says_no_when_full(self):
        with Run("deaf") as r:
            r.wait_for(b"READY")
            piece = b"a" * 65536
            slowest, refused, total = 0.0, False, 0
            while total < (64 << 20):
                t = time.monotonic()
                ok = r.session.write(piece)
                slowest = max(slowest, time.monotonic() - t)
                if not ok:
                    refused = True
                    break
                total += len(piece)
            self.assertTrue(refused, "64 MB were taken by a program that reads nothing")
            self.assertLess(slowest, 0.1)
            self.assertLessEqual(r.session.queued(), terminal.WRITE_QUEUE_BYTES)
            t = time.monotonic()
            self.assertTrue(r.session.stop())
            self.assertLess(time.monotonic() - t, 5)
            self.assertFalse(r.session.write(b"a"))           # nothing runs to take it

    def test_13_a_program_that_does_not_exist(self):
        hosts = set(console_hosts(os.getpid()))
        d = tempfile.mkdtemp(prefix="scdash-term-")

        def fail():
            s = terminal.Session(os.path.join(d, "nothing-here.exe"), [], d, None, 80, 24, "normal",
                                 lambda data: None, lambda c, t: None)
            with self.assertRaises(terminal.TerminalError) as caught:
                s.start()
            self.assertIn("nothing-here.exe could not be started", str(caught.exception))
            self.assertNotIn(d, str(caught.exception))
            self.assertTrue(s.stop())
        try:
            # The first failure in a process keeps a few handles for good (a registry key, a mutex,
            # ETW registrations: the system's own first use), later ones nothing [seen 2026-11-28].
            fail()
            before = handles()
            for _ in range(5):
                fail()
        finally:
            shutil.rmtree(d, ignore_errors=True)
        end = time.monotonic() + 2
        while set(console_hosts(os.getpid())) - hosts and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(set(console_hosts(os.getpid())) - hosts, set())
        self.assertLessEqual(handles() - before, 2)

    def test_13_a_program_that_exits_at_once(self):
        with Run("exit", code=3) as r:
            self.assertTrue(r.exited.wait(5))
            self.assertEqual([e[0] for e in r.exits], [3])
            self.assertEqual(r.session.stats()["processes"], 0)
            self.assertFalse(r.session.running)
            self.assertIsNone(r.session._job)
            self.assertEqual(wait_gone(r.hosts(), 2.0), [])

    def test_a_start_is_refused_twice(self):
        with Run("raw") as r:
            with self.assertRaises(terminal.TerminalError):
                r.session.start()

    def test_stats_while_it_runs(self):
        with Run("raw") as r:
            r.wait_for(b"READY")
            s = r.session.stats()
            self.assertEqual(s["processes"], 1)
            self.assertGreater(s["peak_memory"], 1 << 20)
            self.assertGreaterEqual(s["cpu_seconds"], 0)


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class TheEnvironmentReachesTheProgram(unittest.TestCase):
    def test_the_filtered_environment_and_the_command_line(self):
        base = dict(os.environ)
        base.update({"CLAUDE_CODE_SESSION_ID": "x", "MCP_CONNECTION_NONBLOCKING": "1", "VSCODE_PID": "1",
                     "SCDASH_KEEP_ME": "1"})
        env = terminal.child_environment(base, terminal.persistent_environment_names())
        sid = str(uuid.uuid4())
        argv = terminal.command(PYTHON, "brief.md", sid, False, [], lead=[str(STANDIN), "raw"])
        with Run(program=argv[0], arguments=argv[1:], env=env) as r:
            rep = r.report()
        names = {n.upper() for n in rep["env"]}
        self.assertIn("SCDASH_KEEP_ME", names)
        self.assertIn("TERM", names)
        self.assertIn("SCBOT_SESSION_KIND", names)                # T105
        for gone in ("CLAUDE_CODE_SESSION_ID", "MCP_CONNECTION_NONBLOCKING", "VSCODE_PID"):
            self.assertNotIn(gone, names)
        self.assertEqual(rep["argv"], ["raw", "--append-system-prompt-file", "brief.md", "--name", "Dashboard",
                                       "--session-id", sid])

    def test_the_quiet_start_names_reach_the_program(self):
        # T110: the two names arrive in the program started through Session. Taken out of the base
        # and the stored names first, so only child_environment can put them there (the stand-in
        # reports names, not values; ChildEnvironment checks the values).
        quiet = {name for name, _ in terminal.ENV_DEFAULTS}
        base = {k: v for k, v in os.environ.items() if k.upper() not in quiet}
        stored = {n for n in terminal.persistent_environment_names() if n not in quiet}
        env = terminal.child_environment(base, stored)
        with Run(program=PYTHON, arguments=[str(STANDIN), "raw"], env=env) as r:
            rep = r.report()
        names = {n.upper() for n in rep["env"]}
        for name in quiet:
            self.assertIn(name, names)


# ---------------------------------------------------------------------------------- plain units

class ChildEnvironment(unittest.TestCase):
    def test_what_goes_and_what_stays(self):
        base = {"PATH": "p", "claudecode": "1", "CLAUDE_CODE_MESSAGING_TOKEN": "t", "Mcp_x": "1", "VSCODE_GIT": "1",
                "VSCODEX": "kept: no underscore", "ANTHROPIC_API_KEY": "k", "CLAUDE_CONFIG_DIR": "c",
                "TERM": "dumb", "colorterm": "no"}
        env = terminal.child_environment(base, {"claude_config_dir"})
        self.assertEqual(env, {"PATH": "p", "VSCODEX": "kept: no underscore", "ANTHROPIC_API_KEY": "k",
                               "CLAUDE_CONFIG_DIR": "c", "TERM": "xterm-256color", "COLORTERM": "truecolor",
                               "SCBOT_SESSION_KIND": "dashboard",
                               "CLAUDE_CODE_HIDE_CWD": "1", "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false"})
        self.assertEqual(base["TERM"], "dumb")                # pure: the input is left alone

    # T110 (2026-11-30): the user's ask, a quieter start: no working folder in the logo, no prompt
    # suggestions. Each of these fails with the two defaults taken out of child_environment.

    def test_the_quiet_start_defaults(self):
        env = terminal.child_environment({"PATH": "p"})
        self.assertEqual(env["CLAUDE_CODE_HIDE_CWD"], "1")
        self.assertEqual(env["CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION"], "false")
        self.assertEqual(dict(terminal.ENV_DEFAULTS), {"CLAUDE_CODE_HIDE_CWD": "1",
                                                       "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false"})

    def test_an_inherited_value_that_is_not_stored_is_replaced(self):
        # A parent Claude Code session's own setting is not the user's choice for this program.
        base = {"PATH": "p", "CLAUDE_CODE_HIDE_CWD": "0", "claude_code_enable_prompt_suggestion": "true"}
        env = terminal.child_environment(base, {"PATH"})
        self.assertEqual(env, {"PATH": "p", "TERM": "xterm-256color", "COLORTERM": "truecolor",
                               "SCBOT_SESSION_KIND": "dashboard",
                               "CLAUDE_CODE_HIDE_CWD": "1", "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false"})

    def test_a_stored_value_wins(self):
        # The user's or the system's stored environment defines the name: the value the service
        # inherited is kept, under its own spelling, and no second spelling of the name is added
        # (Windows would see the name twice).
        base = {"PATH": "p", "claude_code_hide_cwd": "0", "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "true"}
        before = dict(base)
        env = terminal.child_environment(base, {"CLAUDE_CODE_HIDE_CWD", "claude_code_enable_prompt_suggestion"})
        self.assertEqual(env, {"PATH": "p", "claude_code_hide_cwd": "0", "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "true",
                               "TERM": "xterm-256color", "COLORTERM": "truecolor",
                               "SCBOT_SESSION_KIND": "dashboard"})
        self.assertEqual(base, before)                        # pure

    def test_the_guard_is_told_this_is_the_dashboards_session(self):
        # T105: always "dashboard", under one spelling, whatever is inherited or stored: the SCBOT
        # guard's hooks inherit it and label this session DASH-N (tools/scbot.py, DASHBOARD_KIND).
        cases = (({"PATH": "p"}, set()),
                 ({"PATH": "p", "scbot_session_kind": "other"}, {"SCBOT_SESSION_KIND"}),
                 ({"PATH": "p", "SCBOT_SESSION_KIND": ""}, set()))
        for base, stored in cases:
            env = terminal.child_environment(base, stored)
            self.assertEqual([(k, v) for k, v in env.items() if k.upper() == "SCBOT_SESSION_KIND"],
                             [("SCBOT_SESSION_KIND", "dashboard")], base)

    def test_a_stored_name_the_service_did_not_inherit_gets_the_default(self):
        # Only the stored names are known, not their values: with nothing inherited, the default.
        env = terminal.child_environment({"PATH": "p"}, {"CLAUDE_CODE_HIDE_CWD"})
        self.assertEqual(env["CLAUDE_CODE_HIDE_CWD"], "1")
        self.assertEqual(env["CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION"], "false")

    def test_persistent_names_are_names(self):
        names = terminal.persistent_environment_names()
        self.assertIsInstance(names, frozenset)
        if winutil.IS_WINDOWS:
            self.assertIn("PATH", names)
            self.assertTrue(all(n == n.upper() for n in names))


class ComposeBrief(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="scdash-brief-"))
        (self.root / "SCBOT.md").write_bytes(b"the brief\n")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def refused(self, brief, words):
        with self.assertRaises(terminal.TerminalError) as caught:
            terminal.compose_brief(self.root, brief, "note")
        self.assertIn(words, str(caught.exception))
        self.assertNotIn(str(self.root), str(caught.exception))
        return str(caught.exception)

    def test_the_note_an_empty_line_the_text(self):
        self.assertEqual(terminal.compose_brief(self.root, "SCBOT.md", "note"), "note\n\nthe brief\n")
        self.assertTrue(terminal.compose_brief(self.root, "SCBOT.md").startswith(terminal.DEFAULT_NOTE + "\n\n"))

    def test_a_byte_order_mark_is_dropped(self):
        (self.root / "b.md").write_bytes(b"\xef\xbb\xbfhello")
        self.assertEqual(terminal.compose_brief(self.root, "b.md", "n"), "n\n\nhello")

    def test_in_a_folder(self):
        (self.root / "sub").mkdir()
        (self.root / "sub" / "x.md").write_text("x", encoding="utf-8")
        self.assertEqual(terminal.compose_brief(self.root, "sub/x.md", "n"), "n\n\nx")

    def test_outside_the_root(self):
        outside = self.root.parent / ("outside-%s.md" % uuid.uuid4().hex)
        outside.write_text("x", encoding="utf-8")
        try:
            self.refused("../" + outside.name, "inside the project folder")
            self.refused(str(outside), "inside the project folder")
            self.refused("", "inside the project folder")
        finally:
            outside.unlink()

    def test_not_there(self):
        self.refused("nope.md", "nope.md was not found")
        self.refused("SCBOT.md/x.md", "was not found")

    def test_through_a_link(self):
        target = Path(tempfile.mkdtemp(prefix="scdash-brief-target-"))
        try:
            (target / "x.md").write_text("x", encoding="utf-8")
            if winutil.IS_WINDOWS:
                import _winapi
                _winapi.CreateJunction(str(target), str(self.root / "linked"))
            else:
                os.symlink(target, self.root / "linked")
            try:
                self.refused("linked/x.md", "through a link")
            finally:
                os.rmdir(self.root / "linked")                # the link only, not what it points to
            try:
                os.symlink(self.root / "SCBOT.md", self.root / "file-link.md")
            except OSError:
                pass                                          # no right to make a file link here
            else:
                self.refused("file-link.md", "through a link")
        finally:
            shutil.rmtree(target, ignore_errors=True)

    def test_a_hard_link(self):
        os.link(self.root / "SCBOT.md", self.root / "second-name.md")
        self.refused("SCBOT.md", "more than one name")

    def test_too_large(self):
        (self.root / "big.md").write_bytes(b"a" * (terminal.BRIEF_MAX_BYTES + 1))
        self.refused("big.md", "larger than 256 KB")
        (self.root / "fits.md").write_bytes(b"a" * terminal.BRIEF_MAX_BYTES)
        self.assertEqual(len(terminal.compose_brief(self.root, "fits.md", "")), terminal.BRIEF_MAX_BYTES + 2)

    def test_a_nul(self):
        (self.root / "nul.md").write_bytes(b"a\x00b")
        self.refused("nul.md", "NUL character")

    def test_a_file_swapped_between_the_check_and_the_read(self):
        other = os.stat(self.root)                            # any other object's identity
        with mock.patch.object(terminal.os, "fstat", lambda fd: other):
            self.refused("SCBOT.md", "changed while it was read")

    def test_not_utf8(self):
        (self.root / "latin.md").write_bytes("caf\u00e9".encode("latin-1"))
        self.refused("latin.md", "not UTF-8")

    def test_a_folder(self):
        (self.root / "dir.md").mkdir()
        self.refused("dir.md", "not a plain file")


class Command(unittest.TestCase):
    SID = "12345678-1234-5678-1234-567812345678"

    def test_both_forms(self):
        self.assertEqual(terminal.command("C:\\p\\claude.exe", "C:\\b\\brief.md", self.SID, False, ["--model", "x"]),
                         ["C:\\p\\claude.exe", "--model", "x", "--append-system-prompt-file", "C:\\b\\brief.md",
                          "--name", "Dashboard", "--session-id", self.SID])
        self.assertEqual(terminal.command("claude.exe", "b.md", self.SID.upper(), True),
                         ["claude.exe", "--append-system-prompt-file", "b.md", "--name", "Dashboard",
                          "--resume", self.SID])

    def test_no_brief(self):
        self.assertEqual(terminal.command("claude.exe", None, self.SID, False, []),
                         ["claude.exe", "--name", "Dashboard", "--session-id", self.SID])

    def test_not_a_conversation_id(self):
        with self.assertRaises(terminal.TerminalError):
            terminal.command("claude.exe", None, "last", False)

    def test_approvals_off_in_every_spelling(self):
        for args in (["--dangerously-skip-permissions"], ["--DANGEROUSLY-SKIP-PERMISSIONS"],
                     ["--allow-dangerously-skip-permissions"], ["--Allow-Dangerously-Skip-Permissions=true"],
                     ["--permission-mode", "bypassPermissions"], ["--permission-mode=bypassPermissions"],
                     ["--PERMISSION-MODE", "BYPASSPERMISSIONS"], ["--permission-mode", "bypass-permissions"],
                     ["--permission-mode=Bypass_Permissions"],
                     ["--settings", '{"permissions": {"defaultMode": "bypassPermissions"}}'],
                     ["--model", "bypassPermissions"]):
            with self.subTest(args=args):
                with self.assertRaises(terminal.TerminalError):
                    terminal.command("claude.exe", None, self.SID, False, args)

    def test_what_the_review_found_passing(self):
        """T040 finding 1: each of these passed the first version."""
        for args in (["--settings", "C:\\x\\s.json"], ["--settings", '{"permissions": {"allow": ["Bash"]}}'],
                     ["--settings", '{"permissions":{"defaultMode":"\\u0062ypassPermissions"}}'],
                     ["--settings={}"], ["--allowedTools", "Bash"], ["--allowed-tools=Bash"],
                     ["--permission-mode", "acceptEdits"], ["--permission-mode=dontAsk"], ["--PERMISSION-MODE", "auto"],
                     ["--permission-prompt-tool", "x"], ["--mcp-config", "{}"], ["--plugin-dir", "x"],
                     ["--plugin-url", "x"], ["--agents", "{}"], ["--agent", "x"], ["--bg", "--exec", "cmd"],
                     ["--exec=cmd"], ["--remote-control"], ["--rc"], ["--bare"], ["--safe-mode"],
                     ["--setting-sources", "user"], ["--worktree"], ["-w"], ["--fork-session"], ["--cloud"],
                     ["--teleport"], ["--desktop"], ["--init-only"], ["--version"], ["-v"], ["--help"],
                     ["mcp", "add-json", "x", "{}"], ["hello"], ["C:\\Windows\\cmd.exe"], ["--model", "x\0y"]):
            with self.subTest(args=args):
                with self.assertRaises(terminal.TerminalError) as caught:
                    terminal.command("claude.exe", None, self.SID, False, args)
                self.assertNotIn("\0", str(caught.exception))

    def test_a_nul_anywhere(self):
        self.assertEqual(terminal.refused_argument(["--model", "a\0b"]), "an argument holds a NUL character")
        for program, brief, lead in (("c\0.exe", None, ()), ("c.exe", "b\0.md", ()), ("c.exe", None, ["x\0"])):
            with self.subTest(program=program, brief=brief, lead=lead):
                with self.assertRaises(terminal.TerminalError):
                    terminal.command(program, brief, self.SID, False, [], lead=lead)

    def test_the_lead_comes_first_and_is_not_checked(self):
        self.assertEqual(terminal.command("py.exe", None, self.SID, False, ["--verbose"], lead=["standin.py", "raw"]),
                         ["py.exe", "standin.py", "raw", "--verbose", "--name", "Dashboard", "--session-id", self.SID])

    def test_what_the_dashboard_sets_itself(self):
        for args in (["--append-system-prompt-file", "x"], ["--append-system-prompt", "x"],
                     ["--system-prompt", "x"], ["--system-prompt-file=x"], ["--session-id", self.SID],
                     ["--RESUME"], ["-r"], ["-r", self.SID], ["-rX"], ["--continue"], ["-c"], ["--print"],
                     ["-p"], ["-P"], ["--name=x"], ["-n", "x"], ["-dc"], ["--"]):
            with self.subTest(args=args):
                with self.assertRaises(terminal.TerminalError):
                    terminal.command("claude.exe", None, self.SID, False, args)

    def test_others_pass(self):
        args = ["--model", "opus", "--add-dir", "C:\\x", "-d", "--verbose", "--effort", "high"]
        self.assertEqual(terminal.command("c.exe", None, self.SID, False, args)[1:len(args) + 1], args)

    def test_not_text(self):
        with self.assertRaises(terminal.TerminalError):
            terminal.command("c.exe", None, self.SID, False, [5])


class FindProgram(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="scdash-find-"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_a_setting(self):
        exe = self.dir / "claude.EXE"
        exe.write_bytes(b"MZ")
        self.assertEqual(terminal.find_program(str(exe)), (str(exe), ""))
        cmd = self.dir / "claude.cmd"
        cmd.write_text("@echo off", encoding="ascii")
        self.assertEqual(terminal.find_program(str(cmd)), (None, "claude.cmd is not a program file (.exe)"))
        self.assertEqual(terminal.find_program("claude.exe"), (None, "claude.exe is not a full path"))
        self.assertEqual(terminal.find_program(str(self.dir / "gone.exe")), (None, "gone.exe was not found"))
        self.assertEqual(terminal.find_program(str(self.dir)), (None, "%s was not found" % self.dir.name))
        self.assertEqual(terminal.find_program("  "), (None, "the program setting is empty"))

    def test_on_the_path(self):
        exe = self.dir / "claude.EXE"
        exe.write_bytes(b"MZ")
        with mock.patch.dict(os.environ, {"PATH": str(self.dir)}):
            path, why = terminal.find_program()
        self.assertEqual((Path(path), why), (exe, ""))

    def test_only_an_exe_on_the_path(self):
        (self.dir / "claude.cmd").write_text("@echo off", encoding="ascii")
        with mock.patch.dict(os.environ, {"PATH": str(self.dir), "PATHEXT": ".CMD;.EXE"}):
            self.assertEqual(terminal.find_program(), (None, "claude.exe was not found on the PATH"))

    def test_a_cmd_earlier_does_not_hide_an_exe_later(self):
        first, second = self.dir / "first", self.dir / "second"
        first.mkdir()
        second.mkdir()
        (first / "claude.cmd").write_text("@echo off", encoding="ascii")
        (second / "claude.exe").write_bytes(b"MZ")
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([str(first), '"%s"' % second]),
                                          "PATHEXT": ".CMD;.EXE"}):
            self.assertEqual(terminal.find_program(), (str(second / "claude.exe"), ""))

    def test_not_on_the_path(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.dir)}):
            self.assertEqual(terminal.find_program(), (None, "claude.exe was not found on the PATH"))

    def test_never_from_the_working_folder(self):
        """As started from the desktop shortcut: no NoDefaultCurrentDirectoryInExePath, a claude.exe
        in the working folder, and none on the PATH, or only through a relative entry [T040]."""
        (self.dir / "claude.exe").write_bytes(b"MZ")
        empty = self.dir / "empty"
        empty.mkdir()
        here = os.getcwd()
        os.chdir(self.dir)
        try:
            env = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
            for path_value in (str(empty), ".", "", os.pathsep.join([".", str(empty)])):
                env["PATH"] = path_value
                with mock.patch.dict(os.environ, env, clear=True):
                    self.assertEqual(terminal.find_program(), (None, "claude.exe was not found on the PATH"),
                                     path_value)
        finally:
            os.chdir(here)


class Sizes(unittest.TestCase):
    def test_clamped(self):
        self.assertEqual(terminal.clamp_size(1, 1), (20, 5))
        self.assertEqual(terminal.clamp_size(1000, 1000), (400, 200))
        self.assertEqual(terminal.clamp_size(70, 41), (70, 41))

    def test_a_session_is_clamped_before_it_starts(self):
        s = terminal.Session("x.exe", [], None, None, 1, 999, "normal", None, None)
        self.assertEqual((s.cols, s.rows), (20, 200))
        self.assertEqual(s.resize(500, 2), (400, 5))
        self.assertTrue(s.stop())
        self.assertFalse(s.write(b"x"))

    def test_a_priority_is_one_of_two(self):
        with self.assertRaises(ValueError):
            terminal.Session("x.exe", [], None, None, 80, 24, "high", None, None)


class OffWindows(unittest.TestCase):
    """Off Windows the module imports, the pseudo-console is not available, and the calls raise."""

    def test_the_calls_say_no(self):
        with mock.patch.object(winutil, "IS_WINDOWS", False):
            self.assertFalse(winutil.pseudo_console_available())
            with self.assertRaises(OSError):
                winutil.pseudo_console(80, 24)
            with self.assertRaises(OSError):
                winutil.kill_on_close_job()
            self.assertEqual(winutil.stored_environment_names(), set())
            self.assertIsNone(winutil.handle_count())
            s = terminal.Session("x.exe", [], None, None, 80, 24, "normal", None, None)
            with self.assertRaises(terminal.TerminalError):
                s.start()


# ---------------------------------------------------------------------------------- the helper parent

class KeyBytes(unittest.TestCase):
    """Stage 4b-B: what a typed text becomes for Session.write() (CONTRACT.md, "Keys outside ASCII")."""

    def test_ascii_and_a_control_character_are_unchanged_in_both(self):
        for mode in terminal.KEY_MODES:
            self.assertEqual(terminal.key_bytes("ls -la\r", mode), b"ls -la\r")
            self.assertEqual(terminal.key_bytes("\x03\x1b[A", mode), b"\x03\x1b[A")

    def test_utf8(self):
        self.assertEqual(terminal.key_bytes("é", "utf8"), b"\xc3\xa9")
        self.assertEqual(terminal.key_bytes("☃", "utf8"), b"\xe2\x98\x83")
        self.assertEqual(terminal.key_bytes("\U0001F600", "utf8"), b"\xf0\x9f\x98\x80")

    def test_key_records(self):
        self.assertEqual(terminal.key_bytes("aé", "key_records"), b"a\x1b[0;0;233;1;0;1_")
        self.assertEqual(terminal.key_bytes("☃", "key_records"), b"\x1b[0;0;9731;1;0;1_")
        self.assertEqual(terminal.key_bytes("\U0001F600", "key_records"),
                         b"\x1b[0;0;55357;1;0;1_\x1b[0;0;56832;1;0;1_", "one record per UTF-16 unit")

    def test_a_lone_surrogate_is_refused_in_both(self):
        for mode in terminal.KEY_MODES:
            for text in ("\ud800", "a\udc00b", chr(0xD83D) + chr(0xDE00)):    # the last: two halves, not one character
                with self.assertRaises(terminal.TerminalError) as cm:
                    terminal.key_bytes(text, mode)
                self.assertNotIn(text, str(cm.exception))
        with self.assertRaises(ValueError):
            terminal.key_bytes("a", "raw")


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class TheStuckWriter(unittest.TestCase):
    """Stage 4b-B, test 19 (T040's probe 11 written again as a test): the reader held in on_output
    while the program floods, sizes asked one by one until the writer sits inside the resize call.
    Then write() still says yes at once, stop(5) is true within about 5 s with the program gone,
    the console host is gone while the callback is still held (the finisher's wait for the
    console's lock is bounded), on_exit has come once when the callback returns, and nothing is
    left. Fails with `stop()` returning False after its wait instead of looking at the job, and with
    the finisher waiting for the console's lock with no time limit (each seen, 2026-11-29)."""

    def test_stop_with_the_writer_inside_a_resize(self):
        gate, holding = threading.Event(), threading.Event()

        def on_output(run, data):
            if holding.is_set() and not gate.is_set():
                gate.wait(30)

        quiet = logging.getLogger("scdash.terminal.stuck-writer-test")
        quiet.propagate = False
        quiet.addHandler(logging.NullHandler())
        threads_before = {t.ident for t in threading.enumerate()}
        closes = []
        real_close = winutil.close_pseudo_console

        def recording_close(console):
            closes.append(time.monotonic())
            return real_close(console)
        patch = mock.patch.object(winutil, "close_pseudo_console", recording_close)
        patch.start()
        self.addCleanup(patch.stop)
        r = Run("raw", on_output=on_output, log=quiet)
        try:
            r.start()
            self.assertGreaterEqual(r.wait_for(b"READY"), 0)
            time.sleep(0.3)
            hosts = r.hosts()
            self.assertTrue(hosts, "no console host was seen")
            s = r.session
            program = identities([s.pid])
            holding.set()
            s.write(b"F")
            time.sleep(0.5)
            stuck = False
            for i in range(4000):
                want = s.resize(60 + i % 100, 20 + i % 30)
                end = time.monotonic() + 0.5
                while s._size_applied != want and time.monotonic() < end:
                    time.sleep(0.0005)
                if s._size_applied != want:
                    stuck = True
                    break
            self.assertTrue(stuck, "the writer never sat inside a resize")
            t = time.monotonic()
            self.assertTrue(s.write(b"zz"))
            self.assertLess(time.monotonic() - t, 0.1, "write() waited")
            result = {}
            stopper = threading.Thread(target=lambda: result.update(ok=s.stop(timeout=5), at=time.monotonic()),
                                       daemon=True)
            t0 = time.monotonic()
            stopper.start()
            stopper.join(12)
            self.assertFalse(stopper.is_alive(), "stop() did not return")
            self.assertIs(result["ok"], True)
            self.assertLess(result["at"] - t0, 6.5)
            self.assertEqual(wait_gone(program, 1.0), [], "the program outlived stop()")
            # The console is closed while the callback still holds the reader: the finisher's wait
            # for the console's lock, which the stuck resize holds, is bounded (3 s). The console
            # host itself stays until its screen pipe is drained [seen 2026-11-29].
            self.assertTrue(h_wait(lambda: closes, 6.0), "the console was not closed while the callback was held")
        finally:
            gate.set()
            self.assertTrue(r.exited.wait(15), "on_exit never came")
            r.close()
        time.sleep(0.5)
        self.assertEqual(len(r.exits), 1, "on_exit more than once")
        self.assertEqual(wait_gone(hosts, 5.0), [], "a console host was left")
        left = [t.name for t in threading.enumerate() if t.ident not in threads_before and t.name.startswith("terminal-")]
        self.assertEqual(left, [], "a thread of the run was left")


def h_wait(fn, seconds):
    end = time.monotonic() + seconds
    while not fn():
        if time.monotonic() >= end:
            return False
        time.sleep(0.02)
    return True


def helper_main(out_path, names):
    """Run as the service runs (see the module's docstring) and write what was seen."""
    winutil.below_normal_priority()
    result = {"parent": {"has_console": bool(winutil.ctypes.WinDLL("kernel32").GetConsoleWindow()),
                         "below_normal": winutil.is_below_normal(),
                         "stdout": "not a console" if sys.stdout is None or not _is_console(1) else "console"}}
    if names == "kids_wait":
        scenario_kids_wait(out_path)
        return
    for name in names.split(","):
        try:
            result[name] = SCENARIOS[name]()
        except Exception:                                     # noqa: BLE001
            result[name] = {"error": traceback.format_exc()[-3000:]}
        write_json(out_path, result)
    result["done"] = True
    write_json(out_path, result)


def _is_console(fd):
    import msvcrt
    from ctypes import wintypes
    mode = wintypes.DWORD()
    try:
        handle = msvcrt.get_osfhandle(fd)
    except OSError:
        return False
    return bool(winutil.ctypes.WinDLL("kernel32").GetConsoleMode(wintypes.HANDLE(handle), winutil.ctypes.byref(mode)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "helper":
        helper_main(sys.argv[2], sys.argv[3])
    else:
        unittest.main()
