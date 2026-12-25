"""The local web server: the page, the event streams, a health check, and the request guard.

It listens on 127.0.0.1 only. What it serves is fixed: the page's three files (`FILES`),
the rig reference's files under /rig/ (`rig_files()`: rig.json and the images found in web/rig/
when the server is made, by a strict name rule), the pages that stand alone (`PAGES`, from the
repo's docs/), and the routes registered in code. The table of files is a dictionary built once;
no part of a request is ever used to open a file, and a card regeneration that adds or renames an
image is served only after a restart of the service.

Every JSON text it sends goes through `json_text()`, and every event-stream payload through
`encodable()`: no number that is not finite (a browser's JSON.parse refuses NaN) and no lone
surrogate (UTF-8 cannot encode one; json.loads makes one from "\\ud800" in a plan, a state file
or a request body) can make an answer or a stream message fail.

The guard runs before anything else, for every request:

- **Host.** Every request, reads included, must carry exactly one `Host` header that is
  `127.0.0.1:<port>` or `localhost:<port>`, and an origin-form target ("/..."). Without that check
  a web page that points its own domain name at 127.0.0.1 could read the state and the stream.
- **Sec-Fetch-Site and Origin.** A browser says where a request comes from; a `Sec-Fetch-Site`
  other than `same-origin` or `none` (a typed address), or an `Origin` other than this server's,
  is refused on every route. Either header sent twice is refused too. The token header must
  appear exactly once.
- **The head first, then a worker.** One front-end thread reads every new connection's request
  head without blocking, and only a complete head takes one of the `MAX_CONNECTIONS` worker
  slots. Its first byte must come within `FIRST_BYTE_TIMEOUT` (1 s) and all of it within
  `REQUEST_TIMEOUT` (5 s), however slowly it trickles in; it may hold at most `MAX_HEAD` bytes
  (16 KB) and `MAX_HEADER_LINES` (40) header lines, refused (431) the moment it goes over, before
  the rest is read; and its `Host` is checked there already. At most `MAX_WAITING` connections
  wait for their head; over that the oldest is dropped. So connections that send nothing (a
  foreign page's preconnect hints) or huge heads cost a little of one thread and no worker.
- **Deadline.** A changing request's body must arrive within what is left of the same 5 s; a
  watcher thread cuts the connection after.
- **Changing requests** (`CHANGE`) also need the token in the `X-SCDash-Token` header, an `Origin`
  of this server, and a JSON object as the body (exactly one `Content-Type: application/json`, a
  `Content-Length` of ASCII digits, at most 64 KB) in which no object names a key twice, at any
  depth (400 "a field is named twice": `json.loads` would keep the last copy and drop the first
  unseen; stage FW1). A longer body is answered 413 from its head alone,
  then the server ends its side and reads and drops the body, at most 1 MiB for at most 1 s and
  never past the deadline (T444, `Handler._drain_refused`): a socket closed on unread bytes
  resets, and on Windows the reset can destroy the 413 before the client reads it. A 403 or 415
  the guard gives before it reads the body drains it the same way, when there is exactly one
  `Content-Length` of ASCII digits (`Server._unread`); a 411 never drains. The page gets
  the token inside the HTML this server serves; no endpoint hands it out, and it never travels in
  a URL.
- **Private reads** (`PRIVATE`, for stage 4b's terminal output) need the token header and a
  `Sec-Fetch-Site: same-origin` that must be present. The page reads such a stream with `fetch()`
  (`openPrivateStream()` in app.js), since an EventSource cannot send headers.
- **The window's key** (`WINDOW_PRIVATE`, `WINDOW_CHANGE`, stage 4b-C; dashboard/STATE.md, "The
  terminal"): the terminal's routes also need the cookie `scdash_term_<port>` exactly once, whose
  SHA-256 is the key hash the service gave the server (`window_key_sha256`). It fails closed: no
  hash, the cookie absent or doubled, or any fault while checking, is a 403.

Every registration names its guard; there is no default. A later stage adds an endpoint with one
call, and the guard comes with it:

    server.route("POST", "/api/timers", handler, CHANGE)       # handler(request) -> (status, obj)
    server.stream("/api/terminal/out", ByteStream(...), PRIVATE)  # a Hub subclass with its own serve()

The event streams: plain HTTP/1.0, one thread per page, a `retry:` value and a
keepalive event first, the current payload at once, then each new one merged to at most two sends
a second, a keepalive event (`event: keepalive`, its data the interval in seconds) after every 15
seconds with nothing written, so a page can tell a hung service from a quiet one, and a cap on
connected pages per stream (each `Hub` has its own). A closed page
is noticed by the next failed write or, within a second, by peeking at its socket. A `Hub` given
`stalled` (the state stream: the service's main loop has stopped turning, T141) ends its streams
within a second of it saying so and refuses new ones with 503, so nothing (no keepalive, no stale
state) tells a page that a hung service is live.

Side events (T658 stage S2, the stats panel): `Hub.publish_side(name, text)` keeps the newest text per
name, and each page's thread writes it as `event: <name>` and `data: <text>` once it is newer than the
one that page last got (latest only, never a queue). A side event has no `id:` line, is not sent to a
page at its connect, is not counted in `sent` (`side_sent` counts them), never moves the clock the
keepalive is timed from (so it neither delays nor replaces one: a page still tells a hung service from
a quiet one by the keepalives and the states alone), and stops with the stream when it is stalled.

Ideas taken (not code) from sc-log-tracker's server: the Host check on every request,
a custom header on writes, no address reuse on Windows, and peeking at a page's socket.
"""
import base64
import hashlib
import hmac
import html
import http.client
import http.server
import io
import json
import os
import re
import math
import secrets
import select
import selectors
import socket
import stat
import sys
import threading
import time
import traceback
from collections import OrderedDict, deque
from urllib.parse import parse_qs, urlsplit

from . import config
from .winutil import exclusive_address

PROGRAM = "scdash"
TOKEN_HEADER = "X-SCDash-Token"

# The page's files: request path -> (file in web/, content type). With the rig reference's files
# (`rig_files()`) this is the whole lookup, exact, so no other name can be reached. Each file is
# read from disk when it is asked for and not kept, so one never asked for costs nothing.
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}

# The rig reference, written into web/rig/ by tools/regen_cards.py: rig.json and
# the diagram images, whose set changes with the cards. Served: rig.json, and each image whose
# name is lower-case ASCII letters, digits and underscores with ".png", a plain file (no junction
# or link, the folder itself neither, and a single hard link) of at most
# config.MAX_RIG_FILE_BYTES; at most config.MAX_RIG_IMAGES of them, by name. Looked at once, when
# the server is made; each request checks the file again.
RIG_DIR = "rig"
RIG_DATA = "rig.json"
RIG_IMAGE_RE = re.compile(r"[a-z0-9_]{1,48}\.png")
RIG_SCAN_MAX = 10000                         # entries looked at in web/rig/: a bounded scan

# The pages that stand alone (plan T1160): address -> file under config.PAGES_DIR, one HTML file
# with everything in it, made by tools/pages.py; the same file opens from disk and from a web host.
# Each address answers with a slash at its end too, and nothing below it does. The bytes are sent as
# they are in the file: nothing is filled in, so no token is in them. By the rig files' rule: a plain
# file with one name, reached through no link, looked at again at each request, at most
# MAX_PAGE_FILE_BYTES; one that is not there (not built) is a 404.
PAGES = {
    "/daylight": "daylight/index.html",
    "/ores": "ores/index.html",
    "/blueprints": "blueprints/index.html",
    "/contracts": "contracts/index.html",
}
MAX_PAGE_FILE_BYTES = 2 * 1024 * 1024

# xterm.js for stage 4b-D's terminal panel, in web/vendor/xterm/ (stage D adds the files): in the
# table only when the service asks for them (`Server.serve_xterm()`: the terminal on, in live mode),
# served by the rig files' rule (a plain file with one name, reached through no link, at most
# MAX_VENDOR_FILE_BYTES, looked at again at each request); a file not there is a 404.
VENDOR_DIR = "vendor/xterm"
VENDOR_FILES = {
    "/vendor/xterm/xterm.js": ("vendor/xterm/xterm.js", "text/javascript; charset=utf-8"),
    "/vendor/xterm/xterm.css": ("vendor/xterm/xterm.css", "text/css; charset=utf-8"),
    "/vendor/xterm/addon-fit.js": ("vendor/xterm/addon-fit.js", "text/javascript; charset=utf-8"),
}
MAX_VENDOR_FILE_BYTES = 1024 * 1024
WINDOW_COOKIE = "scdash_term_%d"             # the window's key (stage 4b-C), named after the port
SURROGATES = re.compile("[\ud800-\udfff]")   # a lone surrogate: a code point UTF-8 cannot encode

COMMON_HEADERS = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
)
PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# A page that stands alone: no fetch, stream, form or base address, and nobody frames it, whatever its
# own <meta> says. That one holds the rest, with the hashes of its script and its style, which only
# the build knows. A browser enforces both.
PAGE_ALONE_CSP = "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"


def page_csp(nonce=None):
    """The page's policy: PAGE_CSP as it is, or with `nonce` (stage 4b-C, the terminal on) also
    allowing the `<style>` elements that carry it, which xterm.js makes from script (stage D stamps
    the nonce on them). Never 'unsafe-inline'."""
    if not nonce:
        return PAGE_CSP
    return PAGE_CSP.replace("style-src 'self';", "style-src 'self' 'nonce-%s';" % nonce, 1)


METHODS = ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS")
FETCH_SITES = ("same-origin", "none")        # the only Sec-Fetch-Site values any route accepts
LENGTH_RE = re.compile(r"[0-9]{1,9}")        # ASCII digits only: str.isdigit() takes "²" too
# T444: after a refusal made before the body is read (413, and the guard's 403 and 415), the
# declared body is read and dropped (`Handler._drain_refused`) up to this
# many bytes and for at most this long, and never past the request's deadline.
REFUSED_DRAIN_BYTES = 1 << 20                # 1 MiB, 16 times MAX_BODY
REFUSED_DRAIN_SECONDS = 1.0
HEAD_END = re.compile(rb"\n\r?\n")           # the empty line that ends a request head
ACCEPT_BATCH = 16                            # connections taken per turn, before the waiting ones are read
FAULT_REPORT_SECONDS = 60.0                  # a front-end fault that repeats: one log line this often at most
FAULT_FULL_AGAIN_SECONDS = 3600.0            # the same fault in full again at most this often
MAX_FAULT_KINDS = 50                         # distinct faults remembered for that


class Guard:
    """What a route asks of a request beyond the checks every request gets (Host, Sec-Fetch-Site,
    the deadline)."""

    def __init__(self, name, token_header=False, same_origin=False, origin=False, json_body=False, window=False):
        self.name = name
        self.token_header = token_header      # the token in the X-SCDash-Token header
        self.same_origin = same_origin        # Sec-Fetch-Site: same-origin must be present
        self.origin = origin                  # Origin must be this server
        self.json_body = json_body            # a JSON object body, application/json
        self.window = window                  # the window's key as a cookie (stage 4b-C, `Server.window_ok`)

    def __repr__(self):
        return "Guard(%s)" % self.name


READ = Guard("read")
CHANGE = Guard("change", token_header=True, origin=True, json_body=True)
PRIVATE = Guard("private read", token_header=True, same_origin=True)
# Stage 4b-C: the terminal's routes, which only the dashboard's own window may reach.
WINDOW_PRIVATE = Guard("private read, window", token_header=True, same_origin=True, window=True)
WINDOW_CHANGE = Guard("change, window", token_header=True, origin=True, json_body=True, window=True)


def encodable(text):
    """`text`, with every lone surrogate replaced by U+FFFD, so that it always encodes as UTF-8.
    Text from a JSON file or a request body can hold one ("\\ud800" is valid JSON); written out
    with ensure_ascii=False it would raise UnicodeEncodeError at the first encode (stage 3 review).
    The usual case, text with none, costs one encode."""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return SURROGATES.sub("\ufffd", text)


MAX_DEPTH = 64          # nesting `scrub` and `_finite` walk; what is deeper becomes None


def json_depth_over(obj, limit):
    """Is `obj` nested deeper than `limit` (a dict or list counts one level)? Without recursion,
    so a value of any depth can be looked at: json.loads takes about 2,900 levels on Python 3.12
    and a recursive walk fails near 1,000 (the wiring review, finding A)."""
    stack = [(obj, 0)]
    while stack:
        x, d = stack.pop()
        if isinstance(x, (dict, list, tuple)):
            if d >= limit:
                return True
            stack.extend((v, d + 1) for v in (x.values() if isinstance(x, dict) else x))
    return False


def scrub(obj, _depth=0):
    """Every string in a JSON-like object, keys too, through `encodable`. A value nested deeper
    than MAX_DEPTH becomes None: this never raises RecursionError. Text that may be that deep (a
    file) is looked at with `json_depth_over` first, and what is dropped is logged there."""
    if isinstance(obj, str):
        return encodable(obj)
    if _depth >= MAX_DEPTH and isinstance(obj, (dict, list, tuple)):
        return None
    if isinstance(obj, dict):
        return {encodable(k) if isinstance(k, str) else k: scrub(v, _depth + 1) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [scrub(v, _depth + 1) for v in obj]
    return obj


def _finite(obj, _depth=0):
    """`obj` with every number that is not finite replaced by None (JSON has no NaN), and what is
    nested deeper than MAX_DEPTH too."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if _depth >= MAX_DEPTH and isinstance(obj, (dict, list, tuple)):
        return None
    if isinstance(obj, dict):
        return {k: _finite(v, _depth + 1) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_finite(v, _depth + 1) for v in obj]
    return obj


def json_text(obj, ensure_ascii=False, **kw):
    """json.dumps for everything the dashboard writes or sends: text that UTF-8 can always encode
    and a browser can always parse. A NaN or an infinity (json.loads takes "NaN" from a file)
    becomes null instead of the invalid `NaN`, and a lone surrogate becomes U+FFFD. The usual
    case costs one dumps and one encode."""
    try:
        text = json.dumps(obj, ensure_ascii=ensure_ascii, allow_nan=False, **kw)
    except ValueError:
        text = json.dumps(_finite(obj), ensure_ascii=ensure_ascii, allow_nan=False, **kw)
    return encodable(text)


def _plain(path, folder=False):
    """Is `path` a plain file (or, with `folder`, a plain folder): no junction, no symbolic link,
    no other reparse point, and for a file a single link? Looked at with lstat, which follows
    nothing. A hard link is no reparse point, but its data can live anywhere on the volume, the
    data folder's run.json (with the token) included: a file with more than one name is not
    plain (the wiring review, finding K)."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    if folder:
        return stat.S_ISDIR(st.st_mode)
    return stat.S_ISREG(st.st_mode) and st.st_nlink == 1


def rig_files(web_dir):
    """The rig reference's files actually in web_dir/rig/, as (table, left_out): the table maps a
    request path to (file under web_dir, content type), the same shape as FILES; left_out names
    what was there and is not served, and why. See RIG_IMAGE_RE above for the rule. The folder
    is looked at here only: the server builds its table once, when it is made, so a request
    never reaches the file system, and a card regeneration that adds or renames an image needs a
    restart of the service before the new name is served. (A changed file under a name already
    served is read fresh on its next request.)"""
    folder = os.path.join(str(web_dir), RIG_DIR)
    table, left_out, images = {}, [], []
    if not os.path.lexists(folder):
        return table, left_out
    if not _plain(folder, folder=True):
        return table, ["%s/ (a junction, a link or not a folder: nothing in it is served)" % RIG_DIR]
    try:
        with os.scandir(folder) as it:
            for n, entry in enumerate(it):
                if n >= RIG_SCAN_MAX:
                    left_out.append("(more than %d entries: the rest not looked at)" % RIG_SCAN_MAX)
                    break
                name = entry.name
                if name.startswith(".") and name != ".png":
                    # The generator keeps a .gitattributes beside its files. A dot-file is never
                    # served (the rule takes no leading dot), and it belongs there, so it is not
                    # reported either: a warning at every start would bury the ones that matter.
                    continue
                is_data = name == RIG_DATA
                if not is_data and not RIG_IMAGE_RE.fullmatch(name):
                    left_out.append("%r (not a name the rule takes)" % name[:60])
                    continue
                path = os.path.join(folder, name)
                if not _plain(path):
                    left_out.append("%r (a junction, a link, a hard link or not a plain file)" % name)
                    continue
                try:
                    size = os.lstat(path).st_size
                except OSError:
                    continue
                if size > config.MAX_RIG_FILE_BYTES:
                    left_out.append("%r (larger than %d KB)" % (name, config.MAX_RIG_FILE_BYTES // 1024))
                    continue
                if is_data:
                    table["/%s/%s" % (RIG_DIR, name)] = ("%s/%s" % (RIG_DIR, name), "application/json; charset=utf-8")
                else:
                    images.append(name)
    except OSError:
        return {}, ["%s/ (could not be listed)" % RIG_DIR]
    images.sort()
    for name in images[config.MAX_RIG_IMAGES:]:
        left_out.append("%r (more than %d images)" % (name, config.MAX_RIG_IMAGES))
    for name in images[:config.MAX_RIG_IMAGES]:
        table["/%s/%s" % (RIG_DIR, name)] = ("%s/%s" % (RIG_DIR, name), "image/png")
    return table, left_out


def error_key(exc_info=None):
    """What makes two failures the same one: the exception's type and the file and line it was
    raised at, never its message or the traceback's text, which can name a new temporary file
    each time (a save that failed every 10 s logged a full traceback every time: stage 2 review).
    Reads no source file."""
    etype, _, tb = exc_info or sys.exc_info()
    where = ("", 0)
    for frame, lineno in traceback.walk_tb(tb):
        where = (frame.f_code.co_filename, lineno)
    return (getattr(etype, "__name__", repr(etype)),) + where


def remember(kinds, key, now, again, cap):
    """True when the failure `key` is to be logged in full now: never seen, or last logged in full
    `again` seconds ago or more. `kinds` (an OrderedDict, key -> time) keeps at most `cap`."""
    last = kinds.get(key)
    if last is not None and now - last < again:
        return False
    kinds[key] = now
    kinds.move_to_end(key)
    while len(kinds) > cap:
        kinds.popitem(last=False)
    return True


class Refused(Exception):
    """A request refused with `status`. `unread` (T444): the bytes of a declared body the guard
    did not read, which the worker drains after its answer (`Handler._drain_refused`)."""

    def __init__(self, status, reason, unread=0):
        super().__init__(reason)
        self.status = status
        self.reason = reason
        self.unread = unread


class _KeyTwice(ValueError):
    """A request body's JSON object that names a key twice (`_no_key_twice`)."""


def _no_key_twice(pairs):
    """`json.loads`' object_pairs_hook for a request body: the object as a dict, or _KeyTwice when
    it names a key twice. Plain `json.loads` keeps the last copy and drops the first unseen, so
    {"group": "goods", "group": "crafts"} would pass as the second (stage FW1)."""
    out = dict(pairs)
    if len(out) != len(pairs):
        raise _KeyTwice()
    return out


class Request:
    """What a route handler gets."""

    def __init__(self, method, path, query, headers, body, client):
        self.method = method
        self.path = path
        self.query = query        # {name: [values]}
        self.headers = headers
        self.json = body          # the parsed JSON object, for CHANGE routes; else None
        self.client = client


# ---------------------------------------------------------------------------- event streams

class Hub:
    """One event stream: the latest payload, and every page connected to it.

    `publish(text)` replaces the payload (a JSON string with no line breaks); each page gets the
    newest one, at most once per `min_interval` seconds, so a burst is merged into its last
    state. A page that connects gets the current payload at once. `max_clients` caps this stream
    alone, so one stream's reconnects cannot crowd out another's pages.

    `stalled` (optional, called with no lock held, from each page's thread): True while what makes
    the payloads has stopped (the service's main loop is not turning, T141). The keepalives come
    from each page's own thread here, so without it a hung loop looked live for as long as the
    server ran. While it says True, a stream ends within a second (no keepalive, no payload after
    it) and a new one is refused with 503 before anything is written: a page that reconnects gets
    neither a keepalive nor the stale payload, the two things that take its "no connection" banner
    down, so it stays offline until the loop turns again instead of flapping every ~38 s. A
    `stalled` that raises counts as False (as before T141).

    Side events (T658 stage S2): `publish_side(name, text)` keeps the newest `text` per `name` (the
    stats panel's `stats`, once a second). A page's thread writes each name whose text is newer than
    the one it last wrote to that page, as `event: <name>` / `data: <text>` with no `id:` line, as soon
    as it wakes (within a few milliseconds of the publish; the state's `min_interval` does not apply).
    None is written at a connect: a page gets the next one. A side write is not a write for the
    keepalive's clock and is not counted in `sent` (`side_sent` counts them, all pages together), so
    the state stream's own rules (T141) are untouched; while stalled, a stream ends before any side
    event, as before any state. Only this class's `serve` delivers them (the terminal's `ByteStream`
    has its own serve and sends none)."""

    STALLED = "the service's main loop is not turning: try again in a moment"
    SIDE_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}\Z")   # a side event's name: plain lower-case words

    def __init__(self, event="state", min_interval=0.5, keepalive=15.0, retry_ms=3000, max_clients=4,
                 stalled=None):
        self.event = event
        self.min_interval = min_interval
        self.keepalive = keepalive
        self.retry_ms = retry_ms
        self.max_clients = max_clients
        self.stalled = stalled
        self.ended_stalled = 0                 # streams ended or refused while stalled (for tests and status)
        self._cond = threading.Condition()
        self._payload = None
        self._version = 0
        self._clients = 0
        self._closed = False
        self.sent = 0                          # messages written, all pages together (for tests)
        self._side = {}                        # T658 stage S2: name -> (seq, text), the newest per name
        self._side_seq = 0                     # bumped by every publish_side
        self.side_sent = 0                     # side events written, all pages together (for tests and status)

    @property
    def clients(self):
        return self._clients

    @property
    def latest(self):
        return self._payload

    @property
    def version(self):
        return self._version

    def publish(self, text):
        if "\n" in text or "\r" in text:
            raise ValueError("an event payload must be one line")
        text = encodable(text)                 # each page's thread encodes it: it must never raise there
        with self._cond:
            self._payload = text
            self._version += 1
            self._cond.notify_all()

    def publish_side(self, name, text):
        """T658 stage S2: replace the side event `name`'s text (one line, as `publish` takes). `name` is
        plain lower-case words (SIDE_NAME), never the stream's own event or `keepalive`, so a side event
        can never be read as either. Raises ValueError as `publish` does."""
        if not isinstance(name, str) or not self.SIDE_NAME.match(name) or name in (self.event, "keepalive"):
            raise ValueError("a side event's name must be plain lower-case words, not %r" % (name,))
        if not isinstance(text, str) or "\n" in text or "\r" in text:
            raise ValueError("an event payload must be one line")
        text = encodable(text)                 # each page's thread encodes it: it must never raise there
        with self._cond:
            self._side_seq += 1
            self._side[name] = (self._side_seq, text)
            self._cond.notify_all()

    def close(self):
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def _is_stalled(self):
        if self.stalled is None:
            return False
        try:
            return bool(self.stalled())
        except Exception:                      # noqa: BLE001 - a fault in the check never ends a stream
            return False

    def _join(self):
        stalled = self._is_stalled()
        with self._cond:
            if self._closed:
                raise Refused(503, "shutting down")
            if stalled:
                self.ended_stalled += 1
                raise Refused(503, self.STALLED)
            if self._clients >= self.max_clients:
                raise Refused(503, "too many pages connected")
            self._clients += 1

    def _leave(self):
        with self._cond:
            self._clients -= 1

    def keepalive_event(self):
        """The keepalive: a real event (`event: keepalive`), not a comment, so a page can tell a
        quiet service from a hung one. Its data is the interval in seconds. Sent after `retry:`
        when a page connects, then whenever nothing was written for `keepalive` seconds."""
        return b"event: keepalive\ndata: %s\n\n" % ("%g" % self.keepalive).encode("ascii")

    def serve(self, handler):
        """Runs in the page's own request thread until the page goes away or the hub closes."""
        self._join()
        try:
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
            for k, v in COMMON_HEADERS:
                handler.send_header(k, v)
            handler.end_headers()
            w = handler.wfile
            w.write(b"retry: %d\n\n" % self.retry_ms + self.keepalive_event())
            w.flush()
            sock = handler.connection
            last_v, last_send = 0, 0.0
            last_write = time.monotonic()
            with self._cond:
                last_side = self._side_seq      # T658 stage S2: no side event at a connect, only newer ones
            while True:
                with self._cond:
                    now = time.monotonic()
                    due = self._version != last_v and now - last_send >= self.min_interval
                    side_due = self._side_seq != last_side
                    if not due and not side_due and not self._closed:
                        wait = 1.0
                        if self._version != last_v:
                            wait = min(wait, self.min_interval - (now - last_send))
                        self._cond.wait(max(0.01, min(wait, self.keepalive - (now - last_write))))
                        now = time.monotonic()
                        due = self._version != last_v and now - last_send >= self.min_interval
                        side_due = self._side_seq != last_side
                    if self._closed:
                        return
                    payload, v = (self._payload, self._version) if due else (None, None)
                    sides = []
                    if side_due:                        # each name newer than this page's last, its newest text
                        sides = [(name, text) for name, (seq, text) in self._side.items() if seq > last_side]
                        last_side = self._side_seq
                if self._is_stalled():                  # looked at least once a second (the wait's bound)
                    with self._cond:
                        self.ended_stalled += 1
                    return                              # ended: nothing more, not even a keepalive
                if payload is not None:
                    w.write(b"id: %d\nevent: %s\ndata: %s\n\n" % (v, self.event.encode(), payload.encode("utf-8")))
                    w.flush()
                    with self._cond:                # one thread per page counts here
                        self.sent += 1
                    last_v, last_send, last_write = v, now, now
                elif now - last_write >= self.keepalive:
                    w.write(self.keepalive_event())
                    w.flush()
                    last_write = now
                if sides:                               # T658 stage S2: after the state or the keepalive;
                    w.write(b"".join(b"event: %s\ndata: %s\n\n" % (name.encode("ascii"), text.encode("utf-8"))
                                     for name, text in sides))
                    w.flush()                           # not a write for the keepalive's clock, not in `sent`
                    with self._cond:
                        self.side_sent += len(sides)
                if _peer_closed(sock):
                    return
        except OSError:
            return                              # the page went away mid-write: nothing to do
        finally:
            self._leave()


def _peer_closed(sock):
    """Has the page closed its end? A readable socket with nothing to read is a closed one."""
    try:
        r, _, _ = select.select([sock], [], [], 0)
        if not r:
            return False
        return sock.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


class ByteStream(Hub):
    """The terminal's output (stage 4b-B; dashboard/STATE.md, "The terminal"): every byte in order,
    a status beside it, one reader at a time.

    `Hub.publish()` keeps only the newest payload, right for a state and wrong for a terminal; this
    keeps bytes. `feed(data)` appends: the first HEAD_BYTES of the run (the head, where a program
    sets its terminal modes) and the last `replay_bytes` of it (the tail, in whole pieces of at most
    PIECE_BYTES; the oldest piece goes once the rest still holds `replay_bytes`). A piece smaller
    than JOIN_BYTES takes the next bytes fed, so every piece but the newest holds at least that
    much: the bound on what is kept is one in memory as well as in bytes, whatever size the pieces
    come in (T065 F4: 262,144 one-byte pieces were 25.8 MB for 256 KB). It never blocks and never
    waits for a reader: it takes this stream's lock and no other, so the terminal's reader thread
    can call it. `set_status(obj)` replaces the status (one JSON line); `new_run()` empties what is
    kept and starts the byte offset again at 0.

    `serve()` sends, in the event-stream format of the state stream: `retry:` and a keepalive; the
    status; `reset` (`{"cut": ...}`); the kept output as `out` events (base64 of at most PIECE_BYTES
    each, `id:` the byte offset after them; the head, then the tail, and `cut` true when bytes were
    dropped between them); `live`; then each new piece as it comes, the status at each change
    (after the bytes fed before it), a keepalive after `keepalive` seconds of silence. A new run
    and a reader that fell behind what is kept (the tail starts past the head and past the reader)
    get `reset`, the kept output and `live` again. A reader behind the tail's start while the head
    still holds what it has not had is sent that from the head, with no reset (T065 F1: it used to
    be sent the tail only, the bytes between lost). Every write happens outside the lock, in the
    page's own request thread; one that fails ends that reader only.

    One reader: a new one takes the stream at once (`max_clients` is not 1, so a reloading page is
    never refused while the old connection is noticed), and the old one's loop sends `taken` on its
    next turn and ends. `on_attach()` is called when a reader attaches and `on_idle()` when the
    newest one has gone (the ones it displaced do not count), both from the reader's thread and
    outside the lock, so two readers' calls can come in either order: an owner that must know
    asks `attached`. An exception in one is passed over (it must not end the stream), logged by
    its type once per callback when `log` is given. `close()` ends every reader.

    Stage 4b-C (the window's key): `admit(handler)`, when set, is asked again at the attach, under
    the lock, so a request let in with a key that was replaced meanwhile never becomes a reader;
    `end_readers()` ends every reader attached now, with no last event, and the stream goes on.

    Stage S4 (the terminal's switch): `set_gate(False)` closes the stream: a new request is refused
    with 503 "the terminal is off" before any header (`_join`), the gate is looked at again under
    the lock when a reader attaches (beside `admit`, so a request that joined just before it closed
    never becomes a reader), and the readers attached now end, with no last event. Open is the
    default, so a stream made alone behaves as before."""

    HEAD_BYTES = 16 * 1024
    PIECE_BYTES = 48 * 1024
    JOIN_BYTES = 4 * 1024

    def __init__(self, replay_bytes=256 * 1024, keepalive=15.0, retry_ms=3000, on_attach=None, on_idle=None,
                 log=None):
        super().__init__(event="out", min_interval=0.0, keepalive=keepalive, retry_ms=retry_ms, max_clients=4)
        self.replay_bytes = int(replay_bytes)
        self.on_attach = on_attach
        self.on_idle = on_idle
        self.log = log
        self._failed_calls = set()             # the callbacks whose fault was logged (once each)
        self._head = bytearray()
        self._tail = deque()                   # (offset, bytearray): whole pieces, oldest first
        self._tail_bytes = 0
        self._end = 0                          # the byte offset after the last byte fed
        self._run = 0                          # bumped by new_run()
        self._status = None                    # one JSON line
        self._status_v = 0
        self._reader = 0                       # the newest reader's number; 0 when none is attached
        self._readers = 0                      # numbers handed out
        # Stage 4b-C: `admit(handler)` is asked again when a reader attaches, under the lock (the
        # window's key, which may have been replaced since the guard let the request in); a no or a
        # fault ends that request before it is a reader. `end_readers()` bumps `_ends`.
        self.admit = None
        self._ends = 0
        self._gate = True                      # stage S4: closed while the terminal's switch is off

    def set_gate(self, open_):
        """Stage S4: open or close the stream. The flag is written before the lock is taken, so an
        attach under way on another thread (holding the lock while `admit` runs) sees it when it
        looks; closing then ends the readers attached now, as `end_readers()` does."""
        self._gate = bool(open_)
        with self._cond:
            if not self._gate:
                self._ends += 1
            self._cond.notify_all()

    @property
    def gate(self):
        return self._gate

    def _join(self):
        """Hub's join, and the gate (stage S4): refused before any header while it is closed."""
        with self._cond:                       # a Condition's lock is reentrant: Hub._join takes it again
            if not self._closed and not self._gate:
                raise Refused(503, "the terminal is off")
            super()._join()

    def end_readers(self):
        """Stage 4b-C: every reader attached now ends at once, with no last event (a window entered
        and its key replaced the one they were let in with). The stream goes on; `on_idle` is told
        as for a reader that went."""
        with self._cond:
            self._ends += 1
            self._cond.notify_all()

    def publish(self, text):
        raise TypeError("a ByteStream is fed with feed() and set_status(), not publish()")

    @property
    def attached(self):
        """Is a reader attached (the newest one, not yet gone)?"""
        return self._reader != 0

    @property
    def offset(self):
        return self._end

    def kept(self):
        """(head bytes, tail bytes, cut): what a reader that connects now would be sent."""
        with self._cond:
            head, pieces, cut = self._kept()
        return head, b"".join(pieces), cut

    def feed(self, data, run=None):
        """Append `data`. With `run` (what `new_run()` returned), only while that run is the
        stream's: a late piece of a run that was replaced is dropped here, under the lock."""
        data = bytes(data)
        if not data:
            return
        with self._cond:
            if run is not None and run != self._run:
                return
            if len(self._head) < self.HEAD_BYTES:
                self._head += data[:self.HEAD_BYTES - len(self._head)]
            joined = 0
            if self._tail and len(self._tail[-1][1]) < self.JOIN_BYTES:
                last = self._tail[-1][1]               # a small newest piece takes what fits of this one
                joined = min(len(data), self.JOIN_BYTES - len(last))
                last.extend(data[:joined])
                self._end += joined
                self._tail_bytes += joined
            for i in range(joined, len(data), self.PIECE_BYTES):
                piece = bytearray(data[i:i + self.PIECE_BYTES])
                self._tail.append((self._end, piece))
                self._end += len(piece)
                self._tail_bytes += len(piece)
            while len(self._tail) > 1 and self._tail_bytes - len(self._tail[0][1]) >= self.replay_bytes:
                self._tail_bytes -= len(self._tail.popleft()[1])
            self._cond.notify_all()

    def set_status(self, obj):
        text = encodable(json_text(obj, separators=(",", ":")))
        with self._cond:
            self._status = text
            self._status_v += 1
            self._cond.notify_all()

    def new_run(self):
        with self._cond:
            self._head = bytearray()
            self._tail.clear()
            self._tail_bytes = 0
            self._end = 0
            self._run += 1
            self._cond.notify_all()
            return self._run

    def _tail_start(self):
        return self._tail[0][0] if self._tail else self._end

    def _kept(self):
        """Under the lock: (head, [tail pieces], cut). When nothing was dropped between the head and
        the tail, the head is the run's start and the pieces carry on from its end."""
        head = bytes(self._head)
        start = self._tail_start()
        cut = start > len(head)
        pieces = [bytes(d) if off >= len(head) else bytes(d[len(head) - off:]) for off, d in self._tail
                  if off + len(d) > len(head)]
        return head, pieces, cut

    def _since(self, pos):
        """Under the lock: the bytes after offset `pos`, copied (the newest piece can grow once the
        lock is let go). Called only when the reader is not behind what is kept, so a `pos` before
        the tail's start lies in the head, which holds the bytes up to the tail (T065 F1). The tail
        is walked from its newest piece, so a turn costs what it sends, not the whole tail (F4)."""
        out = []
        for off, d in reversed(self._tail):
            if off + len(d) <= pos:
                break
            out.append(bytes(d[pos - off:]) if off < pos else bytes(d))
            if off <= pos:
                break
        out.reverse()
        start = self._tail_start()
        if pos < start:
            out.insert(0, bytes(self._head[pos:start]))
        return out

    def _event(self, kind, data):
        return b"event: %s\ndata: %s\n\n" % (kind, data)

    def _out(self, pieces, end):
        """`out` events for `pieces`, which end at offset `end`: at most PIECE_BYTES each."""
        data = b"".join(pieces)
        events, start = [], end - len(data)
        for i in range(0, len(data), self.PIECE_BYTES):
            chunk = data[i:i + self.PIECE_BYTES]
            events.append(b"id: %d\nevent: out\ndata: %s\n\n" % (start + i + len(chunk), base64.b64encode(chunk)))
        return events

    def _call(self, fn, name):
        if fn is not None:
            try:
                fn()
            except Exception as e:                 # noqa: BLE001 - the owner's fault must not end the stream
                with self._cond:
                    first = name not in self._failed_calls
                    self._failed_calls.add(name)
                if first and self.log is not None:  # once: a fault that repeats would fill the log at every reload
                    self.log.warning("terminal stream: the owner's %s callback failed (%s); the stream goes on",
                                     name, type(e).__name__)

    def serve(self, handler):
        """Runs in the page's own request thread until the page goes away, a newer reader takes the
        stream, or the stream closes."""
        self._join()
        me = 0
        try:
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
            for k, v in COMMON_HEADERS:
                handler.send_header(k, v)
            handler.end_headers()
            w = handler.wfile
            w.write(b"retry: %d\n\n" % self.retry_ms + self.keepalive_event())
            w.flush()
            with self._cond:
                if self.admit is not None:          # stage 4b-C: the key it came in with is still the one
                    try:
                        admitted = bool(self.admit(handler))
                    except Exception:               # noqa: BLE001 - a fault while checking is a no
                        admitted = False
                    if not admitted:
                        return
                if not self._gate:                  # stage S4: switched off since this request joined
                    return
                self._readers += 1
                me = self._reader = self._readers
                ends = self._ends                  # stage 4b-C: end_readers() since then ends this reader
                self._cond.notify_all()           # the reader it displaces sends `taken` on its next turn
            self._call(self.on_attach, "attach")
            sock = handler.connection
            run, pos, status_v = None, 0, -1
            last_write = time.monotonic()
            while True:
                out = []
                with self._cond:
                    while True:
                        if self._closed or self._reader != me or self._ends != ends:
                            break
                        behind = self._tail_start() > len(self._head) and pos < self._tail_start()
                        if run != self._run or behind or pos < self._end or status_v != self._status_v:
                            break
                        left = self.keepalive - (time.monotonic() - last_write)
                        if left <= 0:
                            break
                        self._cond.wait(min(1.0, left))
                        if _peer_closed(sock):
                            return
                    if self._closed or self._ends != ends:   # closed, or ended by end_readers() (stage 4b-C)
                        return
                    if self._reader != me:
                        out.append(self._event(b"taken", b"{}"))
                    else:
                        status = self._status.encode("utf-8") if status_v != self._status_v and self._status else None
                        status_v = self._status_v
                        behind = self._tail_start() > len(self._head) and pos < self._tail_start()
                        if run != self._run or behind:
                            head, pieces, cut = self._kept()
                            if status is not None:
                                out.append(self._event(b"status", status))
                            out.append(self._event(b"reset", b'{"cut":true}' if cut else b'{"cut":false}'))
                            out += self._out([head], len(head))
                            out += self._out(pieces, self._end)
                            out.append(self._event(b"live", b"{}"))
                            run, pos = self._run, self._end
                        else:
                            if pos < self._end:
                                out += self._out(self._since(pos), self._end)
                                pos = self._end
                            if status is not None:
                                out.append(self._event(b"status", status))
                if out:
                    w.write(b"".join(out))
                    w.flush()
                    with self._cond:
                        self.sent += 1
                    if out[0].startswith(b"event: taken"):
                        return
                else:
                    w.write(self.keepalive_event())
                    w.flush()
                last_write = time.monotonic()
                if _peer_closed(sock):
                    return
        except OSError:
            return                                  # the page went away mid-write: that reader only
        finally:
            idle = False
            with self._cond:
                if me and self._reader == me:
                    self._reader = 0
                    idle = True
            self._leave()
            if idle:
                self._call(self.on_idle, "idle")


# ---------------------------------------------------------------------------- the deadline

class _Deadlines:
    """Cuts a connection whose request (a changing request's body, once a worker has it) has not
    fully arrived within its deadline: 5 s after the connection came in, head included.

    The socket timeout only bounds each read, so a client sending a byte every few seconds could
    hold a worker slot forever. One thread watches the open requests; it sleeps until the
    earliest deadline and not at all while nothing is pending."""

    def __init__(self):
        self._cond = threading.Condition()
        self._pending = {}                      # handler -> deadline (monotonic)
        self._closed = False
        self._thread = threading.Thread(target=self._run, name="scdash-deadlines", daemon=True)
        self._thread.start()

    def watch(self, handler, seconds):
        with self._cond:
            self._pending[handler] = time.monotonic() + seconds
            self._cond.notify()

    def done(self, handler):
        with self._cond:
            self._pending.pop(handler, None)

    def close(self):
        with self._cond:
            self._closed = True
            self._cond.notify()

    def _run(self):
        while True:
            with self._cond:
                if self._closed:
                    return
                if not self._pending:
                    self._cond.wait()
                    continue
                now = time.monotonic()
                late = [h for h, t in self._pending.items() if t <= now]
                for h in late:
                    del self._pending[h]
                if not late:
                    self._cond.wait(min(self._pending.values()) - now)
                    continue
            for h in late:
                h.expired = True
                try:
                    h.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


# ---------------------------------------------------------------------------- the front end

class _Waiting:
    """A connection whose request head is still arriving."""

    __slots__ = ("sock", "addr", "buf", "nl", "lines", "first_by", "head_by")

    def __init__(self, sock, addr, now):
        self.sock = sock
        self.addr = addr
        self.buf = bytearray()
        self.nl = -1                              # where the request line ends, once it has
        self.lines = 0                            # line breaks so far
        self.first_by = now + config.FIRST_BYTE_TIMEOUT
        self.head_by = now + config.REQUEST_TIMEOUT

    @property
    def due(self):
        return self.head_by if self.buf else min(self.first_by, self.head_by)


class _FrontEnd:
    """The listening socket and every connection whose request head has not fully arrived.

    One thread reads them all without blocking, so a connection that sends nothing, trickles, or
    sends far too much takes no worker. A complete head within its limits and with a right Host
    goes, with whatever followed it, to a thread of its own: at most MAX_CONNECTIONS at once, the
    worker slots. Over that the request gets a 503 here."""

    def __init__(self, app, sock, poll_interval):
        self.app = app
        self.socket = sock                        # the listening socket
        self.poll_interval = poll_interval        # how soon stop() is noticed; each wake-up costs a little
        self._sel = selectors.DefaultSelector()
        self._waiting = {}                        # socket -> _Waiting, oldest first
        self._slots = threading.BoundedSemaphore(config.MAX_CONNECTIONS)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="scdash-http", daemon=True)
        self._faults = 0                          # failed turns counted and not yet reported
        self._fault_reported = None               # when the last report went to the log
        self._last_fault = ""
        self._fault_kinds = OrderedDict()         # error_key -> when it was last logged in full

    def start(self):
        self._sel.register(self.socket, selectors.EVENT_READ, None)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(5)

    def alive(self):
        return self._thread.is_alive()

    def _run(self):
        try:
            while not self._stop.is_set():
                try:
                    self._turn()
                except Exception:                 # noqa: BLE001 - one connection must not stop the server
                    self._fault()
                    self._stop.wait(0.05)
                # The count of repeats goes out on this timer, every turn looked at (at most
                # poll_interval apart), not only when the next fault comes (stage 2 review).
                if self._faults and time.monotonic() - self._fault_reported >= FAULT_REPORT_SECONDS:
                    self._fault_summary(time.monotonic())
        finally:
            if self._faults:
                self._fault_summary(time.monotonic())
            for w in list(self._waiting.values()):
                self._drop(w)
            self._sel.close()
            self.socket.close()

    def _fault(self):
        """A failed turn, logged at WARNING so that it shows in the file log. A fault of a kind
        not logged in full in the last FAULT_FULL_AGAIN_SECONDS (by `error_key`: its type and
        where it was raised) is logged in full at once, even while another one's repeats are being
        counted; a repeat is counted, and the count goes out from `_run` at most every
        FAULT_REPORT_SECONDS. So a fault that repeats every turn cannot fill the log, and one
        that differs is never held back behind it."""
        now = time.monotonic()
        self._last_fault = traceback.format_exc().rstrip()
        if remember(self._fault_kinds, error_key(), now, FAULT_FULL_AGAIN_SECONDS, MAX_FAULT_KINDS):
            if self._faults:
                self._fault_summary(now)          # the repeats counted so far come first
            self._fault_reported = now
            self.app.log_warning("web server front end failed (carrying on):\n%s" % self._last_fault)
            return
        if self._fault_reported is None:
            self._fault_reported = now
        self._faults += 1

    def _fault_summary(self, now):
        self.app.log_warning("web server front end failed %d more time(s) in the last %.0f s; the last: %r"
                             % (self._faults, now - (self._fault_reported or now),
                                (self._last_fault.splitlines() or [""])[-1][:200]))
        self._faults, self._fault_reported = 0, now

    def _turn(self):
        timeout = self.poll_interval
        if self._waiting:
            soonest = min(w.due for w in self._waiting.values())
            timeout = max(0.0, min(timeout, soonest - time.monotonic()))
        accept = False
        for key, _ in self._sel.select(timeout):
            if key.data is None:
                accept = True
            else:
                self._read(key.data)
        if accept:
            self._accept()
        now = time.monotonic()
        for w in [w for w in self._waiting.values() if w.due <= now]:
            self._drop(w)                          # silent for a second, or no whole head in 5 s

    def _accept(self):
        for _ in range(ACCEPT_BATCH):
            try:
                sock, addr = self.socket.accept()
            except (BlockingIOError, InterruptedError):
                return
            except (ConnectionResetError, ConnectionAbortedError):
                continue                           # gone before it was taken
            sock.setblocking(False)
            if len(self._waiting) >= config.MAX_WAITING:
                self._drop(next(iter(self._waiting.values())))      # the oldest
            w = _Waiting(sock, addr, time.monotonic())
            self._waiting[sock] = w
            self._sel.register(sock, selectors.EVENT_READ, w)
            self._read(w)                          # a client's head is often there already

    def _read(self, w):
        try:
            chunk = w.sock.recv(min(config.MAX_HEAD - len(w.buf), 8192))
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self._drop(w)
            return
        if not chunk:
            self._drop(w)                          # closed before its head was in
            return
        old = len(w.buf)
        w.buf += chunk
        w.lines += chunk.count(b"\n")
        if w.nl < 0:
            w.nl = w.buf.find(b"\n", old)
        m = HEAD_END.search(w.buf, max(w.nl, old - 2)) if w.nl >= 0 else None
        if m is None:
            if len(w.buf) >= config.MAX_HEAD or w.lines > config.MAX_HEADER_LINES + 1:
                self._refuse(w, 431, "request head too large")
            return
        if w.buf.count(b"\n", 0, m.end()) > config.MAX_HEADER_LINES + 2:    # the request line, the empty one
            self._refuse(w, 431, "request head too large")
            return
        self._hand_on(w, bytes(w.buf[:m.end()]))

    def _hand_on(self, w, head):
        line, _, rest = head.partition(b"\n")
        words = line.split()
        method = words[0] if words else b""
        try:
            hosts = http.client.parse_headers(io.BytesIO(rest)).get_all("Host") or []
        except Exception:                          # noqa: BLE001 - not a head the worker could read either
            hosts = []
        if not self.app.host_ok(hosts):
            self._refuse(w, 403, "wrong host", method)
            return
        if not self._slots.acquire(blocking=False):
            self._refuse(w, 503, "too many requests at once", method)
            return
        self._unwait(w)
        try:
            w.sock.setblocking(True)
            threading.Thread(target=self._work, args=(w.sock, w.addr, bytes(w.buf), w.head_by),
                             name="scdash-request", daemon=True).start()
        except Exception:
            self._slots.release()
            _close(w.sock)
            raise

    def _work(self, sock, addr, data, deadline):
        try:
            Handler(sock, addr, self, data, deadline)
        except Exception:                          # noqa: BLE001
            self.app.log_debug("request error from %s" % (addr,), exc=True)
        finally:
            _close(sock)
            self._slots.release()

    def _refuse(self, w, status, reason, method=b""):
        """Answer here and close, without a worker (the same JSON error a worker would send)."""
        self.app.count("refused")
        body = json_text({"error": reason}, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        head = ["HTTP/1.0 %d %s" % (status, http.HTTPStatus(status).phrase), "Server: " + PROGRAM,
                "Content-Type: application/json; charset=utf-8", "Content-Length: %d" % len(body),
                "Connection: close"] + ["%s: %s" % kv for kv in COMMON_HEADERS]
        data = ("\r\n".join(head) + "\r\n\r\n").encode("latin-1") + (b"" if method == b"HEAD" else body)
        try:
            w.sock.send(data)                      # a few hundred bytes: a fresh socket's buffer takes them
        except OSError:
            pass
        _drain(w.sock)
        self._unwait(w)
        _close(w.sock)

    def _unwait(self, w):
        self._waiting.pop(w.sock, None)
        try:
            self._sel.unregister(w.sock)
        except (KeyError, ValueError, OSError):
            pass

    def _drop(self, w):
        self._unwait(w)
        try:
            w.sock.close()
        except OSError:
            pass


def _drain(sock, limit=64 * 1024):
    """Read and drop what the client has already sent (up to `limit`): closing a socket with
    unread bytes resets the connection, and the client could lose the answer."""
    got = 0
    while got < limit:
        try:
            b = sock.recv(min(65536, limit - got))
        except OSError:                            # BlockingIOError: nothing more there now
            return
        if not b:
            return
        got += len(b)


def _close(sock):
    try:
        sock.shutdown(socket.SHUT_WR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


class _Prefixed(io.RawIOBase):
    """What the front end already read from the socket, then the socket itself: the worker reads
    the request as if straight from the socket."""

    def __init__(self, sock, data):
        self._sock = sock
        self._data = memoryview(data)

    def readable(self):
        return True

    def readinto(self, b):
        if self._data:
            n = min(len(b), len(self._data))
            b[:n] = self._data[:n]
            self._data = self._data[n:]
            return n
        return self._sock.recv_into(b)


class _SocketWriter(io.BufferedIOBase):
    """Writes straight to the socket (what socketserver gives a handler with no write buffer)."""

    def __init__(self, sock):
        self._sock = sock

    def writable(self):
        return True

    def write(self, b):
        self._sock.sendall(b)
        with memoryview(b) as view:
            return view.nbytes


# ---------------------------------------------------------------------------- the handler

class Handler(http.server.BaseHTTPRequestHandler):
    server_version = PROGRAM
    sys_version = ""
    timeout = config.REQUEST_TIMEOUT
    protocol_version = "HTTP/1.0"         # HTTP/1.1 would need an exact length on everything
    expired = False

    def __init__(self, sock, client_address, front, data, deadline):
        self._front_data = data           # the head and whatever came with it, already read
        self._deadline = deadline         # 5 s after the connection came in
        super().__init__(sock, client_address, front)

    def setup(self):
        self.connection = self.request
        self.connection.settimeout(self.timeout)
        self.rfile = io.BufferedReader(_Prefixed(self.connection, self._front_data))
        self.wfile = _SocketWriter(self.connection)
        self.server.app.deadlines.watch(self, max(0.0, self._deadline - time.monotonic()))

    def finish(self):
        self.server.app.deadlines.done(self)
        try:
            super().finish()
        except OSError:
            pass

    def log_message(self, fmt, *args):     # no stderr: under pythonw there is none
        pass

    def log_error(self, fmt, *args):
        self.server.app.log_debug("http: " + repr((fmt % args)[:300]))

    def send_error(self, code, message=None, explain=None):
        if not self.expired:
            self._reply(code, {"error": message or "error"})

    def _reply(self, status, obj=None, body=None, ctype="application/json; charset=utf-8", extra=()):
        if body is None:
            body = json_text(obj if obj is not None else {}, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            for k, v in COMMON_HEADERS:
                self.send_header(k, v)
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            if getattr(self, "command", None) != "HEAD":
                self.wfile.write(body)
        except OSError:
            pass
        self.close_connection = True

    def _dispatch(self):
        app = self.server.app
        if self.expired:                             # cut by the deadline: the head may be partial
            self.close_connection = True
            return
        try:
            app.check_basics(self)
            target = urlsplit(self.path)
            path = target.path
            route = app.routes.get(path)
            if route is None:
                raise Refused(404, "not found")
            if self.command not in route:
                raise Refused(405, "method not allowed")
            guard, fn = route[self.command]
            req = app.check_guard(self, guard, target)
            app.deadlines.done(self)                 # the whole request is in
            if self.expired:
                self.close_connection = True
                return
            app.count("requests")
            if isinstance(fn, Hub):
                fn.serve(self)
                self.close_connection = True
                return
            status, result = fn(req)
            if isinstance(result, tuple):           # (bytes, content type, extra headers)
                body, ctype = result[0], result[1]
                extra = result[2] if len(result) > 2 else ()
                self._reply(status, body=body, ctype=ctype, extra=extra)
            else:
                self._reply(status, result)
        except Refused as r:
            app.count("refused")
            if not self.expired:
                self._reply(r.status, {"error": r.reason})
                if r.unread > 0:
                    self._drain_refused(r.unread)
        except Exception:                            # noqa: BLE001 - one request must not stop the server
            app.log_debug("handler failed for %s %r" % (self.command, self.path[:200]), exc=True)
            if not self.expired:
                self._reply(500, {"error": "internal error"})

    def _drain_refused(self, declared):
        """T444: after the answer to a body refused unread (413, and the guard's 403 and 415, all
        raised before the body is read; `Server._unread`), end our side of the connection and read
        and drop the body, so the client reads the answer. A socket closed while its
        client's bytes are unread or still coming answers with a reset, and on Windows a reset
        that reaches the client before it has read the answer throws the answer away (seen: status
        0 for a 413 under load, 2026-12-07; dashboard/tests/test_refused_body.py).

        It ends at the first of: the `declared` length read; REFUSED_DRAIN_BYTES read; the client's
        end; a read error; REFUSED_DRAIN_SECONDS after it began; the request's deadline (the
        watcher still holds this request, so it cuts the socket at 5 s after the connection came
        in). A client that sends more than that is reset, as before. One read at a time
        (`read1`), each given what is left of the time, so a body that trickles cannot stretch
        it."""
        try:
            self.connection.shutdown(socket.SHUT_WR)    # the answer is whole: the client sees its end now
        except OSError:
            return
        left = min(declared, REFUSED_DRAIN_BYTES)
        end = time.monotonic() + REFUSED_DRAIN_SECONDS
        while left > 0 and not self.expired:
            wait = end - time.monotonic()
            if wait <= 0:
                return
            try:
                self.connection.settimeout(wait)
                got = self.rfile.read1(min(65536, left))
            except (OSError, ValueError):               # a timeout, a reset, the deadline's cut
                return
            if not got:
                return
            left -= len(got)


for _m in METHODS:
    setattr(Handler, "do_" + _m, Handler._dispatch)


class Server:
    """The dashboard's web server. `start()` binds 127.0.0.1:<port> (OSError when the port is
    taken) and serves in a thread of its own; `stop()` ends it."""

    def __init__(self, port, token, web_dir=config.WEB_DIR, page_vars=None, logger=None, poll_interval=0.5,
                 pages_dir=None):
        self.host = "127.0.0.1"
        self.port = port
        self.token = token
        self.web_dir = web_dir
        self.pages_dir = config.PAGES_DIR if pages_dir is None else pages_dir
        self.page_vars = dict(page_vars or {})
        self.logger = logger
        self.poll_interval = poll_interval  # how soon the serving thread notices stop(); each wake-up costs a little
        self.routes = {}                  # path -> {method: (guard, fn or Hub)}
        self.hubs = []
        self.requests = 0
        self.refused = 0
        self._count_lock = threading.Lock()   # the counters are bumped from the front end and the workers
        self.deadlines = None
        self._httpd = None                # the front end; `.socket` is the listening socket
        self._allowed_hosts = set()
        # Stage 4b-C: the SHA-256 (hex) of the window's key, given by the service (window.json at
        # its start, then each `enter`); None: no key, and every WINDOW_* route refuses.
        self.window_key_sha256 = None
        self.style_nonce = False          # stage 4b-C: a fresh style nonce for each page (serve_xterm)
        # Stage S4: the terminal's switch as the service last said it. False until told (fails
        # closed): a vendor file is a 404 while it is false, and the service says it at the start.
        self.terminal_on = False
        # The files served: fixed from here on (a request path is only ever looked up in it).
        rig, left_out = rig_files(web_dir)
        self.files = dict(FILES, **rig)
        if left_out:
            self.log_warning("web/%s/: %d served, left out: %s" % (
                RIG_DIR, len(rig), "; ".join(left_out[:10]) + ("; ..." if len(left_out) > 10 else "")))
        for path in self.files:
            self.route("GET", path, self._file, READ)
        self.pages = {}                   # the same for the pages that stand alone, each with and without a last slash
        for path, name in PAGES.items():
            for address in (path, path + "/"):
                self.pages[address] = name
                self.route("GET", address, self._page_alone, READ)

    # Registering ----------------------------------------------------------------------------

    def route(self, method, path, fn, guard):
        """Register `fn(request) -> (status, obj)` behind `guard` (required). `obj` is turned
        into JSON, or is a tuple (bytes, content type[, extra headers])."""
        if method not in METHODS:
            raise ValueError(method)
        if not isinstance(guard, Guard):
            raise TypeError("every route names its Guard")
        if method == "GET" and guard.json_body:
            raise ValueError("a GET route cannot take a JSON body")
        if method != "GET" and not guard.token_header:
            raise ValueError("a changing route needs the token: use CHANGE")
        self.routes.setdefault(path, {})[method] = (guard, fn)

    def stream(self, path, hub, guard):
        """Register an event stream (GET) behind `guard` (required: READ for the state, PRIVATE
        for anything only the dashboard's own page may read)."""
        if not isinstance(hub, Hub):
            raise TypeError("a stream needs a Hub")
        self.route("GET", path, hub, guard)
        self.hubs.append(hub)

    def serve_xterm(self):
        """Stage 4b-C, for stage D's terminal panel, asked for by the service in a live instance (a
        replay never: the server then answers as before, byte for byte): xterm.js's three files
        (`VENDOR_FILES`, behind READ) and a fresh style nonce in each page served. Since stage S4
        both also need the terminal's switch on (`set_terminal`): the routes are registered at the
        start whatever the switch says, and a vendor file answers 404 while it is off."""
        self.style_nonce = True
        for path, entry in VENDOR_FILES.items():
            self.files[path] = entry
            self.route("GET", path, self._file, READ)

    def set_terminal(self, on):
        """Stage S4: the terminal's switch, told by the service at the start and at each change."""
        self.terminal_on = bool(on)

    # Life -----------------------------------------------------------------------------------

    def start(self):
        self.deadlines = _Deadlines()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            # No SO_REUSEADDR: on Windows it lets a second process bind the same port.
            exclusive_address(sock)
            sock.bind((self.host, self.port))
            sock.listen(16)
            sock.setblocking(False)
        except OSError:
            sock.close()
            self.deadlines.close()
            raise
        self.port = sock.getsockname()[1]
        self._allowed_hosts = {"127.0.0.1:%d" % self.port, "localhost:%d" % self.port}
        self._httpd = _FrontEnd(self, sock, self.poll_interval)
        self._httpd.start()
        return self

    def stop(self):
        for hub in self.hubs:
            hub.close()
        if self._httpd is not None:
            self._httpd.stop()                    # its thread closes the listening socket on the way out
            self._httpd = None
        if self.deadlines is not None:
            self.deadlines.close()

    def alive(self):
        """Is the front-end thread still serving? False once it has ended, whatever ended it."""
        return self._httpd is not None and self._httpd.alive()

    def count(self, name):
        """Add one to `requests` or `refused`, under a lock: the front end and the workers both
        count, and an unguarded `+= 1` from two threads can lose one."""
        with self._count_lock:
            setattr(self, name, getattr(self, name) + 1)

    @property
    def origins(self):
        return {"http://" + h for h in self._allowed_hosts}

    # The guard ------------------------------------------------------------------------------

    def host_ok(self, hosts):
        """Exactly one Host header, and it is this server (the front end asks before a worker does)."""
        return len(hosts) == 1 and hosts[0].strip().lower() in self._allowed_hosts

    @staticmethod
    def _unread(h):
        """T444: what a refusal made before the body is read leaves unread, for the worker to
        drain after its answer (`Handler._drain_refused`): the declared length when there is
        exactly one `Content-Length` of ASCII digits (LENGTH_RE), else 0, and nothing is drained.
        So a 411, which is exactly a missing, doubled or invalid length, never drains."""
        lengths = h.headers.get_all("Content-Length") or []
        if len(lengths) == 1 and LENGTH_RE.fullmatch(lengths[0].strip()):
            return int(lengths[0].strip())
        return 0

    def check_basics(self, h):
        """What every request needs, whatever its route."""
        if not self.host_ok(h.headers.get_all("Host") or []):
            raise Refused(403, "wrong host", unread=self._unread(h))
        if not h.path.startswith("/"):
            raise Refused(400, "bad target")
        sites = h.headers.get_all("Sec-Fetch-Site") or []
        if len(sites) > 1 or (sites and sites[0].strip().lower() not in FETCH_SITES):
            raise Refused(403, "not from this page", unread=self._unread(h))
        origins = h.headers.get_all("Origin") or []      # absent is fine; if sent, it must be ours
        if len(origins) > 1 or (origins and origins[0].strip().lower() not in self.origins):
            raise Refused(403, "wrong origin", unread=self._unread(h))

    def check_guard(self, h, guard, target):
        query = parse_qs(target.query, keep_blank_values=True)
        if guard.token_header:
            tokens = h.headers.get_all(TOKEN_HEADER) or []
            if len(tokens) != 1 or not self._token_ok(tokens[0]):
                raise Refused(403, "token missing, doubled or wrong", unread=self._unread(h))
        if guard.window and not self.window_ok(h):         # stage 4b-C
            raise Refused(403, "not the dashboard window", unread=self._unread(h))
        if guard.same_origin and (h.headers.get("Sec-Fetch-Site") or "").strip().lower() != "same-origin":
            raise Refused(403, "not same-origin", unread=self._unread(h))
        if guard.origin:
            origins = h.headers.get_all("Origin") or []
            if len(origins) != 1 or origins[0].strip().lower() not in self.origins:
                raise Refused(403, "wrong origin", unread=self._unread(h))
            site = h.headers.get("Sec-Fetch-Site")
            if site is not None and site.strip().lower() != "same-origin":
                raise Refused(403, "not same-origin", unread=self._unread(h))
        body = None
        if guard.json_body:
            ctypes = h.headers.get_all("Content-Type") or []         # doubled: refused, like every other header
            if len(ctypes) != 1 or ctypes[0].split(";")[0].strip().lower() != "application/json":
                raise Refused(415, "JSON body required", unread=self._unread(h))
            lengths = h.headers.get_all("Content-Length") or []
            if len(lengths) != 1 or not LENGTH_RE.fullmatch(lengths[0].strip()):
                raise Refused(411, "length required")
            n = int(lengths[0].strip())
            if n > config.MAX_BODY:
                raise Refused(413, "body too large", unread=n)      # none of it read: drained after the answer
            raw = h.rfile.read(n) if n else b""
            if len(raw) != n:
                raise Refused(400, "body cut short")
            try:
                body = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_key_twice)
            except _KeyTwice:
                raise Refused(400, "a field is named twice") from None
            except (UnicodeDecodeError, ValueError, RecursionError):     # nested too deep: the client's mistake
                raise Refused(400, "body is not JSON") from None
            if not isinstance(body, dict):
                raise Refused(400, "body must be a JSON object")
        elif h.command not in ("GET", "HEAD"):
            raise Refused(405, "method not allowed")
        return Request(h.command, target.path, query, h.headers, body, h.client_address)

    def _token_ok(self, given):
        if not given or not self.token:
            return False
        return hmac.compare_digest(given.strip().encode("utf-8"), self.token.encode("utf-8"))

    def window_ok(self, h):
        """Stage 4b-C: does the request carry the window's key? The cookie `scdash_term_<port>`
        exactly once, over every `Cookie` header, and the SHA-256 of its value equal to
        `window_key_sha256`. Fails closed: no hash, an empty one, the name absent or twice (a pair
        with no `=` counts), or any fault while checking is a no."""
        try:
            want = self.window_key_sha256
            if not isinstance(want, str) or not want:
                return False
            name = WINDOW_COOKIE % self.port
            values = []
            for header in h.headers.get_all("Cookie") or []:
                for pair in header.split(";"):
                    k, _, v = pair.partition("=")
                    if k.strip() == name:
                        values.append(v.strip())
            if len(values) != 1:
                return False
            got = hashlib.sha256(values[0].encode("utf-8")).hexdigest()
            return hmac.compare_digest(got.encode("ascii"), want.encode("ascii"))
        except Exception:                                # noqa: BLE001 - a fault while checking is a refusal
            return False

    # The page -------------------------------------------------------------------------------

    def _file(self, req):
        name, ctype = self.files[req.path]
        path = os.path.join(str(self.web_dir), name)
        limit = None
        if name.startswith(RIG_DIR + "/"):
            # The rule the table was built by, again on each request: the folder or the file
            # turned into a junction or a link since the start is not followed, and a file that
            # grew past the bound is not sent.
            if not (_plain(os.path.join(str(self.web_dir), RIG_DIR), folder=True) and _plain(path)):
                raise Refused(404, "not found")
            limit = config.MAX_RIG_FILE_BYTES
        elif name.startswith(VENDOR_DIR + "/"):
            # Stage 4b-C: the same rule for xterm.js's files, every folder on the way looked at.
            # Stage S4: none while the terminal's switch is off.
            if not self.terminal_on:
                raise Refused(404, "not found")
            web = str(self.web_dir)
            if not (_plain(os.path.join(web, "vendor"), folder=True) and _plain(os.path.join(web, VENDOR_DIR), folder=True)
                    and _plain(path)):
                raise Refused(404, "not found")
            limit = MAX_VENDOR_FILE_BYTES
        try:
            with open(path, "rb") as f:
                data = f.read() if limit is None else f.read(limit + 1)
        except OSError:
            raise Refused(404, "not found") from None
        if limit is not None and len(data) > limit:
            raise Refused(404, "not found")
        extra = ()
        if name == "index.html":
            text = data.decode("utf-8")
            # Stage 4b-C: a fresh nonce for each page with the terminal on (serve_xterm), in the
            # policy and in the page's meta line; otherwise that line is filled with nothing.
            # Stage S4: the nonce and data-terminal come from one copy of page_vars (the service
            # replaces it whole when the switch changes), so no page is served "on" without a nonce
            # or "off" with one.
            pv = self.page_vars
            on = self.style_nonce and pv.get("terminal") == "on"
            nonce = base64.b64encode(secrets.token_bytes(18)).decode("ascii") if on else ""
            values = dict(pv, TOKEN=self.token, STYLE_NONCE=nonce)
            for key, val in values.items():
                text = text.replace("__SCDASH_%s__" % key.upper(), html.escape(str(val), quote=True))
            data = text.encode("utf-8")
            extra = (("Content-Security-Policy", page_csp(nonce)),)
        return 200, (data, ctype, extra)

    def _page_alone(self, req):
        """A page that stands alone (`PAGES`), byte for byte the file: the token and the page's
        other values are never filled in here, so what it holds is what a web host would serve."""
        path = str(self.pages_dir)
        plain = _plain(path, folder=True)
        *folders, name = self.pages[req.path].split("/")
        for folder in folders:
            path = os.path.join(path, folder)
            plain = plain and _plain(path, folder=True)
        path = os.path.join(path, name)
        if not (plain and _plain(path)):
            raise Refused(404, "not found")
        try:
            with open(path, "rb") as f:
                data = f.read(MAX_PAGE_FILE_BYTES + 1)
        except OSError:
            raise Refused(404, "not found") from None
        if len(data) > MAX_PAGE_FILE_BYTES:
            raise Refused(404, "not found")
        return 200, (data, "text/html; charset=utf-8", (("Content-Security-Policy", PAGE_ALONE_CSP),))

    def log_debug(self, msg, exc=False):
        if self.logger is not None:
            self.logger.debug(msg, exc_info=exc)

    def log_warning(self, msg):
        if self.logger is not None:
            self.logger.warning(msg)
