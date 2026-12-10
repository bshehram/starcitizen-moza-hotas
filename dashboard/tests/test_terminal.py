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
it saw to a JSON file in a temporary folder, as it goes (since T131: `Progress`, and
`TheHelpersProgress` for its tests). Without breakaway: the test run may be in a job that forbids it
(test_service_helpers.contain_the_run).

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

CRASH_RECORDED = False              # the helper's Progress has recorded its crash itself


def _helper_crash_hook(kind, value, tb):
    """In the helper (this file run as a script under pythonw, with no stderr), an error nothing
    caught goes to <result file>.crash.txt, which describe_progress shows: one before Progress
    exists, even an import of the two below that fails (review T132, finding 3). Set before those
    imports; a crash Progress has written already is not written twice."""
    if CRASH_RECORDED:
        return
    try:
        with open(sys.argv[2] + ".crash.txt", "a", encoding="utf-8") as f:
            f.write("".join(traceback.format_exception(kind, value, tb)))
    except Exception:                                         # noqa: BLE001  (nowhere left to say it)
        pass


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "helper":
    sys.excepthook = _helper_crash_hook

import scdash_testlib as lib                                  # noqa: E402  (after the hook)
from scdash import terminal, winutil                          # noqa: E402

STANDIN = lib.TESTS / "terminal_standin.py"
PYTHON = str(Path(sys.executable).with_name("python.exe")) if winutil.IS_WINDOWS else sys.executable
ON_WINDOWS = winutil.pseudo_console_available()
CONSOLE_HOSTS = ("conhost.exe", "openconsole.exe")

# The helper parent's progress (T131): there, every started Run is listed until it is closed, so
# the progress file can show what a running scenario's program has printed. None in a test run.
WATCHED = None
WATCHED_LOCK = threading.Lock()
HELPER_OUT = None                   # the helper's result file, in the helper
OUT_TAIL = 1200                     # bytes of a run's output in the progress file
STACK_TAIL = 2500                   # characters of each thread's stack in it
HELPER_SECONDS = 180                # the whole helper's time limit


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
        self.arguments = arguments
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
        if WATCHED is not None:
            with WATCHED_LOCK:
                WATCHED.append(self)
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
            if WATCHED is not None:
                with WATCHED_LOCK:
                    if self in WATCHED:
                        WATCHED.remove(self)

    def snapshot(self):
        """What the helper's progress file says about this run while its scenario is running: the
        program's arguments and pid, its output so far (the last OUT_TAIL bytes), its exits, and
        whether the stand-in wrote its report. Never waits on the Session, which may be the part
        that hangs, and on the run's own lock for a second at most."""
        snap = {"arguments": [os.path.basename(a) for a in self.arguments], "pid": self.session.pid,
                "report": os.path.exists(self.report_path), "stopped": self.session.stopped}
        if not self.lock.acquire(timeout=1.0):
            snap["output"] = "(the run's lock was held for a second)"
            return snap
        try:
            snap["bytes"] = len(self.out)
            snap["output"] = repr(bytes(self.out[-OUT_TAIL:]))
            snap["exits"] = [[c, round(s, 3)] for c, s, _ in self.exits]
        finally:
            self.lock.release()
        return snap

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


def scenario_stall():
    """For TheHelpersProgress only: a stand-in that is ready, then a wait until the test lets go
    (a file named "release" beside the result file), two minutes at most."""
    release = os.path.join(os.path.dirname(HELPER_OUT), "release")
    with Run("raw") as r:
        r.wait_for(b"READY")
        end = time.monotonic() + 120
        while not os.path.exists(release) and time.monotonic() < end:
            time.sleep(0.05)
    return {}


class HelperCrash(BaseException):
    """What no scenario catches (it catches Exception), and, unlike SystemExit, what reaches
    sys.excepthook, so the hook's "not written twice" is tried too."""


def scenario_crash():
    """For TheHelpersProgress only."""
    raise HelperCrash("a crash on purpose")


TEST_ONLY = {"stall": scenario_stall, "crash": scenario_crash}    # never in the helper's own run


def write_json(path, data, seconds=10.0):
    """Write `data` through a temporary file and a rename. On Windows the rename fails (WinError 5)
    while another process has the file open, and the test polls it every 50 ms, so the rename is
    tried again for up to `seconds` [seen 2026-12-01: a reader holding the file, opened with plain
    open() or with winutil.open_shared, made os.replace raise PermissionError]. Before T131 the
    helper's write was outside its try, so one such collision would have ended it, under pythonw
    with no stderr, and the test would have waited out its 180 s for nothing."""
    tmp = "%s.%d.tmp" % (path, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    end = time.monotonic() + seconds
    while True:
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if time.monotonic() >= end:
                raise
            time.sleep(0.02)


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
    breakaway: see the module's docstring). `scenarios` None leaves the list out, which only
    TheHelpersProgress does: the helper then dies before its Progress exists."""
    pyw = Path(sys.executable).with_name("pythonw.exe")
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    return subprocess.Popen([str(pyw if pyw.exists() else sys.executable), str(Path(__file__).resolve()), "helper",
                             out_path] + ([] if scenarios is None else [scenarios]), cwd=str(lib.TESTS),
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            close_fds=True, creationflags=flags)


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
        data = read_quietly(path)
        if data is not None and (until is None or until(data)):
            return data
        if time.monotonic() >= end:
            raise AssertionError("the helper wrote no result in %s s" % seconds)
        time.sleep(0.05)


def read_quietly(path):
    """The JSON object in `path`, or None while it is missing, held or half there."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def wait_for_helper(proc, path, seconds):
    """The helper's result once it says `done`. Fails at once when the helper ends before that, and
    at the time limit, each time with what its progress file says (`describe_progress`)."""
    end = time.monotonic() + seconds
    last = None
    while True:
        data = read_quietly(path)
        if data is not None:
            last = data
            if data.get("done"):
                return data
        code = proc.poll()
        if code is not None:
            data = read_quietly(path) or last                 # its last write may have come since
            if data is not None and data.get("done"):
                return data
            raise AssertionError("the helper ended (exit code %s) before it was done.\n%s"
                                 % (code, describe_progress(data, path)))
        if time.monotonic() >= end:
            raise AssertionError("the helper was not done in %s s.\n%s" % (seconds, describe_progress(last, path)))
        time.sleep(0.05)


def describe_progress(data, path):
    """The helper's progress file in words: the scenarios that finished, with their seconds, the
    one running and for how long, each of its programs' output so far, and where the helper's main
    thread and the Session threads were at its last write; a crash's traceback."""
    lines = []
    crash = None
    try:
        with open(path + ".crash.txt", encoding="utf-8", errors="replace") as f:
            crash = f.read()[-3000:]
    except OSError:
        pass
    if data is None:
        lines.append("Its progress file was never written.")
    else:
        seconds = data.get("seconds") or {}
        done = ", ".join("%s (%s s%s)" % (n, seconds.get(n, "?"), failed_note(data.get(n)))
                         for n in data.get("finished") or []) or "none"
        lines.append("Finished: %s." % done)
        running = data.get("running")
        if running:
            age = time.time() - running.get("written", time.time())
            lines.append("Running: %s, for %s s at the last write (%.1f s ago)."
                         % (running.get("name"), running.get("seconds", 0), age))
            for run in running.get("runs") or []:
                lines.append("  a run of %s: pid %s, %s bytes, exits %s, report %s, stopped %s"
                             % (" ".join(run.get("arguments") or []), run.get("pid"), run.get("bytes"),
                                run.get("exits"), "written" if run.get("report") else "not written",
                                run.get("stopped")))
                lines.append("    its output so far: %s" % run.get("output"))
            if not running.get("runs"):
                lines.append("  no run of the stand-in was open.")
            for name, stack in (running.get("stacks") or {}).items():
                lines.append("  thread %s:\n%s" % (name, stack.rstrip()))
        else:
            lines.append("No scenario was running.")
        if data.get("waiting"):
            lines.append("Not started: %s." % ", ".join(data["waiting"]))
        if data.get("crashed"):
            crash = data["crashed"]
    if crash:
        lines.append("The helper crashed:\n%s" % crash.rstrip())
    return "\n".join(lines)


def failed_note(value):
    """", failed: <the error's last line>" for a scenario that raised (its value holds `error`),
    else nothing (review T132, finding 4: such a scenario was listed as finished, no more)."""
    if not isinstance(value, dict) or "error" not in value:
        return ""
    last = [x for x in str(value["error"]).splitlines() if x.strip()]
    return ", failed: %s" % (last[-1].strip()[:200] if last else "an error")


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
    handles, its own process group, below normal. Rules 1 and 2 only show here.

    The helper writes its progress as it goes (`helper_main`), so when it is not done in
    HELPER_SECONDS, or ends before that, the error says which scenarios finished, which one was
    running and what that one's programs had printed (T131: once, on 2026-11-30, under load, it
    gave only "the helper wrote no result in 180 s")."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="scdash-term-helper-")
        out = os.path.join(cls.dir, "result.json")
        proc = start_helper(out, ",".join(SCENARIOS))
        try:
            cls.result = wait_for_helper(proc, out, HELPER_SECONDS)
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
class TheHelpersProgress(unittest.TestCase):
    """T131: the helper's result file is written as it goes, a rename that meets the test's read
    is tried again, and a helper that hangs or ends early is named in the error. Before T131, on
    2026-11-30, the class above failed once under load with only "the helper wrote no result in
    180 s". On 2026-12-01 the helper of that day ended at its rename in 2 of 70 runs on an idle PC,
    both times with PermissionError (WinError 5), and the test then waited its 180 s; beside 24
    busy processes at normal priority, the below-normal helper ran past 180 s without hanging
    (terminal 38.6 s, keys 34.7 s, ctrl_c 52.1 s)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="scdash-term-helper-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.out = os.path.join(self.dir, "result.json")

    def helper(self, names):
        proc = start_helper(self.out, names)
        self.addCleanup(end_helper, proc)
        return proc

    def test_a_rename_waits_for_a_reader(self):
        write_json(self.out, {"n": 1})
        held = open(self.out, encoding="utf-8")
        try:
            with open(self.out + ".plain", "w", encoding="utf-8") as f:
                f.write("{}")
            with self.assertRaises(PermissionError):         # the cause, as Windows has it
                os.replace(self.out + ".plain", self.out)
            t = time.monotonic()                              # before the timer, so a slow start
            threading.Timer(0.3, held.close).start()          # cannot shorten what is measured
            write_json(self.out, {"n": 2})
            self.assertGreaterEqual(time.monotonic() - t, 0.2)
        finally:
            held.close()
        self.assertEqual(read_quietly(self.out), {"n": 2})
        self.assertEqual(sorted(os.listdir(self.dir)), ["result.json", "result.json.plain"])

    def test_a_scenario_that_hangs_is_named_with_its_output_and_the_stack(self):
        proc = self.helper("terminal,stall,keys")

        def stalled(d):
            running = d.get("running") or {}
            return running.get("name") == "stall" and any(
                "READY" in str(r.get("output")) for r in running.get("runs") or [])
        before = read_json(self.out, stalled, 120)
        self.assertFalse(before["done"])
        self.assertEqual(before["finished"], ["terminal"])
        self.assertEqual(before["waiting"], ["keys"])
        with self.assertRaises(AssertionError) as caught:
            wait_for_helper(proc, self.out, 1.0)
        text = str(caught.exception)
        self.assertIn("the helper was not done in 1.0 s.", text)
        self.assertRegex(text, r"Finished: terminal \([\d.]+ s\)\.")
        self.assertRegex(text, r"Running: stall, for [\d.]+ s at the last write")
        self.assertRegex(text, r"a run of terminal_standin\.py raw: pid \d+")
        self.assertIn("READY", text)
        self.assertIn("thread main:", text)
        self.assertIn("in scenario_stall", text)
        self.assertIn("terminal-reader", text)
        self.assertIn("Not started: keys.", text)
        open(os.path.join(self.dir, "release"), "w").close()  # it goes on, and ends by itself
        after = wait_for_helper(proc, self.out, 120)
        self.assertEqual(after["finished"], ["terminal", "stall", "keys"])
        self.assertEqual(sorted(after["seconds"]), ["keys", "stall", "terminal"])
        self.assertIsNone(after["running"])
        self.assertEqual(proc.wait(30), 0)

    def test_a_helper_that_ends_early_is_said_at_once_with_its_crash(self):
        # "At once": the error says the helper ended, which only the look at its exit gives; at
        # the time limit it would say "not done" (no bound on the time: under load the terminal
        # scenario alone took 38.6 s, review T132).
        proc = self.helper("terminal,crash,keys")
        with self.assertRaises(AssertionError) as caught:
            wait_for_helper(proc, self.out, 120)
        text = str(caught.exception)
        self.assertIn("the helper ended (exit code 1) before it was done.", text)
        self.assertRegex(text, r"Finished: terminal \([\d.]+ s\)\.")
        self.assertIn("The helper crashed:", text)
        self.assertIn("HelperCrash: a crash on purpose", text)
        self.assertIn("Not started: keys.", text)
        self.assertFalse(os.path.exists(self.out + ".crash.txt"))   # in the result, and only there

    def test_a_helper_that_dies_before_its_progress_says_why(self):
        proc = self.helper(None)                              # no scenario list: an IndexError
        with self.assertRaises(AssertionError) as caught:
            wait_for_helper(proc, self.out, 120)
        text = str(caught.exception)
        self.assertIn("the helper ended (exit code 1) before it was done.", text)
        self.assertIn("Its progress file was never written.", text)
        self.assertIn("The helper crashed:", text)
        self.assertIn("IndexError", text)

    def test_a_rename_held_past_its_time_raises_and_leaves_the_file(self):
        write_json(self.out, {"n": 1})
        with open(self.out, encoding="utf-8"):
            t = time.monotonic()
            with self.assertRaises(PermissionError):
                write_json(self.out, {"n": 2}, seconds=0.3)
            self.assertGreaterEqual(time.monotonic() - t, 0.3)
        self.assertEqual(read_quietly(self.out), {"n": 1})

    def test_a_crash_that_cannot_reach_the_result_goes_to_the_crash_file(self):
        module = sys.modules[__name__]
        p = Progress(self.out, {"parent": {}}, ["terminal"])
        with mock.patch.object(module, "write_json", side_effect=PermissionError(5, "held for good")), \
                mock.patch.object(module, "CRASH_RECORDED", False):
            p.crashed("Traceback (most recent call last):\nRuntimeError: the cause\n")
            self.assertTrue(module.CRASH_RECORDED)            # so the hook does not write it again
        self.assertTrue(p.ended.is_set())
        with open(self.out + ".crash.txt", encoding="utf-8") as f:
            self.assertEqual(f.read(), "Traceback (most recent call last):\nRuntimeError: the cause\n")
        self.assertIn("The helper crashed:\nTraceback (most recent call last):\nRuntimeError: the cause",
                      describe_progress(None, self.out))

    def test_a_scenario_that_raised_is_marked_failed(self):
        data = {"finished": ["terminal", "nosuch"], "seconds": {"terminal": 0.1, "nosuch": 0.0},
                "terminal": {"ready": True}, "running": None, "waiting": [],
                "nosuch": {"error": "Traceback (most recent call last):\nKeyError: 'nosuch'\n"}}
        self.assertIn("Finished: terminal (0.1 s), nosuch (0.0 s, failed: KeyError: 'nosuch').",
                      describe_progress(data, self.out))

    def test_an_end_just_after_the_last_read_is_still_done(self):
        write_json(self.out, {"done": False, "finished": [], "running": None})
        out = self.out

        class EndsAsItWrites:
            """A helper whose last write lands between the wait's read and its look at the exit."""
            def poll(self):
                write_json(out, {"done": True, "finished": ["terminal"]})
                return 0
        self.assertEqual(wait_for_helper(EndsAsItWrites(), self.out, 5)["finished"], ["terminal"])

    def test_a_beat_that_spans_two_scenarios_writes_nothing(self):
        module = sys.modules[__name__]
        p = Progress(self.out, {"parent": {}}, ["a", "b"])
        p.BEAT_SECONDS = 0.01
        p.t0 = time.monotonic()
        p.result["running"] = {"name": "a", "seconds": 0, "runs": [], "stacks": {}, "written": 0}
        calls, writes = [], []

        def stacks(main):
            calls.append(main)
            if len(calls) == 1:                               # the helper moves on to b meanwhile
                with p.lock:
                    p.result["running"] = {"name": "b", "seconds": 0, "runs": [], "stacks": {}, "written": 0}
                return {"main": "a's stack"}
            p.ended.set()
            return {"main": "b's stack"}

        def record(path, data, seconds=10.0):
            writes.append(json.loads(json.dumps(data["running"])))
        with mock.patch.object(module, "WATCHED", []), \
                mock.patch.object(module, "thread_stacks", side_effect=stacks), \
                mock.patch.object(module, "write_json", side_effect=record):
            beat = threading.Thread(target=p._beat, daemon=True)
            beat.start()
            beat.join(10)
        self.assertFalse(beat.is_alive())
        self.assertEqual(len(calls), 2)
        self.assertEqual(writes, [], "a's snapshot was written under b's name")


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
        # guard's hooks inherit it and label this session DASH (tools/scbot.py, DASHBOARD_KIND; DASH-N
        # until fa8c3d9).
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
    """Run as the service runs (see the module's docstring) and write what was seen: `done` false
    until every scenario has run, and the progress as it goes (`Progress`)."""
    global WATCHED, HELPER_OUT
    HELPER_OUT = out_path
    winutil.below_normal_priority()
    result = {"parent": {"has_console": bool(winutil.ctypes.WinDLL("kernel32").GetConsoleWindow()),
                         "below_normal": winutil.is_below_normal(),
                         "stdout": "not a console" if sys.stdout is None or not _is_console(1) else "console"}}
    if names == "kids_wait":
        scenario_kids_wait(out_path)
        return
    WATCHED = []
    progress = Progress(out_path, result, names.split(","))
    try:
        progress.run()
    except BaseException:
        progress.crashed(traceback.format_exc())
        raise


class Progress:
    """The helper's result file, written before each scenario, after it, and once a second while
    it runs: `done` (false until the end), `finished` and `seconds` (each finished scenario's
    time), `waiting`, and `running` (the scenario's name and seconds, a snapshot of each open
    Run, and the stacks of the helper's main thread and of the Session threads). Writes are one
    at a time. A crash goes in the file as `crashed`, or, when even that write fails, in
    `<file>.crash.txt`, which is written in place."""

    BEAT_SECONDS = 1.0

    def __init__(self, path, result, names):
        self.path, self.result, self.names = path, result, names
        self.lock = threading.Lock()
        self.ended = threading.Event()
        self.t0 = None
        self.main = threading.get_ident()
        result.update(done=False, finished=[], seconds={}, waiting=list(names), running=None)

    def run(self):
        self.write()
        beat = threading.Thread(target=self._beat, name="progress", daemon=True)
        beat.start()
        try:
            for name in self.names:
                with self.lock:
                    self.result["waiting"].remove(name)
                    self.result["running"] = {"name": name, "seconds": 0, "runs": [], "stacks": {},
                                              "written": time.time()}
                    self.t0 = time.monotonic()
                    write_json(self.path, self.result)
                try:
                    value = (SCENARIOS.get(name) or TEST_ONLY[name])()
                except Exception:                             # noqa: BLE001
                    value = {"error": traceback.format_exc()[-3000:]}
                with self.lock:
                    self.result[name] = value
                    self.result["finished"].append(name)
                    self.result["seconds"][name] = round(time.monotonic() - self.t0, 1)
                    self.result["running"] = None
                    write_json(self.path, self.result)
            with self.lock:
                self.result["done"] = True
                write_json(self.path, self.result)
        finally:
            self.ended.set()

    def write(self):
        with self.lock:
            write_json(self.path, self.result)

    def _beat(self):
        while not self.ended.wait(self.BEAT_SECONDS):
            try:
                with self.lock:
                    before = (self.result.get("running") or {}).get("name")
                with WATCHED_LOCK:
                    runs = list(WATCHED)
                snaps = [r.snapshot() for r in runs]
                stacks = thread_stacks(self.main)
                with self.lock:
                    running = self.result.get("running")
                    if running is None or running.get("name") != before or self.ended.is_set():
                        continue
                    running.update(seconds=round(time.monotonic() - self.t0, 1), runs=snaps, stacks=stacks,
                                   written=time.time())
                    write_json(self.path, self.result)
            except Exception:                                 # noqa: BLE001  (the beat only reports)
                pass

    def crashed(self, text):
        global CRASH_RECORDED
        self.ended.set()
        try:
            with self.lock:
                self.result["crashed"] = text[-3000:]
                write_json(self.path, self.result)
        except BaseException:                                 # noqa: BLE001
            with open(self.path + ".crash.txt", "w", encoding="utf-8") as f:
                f.write(text)
        CRASH_RECORDED = True


def thread_stacks(main_ident):
    """The stacks of the helper's main thread and of every Session thread ("terminal-..."), the
    last STACK_TAIL characters of each."""
    names = {t.ident: t.name for t in threading.enumerate()}
    out = {}
    for ident, frame in sys._current_frames().items():
        name = "main" if ident == main_ident else names.get(ident, "")
        if name == "main" or name.startswith("terminal-"):
            key = name if name not in out else "%s-%d" % (name, ident)
            out[key] = "".join(traceback.format_stack(frame))[-STACK_TAIL:]
    return out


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
