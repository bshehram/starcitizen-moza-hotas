"""The terminal's window key (stage 4b-C; dashboard/STATE.md, "The terminal", "The window's key").

Only the dashboard's own window may reach the Claude terminal (the user's decision, BUILD-HISTORY §15): the
page's token keeps other web pages out, but anything that can load the page gets the token (a
browser extension in the everyday browser, a program of another account). So whoever starts the
window hands it a one-time ticket in the address's fragment (`#t=<ticket>`, never sent to a
server), and the page trades it at `POST /api/terminal/enter` for a key that comes back as a
cookie script cannot read, kept in the window's own browser profile. The server's guard then asks
for that cookie on every terminal route (`server.WINDOW_PRIVATE`, `server.WINDOW_CHANGE`).

- **A ticket** is 32 random bytes as text. `open` writes its SHA-256 and the time to `ticket.json`
  in the instance's private folder (`write_ticket`); the service keeps the hash and the time of one
  it makes for a window it opens itself in memory (`WindowKey.make_ticket`). Either is good once,
  for TICKET_SECONDS, and never when dated in the future. The ticket itself goes only into the
  browser's command line: nothing here logs it, and no file holds more than its hash.
- **The key** is 32 random bytes as text, made at a good `enter`. Its SHA-256 and the time go to
  `window.json` in the private folder and to the server; the key itself only into the answer's
  `Set-Cookie`. A service that starts reads `window.json`, so a window still open keeps its
  terminal across a restart. A new key ends every reader of the terminal's stream at once.
- **Fails closed.** A ticket that is wrong, used, too old, dated ahead, or one that cannot be read
  is the same 403; after BAD_IN_A_ROW of them in a row both tickets waiting are dropped. A
  `ticket.json` that cannot be removed does not count as used up, so it is refused. A key replaced
  never comes back (review T083, F3): when `window.json` cannot be written at an `enter`, the old
  file is removed (the new key then lasts until the service stops); when that fails too, the
  `enter` is refused (503) and the old key stays, in memory and on disk.
- The service's own ticket is dropped at once when the window it was made for was not started with
  it (`drop_ticket`, from window.GameWindow), instead of standing for TICKET_SECONDS.

Standard library only. The private folder's reader and writer are `service.PrivateFiles`
(`read(name, limit)`, `write(name, data)`, `remove(name)`): never through a link, read with a
size bound, written through a temporary file and a rename."""
import hashlib
import hmac
import json
import math
import re
import secrets
import threading
import time

TICKET_FILE = "ticket.json"      # {"sha256": "<hex>", "made": <unix time>}: written by `open`, read once
WINDOW_FILE = "window.json"      # {"key_sha256": "<hex>", "issued": <unix time>}
FILE_MAX = 4096                  # either file is read with this bound
TICKET_SECONDS = 120.0           # a ticket is good this long after it was made
BAD_IN_A_ROW = 5                 # this many refused tickets in a row drop both tickets waiting
COOKIE_PATH = "/api/terminal"    # every terminal route is under it (CONTRACT rule 7)
NOT_VALID = "ticket not valid"
NOT_KEPT = "the window's key could not be kept"   # 503: window.json could be neither written nor removed
SECRET_RE = re.compile(r"[A-Za-z0-9_-]{43}")    # what secrets.token_urlsafe(32) makes
HEX_RE = re.compile(r"[0-9a-f]{64}")
# What reading a private file can raise: OSError, ValueError (not JSON, not UTF-8, not a record),
# RecursionError (4 KB of "[" is nested deeper than json.loads goes) and OverflowError (a time that
# is a whole number too large for a float: `"issued": 1` and 400 zeros; review T083, F1).
READ_FAULTS = (OSError, ValueError, RecursionError, OverflowError)


def new_secret():
    """A ticket or a key: 32 random bytes as URL-safe text (43 characters)."""
    return secrets.token_urlsafe(32)


def sha256_hex(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cookie_name(port):
    return "scdash_term_%d" % int(port)


def _record(files, name, hash_key, time_key):
    """(hash, time) from a private file, or None when it is not there (missing, a link, not a
    plain file, over FILE_MAX: `files.read` gives None for each). Raises one of READ_FAULTS when
    it is there and not such a record, or cannot be read."""
    data = files.read(name, FILE_MAX)
    if data is None:
        return None
    obj = json.loads(data.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("not a JSON object")
    digest, when = obj.get(hash_key), obj.get(time_key)
    if not isinstance(digest, str) or not HEX_RE.fullmatch(digest):
        raise ValueError("no hash")
    if isinstance(when, bool) or not isinstance(when, (int, float)) or not math.isfinite(when):
        raise ValueError("no time")
    return digest, float(when)


def write_ticket(files, wall=time.time):
    """`open`'s ticket: its hash and the time into ticket.json (replacing one that was there);
    the ticket's text returned, for the browser's command line only."""
    ticket = new_secret()
    files.write(TICKET_FILE, json.dumps({"sha256": sha256_hex(ticket), "made": wall()}))
    return ticket


def remove_ticket(files, ticket):
    """`open`, when nothing was opened: ticket.json removed if it still holds this ticket (another
    `open` may have written its own since). True when removed."""
    rec = _record(files, TICKET_FILE, "sha256", "made")
    if rec is None or not hmac.compare_digest(rec[0], sha256_hex(ticket)):
        return False
    files.remove(TICKET_FILE)
    return True


class WindowKey:
    """The service's half, one per service with the terminal on (`service._setup_window_key`).
    `files` is the private folder's reader and writer, `log` the service's log, `wall` the time of
    day. `attach(server, stream)` before the server answers; then `make_ticket()` and
    `drop_ticket(ticket)` (the service's own window) and `enter(ticket)` (the route) from any
    thread: one lock holds from the read of a
    ticket to its use, so of two posts of one ticket at once exactly one wins."""

    def __init__(self, files, log, wall=time.time):
        self.files = files
        self.log = log
        self.wall = wall
        self.server = None
        self.stream = None
        self._lock = threading.Lock()
        self._mem = None                 # (sha256 hex, made) of the service's own ticket, or None
        self._bad = 0                    # refused tickets in a row
        self._said = set()               # the kinds of fault already logged (once each)

    def _once(self, kind, text):
        if kind not in self._said:
            self._said.add(kind)
            self.log.warning("terminal: %s", text)

    def attach(self, server, stream=None):
        """At the service's start: window.json's hash to the server's guard, so a window still open
        keeps its terminal; none (a missing file, or one that cannot be read) is no key, and every
        terminal request is refused until a window enters. `stream` is the terminal's output,
        whose readers a new key ends."""
        self.server, self.stream = server, stream
        try:
            rec = _record(self.files, WINDOW_FILE, "key_sha256", "issued")
        except READ_FAULTS as e:
            rec = None
            self.log.warning("terminal: %s could not be read (%s): no window may reach the terminal until one "
                             "enters", WINDOW_FILE, type(e).__name__)
        server.window_key_sha256 = rec[0] if rec else None

    def make_ticket(self):
        """The service's own ticket, for a window it opens itself (window.GameWindow, through
        open_window just before the launch): its hash and the time kept in memory, replacing an
        older one; the text returned for the browser's command line only."""
        ticket = new_secret()
        with self._lock:
            self._mem = (sha256_hex(ticket), self.wall())
        return ticket

    def drop_ticket(self, ticket):
        """The service's own ticket forgotten at once, when the window it was made for was not
        started with it (window.GameWindow: a launch that failed or was refused), instead of standing
        for TICKET_SECONDS (review T083). Only while it is still the one in memory: a newer one is
        left. True when dropped."""
        if not isinstance(ticket, str) or not SECRET_RE.fullmatch(ticket):
            return False
        digest = sha256_hex(ticket)
        with self._lock:
            if self._mem is None or not hmac.compare_digest(self._mem[0], digest):
                return False
            self._mem = None
            return True

    def _fresh(self, made, now):
        return 0.0 <= now - made <= TICKET_SECONDS

    def _take(self, ticket):
        """Under the lock: is `ticket` good? A match is used up first (memory cleared, or
        ticket.json removed), good or not; a ticket.json that cannot be removed is refused."""
        if not isinstance(ticket, str) or not SECRET_RE.fullmatch(ticket):
            return False
        digest, now = sha256_hex(ticket), self.wall()
        if self._mem is not None and hmac.compare_digest(self._mem[0], digest):
            made, self._mem = self._mem[1], None
            return self._fresh(made, now)
        try:
            rec = _record(self.files, TICKET_FILE, "sha256", "made")
        except READ_FAULTS as e:
            self._once("read " + type(e).__name__, "%s could not be read (%s): its ticket is refused"
                       % (TICKET_FILE, type(e).__name__))
            return False
        if rec is None or not hmac.compare_digest(rec[0], digest):
            return False
        try:
            self.files.remove(TICKET_FILE)
        except OSError as e:
            self._once("remove " + type(e).__name__, "%s could not be removed (%s): its ticket is refused, since it "
                       "could not be used up" % (TICKET_FILE, type(e).__name__))
            return False
        return self._fresh(rec[1], now)

    def _drop_tickets(self):
        self._mem = None
        try:
            self.files.remove(TICKET_FILE)
        except OSError:
            pass                                          # nothing there, or held: it expires all the same

    def _keep(self, digest):
        """Under the lock: the new key's hash into window.json, so that a restart keeps it (review
        T083, F3: the lead's decision, fail closed). When it cannot be written, the old window.json
        is removed instead: the new key then lasts until the service stops, and after a restart no
        window has a key until one enters, so the key it replaces never comes back. When that fails
        too, False: the `enter` is refused, and the old key stays, in memory and on disk. Each case
        logged once."""
        try:
            self.files.write(WINDOW_FILE, json.dumps({"key_sha256": digest, "issued": self.wall()}))
            return True
        except OSError as e:
            fault = type(e).__name__
        try:
            self.files.remove(WINDOW_FILE)
        except OSError as e:
            self._once("refused %s %s" % (fault, type(e).__name__),
                       "%s could be neither written (%s) nor removed (%s): the window's key was refused, and the "
                       "key it would have replaced stays" % (WINDOW_FILE, fault, type(e).__name__))
            return False
        self._once("write " + fault, "%s could not be written (%s): it was removed, so the window's key lasts until "
                   "the service stops, and after a restart no window has a key until one enters" % (WINDOW_FILE, fault))
        return True

    def enter(self, ticket):
        """POST /api/terminal/enter's answer: (200, the body, the content type and the Set-Cookie
        header) for a good ticket, else (403, "ticket not valid") whatever was wrong, or (503, the
        key could not be kept) for a good ticket whose key `_keep` refused (the ticket is used up)."""
        with self._lock:
            if not self._take(ticket):
                self._bad += 1
                if self._bad >= BAD_IN_A_ROW:
                    self._bad = 0
                    self._drop_tickets()
                    self._once("dropped", "%d tickets in a row were not valid: the tickets waiting were dropped (said "
                               "once)" % BAD_IN_A_ROW)
                return 403, {"error": NOT_VALID}
            self._bad = 0
            key = new_secret()
            digest = sha256_hex(key)
            if not self._keep(digest):                    # review T083, F3: no window.json, no new key
                return 503, {"error": NOT_KEPT}
            self.server.window_key_sha256 = digest        # from here on only the new key is let in ...
            if self.stream is not None:
                self.stream.end_readers()                  # ... and a reader on the old one is dropped
            port = self.server.port
        cookie = "%s=%s; Path=%s; HttpOnly; SameSite=Strict" % (cookie_name(port), key, COOKIE_PATH)
        return 200, (b'{"ok":true}', "application/json; charset=utf-8", (("Set-Cookie", cookie),))
