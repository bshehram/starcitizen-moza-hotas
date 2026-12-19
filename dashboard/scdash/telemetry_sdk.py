"""The game's telemetry stream through the bridge on CIG's SDK (plan T1009 4.3 and 4.4).

`SdkReader` runs `scsdk/bin/scbridge.exe` (CIG's own client, `sc-telemetry-client`, at the pinned
commit) as a child process and reads the lines it prints (plan T1000 7.3). It has the interface of
`telemetry.TelemetryReader`, so `Readouts` and the force feedback service's `Stream` take it as
they are: `start()`, `stop()`, `join()`, `wake()`, `set_port()`, `connected`, `latest()`,
`take_events()`, `status()`; and three more for stage B: `contract()`, `fields()`, `at(sequence)`.
`Comparer` runs it beside the old reader (mode `both`) and counts where the two agree.

Python opens no socket here and never sees the passphrase: the bridge reads it from the game's
own files under the LIVE folder it is handed (`--live`), and nothing else about it crosses.
The program is started in one place (`_spawn`), with an argument list whose first word is one
of `BRIDGE_COMMANDS`, no shell and no window, and only after its file passed the check against
`scsdk/bin/build.json` and `scsdk/sdk_manifest.json` (R-S2). The stdout thread only parses a line
and swaps the newest frame in under the lock; the frame is put in the old decoder's form
(`Layout.sparse`) and through `Readings.build()` in the caller's thread, once per new frame.
Standard library only.
"""
import collections
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import telemetry_readings as readings_mod
from .telemetry_layout import SCHEMA, Layout

SOURCE = readings_mod.SOURCE
REPO = Path(__file__).resolve().parents[2]
DEFAULT_PROGRAM = REPO / "scsdk" / "bin" / "scbridge.exe"
DEFAULT_MANIFEST = REPO / "scsdk" / "sdk_manifest.json"
BRIDGE_COMMANDS = ("run", "layout", "facts", "version", "dump")   # the program's first argument, always one of these
LOOPBACK = "127.0.0.1"
PRIVATE_FIELD_IDS = ("player_name",)       # catalog ids never handed out by fields()
PRIVATE_CONTRACT_KEYS = ("contract_id",)   # never handed out by contract()

MAX_LINE = 256 * 1024 + 2      # a stdout line longer than this (with its newline) is dropped and counted
MAX_LAYOUT_BYTES = 4 << 20     # the layout command's output read at most
LAYOUT_TIMEOUT_S = 5.0
END_GRACE_S = 3.0              # after stdin is closed: the bridge ends within 2 s (R-S8), then kill()
GATE_S = 1.0                   # the run loop looks at the gate and the process this often
CHECK_S = 5.0                  # a program that failed its check is looked at again this often
RESTART_S = 5.0                # after an unexpected exit
EXITS_WINDOW_S = 60.0          # three exits in this long: `no bridge` / `exits`
EXITS_MAX = 3
EXITS_RETRY_S = 300.0          # ... and then one try this often, until a run connects
STALE_S = 3.0                  # a frame older than this is not handed out as current (R-P6)
RING = 64                      # frames kept by sequence for at()
EVENT_KEEP = 64                # frames with events kept between take_events() calls
MAX_EVENTS_PER_CALL = 64
LOG_KEEP = 5                   # bridge stderr lines kept for status(), each as its words (log_word)
LOG_CHARS = 200                # a kept stderr word is at most this long (log_word's are far shorter)
LOG_PIECE = 4096               # stderr is read in pieces of at most this; the rest of a longer line is skipped
CAPTURE_MAX = 512 << 20

REASON_NOT_RUNNING = "game not running"
REASON_NO_PORT = "no port announced"
REASON_NOT_BUILT = "not built"
REASON_HASH = "hash differs"
REASON_PIN = "pin differs"
REASON_NO_LAYOUT = "no layout"
REASON_EXITS = "exits"
REASON_CONNECTING = "connecting"
REASON_NOT_READY = "the game has no passphrase yet"
REASON_SLOW_DOWN = "the game asked to slow down"
REASON_NOT_SERVED = "the game's server answers and its telemetry service is off"
REASON_REFUSED = "the game refused the passphrase from %s"
REASON_NONE_FOUND = "the game wants a passphrase and none was found"
STATES = ("connecting", "connected", "disconnected", "unauthenticated", "no-passphrase")
AUTHS = ("profile", "user.cfg", "none")
WHYS = {"ended": ("waiting", "ended"), "connect": ("waiting", "connect"),
        "malformed": ("waiting", "malformed"), "rpc": ("waiting", "rpc"),
        "unavailable": ("waiting", REASON_NOT_READY), "throttled": ("refused", REASON_SLOW_DOWN),
        "unimplemented": ("off in game", REASON_NOT_SERVED)}
LINE_KINDS = ("hello", "status", "frame", "contract")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u200b-\u200f\u202a-\u202e\u2066-\u2069]")
_WORD = re.compile(r"[\x21-\x7e]{1,64}")

# What status() keeps of a bridge stderr line (the lead's ruling on review T1022 F4): its level, its
# target and a gRPC status code, each a word of these closed sets, never the message, whose text (an
# error's, a gRPC status message) can be the game's. The bridge logs through `tracing`'s default
# format with no colors (`scsdk/bridge/src/main.rs`): `<time>  WARN <target>: <message> <fields>`, at
# the targets `scbridge` and `sc_telemetry_client` only; its own plain lines start `scbridge: `.
LOG_LEVELS = ("TRACE", "DEBUG", "INFO", "WARN", "ERROR")
LOG_ROOTS = ("scbridge", "sc_telemetry_client")
LOG_TARGETS = LOG_ROOTS + tuple("scbridge::" + m for m in (
    "addr", "dump", "profile", "sample", "sha256", "supervisor", "wire")) + tuple(
    "sc_telemetry_client::" + m for m in ("auth", "backoff", "conn", "contract", "error", "rpc", "stream"))
LOG_OTHER = "other"            # a line of no shape above: counted, and kept as this word alone
GRPC_CODES = {                 # tonic 0.14's Code: its Debug name and its Display text [ref: tonic-0.14.11 src/status.rs]
    "Ok": "The operation completed successfully", "Cancelled": "The operation was cancelled",
    "Unknown": "Unknown error", "InvalidArgument": "Client specified an invalid argument",
    "DeadlineExceeded": "Deadline expired before operation could complete",
    "NotFound": "Some requested entity was not found",
    "AlreadyExists": "Some entity that we attempted to create already exists",
    "PermissionDenied": "The caller does not have permission to execute the specified operation",
    "ResourceExhausted": "Some resource has been exhausted",
    "FailedPrecondition": "The system is not in a state required for the operation's execution",
    "Aborted": "The operation was aborted", "OutOfRange": "Operation was attempted past the valid range",
    "Unimplemented": "Operation is not implemented or not supported", "Internal": "Internal error",
    "Unavailable": "The service is currently unavailable", "DataLoss": "Unrecoverable data loss or corruption",
    "Unauthenticated": "The request does not have valid authentication credentials"}
_CODE_OF_TEXT = {text: name for name, text in GRPC_CODES.items()}
_LOG_HEAD = re.compile(r"\d{4}-\d\d-\d\dT[0-9:.]{1,20}Z?\s+(TRACE|DEBUG|INFO|WARN|ERROR)\s+"
                       r"([a-z_][a-z0-9_]{0,40}(?:::[a-z_][a-z0-9_]{0,40}){0,4}):\s")
_OWN_HEAD = re.compile(r"(?:scbridge|scbridge-mock): ")
_CODE = re.compile(r"code: (?:'([^']{1,100})'|([A-Z][A-Za-z]{1,20})\b)")


def _clean(text, limit=LOG_CHARS):
    return _CONTROL.sub(" ", text)[:limit]


def log_word(line):
    """The words status() keeps of one bridge stderr line: `LEVEL target`, with the gRPC code's name
    when the line carries one (`WARN sc_telemetry_client::stream Unauthenticated`); `scbridge` for
    the bridge's own plain lines; LOG_OTHER for any other line. Each word is from a closed set: a
    target outside LOG_TARGETS is cut to its root, and a root outside LOG_ROOTS is LOG_OTHER."""
    text = _clean(line if isinstance(line, str) else "", LOG_PIECE)
    m = _LOG_HEAD.match(text)
    if m is None:
        return "scbridge" if _OWN_HEAD.match(text) else LOG_OTHER
    level, target = m.group(1), m.group(2)
    root = target.split("::", 1)[0]
    if root not in LOG_ROOTS:
        return LOG_OTHER
    words = [level, target if target in LOG_TARGETS else root]
    for c in _CODE.finditer(text, m.end()):
        name = _CODE_OF_TEXT.get(c.group(1)) if c.group(1) is not None else c.group(2)
        if name in GRPC_CODES:
            words.append(name)
            break
    return " ".join(words)


def _word(v):
    """A printable ASCII word of at most 64 characters, or None: for the hello line's values."""
    return v if isinstance(v, str) and _WORD.fullmatch(v) else None


def _count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _sha256_of(fname):
    h = hashlib.sha256()
    with open(fname, "rb") as fh:
        for piece in iter(lambda: fh.read(1 << 20), b""):
            h.update(piece)
    return h.hexdigest()


def _json_file(fname, limit=1 << 20):
    with open(fname, "rb") as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise ValueError("too large")
    return json.loads(data.decode("utf-8"))


def _drop_keys(node, keys, depth=0):
    """`node` without the keys named, at any depth (dicts and lists), a copy."""
    if depth > 32:
        return None
    if isinstance(node, dict):
        return {k: _drop_keys(v, keys, depth + 1) for k, v in node.items() if k not in keys}
    if isinstance(node, list):
        return [_drop_keys(v, keys, depth + 1) for v in node]
    return node


def check_program(program, build, manifest):
    """None when the program may be started, else one of the fixed reasons (R-S2): `not built`
    (no program, or no readable build.json), `hash differs` (its SHA-256 is not build.json's),
    `pin differs` (build.json's commit is not the manifest's)."""
    try:
        if not os.path.isfile(program):
            return REASON_NOT_BUILT
        info = _json_file(build)
        want = info.get("sha256") if isinstance(info, dict) else None
        commit = info.get("sdk_commit") if isinstance(info, dict) else None
        if not isinstance(want, str) or not isinstance(commit, str):
            return REASON_NOT_BUILT
    except (OSError, ValueError, UnicodeDecodeError):
        return REASON_NOT_BUILT
    try:
        if _sha256_of(program) != want.lower():
            return REASON_HASH
    except OSError:
        return REASON_NOT_BUILT
    try:
        pin = _json_file(manifest)["sdk"]["commit"]
    except (OSError, ValueError, KeyError, TypeError, UnicodeDecodeError):
        return REASON_PIN
    return None if isinstance(pin, str) and pin == commit else REASON_PIN


class SdkReader:
    """The stream through the bridge, in the old reader's interface (module docstring).

    `game_running`: called from the run thread; None is always True. `default_port`: the port
    before `set_port()` gives one; None means no process until then. `fields`: ask the bridge
    for CIG's field catalog (`--fields text`) and hand it out through `fields()`. `program`,
    `build`, `manifest`: the bridge's program, its build.json and the SDK pin (None: the repo's).
    `capture_file`: the bridge also writes CIG's capture there, at most `capture_max` bytes.
    `popen`: how the program is started (tests count the starts). `waiter(event, seconds)`: the
    run loop's wait, ended by the event; None is `event.wait(seconds)`."""

    def __init__(self, live_dir, game_running=None, default_port=None, fields=True, program=None,
                 capture_file=None, capture_max=CAPTURE_MAX, stale_s=STALE_S, clock=time.monotonic,
                 wall=time.time, popen=subprocess.Popen, build=None, manifest=None, waiter=None):
        self.live_dir = str(live_dir)
        self.game_running = game_running
        self.default_port = default_port
        self.want_fields = bool(fields)
        self.program = str(program if program is not None else DEFAULT_PROGRAM)
        self.build_file = str(build if build is not None else Path(self.program).parent / "build.json")
        self.manifest_file = str(manifest if manifest is not None else DEFAULT_MANIFEST)
        self.capture_file = str(capture_file) if capture_file is not None else None
        self.capture_max = int(capture_max)
        self.stale_s = stale_s
        self.clock, self.wall = clock, wall
        self._popen = popen
        self.waiter = waiter
        self._lock = threading.Lock()
        self._life = threading.Lock()
        self._thread = None
        self._run_ev = None            # (stop, wake) of the current run
        self._port = default_port
        self._proc = None
        self._layout = None
        self._readings = None
        self._program_key = None       # (size, write time) the check and the layout were made for
        self._check = None             # that check's reason, or None for passed
        self._frame = None             # newest frame object, its receive time, its number
        self._frame_t = 0.0
        self._frame_no = 0
        self._fields = None
        self._ring = collections.deque(maxlen=RING)       # (sequence, frame, receive time)
        self._events = collections.deque(maxlen=EVENT_KEEP)   # (wall time, events list)
        self._cache = None             # (frame number, snapshot, receive time) of the last good build
        self._failed_no = None
        self._contract = None
        self._streaming = False
        self._log = collections.deque(maxlen=LOG_KEEP)
        self._exit_times = []
        self._exits_mode = False
        self._st = {"source": SOURCE, "state": "stopped", "reason": "", "port": default_port,
                    "bridge": None, "layout": None, "schema": "", "auth": None, "actions": None,
                    "frames": 0, "gap_total": 0, "bad_lines": 0, "long_lines": 0, "decode_errors": 0,
                    "events": 0, "events_dropped": 0, "starts": 0, "exits": 0, "bridge_lines": 0,
                    "missing_readings": []}

    # -- the interface -----------------------------------------------------

    def start(self):
        """Start the run thread, if it is not running. Never blocks."""
        with self._life:
            if self._thread is not None and self._thread.is_alive() and not self._run_ev[0].is_set():
                return
            old = self._thread
            ev = (threading.Event(), threading.Event())
            self._run_ev = ev
            self._thread = threading.Thread(target=self._run, args=(ev, old), name="scdash-sdk", daemon=True)
            self._set(state="starting", reason="")
            self._thread.start()

    def stop(self):
        """Ask the run thread to end the bridge and stop. Never blocks: the bridge's stdin is
        closed by the run thread within GATE_S, and it is killed END_GRACE_S later at most."""
        with self._life:
            ev = self._run_ev
            if ev is not None:
                ev[0].set()
                ev[1].set()

    def join(self, timeout=None):
        """Wait for a stopped run thread to end. True when it has."""
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout)
            return not t.is_alive()
        return True

    def wake(self):
        ev = self._run_ev
        if ev is not None:
            ev[1].set()

    def set_port(self, port):
        """Use this port from now on; a change restarts a running bridge once. Ignored unless 1-65535."""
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
            return self._streaming

    def latest(self, allow_stale=False):
        """(snapshot, age) as `TelemetryReader.latest()` gives it: the snapshot None with no frame,
        or one older than `stale_s` (also while the bridge still says `connected`: a frozen stream
        prints nothing, D4); `allow_stale=True` hands an old one out marked `"stale": True`."""
        with self._lock:
            frame, t, no, cache = self._frame, self._frame_t, self._frame_no, self._cache
            failed = self._failed_no == no
        if frame is None or self._readings is None:
            return None, None
        age = max(0.0, self.clock() - t)
        stale = age > self.stale_s
        if stale and not allow_stale:
            return None, age
        if cache is not None and cache[0] == no:
            out = cache[1]
        else:
            out = None if failed else self._build(frame)
            if out is None:
                with self._lock:
                    if self._frame_no == no:
                        self._failed_no = no
                if cache is None:
                    return None, age
                out, t = cache[1], cache[2]
                age = max(0.0, self.clock() - t)
                stale = age > self.stale_s
                if stale and not allow_stale:
                    return None, age
            else:
                with self._lock:
                    if self._frame_no == no:
                        self._cache = (no, out, t)
        if out.get("stale") != stale:
            out = dict(out, stale=stale)
        return out, age

    def at(self, sequence):
        """The snapshot of the frame with this sequence number among the last RING, or None."""
        with self._lock:
            hit = next(((f, t) for s, f, t in reversed(self._ring) if s == sequence), None)
        if hit is None or self._readings is None:
            return None
        out = self._build(hit[0])
        if out is not None:
            out["stale"] = max(0.0, self.clock() - hit[1]) > self.stale_s
        return out

    def take_events(self):
        """Events since the last call, as `TelemetryReader.take_events()` gives them. Frames the
        bridge lost (its `gap`) took their events with them: counted, never guessed."""
        with self._lock:
            items = list(self._events)
            self._events.clear()
            layout = self._layout
        out, dropped = [], 0
        if layout is None:
            return out
        etype = layout.field_type(layout.frame, readings_mod.EVENTS_PATH[0])
        for t, events in items:
            d = layout.sparse({readings_mod.EVENTS_PATH[1]: events}, etype) if etype else None
            names = readings_mod.events_of({"events": d}) if isinstance(d, dict) else []
            dropped += max(0, len(events) - len(names))
            for name in names:
                if len(out) >= MAX_EVENTS_PER_CALL:
                    dropped += 1
                    continue
                out.append({"source": SOURCE, "kind": "%s.%s" % (SOURCE, name), "name": name, "t": t})
        with self._lock:
            self._st["events"] += len(out)
            self._st["events_dropped"] += dropped
        return out

    def contract(self):
        """None, or {"revision", "details"} from the newest `contract` line of this connection,
        the details in the sparse form without `contract_id`. None at revision 0, with no
        details, and again from every `disconnected` on (D1)."""
        with self._lock:
            c, layout = self._contract, self._layout
        if c is None or layout is None:
            return None
        details = _drop_keys(layout.sparse(c[1], layout.contract), PRIVATE_CONTRACT_KEYS)
        return {"revision": c[0], "details": details if isinstance(details, dict) else {}}

    def fields(self):
        """The newest frame's catalog fields (`--fields text`) without PRIVATE_FIELD_IDS, or None:
        not asked for, none sent, or the frame not fresh."""
        if not self.want_fields:
            return None
        with self._lock:
            f, t = self._fields, self._frame_t
        if not isinstance(f, dict) or self.clock() - t > self.stale_s:
            return None
        return {k: v for k, v in f.items() if k not in PRIVATE_FIELD_IDS}

    def status(self):
        """Counters, fixed words and the hello line's values: never a reading and never a text the
        game sent. Of the bridge's stderr, `bridge_lines` counts the lines and `bridge_log` holds the
        last LOG_KEEP as their level, target and gRPC code (log_word), never a message."""
        with self._lock:
            st = dict(self._st)
            st["missing_readings"] = list(st["missing_readings"])
            st["bridge"] = dict(st["bridge"]) if st["bridge"] else None
            st["connected"] = self._streaming
            st["age"] = round(self.clock() - self._frame_t, 3) if self._frame is not None else None
            st["bridge_log"] = list(self._log)
        return st

    # -- building a snapshot -------------------------------------------------

    def _build(self, frame):
        layout, rdg = self._layout, self._readings
        try:
            out = rdg.build(layout.sparse(frame))
        except Exception:                          # noqa: BLE001 - the table must never take the caller down
            with self._lock:
                self._st["decode_errors"] += 1
            return None
        out.pop("events", None)                    # events come from take_events()
        out["schema"] = layout.hash
        out["stale"] = False
        return out

    # -- the run thread ------------------------------------------------------

    def _set(self, **kw):
        with self._lock:
            self._st.update(kw)

    def _wait(self, ev, seconds):
        if self.waiter is not None:
            self.waiter(ev, seconds)
        else:
            ev.wait(seconds)

    def _gate(self):
        """(open, reason, port)."""
        try:
            running = True if self.game_running is None else bool(self.game_running())
        except Exception:                          # noqa: BLE001 - a gate that fails is shut
            running = False
        with self._lock:
            port = self._port
        if not running:
            return False, REASON_NOT_RUNNING, port
        if port is None:
            return False, REASON_NO_PORT, port
        return True, "", port

    def _run(self, ev, old):
        stop, wake = ev
        if old is not None and old is not threading.current_thread():
            old.join()                             # never two bridges of ours alive
        with self._lock:
            self._exit_times, self._exits_mode = [], False
        next_try = None
        try:
            while not stop.is_set():
                wake.clear()
                is_open, reason, port = self._gate()
                if not is_open:
                    self._set(state="idle", reason=reason)
                    self._wait(wake, GATE_S)
                    continue
                key = self._program_key
                problem = self._ready()
                if problem is not None:
                    self._set(state="no bridge", reason=problem)
                    self._wait(wake, CHECK_S)
                    continue
                if self._program_key != key:
                    continue                       # a fresh check and layout call (up to LAYOUT_TIMEOUT_S): stop and the gate first (R-P3)
                if next_try is not None and self.clock() < next_try:
                    self._wait(wake, min(EXITS_WINDOW_S, next_try - self.clock()))
                    continue
                next_try = None
                unexpected = self._run_once(stop, wake, port)
                if not unexpected:
                    continue
                now = self.clock()
                with self._lock:
                    self._exit_times = [t for t in self._exit_times if now - t <= EXITS_WINDOW_S] + [now]
                    if len(self._exit_times) >= EXITS_MAX:
                        self._exits_mode = True
                    exits_mode = self._exits_mode
                if exits_mode:
                    self._set(state="no bridge", reason=REASON_EXITS)
                    next_try = now + EXITS_RETRY_S
                else:
                    self._set(state="waiting", reason="restarting")
                    next_try = now + RESTART_S
        finally:
            with self._lock:
                self._streaming = False
            self._set(state="stopped", reason="")

    def _ready(self):
        """None when the program passed its check and the layout is loaded, else the reason.
        Both are made once per (size, write time) of the program file."""
        try:
            st = os.stat(self.program)
            key = (st.st_size, st.st_mtime_ns)
        except OSError:
            self._program_key = None
            return REASON_NOT_BUILT
        if key == self._program_key:
            return self._check
        self._program_key = key
        self._check = check_program(self.program, self.build_file, self.manifest_file)
        if self._check is None:
            layout = self._load_layout()
            if layout is None:
                self._check = REASON_NO_LAYOUT
            else:
                rdg = readings_mod.Readings(layout, layout.frame)
                with self._lock:
                    self._layout, self._readings = layout, rdg
                    self._cache, self._failed_no = None, None
                    self._st.update(layout=layout.hash, schema=layout.hash, missing_readings=list(rdg.missing))
        return self._check

    def _spawn(self, command, *rest):
        """The one place the bridge is started: `[program, command, *rest]`, no shell, no window,
        the three pipes, the environment handed on unchanged."""
        if command not in BRIDGE_COMMANDS:
            raise ValueError("not a bridge command")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        return self._popen([self.program, command, *rest], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, creationflags=flags)

    def _load_layout(self):
        try:
            proc = self._spawn("layout")
        except (OSError, ValueError):
            return None
        out = b""
        try:
            out, _ = proc.communicate(timeout=LAYOUT_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            self._kill(proc)
            return None
        except (OSError, ValueError):
            return None
        finally:
            self._close(proc)
        line = out[:MAX_LAYOUT_BYTES].split(b"\n", 1)[0]
        try:
            obj = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None
        layout = Layout.from_line(obj)
        return layout if layout is not None and layout.schema == SCHEMA else None

    def _args(self, port):
        args = ["--live", self.live_dir, "--addr", "%s:%d" % (LOOPBACK, port),
                "--fields", "text" if self.want_fields else "none"]
        if self.capture_file is not None:
            args += ["--capture", self.capture_file, "--capture-max-bytes", str(self.capture_max)]
        return args

    def _run_once(self, stop, wake, port):
        """One run of the bridge, until it ends or is ended. True for an unexpected exit."""
        try:
            proc = self._spawn("run", *self._args(port))
        except (OSError, ValueError):
            with self._lock:
                self._st["starts"] += 1
                self._st["exits"] += 1
            return True
        done = threading.Event()
        with self._lock:
            self._proc = proc
            self._st["starts"] += 1
            self._contract = None
            self._streaming = False
            self._st.update(state="waiting", reason=REASON_CONNECTING)
        out_t = threading.Thread(target=self._read_stdout, args=(proc, done, wake), name="scdash-sdk-out", daemon=True)
        err_t = threading.Thread(target=self._read_stderr, args=(proc,), name="scdash-sdk-err", daemon=True)
        out_t.start()
        err_t.start()
        unexpected = False
        try:
            while True:
                if stop.is_set():
                    break
                if done.is_set():
                    unexpected = True
                    break
                is_open, reason, now_port = self._gate()
                if not is_open or now_port != port:
                    break
                self._wait(wake, GATE_S)
                wake.clear()
        finally:
            self._end(proc)
            out_t.join(2.0)
            err_t.join(2.0)
            self._close(proc)
            with self._lock:
                self._proc = None
                self._streaming = False
                self._contract = None
                self._frame, self._fields, self._cache = None, None, None
                self._st["exits"] += 1
        return unexpected

    @staticmethod
    def _end(proc):
        """stdin closed, END_GRACE_S for the bridge to end, then kill(). Never raises."""
        try:
            proc.stdin.close()
        except (OSError, ValueError, AttributeError):
            pass
        try:
            proc.wait(timeout=END_GRACE_S)
            return
        except subprocess.TimeoutExpired:
            pass
        except OSError:
            pass
        SdkReader._kill(proc)

    @staticmethod
    def _kill(proc):
        """The one end of a process in this module (`test_service.NothingEndsAProcess` pins it): the
        bridge this reader started itself, when it did not end on its stdin's close within
        END_GRACE_S, or its `layout` call passed its limit. Never another process. Never raises."""
        try:
            proc.kill()                        # the bridge this reader started, never another process
        except OSError:
            pass
        try:
            proc.wait(timeout=2.0)
        except (OSError, subprocess.TimeoutExpired):
            pass

    @staticmethod
    def _close(proc):
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if pipe is not None:
                    pipe.close()
            except (OSError, ValueError):
                pass

    def _read_stderr(self, proc):
        """Each stderr line counted (`bridge_lines`) and kept as its words alone (log_word, the
        lead's ruling on review T1022 F4): never its message. A line longer than LOG_PIECE is read
        by its first piece; the rest is skipped, not counted as lines of its own."""
        try:
            whole = True                       # the next piece starts a line
            for raw in iter(lambda: proc.stderr.readline(LOG_PIECE), b""):
                starts, whole = whole, raw.endswith(b"\n")
                if not starts:
                    continue
                word = log_word(raw.decode("utf-8", "replace").rstrip("\r\n"))
                with self._lock:
                    self._log.append(word)
                    self._st["bridge_lines"] += 1
        except (OSError, ValueError):
            pass

    def _read_stdout(self, proc, done, wake):
        """Line by line, split on b"\\n" only; a line over MAX_LINE dropped and counted, a last
        piece without its newline counted as bad. Ends when the pipe closes."""
        try:
            skipping = False
            while True:
                raw = proc.stdout.readline(MAX_LINE)
                if not raw:
                    break
                if not raw.endswith(b"\n"):
                    if len(raw) >= MAX_LINE:
                        if not skipping:
                            with self._lock:
                                self._st["long_lines"] += 1
                        skipping = True
                        continue
                    with self._lock:
                        self._st["bad_lines"] += 1    # a line cut off by the process's end
                    break
                if skipping:
                    skipping = False
                    continue
                self._line(raw)
        except (OSError, ValueError):
            pass
        finally:
            done.set()
            wake.set()

    def _line(self, raw):
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            obj = None
        kind = obj.get("t") if isinstance(obj, dict) else None
        if kind not in LINE_KINDS:
            with self._lock:
                self._st["bad_lines"] += 1
            return
        if kind == "frame":
            self._take_frame(obj)
        elif kind == "status":
            self._take_status(obj)
        elif kind == "contract":
            self._take_contract(obj)
        else:
            hello = {k: _word(obj.get(k)) for k in ("bridge", "sdk_tag", "sdk_commit")}
            self._set(bridge=hello)

    def _take_frame(self, obj):
        frame = obj.get("frame")
        if not isinstance(frame, dict):
            with self._lock:
                self._st["bad_lines"] += 1
            return
        now, when = self.clock(), self.wall()
        gap = _count(obj.get("gap")) or 0
        header = frame.get("header")
        seq = header.get("sequence") if isinstance(header, dict) else None
        seq = seq if _count(seq) is not None else None
        events = frame.get(readings_mod.EVENTS_PATH[0])
        events = events.get(readings_mod.EVENTS_PATH[1]) if isinstance(events, dict) else None
        fields = obj.get("fields") if self.want_fields else None
        with self._lock:
            self._frame, self._frame_t = frame, now
            self._frame_no += 1
            self._fields = fields if isinstance(fields, dict) else None
            if seq is not None:
                self._ring.append((seq, frame, now))
            if isinstance(events, list) and events:
                if len(self._events) == self._events.maxlen:
                    self._st["events_dropped"] += len(self._events[0][1])
                self._events.append((when, events))
            self._st["frames"] += 1
            self._st["gap_total"] += gap

    def _take_status(self, obj):
        state = obj.get("state")
        if state not in STATES:
            with self._lock:
                self._st["bad_lines"] += 1
            return
        auth = obj.get("auth") if obj.get("auth") in AUTHS else None
        with self._lock:
            if auth is not None:
                self._st["auth"] = auth
            if state == "connecting":
                self._streaming = False
                self._st.update(state="waiting", reason=REASON_CONNECTING)
            elif state == "connected":
                self._streaming = True
                self._exit_times, self._exits_mode = [], False
                self._st.update(state="streaming", reason="", actions=_count(obj.get("actions")))
            elif state == "disconnected":
                self._streaming = False
                self._contract = None
                self._frame, self._fields, self._cache = None, None, None
                self._st["state"], self._st["reason"] = WHYS.get(obj.get("why"), WHYS["rpc"])
            elif state == "unauthenticated":
                self._streaming = False
                self._st.update(state="refused", reason=REASON_REFUSED % (auth or "none"))
            else:
                self._streaming = False
                self._st.update(state="refused", reason=REASON_NONE_FOUND)

    def _take_contract(self, obj):
        revision, details = _count(obj.get("revision")), obj.get("details")
        with self._lock:
            if revision is None:
                self._st["bad_lines"] += 1
            elif revision == 0 or not isinstance(details, dict):
                self._contract = None
            else:
                self._contract = (revision, details)


# --------------------------------------------------------------------------- the comparer

def _norm(x, depth=0):
    """Floats to 6 significant digits, through dicts and lists, for equality."""
    if depth > 40:
        return None
    if isinstance(x, float):
        return float("%.6g" % x) if math.isfinite(x) else repr(x)
    if isinstance(x, dict):
        return {k: _norm(v, depth + 1) for k, v in x.items()}
    if isinstance(x, list):
        return [_norm(v, depth + 1) for v in x]
    return x


def _same(a, b):
    if isinstance(a, float) and isinstance(b, float) and math.isfinite(a) and math.isfinite(b):
        return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-12) or _norm(a) == _norm(b)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    return a == b


def diff_paths(a, b, prefix="", out=None, depth=0):
    """The dotted paths where two trees differ (names only, list items as `[]`)."""
    out = [] if out is None else out
    if depth > 40 or len(out) >= 64:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            p = "%s.%s" % (prefix, k) if prefix else str(k)
            if k not in a or k not in b:
                out.append(p)
            else:
                diff_paths(a[k], b[k], p, out, depth + 1)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for x, y in zip(a, b):
            diff_paths(x, y, prefix + "[]", out, depth + 1)
    elif not _same(a, b):
        out.append(prefix or ".")
    return out


COMPARED = ("readings", "withheld", "other")
MAX_DIFF_PATHS = 20
MAX_DIFF_FILES = 20


class Comparer:
    """The old reader (`primary`) beside an SdkReader (`shadow`), plan 4.4. `step()` once a second:
    the primary's newest snapshot is noted by its `other.header.sequence`, and one step later the
    shadow is asked for the same frame (`at()`). Equal: `readings`, `withheld` and `other` equal,
    floats to 6 significant digits. The first MAX_DIFF_FILES differing pairs are written to
    `out_dir` (None: `<data>/telemetry/compare`). Never raises."""

    def __init__(self, primary, shadow, clock=time.monotonic, out_dir=None, wall=time.time):
        self.primary, self.shadow = primary, shadow
        self.clock, self.wall = clock, wall
        if out_dir is None:
            from . import config
            out_dir = config.DATA_DIR / "telemetry" / "compare"
        self.out_dir = Path(out_dir)
        self.paired = self.same = self.differ = self.missed = 0
        self.no_bridge = 0
        self.files = 0
        self.diff_paths = []
        self._pending = None
        self._last_seq = None
        self._first_primary = None
        self._first_shadow = None
        self._shadow_state = None

    def step(self):
        try:
            self._step()
        except Exception:                          # noqa: BLE001 - a comparison never takes the loop down
            pass

    def _step(self):
        now = self.clock()
        st = self.shadow.status()
        state = st.get("state")
        if state == "no bridge" and self._shadow_state != "no bridge":
            self.no_bridge += 1
        self._shadow_state = state
        if self._first_shadow is None and (st.get("frames") or 0) > 0:
            self._first_shadow = now
        if self._pending is not None:
            seq, snap = self._pending
            self._pending = None
            other = self.shadow.at(seq)
            if other is None:
                self.missed += 1
            else:
                self.paired += 1
                a = {k: snap.get(k) for k in COMPARED}
                b = {k: other.get(k) for k in COMPARED}
                if _same(_norm(a), _norm(b)) or _same(a, b):
                    self.same += 1
                else:
                    self.differ += 1
                    for p in diff_paths(a, b):
                        if p not in self.diff_paths and len(self.diff_paths) < MAX_DIFF_PATHS:
                            self.diff_paths.append(p)
                    if self.files < MAX_DIFF_FILES:
                        self._write(seq, a, b)
        snap, _ = self.primary.latest()
        if snap is None:
            return
        if self._first_primary is None:
            self._first_primary = now
        header = snap.get("other", {}).get("header") if isinstance(snap.get("other"), dict) else None
        seq = header.get("sequence") if isinstance(header, dict) else None
        if isinstance(seq, int) and not isinstance(seq, bool) and seq != self._last_seq:
            self._last_seq = seq
            self._pending = (seq, snap)

    def _write(self, seq, a, b):
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(self.wall()))
        dest = self.out_dir / ("%s-%d.json" % (stamp, seq))
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".tmp")
            tmp.write_text(json.dumps({"sequence": seq, "own": a, "sdk": b}, indent=1, default=repr),
                           encoding="utf-8")
            os.replace(tmp, dest)
            self.files += 1
        except OSError:
            pass

    def summary(self):
        """The one line stage S6 reads."""
        st = self.shadow.status()
        first = "none"
        if self._first_primary is not None and self._first_shadow is not None:
            first = "%.1f" % max(0.0, self._first_shadow - self._first_primary)
        return ("stream compare: paired=%d same=%d differ=%d missed=%d bridge_frames=%d bridge_gap=%d "
                "no_bridge=%d first_s=%s" % (self.paired, self.same, self.differ, self.missed,
                                             st.get("frames") or 0, st.get("gap_total") or 0,
                                             self.no_bridge, first))
