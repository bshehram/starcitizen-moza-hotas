"""Stage 4b-C: the terminal's window key (dashboard/STATE.md, "The terminal", "The window's key";
scdash/windowkey.py, the guard's `window_ok` in scdash/server.py), the style nonce and the vendor
file table for stage D's xterm.js. The brief's tests 1 to 7 and 12 to 15; 8 and 9 (the ticket
through `open` and the opener) are in test_open.py, 10 and 11 (the service's own window, the hold)
in test_window_game.py.

Every request is a raw one from outside, through a socket (test_service_helpers.request), as a
browser or anything else on the PC could send it; the browser's own handling of the cookie is
checked in headless Edge (`InTheBrowser`, skipped without Edge). Every instance is the service in
this process (test_terminal_service.TermCase) with a temporary data folder, a free port and its
private folder under the run's temporary SCDASH_PRIVATE (scdash_testlib); `autostart` is off
wherever no program is needed, and every program a test starts is the stand-in. The key and the
tickets are never printed by a failing assertion (`assertNotIn` on bytes is given its own text).

Which test fails with each rule of the brief taken out (each seen failing, 2026-11-29, in a copy of
dashboard/ with the one change; the runs are in the notes of T027): rule 2 (fail closed)
`GuardAlone`, `KeyOnTheRoutes.test_1` and `test_7`; rule 3 (the key in three places only)
`KeyStaysPut`; rule 6 (the private folder) `NewKey.test_6b`; rule 4 (the ticket handed over once)
and rule 8 (a ticket only for a launch) `test_open.OpenerTicket` and `TicketThroughOpen`; the hold
`test_window_game.Hold` and `HeldWithTheGame`. The fix round after review T083 (each seen failing on
its mutation, 2026-11-29, T027's fix-round notes): a time too large for a float (F1) `Enter.test_2d`,
`NewKey.test_6c`, `WindowKeyAlone`; the service's wiring of the stream's second look (F2)
`NewKey.test_5b`; a key replaced never coming back (F3) `NewKey.test_6d`, `WindowKeyAlone`;
`hmac.compare_digest` `GuardAlone.test_every_hash_is_compared_in_constant_time`."""
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import browser_gate
import scdash_testlib as lib
import test_service_helpers as h
import test_terminal_service as tts
from scdash import config, server, service, windowkey, winutil
from scdash.server import WINDOW_PRIVATE, ByteStream, Server

KEY_RE = re.compile(r"[A-Za-z0-9_-]{43}")
TODAY_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
             "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def change_headers(svc, cookie=None, **extra):
    hd = {"Origin": "http://127.0.0.1:%d" % svc.port, "Sec-Fetch-Site": "same-origin",
          "Content-Type": "application/json", server.TOKEN_HEADER: svc.token, "Cookie": cookie}
    hd.update(extra)
    return {k: v for k, v in hd.items() if v is not None}


def read_headers(svc, cookie=None, **extra):
    hd = {server.TOKEN_HEADER: svc.token, "Sec-Fetch-Site": "same-origin", "Cookie": cookie}
    hd.update(extra)
    return {k: v for k, v in hd.items() if v is not None}


def raw_head(port, lines, body=b""):
    """Send a request made of `lines` (no Host added) and return (status, the raw head)."""
    data = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(data)
        buf = b""
        while b"\r\n\r\n" not in buf:
            b = s.recv(65536)
            if not b:
                break
            buf += b
    head = buf.partition(b"\r\n\r\n")[0]
    return int(head.split()[1]) if head else 0, head


class KeyCase(tts.TermCase):
    """An instance with the terminal on (no program starts unless a test asks), and helpers for the
    ticket and `enter`."""

    def on(self, **kw):
        kw.setdefault("autostart", False)
        return self.start(**kw)

    def ticket_file(self, svc):
        return svc.private.folder() / windowkey.TICKET_FILE

    def window_file(self, svc):
        return svc.private.folder() / windowkey.WINDOW_FILE

    def new_ticket(self, svc):
        return windowkey.write_ticket(svc.private)

    def enter(self, svc, ticket, headers=None, path="/api/terminal/enter", body=None):
        hd = change_headers(svc)
        hd.update(headers or {})
        hd = {k: v for k, v in hd.items() if v is not None}
        st, hdr, out = h.request(svc.port, "POST", path, hd, {"ticket": ticket} if body is None else body)
        try:
            ans = json.loads(out.decode("utf-8")) if out else None
        except ValueError:
            ans = None
        return st, hdr, ans

    def key_cookie(self, svc):
        """A fresh key through a fresh ticket: (the Cookie header's value, the key)."""
        st, hdr, ans = self.enter(svc, self.new_ticket(svc))
        self.assertEqual(st, 200, ans)
        cookie = hdr["set-cookie"].split(";", 1)[0]
        return cookie, cookie.split("=", 1)[1]

    def size(self, svc, cookie, **extra):
        st, _, out = h.request(svc.port, "POST", "/api/terminal/size", change_headers(svc, cookie, **extra),
                               {"cols": 80, "rows": 24})
        return st, out

    def out_status(self, svc, cookie, **extra):
        """GET /api/terminal/out's status; a stream that opened is closed again at once."""
        hd = read_headers(svc, cookie, **extra)
        tok, site = hd.pop(server.TOKEN_HEADER, None), hd.pop("Sec-Fetch-Site", None)
        e = tts.Events(svc.port, token=tok, site=site, extra=tuple("%s: %s" % kv for kv in hd.items()))
        self.streams.append(e)
        self.assertTrue(h.wait_until(lambda: e.status is not None or e.closed, 10), "no answer")
        st = e.status
        e.close()
        return st


# ---------------------------------------------------------------------------- 1, 7: the key on every route

class KeyOnTheRoutes(KeyCase):
    def test_1_every_endpoint_without_the_cookie_is_403_and_with_it_as_before(self):
        svc = self.on()
        self.assertIsNone(svc.server.window_key_sha256, "no window.json: no key at the start")
        for path in tts.ROUTES:
            st, _, out = h.request(svc.port, "POST", path, change_headers(svc), tts.GOOD[path])
            self.assertEqual((st, json.loads(out)), (403, {"error": "not the dashboard window"}), path)
        st, _, out = h.request(svc.port, "GET", "/api/terminal/out", read_headers(svc))
        self.assertEqual((st, json.loads(out)), (403, {"error": "not the dashboard window"}))
        self.assertEqual(self.report_lines(), [], "a refused request started something")
        cookie, _ = self.key_cookie(svc)
        st, out = self.size(svc, cookie)
        self.assertEqual((st, json.loads(out)), (200, {"ok": True}))
        st, _, out = h.request(svc.port, "POST", "/api/terminal/in", change_headers(svc, cookie), tts.GOOD["/api/terminal/in"])
        self.assertEqual((st, json.loads(out)), (503, {"error": "not running"}), "as in stage B")
        st, _, out = h.request(svc.port, "POST", "/api/terminal/stop", change_headers(svc, cookie), {})
        self.assertEqual((st, json.loads(out)), (200, {"ok": True}))
        e = tts.Events(svc.port, token=svc.token, extra=("Cookie: %s" % cookie,))
        self.streams.append(e)
        self.assertTrue(e.wait(lambda: e.last_status() is not None), e.kinds())
        self.assertEqual(e.status, 200)
        self.assertEqual(e.kinds()[:3], ["status", "reset", "live"])
        # The stage B guard still runs in front of the key: the key alone is not enough.
        st, _, _ = h.request(svc.port, "POST", "/api/terminal/size", change_headers(svc, cookie, **{
            server.TOKEN_HEADER: None}), {"cols": 80, "rows": 24})
        self.assertEqual(st, 403)
        st, _, _ = h.request(svc.port, "GET", "/api/terminal/out", read_headers(svc, cookie, **{"Sec-Fetch-Site": "cross-site"}))
        self.assertEqual(st, 403)

    @unittest.skipUnless(tts.ON_WINDOWS, "the pseudo-console is Windows only")
    def test_1b_with_the_cookie_the_program_runs_as_in_stage_b(self):
        svc = self.on(autostart=True)
        e = self.running(svc)                       # TermCase gets the key the way a window does
        self.type(svc, "a", 1)
        self.assertTrue(e.wait(lambda: "a" in tts.keys_in(e.text()), 10))

    def test_7_the_cookie_twice_or_anywhere_else_is_403(self):
        svc = self.on()
        cookie, key = self.key_cookie(svc)
        name = windowkey.cookie_name(svc.port)
        self.assertEqual(self.size(svc, cookie)[0], 200)
        self.assertEqual(self.size(svc, "a=1; %s; b=2" % cookie)[0], 200, "beside other cookies")
        refused = {
            "twice in one header": {"Cookie": "%s; %s" % (cookie, cookie)},
            "twice, the second wrong": {"Cookie": "%s; %s=x" % (cookie, name)},
            "and a pair with no value": {"Cookie": "%s; %s" % (cookie, name)},
            "under another port's name": {"Cookie": "%s=%s" % (windowkey.cookie_name(svc.port + 1), key)},
            "under another case": {"Cookie": "%s=%s" % (name.upper(), key)},
            "under a name with no port": {"Cookie": "scdash_term_=%s" % key},
            "under a longer name": {"Cookie": "%sx=%s" % (name, key)},
            "as a header of another name": {"X-Cookie": cookie},
            "as Cookie2": {"Cookie2": cookie},
            "quoted": {"Cookie": '%s="%s"' % (name, key)},
            "the key's hash": {"Cookie": "%s=%s" % (name, sha(key))},
        }
        for why, extra in refused.items():
            st, _, _ = h.request(svc.port, "POST", "/api/terminal/size", change_headers(svc, None, **extra),
                                 {"cols": 80, "rows": 24})
            self.assertEqual(st, 403, why)
            self.assertEqual(self.out_status(svc, None, **extra), 403, "out: " + why)
        # Two Cookie headers, each with the key once.
        lines = ["POST /api/terminal/size HTTP/1.0", "Host: 127.0.0.1:%d" % svc.port] + [
            "%s: %s" % kv for kv in change_headers(svc).items()] + ["Cookie: %s" % cookie, "Cookie: %s" % cookie,
                                                                     "Content-Length: 24"]
        self.assertEqual(raw_head(svc.port, lines, b'{"cols": 80, "rows": 24}')[0], 403, "two Cookie headers")
        # In the address and in the body.
        st, _, _ = h.request(svc.port, "POST", "/api/terminal/size?%s=%s" % (name, key), change_headers(svc),
                             {"cols": 80, "rows": 24})
        self.assertEqual(st, 403, "in the address")
        st, _, _ = h.request(svc.port, "GET", "/api/terminal/out?%s=%s&cookie=%s" % (name, key, cookie), read_headers(svc))
        self.assertEqual(st, 403, "out: in the address")
        st, _, _ = h.request(svc.port, "POST", "/api/terminal/size", change_headers(svc),
                             {"cols": 80, "rows": 24, name: key, "cookie": cookie})
        self.assertEqual(st, 403, "in the body (the guard refuses before the body is read)")
        self.assertEqual(self.size(svc, cookie)[0], 200, "and the key still works")


# ---------------------------------------------------------------------------- 2, 3, 4: enter

class Enter(KeyCase):
    def test_2_a_good_ticket_gives_the_cookie_once(self):
        svc = self.on()
        ticket = self.new_ticket(svc)
        self.assertNotIn(ticket.encode(), self.ticket_file(svc).read_bytes(), "ticket.json holds the hash only")
        st, hdr, ans = self.enter(svc, ticket)
        self.assertEqual((st, ans), (200, {"ok": True}))
        name, _, rest = hdr["set-cookie"].partition("=")
        key = rest.split(";", 1)[0]
        self.assertEqual(name, "scdash_term_%d" % svc.port)
        self.assertTrue(KEY_RE.fullmatch(key), "a key of 32 random bytes")
        self.assertEqual(hdr["set-cookie"], "%s=%s; Path=/api/terminal; HttpOnly; SameSite=Strict" % (name, key),
                         "exactly these attributes: no Max-Age, Expires, Domain or Secure")
        self.assertFalse(self.ticket_file(svc).exists(), "the ticket was used up")
        rec = json.loads(self.window_file(svc).read_text(encoding="utf-8"))
        self.assertEqual(set(rec), {"key_sha256", "issued"})
        self.assertEqual(rec["key_sha256"], sha(key))
        self.assertLess(abs(rec["issued"] - time.time()), 30)
        self.assertEqual(svc.server.window_key_sha256, sha(key))
        # One Set-Cookie header, on this answer alone.
        lines = ["POST /api/terminal/enter HTTP/1.0", "Host: 127.0.0.1:%d" % svc.port] + [
            "%s: %s" % kv for kv in change_headers(svc).items()]
        body = json.dumps({"ticket": self.new_ticket(svc)}).encode()
        st, head = raw_head(svc.port, lines + ["Content-Length: %d" % len(body)], body)
        self.assertEqual((st, head.lower().count(b"\r\nset-cookie:")), (200, 1))
        for path in ("/", "/api/status", "/api/health"):
            self.assertNotIn("set-cookie", h.request(svc.port, "GET", path)[1], path)
        st, hdr, ans = self.enter(svc, ticket)
        self.assertEqual((st, ans), (403, {"error": "ticket not valid"}), "the same ticket again")
        self.assertNotIn("set-cookie", hdr)
        self.assertEqual(self.enter(svc, windowkey.new_secret())[0], 403, "a wrong one")

    def test_2b_old_future_and_boundary_tickets(self):
        svc = self.on()

        def plant(made):
            t = windowkey.new_secret()
            svc.private.write(windowkey.TICKET_FILE, json.dumps({"sha256": sha(t), "made": made}))
            return t
        self.assertEqual(self.enter(svc, plant(time.time() - 125))[0], 403, "older than 120 s")
        self.assertFalse(self.ticket_file(svc).exists(), "an old ticket that matched is used up too")
        self.assertEqual(self.enter(svc, plant(time.time() + 30))[0], 403, "dated in the future")
        self.assertEqual(self.enter(svc, plant(time.time() - 110))[0], 200, "110 s old is still good")

    def test_2c_five_wrong_in_a_row_drop_both_tickets(self):
        svc = self.on()
        good = self.new_ticket(svc)
        mem = svc.window_key.make_ticket()
        for i in range(4):
            self.assertEqual(self.enter(svc, windowkey.new_secret())[0], 403)
        self.assertEqual(self.enter(svc, good)[0], 200, "four wrong ones drop nothing, and a good one counts again from 0")
        good = self.new_ticket(svc)
        for i in range(4):
            self.assertEqual(self.enter(svc, windowkey.new_secret())[0], 403)
        self.assertTrue(self.ticket_file(svc).exists())
        self.assertEqual(self.enter(svc, "not a ticket at all")[0], 403, "a fifth wrong one, of any shape")
        self.assertFalse(self.ticket_file(svc).exists(), "ticket.json dropped")
        self.assertEqual(self.enter(svc, good)[0], 403, "open's ticket no longer counts")
        self.assertEqual(self.enter(svc, mem)[0], 403, "nor the service's own")
        self.assertIn("tickets in a row were not valid", (self.inst.data / "service.log").read_text(encoding="utf-8"))

    def test_2d_a_ticket_file_that_is_a_link_too_large_not_json_or_missing(self):
        from test_service import make_junction
        svc = self.on()
        folder = svc.private.folder(make=True)
        t = windowkey.new_secret()
        right = {"sha256": sha(t), "made": time.time()}
        cases = {
            "too large": json.dumps(dict(right, pad="a" * 5000)).encode(),
            "not JSON": b"\xff\xfe{not json",
            "nested too deep": b"[" * 4000,
            "not an object": json.dumps([right]).encode(),
            "no time": json.dumps({"sha256": sha(t)}).encode(),
            "a time that is true": json.dumps({"sha256": sha(t), "made": True}).encode(),
            "a hash in capitals": json.dumps(dict(right, sha256=sha(t).upper())).encode(),
            # Review T083, F1: a whole number too large for a float (OverflowError) was a 500.
            "a time too large for a float": json.dumps({"sha256": sha(t), "made": 10 ** 400}).encode(),
        }
        for why, data in cases.items():
            (folder / windowkey.TICKET_FILE).write_bytes(data)
            st, _, ans = self.enter(svc, t)
            self.assertEqual((st, ans), (403, {"error": "ticket not valid"}), why)
            self.assertEqual(h.request(svc.port, "GET", "/api/health")[0], 200, "the service runs on: " + why)
            self.enter(svc, self.new_ticket(svc))      # a good one between, so the five in a row never come
        (folder / windowkey.TICKET_FILE).unlink(missing_ok=True)
        self.assertEqual(self.enter(svc, t)[0], 403, "missing")
        target = Path(tempfile.mkdtemp(prefix="scdash-test-ticket-target-"))
        self.addCleanup(h.remove_tree, target)
        (target / "x").write_text(json.dumps(right), encoding="utf-8")
        if make_junction(folder / windowkey.TICKET_FILE, target):
            try:
                self.assertEqual(self.enter(svc, t)[0], 403, "a junction in its place")
                self.assertEqual(h.request(svc.port, "GET", "/api/health")[0], 200)
            finally:
                os.rmdir(folder / windowkey.TICKET_FILE)       # the junction itself
            self.assertTrue((target / "x").exists(), "nothing was removed through it")
        self.assertEqual(self.enter(svc, self.new_ticket(svc))[0], 200, "a good one after all of them")

    def test_3_enter_is_a_change_with_the_token_and_the_origin(self):
        svc = self.on()
        t = self.new_ticket(svc)
        for why, extra in {"no token": {server.TOKEN_HEADER: None}, "a wrong token": {server.TOKEN_HEADER: "x" * 43},
                           "a foreign origin": {"Origin": "http://evil.example"}, "no origin": {"Origin": None},
                           "cross-site": {"Sec-Fetch-Site": "cross-site"}, "same-site": {"Sec-Fetch-Site": "same-site"}}.items():
            self.assertEqual(self.enter(svc, t, extra)[0], 403, why)
        self.assertEqual(self.enter(svc, t, {"Content-Type": "text/plain"})[0], 415, "a form's or a text's type")
        st, _, _ = h.request(svc.port, "GET", "/api/terminal/enter?ticket=%s" % t, read_headers(svc))
        self.assertEqual(st, 405, "not a read")
        st, _, _ = h.request(svc.port, "GET", "/api/terminal/enter#t=%s" % t, read_headers(svc))
        self.assertEqual(st, 405)
        st, _, ans = self.enter(svc, None, path="/api/terminal/enter?ticket=%s&t=%s" % (t, t), body={})
        self.assertEqual(st, 400, "a ticket in the address is never read: the body has none")
        st, _, ans = self.enter(svc, None, path="/api/terminal/enter?ticket=%s" % t, body={"ticket": "x" * 43})
        self.assertEqual(st, 403, "nor beside a wrong one in the body")
        self.assertEqual(self.enter(svc, None, body={"ticket": t, "key": "x"})[0], 400, "the body exactly")
        self.assertEqual(self.enter(svc, None, body={"ticket": 12345})[0], 403, "a ticket that is not text")
        self.assertTrue(self.ticket_file(svc).exists(), "none of these used it up")
        self.assertEqual(self.enter(svc, t)[0], 200)

    def test_4_twenty_posts_of_one_ticket_at_once_one_wins(self):
        svc = self.on()
        real_remove = svc.private.remove

        def slow_remove(name):          # without the lock every post would read the file before one removes it
            time.sleep(0.3)
            real_remove(name)
        for kind in ("open's", "the service's own"):
            t = self.new_ticket(svc) if kind == "open's" else svc.window_key.make_ticket()
            gate = threading.Barrier(20)
            results = []

            def post():
                gate.wait(10)
                results.append(self.enter(svc, t)[0])
            with mock.patch.object(svc.private, "remove", side_effect=slow_remove):
                threads = [threading.Thread(target=post) for _ in range(20)]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join(60)
            self.assertEqual(results.count(200), 1, (kind, results))
            self.assertEqual(len(results), 20)
            self.assertTrue(set(results) <= {200, 403, 503}, results)     # 503: over the server's 16 workers
            self.assertGreaterEqual(results.count(403), 3, results)
            self.enter(svc, self.new_ticket(svc))          # the five in a row start again from 0


# ---------------------------------------------------------------------------- 5, 6: a new key, a restart

class NewKey(KeyCase):
    def test_5_a_second_window_takes_the_key_and_ends_the_first_ones_stream(self):
        svc = self.on()
        first, _ = self.key_cookie(svc)
        e = tts.Events(svc.port, token=svc.token, extra=("Cookie: %s" % first,))
        self.streams.append(e)
        self.assertTrue(e.wait(lambda: e.last_status() is not None), e.kinds())
        self.assertTrue(h.wait_until(lambda: svc.terminal.info()["reader"], 5))
        second, _ = self.key_cookie(svc)
        t0 = time.monotonic()
        self.assertTrue(h.wait_until(lambda: e.closed, 2.0), "the first window's stream did not end")
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertNotIn("taken", e.kinds(), "ended, not taken over")
        self.assertTrue(h.wait_until(lambda: not svc.terminal.info()["reader"], 5), "the terminal was told it went")
        self.assertEqual(self.size(svc, first)[0], 403, "the first key no longer works")
        self.assertEqual(self.out_status(svc, first), 403)
        self.assertEqual(self.size(svc, second)[0], 200)
        e2 = tts.Events(svc.port, token=svc.token, extra=("Cookie: %s" % second,))
        self.streams.append(e2)
        self.assertTrue(e2.wait(lambda: e2.last_status() is not None), e2.kinds())

    def test_5b_the_service_wires_the_streams_second_look_to_the_guard(self):
        """Review T083, F2 (its mutation M07): a stream request let in with the old key just before
        an `enter`, which attaches just after that `enter` ended the readers, never reads. Without
        `terminal_stream.admit = server.window_ok` it read on with the replaced key."""
        svc = self.on()
        self.assertEqual(svc.terminal_stream.admit, svc.server.window_ok)
        first, _ = self.key_cookie(svc)
        stream = svc.terminal_stream
        real_join = stream._join
        entered = []

        def join():                     # between the guard (old key: let in) and the attach
            if not entered:
                entered.append(svc.window_key.enter(svc.window_key.make_ticket())[0])
            real_join()
        with mock.patch.object(stream, "_join", side_effect=join):
            e = tts.Events(svc.port, token=svc.token, extra=("Cookie: %s" % first,))
            self.streams.append(e)
            self.assertTrue(h.wait_until(lambda: e.closed, 5), "a request let in with the replaced key reads on")
        self.assertEqual(entered, [200], "a window entered in that moment")
        self.assertEqual(e.status, 200, "(the head was sent before the second look)")
        self.assertNotIn("status", e.kinds())
        self.assertFalse(svc.terminal.info()["reader"])
        self.assertEqual(self.out_status(svc, first), 403, "and the old key is refused from then on")

    def test_6_a_restart_on_the_same_private_folder_keeps_the_key(self):
        svc = self.on()
        cookie, key = self.key_cookie(svc)
        record = self.window_file(svc).read_text(encoding="utf-8")
        svc.request_stop()
        self.threads[-1].join(30)
        # A new port (a port just let go may not be bound again at once): the cookie's name follows
        # the port; the key behind it is window.json's.
        self.inst.port = h.free_port()
        svc2 = self.on()
        name = windowkey.cookie_name(svc2.port)
        self.assertEqual(svc2.server.window_key_sha256, sha(key))
        self.assertEqual(self.size(svc2, "%s=%s" % (name, key))[0], 200, "the key works after the restart")
        self.assertEqual(self.size(svc2, cookie)[0], 403, "under the old port's name it does not")
        for why, value in (("window.json's text", record.strip()), ("its hash", sha(key)),
                           ("its hash's hash", sha(sha(key)))):
            self.assertEqual(self.size(svc2, "%s=%s" % (name, value.replace(";", "")))[0], 403, why)

    def test_6b_only_the_private_folder_counts_never_data(self):
        svc = self.on()
        cookie, key = self.key_cookie(svc)
        self.assertTrue(self.window_file(svc).is_file())
        self.assertFalse((self.inst.data / windowkey.WINDOW_FILE).exists())
        planted = windowkey.new_secret()
        (self.inst.data / windowkey.WINDOW_FILE).write_text(json.dumps({"key_sha256": sha(planted), "issued": time.time()}),
                                                             encoding="utf-8")
        ticket = windowkey.new_secret()
        (self.inst.data / windowkey.TICKET_FILE).write_text(json.dumps({"sha256": sha(ticket), "made": time.time()}),
                                                             encoding="utf-8")
        self.assertEqual(self.enter(svc, ticket)[0], 403, "a ticket.json in data/ is nobody's")
        svc.request_stop()
        self.threads[-1].join(30)
        self.inst.port = h.free_port()
        svc2 = self.on()
        name = windowkey.cookie_name(svc2.port)
        self.assertEqual(self.size(svc2, "%s=%s" % (name, planted))[0], 403, "a window.json in data/ is nobody's key")
        self.assertEqual(self.size(svc2, "%s=%s" % (name, key))[0], 200)

    def test_6c_a_window_json_that_cannot_be_used_is_no_key(self):
        svc = self.on()
        cookie, key = self.key_cookie(svc)
        svc.request_stop()
        self.threads[-1].join(30)
        for why, data in (("not JSON", b"\x00garbage"), ("nested too deep", b"[" * 4000),
                          ("an upper-case hash", json.dumps({"key_sha256": sha(key).upper(), "issued": 1}).encode()),
                          ("too large", json.dumps({"key_sha256": sha(key), "issued": 1, "pad": "a" * 5000}).encode()),
                          # Review T083, F1: the service did not start (OverflowError out of attach).
                          ("a time too large for a float",
                           json.dumps({"key_sha256": sha(key), "issued": 10 ** 400}).encode())):
            (svc.private.folder() / windowkey.WINDOW_FILE).write_bytes(data)
            self.inst.port = h.free_port()
            s2 = self.on()
            self.assertIsNone(s2.server.window_key_sha256, why)
            self.assertEqual(self.size(s2, "%s=%s" % (windowkey.cookie_name(s2.port), key))[0], 403, why)
            self.assertEqual(self.enter(s2, self.new_ticket(s2))[0], 200, "a window can enter again: " + why)
            s2.request_stop()
            self.threads[-1].join(30)
        self.assertIn("window.json could not be read", (self.inst.data / "service.log").read_text(encoding="utf-8"))

    def test_6d_a_window_json_that_cannot_be_written_never_brings_the_replaced_key_back(self):
        """Review T083, F3 (the lead's decision, fail closed), through the service: window.json that
        can be neither written nor removed refuses the `enter` (503) and the old key stays; one that
        cannot be written but can be removed gives the key, and after a restart no key is good."""
        svc = self.on()
        old, old_key = self.key_cookie(svc)
        record = self.window_file(svc).read_bytes()
        real_write, real_remove = svc.private.write, svc.private.remove

        def held(real):
            def call(name, *a):
                if name == windowkey.WINDOW_FILE:
                    raise PermissionError(13, "held")
                return real(name, *a)
            return call
        with mock.patch.object(svc.private, "write", side_effect=held(real_write)), \
                mock.patch.object(svc.private, "remove", side_effect=held(real_remove)):
            t = self.new_ticket(svc)
            st, hdr, ans = self.enter(svc, t)
            self.assertEqual((st, ans), (503, {"error": "the window's key could not be kept"}))
            self.assertNotIn("set-cookie", hdr)
            self.assertEqual(self.size(svc, old)[0], 200, "the old key stays")
            self.assertEqual(self.window_file(svc).read_bytes(), record)
            self.assertEqual(self.enter(svc, t)[0], 403, "the ticket was used up")
        with mock.patch.object(svc.private, "write", side_effect=held(real_write)):
            new, new_key = self.key_cookie(svc)
            self.assertFalse(self.window_file(svc).exists(), "the old window.json removed")
            self.assertEqual(self.size(svc, old)[0], 403)
            self.assertEqual(self.size(svc, new)[0], 200, "the new key, until the service stops")
        svc.request_stop()
        self.threads[-1].join(30)
        self.inst.port = h.free_port()
        s2 = self.on()
        self.assertIsNone(s2.server.window_key_sha256, "after a restart no key, not the replaced one")
        name = windowkey.cookie_name(s2.port)
        for why, key in (("the replaced key", old_key), ("the key of the window that entered last", new_key)):
            self.assertEqual(self.size(s2, "%s=%s" % (name, key))[0], 403, why)
        log = (self.inst.data / "service.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("could be neither written (PermissionError) nor removed (PermissionError)"), 1)
        self.assertEqual(log.count("could not be written (PermissionError): it was removed"), 1)


# ---------------------------------------------------------------------------- rule 3: three places only

class KeyStaysPut(KeyCase):
    @unittest.skipUnless(tts.ON_WINDOWS, "the pseudo-console is Windows only")
    def test_the_key_and_the_ticket_are_in_no_file_log_status_or_stream(self):
        svc = self.on()
        for hd in svc.log.handlers:
            hd.setLevel(10)                                  # DEBUG: nothing may be logged even there
        ticket = self.new_ticket(svc)
        st, hdr, ans = self.enter(svc, ticket)
        self.assertEqual((st, ans), (200, {"ok": True}))
        cookie = hdr["set-cookie"].split(";", 1)[0]
        key = cookie.split("=", 1)[1]
        e = tts.Events(svc.port, token=svc.token, extra=("Cookie: %s" % cookie,))
        self.streams.append(e)
        self.assertTrue(e.wait(lambda: e.last_status() is not None))
        self.assertEqual(self.size(svc, cookie)[0], 200)
        self.assertEqual(h.request(svc.port, "POST", "/api/terminal/start", change_headers(svc, cookie), {"resume": False})[0], 200)
        self.assertTrue(e.wait(lambda: b"READY" in e.output(), 15), e.kinds())
        status_body = h.request(svc.port, "GET", "/api/status")[2]
        state_body = h.request(svc.port, "GET", "/api/state")[2]
        page = h.request(svc.port, "GET", "/")[2]
        h.request(svc.port, "POST", "/api/terminal/stop", change_headers(svc, cookie), {})
        e.close()
        svc.request_stop()
        self.threads[-1].join(30)
        secrets_ = {"key": key, "ticket": ticket}
        blobs = {"/api/status": status_body, "/api/state": state_body, "the page": page,
                 "status()": json.dumps(svc.status()).encode(), "the stream": json.dumps(e.events).encode() + e.output(),
                 "the key's keeper": repr(vars(svc.window_key)).encode(), "the server": repr(vars(svc.server)).encode()}
        seen = 0
        for folder in (self.inst.dir, svc.private.folder()):
            for path in Path(folder).rglob("*"):
                if path.is_file():
                    seen += 1
                    blobs[str(path.relative_to(folder))] = path.read_bytes()
        self.assertGreater(seen, 4)
        for where, blob in blobs.items():
            for what, text in secrets_.items():
                for enc in ("utf-8", "utf-16-le"):
                    if text.encode(enc) in blob:
                        self.fail("the %s is in %s" % (what, where))
        self.assertEqual(json.loads(self.window_file(svc).read_text(encoding="utf-8"))["key_sha256"], sha(key))
        self.assertEqual(svc.server.window_key_sha256, sha(key), "at rest the service has the hash only")


# ---------------------------------------------------------------------------- the guard and the stream alone

def handler(raw_headers):
    """What `window_ok` reads of a request: its headers, parsed as the server parses them."""
    return types.SimpleNamespace(headers=http.client.parse_headers(io.BytesIO(raw_headers)))


class GuardAlone(unittest.TestCase):
    """`Server.window_ok`, with no request sent: rule 2 (fail closed) case by case."""

    def setUp(self):
        self.srv = Server(4242, "tok")
        self.key = windowkey.new_secret()
        self.ok = b"Cookie: scdash_term_4242=%s\r\n\r\n" % self.key.encode()

    def test_the_right_cookie_with_the_right_hash(self):
        self.srv.window_key_sha256 = sha(self.key)
        self.assertTrue(self.srv.window_ok(handler(self.ok)))
        self.assertTrue(self.srv.window_ok(handler(b"Cookie: a=1;scdash_term_4242=%s ; b=2\r\n\r\n" % self.key.encode())))

    def test_fails_closed(self):
        for given in (None, "", b"", 0, sha(self.key).encode(), sha(self.key) + "x", sha(self.key)[:-1]):
            self.srv.window_key_sha256 = given
            self.assertFalse(self.srv.window_ok(handler(self.ok)), repr(given))
        self.srv.window_key_sha256 = sha("")
        self.assertFalse(self.srv.window_ok(handler(b"Cookie: x=1\r\n\r\n")), "no cookie of the name")
        self.assertTrue(self.srv.window_ok(handler(b"Cookie: scdash_term_4242=\r\n\r\n")),
                        "(only the hash decides: an empty value is a value)")
        self.srv.window_key_sha256 = sha(self.key)
        for raw in (b"\r\n", b"Cookie: scdash_term_4242=%s; scdash_term_4242=%s\r\n\r\n" % ((self.key.encode(),) * 2),
                    b"Cookie: scdash_term_4242=%s\r\nCookie: scdash_term_4242=%s\r\n\r\n" % ((self.key.encode(),) * 2),
                    b"Cookie: scdash_term_4242\r\nCookie: scdash_term_4242=%s\r\n\r\n" % self.key.encode(),
                    b"Cookie: scdash_term_4243=%s\r\n\r\n" % self.key.encode(),
                    b"Cookie: scdash_term_4242=%s\xe9\r\n\r\n" % self.key.encode()):
            self.assertFalse(self.srv.window_ok(handler(raw)), raw)

    def test_a_fault_while_checking_is_a_refusal(self):
        self.srv.window_key_sha256 = sha(self.key)

        class Broken:
            def get_all(self, name):
                raise RuntimeError("a header that cannot be read")
        self.assertFalse(self.srv.window_ok(types.SimpleNamespace(headers=Broken())))
        with mock.patch.object(server.hashlib, "sha256", side_effect=ValueError("no hash")):
            self.assertFalse(self.srv.window_ok(handler(self.ok)))
        self.srv.window_key_sha256 = "é" * 64                    # not a hex text: the compare cannot run
        self.assertFalse(self.srv.window_ok(handler(self.ok)))

    def test_the_guards(self):
        self.assertTrue(server.WINDOW_PRIVATE.window and server.WINDOW_CHANGE.window)
        for g in (server.READ, server.CHANGE, server.PRIVATE):
            self.assertFalse(g.window, g)
        for a, b in ((server.WINDOW_PRIVATE, server.PRIVATE), (server.WINDOW_CHANGE, server.CHANGE)):
            self.assertEqual({k: v for k, v in vars(a).items() if k not in ("name", "window")},
                             {k: v for k, v in vars(b).items() if k not in ("name", "window")}, a)

    def test_every_hash_is_compared_in_constant_time(self):
        """Review T083 (its mutation M08): `==` in place of `hmac.compare_digest` gives the same
        answers, so only the code can show it. Each function that compares the key's or a ticket's
        hash calls hmac.compare_digest, and compares none of the names that hold a hash with == or
        !=."""
        import ast
        import inspect
        import textwrap
        hashes = {"got", "want", "digest", "rec", "_mem", "window_key_sha256"}
        for fn in (Server.window_ok, windowkey.remove_ticket, windowkey.WindowKey._take,
                   windowkey.WindowKey.drop_ticket):
            tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
            calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                     and n.func.attr == "compare_digest" and isinstance(n.func.value, ast.Name)
                     and n.func.value.id == "hmac"]
            self.assertTrue(calls, "%s calls no hmac.compare_digest" % fn.__qualname__)
            for node in ast.walk(tree):
                if isinstance(node, ast.Compare) and any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
                    named = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | \
                            {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
                    self.assertFalse(named & hashes, "%s compares a hash with == (line %d of the function)"
                                     % (fn.__qualname__, node.lineno))


class RaceStream(ByteStream):
    """A stream whose reader, between the guard and its attach, sees the key replaced (as an
    `enter` in that moment would)."""
    swap = None

    def _join(self):
        if self.swap is not None:
            self.swap()
        super()._join()


class StreamKey(unittest.TestCase):
    """The terminal's stream on a Server of its own: the second look at the key, end_readers()."""

    def setUp(self):
        self.token = "t" * 43
        self.srv = Server(h.free_port(), self.token, poll_interval=0.05)
        self.attached, self.idle = [], []
        self.stream = RaceStream(keepalive=5.0, on_attach=lambda: self.attached.append(1),
                                 on_idle=lambda: self.idle.append(1))
        self.stream.set_status({"state": "idle"})
        self.srv.stream("/out", self.stream, WINDOW_PRIVATE)
        self.srv.start()
        self.stream.admit = self.srv.window_ok
        self.key = windowkey.new_secret()
        self.srv.window_key_sha256 = sha(self.key)
        self.readers = []

    def tearDown(self):
        for e in self.readers:
            e.close()
        self.srv.stop()

    def reader(self, key=None):
        e = tts.Events(self.srv.port, "/out", token=self.token,
                       extra=("Cookie: scdash_term_%d=%s" % (self.srv.port, key or self.key),))
        self.readers.append(e)
        return e

    def test_a_key_replaced_between_the_guard_and_the_attach_never_reads(self):
        other = windowkey.new_secret()
        self.stream.swap = lambda: setattr(self.srv, "window_key_sha256", sha(other))
        e = self.reader()
        self.assertTrue(h.wait_until(lambda: e.closed, 5), "the request was let read")
        self.assertEqual(e.status, 200, "(the head was sent before the second look)")
        self.assertNotIn("status", e.kinds())
        self.assertEqual((self.attached, self.idle), ([], []))
        self.stream.swap = None
        e2 = self.reader(other)
        self.assertTrue(e2.wait(lambda: e2.last_status() is not None))
        self.assertEqual(self.attached, [1])

    def test_an_admit_that_raises_is_a_no(self):
        def boom(handler):
            raise RuntimeError("cannot tell")
        self.stream.admit = boom
        e = self.reader()
        self.assertTrue(h.wait_until(lambda: e.closed, 5))
        self.assertNotIn("status", e.kinds())
        self.assertEqual(self.attached, [])

    def test_end_readers_ends_every_reader_now_and_tells_its_going(self):
        e = self.reader()
        self.assertTrue(e.wait(lambda: e.last_status() is not None))
        self.assertTrue(h.wait_until(lambda: self.stream.attached, 5))
        t0 = time.monotonic()
        self.stream.end_readers()
        self.assertTrue(h.wait_until(lambda: e.closed, 2.0))
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertEqual(e.kinds(), ["status", "reset", "live"], "no last event")
        self.assertTrue(h.wait_until(lambda: self.idle == [1], 5), self.idle)
        self.assertFalse(self.stream.attached)
        e2 = self.reader()
        self.assertTrue(e2.wait(lambda: e2.last_status() is not None), "the stream goes on")
        self.stream.feed(b"after")
        self.assertTrue(e2.wait(lambda: b"after" in e2.output()))


# ---------------------------------------------------------------------------- the keeper alone (no server)

class FakeFiles:
    def __init__(self):
        self.files = {}
        self.remove_fails = self.write_fails = False

    def read(self, name, limit):
        data = self.files.get(name)
        return None if data is None or len(data) > limit else data

    def write(self, name, data):
        if self.write_fails:
            raise PermissionError("held")
        self.files[name] = data.encode() if isinstance(data, str) else bytes(data)

    def remove(self, name):
        if self.remove_fails:
            raise PermissionError("held")
        self.files.pop(name, None)


class FakeLog:
    def __init__(self):
        self.lines = []

    def warning(self, fmt, *a):
        self.lines.append(fmt % a)


class WindowKeyAlone(unittest.TestCase):
    def setUp(self):
        self.now = [1_800_000_000.0]
        self.files, self.log = FakeFiles(), FakeLog()
        self.srv = types.SimpleNamespace(port=4242, window_key_sha256="stale")
        self.stream = mock.Mock()
        self.wk = windowkey.WindowKey(self.files, self.log, wall=lambda: self.now[0])
        self.wk.attach(self.srv, self.stream)

    def test_attach_reads_window_json_or_has_no_key(self):
        self.assertIsNone(self.srv.window_key_sha256, "missing: no key, nothing said")
        self.assertEqual(self.log.lines, [])
        self.files.files["window.json"] = json.dumps({"key_sha256": sha("k"), "issued": 1}).encode()
        self.wk.attach(self.srv, self.stream)
        self.assertEqual(self.srv.window_key_sha256, sha("k"))
        for data in (b"{", b"[" * 4000, b"\xff", b"[]", json.dumps({"key_sha256": "x", "issued": 1}).encode()):
            self.files.files["window.json"] = data
            self.srv.window_key_sha256 = "stale"
            self.wk.attach(self.srv, self.stream)
            self.assertIsNone(self.srv.window_key_sha256, data[:20])
        self.assertEqual(len(self.log.lines), 5)

    def test_the_services_own_ticket_good_once_then_not_and_not_after_120_s(self):
        t = self.wk.make_ticket()
        self.assertTrue(KEY_RE.fullmatch(t))
        self.assertNotIn(t, repr(vars(self.wk)), "the ticket's hash only, in memory")
        st, (body, ctype, extra) = self.wk.enter(t)
        self.assertEqual((st, body), (200, b'{"ok":true}'))
        (name, value), = extra
        key = value.split(";", 1)[0].split("=", 1)[1]
        self.assertEqual((name, value), ("Set-Cookie", "scdash_term_4242=%s; Path=/api/terminal; HttpOnly; SameSite=Strict" % key))
        self.assertEqual(self.srv.window_key_sha256, sha(key))
        self.assertEqual(json.loads(self.files.files["window.json"]), {"key_sha256": sha(key), "issued": self.now[0]})
        self.assertEqual(self.stream.end_readers.call_count, 1, "a reader on the old key is dropped")
        self.assertEqual(self.wk.enter(t), (403, {"error": "ticket not valid"}), "used up")
        t = self.wk.make_ticket()
        self.now[0] += 120.0
        self.assertEqual(self.wk.enter(t)[0], 200, "120 s is still good")
        t = self.wk.make_ticket()
        self.now[0] += 120.001
        self.assertEqual(self.wk.enter(t)[0], 403, "past 120 s")
        t = self.wk.make_ticket()
        self.now[0] -= 1
        self.assertEqual(self.wk.enter(t)[0], 403, "made in the future (the clock went back)")
        a, b = self.wk.make_ticket(), self.wk.make_ticket()
        self.assertEqual(self.wk.enter(a)[0], 403, "one ticket in memory: a newer one replaces it")
        self.assertEqual(self.wk.enter(b)[0], 200)

    def test_a_ticket_file_that_cannot_be_removed_is_refused(self):
        t = windowkey.write_ticket(self.files, wall=lambda: self.now[0])
        self.files.remove_fails = True
        self.assertEqual(self.wk.enter(t)[0], 403, "not used up, so not good")
        self.assertEqual(self.wk.enter(t)[0], 403)
        self.assertEqual(len([ln for ln in self.log.lines if "could not be removed" in ln]), 1, "said once")
        self.files.remove_fails = False
        self.assertEqual(self.wk.enter(t)[0], 200)
        self.assertNotIn("ticket.json", self.files.files)

    def key_of(self, answer):
        st, (_, _, extra) = answer
        self.assertEqual(st, 200)
        return extra[0][1].split(";")[0].split("=", 1)[1]

    def restarted(self):
        """The hash a service starting now on the same files would give its guard."""
        s2 = types.SimpleNamespace(port=4242, window_key_sha256="stale")
        windowkey.WindowKey(self.files, FakeLog()).attach(s2)
        return s2.window_key_sha256

    def test_a_window_json_that_cannot_be_written_is_removed_so_the_replaced_key_never_comes_back(self):
        """Review T083, F3 (the review's probe: before, after a restart the replaced key was good
        again and the current window's was not)."""
        a = self.key_of(self.wk.enter(self.wk.make_ticket()))
        self.assertEqual(self.restarted(), sha(a))
        self.files.write_fails = True
        b = self.key_of(self.wk.enter(self.wk.make_ticket()))
        self.assertEqual(self.srv.window_key_sha256, sha(b), "the new key, until the service stops")
        self.assertEqual(self.stream.end_readers.call_count, 2)
        self.assertNotIn("window.json", self.files.files, "the old record removed")
        self.assertNotEqual(self.restarted(), sha(a), "the replaced key is good again")
        self.assertIsNone(self.restarted(), "after a restart no key until a window enters")
        self.key_of(self.wk.enter(self.wk.make_ticket()))
        said = [ln for ln in self.log.lines if "could not be written" in ln]
        self.assertEqual(len(said), 1, "said once")
        self.assertIn("it was removed, so the window's key lasts until the service stops", said[0])

    def test_a_window_json_that_can_be_neither_written_nor_removed_refuses_the_enter(self):
        """Review T083, F3: the `enter` is refused, and the old key stays in memory and on disk."""
        a = self.key_of(self.wk.enter(self.wk.make_ticket()))
        record = self.files.files["window.json"]
        self.files.write_fails = self.files.remove_fails = True
        t = self.wk.make_ticket()
        self.assertEqual(self.wk.enter(t), (503, {"error": "the window's key could not be kept"}))
        self.assertEqual(self.srv.window_key_sha256, sha(a), "the old key stays")
        self.assertEqual(self.files.files["window.json"], record)
        self.assertEqual(self.restarted(), sha(a), "and after a restart: it was never replaced")
        self.assertEqual(self.stream.end_readers.call_count, 1, "no reader ended")
        self.assertEqual(self.wk.enter(t)[0], 403, "the ticket was used up")
        for _ in range(windowkey.BAD_IN_A_ROW):
            self.assertEqual(self.wk.enter(self.wk.make_ticket())[0], 503, "a good ticket is not a bad one")
        self.assertFalse([ln for ln in self.log.lines if "in a row" in ln])
        said = [ln for ln in self.log.lines if "could be neither written" in ln]
        self.assertEqual(said, ["terminal: window.json could be neither written (PermissionError) nor removed "
                                "(PermissionError): the window's key was refused, and the key it would have "
                                "replaced stays"], "said once")
        self.files.write_fails = self.files.remove_fails = False
        b = self.key_of(self.wk.enter(self.wk.make_ticket()))
        self.assertEqual(self.restarted(), sha(b))

    def test_a_time_too_large_for_a_float_is_no_record(self):
        """Review T083, F1: `"issued": 1` and 400 zeros raised OverflowError past READ_FAULTS: out of
        attach (the service did not start), out of enter (a 500), and past `open`'s catch around
        remove_ticket (its error box)."""
        self.assertIn(OverflowError, windowkey.READ_FAULTS)
        huge = 10 ** 400
        self.files.files["window.json"] = json.dumps({"key_sha256": sha("k"), "issued": huge}).encode()
        self.wk.attach(self.srv, self.stream)
        self.assertIsNone(self.srv.window_key_sha256)
        self.assertIn("window.json could not be read (OverflowError)", self.log.lines[-1])
        t = windowkey.new_secret()
        self.files.files["ticket.json"] = json.dumps({"sha256": sha(t), "made": huge}).encode()
        self.assertEqual(self.wk.enter(t), (403, {"error": "ticket not valid"}))
        self.assertIn("ticket.json could not be read (OverflowError)", self.log.lines[-1])
        with self.assertRaises(windowkey.READ_FAULTS):          # what `open` catches around it
            windowkey.remove_ticket(self.files, t)
        self.assertIn("ticket.json", self.files.files)

    def test_drop_ticket_forgets_the_services_own_ticket_only(self):
        """Review T083's nit: the service's own ticket of a launch that failed is dropped at once."""
        t = self.wk.make_ticket()
        self.assertTrue(self.wk.drop_ticket(t))
        self.assertIsNone(self.wk._mem)
        self.assertEqual(self.wk.enter(t)[0], 403, "dropped: no longer good")
        a, b = self.wk.make_ticket(), self.wk.make_ticket()
        self.assertFalse(self.wk.drop_ticket(a), "a newer one is in memory: left")
        for bad in (None, 12, "", "x" * 43 + "!", windowkey.new_secret()):
            self.assertFalse(self.wk.drop_ticket(bad), repr(bad)[:20])
        self.assertEqual(self.wk.enter(b)[0], 200)
        opens = windowkey.write_ticket(self.files, wall=lambda: self.now[0])
        self.assertFalse(self.wk.drop_ticket(opens), "open's ticket.json is open's own to remove")
        self.assertIn("ticket.json", self.files.files)

    def test_open_removes_only_its_own_ticket(self):
        mine = windowkey.write_ticket(self.files)
        self.assertTrue(windowkey.remove_ticket(self.files, mine))
        self.assertNotIn("ticket.json", self.files.files)
        mine = windowkey.write_ticket(self.files)
        theirs = windowkey.write_ticket(self.files)
        self.assertFalse(windowkey.remove_ticket(self.files, mine), "another open's ticket stays")
        self.assertEqual(json.loads(self.files.files["ticket.json"])["sha256"], sha(theirs))


# ---------------------------------------------------------------------------- 13, 14, 15: off, the nonce, the vendor files

class OffAndReplay(KeyCase):
    def check_page(self, svc):
        """The page as today's: the policy's string, an empty nonce line, no nonce anywhere."""
        st, hdr, body = h.request(svc.port, "GET", "/")
        self.assertEqual(st, 200)
        self.assertEqual(hdr["content-security-policy"], TODAY_CSP, "the policy is today's string")
        self.assertEqual(server.page_csp(""), TODAY_CSP)
        self.assertIn(b'<meta name="scdash-style-nonce" content="">', body)
        self.assertNotIn(b"__SCDASH_", body)
        self.assertNotIn(b"nonce-", body)
        for path in server.VENDOR_FILES:
            self.assertEqual(h.request(svc.port, "GET", path)[0], 404, path)

    def check_today(self, svc):
        """A replay: none of the terminal or the key exists (4b-C's rule, unchanged by S4)."""
        self.assertIsNone(svc.window_key)
        self.assertIsNone(svc.gamewin.ticket)
        self.assertIsNone(svc.gamewin.hold)
        self.assertIsNone(svc.gamewin.drop_ticket)
        self.check_page(svc)
        st, _, _ = h.request(svc.port, "POST", "/api/terminal/enter", change_headers(svc), {"ticket": "x" * 43})
        self.assertEqual(st, 404, "no enter")
        for path in server.VENDOR_FILES:
            self.assertNotIn(path, svc.server.files)
        self.assertFalse(svc.server.style_nonce)

    def test_13_off(self):
        """Changed on purpose by stage S4 (design/settings/S4-terminal-switch.md; T083's M46, W1 and
        R10 stop holding): with the switch off the key, the window's ticket, drop and hold exist and
        the vendor routes are registered, but the vendor files are 404s and no page has a nonce,
        and the hold says no."""
        svc = self.start(enabled=False)
        self.assertIsNotNone(svc.window_key)
        self.assertEqual(svc.gamewin.ticket, svc.window_key.make_ticket)
        self.assertEqual(svc.gamewin.drop_ticket, svc.window_key.drop_ticket)
        self.assertEqual(svc.gamewin.hold, svc.terminal.busy)
        self.assertFalse(svc.gamewin.hold(), "the hold says no while the switch is off")
        self.check_page(svc)
        for path in server.VENDOR_FILES:
            self.assertIn(path, svc.server.files, "registered at the start, whatever the switch")
        self.assertTrue(svc.server.style_nonce)
        self.assertFalse(svc.server.terminal_on)

    def test_13_a_replay_with_the_terminal(self):
        svc = self.start(mode_of_service="replay")
        self.assertIsNone(svc.terminal)
        self.check_today(svc)


class Nonce(KeyCase):
    NONCE = re.compile(rb'<meta name="scdash-style-nonce" content="([A-Za-z0-9+/]{24})">')

    def test_14_a_fresh_nonce_each_page_the_same_in_the_policy_and_the_page(self):
        svc = self.on()
        seen = set()
        for _ in range(3):
            st, hdr, body = h.request(svc.port, "GET", "/")
            m = self.NONCE.search(body)
            self.assertTrue(m, "the page carries its nonce")
            nonce = m.group(1).decode()
            self.assertEqual(hdr["content-security-policy"], TODAY_CSP.replace("style-src 'self';",
                                                                               "style-src 'self' 'nonce-%s';" % nonce))
            self.assertNotIn("unsafe-inline", hdr["content-security-policy"])
            self.assertEqual(body.count(nonce.encode()), 1)
            seen.add(nonce)
        self.assertEqual(len(seen), 3, "a fresh one for each page")
        for path in ("/app.js", "/style.css", "/api/status"):
            self.assertNotIn("content-security-policy", h.request(svc.port, "GET", path)[1], path)

    def test_15_the_service_starts_and_serves_with_or_without_the_vendor_files(self):
        svc = self.on()
        self.assertEqual(h.request(svc.port, "GET", "/")[0], 200)
        for path, (name, _) in server.VENDOR_FILES.items():
            there = (config.WEB_DIR / name).is_file()          # stage D adds them; until then a 404
            self.assertEqual(h.request(svc.port, "GET", path)[0], 200 if there else 404, path)
            self.assertIn(path, svc.server.files)


class VendorFiles(unittest.TestCase):
    BODIES = {"/vendor/xterm/xterm.js": b"/* xterm */\n", "/vendor/xterm/xterm.css": b".xterm{}\n",
              "/vendor/xterm/addon-fit.js": b"/* fit */\n"}

    def setUp(self):
        self.web = Path(tempfile.mkdtemp(prefix="scdash-test-web-"))
        self.addCleanup(h.remove_tree, self.web)
        (self.web / "index.html").write_text("<!doctype html><meta content=\"__SCDASH_STYLE_NONCE__\">", encoding="utf-8")
        self.folder = self.web / "vendor" / "xterm"
        self.folder.mkdir(parents=True)
        for path, body in self.BODIES.items():
            (self.web / path.lstrip("/")).write_bytes(body)

    def server(self, xterm=True):
        srv = Server(h.free_port(), "tok", web_dir=self.web, poll_interval=0.05)
        if xterm:
            srv.serve_xterm()
            srv.set_terminal(True)                     # stage S4, on purpose: a server not told is off
        srv.start()
        self.addCleanup(srv.stop)
        return srv

    def test_15_each_is_served_with_its_type_by_the_rig_files_rule(self):
        srv = self.server()
        for path, body in self.BODIES.items():
            st, hdr, got = h.request(srv.port, "GET", path)
            self.assertEqual((st, got), (200, body), path)
            self.assertEqual(hdr["content-type"], server.VENDOR_FILES[path][1])
            self.assertEqual(hdr["x-content-type-options"], "nosniff")
            self.assertNotIn("content-security-policy", hdr)
            self.assertEqual(h.request(srv.port, "HEAD", path)[0], 405)
            self.assertEqual(h.request(srv.port, "GET", path, host="evil.example:%d" % srv.port)[0], 403)
        for trick in ("/vendor/xterm/", "/vendor/xterm/XTERM.JS", "/vendor/xterm/xterm.js.map", "/vendor/xterm/../../index.html",
                      "/vendor/xterm/%2e%2e/%2e%2e/index.html", "/vendor/other.js", "/vendor/xterm/lib/xterm.js"):
            self.assertEqual(h.request(srv.port, "GET", trick)[0], 404, trick)
        exact = self.folder / "xterm.js"
        exact.write_bytes(b"a" * server.MAX_VENDOR_FILE_BYTES)
        self.assertEqual(h.request(srv.port, "GET", "/vendor/xterm/xterm.js")[0], 200, "1 MB is served")
        exact.write_bytes(b"a" * (server.MAX_VENDOR_FILE_BYTES + 1))
        self.assertEqual(h.request(srv.port, "GET", "/vendor/xterm/xterm.js")[0], 404, "over 1 MB is not")
        other = self.web / "elsewhere.css"
        other.write_bytes(b".x{}")
        (self.folder / "xterm.css").unlink()
        os.link(other, self.folder / "xterm.css")
        self.assertEqual(h.request(srv.port, "GET", "/vendor/xterm/xterm.css")[0], 404, "a file with two names")
        (self.folder / "addon-fit.js").unlink()
        self.assertEqual(h.request(srv.port, "GET", "/vendor/xterm/addon-fit.js")[0], 404, "absent")

    def test_15_a_folder_on_the_way_that_is_a_junction(self):
        from test_service import make_junction
        srv = self.server()
        real = self.web / "real-xterm"
        self.folder.rename(real)
        if not make_junction(self.folder, real):
            self.skipTest("no junction could be made")
        try:
            for path in self.BODIES:
                self.assertEqual(h.request(srv.port, "GET", path)[0], 404, path)
        finally:
            os.rmdir(self.folder)
        vendor_real = self.web / "real-vendor"
        (self.web / "vendor").rename(vendor_real)
        (vendor_real / "xterm").mkdir()
        (vendor_real / "xterm" / "xterm.js").write_bytes(b"x")
        if make_junction(self.web / "vendor", vendor_real):
            try:
                self.assertEqual(h.request(srv.port, "GET", "/vendor/xterm/xterm.js")[0], 404, "vendor/ a junction")
            finally:
                os.rmdir(self.web / "vendor")

    def test_15_absent_and_not_asked_for(self):
        shutil.rmtree(self.web / "vendor")
        srv = self.server()
        for path in self.BODIES:
            self.assertEqual(h.request(srv.port, "GET", path)[0], 404, path)
        self.assertEqual(h.request(srv.port, "GET", "/")[0], 200, "the page is served")
        plain = self.server(xterm=False)
        self.assertEqual(set(plain.files), set(server.FILES))
        self.assertEqual(h.request(plain.port, "GET", "/")[1]["content-security-policy"], TODAY_CSP)


# ---------------------------------------------------------------------------- 12, 14: headless Edge

ENTER_JS = r"""(async () => {
  const tok = document.querySelector('meta[name="scdash-token"]').content;
  const t = location.hash.startsWith('#t=') ? location.hash.slice(3) : '';
  const r = await fetch('/api/terminal/enter', {method: 'POST', headers: {'Content-Type': 'application/json',
                        'X-SCDash-Token': tok}, body: JSON.stringify({ticket: t})});
  return r.status; })()"""

READ_JS = r"""(async () => {
  const tok = document.querySelector('meta[name="scdash-token"]').content;
  const r = await fetch('/api/terminal/out', {headers: {'X-SCDash-Token': tok}});
  if (r.status !== 200) return r.status;
  const rd = r.body.getReader(), dec = new TextDecoder();
  let s = '';
  const end = Date.now() + 8000;
  while (!s.includes('event: status') && Date.now() < end) {
    const {value, done} = await rd.read();
    if (done) break;
    s += dec.decode(value);
  }
  rd.cancel();
  return s.includes('event: status') ? 'status' : 'nothing'; })()"""

STYLE_JS = r"""(() => {
  const n = document.querySelector('meta[name="scdash-style-nonce"]').content;
  const a = document.createElement('div'), b = document.createElement('div');
  a.id = 'nonce-probe-a'; b.id = 'nonce-probe-b';
  document.body.append(a, b);
  const s1 = document.createElement('style'); s1.nonce = n; s1.textContent = '#nonce-probe-a{width:123px}';
  const s2 = document.createElement('style'); s2.removeAttribute('nonce'); s2.textContent = '#nonce-probe-b{width:77px}';
  document.head.append(s1, s2);
  return [n.length, getComputedStyle(a).width, getComputedStyle(b).width]; })()"""


@browser_gate.real_browser
class InTheBrowser(KeyCase):
    @classmethod
    def setUpClass(cls):
        import test_page_browser as tpb
        cls.tpb = tpb
        cls.edge_path = tpb.find_edge()
        if not cls.edge_path:
            raise unittest.SkipTest("Edge not installed (set SCDASH_EDGE)")

    def edge(self):
        e = self.tpb.Edge(self.edge_path)
        self.addCleanup(e.browser.close)          # after e.close (cleanups run last first): the protocol's socket
        self.addCleanup(e.close)
        return e

    def page(self, edge, url):
        p = edge.new_page(url)
        self.addCleanup(p.close)
        return p

    def test_12_a_window_enters_reads_the_stream_keeps_it_after_a_reload_and_another_browser_does_not(self):
        svc = self.on()
        ticket = svc.window_key.make_ticket()
        edge = self.edge()
        page = self.page(edge, "http://127.0.0.1:%d/#t=%s" % (svc.port, ticket))
        self.assertTrue(page.wait("document.readyState === 'complete' && !!document.querySelector('meta[name=\"scdash-token\"]')"))
        # since stage 4b-D the page posts its own ticket and takes it off the address (app.js, termTakeTicket)
        self.assertTrue(h.wait_until(lambda: any(c["name"].startswith("scdash_term_")
                                                 for c in edge.browser.call("Storage.getCookies")["cookies"]), 15),
                        "the page entered by itself")
        self.assertNotIn("#", page.js("document.URL"), "and the ticket left the address")
        self.assertEqual(page.js(READ_JS), "status", "the window reads the stream")
        self.assertNotIn("scdash_term", page.js("document.cookie"), "script cannot read the key")
        cookies = [c for c in edge.browser.call("Storage.getCookies")["cookies"] if c["name"].startswith("scdash_term_")]
        self.assertEqual(len(cookies), 1, [c["name"] for c in cookies])
        c = cookies[0]
        self.assertEqual((c["name"], c["path"], c["httpOnly"], c["secure"], c["sameSite"], c["session"]),
                         ("scdash_term_%d" % svc.port, "/api/terminal", True, False, "Strict", True))
        self.assertEqual(sha(c["value"]), svc.server.window_key_sha256, "the browser holds the key the service gave")
        self.assertEqual(page.js(ENTER_JS), 403, "no ticket left in the address, and the one given is used up")
        page.call("Page.reload")
        time.sleep(0.5)
        self.assertTrue(page.wait("document.readyState === 'complete' && !!document.querySelector('meta[name=\"scdash-token\"]')"))
        self.assertEqual(page.js(READ_JS), "status", "after a reload the stream still opens")
        edge.close()
        other = self.edge()
        page2 = self.page(other, "http://127.0.0.1:%d/" % svc.port)
        self.assertTrue(page2.wait("!!document.querySelector('meta[name=\"scdash-token\"]')"))
        self.assertEqual(page2.js(READ_JS), 403, "a browser of its own profile, with the page's token")
        self.assertEqual(page2.js(ENTER_JS), 403, "and no ticket")

    def test_14_a_style_element_with_the_nonce_is_applied_and_one_without_is_not(self):
        svc = self.on()
        edge = self.edge()
        page = self.page(edge, "http://127.0.0.1:%d/" % svc.port)
        self.assertTrue(page.wait("document.readyState === 'complete'"))
        n, with_nonce, without = page.js(STYLE_JS)
        self.assertEqual(n, 24)
        self.assertEqual(with_nonce, "123px")
        self.assertNotEqual(without, "77px")


if __name__ == "__main__":
    unittest.main()
