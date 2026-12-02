"""Stage 4b-B: the terminal behind the web server and in the service (dashboard/STATE.md, "The
terminal"): the byte stream, the routes, the rules for when the program starts and ends, the
private folder, the settings. The brief's tests 1 to 18 and 20 (19, the stuck writer, and the key
encoder's own tests are in test_terminal.py).

Every program started is `terminal_standin.py` (the real `claude` never is), run by the running
Python as `terminal.program`, its path and mode given as the service's lead: in this process
through `Service(terminal_lead=)`, in an instance of its own through `terminal_host.py`. Each
instance has a temporary data folder and a free port; its private folder is under the run's
temporary SCDASH_PRIVATE (scdash_testlib). Every instance and stream is stopped in tearDown.
Since stage 4b-C every terminal request carries the window's key, got the way a window gets it
(`TermCase.cookie`, `test_service_helpers.window_cookie`); the key's own tests are in
test_window_key.py.

Which test fails with each of the brief's rules taken out (each seen failing, 2026-11-29; the
notes of T026 have the runs): rule 1 (no request chooses the program) `TheProgramIsTheConfiguredOne`;
rule 2 (nothing typed or shown is written) `NothingKept`; rule 3 (off means absent; since stage S4-A off means refused after the guard, `Off` and
test_terminal_switch.py) `Off`;
rule 5 (the reader's thread only feeds the stream) `ReaderThreadTakesNoLock`; rule 6 (a slow page
cannot stall the program) `StreamAlone.test_a_held_reader_is_reset_and_the_feed_never_waits`."""
import base64
import hashlib
import importlib.util
import json
import logging
import os
import random
import re
import socket
import subprocess
import sys
import tempfile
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
from test_service import Clock, Mono, Probe, run_in_thread, settings

STANDIN = lib.TESTS / "terminal_standin.py"
PYTHON = str(Path(sys.executable).with_name("python.exe")) if winutil.IS_WINDOWS else sys.executable
ON_WINDOWS = winutil.pseudo_console_available()
ROUTES = ("/api/terminal/in", "/api/terminal/size", "/api/terminal/start", "/api/terminal/stop")
GOOD = {"/api/terminal/in": {"seq": 1, "d": "a"}, "/api/terminal/size": {"cols": 80, "rows": 24},
        "/api/terminal/start": {"resume": False}, "/api/terminal/stop": {}}
ANSI = re.compile(rb"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b[=>()][0-9A-Za-z]?")


# ---------------------------------------------------------------------------------- helpers

class Events:
    """A raw reader of an event stream: (event, id, data) in order, read on a thread of its own.
    `hold()` stops reading (the socket fills up); `go()` reads on."""

    def __init__(self, port, path="/api/terminal/out", token=None, site="same-origin", host=None, extra=(),
                 rcvbuf=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if rcvbuf:
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
        self.sock.settimeout(30)
        self.sock.connect(("127.0.0.1", port))
        head = ["GET %s HTTP/1.0" % path, "Host: %s" % (host or "127.0.0.1:%d" % port)]
        if token is not None:
            head.append("%s: %s" % (server.TOKEN_HEADER, token))
        if site is not None:
            head.append("Sec-Fetch-Site: %s" % site)
        head += list(extra)
        self.sock.sendall(("\r\n".join(head) + "\r\n\r\n").encode("latin-1"))
        self.status = None
        self.events = []
        self.closed = False
        self._go = threading.Event()
        self._go.set()
        self._lock = threading.Lock()
        self._t = threading.Thread(target=self._read, daemon=True)
        self._t.start()

    def _read(self):
        buf = b""
        try:
            while True:
                self._go.wait()
                b = self.sock.recv(65536)
                if not b:
                    break
                buf += b
                if self.status is None:
                    if b"\r\n\r\n" not in buf:
                        continue
                    head, _, buf = buf.partition(b"\r\n\r\n")
                    self.status = int(head.split()[1])
                while b"\n\n" in buf:
                    block, _, buf = buf.partition(b"\n\n")
                    kind, ident, data = "message", None, ""
                    for ln in block.decode("utf-8").split("\n"):
                        if ln.startswith("event: "):
                            kind = ln[7:]
                        elif ln.startswith("id: "):
                            ident = int(ln[4:])
                        elif ln.startswith("data: "):
                            data = ln[6:]
                        elif ln.startswith("retry:"):
                            kind = "retry"
                    with self._lock:
                        self.events.append((kind, ident, data))
        except OSError:
            pass
        self.closed = True

    def hold(self):
        self._go.clear()

    def go(self):
        self._go.set()

    def kinds(self):
        with self._lock:
            return [e[0] for e in self.events if e[0] not in ("keepalive", "retry")]

    def output(self, after_reset=None):
        """The bytes of the `out` events (after the n-th `reset`, when given)."""
        with self._lock:
            events = list(self.events)
        if after_reset is not None:
            resets = [i for i, e in enumerate(events) if e[0] == "reset"]
            events = events[resets[after_reset] + 1:] if len(resets) > after_reset else []
        return b"".join(base64.b64decode(e[2]) for e in events if e[0] == "out")

    def text(self):
        return ANSI.sub(b"", self.output())

    def statuses(self):
        with self._lock:
            return [json.loads(e[2]) for e in self.events if e[0] == "status"]

    def last_status(self):
        s = self.statuses()
        return s[-1] if s else None

    def wait(self, fn, seconds=10.0):
        return h.wait_until(fn, seconds, 0.02)

    def wait_state(self, state, seconds=10.0):
        return self.wait(lambda: (self.last_status() or {}).get("state") == state, seconds)

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
        self._go.set()


def keys_in(text):
    """The characters the stand-in says it read, in order ("KEY <hex>" lines)."""
    return "".join(bytes.fromhex(k.decode()).decode("utf-8") for k in re.findall(rb"KEY ([0-9a-f]+)", text))


def tree_alive(idents):
    table = {(pid, created) for pid, _name, created in winutil.process_table()}
    return [i for i in idents if i in table]


def identities(pids):
    table = {pid: created for pid, _name, created in winutil.process_table()}
    return [(pid, table[pid]) for pid in pids if pid in table]


class TermCase(unittest.TestCase):
    """An instance in this process (a Service run on a thread of the test) with the terminal on."""

    def setUp(self):
        self.inst = h.Instance()
        self.inst.write_log(h.log_bytes(0.05))
        self.reports = self.inst.dir / "reports.jsonl"
        self.env = mock.patch.dict(os.environ, {"SCDASH_STANDIN_REPORTS": str(self.reports)})
        self.env.start()
        self.svcs, self.threads, self.streams = [], [], []
        self._cookies = {}

    def cookie(self, svc):
        """Stage 4b-C: the window's key for `svc` (test_service_helpers.window_cookie), got once per
        instance, as a window gets it; None while the instance has no terminal."""
        if svc.terminal is None:
            return None
        key = (svc.port, svc.token)
        if key not in self._cookies:
            self._cookies[key] = h.window_cookie(svc.port, svc.token, svc.paths.data, svc.private.given)
        return self._cookies[key]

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

    def block(self, **kw):
        b = dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None)
        b.update(kw)
        return b

    def start(self, mode="raw", code=None, lead=None, private_dir=None, wait=True, mode_of_service="live", **kw):
        s = settings(port=self.inst.port, terminal=self.block(**kw))
        if lead is None:
            lead = [str(STANDIN), mode] + ([str(code)] if code is not None else [])
        svc = service.Service(self.inst.data, self.inst.log, s, probe=Probe(False), names=lib.NAMES,
                              clock=Clock(time.time()), mode=mode_of_service, terminal_lead=lead,
                              private_dir=private_dir)
        if wait:
            self.run_service(svc)
        return svc

    def run_service(self, svc):
        t, _ = run_in_thread(svc)
        self.svcs.append(svc)
        self.threads.append(t)
        self.assertTrue(h.wait_until(lambda: self.health(svc.port) == 200 and svc._first_read_done, 15),
                        "the instance did not come up")
        return svc

    def health(self, port):
        try:
            return service.http_call(port, "GET", "/api/health")[0]
        except (service.NotListening, OSError):
            return None

    def post(self, svc, path, body, token=None, raw=None, headers=None):
        hdr = {"Origin": "http://127.0.0.1:%d" % svc.port, "Sec-Fetch-Site": "same-origin",
               "Content-Type": "application/json", server.TOKEN_HEADER: svc.token if token is None else token}
        cookie = self.cookie(svc)
        if cookie:
            hdr["Cookie"] = cookie
        hdr.update(headers or {})
        status, _, body_out = h.request(svc.port, "POST", path, hdr, raw if raw is not None else body)
        try:
            return status, json.loads(body_out.decode("utf-8")) if body_out else None
        except ValueError:
            return status, None

    def stream(self, svc, **kw):
        cookie = self.cookie(svc)
        kw["extra"] = tuple(kw.get("extra", ())) + (("Cookie: %s" % cookie,) if cookie else ())
        e = Events(svc.port, token=svc.token, **kw)
        self.streams.append(e)
        return e

    def report_lines(self):
        try:
            return [json.loads(ln) for ln in self.reports.read_text(encoding="utf-8").splitlines() if ln.strip()]
        except OSError:
            return []

    def type(self, svc, text, seq):
        st, ans = self.post(svc, "/api/terminal/in", {"seq": seq, "d": text})
        self.assertEqual(st, 200, ans)
        return seq + 1

    def running(self, svc, **kw):
        """An instance whose stand-in has started and printed READY, with its reader."""
        e = self.stream(svc, **kw)
        self.assertTrue(e.wait(lambda: b"READY" in e.output(), 15), "the stand-in did not start: %s" % e.kinds())
        self.assertTrue(e.wait_state("running"))
        return e


# ---------------------------------------------------------------------------------- 4: the stream class alone

class StreamAlone(unittest.TestCase):
    """The stream with no pseudo-console: a Server with only it registered."""

    def setUp(self):
        self.token = "t" * 40
        self.attached, self.idle = [], []
        self.bs = None

    def serve(self, replay=256 * 1024, keepalive=15.0):
        self.bs = ByteStream(replay_bytes=replay, keepalive=keepalive,
                             on_attach=lambda: self.attached.append(time.monotonic()),
                             on_idle=lambda: self.idle.append(time.monotonic()))
        self.bs.set_status({"state": "idle"})
        self.srv = Server(h.free_port(), self.token)
        self.srv.stream("/out", self.bs, PRIVATE)
        self.srv.start()
        self.addCleanup(self.srv.stop)
        return self.bs

    def reader(self, **kw):
        e = Events(self.srv.port, "/out", token=self.token, **kw)
        self.addCleanup(e.close)
        self.assertTrue(e.wait(lambda: "live" in e.kinds(), 5), e.kinds())
        return e

    def test_a_megabyte_in_random_pieces_arrives_whole_and_in_order(self):
        bs = self.serve(replay=2 << 20)
        e = self.reader()
        self.assertEqual(e.kinds()[:3], ["status", "reset", "live"])
        rnd = random.Random(4)
        data = rnd.randbytes(1 << 20)
        i = 0
        while i < len(data):
            n = rnd.randint(1, 70000)
            bs.feed(data[i:i + n])
            i += n
        self.assertTrue(e.wait(lambda: len(e.output()) >= len(data), 10))
        self.assertEqual(hashlib.sha256(e.output()).hexdigest(), hashlib.sha256(data).hexdigest())
        outs = [ev for ev in e.events if ev[0] == "out"]
        self.assertTrue(all(len(base64.b64decode(ev[2])) <= ByteStream.PIECE_BYTES for ev in outs))
        self.assertEqual(outs[-1][1], len(data), "id: is the byte offset after the piece")

    def test_a_later_reader_gets_the_kept_output(self):
        bs = self.serve()
        data = os.urandom(100_000)
        for i in range(0, len(data), 4096):
            bs.feed(data[i:i + 4096])
        e = self.reader()
        self.assertEqual(e.kinds()[0], "status")
        self.assertEqual(e.kinds()[1], "reset")
        self.assertEqual(json.loads([ev for ev in e.events if ev[0] == "reset"][0][2]), {"cut": False})
        self.assertEqual(e.output(), data)
        self.assertEqual(e.kinds()[-1], "live")

    def test_past_the_replay_the_head_then_the_tail_and_cut(self):
        bs = self.serve(replay=16 * 1024)
        data = os.urandom(200_000)
        for i in range(0, len(data), 4096):
            bs.feed(data[i:i + 4096])
        e = self.reader()
        reset = json.loads([ev for ev in e.events if ev[0] == "reset"][0][2])
        self.assertEqual(reset, {"cut": True})
        got = e.output()
        head = ByteStream.HEAD_BYTES
        self.assertEqual(got[:head], data[:head], "the head first")
        tail = got[head:]
        self.assertGreaterEqual(len(tail), 16 * 1024)
        self.assertLess(len(tail), 16 * 1024 + 4096 + 1, "whole pieces beyond the replay are dropped")
        self.assertEqual(tail, data[-len(tail):], "then the tail")

    def test_a_second_reader_takes_over_at_once(self):
        bs = self.serve()
        a = self.reader()
        t = time.monotonic()
        b = self.reader()
        self.assertLess(time.monotonic() - t, 1.0, "the new reader was not served at once")
        self.assertTrue(a.wait(lambda: a.closed, 5), "the old reader was not ended")
        self.assertEqual(a.kinds()[-1], "taken")
        bs.feed(b"after")
        self.assertTrue(b.wait(lambda: b.output() == b"after", 5))
        self.assertEqual(len(self.attached), 2)
        self.assertEqual(self.idle, [], "the displaced reader is not the last one gone")
        b.close()
        self.assertTrue(h.wait_until(lambda: len(self.idle) == 1, 5), "the last reader's going was not told")

    def test_a_held_reader_is_reset_and_the_feed_never_waits(self):
        """Rule 6: a page that does not read cannot stall what feeds the stream; it gets a second
        reset once it reads again."""
        made = server.Handler.setup

        def small_send_buffer(handler):                # so the page's write blocks at once when it reads nothing
            made(handler)
            handler.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        patch = mock.patch.object(server.Handler, "setup", small_send_buffer)
        patch.start()
        self.addCleanup(patch.stop)
        bs = self.serve(replay=16 * 1024)
        e = self.reader(rcvbuf=4096)
        e.hold()
        piece = os.urandom(64 * 1024)
        slowest, fed = 0.0, 0
        end = time.monotonic() + 1.5                   # the reader's write blocks within this (and the 5 s
        while time.monotonic() < end:                  # request timeout would end it: it is let go before)
            t = time.monotonic()
            bs.feed(piece)
            slowest = max(slowest, time.monotonic() - t)
            fed += len(piece)
            time.sleep(0.01)                           # the reader's thread gets its turns
        self.assertLess(slowest, 0.05, "feed() waited for the page")
        self.assertGreater(fed, 2 << 20)
        e.go()
        self.assertTrue(e.wait(lambda: e.kinds().count("reset") >= 2 and e.kinds()[-1] == "live", 10), e.kinds()[-5:])
        second = [ev for ev in e.events if ev[0] == "reset"][1]
        self.assertEqual(json.loads(second[2]), {"cut": True})

    def test_ten_megabytes_with_no_reader_leave_the_memory(self):
        bs = self.serve(replay=256 * 1024)
        piece = os.urandom(4096)
        for _ in range(64):
            bs.feed(piece)
        before = winutil.own_memory()["private"] or 0
        for _ in range(2560):                          # 10 MB
            bs.feed(piece)
        after = winutil.own_memory()["private"] or 0
        self.assertLess(after - before, 3 << 20, "the stream kept what it was fed")
        head, tail, cut = bs.kept()
        self.assertTrue(cut)
        self.assertLessEqual(len(tail), 256 * 1024 + ByteStream.PIECE_BYTES)

    def test_a_status_after_bytes_comes_after_them_and_a_new_run_resets(self):
        bs = self.serve()
        e = self.reader()
        bs.feed(b"last line")
        bs.set_status({"state": "exited"})
        self.assertTrue(e.wait(lambda: (e.last_status() or {}).get("state") == "exited", 5))
        kinds = e.kinds()
        self.assertLess(kinds.index("out"), len(kinds) - 1 - kinds[::-1].index("status"))
        run = bs.new_run()
        bs.feed(b"old run", run=run - 1)               # a late piece of the run before: dropped
        bs.feed(b"new run", run=run)
        self.assertTrue(e.wait(lambda: e.kinds().count("reset") == 2 and e.output(after_reset=1) == b"new run", 5))

    def test_a_reader_behind_a_tail_that_starts_inside_the_head_misses_nothing(self):
        """T065 F1 (its probe_gap.py): a reader at byte 2,000 while two pieces come before its next
        turn, the second large enough that the tail's first pieces go, its start still inside the
        head. It used to be sent the tail only, the bytes between lost with no reset; seen in real
        floods at replay_kb 16. Now the head gives them, and nothing is sent twice."""
        for replay in (16 * 1024, 256 * 1024):
            with self.subTest(replay=replay):
                bs = self.serve(replay=replay)
                bs.new_run()
                e = self.reader()
                data = os.urandom(2000 + 6000 + replay + 1000)
                bs.feed(data[:2000])
                self.assertTrue(e.wait(lambda: len(e.output()) == 2000, 5))
                with bs._cond:                         # the reader's thread gets no turn between the two (re-entrant)
                    bs.feed(data[2000:8000])
                    bs.feed(data[8000:])
                    start = bs._tail_start()
                self.assertTrue(2000 < start <= ByteStream.HEAD_BYTES, "the case: the tail starts inside the head")
                self.assertTrue(e.wait(lambda: len(e.output()) >= len(data), 5), (len(e.output()), len(data)))
                time.sleep(0.2)
                self.assertEqual(e.output(), data, "every byte once, in order")
                self.assertEqual(e.kinds().count("reset"), 1, "nothing was lost, so no reset")
                e.close()
                self.srv.stop()

    def test_small_pieces_are_joined_so_the_bound_holds_in_memory(self):
        """T065 F4: what is kept was bounded in bytes, not in pieces: 262,144 one-byte pieces held
        25.8 MB for the default 256 KB, and a reader's turn scanned them all under the lock (191 ms).
        BUILD-HISTORY §9 gives the terminal 5 MB in the service."""
        import tracemalloc
        for replay, size, count in ((256 * 1024, 1, 300_000), (2048 * 1024, 37, 60_000)):
            with self.subTest(replay=replay, size=size):
                tracemalloc.start()
                try:
                    bs = ByteStream(replay_bytes=replay)
                    before = tracemalloc.get_traced_memory()[0]
                    blob = os.urandom(size)
                    for _ in range(count):
                        bs.feed(blob)
                    used = tracemalloc.get_traced_memory()[0] - before
                finally:
                    tracemalloc.stop()
                bound = ByteStream.HEAD_BYTES + replay + ByteStream.PIECE_BYTES
                self.assertLess(used, bound * 1.25 + (64 << 10), "kept %d bytes of memory for a bound of %d" % (used, bound))
                self.assertLess(used, 5 << 20, "PLAN §9: 5 MB")
                self.assertLessEqual(len(bs._tail), (replay + ByteStream.PIECE_BYTES) // ByteStream.JOIN_BYTES + 2)
                head, tail, cut = bs.kept()
                self.assertEqual((len(head), cut), (ByteStream.HEAD_BYTES, True))
                self.assertGreaterEqual(len(tail), replay)
                t0 = time.perf_counter()
                with bs._cond:
                    for _ in range(20):
                        bs._since(bs._end - 1)
                self.assertLess((time.perf_counter() - t0) / 20, 0.005, "a reader's turn scans the whole tail")

    def test_tiny_pieces_arrive_whole_and_in_order(self):
        bs = self.serve(replay=2 << 20)
        e = self.reader()
        rnd = random.Random(7)
        data = rnd.randbytes(300_000)
        i = 0
        while i < len(data):
            n = rnd.randint(1, 64) if rnd.random() < 0.9 else rnd.randint(1, 9000)
            bs.feed(data[i:i + n])
            i += n
            if rnd.random() < 0.01:
                time.sleep(0.001)                      # the reader gets turns in the middle of a joined piece
        self.assertTrue(e.wait(lambda: len(e.output()) >= len(data), 10))
        self.assertEqual(hashlib.sha256(e.output()).hexdigest(), hashlib.sha256(data).hexdigest())
        late = self.reader()                           # and a reader that connects later gets the same
        self.assertEqual(late.output(), data)

    def test_a_callback_that_raises_does_not_end_the_stream_and_is_logged_once(self):
        """The review's smaller point and its M62: an exception in the owner's callback is passed
        over (the reader is served as before), and logged by its type, once per callback."""
        bs = self.serve()
        log = logging.getLogger("scdash.test.bytestream")
        bs.log = log

        def boom():
            raise RuntimeError("the owner's own fault")
        bs.on_attach = bs.on_idle = boom
        with self.assertLogs(log, level="WARNING") as seen:
            for _ in range(3):
                e = self.reader()
                bs.feed(b"x")
                self.assertTrue(e.wait(lambda: e.output().endswith(b"x"), 5), e.kinds())
                e.close()
                self.assertTrue(h.wait_until(lambda: bs.clients == 0, 5), "a reader was not let go")
        self.assertEqual(len(seen.output), 2, seen.output)
        self.assertTrue(all("RuntimeError" in ln and "own fault" not in ln for ln in seen.output), seen.output)
        self.assertEqual(sorted("attach" in ln for ln in seen.output), [False, True])

    def test_the_cap_on_connections(self):
        """At most 4 connections at once (M52): readers held in the attach callback are counted, and
        the fifth is refused with a 503 until one of them ends."""
        bs = self.serve()
        held, inside = threading.Event(), []
        bs.on_attach = lambda: (inside.append(1), held.wait(10))
        readers = []
        for _ in range(4):
            readers.append(Events(self.srv.port, "/out", token=self.token))
            self.addCleanup(readers[-1].close)
        self.assertTrue(h.wait_until(lambda: len(inside) == 4, 5))
        fifth = Events(self.srv.port, "/out", token=self.token)
        self.addCleanup(fifth.close)
        self.assertTrue(fifth.wait(lambda: fifth.status is not None, 5))
        self.assertEqual(fifth.status, 503)
        held.set()
        self.assertTrue(h.wait_until(lambda: bs.clients <= 1, 5), "the displaced readers were not let go")

    def test_publish_is_refused(self):
        with self.assertRaises(TypeError):
            ByteStream().publish("{}")


# ---------------------------------------------------------------------------------- 1: off means absent

class Off(TermCase):
    def check_absent(self, svc):
        port = svc.port
        st, _, _ = h.request(port, "GET", "/api/terminal/out",
                             {server.TOKEN_HEADER: svc.token, "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(st, 404)
        for path in ROUTES:
            self.assertEqual(self.post(svc, path, GOOD[path])[0], 404, path)

    def test_off_every_endpoint_refuses_after_the_guard(self):
        """Changed on purpose by stage S4 (design/settings/S4-terminal-switch.md): with the switch off
        the terminal exists and every route is registered behind its guard; without the window's key
        each is a 403 (the guard first), with it a 503 "the terminal is off". Nothing is made in the
        private folder until a window enters (`enter` works whatever the switch)."""
        svc = self.start(enabled=False)
        self.assertIsNotNone(svc.terminal)
        self.assertFalse(svc.term_on)
        self.assertFalse(os.path.exists(svc.private.folder()), "nothing was made in the private folder")
        port = svc.port
        st, _, _ = h.request(port, "GET", "/api/terminal/out",
                             {server.TOKEN_HEADER: svc.token, "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(st, 403, "no key: the guard first")
        for path in ROUTES:
            hdr = {"Origin": "http://127.0.0.1:%d" % port, "Sec-Fetch-Site": "same-origin",
                   "Content-Type": "application/json", server.TOKEN_HEADER: svc.token}
            self.assertEqual(h.request(port, "POST", path, hdr, GOOD[path])[0], 403, path)
        e = self.stream(svc)
        self.assertTrue(e.wait(lambda: e.status is not None and e.closed, 10))
        self.assertEqual(e.status, 503)
        for path in ROUTES:
            self.assertEqual(self.post(svc, path, GOOD[path]), (503, {"error": "the terminal is off"}), path)
        block = svc.status()["terminal"]
        self.assertEqual((block["enabled"], block["from"], block["window_key"]), (False, "default", True))

    def test_the_answers_to_the_other_endpoints_are_as_before(self):
        off = self.start(enabled=False)
        heads = {}
        for path in ("/", "/api/health", "/api/status"):
            st, hd, _ = h.request(off.port, "GET", path)
            heads[path] = (st, sorted(k for k in hd if k not in ("content-length", "date")))
        off.request_stop()
        self.threads[-1].join(20)
        self.inst.port = h.free_port()
        on = self.start()
        for path in ("/", "/api/health", "/api/status"):
            st, hd, _ = h.request(on.port, "GET", path)
            self.assertEqual((st, sorted(k for k in hd if k not in ("content-length", "date"))), heads[path], path)

    def test_a_replay_has_none_of_it(self):
        svc = self.start(mode_of_service="replay")
        self.assertIsNone(svc.terminal)
        self.check_absent(svc)
        self.assertEqual(json.loads(svc.hub.latest)["service"]["terminal"], True, "the region is still laid out")


# ---------------------------------------------------------------------------------- 2: the guard

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class TheGuard(TermCase):
    def test_every_endpoint_refuses(self):
        svc = self.start(autostart=False)
        port, tok = svc.port, svc.token
        origin = "http://127.0.0.1:%d" % port
        cookie = self.cookie(svc)        # stage 4b-C: each case is refused for its own reason, not for the key
        base = {"Origin": origin, "Sec-Fetch-Site": "same-origin", "Content-Type": "application/json",
                server.TOKEN_HEADER: tok, "Cookie": cookie}
        cases = [("no token", {server.TOKEN_HEADER: None}, None), ("wrong token", {server.TOKEN_HEADER: "x" * 43}, None),
                 ("token in the address", {server.TOKEN_HEADER: None}, "?%s=%s&token=%s" % (server.TOKEN_HEADER, tok, tok)),
                 ("foreign Host", {}, None), ("foreign Origin", {"Origin": "http://evil.example"}, None),
                 ("cross-site", {"Sec-Fetch-Site": "cross-site"}, None)]
        for path in ROUTES:
            for name, change, query in cases:
                hdr = {k: v for k, v in dict(base, **change).items() if v is not None}
                host = "evil.example:%d" % port if name == "foreign Host" else None
                st, _, _ = h.request(port, "POST", path + (query or ""), hdr, GOOD[path], host=host)
                self.assertEqual(st, 403, (path, name))
            # The change guard's own two rules (T065 M02, M02b, M02c: no test sent either, so a guard
            # with the token alone passed): an Origin is required, and only a JSON body is read (a
            # form's or a plain text's content type is what another page can send without asking).
            no_origin = {k: v for k, v in base.items() if k != "Origin"}
            self.assertEqual(h.request(port, "POST", path, no_origin, GOOD[path])[0], 403, (path, "no Origin"))
            for ctype in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x"):
                st, _, _ = h.request(port, "POST", path, dict(base, **{"Content-Type": ctype}), GOOD[path])
                self.assertEqual(st, 415, (path, ctype))
        get = {server.TOKEN_HEADER: tok, "Sec-Fetch-Site": "same-origin", "Cookie": cookie}
        for name, change, query in cases + [("no Sec-Fetch-Site", {"Sec-Fetch-Site": None}, None)]:
            hdr = {k: v for k, v in dict(get, **change).items() if v is not None}
            if name == "foreign Origin":
                hdr["Origin"] = "http://evil.example"
            host = "evil.example:%d" % port if name == "foreign Host" else None
            st, _, _ = h.request(port, "GET", "/api/terminal/out" + (query or ""), hdr, host=host)
            self.assertEqual(st, 403, ("out", name))
        self.assertEqual(svc.terminal.status_object()["state"], "idle", "nothing refused started anything")
        self.assertEqual(self.report_lines(), [])

    def test_the_bodies_are_checked(self):
        """`resume` is true or false, `cols` and `rows` whole numbers within their bounds, checked
        by the route itself (T065 M18, M15: `bool()` and `clamp_size` would have hidden both)."""
        svc = self.start(autostart=False)
        for body in ({"resume": 1}, {"resume": "true"}, {"resume": None}, {"resume": 0}):
            st, ans = self.post(svc, "/api/terminal/start", body)
            self.assertEqual(st, 400, body)
            self.assertIn("resume", ans["error"])
        lo_c, hi_c = terminal.COLS
        lo_r, hi_r = terminal.ROWS
        for body in ({"cols": lo_c - 1, "rows": 24}, {"cols": hi_c + 1, "rows": 24}, {"cols": 80, "rows": lo_r - 1},
                     {"cols": 80, "rows": hi_r + 1}, {"cols": 80.0, "rows": 24}, {"cols": True, "rows": 24}):
            self.assertEqual(self.post(svc, "/api/terminal/size", body)[0], 400, body)
        self.assertEqual(self.post(svc, "/api/terminal/size", {"cols": hi_c, "rows": lo_r}), (200, {"ok": True}))
        st = svc.terminal.status_object()
        self.assertEqual((st["cols"], st["rows"], st["state"]), (hi_c, lo_r, "idle"))
        self.assertEqual(self.report_lines(), [], "a refused start started something")


# ---------------------------------------------------------------------------------- 3: the program is the configured one

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class TheProgramIsTheConfiguredOne(TermCase):
    FOREIGN = {"program": "C:\\Windows\\System32\\cmd.exe", "arguments": ["--dangerously-skip-permissions"],
               "cwd": "C:\\", "env": {"X": "1"}, "brief": "../evil.md", "session": str(uuid.uuid4()), "lead": ["evil"]}

    def test_requests_cannot_choose_it(self):
        svc = self.start(autostart=False, arguments=["--model", "configured"], brief="SCBOT.md")
        query = "?" + "&".join("%s=%s" % (k, "x") for k in self.FOREIGN)
        for path in ROUTES:
            for k, v in self.FOREIGN.items():
                st, ans = self.post(svc, path, dict(GOOD[path], **{k: v}))
                self.assertEqual(st, 400, (path, k))
                self.assertIn("unexpected field", ans["error"])
        e = self.stream(svc, extra=())
        e.close()
        st, ans = self.post(svc, "/api/terminal/start" + query, {"resume": False})
        self.assertEqual(st, 200, ans)
        self.assertTrue(h.wait_until(lambda: self.report_lines(), 15), "the stand-in did not start")
        argv = self.report_lines()[0]["argv"]
        sid = svc.terminal._session_id
        brief = str(svc.private.folder() / terminal.BRIEF_FILE)
        self.assertEqual(argv, ["raw", "--model", "configured", terminal.BRIEF_OPTION, brief, "--name", "Dashboard",
                                "--session-id", sid])
        self.assertNotIn("evil", json.dumps(argv))

    def test_no_lead_and_a_variable_named_after_it(self):
        names = {"SCDASH_TERMINAL_LEAD": "evil", "TERMINAL_LEAD": "evil", "SCDASH_LEAD": "evil", "terminal_lead": "evil"}
        with mock.patch.dict(os.environ, names):
            svc = self.start(lead=(), arguments=["-X", "utf8", str(STANDIN)])
            e = self.stream(svc)
            self.assertTrue(h.wait_until(lambda: self.report_lines(), 15), e.kinds())
        argv = self.report_lines()[0]["argv"]
        self.assertEqual(argv[0], "--name", "the first word after the stand-in is the dashboard's own")
        self.assertNotIn("evil", json.dumps(argv))


# ---------------------------------------------------------------------------------- 5, 6, 7, 18: output and keys

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class OutputAndKeys(TermCase):
    def test_5_the_first_lines_and_a_flood_arrive_in_order(self):
        svc = self.start()
        e = self.running(svc)
        self.assertIn(b"RED", e.output())
        self.type(svc, "F", 1)
        self.assertTrue(e.wait(lambda: b"FLOODDONE" in e.output(), 30), "the flood did not end")
        numbers = [int(n) for n in re.findall(rb"line (\d{5})", e.text())]
        self.assertEqual(numbers, list(range(5000)))

    def test_6_keys_in_order_once_and_the_refusals(self):
        svc = self.start()
        e = self.running(svc)
        sent = "".join("%03d " % i for i in range(200))
        for i in range(200):
            self.type(svc, "%03d " % i, i + 1)
        self.assertTrue(e.wait(lambda: keys_in(e.text()) == sent, 20), keys_in(e.text())[-40:])
        self.assertEqual(self.post(svc, "/api/terminal/in", {"seq": 200, "d": "Z"}), (200, {"ok": True, "seq": 200}))
        st, ans = self.post(svc, "/api/terminal/in", {"seq": 205, "d": "Z"})
        self.assertEqual((st, ans), (409, {"error": "out of order", "expected": 201}))
        for body in ({"seq": 201, "d": "x" * 8193}, {"seq": 201, "d": ""}, {"seq": 201, "b": "eA=="},
                     {"seq": 201}, {"seq": 201, "d": 5}, {"seq": True, "d": "a"}, {"seq": -1, "d": "a"}):
            self.assertEqual(self.post(svc, "/api/terminal/in", body)[0], 400, body)
        raw = b'{"seq": 201, "d": "a\\ud800"}'
        self.assertEqual(self.post(svc, "/api/terminal/in", None, raw=raw)[0], 400, "a lone surrogate")
        self.type(svc, "y", 201)
        self.assertTrue(e.wait(lambda: keys_in(e.text()) == sent + "y", 10), "the same seq twice was written twice")
        self.assertEqual(e.last_status()["in_seq"], 201)
        session = svc.terminal._run.session
        with mock.patch.object(session, "write", return_value=False):
            self.assertEqual(self.post(svc, "/api/terminal/in", {"seq": 202, "d": "a"}),
                             (503, {"error": "input is backed up"}))
            self.assertEqual(self.post(svc, "/api/terminal/size", {"cols": 90, "rows": 30}), (200, {"ok": True}))
            self.assertEqual(self.health(svc.port), 200)
        self.post(svc, "/api/terminal/stop", {})
        self.assertEqual(self.post(svc, "/api/terminal/in", {"seq": 202, "d": "a"}), (503, {"error": "not running"}))

    def test_7_a_key_does_not_wait_for_the_log(self):
        svc = self.start()
        self.running(svc)
        held, release = threading.Event(), threading.Event()

        def hold():
            with svc._lock:
                held.set()
                release.wait(3)
        t = threading.Thread(target=hold, daemon=True)
        t.start()
        self.assertTrue(held.wait(5))
        t0 = time.monotonic()
        st, _ = self.post(svc, "/api/terminal/in", {"seq": 1, "d": "a"})
        took = time.monotonic() - t0
        release.set()
        t.join(5)
        self.assertEqual(st, 200)
        self.assertLess(took, 0.5)

    def test_18_keys_outside_ascii_both_ways(self):
        for mode in ("utf8", "key_records"):
            with self.subTest(mode=mode):
                self.inst.port = h.free_port()
                self.inst.data = self.inst.dir / ("data-" + mode)     # a stopped instance leaves running true
                svc = self.start(non_ascii_keys=mode)
                e = self.running(svc)
                self.type(svc, "\u00e9 \u2603 \U0001F600", 1)
                self.assertTrue(e.wait(lambda: keys_in(e.text()) == "\u00e9 \u2603 \U0001F600", 10),
                                keys_in(e.text()))
                svc.request_stop()
                self.threads[-1].join(20)


# ---------------------------------------------------------------------------------- 8, 9: the life cycle, resume

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class LifeCycle(TermCase):
    def test_autostart_once_per_visit(self):
        svc = self.start()
        e = self.running(svc)
        self.assertEqual(len(self.report_lines()), 1)
        self.assertEqual(self.post(svc, "/api/terminal/stop", {}), (200, {"ok": True}))
        self.assertTrue(e.wait(lambda: e.last_status()["state"] == "idle" and e.last_status()["why"] == "Stopped."))
        e.close()
        again = self.stream(svc)
        time.sleep(1.0)
        self.assertEqual(again.last_status()["state"], "idle", "a reader after a stop started it again")
        self.assertEqual(len(self.report_lines()), 1)
        self.assertEqual(self.post(svc, "/api/terminal/start", {"resume": False}), (200, {"ok": True}))
        self.assertTrue(again.wait_state("running"))
        self.assertEqual(self.post(svc, "/api/terminal/start", {"resume": False}), (409, {"error": "already running"}))
        time.sleep(3.2)                                # past "at once"
        self.type(svc, "X", 1)
        self.assertTrue(again.wait(lambda: again.last_status()["state"] == "exited"))
        self.assertEqual(again.last_status()["exit_code"], 7)
        again.close()
        third = self.stream(svc)
        time.sleep(1.0)
        self.assertEqual(third.last_status()["state"], "exited", "a reader after an exit started it again")
        self.assertEqual(len(self.report_lines()), 2)
        self.assertFalse(json.loads(svc.private.read(terminal.STATE_FILE, 4096))["running"])

    def test_no_autostart_when_it_is_off(self):
        svc = self.start(autostart=False)
        e = self.stream(svc)
        time.sleep(1.5)
        self.assertEqual(e.last_status()["state"], "idle")
        self.assertEqual(self.report_lines(), [])

    def test_the_linger(self):
        svc = self.start(linger_seconds=1.5)          # below the setting's bound: this test's instance only
        e = self.running(svc)
        pid = identities([self.report_lines()[0]["pid"]])
        e.close()
        time.sleep(0.4)
        back = self.running(svc)                       # back in time: the same run
        time.sleep(2.0)
        self.assertEqual(back.last_status()["state"], "running")
        self.assertEqual(len(self.report_lines()), 1)
        back.close()
        self.assertTrue(h.wait_until(lambda: svc.terminal.status_object()["state"] == "idle", 6))
        self.assertEqual(svc.terminal.status_object()["why"], terminal.WHY_LINGER)
        self.assertEqual(h.wait_until(lambda: not tree_alive(pid), 3), True, "the tree outlived the linger")
        # terminal.json is written before the tree's stop (T065 F3), by the timer thread: waited for,
        # as the state is above (it used to be read at once and failed 1 run in 8).
        self.assertTrue(h.wait_until(
            lambda: json.loads(svc.private.read(terminal.STATE_FILE, 4096))["running"] is False, 5))
        e3 = self.running(svc)                         # a new visit: started again
        self.assertEqual(len(self.report_lines()), 2)
        e3.close()

    def test_a_program_that_prints_nothing(self):
        """The console host writes its own first bytes (ESC[?9001h ESC[?1004h) before the program's
        [seen 2026-11-29], so a silent program is `running` at once here; the two seconds with no
        output at all are StageAOrdering's, with a made-up Session."""
        svc = self.start(mode="silent")
        e = self.stream(svc)
        self.assertTrue(e.wait_state("running", 5))
        self.assertNotIn(b"READY", e.output())

    def test_9_resume_and_a_resume_that_ends_at_once(self):
        svc = self.start()
        e = self.running(svc)
        first = self.report_lines()[0]["argv"]
        sid = first[first.index("--session-id") + 1]
        self.post(svc, "/api/terminal/stop", {})
        self.assertTrue(e.wait_state("idle"))
        self.assertTrue(e.last_status()["resumable"])
        self.assertEqual(self.post(svc, "/api/terminal/start", {"resume": True}), (200, {"ok": True}))
        self.assertTrue(h.wait_until(lambda: len(self.report_lines()) == 2 and b"READY" in e.output(), 15))
        second = self.report_lines()[1]["argv"]
        self.assertEqual(second[second.index("--resume") + 1], sid)
        self.assertNotIn("--session-id", second)
        self.assertTrue(e.wait_state("running"))
        self.type(svc, "X", 1)                         # it ends within 3 s with code 7: the resume failed
        self.assertTrue(h.wait_until(lambda: len(self.report_lines()) == 3, 15), "no new conversation")
        third = self.report_lines()[2]["argv"]
        self.assertIn("--session-id", third)
        self.assertNotEqual(third[third.index("--session-id") + 1], sid)
        self.assertTrue(e.wait(lambda: e.last_status()["state"] == "running" and
                               e.last_status()["why"] == terminal.WHY_RESUME_FAILED))
        time.sleep(1.0)
        self.assertEqual(len(self.report_lines()), 3, "a new conversation once")

    def test_an_exit_at_once_is_failed_with_its_output(self):
        svc = self.start(mode="exit", code=5)
        e = self.stream(svc)
        self.assertTrue(e.wait_state("failed", 10))
        self.assertEqual(e.last_status()["why"], "Claude ended at once (code 5).")
        self.assertIn(b"RED", e.output(), "its output stays")


# ---------------------------------------------------------------------------------- 10, 11, 14: instances of their own

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class OwnProcess(unittest.TestCase):
    def setUp(self):
        self.inst = h.Instance()
        self.inst.write_log(h.log_bytes(0.05))
        self.reports = self.inst.dir / "reports.jsonl"
        self.streams = []
        self.inst.data.mkdir(parents=True, exist_ok=True)
        (self.inst.data / "config.json").write_text(json.dumps({"terminal": {
            "enabled": True, "program": PYTHON, "brief": None}}), encoding="utf-8")

    def tearDown(self):
        for s in self.streams:
            s.close()
        self.inst.cleanup()

    def spawn(self, env=None):
        proc = self.inst.spawn(terminal=("raw",), env=dict({"SCDASH_STANDIN_REPORTS": str(self.reports)}, **(env or {})))
        run = service.read_json(service.Paths(self.inst.data).run)
        return proc, run

    def reader(self, run):
        run.setdefault("cookie", h.window_cookie(run["port"], run["token"], self.inst.data))   # stage 4b-C
        e = Events(run["port"], token=run["token"], extra=("Cookie: %s" % run["cookie"],))
        self.streams.append(e)
        return e

    def lines(self):
        try:
            return [json.loads(ln) for ln in self.reports.read_text(encoding="utf-8").splitlines() if ln.strip()]
        except OSError:
            return []

    def tree(self, e, run):
        self.assertTrue(e.wait(lambda: b"READY" in e.output(), 15), e.kinds())
        self.assertEqual(h.request(run["port"], "POST", "/api/terminal/in", {
            "Origin": "http://127.0.0.1:%d" % run["port"], "Content-Type": "application/json",
            server.TOKEN_HEADER: run["token"], "Cookie": run["cookie"]}, {"seq": 1, "d": "K"})[0], 200)
        self.assertTrue(e.wait(lambda: re.search(rb"KIDS (\d+) (\d+)", e.text()), 10))
        kids = [int(x) for x in re.search(rb"KIDS (\d+) (\d+)", e.text()).groups()]
        return identities([self.lines()[-1]["pid"]] + kids)

    def test_10_killed_then_interrupted(self):
        proc, run = self.spawn()
        e = self.reader(run)
        tree = self.tree(e, run)
        self.assertEqual(len(tree), 3)
        self.inst.crash(proc)
        self.assertTrue(h.wait_until(lambda: not tree_alive(tree), 2.0), "the tree outlived the instance")
        h.end_instance(self.inst.data, self.inst.procs)
        proc2, run2 = self.spawn()
        e2 = self.reader(run2)
        self.assertTrue(e2.wait(lambda: e2.last_status() is not None))
        st = e2.last_status()
        self.assertEqual((st["state"], st["interrupted"], st["resumable"]), ("idle", True, True))
        time.sleep(1.0)
        self.assertEqual(len(self.lines()), 1, "an interrupted run started something by itself")
        e2.close()
        h.end_instance(self.inst.data, self.inst.procs)
        # The 120 s, with a clock the test moves, in this process on the same private folder.
        s = settings(port=h.free_port(), terminal=dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON,
                                                        brief=None))
        svc = service.Service(self.inst.data, self.inst.log, s, probe=Probe(False), names=lib.NAMES,
                              clock=Clock(time.time()), terminal_lead=[str(STANDIN), "raw"])
        mono = Mono(5000.0)
        svc.terminal.clock = mono
        with mock.patch.dict(os.environ, {"SCDASH_STANDIN_REPORTS": str(self.reports)}):
            t, _ = run_in_thread(svc)
            try:
                self.assertTrue(h.wait_until(lambda: svc.terminal._began is not None and svc.port, 10))
                self.assertTrue(svc.terminal.status_object()["interrupted"])
                mono.t += 119
                svc.terminal.tick()
                self.assertTrue(svc.terminal.status_object()["interrupted"], "let go before 120 s")
                mono.t += 2
                svc.terminal.tick()
                st = svc.terminal.status_object()
                self.assertEqual((st["interrupted"], st["resumable"]), (False, True))
                self.assertIs(json.loads(svc.private.read(terminal.STATE_FILE, 4096))["running"], False)
                self.assertTrue(h.wait_until(lambda: h.status(svc.port) is not None, 10))
                e3 = Events(svc.port, token=svc.token, extra=("Cookie: %s" % h.window_cookie(svc.port, svc.token,
                                                                                             self.inst.data),))
                self.streams.append(e3)
                self.assertTrue(h.wait_until(lambda: len(self.lines()) == 2, 15), "no autostart after the 120 s")
            finally:
                svc.request_stop()
                t.join(30)

    def test_11_a_clean_stop_ends_the_tree_first(self):
        proc, run = self.spawn()
        e = self.reader(run)
        tree = self.tree(e, run)
        info = service.instance_info(service.Paths(self.inst.data))
        service.ask_to_stop(info, "the test")
        gone_at = h.wait_until(lambda: not tree_alive(tree) and time.monotonic(), 10)
        proc.wait(20)
        self.assertTrue(gone_at, "the tree outlived the stop")
        log = (self.inst.data / "service.log").read_text(encoding="utf-8")
        self.assertLess(log.rindex("terminal: the program ended"), log.rindex(" stopped"),
                        "the terminal ended after the instance's last line")

    def test_14_the_environment(self):
        env = {"CLAUDE_CODE_SESSION_ID": str(uuid.uuid4()), "CLAUDE_CODE_MESSAGING_TOKEN": "secret-token",
               "VSCODE_PID": "1234"}
        proc, run = self.spawn(env=env)
        e = self.reader(run)
        self.assertTrue(h.wait_until(self.lines, 15), e.kinds())
        names = set(self.lines()[0]["env"])
        for name in env:
            self.assertNotIn(name, names)
        self.assertIn("SCDASH_STANDIN_REPORTS", names, "the rest of the environment is handed on")
        # T110 (review T125 F5): the service's own two defaults reach the program through its own path,
        # though every other CLAUDE name is taken out (their values are test_terminal's: the stand-in
        # prints names only)
        for name in ("CLAUDE_CODE_HIDE_CWD", "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION"):
            self.assertIn(name, names, "%s reaches the program" % name)


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class StopInProcess(TermCase):
    def test_11_terminal_requests_get_503_from_the_stop_and_the_tree_ends_before_the_server(self):
        svc = self.start()
        e = self.running(svc)
        pid = identities([self.report_lines()[0]["pid"]])
        gate, entered = threading.Event(), threading.Event()
        real_close, seen = svc._close_terminal, {}

        def held_close():
            entered.set()
            gate.wait(10)
            real_close()
        real_stop = svc.server.stop

        def stop_server():
            seen["alive_at_server_stop"] = tree_alive(pid)
            real_stop()
        with mock.patch.object(svc, "_close_terminal", held_close), mock.patch.object(svc.server, "stop", stop_server):
            svc.request_stop()
            self.assertTrue(entered.wait(10))
            for path in ROUTES:
                self.assertEqual(self.post(svc, path, GOOD[path]), (503, {"error": "shutting down"}), path)
            gate.set()
            self.threads[-1].join(20)
        self.assertEqual(seen["alive_at_server_stop"], [], "the server stopped before the tree was gone")
        self.assertTrue(json.loads(svc.private.read(terminal.STATE_FILE, 4096))["running"],
                        "terminal.json keeps running true at the service's stop")


# ---------------------------------------------------------------------------------- 12, 13, 15, 16

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class BriefMissingAndStatus(TermCase):
    def test_12_the_brief(self):
        root = Path(tempfile.mkdtemp(prefix="scdash-term-root-"))
        self.addCleanup(h.remove_tree, root)
        (root / "brief-under-test.md").write_text("FIRST TEXT", encoding="utf-8")
        outside = root.parent / ("outside-%s.md" % uuid.uuid4().hex[:6])
        outside.write_text("x", encoding="utf-8")
        self.addCleanup(outside.unlink)
        with mock.patch.object(config, "REPO_ROOT", root):
            svc = self.start(brief="brief-under-test.md", brief_note="THE NOTE")
        e = self.running(svc)
        brief = svc.private.folder() / terminal.BRIEF_FILE
        self.assertEqual(brief.read_text(encoding="utf-8"), "THE NOTE\n\nFIRST TEXT")
        (root / "brief-under-test.md").write_text("SECOND TEXT", encoding="utf-8")
        self.post(svc, "/api/terminal/stop", {})
        self.post(svc, "/api/terminal/start", {"resume": False})
        self.assertTrue(e.wait(lambda: len(self.report_lines()) == 2, 15))
        self.assertEqual(brief.read_text(encoding="utf-8"), "THE NOTE\n\nSECOND TEXT")
        for setting, value in (("brief", "../" + outside.name), ("brief", "not-there.md"),
                               ("arguments", ["--dangerously-skip-permissions"])):
            self.post(svc, "/api/terminal/stop", {})
            svc.terminal.settings[setting] = value
            self.post(svc, "/api/terminal/start", {"resume": False})
            self.assertTrue(e.wait_state("failed"), (setting, value))
            why = e.last_status()["why"]
            self.assertTrue(why, (setting, value))
            for part in ("\\", "/", root.name, root.parent.name):
                self.assertNotIn(part, why, (setting, value, why))
            svc.terminal.settings[setting] = "brief-under-test.md" if setting == "brief" else []

    def test_15_missing(self):
        empty = tempfile.mkdtemp(prefix="scdash-no-claude-")
        self.addCleanup(h.remove_tree, empty)
        with mock.patch.dict(os.environ, {"PATH": empty}):
            svc = self.start(program=None)
            e = self.stream(svc)
            self.assertTrue(e.wait_state("missing"))
        self.assertEqual(e.last_status()["why"], "claude.exe was not found on the PATH")
        self.assertEqual(e.last_status()["program"], "claude.exe")
        cmd = Path(empty) / "claude.cmd"
        cmd.write_text("@echo off\n", encoding="ascii")
        svc.terminal.settings["program"] = str(cmd)
        self.post(svc, "/api/terminal/start", {"resume": False})
        self.assertTrue(e.wait(lambda: e.last_status()["why"] == "claude.cmd is not a program file (.exe)"))
        self.assertEqual(e.last_status()["state"], "missing")

    def test_16_status_json(self):
        svc = self.start()
        self.running(svc)
        sid = svc.terminal._session_id
        p = h.cli("status", "--json", "--data", self.inst.data, "--port", svc.port)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        block = out["status"]["terminal"]
        self.assertEqual(block["enabled"], True)
        self.assertEqual(block["state"], "running")
        self.assertTrue(block["reader"])
        self.assertEqual(block["program"], Path(PYTHON).name)
        self.assertGreaterEqual(block["processes"], 1)
        for key in ("seconds", "since_key_s", "since_output_s", "cpu_seconds", "peak_memory"):
            self.assertIn(key, block)
        self.assertNotIn(sid, p.stdout, "the conversation id")
        home = os.path.normcase(os.environ.get("USERPROFILE") or os.path.expanduser("~"))
        self.assertNotIn(home, os.path.normcase(json.dumps(out["status"]).replace("\\\\", "\\")))


@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class NothingKept(TermCase):
    """Rule 2: nothing typed and nothing shown is written anywhere, at any log level."""

    def test_13_markers_are_in_no_file(self):
        typed = "typed" + uuid.uuid4().hex             # lower case: "F", "K" and "X" are the stand-in's commands
        shown = "SHOWN" + uuid.uuid4().hex.upper()
        with mock.patch.dict(os.environ, {shown: "1"}):    # the stand-in prints its variables' names
            svc = self.start(brief="SCBOT.md")
            for hd in svc.log.handlers:
                hd.setLevel(logging.DEBUG)
            e = self.running(svc)
        self.assertTrue(e.wait(lambda: shown.encode() in e.output(), 10), "the stand-in did not show the marker")
        self.type(svc, typed, 1)
        self.assertTrue(e.wait(lambda: typed in keys_in(e.text()), 10))
        logging.getLogger("scdash.terminal").debug("the module's own logger is quiet too")
        svc.request_stop()
        self.threads[-1].join(30)
        folders = [self.inst.data, svc.private.folder()]
        seen = 0
        for folder in folders:
            for path in Path(folder).rglob("*"):
                if path.is_file():
                    seen += 1
                    data = path.read_bytes()
                    for marker in (typed, shown):
                        for enc in ("utf-8", "utf-16-le"):
                            self.assertNotIn(marker.encode(enc), data, (path.name, marker[:5]))
        self.assertGreater(seen, 3, "the folders were looked in")
        self.assertIn("terminal:", (self.inst.data / "service.log").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------- rule 5

@unittest.skipUnless(ON_WINDOWS, "the pseudo-console is Windows only")
class ReaderThreadTakesNoLock(TermCase):
    """Rule 5: the Session's reader thread only feeds the stream: with the deciding object's lock
    and the main loop's held, output still flows into the stream."""

    def test_output_flows_with_both_locks_held(self):
        svc = self.start()
        e = self.running(svc)
        before = svc.terminal_stream.offset
        with svc._lock, svc.terminal._lock:
            svc.terminal._run.session.write(b"F")
            end = time.monotonic() + 10
            while svc.terminal_stream.offset < before + 100_000 and time.monotonic() < end:
                time.sleep(0.02)
            grew = svc.terminal_stream.offset - before
        self.assertGreater(grew, 100_000, "the reader thread waited for a lock")
        self.assertTrue(e.wait(lambda: b"FLOODDONE" in e.output(), 20))


# ---------------------------------------------------------------------------------- 17: stage A's ordering, with a made-up Session

class FakeSession:
    """A made-up Session. `how`: "early" (stop() returns before on_exit, which never comes by
    itself) or the seconds an on_exit called from stop() reports. `start_gate` / `stop_gate`, when
    set (threading.Event), hold start() / stop() until they are set."""
    made = []
    how = "early"
    start_gate = stop_gate = None

    def __init__(self, program, arguments, cwd, env, cols, rows, priority, on_output, on_exit, log=None):
        self.on_output, self.on_exit = on_output, on_exit
        self.running = False
        self.stopped = False
        self.how = FakeSession.how
        self.start_gate, self.stop_gate = FakeSession.start_gate, FakeSession.stop_gate
        self.writes = []
        self.in_stop = threading.Event()
        FakeSession.made.append(self)

    def start(self):
        if self.start_gate is not None:
            self.start_gate.wait(10)
        self.running = True

    def write(self, data):
        self.writes.append(data)
        return True

    def resize(self, cols, rows):
        return cols, rows

    def stats(self):
        return {"processes": 1, "cpu_seconds": 0.0, "peak_memory": None}

    def stop(self, timeout=5.0):
        self.in_stop.set()
        if self.stop_gate is not None:
            self.stop_gate.wait(10)
        self.stopped = True
        self.running = False
        if self.how == "early":                        # the tree gone, on_exit later
            return True
        t = threading.Thread(target=self.on_exit, args=(1, self.how), daemon=True)
        t.start()                                      # the finisher's on_exit, waited for as stop() does
        t.join(timeout)
        return not t.is_alive()


class Files:
    def __init__(self):
        self.files = {}

    def read(self, name, limit):
        return self.files.get(name)

    def write(self, name, data):
        self.files[name] = bytes(data)
        return "C:\\private\\" + name


class StageAOrdering(unittest.TestCase):
    def make(self, how):
        FakeSession.how, FakeSession.made = how, []
        FakeSession.start_gate = FakeSession.stop_gate = None
        self.stream = ByteStream()
        self.t = terminal.Terminal(dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None),
                                   lib.DASHBOARD, Files(), self.stream, lead=["x"], session_class=FakeSession)
        self.t.begin()
        self.addCleanup(self.t.close)
        return self.t

    def test_a_stop_before_on_exit_and_a_late_on_exit(self):
        t = self.make("early")
        self.assertEqual(t.start(False), (200, {"ok": True}))
        first = FakeSession.made[0]
        self.assertEqual(t.stop(), (200, {"ok": True}))
        self.assertEqual((t.status_object()["state"], t.status_object()["why"]), ("idle", "Stopped."))
        first.on_exit(1, 0.4)                          # late, and "at once": changes nothing
        self.assertEqual((t.status_object()["state"], t.status_object()["why"]), ("idle", "Stopped."))
        t.start(False)
        second = FakeSession.made[1]
        t.tick()
        first.on_exit(1, 0.4)                          # late again, with a new run going
        self.assertIs(t._run.session, second)
        self.assertIn(t.status_object()["state"], ("starting", "running"))

    def test_a_stopped_run_two_seconds_old_is_not_failed(self):
        t = self.make(2.0)
        t.start(False)
        t.stop()
        self.assertEqual((t.status_object()["state"], t.status_object()["why"]), ("idle", "Stopped."))

    def test_a_stop_while_on_exit_runs_does_not_deadlock(self):
        t = self.make(0.5)
        t.start(False)
        done = {}
        th = threading.Thread(target=lambda: done.setdefault("r", t.stop()), daemon=True)
        t0 = time.monotonic()
        th.start()
        th.join(5)
        self.assertEqual(done.get("r"), (200, {"ok": True}))
        self.assertLess(time.monotonic() - t0, 1.0)

    def test_a_program_that_prints_nothing_is_running_after_two_seconds(self):
        t = self.make("early")
        mono = Mono(100.0)
        t.clock = mono
        t.start(False)
        t.tick()
        self.assertEqual(t.status_object()["state"], "starting")
        mono.t += 1.9
        t.tick()
        self.assertEqual(t.status_object()["state"], "starting")
        mono.t += 0.2
        t.tick()
        self.assertEqual(t.status_object()["state"], "running")

    def test_running_at_the_first_output(self):
        t = self.make("early")
        t.clock = Mono(100.0)
        t.start(False)
        FakeSession.made[0].on_output(b"x")
        self.assertTrue(h.wait_until(lambda: t.status_object()["state"] == "running", 2), "the timer thread")

    def test_a_natural_end(self):
        t = self.make("early")
        t.start(False)
        s = FakeSession.made[0]
        s.on_exit(0, 0.5)
        self.assertEqual(t.status_object()["state"], "exited")
        self.assertEqual(t.status_object()["exit_code"], 0)
        self.assertFalse(json.loads(t.files.files[terminal.STATE_FILE])["running"])


class TheRules(unittest.TestCase):
    """The deciding object's rules one by one, with a made-up Session and a clock the test moves
    (T065's findings F2 and F3, its smaller points, and the mutations M24, M32, M34, M38, M46, M47,
    M49 and M49b that no test caught)."""

    def make(self, files=None, **kw):
        FakeSession.how, FakeSession.made = "early", []
        FakeSession.start_gate = FakeSession.stop_gate = None
        self.addCleanup(setattr, FakeSession, "start_gate", None)
        self.mono = Mono(1000.0)
        self.stream = ByteStream()
        self.files = files or Files()
        block = dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None)
        block.update(kw)
        self.t = terminal.Terminal(block, lib.DASHBOARD, self.files, self.stream, lead=["x"],
                                   session_class=FakeSession, clock=self.mono)
        self.t.begin()
        self.addCleanup(self.t.close)
        return self.t

    def state(self):
        st = self.t.status_object()
        return st["state"], st["why"]

    def recorded(self):
        return json.loads(self.files.files[terminal.STATE_FILE])

    def reader_comes(self):
        """A reader attaches in the stream (its number set, as serve() does under the stream's
        lock), then its attach is told."""
        with self.stream._cond:
            self.stream._readers += 1
            self.stream._reader = self.stream._readers
        self.t._attached()

    def reader_goes(self):
        with self.stream._cond:
            self.stream._reader = 0
        self.t._idle()

    def interrupted_files(self):
        files = Files()
        files.files[terminal.STATE_FILE] = json.dumps({"session": str(uuid.uuid4()), "running": True}).encode()
        return files

    def test_terminal_json_says_running_false_before_the_tree_is_gone(self):
        """F3: the stop wrote terminal.json only once the tree was gone (up to 5 s), so `idle` was
        published while the file still said `running`: a service killed meanwhile would have
        started `interrupted` after a stop."""
        t = self.make()
        t.start(False)
        self.assertIs(self.recorded()["running"], True)
        s = FakeSession.made[0]
        s.stop_gate = gate = threading.Event()
        self.addCleanup(gate.set)
        th = threading.Thread(target=t.stop, daemon=True)
        th.start()
        self.assertTrue(s.in_stop.wait(5), "the stop did not reach the Session")
        self.assertEqual(self.state(), ("idle", "Stopped."))
        self.assertIs(self.recorded()["running"], False, "the file said running while the tree was ending")
        gate.set()
        th.join(5)

    def test_a_stop_with_nothing_running_changes_nothing(self):
        """The review's smaller point: it said "Stopped." and dropped `interrupted`."""
        files = self.interrupted_files()
        t = self.make(files=files)
        self.assertTrue(t.status_object()["interrupted"])
        self.assertEqual(t.stop(), (200, {"ok": True}))
        st = t.status_object()
        self.assertEqual((st["state"], st["why"], st["interrupted"]), ("idle", "", True))
        self.assertIs(self.recorded()["running"], True, "terminal.json was changed")
        t.start(False)
        FakeSession.made[0].on_exit(3, 9.0)            # it ended by itself
        self.assertEqual(t.stop(), (200, {"ok": True}))
        st = t.status_object()
        self.assertEqual((st["state"], st["exit_code"]), ("exited", 3), "the exit was overwritten")

    def test_a_start_prepared_while_a_stop_came_is_dropped(self):
        """M32."""
        t = self.make()
        gate, inside = threading.Event(), threading.Event()
        real = terminal.find_program

        def held(setting):
            inside.set()
            gate.wait(10)
            return real(setting)
        with mock.patch.object(terminal, "find_program", held):
            th = threading.Thread(target=t.start, args=(False,), daemon=True)
            th.start()
            self.assertTrue(inside.wait(5))
            self.assertEqual(self.state()[0], "starting")
            self.assertEqual(t.stop(), (200, {"ok": True}))
            gate.set()
            th.join(5)
        self.assertEqual(self.state(), ("idle", "Stopped."))
        self.assertEqual(FakeSession.made, [], "a program was started for a start the stop had called off")
        self.assertIsNone(t._run)

    def test_a_late_piece_of_an_old_run_is_not_fed_to_the_new_one(self):
        """M24: the old run's reader thread can still hand over a piece after the new run began."""
        t = self.make()
        t.start(False)
        first = FakeSession.made[0]
        first.on_output(b"FIRST")
        t.stop()
        t.start(False)
        FakeSession.made[1].on_output(b"SECOND")
        first.on_output(b"LATE")
        head, tail, cut = self.stream.kept()
        self.assertEqual((head + tail, cut), (b"SECOND", False))

    def test_in_seq_starts_again_at_each_start(self):
        """M34."""
        t = self.make()
        t.start(False)
        for seq in (1, 2, 3):
            self.assertEqual(t.keys(seq, "a")[0], 200)
        t.stop()
        t.start(False)
        self.assertEqual(t.status_object()["in_seq"], 0)
        self.assertEqual(t.keys(1, "b"), (200, {"ok": True, "seq": 1}))
        self.assertEqual(FakeSession.made[1].writes, [b"b"])

    def test_keys_only_while_the_session_runs(self):
        """M49b: no key while the Session is still being started, nor once it is no longer running
        (its program ended, its on_exit not in yet)."""
        t = self.make()
        FakeSession.start_gate = gate = threading.Event()
        self.addCleanup(gate.set)
        th = threading.Thread(target=t.start, args=(False,), daemon=True)
        th.start()
        self.assertTrue(h.wait_until(lambda: FakeSession.made and t._run is not None, 5))
        self.assertEqual(t.keys(1, "a"), (503, {"error": "not running"}), "a key before the Session ran")
        gate.set()
        th.join(5)
        self.assertEqual(t.keys(1, "a")[0], 200)
        FakeSession.made[0].running = False
        self.assertEqual(t.keys(2, "b"), (503, {"error": "not running"}))
        self.assertEqual(FakeSession.made[0].writes, [b"a"])

    def test_a_start_clears_interrupted(self):
        """M49: a start the page chose (no reader counted: posted at once) must end `interrupted`,
        or its 120 s would later write `running` false under the new run."""
        t = self.make(files=self.interrupted_files(), linger_seconds=10 ** 6)
        old = self.recorded()["session"]
        self.assertTrue(t.status_object()["interrupted"])
        self.assertEqual(t.start(False), (200, {"ok": True}))
        self.assertNotEqual(self.recorded()["session"], old)
        self.mono.t += terminal.INTERRUPTED_SECONDS + 1
        t.tick()
        self.assertIs(self.recorded()["running"], True, "the old run's 120 s let go of the new one")
        self.assertIn(self.state()[0], ("starting", "running"))

    def test_busy(self):
        """M46: stage C's window close asks it."""
        t = self.make(linger_seconds=10 ** 6)
        self.assertFalse(t.busy())
        t.start(False)
        FakeSession.made[0].on_output(b"x")
        self.assertTrue(t.busy(), "output just now")
        self.mono.t += terminal.BUSY_OUTPUT_SECONDS + 1
        self.assertFalse(t.busy(), "output a minute ago and no key")
        self.assertEqual(t.keys(1, "a")[0], 200)
        self.mono.t += terminal.BUSY_KEY_SECONDS - 5
        self.assertTrue(t.busy(), "a key within 30 minutes")
        self.mono.t += 10
        self.assertFalse(t.busy())

    def test_the_linger_counts_from_the_reader_leaving(self):
        """M47: counted from the run's start, a window open for longer than the linger would end
        Claude the moment it closed."""
        t = self.make(linger_seconds=60)
        t.start(False)
        self.reader_comes()
        self.mono.t += 1000
        t.tick()
        self.reader_goes()
        self.mono.t += 59
        t.tick()
        self.assertIn(self.state()[0], ("starting", "running"), "ended before the linger was up")
        self.mono.t += 2
        t.tick()
        self.assertEqual(self.state(), ("idle", terminal.WHY_LINGER))

    def test_an_old_readers_going_told_after_a_new_one_came_is_dropped(self):
        """F2, the deciding object's half: the stream already holds a newer reader (its attach was
        told first), then the old reader's going is told."""
        t = self.make(linger_seconds=60)
        t.start(False)
        self.reader_comes()
        with self.stream._cond:
            self.stream._readers += 1
            self.stream._reader = self.stream._readers
        t._idle()
        self.mono.t += 3600
        t.tick()
        self.assertIn(self.state()[0], ("starting", "running"), "ended under an attached reader")
        self.assertTrue(t.info()["reader"])

    def test_an_attach_told_after_the_readers_have_gone_changes_nothing(self):
        """T065 N1: an attach told late, once that reader and any newer one have gone, set the
        reader on with none there, so the program ran on with no window and `status` said
        `reader: true`; with autostart it started a program for a page that was gone."""
        t = self.make(linger_seconds=60)
        t.start(False)
        self.reader_comes()
        self.reader_goes()                             # the linger counts from here
        t._attached()                                  # an attach told late: the stream holds no reader
        self.assertFalse(t.info()["reader"])
        self.mono.t += 61
        t.tick()
        self.assertEqual(self.state(), ("idle", terminal.WHY_LINGER), "the program ran on with no reader")
        t = self.make()                                # autostart, nothing run yet
        t._attached()
        self.assertEqual((self.state()[0], FakeSession.made, t.info()["reader"]), ("idle", [], False),
                         "a program was started for a reader that had gone")
        self.reader_comes()                            # a reader that is there gets its autostart
        self.assertEqual(len(FakeSession.made), 1)

    def test_why_and_program_are_cleaned_and_bounded(self):
        """M38: every text in a status is cleaned and bounded (the settings are the user's, but the
        page shows these as text)."""
        t = self.make(program="evil\x1b[2J‮" + "x" * 300)   # not a full path: `missing`, named
        t.start(False)
        st = t.status_object()
        self.assertEqual(st["state"], "missing")
        for key in ("why", "program"):
            self.assertLessEqual(len(st[key]), terminal.WHY_MAX, key)
            self.assertTrue(st[key].startswith("evil[2Jxxx"), (key, st[key][:20]))
            self.assertIsNone(re.search("[\x00-\x1f‮]", st[key]), key)
        self.assertIsNone(re.search("[\x00-\x1f‮]", t.info()["program"]))

    def test_an_unforeseen_fault_in_a_start_is_failed_and_logged(self):
        """The review's smaller point: an exception `_launch` did not expect left the state at
        `starting` (from a route a 500; from the stream's attach, swallowed with no log line)."""
        class Broken(FakeSession):
            def start(self):
                raise RuntimeError("not foreseen")
        for path in ("route", "attach"):
            with self.subTest(path=path):
                t = self.make()
                t.session_class = Broken
                with self.assertLogs("scdash.terminal", "WARNING") as seen:
                    if path == "route":
                        self.assertEqual(t.start(False), (200, {"ok": True}))
                    else:
                        self.reader_comes()
                self.assertEqual(self.state(), ("failed", "The program could not be started (RuntimeError)."))
                self.assertTrue(any("RuntimeError" in ln for ln in seen.output), seen.output)
                self.assertFalse(any("not foreseen" in ln for ln in seen.output), "an exception's text in the log")
                self.assertTrue(FakeSession.made[-1].stopped, "the Session it made was not stopped")
                self.assertIsNone(t._run)


class CallbackOrder(unittest.TestCase):
    """The stream's two callbacks with a real Server and readers, the program a made-up Session
    (T065 F2, and its smaller point about the autostart)."""

    def setUp(self):
        FakeSession.how, FakeSession.made = "early", []
        FakeSession.start_gate = FakeSession.stop_gate = None
        self.token = "t" * 40
        self.stream = ByteStream()
        self.t = terminal.Terminal(dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None,
                                        linger_seconds=1.0), lib.DASHBOARD, Files(), self.stream, lead=["x"],
                                   session_class=FakeSession)
        self.t.begin()
        self.addCleanup(self.t.close)
        self.srv = Server(h.free_port(), self.token)
        self.srv.stream("/out", self.stream, PRIVATE)
        self.srv.start()
        self.addCleanup(self.srv.stop)

    def reader(self):
        e = Events(self.srv.port, "/out", token=self.token)
        self.addCleanup(e.close)
        self.assertTrue(e.wait(lambda: "live" in e.kinds(), 5), e.kinds())
        return e

    def test_a_reload_whose_attach_is_told_before_the_old_readers_going_keeps_the_run(self):
        """F2 (the review's probe p2): the stream tells the two outside its lock, so they can come
        in either order. It used to end the conversation under the open window a linger later."""
        a = self.reader()
        self.assertTrue(h.wait_until(lambda: FakeSession.made and FakeSession.made[0].running, 5), "no autostart")
        told = self.stream.on_idle
        self.stream.on_idle = lambda: (time.sleep(0.6), told())     # the old reader's thread is slow to get there
        a.close()
        self.assertTrue(h.wait_until(lambda: not self.stream.attached, 3))
        self.reader()                                  # the reloaded page, a moment later
        time.sleep(2.5)                                # past the late going (0.6 s) and the linger (1 s)
        self.assertIn(self.t.status_object()["state"], ("starting", "running"))
        self.assertTrue(self.t.info()["reader"])
        self.assertFalse(FakeSession.made[0].stopped, "the run was ended under an open window")

    def test_a_reader_whose_attach_is_told_late_holds_the_linger_off(self):
        """F2's other half: the stream has the new reader, its attach not told yet, and the linger
        comes up in between. The linger asks the stream too, so it does not end the run (which the
        late attach would then have started again, as a new visit)."""
        a = self.reader()
        self.assertTrue(h.wait_until(lambda: FakeSession.made and FakeSession.made[0].running, 5), "no autostart")
        a.close()
        self.assertTrue(h.wait_until(lambda: not self.t.info()["reader"], 3))
        told = self.stream.on_attach
        self.stream.on_attach = lambda: (time.sleep(1.5), told())   # the new reader's thread is slow to tell
        time.sleep(0.3)
        self.reader()
        time.sleep(1.8)                                # the linger (1 s from the going) came up meanwhile
        self.assertEqual(len(FakeSession.made), 1, "the run was ended and a new one started")
        self.assertFalse(FakeSession.made[0].stopped, "the run was ended under an open window")
        self.assertTrue(self.t.info()["reader"])

    def test_an_attach_told_after_its_reader_and_a_newer_one_have_gone_lets_the_linger_end_it(self):
        """T065 N1 (the reviewer's probe c1): reader A's attach is held 2.5 s; B takes the stream,
        is told at once and goes; A goes. A's attach, told then, must not count a reader: the
        linger ends the run, and nothing is started again."""
        r0 = self.reader()
        self.assertTrue(h.wait_until(lambda: FakeSession.made and FakeSession.made[0].running, 5), "no autostart")
        self.t.settings["linger_seconds"] = 3.0        # read at each turn: the run must outlive A's late telling
        told, slow = self.stream.on_attach, [True]

        def attach():
            if slow and slow.pop():
                time.sleep(2.5)
            told()
        self.stream.on_attach = attach
        r0.close()
        self.assertTrue(h.wait_until(lambda: not self.stream.attached, 3))
        a = Events(self.srv.port, "/out", token=self.token)
        self.addCleanup(a.close)
        time.sleep(0.15)
        b = self.reader()
        b.close()
        a.close()
        self.assertTrue(h.wait_until(lambda: not self.stream.attached, 3))
        self.assertTrue(h.wait_until(lambda: self.t.status_object()["state"] == "idle", 8),
                        "the run went on with no reader (reader: %s)" % self.t.info()["reader"])
        self.assertEqual(self.t.status_object()["why"], terminal.WHY_LINGER)
        time.sleep(0.5)
        self.assertFalse(self.t.info()["reader"])
        self.assertEqual(len(FakeSession.made), 1, "a program was started for a page that had gone")

    def test_the_first_status_after_an_autostart_already_says_starting(self):
        """Kept as built, on purpose (the review's smaller point, "the autostart runs before the
        page's first status"): the autostart is decided and the program started in the attach
        callback, before the reader's first turn, so the page's first status is the start's (it
        never shows `idle` for a moment) and the replay after it is the new run's, empty. The cost
        is the start's own time before that first status: the PATH looked through, the brief
        written, the console made and the process created."""
        t0 = time.monotonic()
        e = self.reader()
        took = time.monotonic() - t0
        self.assertIn(e.statuses()[0]["state"], ("starting", "running"))
        self.assertEqual(e.kinds()[:3], ["status", "reset", "live"])
        self.assertEqual(len(FakeSession.made), 1)
        self.assertLess(took, 2.0)


# ---------------------------------------------------------------------------------- 20: the settings

class Settings(unittest.TestCase):
    def check(self, block):
        notes = []
        ok, out = config._check("terminal", config.DEFAULTS["terminal"], block, notes)
        self.assertTrue(ok)
        return out, notes

    def test_each_bound(self):
        d = config.DEFAULTS["terminal"]
        for key, good, bad in (("linger_seconds", (10, 3600), (9, 3601, 60.5, True)),
                               ("scrollback", (500, 20000), (499, 20001)),
                               ("replay_kb", (16, 2048), (15, 2049)),
                               ("arguments", ([], ["--a"] * 16, ["x" * 200]), (["--a"] * 17, ["x" * 201], "--a", [1])),
                               ("brief", (None, "SCBOT.md", "a/b.md"), ("", "  ", 5)),
                               ("brief_note", ("", "n" * 600), ("n" * 601, None)),
                               ("program", (None, "C:\\x\\claude.exe"), (5, [])),
                               ("enabled", (True, False), ("yes", 1)), ("autostart", (True,), (1,)),
                               ("caution", (False,), ("no",))):
            for v in good:
                out, notes = self.check({key: v} if key == "scrollback" else {key: v, "scrollback": 777})
                self.assertEqual((out[key], notes), (v, []), (key, v))
            for v in bad:
                out, notes = self.check({key: v} if key == "scrollback" else {key: v, "scrollback": 777})
                self.assertEqual(out[key], d[key], (key, v))
                self.assertEqual(len(notes), 1, (key, v, notes))
                if key != "scrollback":
                    self.assertEqual(out["scrollback"], 777, "the block's other keys are kept")

    def test_the_words(self):
        out, notes = self.check({"priority": "high", "non_ascii_keys": "utf16", "linger_seconds": 90})
        self.assertEqual((out["priority"], out["non_ascii_keys"], out["linger_seconds"]), ("below_normal", "utf8", 90))
        self.assertEqual(len(notes), 2)
        self.assertTrue(all("must be one of" in n for n in notes), notes)
        out, notes = self.check({"priority": "normal", "non_ascii_keys": "key_records"})
        self.assertEqual((out["priority"], out["non_ascii_keys"], notes), ("normal", "key_records", []))

    def test_the_example_file_holds_the_defaults(self):
        example = json.loads((lib.DASHBOARD / "config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(example["terminal"], config.DEFAULTS["terminal"])
        self.assertIs(example["terminal"]["enabled"], False)
        self.assertEqual(config.DEFAULTS["terminal"]["brief_note"], terminal.DEFAULT_NOTE)

    def test_replay_with_terminal_keeps_the_block(self):
        spec = importlib.util.spec_from_file_location("scdash_cli_terminal_test", str(h.SCRIPT))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        d = Path(tempfile.mkdtemp(prefix="scdash-test-replay-"))
        self.addCleanup(h.remove_tree, d)
        (d / "config.json").write_text(json.dumps({"terminal": {"scrollback": 1234, "linger_seconds": 30}}),
                                       encoding="utf-8")
        seen = {}

        class Recorder:
            def __init__(self, data, log, settings, **kw):
                seen["settings"] = settings
                self.log = logging.getLogger("scdash.test.recorder")
                self.refusal = None

            def run(self):
                return 0
        with mock.patch.object(service, "Service", Recorder), mock.patch("sys.stdout"):
            code = cli.main(["replay", str(h.RUN_A), "--terminal", "--data", str(d), "--port", str(h.free_port())])
        self.assertEqual(code, 0)
        self.assertEqual(seen["settings"]["terminal"],
                         dict(config.DEFAULTS["terminal"], scrollback=1234, linger_seconds=30, enabled=True))


class PrivateFolder(unittest.TestCase):
    def test_one_function_under_the_run_s_folder(self):
        d = Path(tempfile.mkdtemp(prefix="scdash-test-pf-"))
        self.addCleanup(h.remove_tree, d)
        folder = service.private_folder(d / "data")
        self.assertEqual(folder.parent.parent, Path(lib.TEST_PRIVATE))
        self.assertEqual(folder.name, service.lock_name(d / "data")[len("scdash-"):])
        self.assertEqual(len(folder.name), 24)
        self.assertFalse(folder.exists(), "made on first use only")
        self.assertEqual(service.private_folder(d / "data", make=True), folder)
        self.assertTrue(folder.is_dir())
        self.assertEqual(service.private_folder(d / "data", given=d / "mine"), d / "mine")

    @unittest.skipUnless(ON_WINDOWS, "a junction is Windows only")
    def test_never_through_a_link(self):
        from test_service import make_junction
        d = Path(tempfile.mkdtemp(prefix="scdash-test-pf-"))
        self.addCleanup(h.remove_tree, d)
        target = d / "elsewhere"
        target.mkdir()
        if not make_junction(d / "linked", target):
            self.skipTest("no junction could be made")
        with self.assertRaises(OSError):
            service.private_folder(d / "data", given=d / "linked", make=True)
        files = service.PrivateFiles(d / "data", given=d / "linked")
        with self.assertRaises(OSError):
            files.write("terminal.json", b"{}")
        self.assertEqual(list(target.iterdir()), [], "nothing was written through the junction")

    def test_the_files_bounds(self):
        """T065 M12: a file over its bound is not read (terminal.json's 4 KB)."""
        d = Path(tempfile.mkdtemp(prefix="scdash-test-pf-"))
        self.addCleanup(h.remove_tree, d)
        files = service.PrivateFiles(d / "data", given=d / "mine")
        files.write("terminal.json", b"x" * 4097)
        self.assertIsNone(files.read("terminal.json", 4096))
        files.write("terminal.json", b"x" * 4096)
        self.assertEqual(files.read("terminal.json", 4096), b"x" * 4096)
        self.assertIsNone(files.read("not-there.json", 4096))

    @unittest.skipUnless(ON_WINDOWS, "a junction is Windows only")
    def test_a_file_that_is_a_link_or_a_folder(self):
        """T065 M13, M14: a name in the folder that is a junction, or a folder, is not read (None,
        never an exception), and a write to a junction is refused for being one, before anything is
        written. (A file link needs a privilege this PC's account lacks [seen 2026-11-29: error
        1314]; a junction is the link a user can make.)"""
        from test_service import make_junction
        d = Path(tempfile.mkdtemp(prefix="scdash-test-pf-"))
        self.addCleanup(h.remove_tree, d)
        mine, target = d / "mine", d / "elsewhere"
        mine.mkdir()
        target.mkdir()
        (target / "x").write_bytes(b"x")
        files = service.PrivateFiles(d / "data", given=mine)
        (mine / "brief.md").mkdir()
        self.assertIsNone(files.read("brief.md", 4096), "a folder in a file's place")
        if not make_junction(mine / "terminal.json", target):
            self.skipTest("no junction could be made")
        self.assertIsNone(files.read("terminal.json", 4096), "a junction in a file's place")
        with self.assertRaisesRegex(OSError, "terminal.json is a junction or a link"):
            files.write("terminal.json", b"{}")
        self.assertEqual(sorted(p.name for p in mine.iterdir()), ["brief.md", "terminal.json"], "a file was left")
        self.assertEqual([p.name for p in target.iterdir()], ["x"])

    def test_the_service_uses_the_folder_it_is_given(self):
        """T065 M16: Service(private_dir=) is the folder the terminal's files go to."""
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        given = inst.dir / "given-private"
        s = settings(port=inst.port, terminal=dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None))
        svc = service.Service(inst.data, inst.log, s, probe=Probe(False), names=lib.NAMES, clock=Clock(time.time()),
                              terminal_lead=[str(STANDIN), "raw"], private_dir=given)
        self.addCleanup(svc.close)                     # never run: only its log file to let go
        self.assertEqual(svc.private.folder(), given)
        svc.terminal.files.write(terminal.STATE_FILE, b"{}")
        self.assertTrue((given / terminal.STATE_FILE).is_file())
        self.assertFalse(service.private_folder(inst.data).exists(), "the default folder was used")


class TheRealClaudeIsFenced(unittest.TestCase):
    """T065 F6: with `terminal.program` null the program is `claude.exe` from the PATH, and
    `autostart` is on by default, so a test that left the setting out would start the real one.
    scdash_testlib drops every PATH folder holding a `claude.exe`, here and in every process a test
    starts. On a PC with none on its PATH this shows nothing; on this one it did [seen 2026-11-29:
    one folder dropped]."""

    def test_find_program_finds_none(self):
        self.assertEqual(terminal.find_program(None), (None, "claude.exe was not found on the PATH"))

    def test_nor_in_a_process_a_test_starts(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from scdash import terminal; "
                "print(terminal.find_program(None)[0])")
        p = subprocess.run([sys.executable, "-c", code, str(lib.DASHBOARD)], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "None"), p.stderr)


if __name__ == "__main__":
    unittest.main()
