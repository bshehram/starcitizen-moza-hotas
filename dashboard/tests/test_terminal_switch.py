"""Stage S4-A: the Claude terminal's switch, the service's side (design/settings/S4-terminal-switch.md,
"Tests that must exist", 1 to 13b but 13, status's Terminal line, which is in test_cli.py as the
design has it; 14, the idle cost, is a measurement written down in dashboard/CLAUDE.md, not a test).

`terminal.enabled` is live: written by `POST /api/settings` ("on" / "off" on the wire, true / false in
the file), read back through the live look, and a gate in front of the terminal's parts, which every
live instance now makes. Every program started is `terminal_standin.py` (the real `claude` never is:
scdash_testlib's fence), run by the running Python as `terminal.program`, its path and mode given as
the service's lead in code. The instances run in this process on a thread of the test (as
test_terminal_service's TermCase does), each with a temporary data folder holding a config.json the
test writes, a free port and a private folder under the run's temporary SCDASH_PRIVATE; the window's
key is got the way a window gets it (`test_service_helpers.window_cookie`). The rules alone run with
a made-up Session (test_terminal_service's FakeSession) and a stream of their own.

Which test fails with each rule taken out is in dashboard/CLAUDE.md, "Stage S4-A"."""
import json
import os
import re
import sys
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, server, service, terminal, winutil
from scdash.server import PRIVATE, ByteStream, Server
from test_service import Clock, Mono, Probe, run_in_thread
from test_terminal_service import FakeSession, Files, Events

PYTHON = str(Path(sys.executable).with_name("python.exe")) if winutil.IS_WINDOWS else sys.executable
STANDIN = lib.TESTS / "terminal_standin.py"
ON_WINDOWS = winutil.pseudo_console_available()
ROUTES = ("/api/terminal/in", "/api/terminal/size", "/api/terminal/start", "/api/terminal/stop")
GOOD = {"/api/terminal/in": {"seq": 1, "d": "a"}, "/api/terminal/size": {"cols": 80, "rows": 24},
        "/api/terminal/start": {"resume": False}, "/api/terminal/stop": {}}
OFF = {"error": "the terminal is off"}
NONCE_LINE = re.compile(rb'<meta name="scdash-style-nonce" content="([^"]*)">')
DATA_TERMINAL = re.compile(rb'data-terminal="([a-z]*)"')
VENDOR = "/vendor/xterm/xterm.js"


def config_path(inst):
    return inst.data / "config.json"


def write_config(inst, obj):
    inst.data.mkdir(parents=True, exist_ok=True)
    data = obj if isinstance(obj, bytes) else json.dumps(obj, indent=2).encode("utf-8")
    config_path(inst).write_bytes(data)


def read_config(inst):
    return json.loads(config_path(inst).read_text(encoding="utf-8"))


def terminal_block(enabled, **kw):
    b = {"enabled": enabled, "program": PYTHON, "brief": None}
    b.update(kw)
    return b


class SwitchCase(unittest.TestCase):
    """Instances in this process with a config.json the test writes; the stand-in as the program."""

    def setUp(self):
        self.inst = h.Instance()
        self.inst.write_log(h.log_bytes(0.05))
        self.inst.data.mkdir(parents=True, exist_ok=True)
        self.reports = self.inst.dir / "reports.jsonl"
        self.env = mock.patch.dict(os.environ, {"SCDASH_STANDIN_REPORTS": str(self.reports)})
        self.env.start()
        self.svcs, self.threads, self.streams = [], [], []
        self._cookies = {}

    def tearDown(self):
        try:
            for s in self.streams:
                s.close()
            for svc in self.svcs:
                svc.request_stop()
            for t in self.threads:
                t.join(30)
                self.assertFalse(t.is_alive(), "an instance of this test did not stop")
        finally:
            self.env.stop()
            self.inst.cleanup()

    # ---- instances

    def start(self, enabled=None, mode="raw", code=None, file=True, mode_of_service="live", settings=None,
              groups=None, **kw):
        """An instance whose config.json holds `terminal` = `terminal_block(enabled, **kw)` (and
        `groups`), with the settings the start reads from it (`settings` replaces those)."""
        if file and enabled is not None:
            obj = {"_comment": "a comment kept in its place"}
            obj["terminal"] = terminal_block(enabled, **kw)
            obj.update(groups or {})
            write_config(self.inst, obj)
        s = settings
        if s is None:
            s, _ = config.load_settings(self.inst.data)
            if not file or enabled is None:                # no file: the stand-in still is the program
                s["terminal"] = dict(s["terminal"], program=PYTHON, **kw)
        s = dict(s, port=self.inst.port, process_check_seconds=0.001)
        lead = [str(STANDIN), mode] + ([str(code)] if code is not None else [])
        svc = service.Service(self.inst.data, self.inst.log, s, probe=Probe(False), names=lib.NAMES,
                              clock=Clock(time.time()), mode=mode_of_service, terminal_lead=lead)
        t, _ = run_in_thread(svc)
        self.svcs.append(svc)
        self.threads.append(t)
        self.assertTrue(h.wait_until(lambda: self.health(svc.port) == 200 and svc._first_read_done, 15),
                        "the instance did not come up")
        return svc

    def stop(self, svc):
        i = self.svcs.index(svc)
        svc.request_stop()
        self.threads[i].join(30)
        self.assertFalse(self.threads[i].is_alive())
        self.inst.port = h.free_port()

    def health(self, port):
        try:
            return service.http_call(port, "GET", "/api/health")[0]
        except (service.NotListening, OSError):
            return None

    # ---- requests

    def cookie(self, svc):
        key = (svc.port, svc.token)
        if key not in self._cookies:
            self._cookies[key] = h.window_cookie(svc.port, svc.token, svc.paths.data, svc.private.given)
        return self._cookies[key]

    def change_headers(self, svc, cookie=True):
        hdr = {"Origin": "http://127.0.0.1:%d" % svc.port, "Sec-Fetch-Site": "same-origin",
               "Content-Type": "application/json", server.TOKEN_HEADER: svc.token}
        if cookie:
            hdr["Cookie"] = self.cookie(svc)
        return hdr

    def post(self, svc, path, body, cookie=True, headers=None):
        hdr = self.change_headers(svc, cookie)
        hdr.update(headers or {})
        status, _, out = h.request(svc.port, "POST", path, hdr, body)
        try:
            return status, json.loads(out.decode("utf-8")) if out else None
        except ValueError:
            return status, None

    def setting(self, svc, value, key="terminal.enabled", headers=None):
        return self.post(svc, "/api/settings", {"key": key, "value": value}, cookie=False, headers=headers)

    def stream(self, svc, cookie=True):
        extra = ("Cookie: %s" % self.cookie(svc),) if cookie else ()
        e = Events(svc.port, token=svc.token, extra=extra)
        self.streams.append(e)
        return e

    def page(self, svc):
        """GET /: (data-terminal, the nonce line's value, the policy)."""
        st, hdr, body = h.request(svc.port, "GET", "/")
        self.assertEqual(st, 200)
        return (DATA_TERMINAL.search(body).group(1).decode(), NONCE_LINE.search(body).group(1).decode(),
                hdr["content-security-policy"])

    def message_terminal(self, svc):
        latest = svc.hub.latest
        return json.loads(latest)["service"]["terminal"] if latest else None

    def agree(self, svc, want):
        """The next message says `want`, and the page served now agrees: data-terminal, a nonce in
        the page and in its policy exactly when it is on, the vendor file 200 exactly when on."""
        self.assertTrue(h.wait_until(lambda: self.message_terminal(svc) is want, 10),
                        "the message never said %s" % want)
        term, nonce, csp = self.page(svc)
        self.assertEqual(term, "on" if want else "off", "data-terminal against the message")
        self.assertEqual(bool(nonce), want, "the page's nonce against the message")
        self.assertEqual("'nonce-" in csp, want, "the policy's nonce against the message")
        if nonce:
            self.assertIn("'nonce-%s'" % nonce, csp)
        self.assertEqual(h.request(svc.port, "GET", VENDOR)[0], 200 if want else 404, "the vendor file")

    def report_lines(self):
        try:
            return [json.loads(ln) for ln in self.reports.read_text(encoding="utf-8").splitlines() if ln.strip()]
        except OSError:
            return []

    def starts(self, n, seconds=15):
        self.assertTrue(h.wait_until(lambda: len(self.report_lines()) >= n, seconds),
                        "the stand-in was started %d time(s), not %d" % (len(self.report_lines()), n))
        return self.report_lines()

    def logged(self, svc):
        try:
            return svc.paths.log.read_text(encoding="utf-8")
        except OSError:
            return ""

    def running(self, svc):
        """A reader whose attach started the stand-in, once it printed READY."""
        e = self.stream(svc)
        self.assertTrue(e.wait(lambda: b"READY" in e.output(), 15), "the stand-in did not start: %s" % e.kinds())
        self.assertTrue(e.wait_state("running"))
        return e

    def pid_alive(self, pid):
        return any(p == pid for p, _n, _c in winutil.process_table())


# ---------------------------------------------------------------------------------- 1 to 4: on and off

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class OnAndOff(SwitchCase):
    def test_1_on_from_off_through_the_endpoint(self):
        """Fails without the live look's terminal step: the file is written and nothing follows."""
        svc = self.start(False)
        before = read_config(self.inst)
        self.agree(svc, False)
        st, ans = self.setting(svc, "on")
        self.assertEqual(st, 200, ans)
        self.assertEqual((ans["value"], ans["changed"], ans["applied"], ans["settings"]["terminal.enabled"]),
                         ("on", True, True, "on"))
        after = read_config(self.inst)
        self.assertIs(after["terminal"]["enabled"], True)
        self.assertEqual(list(after), list(before), "every key and _ comment in its place")
        self.assertEqual(list(after["terminal"]), list(before["terminal"]))
        self.assertEqual({k: v for k, v in after["terminal"].items() if k != "enabled"},
                         {k: v for k, v in before["terminal"].items() if k != "enabled"})
        self.assertEqual(after["_comment"], before["_comment"])
        self.assertTrue(svc.term_on)
        self.agree(svc, True)
        self.stream(svc)
        lines = self.starts(1)
        argv = lines[0]["argv"]
        self.assertIn("--session-id", argv, "a new conversation")
        self.assertNotIn("--resume", argv)
        self.assertIn("config.json: terminal.enabled set to true from the page", self.logged(svc))
        self.assertIn("terminal on (was off)", self.logged(svc))

    def test_2_off_with_the_standin_running(self):
        svc = self.start(True)
        e = self.running(svc)
        pid = self.starts(1)[0]["pid"]
        self.assertTrue(self.pid_alive(pid))
        t0 = time.monotonic()
        st, ans = self.setting(svc, "off")
        self.assertEqual(st, 200, ans)
        self.assertLess(time.monotonic() - t0, 3.0, "the answer does not wait for the tree")
        self.assertEqual((ans["settings"]["terminal.enabled"], ans["applied"]), ("off", True))
        self.assertTrue(h.wait_until(lambda: svc.terminal.info()["processes"] == 0, 6), "the job still holds processes")
        self.assertFalse(self.pid_alive(pid), "the stand-in outlived the switch")
        self.assertIs(json.loads(svc.private.read(terminal.STATE_FILE, 4096))["running"], False)
        self.assertTrue(e.wait(lambda: e.closed, 5), "the reader attached was not ended")
        so = svc.terminal.status_object()
        self.assertEqual((so["state"], so["why"], so["exit_code"]), ("idle", terminal.WHY_OFF, None))
        self.assertEqual(self.post(svc, "/api/terminal/in", {"seq": 1, "d": "a"}), (503, OFF))
        e2 = self.stream(svc)
        self.assertTrue(e2.wait(lambda: e2.status is not None and e2.closed, 10))
        self.assertEqual(e2.status, 503)
        self.assertEqual(e2.kinds(), [], "refused before any event")
        # Without the key: the guard first.
        self.assertEqual(self.post(svc, "/api/terminal/in", {"seq": 1, "d": "a"}, cookie=False)[0], 403)
        st, _, _ = h.request(svc.port, "GET", "/api/terminal/out",
                             {server.TOKEN_HEADER: svc.token, "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(st, 403)
        self.agree(svc, False)
        self.assertEqual(len(self.report_lines()), 1, "nothing started again")
        self.assertIn("terminal off (was on)", self.logged(svc))
        # one line for each flip, the service's (review T112's nit: the terminal logged a second one)
        self.assertNotIn("terminal: switched", self.logged(svc))

    def test_3_off_then_on_starts_a_new_conversation(self):
        """Fails without `_visit_used` reset by the switch: the next reader gets no autostart."""
        svc = self.start(True)
        e = self.running(svc)
        first = self.starts(1)[0]["argv"]
        self.assertEqual(self.setting(svc, "off")[0], 200)
        self.assertTrue(e.wait(lambda: e.closed, 5))
        self.assertEqual(self.setting(svc, "on")[0], 200)
        self.agree(svc, True)
        self.running(svc)
        second = self.starts(2)[1]["argv"]
        self.assertIn("--session-id", second, "an autostart of a new conversation, not a resume")
        self.assertNotIn("--resume", second)
        self.assertNotEqual(second[second.index("--session-id") + 1], first[first.index("--session-id") + 1])
        self.assertTrue(svc.terminal.status_object()["resumable"])
        self.assertIs(h.status(svc.port)["terminal"]["enabled"], True)

    def test_3_from_a_standin_that_exited_by_itself(self):
        """Fails when off leaves `exited` in place: `_attached` autostarts only from `idle`."""
        svc = self.start(True)
        e = self.running(svc)
        time.sleep(max(0.0, terminal.AT_ONCE_SECONDS + 0.3 - (time.monotonic() - svc.terminal._run.started)))
        self.assertEqual(self.post(svc, "/api/terminal/in", {"seq": 1, "d": "X"})[0], 200)
        self.assertTrue(e.wait_state("exited"), e.last_status())
        self.assertEqual(e.last_status()["exit_code"], 7)
        self.assertEqual(self.setting(svc, "off")[0], 200)
        so = svc.terminal.status_object()
        self.assertEqual((so["state"], so["why"], so["exit_code"]), ("idle", terminal.WHY_OFF, None))
        self.assertEqual(self.setting(svc, "on")[0], 200)
        self.agree(svc, True)
        self.stream(svc)
        self.assertIn("--session-id", self.starts(2)[1]["argv"])
        self.assertTrue(svc.terminal.status_object()["resumable"])

    def test_3_from_a_failed_start(self):
        """The stand-in ends at once with code 5: `failed`; off and on make the next reader start it again."""
        svc = self.start(True, mode="exit", code=5)
        e = self.stream(svc)
        self.assertTrue(e.wait_state("failed"), e.last_status())
        self.starts(1)
        self.assertEqual(self.setting(svc, "off")[0], 200)
        so = svc.terminal.status_object()
        self.assertEqual((so["state"], so["why"], so["exit_code"]), ("idle", terminal.WHY_OFF, None))
        self.assertEqual(self.setting(svc, "on")[0], 200)
        self.agree(svc, True)
        self.stream(svc)
        self.assertIn("--session-id", self.starts(2)[1]["argv"])

    def interrupted_file(self):
        sid = str(uuid.uuid4())
        service.PrivateFiles(self.inst.data).write(terminal.STATE_FILE,
                                                   json.dumps({"session": sid, "running": True}).encode())
        return sid

    def test_3_from_interrupted_off_and_on_within_120_s(self):
        sid = self.interrupted_file()
        svc = self.start(True)
        e = self.stream(svc)
        self.assertTrue(e.wait(lambda: (e.last_status() or {}).get("interrupted") is True), e.last_status())
        time.sleep(0.5)
        self.assertEqual(self.report_lines(), [], "an interrupted run starts nothing by itself")
        self.assertEqual(self.setting(svc, "off")[0], 200)
        self.assertEqual(self.setting(svc, "on")[0], 200)
        self.agree(svc, True)
        e2 = self.stream(svc)
        argv = self.starts(1)[0]["argv"]
        self.assertIn("--session-id", argv, "a new conversation, not the two choices")
        self.assertNotIn(sid, argv)
        self.assertFalse((e2.last_status() or {}).get("interrupted"))

    def test_3_on_lets_a_cut_off_run_go_that_the_service_found_while_off(self):
        """Started off with terminal.json saying `running` true (`interrupted`), then On: the next reader
        gets a new conversation, and terminal.json says `running` false (as after the 120 s)."""
        self.interrupted_file()
        svc = self.start(False)
        self.assertTrue(h.wait_until(lambda: svc.terminal._began is not None, 5))
        self.assertTrue(svc.terminal._interrupted)
        self.assertEqual(self.setting(svc, "on")[0], 200)
        self.assertIs(json.loads(svc.private.read(terminal.STATE_FILE, 4096))["running"], False)
        self.agree(svc, True)
        self.stream(svc)
        self.assertIn("--session-id", self.starts(1)[0]["argv"])

    def test_4_off_then_a_restart_then_on_no_interrupted(self):
        """Fails if off leaves `running` true: the restarted service would call the run cut off."""
        svc = self.start(True)
        self.running(svc)
        self.assertEqual(self.setting(svc, "off")[0], 200)
        self.assertTrue(h.wait_until(lambda: svc.terminal.info()["processes"] == 0, 6))
        self.stop(svc)
        self.assertIs(json.loads(service.PrivateFiles(self.inst.data).read(terminal.STATE_FILE, 4096))["running"], False)
        svc2 = self.start(settings=config.load_settings(self.inst.data)[0])
        self.assertFalse(svc2.term_on, "the file says off")
        self.assertTrue(h.wait_until(lambda: svc2.terminal._began is not None, 5))
        self.assertFalse(svc2.terminal.status_object()["interrupted"], "no interrupted at the restart")
        self.assertEqual(self.setting(svc2, "on")[0], 200)
        e = self.stream(svc2)
        self.assertIn("--session-id", self.starts(2)[1]["argv"])
        self.assertFalse((e.last_status() or {}).get("interrupted"))


# ---------------------------------------------------------------------------------- 5, 7: the rules alone

class TerminalAlone(unittest.TestCase):
    """The deciding object with a made-up Session and a stream of its own (as TheRules)."""

    def make(self, enabled=True):
        FakeSession.how, FakeSession.made = "early", []
        FakeSession.start_gate = FakeSession.stop_gate = None
        self.addCleanup(setattr, FakeSession, "start_gate", None)
        self.addCleanup(setattr, FakeSession, "stop_gate", None)
        self.stream = ByteStream()
        self.files = Files()
        block = dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None)
        self.t = terminal.Terminal(block, lib.DASHBOARD, self.files, self.stream, lead=["x"],
                                   session_class=FakeSession, enabled=enabled)
        self.t.begin()
        self.addCleanup(self.t.close)
        return self.t

    def reader_comes(self):
        with self.stream._cond:
            self.stream._readers += 1
            self.stream._reader = self.stream._readers
        self.t._attached()

    def state(self):
        so = self.t.status_object()
        return so["state"], so["why"]

    def test_5_off_refuses_start_keys_size_stop_and_the_autostart(self):
        t = self.make()
        t.switch(False)
        self.assertEqual(t.start(False), (503, OFF))
        self.assertEqual(t.keys(1, "a"), (503, OFF))
        self.assertEqual(t.size(80, 24), (503, OFF))
        self.assertEqual(t.stop(), (503, OFF))
        self.reader_comes()
        self.assertEqual(FakeSession.made, [], "the attach started nothing")
        self.assertEqual(self.state(), ("idle", terminal.WHY_OFF))

    def test_5_keys_to_a_running_program_are_refused_after_off(self):
        t = self.make()
        self.assertEqual(t.start(False), (200, {"ok": True}))
        self.assertEqual(t.keys(1, "a"), (200, {"ok": True, "seq": 1}))
        t.switch(False)
        self.assertEqual(t.keys(2, "b"), (503, OFF))
        self.assertEqual(FakeSession.made[0].writes, [b"a"])

    def test_5_a_start_under_way_when_off_comes_is_given_up(self):
        t = self.make()
        FakeSession.start_gate = gate = threading.Event()
        th = threading.Thread(target=t.start, args=(False,), daemon=True)
        th.start()
        self.assertTrue(h.wait_until(lambda: FakeSession.made, 5), "the start did not reach the Session")
        t.switch(False)
        gate.set()
        th.join(5)
        self.assertFalse(th.is_alive())
        s = FakeSession.made[0]
        self.assertTrue(h.wait_until(lambda: s.stopped, 5), "the Session started during the off was not stopped")
        self.assertIsNone(t._run)
        self.assertEqual(self.state(), ("idle", terminal.WHY_OFF))
        self.assertIsNone(json.loads(self.files.files.get(terminal.STATE_FILE, b"null")),
                          "a start given up records no conversation")

    def test_5_off_returns_at_once_while_the_tree_takes_3_s(self):
        t = self.make()
        t.start(False)
        s = FakeSession.made[0]
        s.stop_gate = gate = threading.Event()
        self.addCleanup(gate.set)
        t0 = time.monotonic()
        t.switch(False)
        self.assertLess(time.monotonic() - t0, 0.2, "switch(False) waited for the tree")
        self.assertTrue(s.in_stop.wait(5), "the off thread did not stop the Session")
        self.assertIs(json.loads(self.files.files[terminal.STATE_FILE])["running"], False,
                      "terminal.json says running false before the tree is gone")
        self.assertEqual(self.state(), ("idle", terminal.WHY_OFF))
        gate.set()

    def test_5_close_joins_every_off_thread_still_running(self):
        """Two quick flips leave two off threads; the stop at the service's end waits for both."""
        t = self.make()
        t.start(False)
        a = FakeSession.made[0]
        a.stop_gate = gate_a = threading.Event()
        t.switch(False)
        t.switch(True)
        t.start(False)
        b = FakeSession.made[1]
        b.stop_gate = gate_b = threading.Event()
        t.switch(False)
        self.assertTrue(a.in_stop.wait(5) and b.in_stop.wait(5))
        threading.Timer(0.8, gate_b.set).start()
        threading.Timer(1.2, gate_a.set).start()
        t0 = time.monotonic()
        t.close()
        self.assertTrue(a.stopped and b.stopped, "close() returned before an off thread's stop")
        self.assertGreater(time.monotonic() - t0, 1.0)

    def test_5_off_and_on_from_interrupted_give_the_next_reader_a_new_conversation(self):
        files = Files()
        files.files[terminal.STATE_FILE] = json.dumps({"session": str(uuid.uuid4()), "running": True}).encode()
        FakeSession.how, FakeSession.made = "early", []
        FakeSession.start_gate = FakeSession.stop_gate = None
        self.stream = ByteStream()
        self.t = t = terminal.Terminal(dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None),
                                       lib.DASHBOARD, files, self.stream, lead=["x"], session_class=FakeSession)
        t.begin()
        self.addCleanup(t.close)
        self.assertTrue(t.status_object()["interrupted"])
        t.switch(False)
        t.switch(True)
        self.assertFalse(t.status_object()["interrupted"])
        self.reader_comes()
        self.assertEqual(len(FakeSession.made), 1, "an autostart")
        self.assertTrue(h.wait_until(lambda: t._run is not None and not t._run.resume, 5), "a new conversation")

    def test_5_before_begin_the_switch_sets_flags_and_starts_no_thread(self):
        FakeSession.made = []
        stream = ByteStream()
        t = terminal.Terminal(dict(config.DEFAULTS["terminal"], program=PYTHON, brief=None), lib.DASHBOARD, Files(),
                              stream, lead=["x"], session_class=FakeSession, enabled=False)
        self.addCleanup(t.close)
        before = {th.name for th in threading.enumerate()}
        t.switch(True)
        self.assertTrue(t.enabled)
        t.switch(False)
        self.assertFalse(t.enabled)
        t.switch(True)
        self.assertNotIn("scdash-terminal-off", {th.name for th in threading.enumerate()} - before)
        self.assertIsNone(stream._status, "nothing published before begin()")
        t.begin()
        self.assertIsNotNone(stream._status)

    def test_5_off_clears_the_kept_output_and_on_keeps_it_clear(self):
        """Fails when off does not start the stream's new run (review T112's mutant X3, which 18 tests
        let through): the ended conversation's screen would stay in memory while off and be replayed
        to the first reader after an On. The reason of the off goes with the On (review T112's nit)."""
        t = self.make()
        self.assertEqual(t.start(False), (200, {"ok": True}))
        self.stream.feed(b"THE LAST SCREEN OF THE CONVERSATION\r\n")
        head, tail, _cut = self.stream.kept()
        self.assertIn(b"THE LAST SCREEN", head + tail, "the run's output is kept while it runs")
        t.switch(False)
        self.assertEqual(self.stream.kept(), (b"", b"", False), "nothing of it is kept while off")
        t.switch(True)
        self.assertEqual(self.stream.kept(), (b"", b"", False), "nor replayed after an On")
        self.assertEqual(self.state(), ("idle", ""), "on and idle: no \"switched off\" left in the status")

    def test_7_busy_says_no_while_off(self):
        t = self.make()
        t.start(False)
        t.keys(1, "a")
        self.assertTrue(t.busy())
        t.switch(False)
        self.assertFalse(t.busy(), "a switched-off terminal holds no window open")
        t.switch(True)
        self.assertTrue(t.busy(), "the recent key counts again after on")


class HoldWhileOff(unittest.TestCase):
    """Test 7's window half: the window opened with the game, the game gone, the close not held while
    the terminal is off (the window's GameWindow with what reaches Windows mocked, as test_window_game.Hold)."""

    def test_7_the_close_is_not_held_while_off(self):
        import test_window_game as twg
        FakeSession.how, FakeSession.made = "early", []
        FakeSession.start_gate = FakeSession.stop_gate = None
        t = terminal.Terminal(dict(config.DEFAULTS["terminal"], program=PYTHON, brief=None), lib.DASHBOARD, Files(),
                              ByteStream(), lead=["x"], session_class=FakeSession)
        t.begin()
        self.addCleanup(t.close)
        t.start(False)
        t.keys(1, "a")
        for on, closes in ((True, 0), (False, 1)):
            mono = Mono()
            gw = twg.game_window(mono, with_game="off")
            gw._own = dict(twg.REC)
            gw.hold = t.busy
            with mock.patch.object(winutil, "process_table", return_value=[(424242, "msedge.exe", 50.0)]), \
                    mock.patch.object(winutil, "close_windows", return_value=1) as close:
                if not on:
                    t.switch(False)
                gw.game_ended()
                mono.t = gw.next_due()
                gw.tick()
                self.assertEqual(close.call_count, closes, "switch %s" % ("on" if on else "off"))
                self.assertEqual(gw.status()["held"], on)


# ---------------------------------------------------------------------------------- 5: the tree is never ended under the main lock

class SlowSession(FakeSession):
    """A made-up Session whose stop takes 3 s."""
    stopped_at = None

    def start(self):
        self.running = True

    def stop(self, timeout=5.0):
        self.in_stop.set()
        time.sleep(3.0)
        self.stopped = True
        self.running = False
        SlowSession.stopped_at = time.monotonic()
        return True


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class SlowStop(SwitchCase):
    def test_5_a_settings_change_during_the_tree_s_end_answers_and_the_stop_waits_for_it(self):
        """Fails when the tree is ended under the main lock: the second change waits 3 s."""
        FakeSession.made = []
        SlowSession.stopped_at = None
        with mock.patch.object(terminal, "Session", SlowSession):
            svc = self.start(True)
        self.assertEqual(self.post(svc, "/api/terminal/start", {"resume": False}), (200, {"ok": True}))
        self.assertTrue(h.wait_until(lambda: FakeSession.made and FakeSession.made[0].running, 5))
        s = FakeSession.made[0]
        t0 = time.monotonic()
        self.assertEqual(self.setting(svc, "off")[0], 200)
        self.assertTrue(s.in_stop.wait(2))
        t1 = time.monotonic()
        st, ans = self.setting(svc, "light", key="theme.appearance")
        self.assertEqual(st, 200, ans)
        self.assertLess(time.monotonic() - t1, 1.0, "a change waited behind the tree's end")
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertIsNone(SlowSession.stopped_at, "still ending")
        i = self.svcs.index(svc)
        svc.request_stop()
        self.threads[i].join(30)
        done = time.monotonic()
        self.assertIsNotNone(SlowSession.stopped_at, "the service stopped before the off thread's stop")
        self.assertLessEqual(SlowSession.stopped_at, done)


# ---------------------------------------------------------------------------------- 6: the stream's gate alone

class StreamGate(unittest.TestCase):
    def setUp(self):
        self.bs = ByteStream(keepalive=2.0)
        self.attached = []
        self.bs.on_attach = lambda: self.attached.append(1)
        self.srv = Server(h.free_port(), "tok", poll_interval=0.05)
        self.srv.stream("/s", self.bs, PRIVATE)
        self.srv.start()
        self.addCleanup(self.srv.stop)
        self.events = []

    def reader(self):
        e = Events(self.srv.port, path="/s", token="tok")
        self.events.append(e)
        self.addCleanup(e.close)
        return e

    def test_6_a_reader_that_joined_before_the_gate_closed_never_attaches(self):
        inside, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def admit(handler):                              # holds the request between _join and the attach
            inside.set()
            release.wait(10)
            return True
        self.bs.admit = admit
        self.bs.set_status({"state": "idle"})
        e = self.reader()
        self.assertTrue(inside.wait(5), "the request did not reach the attach")
        closer = threading.Thread(target=self.bs.set_gate, args=(False,), daemon=True)
        closer.start()
        self.assertTrue(h.wait_until(lambda: not self.bs.gate, 5))
        release.set()
        closer.join(5)
        self.assertTrue(e.wait(lambda: e.closed, 5), "the request was not ended")
        self.assertEqual(e.status, 200, "the head was sent before the attach")
        self.assertEqual(e.kinds(), [], "no event: it never became a reader")
        self.assertEqual(self.attached, [])
        self.assertFalse(self.bs.attached)

    def test_6_closed_refuses_before_any_header_and_ends_the_readers_attached(self):
        self.bs.set_status({"state": "idle"})
        e = self.reader()
        self.assertTrue(e.wait(lambda: "status" in e.kinds(), 5))
        self.bs.set_gate(False)
        self.assertTrue(e.wait(lambda: e.closed, 5), "the reader attached was not ended")
        self.assertNotIn("taken", e.kinds())
        e2 = self.reader()
        self.assertTrue(e2.wait(lambda: e2.closed and e2.status is not None, 5))
        self.assertEqual(e2.status, 503)
        self.bs.set_gate(True)
        e3 = self.reader()
        self.assertTrue(e3.wait(lambda: "status" in e3.kinds(), 5), "open again")


# ---------------------------------------------------------------------------------- 8 to 12: the endpoint, the look, the notice, enter

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class Endpoint(SwitchCase):
    def test_8_the_same_value_writes_nothing(self):
        svc = self.start(True)
        mtime, raw = os.stat(config_path(self.inst)).st_mtime_ns, config_path(self.inst).read_bytes()
        st, ans = self.setting(svc, "on")
        self.assertEqual((st, ans["changed"], ans["applied"]), (200, False, True))
        self.assertEqual((os.stat(config_path(self.inst)).st_mtime_ns, config_path(self.inst).read_bytes()), (mtime, raw))

    def test_8_a_value_that_is_not_true_or_false_is_written(self):
        for held in ("true", 1, None):
            write_config(self.inst, {"terminal": dict(terminal_block(False), enabled=held)})
            svc = self.start(settings=config.load_settings(self.inst.data)[0])
            self.assertFalse(svc.term_on)
            st, ans = self.setting(svc, "on")
            self.assertEqual((st, ans["changed"]), (200, True), held)
            self.assertIs(read_config(self.inst)["terminal"]["enabled"], True, held)
            self.stop(svc)

    def test_8_no_group_and_off_makes_the_group(self):
        write_config(self.inst, {"theme": {"appearance": "dark"}})
        svc = self.start(settings=config.load_settings(self.inst.data)[0])
        st, ans = self.setting(svc, "off")
        self.assertEqual((st, ans["changed"], ans["settings"]["terminal.enabled"]), (200, True, "off"))
        self.assertEqual(read_config(self.inst), {"theme": {"appearance": "dark"}, "terminal": {"enabled": False}})

    def test_9_refusals(self):
        svc = self.start(False)
        raw = config_path(self.inst).read_bytes()
        for value in ("yes", True, "", "o" * 33, "On", None, 1):
            self.assertEqual(self.setting(svc, value), (400, {"error": "enabled must be one of: on, off"}), value)
        self.assertEqual(self.setting(svc, "on", headers={server.TOKEN_HEADER: "wrong"})[0], 403)
        self.assertEqual(self.setting(svc, "on", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(config_path(self.inst).read_bytes(), raw, "nothing written")
        self.assertFalse(svc.term_on)

    def test_9_a_replay_has_no_terminal(self):
        svc = self.start(False, mode_of_service="replay")
        raw = config_path(self.inst).read_bytes()
        self.assertEqual(self.setting(svc, "on"), (409, {"error": "a replay has no terminal"}))
        self.assertEqual(config_path(self.inst).read_bytes(), raw)
        self.assertEqual(svc.status()["terminal"], {"enabled": False})

    def edit(self, obj):
        """A hand edit: the file rewritten, its time moved so the look sees it."""
        write_config(self.inst, obj)
        st = os.stat(config_path(self.inst))
        os.utime(config_path(self.inst), ns=(st.st_atime_ns, st.st_mtime_ns + 7_000_000))

    def test_10_the_live_look_by_hand(self):
        """Fails with the "on" order of the first draft (page_vars before `term_on`)."""
        svc = self.start(False)
        self.agree(svc, False)
        self.edit({"terminal": terminal_block(True)})
        self.assertTrue(h.wait_until(lambda: svc.term_on, 5), "on within one look")
        self.agree(svc, True)
        self.assertEqual(svc.status()["terminal"]["from"], "config.json")
        e = self.running(svc)
        # A value the switch cannot use: off, said once, `from` refused.
        self.edit({"terminal": terminal_block("yes")})
        self.assertTrue(h.wait_until(lambda: not svc.term_on, 5))
        self.agree(svc, False)
        self.assertTrue(e.wait(lambda: e.closed, 5))
        tb = svc.status()["terminal"]
        self.assertEqual((tb["enabled"], tb["from"]), (False, "refused"))
        self.assertEqual(tb["refused"], config.TERMINAL_NOT_A_SWITCH)
        self.assertNotIn("yes", tb["refused"])
        self.assertIn("config: setting 'terminal.enabled' must be true or false; the terminal is off", self.logged(svc))
        # A terminal that is not an object: off, refused.
        self.edit({"terminal": terminal_block(True)})
        self.assertTrue(h.wait_until(lambda: svc.term_on, 5))
        self.edit({"terminal": [1]})
        self.assertTrue(h.wait_until(lambda: not svc.term_on, 5))
        self.assertEqual(svc.status()["terminal"]["refused"], config.TERMINAL_NOT_AN_OBJECT)
        self.agree(svc, False)

    def test_10_a_damaged_or_deleted_file_changes_nothing(self):
        svc = self.start(True)
        self.running(svc)
        pid = self.starts(1)[0]["pid"]
        self.edit(b'{"terminal": {"enabled": fal')               # half saved
        time.sleep(2.5)
        self.assertTrue(svc.term_on)
        self.assertIn("not JSON", self.logged(svc))
        config_path(self.inst).unlink()                          # an editor's delete before its new write
        self.assertTrue(h.wait_until(lambda: "config.json is gone" in self.logged(svc), 5))
        time.sleep(2.5)                                          # two looks later
        self.assertTrue(svc.term_on)
        self.assertEqual(svc.terminal.status_object()["state"], "running")
        self.assertTrue(self.pid_alive(pid), "the stand-in still runs")
        self.assertIn("; the terminal stays on", self.logged(svc))
        self.agree(svc, True)

    def test_10_a_start_with_enabled_true_is_on_from_the_first_look(self):
        """The first look runs before the server exists and before begin(): the file says on while the
        settings the service was made with say off (review T104 G)."""
        write_config(self.inst, {"terminal": terminal_block(True)})
        s = config.load_settings(self.inst.data)[0]
        s["terminal"] = dict(s["terminal"], enabled=False)
        seen = []
        made = terminal.Terminal.switch

        def switch(term, on):
            seen.append((on, term._began is None))
            return made(term, on)
        with mock.patch.object(terminal.Terminal, "switch", switch):
            svc = self.start(settings=s)
        self.assertEqual(seen, [(True, True)], "switched on once, before begin()")
        self.assertNotIn("error in", self.logged(svc), "the first look took the switch with no server yet")
        self.assertIn("terminal on (was off)", self.logged(svc))
        self.assertTrue(svc.term_on)
        self.assertTrue(svc.server.terminal_on)
        self.assertEqual(svc.status()["terminal"]["from"], "config.json")
        self.agree(svc, True)
        self.stream(svc)
        self.starts(1)

    def test_10_the_endpoint_each_way_keeps_the_page_and_the_message_together(self):
        svc = self.start(False)
        for value, want in (("on", True), ("off", False), ("on", True)):
            self.assertEqual(self.setting(svc, value)[0], 200)
            self.agree(svc, want)

    def test_11_the_restart_notice(self):
        svc = self.start(False)
        self.edit({"_comment": "a comment kept in its place", "terminal": terminal_block(True)})
        self.assertTrue(h.wait_until(lambda: svc.term_on, 5))
        self.edit({"_comment": "a comment kept in its place", "terminal": terminal_block(False)})
        self.assertTrue(h.wait_until(lambda: not svc.term_on, 5))
        self.assertNotIn("a restart is needed", self.logged(svc), "flipping the switch by hand")
        self.edit({"_comment": "a comment kept in its place",
                   "terminal": terminal_block(False, arguments=["--model", "other"])})
        self.assertTrue(h.wait_until(lambda: "config.json changed terminal: a restart is needed" in self.logged(svc), 5))
        self.assertIn("terminal.enabled are read while the service runs", self.logged(svc))

    def test_11_the_endpoint_making_a_group_with_only_the_switch_says_nothing(self):
        write_config(self.inst, {"theme": {"appearance": "dark"}})
        s = config.load_settings(self.inst.data)[0]
        s["terminal"] = dict(s["terminal"], program=PYTHON, brief=None)
        svc = self.start(settings=s)
        self.assertEqual(self.setting(svc, "on")[0], 200)
        self.assertTrue(svc.term_on)
        self.assertNotIn("a restart is needed", self.logged(svc))

    def test_12_enter_with_the_terminal_off(self):
        """Fails with `enter` gated: a window opened while the switch is off would have no key."""
        svc = self.start(False)
        cookie = self.cookie(svc)                                  # raises unless enter answered 200
        self.assertTrue(cookie.startswith("scdash_term_%d=" % svc.port))
        self.assertEqual(self.setting(svc, "on")[0], 200)
        self.agree(svc, True)
        e = self.stream(svc)
        self.assertTrue(e.wait(lambda: b"READY" in e.output(), 15), "the key from before the switch works")


# Test 13 (status's Terminal line) is in test_cli.py: TerminalLine, StatusOfInstances.


# ---------------------------------------------------------------------------------- 13b: the brief's new defaults

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class BriefDefaults(SwitchCase):
    def test_13b_the_defaults(self):
        self.assertEqual(config.DEFAULTS["terminal"]["brief"], "prompts/SCBOT-DASHBOARD.md")
        self.assertEqual(terminal.DEFAULT_NOTE,
                         "This session was started by the dashboard's terminal panel, not typed by the user. Its "
                         "brief is prompts/SCBOT-DASHBOARD.md, below, and it applies to every message in this "
                         "conversation.")
        self.assertEqual(config.DEFAULTS["terminal"]["brief_note"], terminal.DEFAULT_NOTE)

    def test_13b_with_no_config_json_the_brief_is_the_dashboard_s_prompt(self):
        self.assertFalse(config_path(self.inst).exists())
        s = config.load_settings(self.inst.data)[0]
        s["terminal"] = dict(s["terminal"], enabled=True, program=PYTHON)     # the program only: the brief's keys stay
        svc = self.start(settings=s)
        self.stream(svc)
        argv = self.starts(1)[0]["argv"]
        path = Path(argv[argv.index(terminal.BRIEF_OPTION) + 1])
        text = path.read_text(encoding="utf-8")
        prompt = (lib.DASHBOARD.parent / "prompts" / "SCBOT-DASHBOARD.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(terminal.DEFAULT_NOTE + "\n\n"), text[:120])
        self.assertIn(prompt.strip()[:400], text)


if __name__ == "__main__":
    unittest.main()
