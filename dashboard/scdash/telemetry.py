"""The game's telemetry stream as an optional second source (stage 6).

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES). Everything else in this file is
this project's own.

What uses it: `scdash/readouts.py` holds one reader and is the only module outside these files
that imports one of them (the service talks to `readouts.Readouts`, never to this file):

    reader = TelemetryReader(game_running=..., cache_write=...)   # nothing read or connected yet
    reader.start()                        # a background thread; returns at once
    reader.set_port(port)                 # the port of the log's `stream_announced` event
                                          # (events.py, state.stream), passed on by readouts.py
    snap, age = reader.latest()           # the newest fresh snapshot and its age, or (None, ...)
    events = reader.take_events()         # stream events since the last call
    reader.connected, reader.status()     # for `status`
    reader.stop()                         # returns at once; join(timeout) to wait

**A source of its own.** Everything this file hands out carries `"source": "telemetry"`, and
an event's kind is `telemetry.<NAME>` (`telemetry.ACTOR_ENTER_SEAT`), so it can never be taken
for a log event. Snapshots and events are live readings: they never go through the log's
`State.apply`, they are never replayed by `replay`, and they are never written to the session
records as if the log had said them.

Safety, enforced below this file in telemetry_h2.py: the reader connects only to
127.0.0.1, can send only the one request for the read-only stream, caps what it accepts, and
times out. It never switches the stream on: that is the user's step. It never writes outside
dashboard/data/; the program file is only read, with full sharing, only by `load_schema`, and
only while the game runs or once the file has not changed for a minute.

**5.0's passphrase** (plan T981 stage A3, section 5.4). On 5.0 the game asks a client for
`authorization: Bearer <passphrase>`. A reader made with `auth` (a callable returning
`telemetry_auth.GameSide`, as `read_game_side` does) asks it before each attempt, sends the
first text found that the game has not refused (no header when none is found: 4.10's request,
byte for byte), and turns the game's answer into the states of section 5.4: `refused` (the
game refused the text, wants one and none was found, or asked to slow down), `waiting` (the
game has no passphrase yet) and `off in game` (its server answers, its telemetry service does
not). A refused text is not sent again for REFUSED_FOR_S unless a source file's stamp changed,
and while everything found is refused no socket is opened: the files are read again every
AUTH_POLL_S. Without `auth` nothing is asked, nothing is sent and no answer is classified:
today's reader. The text itself is only ever handed to `telemetry_h2.GrpcStream` as the
`Secret` it came in: it is in no status value, reason, log line, exception or capture, and
this file never calls `reveal()`.

**A layout of another build is never used** (plan T981, the point A6 raised: the private-path
filter of `telemetry_readings.py` matches field names, and a field the layout does not declare
reaches `other` by its number, so a 5.0 stream read with 4.10's layout would put the player's
name there as `actor.state.#9`). The layout follows the program file: a changed file is scanned
again (once it may be read), and a cached layout `load_schema` hands back as "stale-cache" (the
file missing, or there but giving no descriptors) is not used to connect; nor is a layout kept
once its program file is gone.

What has been seen of the live stream on this PC: two recordings made with `capture()` on
2026-11-27 (5:31 PM and 6:03 PM, the Golem, the pilot's seat), read offline with this file's
`read_capture` [seen 2026-11-27, recordings]: 15.0 snapshots a second, 96 bytes on foot and up
to 477 seated, gaps of 63 ms (the longest 1.0 s), nothing undecodable. On foot only the actor
part is sent; the vehicle part begins about 14 s after the seat is taken. Not seen: the stream
before the character spawns, leaving a seat, and two clients reading at once, which are other
tools' notes [ref: CSR docs/telemetry/NOTES.md]. Nothing has connected to the stream
while the dashboard runs.
"""
import base64
import json
import os
import struct
import threading
import time
from collections import deque
from datetime import datetime, timezone

from . import config
from . import telemetry_auth as auth_mod
from . import telemetry_h2 as h2
from . import telemetry_proto as proto
from . import telemetry_readings as readings_mod
from .telemetry_h2 import DEFAULT_PORT, LOOPBACK, STREAM_PATH  # noqa: F401  (re-exported)

SOURCE = readings_mod.SOURCE
TELEMETRY_DIR = config.DATA_DIR / "telemetry"           # git-ignored: schema cache and captures
SCHEMA_CACHE = TELEMETRY_DIR / "schema.json"

# Retry ladder (stage 6): every 5 s for the first minute of failures, every 10 s until
# three minutes, then once a minute. A connection that brought snapshots resets it.
RETRY_STEPS = ((60.0, 5.0), (180.0, 10.0), (None, 60.0))
# From CSR sc_telemetry.py lines 699-707 (the recorder's timings): connect timeout 2 s,
# silence before a reconnect. Changed: the silence limit is 30 s instead of 15, and the read
# timeout is 1 s, the time stop() and the silence check can take at most.
# On this PC a connect to a loopback port where nothing listens is refused only after about
# 2 s (Windows retries the SYN) [seen 2026-11-27], so what `status` counts as a refusal is in
# practice this 2 s timeout running out.
CONNECT_TIMEOUT_S = 2.0
READ_TIMEOUT_S = 1.0
SILENT_S = 30.0
STALE_S = 3.0              # a snapshot older than this is not handed out as current
IDLE_S = 10.0              # how often a reader told the game is not running asks again
# How often a connected reader asks the gate (this project's own, stage 6b-A2): a closed gate
# ends the connection within about this, plus one read timeout. The gate is one attribute read
# (`readouts.Readouts.allowed`), so asking it this often costs nothing.
GATE_S = 1.0
# 5.0's passphrase (plan T981 section 5.4): the waits after each of the game's answers, and how
# long a text the game refused (or "no header") is not sent again unless a source file changed.
NEXT_CANDIDATE_S = 2.0     # after a refused text: the next one not refused
AUTH_POLL_S = 5.0          # everything found refused: the files are read again this often, no socket
REFUSED_FOR_S = 60.0       # a refusal is forgotten after this, or when a source file's stamp changes
SLOW_DOWN_S = 10.0         # "Too many wrong": no attempt for this long, whatever wakes the reader
NOT_READY_S = 5.0          # "no passphrase yet"
NOT_SERVED_S = 60.0        # the server answers, its telemetry service is off
# The reader's fixed words for the game's answers; `%s` is one of telemetry_auth.SOURCES. Nothing
# from a file or from the game is ever put in a reason.
REASON_REFUSED = "the game refused the passphrase from %s"
REASON_NONE_FOUND = "the game wants a passphrase and none was found"
REASON_SLOW_DOWN = "the game asked to slow down"
REASON_NOT_READY = "the game has no passphrase yet"
REASON_NOT_SERVED = "the game's server answers and its telemetry service is off"
_ANSWERS = {h2.SLOW_DOWN: ("slow", "refused", REASON_SLOW_DOWN),         # end class: kind, state, reason
            h2.NOT_READY: ("not-ready", "waiting", REASON_NOT_READY),
            h2.NOT_SERVED: ("not-served", "off in game", REASON_NOT_SERVED)}
_WAITS = {"next": NEXT_CANDIDATE_S, "refused": AUTH_POLL_S, "slow": SLOW_DOWN_S,
          "not-ready": NOT_READY_S, "not-served": NOT_SERVED_S}
# Caps on what one snapshot may make the reader do (real snapshots: 3 top-level fields, an
# events part of 4 bytes [CSR's captures, decoded here]). Breaking one drops the connection.
MAX_TOP_FIELDS = 16
MAX_EVENTS_BYTES = 2048
EVENT_KEEP = 64            # raw events parts kept between take_events() calls
MAX_EVENTS_PER_CALL = 64
EVENT_ITEMS = 64           # decode budget for one events part
CAPTURE_MAGIC = b"SCDTLM1\n"
CAPTURE_MAX_BYTES = 64 << 20


def default_exe():
    """LIVE\\Bin64\\StarCitizen.exe, or None when the repo is not inside a game install."""
    live = config.live_folder()
    return str(live / "Bin64" / "StarCitizen.exe") if live else None


def retry_delay(failing_for, steps=RETRY_STEPS):
    """Seconds to wait before the next attempt, after `failing_for` seconds of failures."""
    for until, delay in steps:
        if until is None or failing_for < until:
            return delay
    return steps[-1][1]


# The port comes from the log, read in one place: the `stream_announced` event (events.py) and
# `State.stream`. The line parser this file once had wanted a level part and nothing after the
# address, and the real line has neither, so it never matched [seen 2026-11-28, seven backups];
# it was removed in stage 6b.


def _candidates(side):
    """The usable candidates of a GameSide: [(source, Secret)] in its order, each source one of
    telemetry_auth.SOURCES and each text a real Secret (the rest is left out); [] for anything
    else."""
    try:
        return [(source, bearer) for source, bearer in side.candidates
                if source in auth_mod.SOURCES and isinstance(bearer, auth_mod.Secret)]
    except Exception:
        return []


def _ask(auth):
    """auth() as a GameSide, or None when it raised or gave something else ("nothing found")."""
    try:
        side = auth()
    except Exception:
        return None
    return side if isinstance(side, auth_mod.GameSide) else None


def _game_side_words(side):
    """The switches of a GameSide for `status`, each checked to be what telemetry_auth makes:
    True, False or None; a port 1024 to 65535 or None; one of its profile words or None."""
    if side is None:
        return None
    flag = lambda v: v if v is True or v is False else None      # noqa: E731
    port = side.port
    ok = isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535
    return {"enabled": flag(side.enabled), "port": port if ok else None, "external": flag(side.external),
            "triggers": flag(side.triggers), "debug": flag(side.debug),
            "profile": side.profile if side.profile in auth_mod.PROFILE_WORDS else None}


def _end_of(end):
    """(grpc-status, class word) of how a stream ended, each checked; (None, None) when unknown."""
    if not isinstance(end, h2.StreamClosed):
        return None, None
    status = end.status if isinstance(end.status, int) and not isinstance(end.status, bool) else None
    return status, (end.klass if end.klass in h2.END_CLASSES else None)


def _answer_words(klass, source, bearer):
    """(state, reason) for an end the game classified, before any snapshot; None for any other."""
    if klass == h2.PASSPHRASE:
        return "refused", (REASON_REFUSED % source if bearer is not None else REASON_NONE_FOUND)
    if klass in _ANSWERS:
        return _ANSWERS[klass][1:]
    return None


class _Breach(Exception):
    """A snapshot broke one of the reader's caps: the connection is dropped."""


# --------------------------------------------------------------------------- the reader

class TelemetryReader:
    """Reads the stream in a background thread; decodes the newest snapshot when asked.

    The thread keeps only the newest raw message, plus the raw events part of any snapshot that
    carries events (they arrive on one snapshot only, so dropping the others would lose them),
    at most EVENT_KEEP of them, each at most MAX_EVENTS_BYTES. `latest()` decodes in the
    caller's thread, at most once per new snapshot, so 15 or more snapshots a second cost a
    buffer swap and a walk of at most MAX_TOP_FIELDS top-level fields each.

    `game_running`, when given, is called from the reader's own thread, so it must be safe to
    call from any thread. It is asked before each attempt (so every IDLE_S while it says False),
    once more after the schema load and before the connection is made, and every GATE_S while
    connected; False means no connection and no reading of the program file, and a connection
    open when it turns False ends within GATE_S and one read timeout.

    `cache_write`, when given, saves the schema cache: `cache_write(cache_path, obj)` (see
    `telemetry_proto.load_schema`'s `write`). `default_port`: the port used before `set_port()`
    has given one; None (as readouts.py makes it) means no attempt at all until then, so a log
    that announced nothing leads to no connection.

    The retry-and-silence loop follows CSR's Recorder (sc_telemetry.py lines 754-946: the
    `game_running` callable, 769; `stop` closing the open stream from the calling thread,
    804-815; the refusal timing in `_cycle`, 887-946; the silence check in `_read`, 985-999).
    From CSR, rewritten: no recording, no channel or lock file, a three-step retry ladder,
    decode on demand, caps on events and top-level fields, staleness, per-run stop events so
    that start() after stop() never blocks, and every state change under one lock. Changed in
    stage 6b-A2: `_cycle` asks `game_running` a second time, after the schema load and before
    the socket is made (and reads the port again there), and `_read` asks it every GATE_S
    instead of every IDLE_S (the T036 review saw one attempt made after the gate had closed,
    and a connection read on for 8.1 s).

    `auth` (plan T981 stage A3): None, today's reader (nothing asked, no passphrase sent, no
    answer classified), or a callable returning a `telemetry_auth.GameSide`, called from the
    reader's thread before each attempt (after the gate and the layout, before the socket); one
    that raises, or gives anything else, is "nothing found". The first candidate the game has not
    refused is sent; with no candidate at all, no header, which can be refused too. A refusal is
    kept with the source files' stamps and the clock's time, and forgotten after REFUSED_FOR_S or
    when a stamp differs. An end before any snapshot that the game classified (`telemetry_h2`'s
    `StreamClosed.klass`) sets the state, the reason and the wait of section 5.4; everything else
    takes today's ladder. `waiter`, when given, is the run loop's wait, `waiter(event, seconds)`,
    ended at once by the event (tests: a fake clock); None is `event.wait(seconds)`."""

    def __init__(self, exe_path=None, cache_path=None, port=None, game_running=None,
                 schema=None, silent_s=SILENT_S, retry_steps=RETRY_STEPS,
                 read_timeout=READ_TIMEOUT_S, connect_timeout=CONNECT_TIMEOUT_S,
                 stale_s=STALE_S, settle_s=proto.SETTLE_S, clock=time.monotonic, wall=time.time,
                 cache_write=None, default_port=DEFAULT_PORT, auth=None, waiter=None):
        self.exe_path = exe_path if exe_path is not None else default_exe()
        self.auth = auth             # None: never asked, never a passphrase (4.10's request)
        self.waiter = waiter         # waiter(event, seconds): the run loop's wait (tests: a fake clock)
        self._refused = []           # [(Secret, or None for "no header"; stamps; clock time)]
        self._refusal_reason = ""
        self._hold_until = None      # "slow down": no attempt before this clock time
        self._side_cands = []        # this attempt's candidates and stamps, from auth()
        self._side_stamp = None
        self.cache_path = str(cache_path if cache_path is not None else SCHEMA_CACHE)
        self.cache_write = cache_write
        self.default_port = default_port   # None: no connection until set_port() gives one
        self.game_running = game_running
        self.silent_s = silent_s
        self.retry_steps = retry_steps
        self.read_timeout = read_timeout
        self.connect_timeout = connect_timeout
        self.stale_s = stale_s
        self.settle_s = settle_s
        self.clock, self.wall = clock, wall
        self._lock = threading.Lock()
        self._life = threading.Lock()
        self._thread = None
        self._run_ev = None          # (stop event, wake event) of the current run
        self._stream = None
        self._connecting = None      # a stream still connecting, so stop() can close it
        self._port = None
        self._schema = schema        # given (tests) or loaded by the thread
        self._schema_key = None
        self._schema_tried = False
        self._schema_how = "given" if schema is not None else ""
        self._fixed_schema = schema is not None
        self._compiled = None        # (schema, response type, Readings, events field no, events type)
        self._raw = None             # newest raw snapshot, its receive time and sequence number
        self._raw_t = 0.0
        self._seq = 0
        self._cache = None           # (seq, result, receive time) of the last good decode
        self._failed_seq = None      # seq of a newest snapshot that failed to decode
        self._events_raw = deque(maxlen=EVENT_KEEP)   # (wall time, raw EventsFrame bytes)
        self._st = {"source": SOURCE, "state": "stopped", "reason": "", "port": DEFAULT_PORT,
                    "bytes": 0, "snapshots": 0, "decode_errors": 0, "protocol_errors": 0,
                    "connects": 0, "reconnects": 0, "refusals": 0, "events": 0,
                    "events_dropped": 0, "schema": "", "schema_how": "", "missing_readings": [],
                    "auth": "none", "auth_source": None, "end_status": None, "end_class": None,
                    "refused": 0, "layout": None, "game_side": None}
        self._st["port"] = default_port
        if port is not None:
            self.set_port(port)

    # -- the interface -----------------------------------------------------

    def start(self):
        """Start the background thread, if it is not running. Never blocks."""
        with self._life:
            if self._thread is not None and self._thread.is_alive() and not self._run_ev[0].is_set():
                return
            old = self._thread
            ev = (threading.Event(), threading.Event())
            self._run_ev = ev
            self._thread = threading.Thread(target=self._run, args=(ev, old),
                                            name="scdash-telemetry", daemon=True)
            self._set(state="starting", reason="")
            self._thread.start()

    def stop(self):
        """Ask the thread to stop and close any open connection. Never blocks: the thread
        ends within about one read timeout. Safe at any moment, any number of times."""
        with self._life:
            ev = self._run_ev
            if ev is not None:
                ev[0].set()
                ev[1].set()
        with self._lock:
            streams = (self._stream, self._connecting)
        for stream in streams:
            if stream is not None:
                stream.close()               # also ends a connect still in progress

    def join(self, timeout=None):
        """Wait for a stopped thread to end (for shutdown and tests). True when it has."""
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout)
            return not t.is_alive()
        return True

    def wake(self):
        """Try to connect now instead of waiting out the retry delay."""
        ev = self._run_ev
        if ev is not None:
            ev[1].set()

    def set_port(self, port):
        """Use this port from now on (from the game's log line). Ignored unless 1-65535."""
        if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536:
            with self._lock:
                changed = port != self._port
                self._port = port
                self._st["port"] = port
            if changed:
                self.wake()

    @property
    def connected(self):
        with self._lock:
            return self._stream is not None

    def latest(self, allow_stale=False):
        """(snapshot, age in seconds) of the newest snapshot.

        The snapshot is None when the stream is not connected, has sent nothing, or its newest
        snapshot is older than `stale_s` (a stream connected but silent): a caller that only
        checks for None can never show old values as current. The age is given whenever there
        is a snapshot at all. `allow_stale=True` hands out an old one too, marked
        `"stale": True`, for diagnostics.

        The snapshot is {"source": "telemetry", "stale", "readings", "withheld", "other",
        "schema"}; treat it as read-only, the same object is handed out until a newer one."""
        with self._lock:
            raw, t, seq, cache, compiled = self._raw, self._raw_t, self._seq, self._cache, self._compiled
            failed = self._failed_seq == seq
        if raw is None or compiled is None:
            return None, None
        age = max(0.0, self.clock() - t)
        stale = age > self.stale_s
        if stale and not allow_stale:
            return None, age
        if cache is not None and cache[0] == seq:
            out = cache[1]
        else:
            # A message that failed once is not decoded again on the next call.
            out = None if failed else self._decode(raw, compiled)
            if out is None:
                with self._lock:
                    if self._raw is raw:
                        self._failed_seq = seq
                if cache is None:
                    return None, age
                out, t = cache[1], cache[2]
                age = max(0.0, self.clock() - t)
                stale = age > self.stale_s
                if stale and not allow_stale:
                    return None, age
            else:
                with self._lock:
                    if self._raw is raw:           # still the newest: keep it for the next call
                        self._cache = (seq, out, t)
        if out.get("stale") != stale:
            out = dict(out, stale=stale)
        return out, age

    def _decode(self, raw, compiled):
        schema, resp, rdg, _, _ = compiled
        decoded = schema.decode_safe(resp, raw)
        out = None
        if decoded is not None:
            try:
                out = rdg.build(decoded)
            except Exception:                      # the table must never take the caller down
                out = None
        if out is None:
            with self._lock:
                self._st["decode_errors"] += 1
            return None
        out.pop("events", None)                    # events come from take_events()
        out["schema"] = schema.hash
        out["stale"] = False
        return out

    def take_events(self):
        """Events since the last call, oldest first, at most MAX_EVENTS_PER_CALL, each
        {"source": "telemetry", "kind": "telemetry.ACTOR_ENTER_SEAT", "name": "ACTOR_ENTER_SEAT",
        "t": <epoch seconds>}. At most MAX_EVENTS_PER_SNAPSHOT per snapshot; the rest are
        counted in status()["events_dropped"]."""
        with self._lock:
            items = list(self._events_raw)
            self._events_raw.clear()
            compiled = self._compiled
        out = []
        if compiled is None:
            return out
        schema, etype = compiled[0], compiled[4]
        dropped = 0
        for t, raw in items:
            d = schema.decode_safe(etype, raw, EVENT_ITEMS) if etype else None
            if d is None:
                dropped += 1
                continue
            names = readings_mod.events_of({"events": d})
            total = d.get("events") if isinstance(d.get("events"), list) else []
            dropped += max(0, len(total) - len(names))
            for name in names:
                if len(out) >= MAX_EVENTS_PER_CALL:
                    dropped += 1
                    continue
                out.append({"source": SOURCE, "kind": "%s.%s" % (SOURCE, name), "name": name, "t": t})
        if dropped:
            with self._lock:
                self._st["events_dropped"] += dropped
        return out

    def status(self):
        """Counters and state for `status`: no reading value and no text the game sent, so
        nothing private and nothing the server chose."""
        with self._lock:
            st = dict(self._st)
            st["missing_readings"] = list(st["missing_readings"])
            st["game_side"] = dict(st["game_side"]) if st["game_side"] is not None else None
            st["connected"] = self._stream is not None
            st["age"] = round(self.clock() - self._raw_t, 3) if self._raw is not None else None
        return st

    # -- internals ---------------------------------------------------------

    def _set(self, **kw):
        with self._lock:
            self._st.update(kw)

    def _run(self, ev, old):
        stop, wake = ev
        if old is not None:
            old.join()                         # a previous run is still closing: wait here
        failing_since = None
        while not stop.is_set():
            try:
                kind = self._cycle(stop)
            except Exception as e:             # nothing may kill the thread
                kind = "fail"
                self._set(state="waiting", reason="internal error: %s" % type(e).__name__)
            now = self.clock()
            if kind == "ok":                   # snapshots came: the ladder starts again
                failing_since = None
                delay = retry_delay(0, self.retry_steps)
            elif kind == "fail":               # refused, silent, garbage: climb the ladder
                if failing_since is None:
                    failing_since = now
                delay = retry_delay(now - failing_since, self.retry_steps)
            elif kind == "idle":               # the game is not running
                failing_since = None
                delay = IDLE_S
            elif kind == "hold":               # the game's "slow down" still holds
                failing_since = None
                hold = self._hold_until
                delay = hold - now if hold is not None and hold > now else AUTH_POLL_S
            elif kind in _WAITS:               # the game answered (plan 5.4): its own wait
                failing_since = None
                delay = _WAITS[kind]
            else:                              # "no-schema": nothing to try until it changes
                delay = self.retry_steps[-1][1]
            if stop.is_set():
                break
            if self.waiter is not None:
                self.waiter(wake, delay)
            else:
                wake.wait(delay)
            wake.clear()
        with self._lock:
            if self._run_ev is ev:
                self._st["state"] = "stopped"
                self._raw = None
                self._cache = None

    def _ensure_schema(self, running):
        """True when a schema with the stream method is loaded. The program file is scanned
        only while the game runs or once it has settled (not modified for `settle_s`)."""
        if not self._fixed_schema:
            try:
                key = proto.exe_key(self.exe_path) if self.exe_path else None
            except OSError:
                key = None
            # A changed program file, or one that is gone, makes a loaded layout stale.
            stale = self._schema is not None and key != self._schema_key
            if stale or (self._schema is None and key != self._schema_tried):
                allow = running is True or proto.settled(key, self.wall(), self.settle_s)
                self._set(state="loading", reason="")
                try:
                    kw = {"write": self.cache_write} if self.cache_write is not None else {}
                    schema, how = proto.load_schema(self.exe_path or "", self.cache_path, allow, **kw)
                except Exception:                  # load_schema does not raise; belt and braces
                    schema, how = None, "none"
                if how == "unsettled":
                    self._set(state="no-schema", reason="the program file changed; waiting for it to settle")
                    return False
                self._schema_tried = key           # a file with no descriptors is not rescanned
                if how == "stale-cache":           # a layout not known to be this file's: not used
                    schema = None
                    with self._lock:
                        self._st.update(schema="", schema_how=how, missing_readings=[], layout=None)
                self._schema, self._schema_key, self._schema_how = schema, key, how
                self._compiled = None
        if self._schema is None:
            if self._schema_how == "stale-cache":
                self._set(state="no-schema", reason="the cached layout is not known to be this program file's")
            else:
                self._set(state="no-schema", reason="no telemetry descriptors in the program file or cache")
            return False
        if self._compiled is None:
            resp = self._schema.stream_response_type()
            if resp is None:
                self._set(state="no-schema", reason="this build does not declare the stream method",
                          schema=self._schema.hash, schema_how=self._schema_how)
                return False
            rdg = readings_mod.Readings(self._schema, resp)
            ef = next((f for f in self._schema.messages[resp].values()
                       if f.name == readings_mod.EVENTS_PATH[0] and f.type == proto.T_MESSAGE
                       and not f.repeated), None)
            layout = "new" if any(f.name == "header" for f in self._schema.messages[resp].values()) else "old"
            with self._lock:
                self._compiled = (self._schema, resp, rdg, ef.number if ef else None,
                                  ef.type_name if ef else None)
                self._st.update(schema=self._schema.hash, schema_how=self._schema_how,
                                missing_readings=list(rdg.missing), layout=layout)
        return True

    def _cycle(self, stop):
        """One attempt: "ok" (snapshots came), "fail", "idle" or "no-schema"; with `auth`, also
        "hold" and "refused" (no socket) and the kinds of the game's answers in _WAITS."""
        running = None
        if self.game_running is not None:
            try:
                running = self.game_running()
            except Exception:
                running = None
            if running is False:
                self._set(state="idle", reason="game not running")
                return "idle"
        with self._lock:
            port = self._port or self.default_port
        if port is None:                     # no port given and no default: nothing to try
            self._set(state="idle", reason="no port announced")
            return "idle"
        if not self._ensure_schema(running):
            return "no-schema"
        # The gate again, right before the socket: the schema load can take a while (a scan of
        # the program file), and the gate may have closed in it. Then the port again, so a port
        # announced during the load is the one used (it never goes back to None once set).
        if self.game_running is not None:
            try:
                running = self.game_running()
            except Exception:
                running = None
            if running is False:
                self._set(state="idle", reason="game not running")
                return "idle"
        with self._lock:
            port = self._port or self.default_port
        kind, source, bearer = self._choose()
        if kind is not None:                 # held, or everything found refused: no socket
            return kind
        self._set(state="waiting", port=port)
        if self.auth is not None:
            self._set(auth="none" if bearer is None else "sent", auth_source=source)
        try:
            stream = h2.GrpcStream(port, connect_timeout=self.connect_timeout,
                                   read_timeout=self.read_timeout, connect=False, bearer=bearer)
        except (OSError, ValueError):
            self._set(reason="no socket")
            return "fail"
        with self._lock:
            if stop.is_set():
                stream.close()
                return "fail"
            self._connecting = stream
        try:
            stream.connect()
        except h2.SendRefused as e:
            with self._lock:
                self._connecting = None
                self._st["protocol_errors"] += 1
                self._st["reason"] = "refused to send: %s" % e.reason
            return "fail"
        except (OSError, h2.StreamClosed):
            with self._lock:
                self._connecting = None
                if not stop.is_set():
                    self._st["refusals"] += 1
                    self._st["reason"] = "no answer on port %d (refused or timed out)" % port
            return "fail"
        with self._lock:
            self._connecting = None
            if stop.is_set():
                stream.close()
                return "fail"
            self._stream = stream
            self._st["connects"] += 1
            self._st["reconnects"] = max(0, self._st["connects"] - 1)
            self._st["state"] = "connected"
            self._st["reason"] = ""
        got = 0
        reason = ""
        end = answer = None
        try:
            got, reason, end = self._read(stream, stop)
        finally:
            stream.close()
            status, klass = _end_of(end)
            if not got and self.auth is not None and not stop.is_set():
                answer = self._answer(klass, source, bearer)
            with self._lock:
                self._stream = None
                self._raw = None                 # live readings only: gone with the stream
                self._cache = None
                self._st["state"], self._st["reason"] = answer[1:] if answer else ("waiting", reason)
                if end is not None:
                    self._st["end_status"], self._st["end_class"] = status, klass
        if got:
            return "ok"
        return answer[0] if answer else "fail"

    def _choose(self):
        """What this attempt sends: (None, source, Secret), or (None, None, None) for no header;
        or (kind, None, None) when no attempt is made now: "hold" while the game's "slow down"
        lasts, "refused" while everything found is refused (the files are read again at the next
        turn, AUTH_POLL_S later). Without `auth`: always no header, nothing asked."""
        if self.auth is None:
            return None, None, None
        now = self.clock()
        if self._hold_until is not None:
            if now < self._hold_until:
                return "hold", None, None
            self._hold_until = None
        side = _ask(self.auth)
        cands = _candidates(side) if side is not None else []
        stamp = side.stamp if side is not None else None
        self._set(game_side=_game_side_words(side))
        # Forgotten after REFUSED_FOR_S, or when a source file's stamp differs from the one held
        # with the refusal; an auth() that failed says nothing about the files.
        self._refused = [r for r in self._refused if now - r[2] < REFUSED_FOR_S
                         and (side is None or r[1] == stamp)]
        self._side_cands, self._side_stamp = cands, stamp
        for source, bearer in (cands or [(None, None)]):
            if not self._is_refused(bearer):
                return None, source, bearer
        self._set(state="refused", reason=self._refusal_reason)
        return "refused", None, None

    def _is_refused(self, bearer):
        for held, _stamp, _t in self._refused:
            if held is None if bearer is None else (held is not None and held == bearer):
                return True
        return False

    def _answer(self, klass, source, bearer):
        """(kind, state, reason) for an end before any snapshot that the game classified, keeping
        a refusal of the passphrase (or of no header) and the hold of a "slow down"; None for
        any other end (today's ladder)."""
        words = _answer_words(klass, source, bearer)
        if words is None:
            return None
        now = self.clock()
        if klass == h2.PASSPHRASE:
            self._refused.append((bearer, self._side_stamp, now))
            self._refusal_reason = words[1]
            with self._lock:
                self._st["refused"] += 1
            left = any(not self._is_refused(b) for _s, b in self._side_cands)
            return ("next" if left else "refused",) + words
        if klass == h2.SLOW_DOWN:
            self._hold_until = now + SLOW_DOWN_S
        return (_ANSWERS[klass][0],) + words

    def _read(self, stream, stop):
        """Pump the stream until it ends, goes silent, breaks a cap or is stopped.
        Returns (snapshots, reason, end): `end` is the StreamClosed of an end that was not a
        protocol error, else None."""
        got = 0
        counted = 0
        last_msg = self.clock()
        last_check = last_msg
        ev_no = self._compiled[3]
        while not stop.is_set():
            try:
                msgs = stream.poll()
            except h2.ProtocolError as e:
                with self._lock:
                    self._st["protocol_errors"] += 1
                    self._st["bytes"] += stream.bytes_in - counted
                return got, "protocol error: %s" % e.reason, None
            except h2.StreamClosed as e:
                with self._lock:
                    self._st["bytes"] += stream.bytes_in - counted
                return got, "stopped" if stop.is_set() else e.reason, e
            now = self.clock()
            with self._lock:
                self._st["bytes"] += stream.bytes_in - counted
            counted = stream.bytes_in
            try:
                for msg in msgs:
                    if self._take(msg, ev_no, now):
                        got += 1
            except _Breach as e:
                with self._lock:
                    self._st["protocol_errors"] += 1
                return got, "protocol error: %s" % e, None
            if msgs:
                last_msg = now
            elif now - last_msg >= self.silent_s:
                return got, "silent for %d s" % self.silent_s, None
            if now - last_check >= GATE_S and self.game_running is not None:
                last_check = now
                try:
                    if self.game_running() is False:
                        return got, "game not running", None
                except Exception:
                    pass
        return got, "stopped", None

    def _take(self, msg, ev_no, now):
        """Keep `msg` as the newest snapshot, and its events part if it has one. Walks at most
        MAX_TOP_FIELDS top-level fields; more, or an events part over MAX_EVENTS_BYTES, raises
        _Breach (the connection is dropped). A message malformed at the top level is counted
        and dropped."""
        events = None
        n = 0
        try:
            for no, wt, v in proto.iter_fields(msg):
                n += 1
                if n > MAX_TOP_FIELDS:
                    raise _Breach("too many top-level fields")
                if no == ev_no and wt == 2:
                    if v[1] - v[0] > MAX_EVENTS_BYTES:
                        raise _Breach("events part too large")
                    events = msg[v[0]:v[1]]
        except proto.DecodeError:
            with self._lock:
                self._st["decode_errors"] += 1
            return False
        with self._lock:
            self._raw = msg
            self._raw_t = now
            self._seq += 1
            self._st["snapshots"] += 1
            if self._st["state"] != "streaming":
                self._st["state"] = "streaming"
            if events is not None:
                if len(self._events_raw) == self._events_raw.maxlen:
                    self._st["events_dropped"] += 1
                self._events_raw.append((self.wall(), events))
                self._st["events"] += 1
        return True


# --------------------------------------------------------------------------- captures

def capture(seconds=60.0, port=DEFAULT_PORT, out_dir=None, schema=None, exe_path=None,
            cache_path=None, max_bytes=CAPTURE_MAX_BYTES, stop=None, read_timeout=READ_TIMEOUT_S,
            auth=None):
    """Record every raw message of a running stream to a file in dashboard/data/telemetry/,
    for later study. Opens a connection of its own (two clients can read at once [ref: CSR]).
    Blocks for up to `seconds`; call it only while the game runs (without a `schema` it reads
    the program file, which is allowed then).

    `port` must be an int from 1 to 65535; leave it out for the default (2942, or pass the port
    the log announced). Anything else (True, None, "2942", 0) raises ValueError.

    Ends after `seconds`, at `max_bytes`, when `stop` (a threading.Event) is set, or when the
    stream ends. Never raises for a stream that is not there; returns {"path", "messages",
    "bytes", "seconds", "reason"} with path None when nothing was written. The file holds the
    user's balance, so it stays in data/ (git-ignored).

    The file: CAPTURE_MAGIC, a 4-byte length and a JSON header (UTC start, port, schema hash
    and the descriptor files themselves, so a capture can be decoded after the game is patched),
    then per message a 4-byte length, an 8-byte float of seconds since the start, and the bytes.
    Little-endian. From CSR: the time-and-length record of the raw fixtures CSR's tests read
    (tests/tlm_helpers.py lines 159-169, `read_raw`), the file named for its UTC start time and
    made unique when taken, and the `started_utc` header key (sc_telemetry.py lines 964-977,
    `Recorder._open_file`). The magic, the descriptors in the header and the -n suffix are this
    project's.

    `auth` (plan T981 stage A3), as the reader's: None is today's one attempt with no header.
    With it, one attempt per candidate it finds (no header when none), each read until its first
    message before any file is made: a refused passphrase goes on to the next candidate after
    NEXT_CANDIDATE_S, and an end the game classified gives the reader's fixed words as the
    reason (section 5.4), with no file. The passphrase is in no reason and nowhere in the file."""
    if not (isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536):
        raise ValueError("capture: port must be an int from 1 to 65535")
    if schema is None:
        schema, _ = proto.load_schema(exe_path or default_exe() or "", str(cache_path or SCHEMA_CACHE))
    result ={"path": None, "messages": 0, "bytes": 0, "seconds": 0.0, "reason": ""}
    stream, early, t_open, why = _capture_open(port, read_timeout, auth, seconds, stop)
    if stream is None:
        result["reason"] = why
        return result
    out_dir = str(out_dir or TELEMETRY_DIR)
    started = datetime.now(timezone.utc)
    path = os.path.join(out_dir, "capture-%s.sctlm" % started.strftime("%Y%m%d-%H%M%S"))
    header = {"format": 1, "source": SOURCE, "started_utc": started.replace(microsecond=0).isoformat(),
              "port": port, "path": STREAM_PATH,
              "schema": schema.hash if schema else "",
              "descriptors": [[n, base64.b64encode(b).decode("ascii")] for n, b in
                              (schema.blobs if schema else [])]}
    t0 = time.monotonic() if t_open is None else t_open
    fh = None
    try:
        os.makedirs(out_dir, exist_ok=True)
        n = 1
        while os.path.exists(path):
            path = os.path.join(out_dir, "capture-%s-%d.sctlm" % (started.strftime("%Y%m%d-%H%M%S"), n))
            n += 1
        head = json.dumps(header).encode("utf-8")
        head = CAPTURE_MAGIC + struct.pack("<I", len(head)) + head
        if len(head) > max_bytes:
            result["reason"] = "size limit"
            return result
        fh = open(path, "xb")
        fh.write(head)
        result["path"] = path
        written = fh.tell()
        for t_got, m in early:                  # what came before the passphrase was known good
            rec = struct.pack("<Id", len(m), t_got - t0) + m
            if written + len(rec) > max_bytes:
                result["reason"] = "size limit"
                break
            fh.write(rec)
            written += len(rec)
            result["messages"] += 1
        while not result["reason"]:
            if stop is not None and stop.is_set():
                result["reason"] = "stopped"
                break
            if time.monotonic() - t0 >= seconds:
                result["reason"] = "time"
                break
            try:
                msgs = stream.poll()
            except h2.StreamClosed as e:
                result["reason"] = e.reason
                break
            for m in msgs:
                rec = struct.pack("<Id", len(m), time.monotonic() - t0) + m
                if written + len(rec) > max_bytes:
                    result["reason"] = "size limit"
                    break
                fh.write(rec)
                written += len(rec)
                result["messages"] += 1
            if result["reason"]:
                break
        result["bytes"] = written
    except OSError as e:
        result["reason"] = "write failed: %s" % type(e).__name__
    finally:
        stream.close()
        if fh is not None:
            fh.close()
        result["seconds"] = round(time.monotonic() - t0, 3)
    return result


def _capture_open(port, read_timeout, auth, seconds, stop):
    """(stream, early messages as [(monotonic time, bytes)], time its reading began, reason) for
    capture(); stream None (and the reason) when there is nothing to record. Without `auth`:
    today's one attempt, no header, nothing read yet, the time None."""
    no_answer = "no answer on port %d (refused or timed out)" % port
    choices = [(None, None)]
    if auth is not None:
        choices = _candidates(_ask(auth)) or [(None, None)]
    why = no_answer
    for i, (source, bearer) in enumerate(choices):
        if i and (stop.wait(NEXT_CANDIDATE_S) if stop is not None else time.sleep(NEXT_CANDIDATE_S)):
            return None, [], None, "stopped"
        try:
            stream = h2.GrpcStream(port, connect_timeout=CONNECT_TIMEOUT_S, read_timeout=read_timeout,
                                   bearer=bearer)
        except (OSError, h2.StreamClosed, ValueError):
            return None, [], None, no_answer
        if auth is None:
            return stream, [], None, ""
        t_open = time.monotonic()
        early = []
        try:
            while (not early and time.monotonic() - t_open < seconds
                   and not (stop is not None and stop.is_set())):
                early = [(time.monotonic(), m) for m in stream.poll()]
        except h2.StreamClosed as e:
            stream.close()
            klass = _end_of(e)[1]
            words = _answer_words(klass, source, bearer)
            why = words[1] if words else e.reason
            if klass == h2.PASSPHRASE:
                continue
            return None, [], None, why
        return stream, early, t_open, ""
    return None, [], None, why


def read_capture(capture_file, max_message=h2.MAX_MESSAGE):
    """(header, [(seconds, raw message)]) from a capture file. A cut-off last record is left
    out (From CSR: `read_recording`, sc_telemetry.py lines 653-671, keeps what came before a
    cut-off end, the idea only); a file that is not a capture raises ValueError."""
    with open(capture_file, "rb") as fh:
        data = fh.read()
    if not data.startswith(CAPTURE_MAGIC) or len(data) < len(CAPTURE_MAGIC) + 4:
        raise ValueError("not a telemetry capture")
    i = len(CAPTURE_MAGIC)
    hl = struct.unpack_from("<I", data, i)[0]
    i += 4
    if hl > len(data) - i or hl > 4 << 20:
        raise ValueError("damaged capture header")
    header = json.loads(data[i:i + hl].decode("utf-8"))
    i += hl
    out = []
    while i + 12 <= len(data):
        ln, t = struct.unpack_from("<Id", data, i)
        if ln > max_message or i + 12 + ln > len(data):
            break
        out.append((t, data[i + 12:i + 12 + ln]))
        i += 12 + ln
    return header, out


def schema_of_capture(header):
    """The Schema a capture was recorded with, from the descriptors in its header."""
    blobs = [(n, base64.b64decode(b64.encode("ascii"), validate=True))
             for n, b64 in header.get("descriptors", [])]
    return proto.Schema.from_blobs(blobs) if blobs else None
