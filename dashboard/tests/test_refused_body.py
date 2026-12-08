"""An oversized request body is answered 413, and the client reads that 413 (T444).

Seen once (2026-12-07, about 5 PM, a whole-suite run at -j 10 with the game running):
`test_wiring.PickGroupRoutes.test_guarded_refused_unchanged_then_accepted_over_http` read status
0, the connection reset, where it expected 413; it passed 3 of 3 alone. The cause, reproduced here:
the server answered 413 as soon as it had the head and closed the socket with most of the body
unread. A socket closed with unread bytes, or one that bytes reach after its close, answers with a
reset, and on Windows a reset that reaches the client before it has read the answer throws the
answer away (its recv fails with WSAECONNRESET). A client that is late to read, as under load, then
loses the 413. Since T444 the server, after the 413, ends its side of the connection and reads and
drops the declared body (server.py, `Handler._drain_refused`), within bounds: the declared length
but at most `REFUSED_DRAIN_BYTES` (1 MiB), at most `REFUSED_DRAIN_SECONDS` (1 s), and never past
the request's deadline (5 s after the connection came in).

Each client here waits before it reads, which is the load made certain. `LateReader` holds the
cases (its docstring says which lost the 413 before T444); `GuardRefusals` the guard's 403s and
its 415, which drain the same way; `Bounds` holds the drain to its bounds.
No test loads the PC: each one is a few connections on loopback."""
import json
import socket
import threading
import time
import unittest
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_service_helpers as h

from scdash import config, server
from scdash.server import CHANGE, READ, Server

TOKEN = "test-token-not-secret-0123456789abcdef"
LATE = 0.3            # seconds a client waits before it reads: long past the server's answer and close
RESETS = (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)


class RefusedCase(unittest.TestCase):
    def setUp(self):
        self.srv = Server(h.free_port(), TOKEN, page_vars={"terminal": "off", "mode": "live", "instance": "1/x",
                                                           "orient": "auto"}, poll_interval=0.05)
        self.calls = []
        self.srv.route("GET", "/api/health", lambda r: (200, {"program": "scdash", "pid": 1, "started": "x"}), READ)
        self.srv.route("POST", "/api/change", lambda r: (self.calls.append(r.json) or (200, {"ok": True})), CHANGE)
        self.srv.start()
        self.port = self.srv.port

    def tearDown(self):
        self.srv.stop()

    def head(self, length):
        return ("POST /api/change HTTP/1.0\r\nHost: 127.0.0.1:%d\r\nContent-Type: application/json\r\n"
                "Origin: http://127.0.0.1:%d\r\n%s: %s\r\nContent-Length: %d\r\n\r\n"
                % (self.port, self.port, server.TOKEN_HEADER, TOKEN, length)).encode("latin-1")

    def read_all(self, s, timeout=5.0):
        """Everything the server sends until its end, and what ended the read ("end", "reset" or
        "timeout")."""
        end, chunks, how = time.monotonic() + timeout, [], "timeout"
        while time.monotonic() < end:
            s.settimeout(max(0.01, end - time.monotonic()))
            try:
                b = s.recv(65536)
            except RESETS:
                how = "reset"
                break
            except socket.timeout:
                break
            if not b:
                how = "end"
                break
            chunks.append(b)
        return b"".join(chunks), how

    def outcome(self, sends, length):
        """One connection: the head for `length` body bytes, then each of `sends` (bytes, or a
        number of seconds to wait), then a wait of LATE, then the answer read to its end. Returns
        (status, how the read ended, a send's error or None): status 0 when no answer was read."""
        err = None
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            try:
                s.sendall(self.head(length))
                for step in sends:
                    if isinstance(step, (int, float)):
                        time.sleep(step)
                    else:
                        s.sendall(step)
            except RESETS as e:
                err = type(e).__name__
            time.sleep(LATE)
            raw, how = self.read_all(s)
        first = raw.split(b"\r\n", 1)[0].split()
        status = int(first[1]) if len(first) > 1 and first[1].isdigit() else 0
        return status, how, err

    def assert_413(self, got):
        self.assertEqual(got[0], 413, "the client read no 413: %r" % (got,))
        self.assertEqual(got[1], "end", "the answer ended cleanly, no reset: %r" % (got,))
        self.assertEqual(self.calls, [], "no route ran")


class LateReader(RefusedCase):
    """The 413 reaches a client that reads only after the server has answered.

    Before T444, on Windows, every test here where body bytes reach the server after its answer
    read status 0, the connection reset (seen 2026-12-08: the pause inside, after the answer, far
    over the cap in one write and sent slowly). A body sent in one write was answered cleanly then
    almost always, not always (the one write, just over the cap, many in a row: 1 of 30 one-write
    sends lost its 413 in the builder's runs, 1 of 30 in the review's three runs, 2026-12-08): its write can
    come apart, most of all under load, and the pause inside is that case made certain."""

    def test_the_wiring_tests_body_in_one_write(self):
        body = b'{"x": "' + b"z" * (65 * 1024) + b'"}'                    # test_wiring's `big`
        self.assert_413(self.outcome([body], len(body)))

    def test_the_wiring_tests_body_with_a_pause_inside(self):
        """test_wiring's body, its write cut in two by a pause, as a loaded client thread is."""
        body = b'{"x": "' + b"z" * (65 * 1024) + b'"}'
        self.assert_413(self.outcome([body[:8192], LATE, body[8192:]], len(body)))

    def test_a_body_just_over_the_cap(self):
        body = b"z" * (config.MAX_BODY + 1)
        self.assert_413(self.outcome([body], len(body)))

    def test_a_body_sent_after_the_answer(self):
        body = b"z" * (config.MAX_BODY * 2)                               # the server has answered and closed by then
        self.assert_413(self.outcome([LATE, body], len(body)))

    def test_a_body_far_over_the_cap_in_one_write(self):
        body = b"z" * server.REFUSED_DRAIN_BYTES                          # 16 times the cap
        self.assert_413(self.outcome([body], len(body)))

    def test_a_body_far_over_the_cap_sent_slowly(self):
        body = b"z" * server.REFUSED_DRAIN_BYTES
        piece = 64 * 1024
        sends = []
        for i in range(0, len(body), piece):                             # 16 pieces, 0.02 s apart
            sends += [body[i:i + piece], 0.02]
        self.assert_413(self.outcome(sends, len(body)))

    def test_many_in_a_row(self):
        body = b"z" * (config.MAX_BODY + 4096)
        for i in range(10):
            with self.subTest(i=i):
                self.assert_413(self.outcome([body], len(body)))


class GuardRefusals(RefusedCase):
    """The guard's other refusals made before it reads the body, each to a client whose body
    comes after the answer (`LateReader.test_a_body_sent_after_the_answer`'s case): the 403s and
    the 415 drain it the same way, when there is exactly one `Content-Length` of ASCII digits
    (`Server._unread`). Before the lead's round of T444 each of these read status 0, the
    connection reset. The 403 "wrong host" of `check_basics` cannot be reached by a request (the
    front end refuses a wrong Host first, with its own answer), so it is checked on the function."""

    BODY = b'{"x": "' + b"z" * (32 * 1024) + b'"}'

    def setUp(self):
        super().setUp()
        self.srv.route("POST", "/api/window-change", lambda r: (self.calls.append(r.json) or (200, {})),
                       server.WINDOW_CHANGE)
        self.srv.route("GET", "/api/private", lambda r: (self.calls.append("private") or (200, {})), server.PRIVATE)

    def answer(self, method, path, headers, sends=None):
        """The head with `headers` and BODY's length, BODY after the answer, then a late read:
        (status, error reason, how the read ended)."""
        lines = ["%s %s HTTP/1.0" % (method, path), "Host: 127.0.0.1:%d" % self.port]
        lines += ["%s: %s" % kv for kv in headers] + ["Content-Length: %d" % len(self.BODY)]
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            try:
                s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
                time.sleep(LATE)                                        # the server has answered by now
                s.sendall(self.BODY)
            except RESETS:
                pass
            time.sleep(LATE)
            raw, how = self.read_all(s)
        first = raw.split(b"\r\n", 1)[0].split()
        status = int(first[1]) if len(first) > 1 and first[1].isdigit() else 0
        reason = json.loads(raw.partition(b"\r\n\r\n")[2] or b"{}").get("error") if status else None
        return status, reason, how

    def change(self, *drop, **extra):
        """A changing request's headers, less the names in `drop`, with `extra` (by header name)."""
        hdr = {"Content-Type": "application/json", "Origin": "http://127.0.0.1:%d" % self.port,
               server.TOKEN_HEADER: TOKEN}
        for k in drop:
            hdr.pop(k)
        hdr.update({k.replace("_", "-"): v for k, v in extra.items()})
        return list(hdr.items())

    def check(self, got, status, reason):
        self.assertEqual(got, (status, reason, "end"), "the client read its answer whole")
        self.assertEqual(self.calls, [], "no route ran")

    def test_403_not_from_this_page(self):                  # check_basics, Sec-Fetch-Site
        self.check(self.answer("POST", "/api/change", self.change(Sec_Fetch_Site="cross-site")),
                   403, "not from this page")

    def test_403_wrong_origin_in_the_basics(self):          # check_basics, a foreign Origin
        self.check(self.answer("POST", "/api/change", self.change(Origin="http://evil.example")),
                   403, "wrong origin")

    def test_403_token_missing(self):
        self.check(self.answer("POST", "/api/change", self.change(server.TOKEN_HEADER)),
                   403, "token missing, doubled or wrong")

    def test_403_not_the_dashboard_window(self):
        self.check(self.answer("POST", "/api/window-change", self.change()), 403, "not the dashboard window")

    def test_403_not_same_origin_on_a_private_route(self):  # PRIVATE: Sec-Fetch-Site must be there
        self.check(self.answer("GET", "/api/private", [(server.TOKEN_HEADER, TOKEN)]), 403, "not same-origin")

    def test_403_wrong_origin_in_the_guard(self):           # check_guard: no Origin at all
        self.check(self.answer("POST", "/api/change", self.change("Origin")), 403, "wrong origin")

    def test_403_not_same_origin_in_the_guard(self):        # check_guard: Sec-Fetch-Site none
        self.check(self.answer("POST", "/api/change", self.change(Sec_Fetch_Site="none")), 403, "not same-origin")

    def test_415(self):
        self.check(self.answer("POST", "/api/change", self.change(Content_Type="text/plain")),
                   415, "JSON body required")

    def test_403_wrong_host_on_the_function(self):
        import io
        import http.client
        import types

        def handler(length_lines):
            head = "Host: evil.example\r\n" + "".join("Content-Length: %s\r\n" % v for v in length_lines) + "\r\n"
            return types.SimpleNamespace(headers=http.client.parse_headers(io.BytesIO(head.encode("latin-1"))),
                                         path="/api/change")
        with self.assertRaises(server.Refused) as cm:
            self.srv.check_basics(handler(["40000"]))
        self.assertEqual((cm.exception.status, cm.exception.unread), (403, 40000))

    def test_only_one_valid_length_is_drained(self):
        """`_unread`: the declared length only for exactly one Content-Length of ASCII digits."""
        import io
        import http.client
        import types
        for lines, want in ((["123"], 123), ([" 7 "], 7), (["0"], 0), ([], 0), (["5", "5"], 0), (["+5"], 0),
                            (["²"], 0), (["1e3"], 0), (["1234567890"], 0), (["-1"], 0), ([""], 0)):
            head = "".join("Content-Length: %s\r\n" % v for v in lines) + "\r\n"
            hh = types.SimpleNamespace(headers=http.client.parse_headers(io.BytesIO(head.encode("utf-8"))))
            self.assertEqual(server.Server._unread(hh), want, lines)


class Bounds(RefusedCase):
    """The drain cannot be made to hold the server: it ends at the declared length, at
    REFUSED_DRAIN_BYTES, at REFUSED_DRAIN_SECONDS, or at the request's deadline."""

    def test_the_worker_slots_come_back_within_the_drains_time(self):
        """Every worker slot taken by a refused body that trickles in for ever: the drain gives
        each back after REFUSED_DRAIN_SECONDS, not at the 5 s deadline."""
        stop, conns = threading.Event(), []
        try:
            for _ in range(config.MAX_CONNECTIONS):
                s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
                s.sendall(self.head(10 << 20) + b"z")
                conns.append(s)

            def trickle():                                                # a byte every 0.2 s: no read times out
                while not stop.wait(0.2):
                    for s in conns:
                        try:
                            s.sendall(b"z")
                        except OSError:
                            pass
            t = threading.Thread(target=trickle, daemon=True)
            t.start()
            t0 = time.monotonic()
            self.assertTrue(h.wait_until(lambda: h.raw_request(self.port, b"GET /api/health HTTP/1.0\r\nHost: "
                                                               b"127.0.0.1:%d\r\n\r\n" % self.port)[0] == 200,
                                         8, 0.05), "the slots came back")
            took = time.monotonic() - t0
            self.assertLess(took, server.REFUSED_DRAIN_SECONDS + 1.5, "back within the drain's time, not the deadline")
        finally:
            stop.set()
            for s in conns:
                s.close()

    def slots_back_after(self, send, after=None):
        """Every worker slot taken by a refused client that sends what `send(sock)` sends, then
        stays connected (and, with `after`, does `after(sock)` too): the seconds until a health
        check gets through, counted from the last client's sending."""
        conns = []
        try:
            for _ in range(config.MAX_CONNECTIONS):
                s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
                send(s)
                if after:
                    after(s)
                conns.append(s)
            t0 = time.monotonic()
            health = b"GET /api/health HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n\r\n" % self.port
            self.assertTrue(h.wait_until(lambda: h.raw_request(self.port, health)[0] == 200, 10, 0.05),
                            "the slots came back")
            return time.monotonic() - t0
        finally:
            for s in conns:
                s.close()

    def test_silent_clients_give_their_slots_back_at_the_drains_time(self):
        """Clients silent after the head: each read waits only what is left of the drain's time
        (made 0.5 s here), not the request's 5 s timeout, so the slots are back long before the
        deadline. The bound has a second's room for a loaded PC; a read given the whole timeout
        holds them to the deadline, about 5 s."""
        with mock.patch.object(server, "REFUSED_DRAIN_SECONDS", 0.5):
            took = self.slots_back_after(lambda s: s.sendall(self.head(10 << 20)))
        self.assertLess(took, 0.5 + 1.0, "back at the drain's time, not the read timeout's")

    def test_half_closed_clients_give_their_slots_back_at_once(self):
        """Clients that end their sending after part of the body: the drain stops at their end,
        not at its time (made 4 s here, so the two are far apart)."""
        with mock.patch.object(server, "REFUSED_DRAIN_SECONDS", 4.0):
            took = self.slots_back_after(lambda s: s.sendall(self.head(10 << 20) + b"z" * 1000),
                                         after=lambda s: s.shutdown(socket.SHUT_WR))
        self.assertLess(took, 1.5, "back at the client's end")

    def test_clients_that_sent_their_whole_body_give_their_slots_back_at_once(self):
        """Clients that sent the whole declared body and stay connected: the drain stops at the
        declared length, not at its time (made 4 s here)."""
        body = b"z" * (config.MAX_BODY + 1024)
        with mock.patch.object(server, "REFUSED_DRAIN_SECONDS", 4.0):
            took = self.slots_back_after(lambda s: s.sendall(self.head(len(body)) + body))
        self.assertLess(took, 1.5, "back at the declared length")

    def test_a_body_over_the_drains_bytes_is_cut_there(self):
        """A client that declares the largest length the guard parses (999,999,999 bytes) and
        sends as fast as it can: the server stops reading at REFUSED_DRAIN_BYTES and closes, so
        the client is cut off after that much and what the two sockets' buffers hold, never
        after 64 MiB. Counted in bytes: loopback moves 100 MB in about 0.03 s (seen 2026-12-08),
        so a time would not tell the two bounds apart. The time bound is made 4 s here."""
        with mock.patch.object(server, "REFUSED_DRAIN_SECONDS", 4.0):
            with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
                s.sendall(self.head(999999999))
                piece, sent, cut = b"z" * 65536, 0, False
                while sent < 64 << 20:
                    try:
                        s.sendall(piece)
                    except RESETS:
                        cut = True
                        break
                    sent += len(piece)
        self.assertTrue(cut, "the server took %d bytes and did not close" % sent)
        self.assertLess(sent, server.REFUSED_DRAIN_BYTES + (15 << 20), "cut at the drain's bytes")
        self.assertEqual(self.calls, [])

    def test_a_drain_never_outlasts_the_requests_deadline(self):
        """With the drain's own time bound made long, a body that trickles is still cut at the
        request's deadline, 5 s after the connection came in."""
        with mock.patch.object(server, "REFUSED_DRAIN_SECONDS", 30.0):
            with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
                t0 = time.monotonic()
                s.sendall(self.head(10 << 20))
                cut = None
                while time.monotonic() - t0 < 9:
                    time.sleep(0.2)
                    try:
                        s.sendall(b"z")
                    except RESETS:
                        cut = time.monotonic() - t0
                        break
        self.assertIsNotNone(cut, "the server never closed")
        self.assertLess(cut, config.REQUEST_TIMEOUT + 1.5)

    def test_the_answer_ends_at_once(self):
        """A client that sends only the head (it waits for an answer before its body): it reads
        the 413 and the answer's end at once, not after the drain's time."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            t0 = time.monotonic()
            s.sendall(self.head(10 << 20))
            raw, how = self.read_all(s)
            took = time.monotonic() - t0
        self.assertTrue(raw.startswith(b"HTTP/1.0 413 "), raw[:80])
        self.assertEqual(how, "end")
        self.assertLess(took, server.REFUSED_DRAIN_SECONDS / 2, "the end came with the answer")

    def test_an_accepted_body_is_unchanged(self):
        status, _, _ = h.request(self.port, "POST", "/api/change", {
            "Content-Type": "application/json", "Origin": "http://127.0.0.1:%d" % self.port,
            server.TOKEN_HEADER: TOKEN}, {"x": "z" * 1000})
        self.assertEqual(status, 200)
        self.assertEqual(self.calls, [{"x": "z" * 1000}])


if __name__ == "__main__":
    unittest.main()
