"""The service commands with real processes: `start` twice leaves
one instance, `stop` twice is clean, `run` refuses while an instance is healthy, a stale run.json
does not block a start, a program that is not the dashboard on the port is reported as such (even
one that claims to be it), a stop stays stopped, a service killed mid-session and started again
arrives at the same state and writes no summary twice, and a 100 MB flood does not grow the
running service's memory.

Each test uses a temporary data folder, a free port, a log of its own and a stand-in "game"
process with a made-up name. Each clean-up is registered the moment its thing exists (addCleanup),
so every one runs, even when setUp fails or another clean-up raises; a killed run is covered by the
run's job object (test_service_helpers.contain_the_run).

`start` returns once the health check answers, and an instance becomes healthy when it writes
run.json: it logs "listening on" just after that (service.py, `_run`) and reads the log after that
(`_loop`, `start_reading`). So a test that reads service.log or the session right after a start
waits for the instance's first message first (`first_message`); four of them did not, a narrow race
found in T014 (the same one test_replay.py had fixed that morning)."""
import http.server
import importlib.util
import io
import json
import os
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

import scdash_testlib as lib  # noqa: F401
import test_service_helpers as h
from scdash import config, service, window, winutil
from test_load import junk_block
from test_service import FIRST, UNSAFE, Clock, Probe, run_in_thread, settings, strings
from test_terminal_switch import ON_WINDOWS, SwitchCase   # stage S4-A, test 13

FAST = {"process_check_seconds": 2.0, "poll_seconds": 0.25, "state_save_seconds": 2.0}   # the lowest allowed
# The run's job object is expected on Windows unless the opt-out is set; then it must be on.
JOB_EXPECTED = winutil.IS_WINDOWS and os.environ.get(h.NO_JOB) != "1"


def tearDownModule():
    h.assert_only_the_run_left()


def state_or_none(port):
    """/api/state's message, or None while there is none yet (503) or nothing listens yet."""
    try:
        return h.state(port)
    except (service.NotListening, OSError, ValueError):
        return None


class CliCase(unittest.TestCase):
    def setUp(self):
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)                   # registered first, so it runs last
        self.inst.data.mkdir(parents=True)
        service.write_json(self.inst.data / "config.json", dict(FAST, port=self.inst.port))

    def cli(self, *args, **kw):
        return h.cli(*args, **kw)

    def start(self, process="nosuchgame_%d.exe" % os.getpid()):
        return self.cli("start", *self.inst.args(process=process))

    def first_message(self):
        """Wait for the instance's first message: by then it has logged "listening on" and read the
        log once (see the module's docstring). Returns it."""
        st = h.wait_until(lambda: state_or_none(self.inst.port), 15)
        self.assertTrue(st, "the instance's first message")
        return st

    def info(self):
        return service.instance_info(service.Paths(self.inst.data), self.inst.port)

    def game(self):
        g = h.FakeGame(self.inst.dir)
        self.addCleanup(g.stop)                              # before start(): a start that fails half-way too
        return g.start()

    def foreign(self, handler):
        srv = socketserver.TCPServer(("127.0.0.1", self.inst.port), handler)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return srv


class StartStop(CliCase):
    def test_start_twice_leaves_one_instance(self):
        self.inst.write_log(h.log_bytes())
        a = self.start()
        self.assertEqual(a.returncode, 0, a.stdout + a.stderr)
        self.assertIn("Started", a.stdout)
        pid = self.info()["run"]["pid"]
        self.first_message()                                 # "listening on" is logged after healthy
        b = self.start()
        self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
        self.assertIn("Already running: pid %d" % pid, b.stdout)
        self.assertTrue(self.info()["healthy"])
        self.assertEqual(self.info()["run"]["pid"], pid)
        same = [p for p, n in winutil.process_list() if n.lower() in ("pythonw.exe", "python.exe") and p == pid]
        self.assertEqual(len(same), 1)
        log = (self.inst.data / "service.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("listening on"), 1)

    def test_two_starts_at_once_leave_one_instance(self):
        self.inst.write_log(h.log_bytes())
        out = []
        ts = [threading.Thread(target=lambda: out.append(self.start())) for _ in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(60)
        self.assertEqual([r.returncode for r in out], [0, 0], [r.stdout + r.stderr for r in out])
        self.assertTrue(self.info()["healthy"])
        self.first_message()
        log = (self.inst.data / "service.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("listening on"), 1)

    def test_stop_twice_is_clean(self):
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        pid = self.info()["run"]["pid"]
        a = self.cli("stop", "--data", self.inst.data, "--port", self.inst.port)
        self.assertEqual(a.returncode, 0, a.stdout + a.stderr)
        self.assertIn("Stopped (pid %d)" % pid, a.stdout)
        self.assertTrue(h.wait_until(lambda: winutil.process_name(pid) is None, 10), "the process ended")
        self.assertFalse((self.inst.data / "run.json").exists())
        b = self.cli("stop", "--data", self.inst.data, "--port", self.inst.port)
        self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
        self.assertIn("Not running", b.stdout)

    def test_run_refuses_while_an_instance_is_healthy(self):
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        r = self.cli("run", *self.inst.args(), timeout=30)
        self.assertEqual(r.returncode, service.EXIT_RUNNING, r.stdout + r.stderr)
        self.assertIn("Already running", r.stdout)
        self.assertTrue(self.info()["healthy"])

    def test_a_stale_run_json_does_not_block_a_start(self):
        self.inst.write_log(h.log_bytes())
        service.write_json(self.inst.data / "run.json", {
            "program": "scdash", "pid": 4, "port": self.inst.port, "started": "2026-01-01T00:00:00.000Z",
            "token": "stale-token"})
        st = json.loads(self.cli("status", "--data", self.inst.data, "--json").stdout)
        self.assertFalse(st["running"])
        self.assertTrue(st["stale_run_json"])
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        run = self.info()["run"]
        self.assertNotEqual(run["token"], "stale-token")
        self.assertTrue(self.info()["healthy"])

    def test_stop_with_a_stale_run_json_removes_it(self):
        service.write_json(self.inst.data / "run.json", {
            "program": "scdash", "pid": 4, "port": self.inst.port, "started": "2026-01-01T00:00:00.000Z",
            "token": "stale-token"})
        r = self.cli("stop", "--data", self.inst.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("stale run.json", r.stdout)
        self.assertFalse((self.inst.data / "run.json").exists())

    def test_a_stop_stays_stopped_until_start(self):
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        self.assertEqual(self.cli("stop", "--data", self.inst.data).returncode, 0)
        self.assertTrue((self.inst.data / "stopped.json").exists())
        t0 = time.monotonic()
        r = self.cli("run", "--background", *self.inst.args(), timeout=30)   # what an automatic start runs
        self.assertEqual(r.returncode, 0)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertFalse(self.info()["healthy"])
        self.assertIn("not starting: stopped on purpose", (self.inst.data / "service.log").read_text(encoding="utf-8"))
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Removed the stop marker", r.stdout)
        self.assertFalse((self.inst.data / "stopped.json").exists())

    def test_status_json(self):
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        self.first_message()                                 # the session id comes with the first read
        st = json.loads(self.cli("status", "--data", self.inst.data, "--json").stdout)
        self.assertTrue(st["running"])
        s = st["status"]
        for key in ("pid", "uptime_s", "port", "game", "log", "session", "memory", "cpu_s", "pages"):
            self.assertIn(key, s)
        self.assertNotIn("token", json.dumps(st))
        self.assertTrue(s["below_normal_priority"])
        self.assertFalse(s["game"]["running"])
        self.assertEqual(s["session"]["id"], "Build(13220821) 26 Nov 26 (15 11 12)")
        text = self.cli("status", "--data", self.inst.data).stdout
        self.assertIn("Running: pid %d" % st["pid"], text)
        self.assertIn("private working set", text)


class ForeignPort(CliCase):
    def test_a_foreign_program_on_the_port_is_reported(self):
        class Plain(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"hello, not a dashboard")
        self.foreign(Plain)
        self.inst.write_log(h.log_bytes())
        r = self.start()
        self.assertEqual(r.returncode, service.EXIT_PORT, r.stdout + r.stderr)
        self.assertIn("taken by another program", r.stdout)
        self.assertNotIn("Already running", r.stdout)
        st = json.loads(self.cli("status", "--data", self.inst.data, "--port", self.inst.port, "--json").stdout)
        self.assertFalse(st["running"])
        self.assertEqual(st["port_user"], "foreign")
        r = self.cli("run", *self.inst.args(), timeout=30)
        self.assertEqual(r.returncode, service.EXIT_PORT)

    def test_a_program_claiming_to_be_the_dashboard_is_not_mistaken_for_it(self):
        class Liar(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = json.dumps({"program": "scdash", "pid": 4, "started": "2026-01-01T00:00:00.000Z"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.foreign(Liar)
        self.inst.write_log(h.log_bytes())
        r = self.start()
        self.assertEqual(r.returncode, service.EXIT_PORT, r.stdout + r.stderr)
        self.assertNotIn("Already running", r.stdout)
        self.assertFalse(self.info()["healthy"])
        r = self.cli("stop", "--data", self.inst.data, "--port", self.inst.port)
        self.assertEqual(r.returncode, 0)
        self.assertIn("Not running", r.stdout)


class Trust(CliCase):
    """run.json is trusted only as far as the live process confirms it."""

    def test_stop_never_touches_the_process_a_stale_run_json_names(self):
        bystander = self.game()                              # a live process that is not ours
        service.write_json(self.inst.data / "run.json", {
            "program": "scdash", "pid": bystander.proc.pid, "port": self.inst.port,
            "started": "2026-01-01T00:00:00.000Z", "token": "stale-token", "created": 1.0})
        r = self.cli("stop", "--data", self.inst.data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("stale run.json", r.stdout)
        self.assertIsNone(bystander.proc.poll(), "the process run.json named is still running")
        self.assertTrue(winutil.process_running(bystander.name))

    def test_healthy_needs_both_the_pid_and_the_start_time(self):
        run = {"program": "scdash", "pid": os.getpid(), "port": self.inst.port,
               "started": "2026-11-27T20:00:00.000Z", "token": "t"}
        service.write_json(self.inst.data / "run.json", run)
        answer = {}

        class Health(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = json.dumps(answer).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.foreign(Health)
        paths = service.Paths(self.inst.data)
        lock = paths.lock()
        self.assertTrue(lock.acquire())                      # stands for the live instance's own lock
        try:
            for pid, started, want in ((os.getpid(), "2026-11-27T21:00:00.000Z", False),
                                       (os.getpid() + 1, run["started"], False),
                                       (os.getpid(), run["started"], True)):
                answer.clear()
                answer.update(program="scdash", pid=pid, started=started)
                self.assertEqual(service.instance_info(paths, self.inst.port)["healthy"], want, (pid, started))
        finally:
            lock.release()
        # Review round 2: and with nobody holding the lock, the same answer is not ours.
        self.assertFalse(service.instance_info(paths, self.inst.port)["healthy"])

    def test_a_stale_run_json_cannot_be_impersonated(self):
        """With no instance holding this folder's lock, a program on run.json's port that repeats
        the health answer is not ours: status says not running, and stop sends it no token."""
        run = {"program": "scdash", "pid": 4, "port": self.inst.port, "started": "2026-11-27T20:00:00.000Z",
               "token": "the-dead-instance-token", "created": 1.0}
        service.write_json(self.inst.data / "run.json", run)
        seen = []

        class Mimic(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _ok(self, obj):
                body = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                seen.append(("GET", self.path, self.headers.get("X-SCDash-Token")))
                self._ok({"program": "scdash", "pid": run["pid"], "started": run["started"]})

            def do_POST(self):
                seen.append(("POST", self.path, self.headers.get("X-SCDash-Token")))
                self._ok({"ok": True})
        self.foreign(Mimic)
        st = json.loads(self.cli("status", "--data", self.inst.data, "--json").stdout)
        self.assertFalse(st["running"])
        self.assertEqual(st["port_user"], "foreign")
        self.assertIn("Not running", self.cli("status", "--data", self.inst.data).stdout)
        r = self.cli("stop", "--data", self.inst.data, "--wait", "2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("stale run.json", r.stdout)
        self.assertEqual([x for x in seen if x[0] != "GET"], [], "no shutdown asked of it")
        self.assertEqual([x for x in seen if x[2]], [], "and no token sent to it")

    @unittest.skipUnless(winutil.IS_WINDOWS, "suspends a process through ntdll")
    def test_a_hung_instance_is_reported_as_ours_and_left_alone(self):
        import ctypes
        self.inst.write_log(h.log_bytes())
        proc = self.inst.spawn(process="nosuchgame.exe")      # our child: we hold its handle
        run = service.read_json(self.inst.data / "run.json")
        self.assertIsInstance(run.get("created"), float)
        self.assertEqual(run["pid"], proc.pid)
        ntdll = ctypes.WinDLL("ntdll")
        handle = ctypes.c_void_p(int(proc._handle))           # the handle Popen created it with
        ntdll.NtSuspendProcess(handle)
        try:
            st = json.loads(self.cli("status", "--data", self.inst.data, "--json", timeout=60).stdout)
            self.assertTrue(st["hung"])
            self.assertFalse(st["running"])
            self.assertFalse(st["stale_run_json"])
            text = self.cli("status", "--data", self.inst.data, timeout=60).stdout
            self.assertIn("Running but not answering: pid %d" % run["pid"], text)
            self.assertNotIn("used by another program", text)
            self.assertNotIn("stale", text)
            self.assertEqual(self.cli("stop", "--data", self.inst.data, "--wait", "2", timeout=60).returncode, 1)
            self.assertEqual(self.cli("start", *self.inst.args(process="nosuchgame.exe"), "--wait", "2",
                                      timeout=60).returncode, 1)
            self.assertIsNotNone(winutil.process_name(run["pid"]), "neither command ended it")
        finally:
            ntdll.NtResumeProcess(handle)
        self.assertTrue(h.wait_until(lambda: self.info()["healthy"], 10))


class KillAndRestart(CliCase):
    def settled(self, size):
        """The instance's message once it carries the whole log of `size` bytes. status() reads the
        log offset without the lock, so the offset can be at the end before that turn's message is
        out, or before there is any message (a TypeError in 2 of 7 runs on a delayed service, the
        T014 review): wait until the offset is at the end and the message counts the events status
        counts."""
        port = self.inst.port

        def done():
            st = h.status(port) or {}
            if st.get("log", {}).get("offset") != size:
                return None
            msg = state_or_none(port)
            if msg and msg["state"]["session"]["events"] == st.get("session", {}).get("events"):
                return msg
            return None
        msg = h.wait_until(done, 15)
        self.assertTrue(msg, "a message with the whole log of %d bytes" % size)
        return msg

    def test_killed_mid_session_restarts_to_the_same_state_and_writes_no_summary_twice(self):
        whole = h.without_quit(h.log_bytes())               # the game will "crash" at the end
        part1 = whole[:whole.rfind(b"\n", 0, len(whole) // 2) + 1]
        self.inst.write_log(part1)
        game = self.game()
        first = self.inst.spawn(process=game.name)           # a child of the test, so it can crash it
        port = self.inst.port
        self.assertTrue(h.wait_until(lambda: (h.status(port) or {}).get("log", {}).get("offset") == len(part1), 15))
        self.inst.write_log(whole[len(part1):], "ab")
        self.assertTrue(h.wait_until(lambda: h.status(port)["game"]["running"], 5))
        before = self.settled(len(whole))["state"]
        pid1 = self.inst.crash(first)                        # killed: no clean shutdown
        self.assertTrue((self.inst.data / "run.json").exists(), "a kill leaves run.json behind")
        second = self.inst.spawn(process=game.name)
        self.assertNotEqual(self.info()["run"]["pid"], pid1)
        after = self.settled(len(whole))["state"]
        self.assertEqual(before, after)
        sessions = self.inst.data / "sessions"
        self.assertEqual(list(sessions.glob("*.json")) if sessions.is_dir() else [], [])
        game.stop()                                          # the game goes away with no quit line
        self.assertTrue(h.wait_until(lambda: sessions.is_dir() and len(list(sessions.glob("*.json"))) == 1, 15))
        sm = service.read_json(next(sessions.glob("*.json")))
        self.assertEqual(sm["ended"]["how"], "no quit line (crash or kill)")
        # the summary is written in the turn that sends the message, before it: wait for the message
        payload = h.wait_until(lambda: [m for m in [state_or_none(port)] if m and not m["service"]["game_running"]], 15)
        self.assertTrue(payload, "a message after the game went away")
        payload = payload[0]
        self.assertFalse(payload["service"]["game_running"])
        self.assertIsNotNone(payload["clock"]["session_end"])
        self.inst.crash(second)                              # killed again, then started with no game
        self.assertEqual(self.start().returncode, 0)
        self.assertTrue(h.wait_until(lambda: (h.status(port) or {}).get("log", {}).get("status") == "idle", 15))
        self.assertEqual(len(list(sessions.glob("*.json"))), 1)
        self.assertEqual(h.status(port)["summaries_written"], 0)


class StatusText(CliCase):
    def test_status_prints_no_control_text_from_the_log(self):
        """The session id is the log's first line: escapes in it (a window title, a cleared
        screen, a C1 CSI, a bidi override) reach neither the console nor --json."""
        first = FIRST.replace(b"Build(13220821) ", b"Build(13220821) \x1b]0;OWNED\x07\x1b[2J\xc2\x9b31m\xe2\x80\xaeRED ")
        self.inst.write_log(first + h.log_bytes().split(b"\n", 1)[1])
        self.assertEqual(self.start().returncode, 0)
        self.first_message()
        text = self.cli("status", "--data", self.inst.data).stdout
        self.assertIn("OWNED", text)
        self.assertIsNone(UNSAFE.search(text.replace("\n", "")), repr(text))
        raw = self.cli("status", "--data", self.inst.data, "--json").stdout
        self.assertIsNone(UNSAFE.search(raw.replace("\n", "")))
        st = json.loads(raw)
        self.assertIn("OWNED", st["status"]["session"]["id"])
        self.assertEqual([x for x in strings(st) if UNSAFE.search(x)], [])


class StatusLayout(CliCase):
    """The page's layout in `status` (stage S2): `page` in --json, with
    where it came from, and the `Layout` line of the text, the setting in words."""

    def test_the_layout_line_and_the_page_block(self):
        service.write_json(self.inst.data / "config.json", dict(FAST, port=self.inst.port, page={"orientation": "portrait"}))
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        self.first_message()
        st = json.loads(self.cli("status", "--data", self.inst.data, "--json").stdout)
        self.assertEqual(st["status"]["page"], {"orientation": "portrait", "from": "config.json",
                                                "controls": "hide"})               # plan DX §5.7; the default since Dec 12 (ST-11)
        text = self.cli("status", "--data", self.inst.data).stdout
        self.assertIn("\n  Layout    portrait (config.json)\n", text)
        # the file changed under the running instance: the next look takes it, and status says so
        service.write_json(self.inst.data / "config.json", dict(FAST, port=self.inst.port))
        self.assertTrue(h.wait_until(lambda: (h.status(self.inst.port) or {}).get("page", {}).get("from") == "default", 30))
        text = self.cli("status", "--data", self.inst.data).stdout
        self.assertIn("\n  Layout    follow the window (default)\n", text)


# ---------------------------------------------------------------------------------- T619 stage F3: status's Frames line
# T626 (review T625, finding 4; mutation M18): `status` prints its Frames line, one test per state word of
# dashboard/CLAUDE.md "The frame capture" (off, waiting, starting, capturing, unavailable, failed), each from
# a made-up `status.frames` block shaped as `Service._fr_status` makes it, through `cmd_status` itself; and
# the line of a real instance, whose switch is off by default.

class FramesLine(unittest.TestCase):
    """`cmd_status`'s Frames line for each state, the instance's answer made up."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("scdash_cli_frames_test", str(h.SCRIPT))
        cls.cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.cli)

    def line(self, frames):
        import contextlib
        import io
        import tempfile
        from scdash import task
        data = tempfile.mkdtemp(prefix="scdash-frames-line-")
        self.addCleanup(shutil.rmtree, data, True)
        info = {"healthy": True, "hung": False, "port": 47999, "run": {"pid": 4242}, "lock_held": True,
                "port_user": "scdash", "port_note": None, "health": {"pid": 4242}}
        st = {"mode": "live", "uptime_s": 5, "frames": frames}
        out = io.StringIO()
        with mock.patch.object(service, "instance_info", return_value=info), \
                mock.patch.object(service, "instance_status", return_value=st), \
                mock.patch.object(task, "autostart", return_value={}), \
                mock.patch.object(self.cli, "_autostart_words", return_value="(not looked at)"), \
                contextlib.redirect_stdout(out):
            self.assertEqual(self.cli.main(["status", "--data", data]), 0)
        text = out.getvalue()
        self.assertTrue(text.startswith("Running: pid 4242"), text)
        return [ln for ln in text.splitlines() if ln.startswith("  Frames")]

    @staticmethod
    def block(state, text, enabled=True, why_off=None, run=None, rows=0, since=None):
        return {"enabled": enabled, "why_off": why_off, "state": state, "text": text, "since": since,
                "run": run, "rows": rows}

    def test_off(self):
        self.assertEqual(self.line(self.block("off", None, enabled=False, why_off=service.FRAMES_OFF_WORDS)),
                         ["  Frames    off (frames.enabled is false in config.json)"])
        self.assertEqual(self.line(self.block("off", None, enabled=False, why_off="a replay")),
                         ["  Frames    off (a replay)"])

    def test_waiting(self):
        self.assertEqual(self.line(self.block("waiting", "Waiting for the game")),
                         ["  Frames    on: Waiting for the game"])

    def test_starting(self):
        for text in ("Starting: waiting for the game's display line in Game.log",
                     "Starting: the last run is still being written"):
            self.assertEqual(self.line(self.block("starting", text)), ["  Frames    on: " + text])

    def test_capturing_names_the_run_file_and_its_rows(self):
        run = "run-2026-12-11T19-30-00-000Z.jsonl"
        self.assertEqual(self.line(self.block("capturing", "Capturing since 7:30 PM", run=run, rows=600,
                                              since="2026-12-11T19:30:00Z")),
                         ["  Frames    on: Capturing since 7:30 PM (%s, 600 rows)" % run])

    def test_unavailable(self):
        text = "PresentMon is not installed (its SDK was not found)"
        self.assertEqual(self.line(self.block("unavailable", text, run="run-x.jsonl", rows=0)),
                         ["  Frames    on: " + text])

    def test_failed(self):
        for text in ("Stopped: the frame source stopped answering",
                     "The game's process id is not known: nothing is captured yet"):
            self.assertEqual(self.line(self.block("failed", text)), ["  Frames    on: " + text])

    def test_no_frames_block_no_line(self):
        self.assertEqual(self.line(None), [], "an older instance's status has no frames block")


class FramesLineOfAnInstance(CliCase):
    def test_a_real_instance_with_the_switch_off(self):
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        self.first_message()
        st = json.loads(self.cli("status", "--data", self.inst.data, "--json").stdout)
        self.assertEqual((st["status"]["frames"]["enabled"], st["status"]["frames"]["state"]), (False, "off"))
        text = self.cli("status", "--data", self.inst.data).stdout
        self.assertIn("\n  Frames    off (frames.enabled is false in config.json)\n", text)


# ---------------------------------------------------------------------------------- T658 stage S2: status's Stats line
# `status` prints its Stats line from `status.stats` (dashboard/STATE.md, "The stats event"), through `cmd_status`
# itself, for each form; and the line of a real instance, whose switch is off by default.

class StatsLine(unittest.TestCase):
    """`cmd_status`'s Stats line, the instance's answer made up (FramesLine's harness)."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("scdash_cli_stats_test", str(h.SCRIPT))
        cls.cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.cli)

    def line(self, stats):
        import contextlib
        import io
        import tempfile
        from scdash import task
        data = tempfile.mkdtemp(prefix="scdash-stats-line-")
        self.addCleanup(shutil.rmtree, data, True)
        info = {"healthy": True, "hung": False, "port": 47999, "run": {"pid": 4242}, "lock_held": True,
                "port_user": "scdash", "port_note": None, "health": {"pid": 4242}}
        st = {"mode": "live", "uptime_s": 5, "stats": stats}
        out = io.StringIO()
        with mock.patch.object(service, "instance_info", return_value=info), \
                mock.patch.object(service, "instance_status", return_value=st), \
                mock.patch.object(task, "autostart", return_value={}), \
                mock.patch.object(self.cli, "_autostart_words", return_value="(not looked at)"), \
                contextlib.redirect_stdout(out):
            self.assertEqual(self.cli.main(["status", "--data", data]), 0)
        return [ln for ln in out.getvalue().splitlines() if ln.startswith("  Stats")]

    @staticmethod
    def stats(enabled=True, why_off=None, sampling=True, pages=1, samples=5120, last_ms=0.9, sources=None):
        return {"enabled": enabled, "why_off": why_off, "sampling": sampling, "pages": pages, "samples": samples,
                "last_ms": last_ms, "sources": sources or {"cpu": "ok", "mem": "ok", "gpu": "ok", "cpu_power": "ok"}}

    def test_off(self):
        self.assertEqual(self.line(self.stats(enabled=False, why_off=service.STATS_OFF_WORDS, sampling=False)),
                         ["  Stats     off (stats.enabled is false in config.json)"])
        self.assertEqual(self.line(self.stats(enabled=False, why_off="a replay", sampling=False)),
                         ["  Stats     off (a replay)"])

    def test_sampling(self):
        self.assertEqual(self.line(self.stats()),
                         ["  Stats     on: sampling for 1 page, 0.9 ms a sample (gpu ok, cpu power ok)"])
        self.assertEqual(self.line(self.stats(pages=2, last_ms=1.26)),
                         ["  Stats     on: sampling for 2 pages, 1.3 ms a sample (gpu ok, cpu power ok)"])

    def test_a_source_not_read_is_named(self):
        src = {"cpu": "ok", "mem": "unavailable: no memory figures", "gpu": "unavailable: nvml.dll was not found",
               "cpu_power": "ok"}
        self.assertEqual(self.line(self.stats(sources=src)),
                         ["  Stats     on: sampling for 1 page, 0.9 ms a sample (gpu unavailable: nvml.dll was not "
                          "found, cpu power ok, memory unavailable: no memory figures)"])

    def test_no_page_open(self):
        self.assertEqual(self.line(self.stats(sampling=False, pages=0)), ["  Stats     on: no page open, not sampling"])

    def test_no_stats_block_no_line(self):
        self.assertEqual(self.line(None), [], "an older instance's status has no stats block")


class StatsLineOfAnInstance(CliCase):
    def test_a_real_instance_with_the_switch_off(self):
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        self.first_message()
        st = json.loads(self.cli("status", "--data", self.inst.data, "--json").stdout)["status"]["stats"]
        self.assertEqual((st["enabled"], st["sampling"], st["samples"], st["last_ms"]), (False, False, 0, None))
        self.assertEqual(sorted(st["sources"]), sorted(["cpu", "mem", "gpu", "cpu_power"]))
        text = self.cli("status", "--data", self.inst.data).stdout
        self.assertIn("\n  Stats     off (stats.enabled is false in config.json)\n", text)


class HeadFlood(CliCase):
    def test_huge_request_heads_cost_little_and_leave_no_memory_behind(self):
        """Review round 2: two local clients without the token sending the largest heads the
        standard library takes (100 lines of 64 KB, 6.5 MB) cost 8.5 s of CPU in 10 s, and 9 MB
        that stayed. Now a head is cut off at 16 KB."""
        self.inst.write_log(h.log_bytes())
        self.assertEqual(self.start().returncode, 0)
        port = self.inst.port
        time.sleep(1.0)
        before = h.status(port)
        line = b"X-A: " + b"a" * 65000 + b"\r\n"
        data = b"GET / HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n" % port + line * 99 + b"\r\n"
        stop = threading.Event()

        def one():
            while not stop.is_set():
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
                        s.sendall(data)
                        while s.recv(65536):
                            pass
                except OSError:
                    pass
        ts = [threading.Thread(target=one) for _ in range(2)]
        for t in ts:
            t.start()
        time.sleep(4.0)
        stop.set()
        for t in ts:
            t.join(15)
        time.sleep(1.0)
        after = h.status(port)
        cpu = after["cpu_s"] - before["cpu_s"]
        heads = (after["requests"] + after["refused"]) - (before["requests"] + before["refused"])
        grow = (after["memory"]["private_ws"] or after["memory"]["working_set"]) - \
            (before["memory"]["private_ws"] or before["memory"]["working_set"])
        sys.stderr.write("\n[4 s of 6.5 MB heads from 2 clients: %d heads, CPU +%.2f s (%.2f ms each), private "
                         "working set %+.1f MB]\n" % (heads, cpu, 1000 * cpu / max(1, heads), grow / 1e6))
        self.assertGreater(heads, 0)
        # Per head, since the cost of a connection flood follows the rate the client keeps up:
        # it was about 16 ms for a 6.5 MB head (8.5 s for 519 of them).
        self.assertLess(cpu / heads, 0.002, "CPU per head")
        self.assertLess(grow, 3e6, "memory grew by %.1f MB" % (grow / 1e6))


class Flood(CliCase):
    def test_a_100_mb_flood_does_not_grow_the_running_service(self):
        mb = int(os.environ.get("SCDASH_FLOOD_MB", "100"))
        head = h.log_bytes(0.3)
        self.inst.write_log(head)
        game = self.game()
        self.assertEqual(self.start(process=game.name).returncode, 0)
        port = self.inst.port
        self.assertTrue(h.wait_until(lambda: (h.status(port) or {}).get("log", {}).get("offset") == len(head), 15))
        time.sleep(1.0)
        before = h.status(port)["memory"]
        events = h.status(port)["session"]["events"]
        block = junk_block(1 << 20)
        with open(self.inst.log, "ab") as f:                 # appended while the service follows the log
            for _ in range(mb):
                f.write(block)
        total = len(head) + mb * len(block)
        t0 = time.monotonic()
        self.assertTrue(h.wait_until(lambda: (h.status(port) or {}).get("log", {}).get("offset") == total, 120, 0.25))
        took = time.monotonic() - t0
        after = h.status(port)["memory"]
        self.assertEqual(h.status(port)["session"]["events"], events, "junk is not an event")
        grow = (after["private_ws"] or after["working_set"]) - (before["private_ws"] or before["working_set"])
        sys.stderr.write("\n[flood %d MB read in %.1f s: private working set %.1f -> %.1f MB, peak working set "
                         "%.1f MB]\n" % (mb, took, (before["private_ws"] or 0) / 1e6, (after["private_ws"] or 0) / 1e6,
                                         (after["peak_working_set"] or 0) / 1e6))
        self.assertLess(grow, 6e6, "memory grew by %.1f MB" % (grow / 1e6))


@unittest.skipUnless(winutil.IS_WINDOWS, "breakaway from a job object is Windows'")
class Breakaway(unittest.TestCase):
    """`start` and `open` ask to leave the caller's job first, so that closing the terminal that ran
    them leaves the service and the window up, and launch without asking only when that is refused.
    In this suite every real start takes the second path, because the run's own job refuses
    breakaway (test_service_helpers.contain_the_run); these keep the first one tested."""

    BREAKAWAY = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)

    def launches(self, launch, refuse):
        flags = []

        def fake_popen(cmd, *a, **kw):
            flags.append(kw.get("creationflags", 0))
            if refuse and flags[-1] & self.BREAKAWAY:
                raise PermissionError(13, "Access is denied")      # what CreateProcess gives in such a job
            return mock.sentinel.proc
        with mock.patch("subprocess.Popen", fake_popen):
            self.assertIs(launch(), mock.sentinel.proc)
        return flags

    def check(self, launch):
        allowed = self.launches(launch, refuse=False)
        self.assertEqual(len(allowed), 1, "one launch when breakaway is allowed: %r" % allowed)
        self.assertTrue(allowed[0] & self.BREAKAWAY, "breakaway asked for first")
        refused = self.launches(launch, refuse=True)
        self.assertEqual(len(refused), 2, "a second launch only after a refusal: %r" % refused)
        self.assertTrue(refused[0] & self.BREAKAWAY)
        self.assertFalse(refused[1] & self.BREAKAWAY, "the fallback does not ask again")
        self.assertEqual(refused[0] & ~self.BREAKAWAY, refused[1] & ~self.BREAKAWAY, "and changes nothing else")
        self.assertEqual(allowed[0], refused[0])

    def test_the_service_asks_to_leave_the_job_first(self):
        # A folder and a port of the test's own: had the mock been bypassed, a real instance would
        # come up there (and be stopped by the clean-up), never on the live port or in the repo.
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        self.check(lambda: service.launch_background([str(a) for a in inst.args(process="nosuchgame.exe")]))

    def test_the_window_asks_to_leave_the_job_first(self):
        self.check(lambda: window.launch(["no-such-browser.exe", "about:blank"]))


def raised(fn, *args):
    try:
        fn(*args)
    except Exception as e:                                    # noqa: BLE001
        return e
    return None


class CleanUp(CliCase):
    def test_an_instance_still_coming_up_is_stopped_once_it_answers(self):
        """The clean-up asks again while the folder's lock is held. Until T014 it read run.json once:
        an instance holding its lock but not answering yet (here: run.json cannot be written for a
        moment, so `start` gives up waiting) was never asked to stop, outlived its test, and was
        blamed 15 s later as left running."""
        self.inst.write_log(h.log_bytes())
        block = self.inst.data / "run.json"
        block.mkdir()
        (block / "keep").write_text("a folder where run.json goes: its write fails and is retried every 2 s")
        r = self.cli("start", *self.inst.args(process="nosuchgame_%d.exe" % os.getpid()), "--wait", "2")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("did not answer", r.stdout)
        paths = service.Paths(self.inst.data)
        self.assertTrue(paths.lock().held_elsewhere(), "it holds its lock, and has no run.json")
        out = []
        t = threading.Thread(target=lambda: out.append(raised(h.end_instance, self.inst.data)))
        t0 = time.monotonic()
        t.start()
        time.sleep(1.0)
        shutil.rmtree(block)                                  # run.json can be written now: it comes up
        t.join(30)
        self.assertEqual(out, [None], "the clean-up stopped it without complaint")
        self.assertLess(time.monotonic() - t0, 12, "as soon as it answered, not after the 15 s wait")
        self.assertFalse(paths.lock().held_elsewhere())
        self.assertIn("shutdown asked for ('test clean-up')", (self.inst.data / "service.log").read_text(encoding="utf-8"))


KILLED_RUN = r'''
import json, sys, time
sys.path.insert(0, sys.argv[1])
import test_service_helpers as h            # contains this run in a job of its own, nested in the caller's
assert h.JOB_STATE == "on", h.JOB_STATE
r = h.cli("start", *json.loads(sys.argv[2]))
assert r.returncode == 0, r.stdout + r.stderr
game = h.FakeGame(sys.argv[3]).start()
print("READY " + game.name, flush=True)
time.sleep(600)
'''


@unittest.skipUnless(JOB_EXPECTED, "off Windows, or SCDASH_TEST_NO_JOB=1 is set")
class Containment(CliCase):
    """The run's job object (test_service_helpers.contain_the_run): what it holds and what it ends.
    Skipped only off Windows or with the opt-out set. Anything else that leaves the job off (a
    failed call, a broken structure) fails here: skipped on JOB_STATE, as until the T014 review, it
    passed as "OK (skipped=3)" and the stray processes could come back under a green suite."""

    def setUp(self):
        super().setUp()
        self.assertEqual(h.JOB_STATE, "on", "the run's job object is not on, so a killed run can leave its processes")

    def test_the_run_and_its_children_are_in_the_job_and_cannot_leave_it(self):
        self.assertTrue(h.in_the_job(h._kernel32().GetCurrentProcess()))
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(h.end_popen, child)
        self.assertTrue(h.in_the_job(int(child._handle)), "a child of the run is in its job")
        with self.assertRaises(OSError, msg="the job refuses breakaway, so `start` takes its fallback"):
            p = subprocess.Popen([sys.executable, "-c", "pass"],
                                 creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_BREAKAWAY_FROM_JOB)
            p.wait(30)                                        # had it started, it ends by itself

    def test_a_killed_run_leaves_none_of_its_processes(self):
        """A run killed with TerminateProcess (a timeout's kill, a stopped task) runs no clean-up at all.
        Its `start`ed instance (detached pythonw) and its stand-in game (a PING copy that would live an
        hour) end with it, because the job ends them when the killed run's handle closes."""
        self.inst.write_log(h.log_bytes())
        script = self.inst.dir / "killed_run.py"
        script.write_text(KILLED_RUN, encoding="utf-8")
        args = json.dumps([str(a) for a in self.inst.args(process="nosuchgame_%d.exe" % os.getpid())])
        run = subprocess.Popen([sys.executable, str(script), str(lib.TESTS), args, str(self.inst.dir)],
                               cwd=str(h.REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(run.stdout.close)
        self.addCleanup(h.end_popen, run)                     # runs first: cleanups go last in, first out
        first = run.stdout.readline()
        self.assertTrue(first.startswith("READY "), first + (run.stdout.read() if run.poll() is not None else ""))
        game = first.split()[1]
        self.assertTrue(self.info()["healthy"], "the run's instance is up")
        self.assertTrue(winutil.process_running(game), "and its stand-in game")
        paths = service.Paths(self.inst.data)
        rj = service.read_json(paths.run)
        self.assertIsInstance(rj.get("created"), float)
        run.kill()                                            # TerminateProcess, through our own handle
        run.wait(15)
        self.assertTrue(h.wait_until(lambda: not paths.lock().held_elsewhere(), 15), "the instance ended with the run")
        # by its pid and creation time (read from one snapshot of the process table): not a reused pid
        self.assertTrue(h.wait_until(lambda: not service.run_process_alive(rj), 15), "pid %d is gone" % rj["pid"])
        self.assertTrue(h.wait_until(lambda: not winutil.process_running(game), 15), "the stand-in game too")
        self.assertEqual(service.probe_health(self.inst.port)[0], "none", "nothing answers on its port")


@unittest.skipUnless(winutil.IS_WINDOWS, "the job object is Windows'")
class JobOptOut(unittest.TestCase):
    """Run whether or not this run has its job: a fresh import is off with SCDASH_TEST_NO_JOB=1 and
    on without it."""

    def test_the_opt_out(self):
        code = "import test_service_helpers as h; print(h.JOB_STATE)"
        for env, want in (({h.NO_JOB: "1"}, "off"), ({}, "on")):
            with self.subTest(env=env):
                e = dict(os.environ)
                e.pop(h.NO_JOB, None)
                e.update(env)
                out = subprocess.run([sys.executable, "-c", code], cwd=str(lib.TESTS), env=e, capture_output=True,
                                     text=True, timeout=60)
                self.assertEqual(out.stdout.split()[-1:], [want], out.stdout + out.stderr)



# ---------------------------------------------------------------------------------- stage S4-A, test 13: status's Terminal line
# The formatter given a made-up block for each of the
# five forms, and real instances (in this process, as test_terminal_switch's) for on, off and a replay.

class TerminalLine(unittest.TestCase):
    """The formatter of `status`'s Terminal line, each of decision 5's forms from a made-up block."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("scdash_cli_switch_test", str(h.SCRIPT))
        cls.cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.cli)

    def words(self, block, mode="live"):
        return self.cli._terminal_words(block, mode)

    def test_13_the_five_forms(self):
        on = {"enabled": True, "from": "config.json", "window_key": True, "state": "running", "seconds": 720,
              "reader": True, "processes": 1}
        self.assertEqual(self.words(on), "on (config.json); Claude running for 12 min 00 s, the window attached")
        self.assertEqual(self.words({"enabled": False, "from": "default", "window_key": True, "state": "idle",
                                     "processes": 0}), "off (default)")
        self.assertEqual(self.words({"enabled": False, "from": "config.json", "window_key": True, "state": "idle",
                                     "processes": 3}), "off (config.json); Claude is being ended (3 processes)")
        self.assertEqual(self.words({"enabled": False, "from": "refused", "refused": config.TERMINAL_NOT_A_SWITCH,
                                     "window_key": True, "state": "idle", "processes": 0}),
                         "off (config.json holds a value the switch cannot use)")
        self.assertEqual(self.words({"enabled": False}, "replay"), "none in a replay")

    def test_13_the_other_states_while_on(self):
        base = {"enabled": True, "from": "default", "window_key": True, "seconds": 5, "reader": False, "processes": 0}
        for state, text in (("idle", "Claude not running"), ("starting", "Claude starting"),
                            ("exited", "Claude has exited"), ("failed", "Claude could not be started"),
                            ("missing", "Claude Code was not found")):
            self.assertEqual(self.words(dict(base, state=state)), "on (default); %s" % text)
        self.assertEqual(self.words(dict(base, state="running")),
                         "on (default); Claude running for 5 s, no window attached")


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class StatusOfInstances(SwitchCase):
    """`status --json` and the text line from real instances: on, off and a replay."""

    def status_cli(self, svc):
        p = h.cli("status", "--data", self.inst.data, "--port", svc.port)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        line = [ln for ln in p.stdout.splitlines() if ln.startswith("  Terminal  ")]
        pj = h.cli("status", "--data", self.inst.data, "--port", svc.port, "--json")
        return line, json.loads(pj.stdout)["status"]["terminal"], p.stdout

    def test_13_on_off_and_a_replay(self):
        svc = self.start(True)
        self.running(svc)
        line, block, text = self.status_cli(svc)
        self.assertEqual(len(line), 1, text)
        self.assertRegex(line[0], r"^  Terminal  on \(config\.json\); Claude running for \d+ s, the window attached$")
        self.assertEqual((block["enabled"], block["from"], block["window_key"], block["state"]),
                         (True, "config.json", True, "running"))
        self.assertNotIn("session", json.dumps(block), "no conversation id")
        self.assertEqual(self.setting(svc, "off")[0], 200)
        self.assertTrue(h.wait_until(lambda: svc.terminal.info()["processes"] == 0, 6))
        line, block, text = self.status_cli(svc)
        self.assertEqual(line, ["  Terminal  off (config.json)"], text)
        self.assertEqual((block["enabled"], block["from"], block["processes"]), (False, "config.json", 0))
        self.stop(svc)
        rep = self.start(True, mode_of_service="replay")
        line, block, text = self.status_cli(rep)
        self.assertEqual(line, ["  Terminal  none in a replay"], text)
        self.assertEqual(block, {"enabled": False})


class PageCommand(unittest.TestCase):
    """`page` (plan T1160 stage B): the pages that stand alone, their two addresses, and the one that
    opens. The browser is always replaced: no test opens a window. The page is an invented file."""

    PAGE = b"<!DOCTYPE html><title>invented</title>"

    def setUp(self):
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)
        self.inst.data.mkdir(parents=True)
        service.write_json(self.inst.data / "config.json", {"port": self.inst.port})
        self.file = self.inst.dir / "do cs" / "daylight" / "index.html"          # a space, as in "Program Files"
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(self.PAGE)
        spec = importlib.util.spec_from_file_location("scdash_script_page", h.SCRIPT)
        self.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.script)
        self.opened, self.opens = [], True
        for what, name, new in ((config, "PAGES_DIR", self.inst.dir / "do cs"),
                                (self.script.webbrowser, "open", lambda url, *a, **kw: self.opened.append(url) or self.opens)):
            p = mock.patch.object(what, name, new)
            p.start()
            self.addCleanup(p.stop)
        self.web = "http://127.0.0.1:%d/daylight" % self.inst.port

    def page(self, *args, data=None):
        """(exit code, the lines printed)."""
        out = io.StringIO()
        with redirect_stdout(out):
            code = self.script.main(["page", *args, "--data", str(data or self.inst.data)])
        return code, out.getvalue().splitlines()

    def up(self, mode="live"):
        self.inst.write_log(h.log_bytes())
        svc = service.Service(self.inst.data, self.inst.log, settings(port=self.inst.port), mode=mode, probe=Probe(False),
                              names=lib.NAMES, clock=Clock(1.8e9))
        self.addCleanup(svc.close)
        t, _ = run_in_thread(svc)
        self.addCleanup(t.join, 30)
        self.addCleanup(svc.request_stop)
        self.assertTrue(h.wait_until(lambda: service.instance_info(svc.paths)["healthy"], 15), "the instance came up")
        return svc

    NOT_BUILT = "not built, run python tools/pages.py build"

    def listed(self, now):
        """The list: the page of these tests, then the table's others, which this folder has not."""
        want = ["daylight", "  Dashboard   " + self.web, "  File        " + self.file.as_uri(), "  Opens now   " + now]
        for name in ("ores", "blueprints", "contracts"):
            want += [name, "  Dashboard   " + self.web.replace("daylight", name),
                     "  File        " + self.file.as_uri().replace("daylight", name), "  Opens now   nothing: " + self.NOT_BUILT]
        self.assertEqual(self.page(), (0, want))
        self.assertEqual(self.opened, [], "the list opens nothing")

    def test_without_a_service_the_file(self):
        self.assertIn("/do%20cs/daylight/index.html", self.file.as_uri())
        self.listed("the file, because the dashboard is not running")
        self.assertEqual(self.page("daylight"), (0, ["Opened " + self.file.as_uri()]))
        self.assertEqual(self.opened, [self.file.as_uri()])
        self.assertEqual([p.name for p in self.inst.data.iterdir()], ["config.json"], "no service was started")

    def test_with_the_service_its_address(self):
        self.up()
        self.listed("the dashboard's address, because the dashboard is running")
        self.assertEqual(self.page("daylight"), (0, ["Opened " + self.web]))
        self.assertEqual(self.opened, [self.web])
        self.assertEqual(h.request(self.inst.port, "GET", "/daylight")[2], self.PAGE, "and that address has the page")

    def test_a_replay_does_not_count(self):
        self.up("replay")
        self.listed("the file, because what runs is a replay")
        self.assertEqual(self.page("daylight"), (0, ["Opened " + self.file.as_uri(), "  The file, because what runs is a replay"]))
        self.assertEqual(self.opened, [self.file.as_uri()])

    def test_a_service_from_before_the_page(self):
        svc = self.up()
        del svc.server.routes["/daylight"]
        why = "the running dashboard does not have this page yet: stop it and start it again"
        self.listed("the file, because " + why)
        self.assertEqual(self.page("daylight"), (0, ["Opened " + self.file.as_uri(), "  The file, because " + why]))
        self.assertEqual(self.opened, [self.file.as_uri()])

    def test_a_service_that_does_not_answer(self):
        info = {"healthy": False, "hung": True, "port": self.inst.port, "run": {"mode": "live"}}
        with mock.patch.object(service, "instance_info", lambda *a: info):
            self.assertEqual(self.page("daylight"), (0, ["Opened " + self.file.as_uri(),
                                                         "  The file, because the dashboard is running but not answering"]))
        info = dict(info, healthy=True, hung=False)                 # it ended between the two questions
        with mock.patch.object(service, "instance_info", lambda *a: info):
            self.assertEqual(self.page("daylight")[0], 0)
        self.assertEqual(self.opened, [self.file.as_uri()] * 2)

    def test_an_unknown_name(self):
        for name in ("guild", "Daylight", "/daylight", "daylight/", "", ".."):
            self.assertEqual(self.page(name), (2, ["There is no page called %r. The pages: daylight, ores, blueprints, contracts." % name]))
        self.assertEqual(self.opened, [])

    def test_a_page_not_built(self):
        self.file.unlink()
        self.assertEqual(self.page("daylight"), (1, ["The page daylight cannot be opened: " + self.NOT_BUILT]))
        self.listed("nothing: " + self.NOT_BUILT)
        self.up()                                                   # nor by a service, whose address is a 404 then
        self.assertEqual(self.page("daylight"), (1, ["The page daylight cannot be opened: " + self.NOT_BUILT]))
        self.assertEqual(self.opened, [])

    def test_no_browser(self):
        self.opens = False
        self.assertEqual(self.page("daylight"), (1, ["No browser could be opened. The page's address: " + self.file.as_uri()]))

    def test_as_a_command(self):
        r = h.cli("page", "--data", self.inst.data)                 # the repo's own page, built or not
        self.assertEqual((r.returncode, r.stdout.splitlines()[:3]), (0, [
            "daylight", "  Dashboard   " + self.web, "  File        " + (config.REPO_ROOT / "docs" / "daylight" / "index.html").as_uri()]))
        self.assertEqual(h.cli("page", "nope", "--data", self.inst.data).returncode, 2)


if __name__ == "__main__":
    unittest.main()
