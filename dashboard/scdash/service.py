"""The service: the main loop and the life cycle.

One `Service` follows one log for one data folder and serves one port. Everything it is pointed
at is an argument (the data folder, the log, the port, the name of the game's process, the
clock), so the tests and `replay` run beside the live instance without touching it. The lock is
a named mutex whose name follows the data folder.

Life cycle (`run()`):

1. A background start (`run --background`) that finds the `stop` marker in the data folder exits
   at once: a deliberate stop stays stopped.
2. Take the lock. Held by another process: refuse (exit 1). The OS drops a lock when its holder
   dies, so a crashed instance never blocks a start, and a stale `run.json` decides nothing.
3. Something already answering on the port (a program bound to all interfaces would not stop our
   bind to 127.0.0.1) or a failed bind: the port is taken. Its health answer says whether it is
   another dashboard or a foreign program; either way, exit 2.
4. Below-normal priority, a new token, the server started, `run.json` written. An instance no
   command can find (run.json still unwritten after RUN_JSON_GIVE_UP_SECONDS of tries) stops
   with exit 3 rather than stay up where nothing can talk to it or stop it.
5. With no game running, read the last log once (the page shows the last session) and write its
   summary if it has none yet. With a game running, read the current log from the top: a restart
   arrives at the same state as watching live. A read or a write that fails here does
   not end the service: it is logged and tried again on a later turn, as in the loop (a
   scheduled relaunch every five minutes would otherwise make it a crash loop).
6. The loop. Game running: poll the log once a second. Always: look for the game's process every
   10 seconds. When it appears, follow the log; when it goes, read the rest, end the session
   (a crash leaves no quit line, so only the process going away says it is over) and write its
   summary. A summary is written once: its file name comes from the session, and an existing
   file is never rewritten. Each turn, and each piece of a read, stamps the loop's heartbeat: a
   loop that has not turned for LOOP_STALE_SECONDS ends the state stream and refuses pages (T141).
7. Shutdown (the endpoint, Ctrl+C): last state saved, `run.json` removed, lock released.

Stage 3 (the board, dashboard/STATE.md): each turn looks at `data/plan.json` (one stat,
at most once a second), and `board.build()` is called only when one of its inputs changed (the
state, the plan, the user block, whether the game runs) or the service's clock has reached the
last payload's `next_change_ms`; the payload goes out as `board` beside the stage 2 parts. While
the reader catches up on a large log, nothing half-read goes out (an old alert must not flash up
again after a restart), at most one message every CATCH_UP_PUBLISH_SECONDS on a very long one.
The page changes the user block (a view picked by hand, quick timers) through four CHANGE routes;
the main loop and those requests share one lock, so the state is never read half-applied.

Every error inside the loop is caught, logged (repeats counted, not repeated) and passed over.
Two things end it instead, each with an error in the log: run.json that cannot be written (exit
3, above), and the web server's front-end thread gone (exit 4): with no server nothing can reach
the instance, and the next start, or the scheduled relaunch, brings up one that works.

The clock is read here and only here, and handed to what needs it (`clock_facts`, `board.build`);
the state never reads it. Every file is written to a temporary file and renamed into
place, and never through a junction or a symbolic link below the data folder (`link_on_the_way`).
"""
import copy
import functools
import hashlib
import http.client
import json
import logging
import logging.handlers
import math
import os
import queue
import re
import secrets
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import traceback
import unicodedata
from collections import OrderedDict
from pathlib import Path

from . import __version__, board as boardlib, config, refdata, theme as themelib, winutil
from . import actions as actionslib
from . import keys as keyslib                                  # stage K4: the keys and the hands block
from . import catalog as cataloglib                          # PLAN T277 stage P2: the catalog
from . import catalogs as catalogslib                        # stage FW3: the contract and goods catalogs
from . import shops as shoplib                               # T1079: the shop catalog
from . import picks as pickslib                              # PLAN T277 stage P1: the user's picks
from . import pickgroups                                     # stage FW1: the pick groups, the pin
from . import ledger as ledgerlib                            # stage FW5: the ledger
from . import dismiss as dismisslib                          # plan DX: the keys of the boxes the user dismissed
from . import alerts as alertlib                             # stage EA: the dismissed stream warnings that are over
from . import frames as frameslib, framecap as framecaplib  # T619 stage F3: the frame capture
from . import sysstats as sysstatslib                        # T658 stage S2: the stats panel's sampler
from .names import KeptPlaces, LocationNames
from .pipeline import LogReader
from .plan import MAX_QUICK, PlanStore, VIEWS as VIEW_NAMES
from .records import parse_ts
from .server import (CHANGE, PROGRAM, READ, SURROGATES, TOKEN_HEADER, Hub, Server, error_key, json_depth_over,
                     json_text, remember, scrub)
from .state import HANDLE_MISSING, clock_facts
from .words import clean_all, clean_text, clock, day_clock, iso, parse_time
from . import window as windowlib
from . import terminal as terminallib
from .server import ByteStream
from . import windowkey as windowkeylib                     # stage 4b-C: the window's key
from .server import WINDOW_CHANGE, WINDOW_PRIVATE
# Stage 6b-B: the game's stream, held by readouts.py. The stream's own modules stay out of this file:
# it calls getattr, which tests/test_telemetry_path.py forbids in a file that loads one of them.
from . import readouts as readoutslib
# Stage M2: the rig's own buttons (HID since stage H1, read only) and the operator mode made from them.
from . import operatormode as operatorlib, riginput as riginputlib
from . import recorder as recorderlib                       # stage R3: the session recorder
from . import gamepad as gamepadlib                         # T630: the Xbox controller on the Preflight view
from . import closing as closinglib                         # plan T539 §5.8: the closing state's glance
from . import ffb as ffblib                                 # plan T693 stage B3b-1: force feedback
from . import tradedesk as tradelib                         # plan T943 stage TD2: the trade desk
from . import hold as holdlib                               # plan T964 stage SW3: the hold, by the log
from . import daylight as daylightlib                       # plan T1108: day and night on Nyx I
from . import guildjobs as guildlib                          # plan T1127: the Mercenary Guild jobs' strategy

EXIT_OK, EXIT_RUNNING, EXIT_PORT, EXIT_SETUP, EXIT_SERVER = 0, 1, 2, 3, 4

# The main loop's heartbeat (T141). The loop stamps it at each turn and at each piece of a read, so
# a hung loop is told apart from a quiet one by its age alone. A healthy loop's longest gap: its
# wait (at most config.SERVER_CHECK_SECONDS, 10 s, whatever the settings) plus one turn's work,
# which is one read piece of at most config.READ_BUDGET (16 MB: well under a second here; 100 MB
# floods read in under one each), a summary or unmapped.json write under the lock, a change holding
# the lock (milliseconds), and the snapshot's write after it (atomic_write retries about 2 s on a
# held file): about 15 s at the very worst. Twice that is the bound: past it the state stream ends
# and refuses pages (server.Hub's `stalled`), so the page's banner goes up about 2 s later, close to
# its own 33 s for a silent stream. One watchdog thread looks at the stamp every WATCH_SECONDS and
# holds the one verdict that the stream's refusal and `status` both read (review T143: each page's
# thread judged for itself, so the first page to connect during a stall was let in once, and
# `status` said "not turning" 2 s before the streams were refused). LOOP_CONFIRM_SECONDS: a stale
# stamp must stay stale this long before it counts. After the PC wakes from sleep, time.monotonic
# (GetTickCount64 on Python 3.12 here, seen by T143) has counted the sleep while a wait's time-out
# has not (Windows 8 and later [ref: Microsoft Learn, WaitForSingleObject]), so the stamp looks old
# at once; the loop waits in slices of at most WAIT_SLICE_SECONDS against its monotonic deadline, so
# it turns within about a second of the wake, inside the confirm window.
LOOP_STALE_SECONDS = 30.0
LOOP_CONFIRM_SECONDS = 2.0
WATCH_SECONDS = 1.0
WAIT_SLICE_SECONDS = 1.0

SCRIPT = config.DASHBOARD_DIR / "scdash.py"
TS_RE = re.compile(rb"^<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3})Z>")


# ---------------------------------------------------------------------------- files

class Paths:
    """The files of one data folder."""

    def __init__(self, data_dir):
        self.data = Path(data_dir).resolve()
        self.run = self.data / "run.json"
        self.stopped = self.data / "stopped.json"
        self.state = self.data / "state.json"
        self.plan = self.data / config.PLAN_NAME             # written by tools/guide.py build, only read here
        self.unmapped = self.data / "unmapped.json"
        self.places = self.data / config.PLACES_NAME         # T1109: the places the log gives as a number alone
        self.daylight = self.data / daylightlib.NAME         # plan T1108: sunrises and sunsets seen
        self.sessions = self.data / "sessions"
        self.log = self.data / "service.log"
        self.config = self.data / config.CONFIG_NAME
        self.lockfile = self.data / "service.lock"            # the lock off Windows only
        self.telemetry = self.data / "telemetry"              # the stream's captures (`telemetry.capture`)

    def lock(self):
        return winutil.InstanceLock(lock_name(self.data), str(self.lockfile))


def lock_name(data_dir):
    """The mutex name for a data folder: one instance per folder."""
    key = os.path.normcase(str(Path(data_dir).resolve())).encode("utf-8")
    return "scdash-" + hashlib.sha256(key).hexdigest()[:24]


TERMINAL_KEYS_MAX = 8192                         # POST /api/terminal/in: `d` at most this many characters
READOUTS_JOIN_SECONDS = 2.0                      # stage 6b-B: the stop waits this long for the stream's reader
READOUTS_LOG_LINES = 20                          # ... and logs at most this many condition lines per run of the game
READOUTS_SIDE_SECONDS = 5.0                      # plan T981 A4: the game's side is read at most this often (gate shut)
READOUTS_DEFAULT_PORT = 2942                     # ... and with no port of its own, the gate's port is this one
# The game's side as the gate keeps it (`Readouts.game_side()`), each value checked again here so that
# nothing but these words and numbers can reach `status` or the log: flags True, False or None; the port
# 1024 to 65535 or None; the profile one of telemetry_auth's three words or None; `built` True or False.
READOUTS_SIDE_FLAGS = ("enabled", "external", "triggers", "debug")
READOUTS_SIDE_PROFILE = ("read", "missing", "unreadable")
# The two cautions of plan T981 5.6, each one WARNING line per run of the game: the game's side key and the words.
READOUTS_CAUTIONS = (("triggers", "the game's Trigger Actions option is on"),
                     ("external", "the game's local services accept other computers"))
# Plan T1009 stage S4a: the bridge's start and exit lines logged at most this often per run of the game;
# under the tests' fence (GAME_FENCE_ENV) the bridge of the reader the service makes is
# this name in the data folder's telemetry folder, a file nothing makes, so its check says "not built"
# and nothing is ever started; the capture's folder under the data folder.
READOUTS_BRIDGE_LINES = 20
FENCED_BRIDGE = "scdash-test-fenced-bridge.exe"
CAPTURE_FOLDER = "capture"
RIG_JOIN_SECONDS = 1.0                           # stage M2: the stop waits this long for the rig's reader (it ends within a poll)
RIG_LOG_LINES = 20                               # ... and logs at most this many condition lines per run of the game
RIG_PRESS_WAIT_SECONDS = 0.05                    # ... and a press waiting for the loop is taken this soon
# Stage R3, the session recorder (T220's DESIGN.md §6): why it is off with the code's default, the
# longest pause between turns while a recording is asked for (the live switch and the tail's end are
# taken within it with no game running), and the terminal's keys summed into one line this often.
REC_OFF_WORDS = "record.enabled is false in %s" % config.CONFIG_NAME
REC_LOOK_SECONDS = 1.0
REC_KEYS_SECONDS = 10.0
DL_AGE_SECONDS = 600                 # plan T1108 R7: the daylight clocks are judged again this often, for the LAMP lines a day old
UNIVERSE_RATE = 6                    # R12: the universe's clock runs this many times the real one [seen: 6.001 over 8 minutes, Dec 23]
UNIVERSE_MOVED_MS = 60000            # ... and what is left of it after that is recorded again when it moved by more than this
# The only texts a mark from window.py or terminal.py may carry (`_rec_event`): fixed words.
REC_EVENT_WORDS = frozenset({"launcher", "game"})
# T619 stage F3, the frame capture: why it is off with the code's default; how long the worker waits for
# Game.log's display line before a run starts without it; how long the stop waits for the worker (the
# capture's own stop, under 2 s, and the reading of its run file); the file of run names already read.
FRAMES_OFF_WORDS = "frames.enabled is false in %s" % config.CONFIG_NAME
FRAMES_HEAD_WAIT_SECONDS = 180.0
FRAMES_HEAD_POLL_SECONDS = 2.0
FRAMES_JOIN_SECONDS = 4.0
FRAMES_READ_LIST = "runs-read.txt"
FRAMES_WORDS_MAX = 200                           # characters of a failure's words in the pop-up and `status`
# T658 stage S2, the stats panel: why it is off with the code's default; the side event's name on the state
# stream; the stats state word for each of the frame capture's states while the game runs (`_st_snapshot`).
STATS_OFF_WORDS = "stats.enabled is false in %s" % config.CONFIG_NAME
STATS_EVENT = "stats"
TRADE_OFF_WORDS = "trade.enabled is false in %s" % config.CONFIG_NAME     # plan T943 stage TD2
STATS_GAME_STATES = {"waiting": "starting", "starting": "starting", "capturing": "capturing",
                     "unavailable": "unavailable", "failed": "failed"}
RIG_LEAK_WORDS = "stopped reading: a read could not be cancelled, restart the service to read the devices again"
TEMP_PREFIX = ".scdash-tmp-"                      # atomic_write's temporary files, and only theirs
_UNREADABLE = object()                            # Service._read_data_file: the file cannot be read now
_DAMAGED = object()                               # ... it was read and is not a JSON object


def atomic_write(path, data):
    """Write to a temporary file beside `path`, then rename it into place: a crash never leaves
    half a file. A rename can meet a reader holding the old file for a moment on Windows: retried."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    tmp = path.with_name("%s%d-%s-%s.tmp" % (TEMP_PREFIX, os.getpid(), secrets.token_hex(4), path.name))
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(40):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 39 or os.path.isdir(path):     # a folder in its place never goes away by waiting
                    raise
                time.sleep(0.05)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def write_json(path, obj, indent=1):
    """`obj` as JSON, atomically. Never fails on what is in it: `json_text` turns a lone surrogate
    (from a plan, a state file or a request) into U+FFFD and a NaN into null, so state.json, a
    summary or unmapped.json cannot become unsaveable for good (stage 3 review)."""
    atomic_write(path, json_text(obj, indent=indent) + "\n")


def read_json(path):
    """The file's JSON, or None when it is missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def link_on_the_way(root, path, include_self=False):
    """The first junction or symbolic link (any reparse point) below `root` on the way to `path`,
    or None. `root` itself is not looked at (Paths resolves it); `path` itself only with
    `include_self`, for a file opened in place (atomic_write replaces its target, which never
    writes through it). Each part is looked at with lstat, which never follows it, so nothing but
    that name is opened. A path outside `root` is returned as it is: refused."""
    path = Path(path)
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return path
    if not include_self:
        parts = parts[:-1]
    p = Path(root)
    for part in parts:
        p = p / part
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            return None                           # nothing below exists yet: mkdir makes plain folders
        except OSError:
            return p                              # cannot tell: refused
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return p
    return None


# Only the names atomic_write makes: an ASCII pid (Windows' are at most 10 digits), 8 hex digits,
# and the plain ASCII name of one of our files.
TEMP_RE = re.compile(r"\.scdash-tmp-(?P<pid>[1-9][0-9]{0,9})-[0-9a-f]{8}-(?P<name>[0-9A-Za-z._-]{1,100})\.tmp")


def sweep_temp_files(folder):
    """Remove the temporary files `atomic_write` leaves when a process dies between writing and
    renaming: only ours (`.scdash-tmp-<pid>-<hex>-<name>.tmp`, a prefix nothing else uses), and
    only when that process is gone.
    Returns how many were removed."""
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    removed, plist = 0, None
    for name in names:
        m = TEMP_RE.fullmatch(name)
        if not m:
            continue
        pid = int(m.group("pid"))
        if pid == os.getpid():
            continue
        if plist is None:
            plist = winutil.process_list()
        if winutil.process_name(pid, plist) is not None:
            continue                                  # a live writer (a `stop` writing its marker)
        try:
            os.remove(os.path.join(str(folder), name))
            removed += 1
        except OSError:
            pass
    return removed


def summary_name(sm):
    """A session summary's file name: its start (UTC) and build, so names sort by time."""
    build = re.sub(r"[^0-9A-Za-z]", "", str(sm.get("build") or "")) or "x"
    start = sm.get("start")
    if start and re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", start):
        stem = start[:19].replace(":", "-") + "Z"
    else:
        stem = "session-" + hashlib.sha1(str(sm.get("session")).encode("utf-8")).hexdigest()[:12]
    return "%s_%s.json" % (stem, build)


def summary_order(folder, name):
    """The key session summaries sort by, oldest first: a dated name by its start, a
    `session-<hash>` name (a log without a first line) by its file's time."""
    if re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T", name):
        return name[:20]
    try:
        return iso(os.stat(Path(folder) / name).st_mtime).replace(":", "-")[:19] + "Z"
    except OSError:
        return ""


# PLAN T277 §4.3 [user, O1]: the place suggestion after a log-in that names no place. Bounds of the
# walk back over the session summaries: at most this many files opened, each read only when it is
# at most this many bytes.
LAST_SEEN_FILES = 20
LAST_SEEN_BYTES = 1 << 20
_NOT_LOOKED = object()                  # Service._hint_session before the first walk


def _summary_spot(entry, names, ref):
    """The ores.json spot a summary's place entry ({code, name, place, t, how}) resolves to by
    `views.effective_place`'s orders 3 to 5, called on the summary's place (a summary has no view
    context): the place as a spot or a spot's field by name, the spot whose `places` list holds it,
    the spot of its body. `spot_info`'s record, or None."""
    place = entry.get("place") if isinstance(entry.get("place"), str) else None
    code = entry.get("code") if isinstance(entry.get("code"), str) else None
    if place is None and code:
        place = names.place(code)
    if not place:
        return None
    spot = ref.mining_spot(place) or ref.spot_by_places(place)
    if not spot and code:
        e = names.entry(code) or {}
        spot = ref.spot_by_body(e.get("body"), e.get("system"))
    return ref.spot_info(spot) if spot else None


def _read_summary(path):
    """A summary file's JSON object, or None when it is too large, unreadable or not an object."""
    with open(path, "rb") as f:
        raw = f.read(LAST_SEEN_BYTES + 1)
    if len(raw) > LAST_SEEN_BYTES:
        return None
    obj = json.loads(raw.decode("utf-8"))
    return obj if isinstance(obj, dict) else None


def last_seen(folder, current, names, ref, tz=None, linked=None):
    """The place suggestion (PLAN T277 §4.3): (hint, skipped). Walks the session summaries in
    `folder` newest first, the current session's own (its `session` equal to `current`) left out, at
    most LAST_SEEN_FILES files opened, each of at most LAST_SEEN_BYTES. The first summary with a
    place ends the walk with its last place; one with a jump and no place ends it with nothing (the
    user moved, nobody knows where); one with neither is passed over. The place resolves to a spot
    by `_summary_spot`; no spot, no suggestion. The hint is {"spot", "name", "text"}, `text` the
    whole line the page draws: "Last seen: Lyria, Nov 30, 7:56 AM", the time the summary's end (else
    the place's own time) in `tz` (None: the machine's zone). `skipped` counts the summaries that
    could not be read (too large, not JSON, not an object, `places` or `jumps` of the wrong type, a
    last place that is not one, a file behind a link: `linked(path)` says so) and were passed over.
    Never raises: a fault of its own gives (None, skipped). It is never the place: `picks.block`
    shows it only while the effective place is null, and only a pick made from it is one."""
    skipped = 0
    try:
        folder = Path(folder)
        if linked is not None and linked(folder):
            return None, 0
        try:
            files = [p for p in os.listdir(folder) if p.endswith(".json")]
        except OSError:
            return None, 0
        files.sort(key=lambda n: summary_order(folder, n), reverse=True)
        for name in files[:LAST_SEEN_FILES]:
            path = folder / name
            try:
                sm = None if (linked is not None and linked(path)) else _read_summary(path)
            except (OSError, ValueError, RecursionError):     # deep nesting under 1 MB: damaged too (review T312, F1)
                sm = None
            places = sm.get("places", []) if sm is not None else None
            jumps = sm.get("jumps", []) if sm is not None else None
            if not isinstance(places, list) or not isinstance(jumps, list) or (
                    places and not isinstance(places[-1], dict)):
                skipped += 1
                continue
            if current is not None and sm.get("session") == current:
                continue
            if places:
                info = _summary_spot(places[-1], names, ref)
                if not info:
                    return None, skipped
                when = next((t for t in (parse_time(sm.get("end")), parse_time(places[-1].get("t")))
                             if t is not None), None)
                text = "Last seen: %s" % info["name"] + (", %s" % day_clock(when, tz) if when is not None else "")
                return {"spot": info["spot"], "name": info["name"], "text": text}, skipped
            if jumps:
                return None, skipped
        return None, skipped
    except Exception:                                  # noqa: BLE001 - the suggestion never stops the service
        return None, skipped


# Stage FW5: the ledger's walk back over the session summaries. Bounds: at most this
# many files opened, each read only when it is at most this many bytes; the walk also stops after the
# first summary that ended more than `ledger.WEEK_S` before now.
LEDGER_FILES = 200
LEDGER_BYTES = 1 << 20


def _read_ledger_summary(path):
    """A summary file's parsed JSON value, or None when it is over LEDGER_BYTES."""
    with open(path, "rb") as f:
        raw = f.read(LEDGER_BYTES + 1)
    if len(raw) > LEDGER_BYTES:
        return None
    return json.loads(raw.decode("utf-8"))


def ledger_walk(folder, current, now, pending=(), linked=None):
    """The ledger's walk: (digests, reached_back, skipped, opened), the digests
    (`ledger.digest`) newest first for `ledger.build`.

    The summaries in `folder` and those in `pending` (summaries the service has queued and not yet
    written: a write that failed or waits for its retry) are taken together, newest first by
    `summary_order` (a pending one by the name it will be written under; one without a dated name is
    the newest). The current session's own (its `session` equal to `current`) is left out, and so is
    a file of a session a pending summary already gives. Each file is read only when it is at most
    LEDGER_BYTES; one that is larger, unreadable, not JSON, nested too deep, not a summary
    `ledger.digest` can read, or behind a link (`linked(path)`; the folder itself too) is skipped and
    counted in `skipped`. The walk stops after the first summary whose `end` is more than
    `ledger.WEEK_S` before `now` (`reached_back` true), or once LEDGER_FILES files have been opened
    (`opened`). Never raises: a fault of its own ends the walk with what it has."""
    digests, skipped, opened = [], 0, 0
    try:
        folder = Path(folder)
        items, given = [], set()
        for sm in pending or ():
            if not isinstance(sm, dict) or (sm.get("ended") or {}).get("how") == "running":
                continue
            sid = sm.get("session")
            if not sid or sid == current:
                continue
            name = summary_name(sm)
            items.append((name[:20] if re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T", name) else "~", None, sm))
            given.add(sid)
        if linked is None or not linked(folder):
            try:
                names = [n for n in os.listdir(folder) if n.endswith(".json")]
            except OSError:
                names = []
            items.extend((summary_order(folder, n), n, None) for n in names)
        items.sort(key=lambda x: x[0], reverse=True)
        for _, name, sm in items:
            if name is not None:
                if opened >= LEDGER_FILES:
                    break
                opened += 1
                path = folder / name
                try:
                    sm = None if (linked is not None and linked(path)) else _read_ledger_summary(path)
                except (OSError, ValueError, RecursionError):     # not JSON, not UTF-8, nested too deep
                    sm = None
                d = ledgerlib.digest(sm) if sm is not None else None
                if d is None:
                    skipped += 1
                    continue
                if d["session"] is not None and (d["session"] == current or d["session"] in given):
                    continue
            else:
                d = ledgerlib.digest(sm)
                if d is None:
                    continue
            digests.append(d)
            end = parse_time(d["end"])
            if end is not None and now - end > ledgerlib.WEEK_S:
                return digests, True, skipped, opened
        return digests, False, skipped, opened
    except Exception:                                  # noqa: BLE001 - the ledger never stops the service
        return digests, False, skipped, opened


def valid_run(obj):
    return (isinstance(obj, dict) and isinstance(obj.get("pid"), int) and isinstance(obj.get("port"), int)
            and isinstance(obj.get("started"), str) and isinstance(obj.get("token"), str))


# ---------------------------------------------------------------------------- clocks and probes

class LiveClock:
    """The system clock. The page computes "now" from its own clock: same PC, same time."""

    def now(self):
        return time.time()

    def anchor(self):
        return {"rate": 1.0, "real": 0, "virtual": 0}


class ReplayClock:
    """A clock that runs `speed` times faster from the replayed log's first time, and stops at
    its last time once the feed is done. The page gets its anchor and computes the same time."""

    def __init__(self, start_t, speed):
        self.start_t = start_t
        self.speed = float(speed)
        self._m0 = time.monotonic()
        self._real0 = time.time()
        self._frozen = None

    def now(self):
        if self._frozen is not None:
            return self._frozen
        return self.start_t + (time.monotonic() - self._m0) * self.speed

    def freeze(self, t=None):
        self._frozen = self.now() if t is None else t

    def anchor(self):
        if self._frozen is not None:
            return {"rate": 0.0, "real": 0, "virtual": round(self._frozen * 1000)}
        return {"rate": self.speed, "real": round(self._real0 * 1000), "virtual": round(self.start_t * 1000)}


# No test service may see the real game (T141): the tests set this variable for the whole run and in
# every process they start (tests/scdash_testlib.py, as SCDASH_SCHTASKS), and with it a probe asked
# for the game's own name (config.DEFAULTS["game_process"], any case, any folder before it) looks for
# FENCED_GAME, a name no program has. A test's stand-in game has a name of its own, looked for as
# given. Before, about two dozen test instances (spawned or run without `--process`) looked for the
# real StarCitizen.exe, and saw it whenever the user was playing.
GAME_FENCE_ENV = "SCDASH_TEST_NO_GAME"
FENCED_GAME = "scdash-test-fenced-game.exe"


def fenced_game_name(name):
    """The name a probe looks for: `name`, or FENCED_GAME for the real game's under the tests."""
    base = re.split(r"[\\/]", str(name or ""))[-1].lower()
    if os.environ.get(GAME_FENCE_ENV) and base == str(config.DEFAULTS["game_process"]).lower():
        return FENCED_GAME
    return name


class FencedFrameSource:
    """T619 stage F3: the frame source under the tests' fence (GAME_FENCE_ENV) when a test gives none, so
    no test instance ever reaches PresentMon: every run it is asked for ends at once as unavailable."""
    name = "fenced"

    def open(self, pid):
        raise framecaplib.SourceUnavailable("no frame source under the tests' fence")

    def frames(self):
        raise framecaplib.SourceEnded()

    def close(self):
        pass


class FencedStatsSource:
    """T658 stage S2: a stats source under the tests' fence (GAME_FENCE_ENV) when a test gives none, so no
    test instance ever reaches NVML or the performance counters: it cannot be opened."""

    def open(self):
        raise sysstatslib.SourceGone("not in a test")

    def read(self):
        raise sysstatslib.SourceGone("not in a test")

    def close(self):
        pass


def fenced_stats_sources():
    return {name: FencedStatsSource() for name in sysstatslib.SOURCE_NAMES}


def fr_failure_words(why):
    """T619 stage F3: the pop-up's words for a run that ended badly (`FrameCapture.status()`'s words)."""
    why = str(why or "")
    if why == "size limit":
        return "Stopped at the run file's size limit (16 MB); the next game start captures again"
    if why == "write failed":
        return "Stopped: the run file could not be written"
    if why.startswith("source failed: "):
        return "Stopped: " + why[len("source failed: "):]
    if why.startswith("capture failed: "):
        return "Stopped by a fault in the capture: " + why[len("capture failed: "):]
    return "Stopped: " + (why or "the run ended")


# Stage L1: the RSI Launcher's name is fenced the same way, so no test
# instance can take the user's running launcher for one of its own: under the tests a look for
# config.LAUNCHER_PROCESS (any case, any folder before it) looks for FENCED_LAUNCHER instead. The
# one place every look at the launcher takes its name from (`Service.launcher_process`; stage LW too).
FENCED_LAUNCHER = "scdash-test-fenced-launcher.exe"


def fenced_launcher_name(name):
    """The name a look for the RSI Launcher uses: `name`, or FENCED_LAUNCHER for the real one's
    under the tests."""
    base = re.split(r"[\\/]", str(name or ""))[-1].lower()
    if os.environ.get(GAME_FENCE_ENV) and base == config.LAUNCHER_PROCESS.lower():
        return FENCED_LAUNCHER
    return name


class ProcessProbe:
    """Is the game running? By its name in the system's process list; no process is opened.

    Stage L1: with `launcher` (a name, already fenced), the same snapshot of the list also gives
    the ids of the processes with that name, in `launcher_pids` (a tuple; None until a look has
    read the list, and again from the start of each look, so a failed look leaves None).

    Stage H2: the same snapshot gives the game's own ids, in `game_pids`
    (a tuple, the same rule: None until a look has read the list and from the start of each look),
    which the rig's reader compares a press's foreground window with. Never logged or in `status`."""

    def __init__(self, name, launcher=None):
        self.name = fenced_game_name(name)
        self.launcher = launcher
        self.launcher_pids = None
        self.game_pids = None

    def running(self):
        self.game_pids = None
        if not self.launcher:
            plist = winutil.process_list()
            self.game_pids = tuple(pid for pid, exe in plist if (exe or "").lower() == self.name.lower())
            return winutil.process_running(self.name, plist)
        self.launcher_pids = None
        plist = winutil.process_list()
        self.launcher_pids = self._launcher_ids(plist)
        self.game_pids = tuple(pid for pid, exe in plist if (exe or "").lower() == self.name.lower())
        return winutil.process_running(self.name, plist)

    def look_for_launcher(self):
        """Stage L1 (T191): a look for the launcher alone, between the game checks: the same kind of
        snapshot as `running()`'s, no process opened, `launcher_pids` set the same way; what it says
        of the game is not used. Nothing without a launcher name."""
        self.launcher_pids = None
        if not self.launcher:
            return
        self.launcher_pids = self._launcher_ids(winutil.process_list())

    def _launcher_ids(self, plist):
        """The ids of the processes in `plist` with the launcher's name: the whole name, in any case,
        never a part of one. The one match both looks use (review T196)."""
        want = self.launcher.lower()
        return tuple(pid for pid, exe in plist if (exe or "").lower() == want)


def line_time(line):
    m = TS_RE.match(line)
    if not m:
        return None
    try:
        return parse_ts(m.group(1).decode("ascii"))
    except ValueError:
        return None


def log_span(path):
    """(first time, last time) of a log, from its head and its last 256 KB."""
    with winutil.open_shared(path) as f:
        size = f.seek(0, 2)
        f.seek(0)
        head = f.read(4096)
        f.seek(max(0, size - 256 * 1024))
        tail = f.read()
    first = line_time(head.split(b"\n", 1)[0])
    last = None
    for line in reversed(tail.split(b"\n")):
        last = line_time(line)
        if last is not None:
            break
    return first, last


def copy_log(src, dest):
    """Copy a log as it is now into `dest`, reading it in 1 MB pieces with full sharing and
    closing it at once: a replay of the live Game.log must not hold it open."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with winutil.open_shared(src) as f, open(dest, "wb") as out:
        while True:
            piece = f.read(1 << 20)
            if not piece:
                break
            out.write(piece)
    return dest


class ReplayFeeder(threading.Thread):
    """Writes a past log into a fresh file of the replay's own, line by line, as the replay clock
    reaches each line's time. The service follows that file the way it follows Game.log, so a
    replay exercises the same reading code. Acts as the replay's "game process": running until
    the whole log has been written. `source` is a copy in the replay's own folder (`copy_log`),
    which the feeder may hold open for as long as the replay runs."""

    def __init__(self, source, dest, clock, logger=None):
        super().__init__(name="scdash-replay", daemon=True)
        self.source = Path(source)
        self.dest = Path(dest)
        self.clock = clock
        self.logger = logger
        self.done = False
        self.bytes_written = 0
        self.lines_written = 0
        self._stop = threading.Event()

    def running(self):
        return not self.done

    def stop(self):
        self._stop.set()

    def run(self):
        last_t = None
        try:
            last_t = self._feed()
        except Exception:                              # noqa: BLE001
            if self.logger:
                self.logger.exception("replay feed failed")
        finally:
            self.clock.freeze(last_t)
            self.done = True

    def _feed(self):
        self.dest.parent.mkdir(parents=True, exist_ok=True)
        last_t = None
        with open(self.source, "rb") as src, open(self.dest, "wb") as out:
            pending = []
            size = 0
            carry = b""

            def flush():
                nonlocal size
                if pending:
                    data = b"".join(pending)
                    out.write(data)
                    out.flush()
                    self.bytes_written += len(data)
                    self.lines_written += len(pending)
                    pending.clear()
                    size = 0

            while not self._stop.is_set():
                chunk = src.read(1 << 20)
                if not chunk:
                    break
                lines = (carry + chunk).split(b"\n")
                carry = lines.pop()
                for line in lines:
                    t = line_time(line)
                    if t is not None:
                        if t > self.clock.now():
                            flush()
                            while not self._stop.is_set():
                                ahead = t - self.clock.now()
                                if ahead <= 0:
                                    break
                                self._stop.wait(min(0.2, ahead / self.clock.speed))
                            if self._stop.is_set():
                                return last_t
                        last_t = t
                    pending.append(line + b"\n")
                    size += len(line) + 1
                    if size > (256 << 10):
                        flush()
            if carry and not self._stop.is_set():
                pending.append(carry)
            flush()
        return last_t


# ---------------------------------------------------------------------------- the user block

# What the page may change (the user block of state.json is the only record of it). Each
# change is an operation, so that changes made while state.json could not be read yet are applied
# again on top of what the file holds once it can be (`Service._load_user`): neither side is lost.
#   ("view", record or None)   a view picked by hand (board.pick), or none (Live, or dropped)
#   ("add", timer)             a quick timer, as board.add_quick_timer made it
#   ("remove", "quick:<id>")   a quick timer removed
#   ("picks_ores", {"ores", "ores_at", "over"})   the picked ores set whole (PLAN T277 §4.2)
#   ("picks_place", record or None)               the place picked by hand, or none (cleared, dropped)
#   ("picks_show", plan key or None)              what the picks are shown over (`over`)
#   ("picks_group", {"group", "value"})           a pick group set whole (stage FW1)
#   ("picks_group_show", plan key or None)        what picked goods are shown over (goods' `over`)
#   ("picks_pin", record or None)                 the pinned contract, or none (cleared, dropped)
#   ("tracker_dismiss", mission id)               a carried contract dismissed (stage FW5)
#   ("tracker_prune", [mission ids])              the dismissed ids kept: only those still carried rows
#   ("dismiss", box key)                          a box dismissed on the page (plan DX §5.2): the key
#                                                 moved to the end of dismissed.keys, the oldest past 200 gone
#   ("dismiss_notes", note key or None)           the note keys forgotten (plan DX §5.5): every alert key
#                                                 kept, and of the note keys only this one (None: none)
#   ("dismiss_over", [box keys])                  the keys of the stream's alerts whose warning is over
#                                                 (stage EA, `alerts.stream_over`) forgotten; the rest kept
#   ("trade_pin", record or None)                 the pinned trade run (plan T943 R-N2), replaced whole;
#                                                 None unpins (the key then absent)
#   ("trade_gone", [lot ids])                     the lots the user said are not carried (plan T964 H-V6),
#                                                 set whole; the oldest past 30 gone; [] the key absent

def _picks_of(out):
    p = out.get("picks")
    return dict(p) if isinstance(p, dict) else pickslib.empty()


def _dismissed_of(out):
    t = out.get("tracker")
    ids = t.get("dismissed") if isinstance(t, dict) else None
    return [x for x in ids if isinstance(x, str)] if isinstance(ids, list) else []


def _dismissed_keys_of(out):
    d = out.get("dismissed")
    return dismisslib.clean(d.get("keys"))[0] if isinstance(d, dict) else []


def apply_user_op(user, op):
    """The user block with one operation applied (a new dict; `user` is not changed)."""
    out = dict(user) if isinstance(user, dict) else {}
    kind, value = op
    if kind == "view":
        if value is None:
            out.pop("view", None)
        else:
            out["view"] = value
    elif kind == "add":
        timers = [x for x in out.get("timers") or [] if isinstance(x, dict)] \
            if isinstance(out.get("timers"), list) else []
        if not any(x.get("id") == value.get("id") for x in timers):
            timers.append(value)
        out["timers"] = timers[-MAX_QUICK:]
    elif kind == "remove":
        out = boardlib.remove_quick_timer(out, value)
    elif kind == "picks_ores":
        out["picks"] = dict(_picks_of(out), ores=value["ores"], ores_at=value["ores_at"], over=value["over"])
    elif kind == "picks_place":
        out["picks"] = dict(_picks_of(out), place=value)
    elif kind == "picks_show":
        out["picks"] = dict(_picks_of(out), over=value)
    elif kind == "picks_group":
        out["picks"] = dict(_picks_of(out), **{value["group"]: value["value"]})
    elif kind == "picks_group_show":
        p = _picks_of(out)
        goods = p.get("goods") if isinstance(p.get("goods"), dict) else pickgroups.set_group("goods", [], None)
        out["picks"] = dict(p, goods=dict(goods, over=value))
    elif kind == "picks_pin":
        p = _picks_of(out)
        if value is None:
            p.pop("pin", None)                     # absent with nothing pinned, never null
        else:
            p["pin"] = value
        out["picks"] = p
    elif kind == "tracker_dismiss":
        ids = [x for x in _dismissed_of(out) if x != value] + [value]
        out["tracker"] = {"dismissed": ids[-ledgerlib.MAX_DISMISSED:]}     # past 30 the oldest goes first
    elif kind == "tracker_prune":
        keep = set(value)
        out["tracker"] = {"dismissed": [x for x in _dismissed_of(out) if x in keep]}
    elif kind == "dismiss":
        out["dismissed"] = {"keys": dismisslib.added(_dismissed_keys_of(out), value)}
    elif kind == "dismiss_notes":
        out["dismissed"] = {"keys": dismisslib.notes_kept(_dismissed_keys_of(out), value)}
    elif kind == "dismiss_over":
        out["dismissed"] = {"keys": [k for k in _dismissed_keys_of(out) if k not in value]}
    elif kind == "trade_pin":
        if value is None:
            out.pop("trade_pin", None)
        else:
            out["trade_pin"] = value
    elif kind == "trade_gone":
        ids = list(value)[-tradelib.MAX_GONE:]
        if ids:
            out["trade_gone"] = ids
        else:
            out.pop("trade_gone", None)
    return out


def trade_gone_of(user):
    """The user block's `trade_gone` (plan T964 H-V6): lot ids, each once, the newest MAX_GONE, in order."""
    given = user.get("trade_gone") if isinstance(user, dict) else None
    out = []
    for x in given[-4 * tradelib.MAX_GONE:] if isinstance(given, list) else []:
        if isinstance(x, str) and tradelib.LOT_RE.fullmatch(x) and x not in out:
            out.append(x)
    return out[-tradelib.MAX_GONE:]


TRACKER_TAIL = 4 * ledgerlib.MAX_DISMISSED          # entries of tracker.dismissed looked at, from its end


def tracker_from_file(raw):
    """The user block's `tracker` (ruling U17) as the service keeps it, from what
    state.json held there (any JSON value), and a list of what was left out: {"dismissed": [mission
    id, ...]}, each id as `ledger.mission_key` takes it (a text of at most 40 characters in a mission
    id's shape), each once, at most 30 (the newest, the list's end, kept). Only the list's last
    TRACKER_TAIL entries are looked at (a bounded tail, as `plan.clean_user` reads the timers): what
    comes before them is left out and counted, so a list of any length is read in the same time
    (review of FW5, F-A: 60,000 ids took 15 s under the lock). None when the value is not an object.
    Never raises."""
    if not isinstance(raw, dict):
        return None, ["a tracker that is not an object"]
    left_out, ids, seen, bad = [], [], set(), 0
    given = raw.get("dismissed", [])
    if not isinstance(given, list):
        left_out.append("a tracker.dismissed that is not a list")
        given = []
    cut = max(0, len(given) - TRACKER_TAIL)
    for x in given[cut:]:
        key = ledgerlib.mission_key(x)
        if key is None or key in seen:
            bad += 1
        else:
            seen.add(key)
            ids.append(key)
    if bad:
        left_out.append("%d dismissed contract id(s) that were not mission ids, or doubled" % bad)
    over = cut + max(0, len(ids) - ledgerlib.MAX_DISMISSED)
    if over:
        left_out.append("%d dismissed contract id(s) over %d" % (over, ledgerlib.MAX_DISMISSED))
        ids = ids[-ledgerlib.MAX_DISMISSED:]
    other = [k for k in raw if k != "dismissed"]
    if other:
        left_out.append("%d tracker key(s) it does not know" % len(other))
    return {"dismissed": ids}, left_out


def dismissed_from_file(raw):
    """The user block's `dismissed` (plan DX §5.2) as the service keeps it, from what state.json held
    there (any JSON value), and a list of what was left out: {"keys": [box key, ...]}, each a
    `dismiss.KEY_RE` text, each once, at most dismiss.MAX_KEYS (the newest, the list's end, kept).
    Only the list's last dismiss.KEY_TAIL entries are looked at (`dismiss.clean`), so a list of any
    length is read in the same time. None when the value is not an object. Never raises."""
    if not isinstance(raw, dict):
        return None, ["a dismissed that is not an object"]
    keys, left_out = dismisslib.clean(raw.get("keys"))
    other = [k for k in raw if k != "keys"]
    if other:
        left_out = left_out + ["%d dismissed key(s) it does not know" % len(other)]
    return {"keys": keys}, left_out


def user_block_from_file(raw):
    """The user block as the service keeps it, from what state.json held (any JSON value), and a
    list of what was left out (for one log line). Never raises on what the file held.

    - `timers`: the quick timers the board can show, as `plan.clean_user` reads them (at most
      MAX_QUICK, each with a label, a ready time and a unique id), stored under the very ids the
      page is shown, so that removing by the shown id always finds the timer (the wiring review,
      finding B: a doubled or odd id was renamed on the board and could not be removed). A timer
      the board could never show is left out.
    - `view`: the hand pick as `clean_user` takes it, or none.
    - `picks` (PLAN T277 §4.2): the user's picks as `picks.clean` reads them (shape and bounds; what
      it leaves out is listed); kept when the file held an object there, absent otherwise.
    - `tracker` (stage FW5): the dismissed carried contracts as `tracker_from_file`
      reads them (bounded; what it leaves out is listed); kept when the file held an object there.
    - `dismissed` (plan DX §5.2): the dismissed boxes' keys as `dismissed_from_file` reads them
      (bounded; what it leaves out is listed); kept when the file held an object there.
    - Any other key is kept for a later stage when its name is a text of at most 64 characters,
      its value nests at most MAX_USER_EXTRA_DEPTH deep, and all such keys together are at most
      MAX_USER_EXTRA_KEYS keys and MAX_USER_EXTRA_BYTES of JSON (findings A and D: a value nested
      2,000 deep wiped the block, and a 20 MB key was rewritten at every save)."""
    from .plan import clean_user
    raw = raw if isinstance(raw, dict) else {}
    left_out = []
    shown = clean_user({"timers": raw.get("timers"), "view": raw.get("view")})
    out = {}
    if shown["timers"]:
        out["timers"] = [{"id": t["id"], "label": t["label"], "added_at": iso(t["added_t"]) if t["added_t"] else None,
                          "ready_at": iso(t["ready_t"])} for t in shown["timers"]]
    given = [x for x in raw.get("timers") or [] if isinstance(x, dict)] if isinstance(raw.get("timers"), list) else []
    if len(given) > len(shown["timers"]):
        left_out.append("%d quick timer(s) the page could not show" % (len(given) - len(shown["timers"])))
    if shown["view"] is not None:
        out["view"] = shown["view"]
    elif raw.get("view") is not None:
        left_out.append("a hand pick the page could not use")
    if "picks" in raw:
        picks, why = pickslib.clean(raw.get("picks"))
        left_out.extend(why)
        if isinstance(raw.get("picks"), dict):
            out["picks"] = picks
    if "tracker" in raw:
        tracker, why = tracker_from_file(raw.get("tracker"))
        left_out.extend(why)
        if tracker is not None:
            out["tracker"] = tracker
    if "dismissed" in raw:
        dismissed, why = dismissed_from_file(raw.get("dismissed"))
        left_out.extend(why)
        if dismissed is not None:
            out["dismissed"] = dismissed
    if "trade_pin" in raw:                         # plan T943 R-N2: the pinned trade run, in its shape or none
        pin = tradelib.clean_pin(raw.get("trade_pin"))
        if pin is not None:
            out["trade_pin"] = pin
        elif raw.get("trade_pin") is not None:
            left_out.append("a trade pin it could not read")
    if "trade_gone" in raw:                        # plan T964 H-V6: the lots taken off the desk, ids only
        gone = trade_gone_of(raw)
        if gone:
            out["trade_gone"] = gone
        if not isinstance(raw.get("trade_gone"), list) or len(gone) < len(raw["trade_gone"]):
            left_out.append("a lot id it could not read")
    size, extra = 0, 0
    for k, v in raw.items():
        if k in ("timers", "view", "picks", "tracker", "dismissed", "trade_pin", "trade_gone"):
            continue
        why = None
        if not isinstance(k, str) or len(k) > 64:
            why = "a key name over 64 characters"
        elif extra >= config.MAX_USER_EXTRA_KEYS:
            why = "more than %d keys" % config.MAX_USER_EXTRA_KEYS
        elif json_depth_over(v, config.MAX_USER_EXTRA_DEPTH):
            why = "nested deeper than %d" % config.MAX_USER_EXTRA_DEPTH
        else:
            n = len(json_text(v))
            if size + n > config.MAX_USER_EXTRA_BYTES:
                why = "over %d KB together" % (config.MAX_USER_EXTRA_BYTES // 1024)
            else:
                size += n
        if why:
            left_out.append("%r (%s)" % (str(k)[:40], why))
            continue
        extra += 1
        out[k] = v
    return scrub(out), left_out


# What a request to a changing route may carry (every input bounded).
MAX_LABEL_IN = 60                                    # a quick timer's label, as plan.quick_timer keeps it
MINUTES_RANGE = (0.5, 24 * 60.0)                     # a quick timer's length, as plan.quick_timer takes it
# A quick timer's id as the payload gives it: "quick:" and an id of plan.ID_RE's characters, with
# room for the "-2" plan.clean_user adds to a doubled one.
QUICK_ID_RE = re.compile(r"quick:[A-Za-z0-9_.:-]{1,48}")


def shown_path(path):
    """A path as `status` shows it: the user's profile folder (which holds the Windows user name)
    written as %USERPROFILE%. Python itself, a replay's temporary folder and anything under
    AppData sit there."""
    text = str(path)
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    if home and home != "~":
        home = os.path.normpath(home)
        if os.path.normcase(text).startswith(os.path.normcase(home + os.sep)) or \
                os.path.normcase(text) == os.path.normcase(home):
            return "%USERPROFILE%" + text[len(home):]
    return text


def visible(ch):
    """Does `ch` show as something on its own: a letter, a digit, punctuation or a symbol? Not a
    space, a control or format character (zero-width ones, a soft hyphen, tag characters), a
    private-use or unassigned code point, or a combining mark (it only changes the character
    before it)."""
    return unicodedata.category(ch)[0] in "LNPS"


# ---------------------------------------------------------------------------- the terminal's private folder (stage 4b-B)

PRIVATE_ENV = "SCDASH_PRIVATE"           # the private folders' base: the tests set it; no option does


def private_base():
    """Where the instances' private folders live: SCDASH_PRIVATE, else %LOCALAPPDATA%\\scdash (a
    folder only the user can write [seen 2026-11-28]), else, off Windows or with no LOCALAPPDATA,
    ~/.scdash."""
    given = os.environ.get(PRIVATE_ENV)
    if given:
        return Path(given)
    local = os.environ.get("LOCALAPPDATA") if winutil.IS_WINDOWS else None
    return Path(local) / "scdash" if local else Path.home() / ".scdash"


def private_folder(data_dir, given=None, make=False):
    """The terminal's own folder for the instance of `data_dir` (dashboard/STATE.md, "The
    terminal"): `given` (Service(private_dir=)) when given, else
    <private_base()>\\instances\\<the 24 hex digits of lock_name(data_dir)>. The one function the
    service uses, and `open` (stage 4b-C). Every part from the base down is looked at with lstat:
    a junction, a link or a file there raises OSError. With `make`, a missing part is made (on first
    use); without, the folder is returned as it is, made or not."""
    if given is not None:
        folder = Path(given)
        parts = [folder]
    else:
        base = private_base()
        folder = base / "instances" / lock_name(data_dir)[len("scdash-"):]
        parts = [base, base / "instances", folder]
    for i, part in enumerate(parts):
        try:
            st = os.lstat(part)
        except FileNotFoundError:
            if not make:
                return folder
            part.mkdir(parents=(i == 0), exist_ok=True)
            st = os.lstat(part)
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError("the terminal's folder %s is a junction or a link" % part.name)
        if not stat.S_ISDIR(st.st_mode):
            raise OSError("the terminal's folder %s is not a folder" % part.name)
    return folder


class PrivateFiles:
    """The terminal's files in the private folder (`terminal.Terminal`'s `files`): each read with a
    size bound and never through a link, each written the way the data files are (a temporary file,
    then a rename), the folder made on the first write."""

    def __init__(self, data_dir, given=None):
        self.data_dir = data_dir
        self.given = given

    def folder(self, make=False):
        return private_folder(self.data_dir, self.given, make)

    def read(self, name, limit):
        """The file's bytes, or None when it is missing, a link, not a plain file or over `limit`."""
        path = self.folder() / name
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return None
        with open(path, "rb") as f:
            data = f.read(limit + 1)
        return data if len(data) <= limit else None

    def write(self, name, data):
        path = self.folder(make=True) / name
        try:
            st = os.lstat(path)
            if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise OSError("%s is a junction or a link" % name)
        except FileNotFoundError:
            pass
        atomic_write(path, data)
        return path

    def remove(self, name):
        """Stage 4b-C (a ticket used up): the file removed. The folder is looked at as for a read;
        a link in the file's place is removed itself, never what it points at. OSError when it
        cannot be removed; nothing there is fine."""
        try:
            os.unlink(self.folder() / name)
        except FileNotFoundError:
            pass


class BadRequest(Exception):
    """A changing request whose body does not fit: 400 with the reason."""


def body_fields(body, required, optional=()):
    """The body's fields, exactly: every required one present, nothing unknown."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    unknown = sorted(set(body) - set(required) - set(optional))
    if unknown:
        raise BadRequest("unexpected field %r" % unknown[0][:40])
    missing = [k for k in required if k not in body]
    if missing:
        raise BadRequest("missing field %r" % missing[0])
    return body


def contract_key(c):
    """A short, stable key for an unmapped contract in data/unmapped.json."""
    raw = "\x1f".join(str(c.get(k) or "") for k in ("contract", "generator", "title"))
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:16]


def _text_or_none(x, n=300):
    return clean_text(x)[:n] if isinstance(x, str) else None


def _newest(entries, cap):
    """At most `cap` entries, the most recently first seen kept."""
    if len(entries) <= cap:
        return entries
    return dict(sorted(entries.items(), key=lambda kv: str(kv[1].get("first_seen") or ""))[-cap:])


def fallback_board(plans, err):
    """What the page gets as `board` when board.build itself fails (it is documented never to):
    the shape board.build gives a payload that failed, the fault named in `problems`."""
    return {"schema": boardlib.SCHEMA,
            "view": {"name": "now", "rule": "error", "why": "The payload could not be built", "context": "error",
                     "auto": "now", "mode": "flight", "picked": False, "pick_dropped": False},
            "model": {"view": "now", "unavailable": True}, "strip": None, "alerts": [], "timers": [],
            "plan": {"loaded": plans.plan is not None, "notice": plans.notice, "updated": None, "updated_text": None,
                     "run": None, "run_kind": None},
            "unmapped_contracts": [], "next_change_ms": None, "readouts": None,
            "picks": pickslib.empty_block(), "last": None, "daylight": None, "guild": None,
            "hands": keyslib.hands_none(),             # stage K4: never null
            "problems": ["service: %s" % err.__class__.__name__]}


def _lift_hands(board):
    """(the board without `hands`, the hands block) for the message (stage K4): the block is never null."""
    if not isinstance(board, dict):
        return board, keyslib.hands_none()
    hands = board.get("hands")
    rest = {k: v for k, v in board.items() if k != "hands"}
    return rest, hands if isinstance(hands, dict) else keyslib.hands_none()


# ---------------------------------------------------------------------------- the service

class _Reader(LogReader):
    """The pipeline's reader, telling the service when a session ends in the same file (the log
    emptied or its first line changed) before the reader starts again from offset 0."""

    def __init__(self, *args, on_reset=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._on_reset = on_reset

    def reset(self):
        if self._on_reset is not None:
            try:
                self._on_reset(self)
            except Exception:                          # noqa: BLE001 - logging must not stop the reader
                pass
        super().reset()


class Theme:
    """The page's colors for one base color and one appearance: the dark and the light look's
    tokens (`theme.derive` with each record), the text GET /theme.css answers (`theme.sheet`: both
    looks as light-dark() pairs, and the appearance as color-scheme) and its revision. Made whole and
    never changed afterwards: the loop replaces the service's one while a worker thread may be
    serving it."""
    __slots__ = ("base", "text", "appearance", "tokens", "tokens_light", "rev", "css", "accent", "pale",
                 "pale_light")

    def __init__(self, base, appearance="dark"):
        d = themelib.derive(base)
        light = themelib.derive(base, themelib.LIGHT)
        self.base = tuple(base)
        self.text = d["base"]                          # canonical "r,g,b"
        self.appearance = appearance                   # "dark", "light" or "system"
        self.tokens = dict(d["tokens"])
        self.tokens_light = dict(light["tokens"])
        self.rev, sheet = themelib.sheet(self.tokens, self.tokens_light, appearance)
        self.css = sheet.encode("ascii")
        self.accent = "look" if d["hue"] is None else "base"   # a base with no color keeps the look's own accent
        self.pale = d["pale"]
        self.pale_light = light["pale"]

    def block(self):
        """`service.theme` in every message: which sheet is current, and no token."""
        return {"base": self.text, "rev": self.rev, "accent": self.accent, "pale": self.pale,
                "pale_light": self.pale_light, "appearance": self.appearance}


# ---------------------------------------------------------------------------- the settings pop-up's write
# Settings stage S3: POST /api/settings changes one key
# of data/config.json, the user's own file. Refuse, never repair: a file the service cannot write back
# exactly as it is but for that key is not written at all. Every other key, every "_" comment and the
# order of the keys stay; the file's signature is looked at again before each try of the rename, so a
# save by the user's editor meanwhile is never replaced by the older copy with one key changed.

SETTING_KEYS = ("theme.base", "theme.appearance", "page.orientation", "terminal.enabled",   # terminal: stage S4
                "page.controls",                                                          # plan DX §5.7
                "frames.enabled",                                                         # T619 stage F3
                "stats.enabled",                                                          # T658 stage S2
                "stats.limits",                                                           # T658 stage S5
                "trade.enabled")                                                          # plan T943 stage TD2
SWITCH_WORDS = ("on", "off")            # the switches' words on the wire; the file holds true or false
SWITCH_KEYS = ("terminal.enabled", "frames.enabled", "stats.enabled", "trade.enabled")
SETTING_VALUE_MAX = 32                  # characters of a value the endpoint takes
CONFIG_DEPTH_MAX = 32                   # a config.json nested deeper is not changed
CONFIG_SHOWN = "data/config.json"       # how the answers name the file: never by its path
# T658 stage S5 (plan section 9): `stats.limits`' one word, every pair back to its recommended numbers, and
# the endpoint's words for a value of another shape and for a pair's name it does not know: both name the
# rows in force (plan T1009 stage B6a, `Service._st_rows`), the two constants the six's.
STATS_RESET = "recommended"


def stats_limits_shape(rows):
    return ('limits must be "recommended" or an object of one to %d pairs, like {"fps": {"warn": 45, "bad": 30}}'
            % len(rows))


def stats_limits_names(rows):
    return "a pair's name must be one of: %s" % ", ".join(row[0] for row in rows)


STATS_LIMITS_SHAPE = stats_limits_shape(config.STATS_LIMIT_ROWS)
STATS_LIMITS_NAMES = stats_limits_names(config.STATS_LIMIT_ROWS)


class SettingRefused(Exception):
    """The settings write was not made: the answer's status and its `error`."""

    def __init__(self, status, error):
        super().__init__(error)
        self.status, self.error = status, error


def not_a_settings_file(why):
    """409: a config.json the service will not change, and why (`why` names the key where it can)."""
    return SettingRefused(409, "%s is not a settings file the service can change (%s): fix or remove it"
                          % (CONFIG_SHOWN, why))


def setting_value(key, value, limit_rows=config.STATS_LIMIT_ROWS):
    """The text a setting is stored as (`theme.base` canonical "r,g,b"), or BadRequest with the
    endpoint's reason. Judged before the lock: no file is read for it. `limit_rows`: the rows
    `stats.limits` may name (`stats_limits_value`)."""
    if not isinstance(key, str) or key not in SETTING_KEYS:
        raise BadRequest("key must be one of: %s" % ", ".join(SETTING_KEYS))
    if key == "theme.base":
        rgb = themelib.parse_base(value) if isinstance(value, str) and len(value) <= SETTING_VALUE_MAX else None
        if rgb is None:
            raise BadRequest("three whole numbers from 0 to 255, like 0,0,255")
        return "%d,%d,%d" % tuple(rgb)
    if key == "stats.limits":                           # T658 stage S5: the word, or one pair or more of the rows in force
        return stats_limits_value(value, limit_rows)
    if key in SWITCH_KEYS:                              # stage S4 (F3 too): a text on the wire, true or false in the file
        if not isinstance(value, str) or value not in SWITCH_WORDS:
            raise BadRequest("enabled must be one of: %s" % ", ".join(SWITCH_WORDS))
        return value
    if key == "page.controls":                          # plan DX §5.7: its own words, never the layout's
        if not isinstance(value, str) or value not in config.CONTROLS:
            raise BadRequest("controls must be one of: %s" % ", ".join(config.CONTROLS))
        return value
    words = themelib.APPEARANCES if key == "theme.appearance" else config.ORIENTATIONS
    if not isinstance(value, str) or value not in words:
        raise BadRequest("%s must be one of: %s" % (key.split(".")[1], ", ".join(words)))
    return value


def stats_limits_value(value, rows=config.STATS_LIMIT_ROWS):
    """T658 stage S5 (plan section 9): `stats.limits`' value, judged before the lock as every setting's
    is (no file read): STATS_RESET as it is, or the pairs given as {name: {"warn": int, "bad": int}} in
    the pop-up's order, which is `rows`' (config.STATS_LIMIT_ROWS, the six; plan T1009 stage B6a: with
    config.STATS_SERVER_ROWS after them when the service draws those, `Service._st_rows`). BadRequest,
    with nothing written, for: another word or type, an empty object or one of more entries than `rows`
    (`stats_limits_shape`), a name not in `rows` (`stats_limits_names`), a pair that is not an object of
    exactly `warn` and `bad` ("Frame rate: give warn and bad, and nothing else"), and a pair
    `config.stats_pair_fault` refuses (a number that is not a whole number within the pair's range, the
    wrong order, equal numbers), in its words, which name the pair by its label. The pairs are judged in
    `rows`' order, and the first fault answers."""
    if isinstance(value, str) and value == STATS_RESET:
        return value
    if not isinstance(value, dict) or not 1 <= len(value) <= len(rows):
        raise BadRequest(stats_limits_shape(rows))
    names = [row[0] for row in rows]
    if any(not isinstance(name, str) or name not in names for name in value):
        raise BadRequest(stats_limits_names(rows))
    out = {}
    for name, label, _unit, _lo, _hi in rows:
        if name not in value:
            continue
        pair = value[name]
        if not isinstance(pair, dict) or len(pair) != 2 or set(pair) != {"warn", "bad"}:
            raise BadRequest("%s: give warn and bad, and nothing else" % label)
        fault = config.stats_pair_fault(name, pair["warn"], pair["bad"])
        if fault is not None:
            raise BadRequest(fault)
        out[name] = {"warn": pair["warn"], "bad": pair["bad"]}
    return out


def stats_limits_words(value):
    """T658 stage S5: `stats.limits`' value (as `stats_limits_value` gave it) in fixed words and numbers,
    for the log line and the recorder's mark: "recommended", or "fps 50/35, cpu_load 70/90"."""
    if not isinstance(value, dict):
        return STATS_RESET
    return ", ".join("%s %d/%d" % (name, pair["warn"], pair["bad"]) for name, pair in value.items())


def _whole_half_up(x):
    """A number rounded half up to a whole number (T658 stage S5: a recommended limit as the pop-up shows it)."""
    return int(math.floor(x + 0.5))


def _shown_key(path):
    """A key's dotted path as an answer names it: quoted, control and bidi characters out, cut."""
    return '"%s"' % clean_text(path)[:80]


def unwritable(obj, path=""):
    """The first value of a config.json object (by its dotted path) that would not come back
    unchanged once written as UTF-8 JSON: a number that is not finite (`NaN`, `1E400`, which JSON
    cannot write and json_text would turn into null), or a text or a key holding a lone surrogate
    (UTF-8 cannot hold one). (path, what), or None. The object nests at most CONFIG_DEPTH_MAX deep
    (looked at before), so the walk cannot recurse too far."""
    if isinstance(obj, float) and not math.isfinite(obj):
        return path, "a number JSON cannot write (NaN or infinity)"
    if isinstance(obj, str):
        return (path, "a text UTF-8 cannot hold (a lone surrogate)") if SURROGATES.search(obj) else None
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = k if not path else "%s.%s" % (path, k)
            if SURROGATES.search(k):
                return p, "a key UTF-8 cannot hold (a lone surrogate)"
            found = unwritable(v, p)
            if found:
                return found
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found = unwritable(v, "%s[%d]" % (path, i))
            if found:
                return found
    return None


def settings_text(obj, crlf):
    """The bytes of config.json holding `obj`: json.dumps at an indent of 2, the file's own line ends
    (CRLF when the bytes read held one), one line end after the last brace, UTF-8 with no byte-order
    mark. Not json_text, which would mend a NaN: here the file is refused (SettingRefused 409) when a
    value would not come back unchanged, when the text does not parse back equal to `obj`, and when
    the text would be over config.MAX_CONFIG_BYTES: the indent can make a compact file under the
    limit several times larger (a one-line array of 400 KB came out at 2.6 MB, review T081 F1), and
    the service's own reader refuses such a file, so every setting would take its default at the
    next start."""
    found = unwritable(obj)
    if found:
        raise not_a_settings_file("%s holds %s" % (_shown_key(found[0]), found[1]))
    try:
        text = json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        data = (text.replace("\n", "\r\n") if crlf else text).encode("utf-8")
        if len(data) > config.MAX_CONFIG_BYTES:
            raise not_a_settings_file("written again it would be larger than %d KB, the most the service reads"
                                      % (config.MAX_CONFIG_BYTES // 1024))
        same = json.loads(data.decode("utf-8")) == obj
    except (ValueError, RecursionError) as e:              # UnicodeError is a ValueError
        raise not_a_settings_file("it holds a value that would not come back unchanged (%s)" % e.__class__.__name__)
    if not same:
        raise not_a_settings_file("it holds a value that would not come back unchanged")
    return data


def replace_if_unchanged(path, data, signature):
    """atomic_write's temporary file and rename, with one addition: the file's signature
    (config.config_signature: size and st_mtime_ns, or "missing") is looked at again immediately
    before each try of the rename, and when it is not `signature` nothing is written and
    SettingRefused(503) is raised. The rename is retried for up to 2 s while another program holds
    the file, as atomic_write's is; a write by that program meanwhile changes the signature. The
    temporary file is removed whatever happens.

    A known limit, accepted by the user (2026-11-29, review T081 F5): an editor's save that lands
    between the last look and the end of the rename, the rename itself included, is replaced by
    this older copy with one key changed, and the editor sees no error. Measured: 38 of 600 saves
    made 0 to 3 ms after a request started were lost; the rename takes about 0.3 ms. So only a save
    within a few milliseconds of a click in the pop-up can be hit, which a person is not expected
    to do (a script or an auto-save could). No lock is shared with other programs, and holding the
    old file open against writers is no cure: os.replace over a file held that way is refused."""
    path = Path(path)
    tmp = path.with_name("%s%d-%s-%s.tmp" % (TEMP_PREFIX, os.getpid(), secrets.token_hex(4), path.name))
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(40):
            if config.config_signature(path) != signature:
                raise SettingRefused(503, "%s changed while it was being written: nothing was changed, try again"
                                     % CONFIG_SHOWN)
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 39 or os.path.isdir(path):     # a folder in its place never goes away by waiting
                    raise
                time.sleep(0.05)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


# The session recorder in the service (stage R3, T220's DESIGN.md §4.6, §4.7; dashboard/CLAUDE.md, "The
# session recorder in the service").

def _cell_text(cell):
    """A band cell's or the strip's words: its `text`, or None."""
    return cell.get("text") if isinstance(cell, dict) and isinstance(cell.get("text"), str) else None


def iso_ms(t):
    """Epoch seconds as UTC to the millisecond, the way Game.log writes its times: 2026-12-03T15:41:20.512Z."""
    ms = int(round(t * 1000))
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms // 1000)) + ".%03dZ" % (ms % 1000)


def _whole(v):
    """A whole number (never a bool) from 0 up, else None: the counts the projection takes."""
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _count_of(rows, more):
    """A list's drawn rows and its `more` together; None unless `rows` is a list and `more` a whole
    number (or absent, read as 0)."""
    if not isinstance(rows, list):
        return None
    more = 0 if more is None else _whole(more)
    return len(rows) + more if more is not None else None


def _site_words(site):
    """The on-foot site lines' own words (`where`, `own`, `candidates`, the three the page draws), as
    sent; None unless `site` is an object with at least one."""
    if not isinstance(site, dict):
        return None
    words = [site[k] for k in ("where", "own", "candidates") if isinstance(site.get(k), str)]
    return words[:recorderlib.PAGE_SITE] or None


def contract_projection(model):
    """Stage RC1 (ruling U126): the eleven keys a `page` line gained, each read
    from the model that was sent and each null where its source is absent. Counts, bools and the
    board's own words only: never an amount, a mission id, a title, a giver, a place or a
    commodity.

    - `held`: the drawn contract block's `of` (every view that draws one: Now, Mining, Salvage,
      Combat, Cargo, Mission); on the tracker its `held` rows and `more_held` together.
    - `pinned`: that block's `pinned` (on the tracker, the leading row's).
    - `obj`: `[done, of]` from that block's `progress` (on the tracker, the leading row's): its `done`,
      and `done`, `open` and `failed` together (the objectives that are not withdrawn, as the block's
      `obj_of` counts them). Not `obj_n`, which is the current objective's place and null with a single
      objective: the count check K3 reads is the done count (the lead's reading of ruling U126).
    - `ended`: on the tracker, the newest ended row's word when it is one of the four
      (recorder.ENDED_WORDS, views.END_WORDS's words).
    - `tally`: Combat's `tally` as `[destroyed, crippled, lost]`.
    - `brief`: whether the model's `brief` (Combat, Cargo) is drawn: true for an object, false for a
      null; null on a view whose model has no such key.
    - `site`: the on-foot site lines' words: Combat's `brief.site`, else the drawn block's (on the
      tracker, the leading row's) `brief.site`.
    - `manifest`: Cargo's `manifest` as `[contracts, stops, done, no_stops]`: its stop rows (over its
      places) and `more` together, the rows whose `state` is "done".
    - `trades`: Cargo's `trades`, its rows and `more` together.
    - `bought`: on Cargo, whether `trades.open` holds a buy (U108's open buy: the newest buy of a
      commodity with no sale of it after); false with no `trades`.
    - `cards`: on Crafting, its `cards` and `more` together."""
    m = model if isinstance(model, dict) else {}
    name = m.get("view")
    tracker = name == "contracts"
    if tracker:
        rows = m.get("held") if isinstance(m.get("held"), list) else None
        block = rows[0] if rows and isinstance(rows[0], dict) else None
        held = _count_of(rows, m.get("more_held")) if rows is not None else None
    else:
        block = m.get("contract") if isinstance(m.get("contract"), dict) else None
        held = _whole(block.get("of")) if block is not None else None
    out = {"held": held, "pinned": None, "obj": None, "ended": None, "tally": None, "brief": None,
           "site": None, "manifest": None, "trades": None, "bought": None, "cards": None}
    if block is not None:
        out["pinned"] = block.get("pinned") if isinstance(block.get("pinned"), bool) else None
        p = block.get("progress") if isinstance(block.get("progress"), dict) else {}
        parts = [_whole(p.get(k)) for k in ("done", "open", "failed")]
        if None not in parts:
            out["obj"] = [parts[0], sum(parts)]
    if tracker:
        ended = m.get("ended") if isinstance(m.get("ended"), dict) else {}
        rows = ended.get("rows") if isinstance(ended.get("rows"), list) else []
        word = rows[0].get("end") if rows and isinstance(rows[0], dict) else None
        out["ended"] = word if word in recorderlib.ENDED_WORDS else None
    t = m.get("tally")
    if isinstance(t, dict):
        nums = [_whole(t.get(k)) for k in ("destroyed", "crippled", "lost")]
        out["tally"] = nums if None not in nums else None
    if "brief" in m:
        out["brief"] = isinstance(m["brief"], dict) if m["brief"] is None or isinstance(m["brief"], dict) else None
    own = m.get("brief") if isinstance(m.get("brief"), dict) else {}
    blk = (block or {}).get("brief") if isinstance((block or {}).get("brief"), dict) else {}
    out["site"] = _site_words(own.get("site")) or _site_words(blk.get("site"))
    if name == "cargo":
        man = m.get("manifest")
        if isinstance(man, dict):
            places = man.get("places") if isinstance(man.get("places"), list) else None
            stops = ([s for pl in places if isinstance(pl, dict) and isinstance(pl.get("stops"), list)
                      for s in pl["stops"]] if places is not None else None)
            n = _count_of(stops, man.get("more")) if stops is not None else None
            done = sum(1 for s in stops if isinstance(s, dict) and s.get("state") == "done") if stops is not None else None
            nums = [_whole(man.get("contracts")), n, done, _whole(man.get("no_stops"))]
            out["manifest"] = nums if None not in nums else None
        tr = m.get("trades")
        if isinstance(tr, dict):
            out["trades"] = _count_of(tr.get("rows"), tr.get("more"))
            out["bought"] = isinstance(tr.get("open"), list) and len(tr["open"]) > 0
        else:
            out["bought"] = False
    if name == "crafting":
        out["cards"] = _count_of(m.get("cards"), m.get("more"))
    return out


def page_projection(b):
    """What the page was sent, for a `page` line (DESIGN §4.6, about 30 lookups): the view's name, its
    auto view, rule and whether it was picked; the strip's state, place and ship words; the readouts'
    stale and verified marks, whether the balance is shown (never the figure), the MODE cell's word and
    parts, and the band (null when it is not drawn) as its cells' words, the four power lamps, the decoys
    and noise figures and whether the speed is a dash (the figure is in `tel`); the alerts as kind:level
    (never their ids, titles or texts), those the user dismissed on the page included (plan DX §5.4);
    in Mining and Salvage the scan readings' figures; since plan T1127 `guild`, the first guild job's step,
    its first site's rating and whether the private property's clock runs; and since stage RC1 the eleven keys of
    `contract_projection` (counts, bools and the board's own words, ruling U126) and `run`, whether a
    plan run is current on the board (its `plan.run` not null; never the run's name: check K6 reads
    it; null on a board with no `plan`). Only the board's own words, which the views made from the
    reference tables and the log; no key outside recorder.PAGE_KEYS and BAND_KEYS."""
    b = b if isinstance(b, dict) else {}
    v = b.get("view") if isinstance(b.get("view"), dict) else {}
    s = b.get("strip") if isinstance(b.get("strip"), dict) else {}
    ro = b.get("readouts") if isinstance(b.get("readouts"), dict) else None
    sh = ro.get("ship") if ro is not None and isinstance(ro.get("ship"), dict) else None
    mode = sh.get("mode") if sh is not None and isinstance(sh.get("mode"), dict) else {}
    band = None
    if sh is not None:
        speed = sh.get("speed") if isinstance(sh.get("speed"), dict) else {}
        band = {"fuel": _cell_text(sh.get("fuel")), "qt": _cell_text(sh.get("qt_fuel")),
                "dash": speed.get("text") is None,
                "gear": _cell_text(sh.get("gear")), "vtol": _cell_text(sh.get("vtol")),
                "flight": _cell_text(sh.get("flight")), "lights": _cell_text(sh.get("lights")),
                "lamp": _cell_text(sh.get("lamp")),
                "power": [1 if isinstance(p, dict) and p.get("on") is True else 0
                          for p in (sh.get("power") if isinstance(sh.get("power"), list) else [])][:8],
                "decoys": sh.get("decoys") if isinstance(sh.get("decoys"), str) else None,
                "noise": sh.get("noise") if isinstance(sh.get("noise"), str) else None}
    alerts = []
    # Plan DX §5.4: the alerts sent, then those the user dismissed on the page that hold now
    # (`alerts_dismissed`), each kind:level once more only when not in the list yet: the line's
    # `alerts` are the alerts that hold, dismissed or not (check C5 reads them).
    for a in b.get("alerts") if isinstance(b.get("alerts"), list) else []:
        if isinstance(a, dict) and isinstance(a.get("kind"), str) and a.get("level") in ("bad", "warn", "ok"):
            alerts.append("%s:%s" % (a["kind"], a["level"]))
    for a in b.get("alerts_dismissed") if isinstance(b.get("alerts_dismissed"), list) else []:
        if isinstance(a, dict) and isinstance(a.get("kind"), str) and a.get("level") in ("bad", "warn", "ok"):
            word = "%s:%s" % (a["kind"], a["level"])
            if word not in alerts:
                alerts.append(word)
    scan = None
    model = b.get("model") if isinstance(b.get("model"), dict) else {}
    if model.get("view") in ("mining", "salvage") and isinstance(model.get("scan"), dict):
        scan = [r["scan"] for g in model["scan"].get("groups") or [] if isinstance(g, dict)
                for r in g.get("rows") or [] if isinstance(r, dict) and isinstance(r.get("scan"), str)][:recorderlib.PAGE_LIST]
    out = {"view": v.get("name"), "auto": v.get("auto"), "rule": v.get("rule"), "picked": bool(v.get("picked")),
           "state": s.get("state") if isinstance(s.get("state"), str) else None,
           "where": _cell_text(s.get("where")), "ship": _cell_text(s.get("ship")),
           "mode": mode.get("text"), "master": mode.get("master"), "op": mode.get("operator"),
           "stale": ro.get("stale") is True if ro is not None else None,
           "verified": ro.get("verified") is True if ro is not None else None,
           "balance": ro.get("balance") is not None if ro is not None else None,
           "band": band, "alerts": alerts[:recorderlib.PAGE_LIST], "scan": scan}
    out.update(contract_projection(model))
    plan = b.get("plan")
    out["run"] = plan.get("run") is not None if isinstance(plan, dict) else None
    out["guild"] = guildlib.projection(b.get("guild"))
    return out


class Service:
    def __init__(self, data_dir, log_path, settings=None, mode="live", clock=None, probe=None,
                 names=None, feeder=None, background=False, notes=(), replay_info=None,
                 exit_when_done=False, console=False, plan_path=None, base=None, terminal_lead=(), private_dir=None,
                 readouts=None, riginput=None, frame_source=None, gamepad=None, stats_sources=None,
                 ffb=None, trade=None):
        self.paths = Paths(data_dir)
        self.settings = settings or config.load_settings(self.paths.data)[0]
        # The base color and the appearance.
        # `base` is the --base flag, already checked by the command line: with it the file's
        # theme.base is not read for this run; theme.appearance still is.
        self.theme_flag = themelib.parse_base(base) if base is not None else None
        th = self.settings.get("theme") or {}
        start = self.theme_flag or themelib.parse_base(th.get("base") or "") or themelib.DEFAULT_BASE
        look = th.get("appearance") if th.get("appearance") in themelib.APPEARANCES else "dark"
        self.theme = Theme(start, look)  # replaced whole, never changed in place: /theme.css reads it from a worker
        self._theme_from = "flag" if self.theme_flag else (
            "default" if start == themelib.DEFAULT_BASE else "config.json")   # the first look settles it
        self._theme_sig = None           # config.json's signature, recorded once its content was judged
        # The other settings of the file judged last (digests); {} once a look could not use the file
        # before one was judged (`_started_on_defaults`); None until then.
        self._theme_keys = None
        self._theme_unread = None        # why the last look could not read the file (logged once per state)
        self._theme_file_seen = False    # the last judged look found a file
        self._next_theme_check = 0.0
        # The page's layout (stage S2): page.orientation, looked at live
        # with the theme (one read of config.json), served as data-orient and sent as service.page.
        po = (self.settings.get("page") or {}).get("orientation")
        self.page_orientation = po if po in config.ORIENTATIONS else "auto"
        # "config.json" when the judged file holds an accepted page.orientation; the first look settles it
        self._page_from = "default" if self.page_orientation == "auto" else "config.json"
        # Plan DX §5.7: page.controls, held and sent the same way (service.page.controls); not a board
        # input and not a page variable.
        pc = (self.settings.get("page") or {}).get("controls")
        self.page_controls = pc if pc in config.CONTROLS else config.DEFAULTS["page"]["controls"]
        self.notes = list(notes)
        self.mode = mode
        self.log_path = Path(log_path) if log_path else None
        self.port = int(self.settings["port"])
        self.clock = clock or LiveClock()
        # Stage L1: the RSI Launcher's name, fenced under the tests, the one
        # place every look at it takes the name from (stage LW reuses it); looked for in the game
        # check's own snapshot only in a live instance with window.close_with_launcher.
        wset = self.settings.get("window") if isinstance(self.settings.get("window"), dict) else {}
        lname = wset.get("launcher_process")
        self.launcher_process = fenced_launcher_name(lname if config.bare_file_name(lname)[0]
                                                     else config.LAUNCHER_PROCESS)
        self.launcher_looked = mode == "live" and wset.get("close_with_launcher") is True
        self._l_retry = 0.0              # stage L1 (T191): no look for the launcher alone before this (mono): one failed
        self._l_now = False              # plan T452: the wait saw the launcher's last process end: a whole check now
        self.probe = probe or ProcessProbe(self.settings["game_process"],
                                           launcher=self.launcher_process if self.launcher_looked else None)
        self.feeder = feeder
        self.background = background
        self.replay_info = replay_info
        self.exit_when_done = exit_when_done
        # A copy, so that what this instance keeps (T1109) stays out of a table handed in.
        self.names = copy.copy(names if names is not None else LocationNames.load(config.LOCATIONS_FILE))
        self.log = self._make_logger(console)
        self.names.kept = KeptPlaces()
        self._next_places_save = 0.0
        raw = self._read_data_file(self.paths.places)          # read once more, and never written over unread, at each save
        if isinstance(raw, dict):
            self.names.kept.take(raw)
        # T207: the preflight check's devices, `joysticks.expected`, read at the start (a change needs
        # a restart; the live look says so); the MOZA pair when the settings hold none.
        self.expected_joysticks = config.expected_joysticks(self.settings)
        self.reader = _Reader(self.log_path or (self.paths.data / "no-log-configured"), self.names,
                              on_reset=self._session_reset, joysticks=self.expected_joysticks,
                              joysticks_refused=config.joysticks_refused(self.settings))
        # Stage EA (plan T1049 5.4): whether the stream's warnings are alerts, `alerts.stream`, read at the
        # start (a change needs a restart; the live look says so). A refused value means off, said once.
        ab = self.settings.get("alerts") if isinstance(self.settings.get("alerts"), dict) else {}
        self._stream_alerts = ab.get("stream") is True
        if isinstance(ab.get("refused"), str):
            self.log.warning("alerts from the stream: off (%s)", ab["refused"])
        s = self.settings
        # The main loop's heartbeat (T141, LOOP_STALE_SECONDS): real time, never self.mono (tests
        # move that one by hand). Stamped here, again when the server starts, then by the loop.
        self._beat_at = time.monotonic()
        self._stale_seen = None          # (the stamp, when first seen stale): the confirm window
        self._stall_said = False         # the stall is in the log (once per stall)
        self._stall_lock = threading.Lock()
        self._loop_over = False          # the loop has ended (a stop): no longer a stall
        self._stalled = False            # the watchdog's verdict: the stream's refusal and status read it
        self._loop_ended = threading.Event()   # ends the watchdog
        self._watchdog = None
        self.hub = Hub("state", min_interval=s["push_min_seconds"], keepalive=s["keepalive_seconds"],
                       retry_ms=s["retry_ms"], max_clients=s["max_pages"], stalled=self._loop_stalled)
        self.server = None
        self.token = None
        self.started = time.time()
        self.started_iso = iso(self.started)
        self.refusal = None              # why run() did not start: ("lock",) / ("port", kind, why)
        self.game_running = None
        self.game_since = None
        self.game_last_seen = None
        self.log_status = None
        self.publishes = 0
        self.errors = 0
        self.summaries_written = 0
        self.user_data = {}              # stage 3: what the user entered on the page (quick timers, a view)
        # Stage 3: the plan (`replay --plan` points it at the replay's own copy), the board.
        self.plans = PlanStore(Path(plan_path) if plan_path else self.paths.plan)
        self.board = None                # the last payload board.build gave (what the page got)
        self.board_builds = 0
        self.mono = time.monotonic        # the interval clock (tests replace it)
        self._stop = threading.Event()
        self._wake = threading.Event()    # set to end the loop's wait early (a stop, a change from the page)
        self._lock = threading.RLock()    # the main loop's turn, or one change from the page
        self._dirty = True
        self._last_text = None
        self._last_state = None
        self._unsaved = False
        self._last_save = float("-inf")
        self._flags_last = None
        self._next_probe = 0.0
        self._backup_checks = []
        self._old_session = None
        self._error_kinds = OrderedDict()  # (where, error_key) -> when last logged in full
        self._error_counts = {}           # the same key -> repeats since then
        self._unmapped = {}
        self._unmapped_contracts = {}
        self._unmapped_loaded = False     # data/unmapped.json read (once, when something new is first seen)
        self._finalized = None           # the session id whose end was handled
        self._no_handle = None                         # the session whose missing handle was said (`_handle_look`)
        self._user_loaded = False        # state.json's user block read (or there is none)
        self._user_warned = False
        self._user_ops = []              # changes made on the page before the user block could be read
        self._user_version = 0           # bumped by every change of the user block
        self._next_user_try = 0.0
        self._plan_version = 0           # bumped when plan.json's plan or notice changed
        self._next_plan_check = 0.0
        self._resets = 0                 # sessions ended in the same file (a new State)
        self._board_sig = None           # the inputs the last board was built from
        self._board_next_ms = None       # its next_change_ms
        self._problems_logged = set()    # sets of board problems already logged, once each
        self._busy_since = None          # catching up on a large log since (mono), or None
        # PLAN T277 §4.4: what board.build gets as `hints`, part of `_board_inputs()`. Stage PR fills
        # `last_seen` (the place suggestion, `_refresh_last_seen`), stage P2 `catalog_rev`.
        # Stage FW1 adds `caught_up` (kept current by `_hints`), `catalog_revs` (FW3 fills it) and
        # `carried_ids` (FW5 fills it). Stage FW5 adds `ledger` (the ledger, None before the
        # first walk) and `carried_for` (the session the walk was made for). `carried_for` starts as
        # False, which no session id is (ids are texts, or None before a log's first line): until a
        # walk is done for the state's session the pin is neither waiting nor dropped
        # (`pickgroups.pin_block`). None would match a state whose session id is None.
        self.board_hints = {"last_seen": None, "catalog_rev": None, "caught_up": False,
                            "catalog_revs": {"contracts": None, "goods": None, "blueprints": None, "shops": None},
                            "carried_ids": [], "ledger": None, "carried_for": False,
                            "last": None,                 # plan T539 §5.8: the closing state's glance (`_last_turn`)
                            "gamepad": None,              # T630: the Xbox controller (`_refresh_gamepad`)
                            "daylight": None}             # plan T1108: the daylight clocks (`_dl_judge`)
        self._dl = daylightlib.Sightings(self.paths.daylight)
        self._dl_next = 0.0                       # the next look at the file (mono)
        self._dl_key = None                       # (the file's version, the build, the 10 minutes) the clocks were judged for
        self._dl_lamp = None                      # LAMP in the stream's last reading, None when it gave none
        self._last_read = False                   # last.json read since the recorder's switch went on
        self._last_taken = None                   # the Recorder.closing() object last taken (by identity)
        self._last_live = False                   # a build drew a live balance since the game appeared
        self._td_last = None                      # T997: the closing state's glance as the page's rule cleared it
        self._last_said = set()                   # last.json's problems said in the log (once each)
        self._hint_session = _NOT_LOOKED          # the session `last_seen` was worked out for
        # T630: the Xbox controller's reading for the Preflight view (`board_hints["gamepad"]`), in a live
        # instance only; `gamepad` is a test's reader (a gamepad.Reader with a source of its own). Read
        # every process_check_seconds by `_refresh_gamepad`, outside the lock.
        self.gamepad = (gamepad if gamepad is not None else gamepadlib.Reader()) if mode == "live" else None
        self._next_pad = 0.0                      # the next read (mono)
        self._pad_said = None                     # the link last said in the log
        self._pad_failed_said = False             # a failed read said once
        # Plan T693 stage B3b-1: force feedback (scdash/ffb.py). The folder of the force feedback service's
        # files and its writer are fixed here, never from a request. `ffb` is a test's (folder, script).
        # Live with none given: ffb/data/ and ffb/scffb.py; under the tests' fence the folder named by
        # SCDASH_TEST_FFB, else none, so no test instance reads or writes the real ffb/data/. A replay: none.
        self._ffb_folder, self._ffb_writer, self._ffb_fenced = None, None, False
        if mode == "live":
            script = config.REPO_ROOT / "ffb" / "scffb.py"
            if ffb is not None:
                self._ffb_folder, script = Path(ffb[0]), Path(ffb[1])
            elif os.environ.get(GAME_FENCE_ENV):
                named = os.environ.get(ffblib.TEST_ENV)
                self._ffb_folder, self._ffb_fenced = (Path(named) if named else None), not named
            else:
                self._ffb_folder = config.REPO_ROOT / "ffb" / "data"
            if self._ffb_folder is not None:
                self._ffb_writer = ffblib.Writer(script, self._ffb_folder)
        self._ffb_block = None                    # service.ffb: replaced whole, never changed in place
        self._ffb_look = ffblib.look_words(False, None, None, None)    # status.ffb
        self._ffb_last = None                     # the last good parse of status.json (`ffblib.status_look`)
        self._ffb_next = 0.0                      # the next look (mono)
        self._ffb_gen = 0                         # one higher at each change from the page: an older look is dropped
        self._ffb_wall = time.time                # the clock `written` is judged by (tests replace it)
        self._setup_trade(trade)                  # plan T943 stage TD2: the trade desk
        self._ledger_session = _NOT_LOOKED        # stage FW5: the session the ledger's walk was last started for
        self._ledger_for = False                  # the session of the walk whose digests are kept
        self._ledger_walked = None                # that walk's (digests, reached_back, skipped)
        # PLAN T277 §4.4 (stage P2): the catalog, built once per run by `_build_catalog`: None before
        # that, then {"bytes", "rev", "error", "took_ms"} (bytes and rev None when it could not be built).
        self.catalog = None
        # Stage FW3: the contract and goods catalogs, built once per run by `_build_catalogs`, each
        # None before that, then as `catalog` ({"bytes", "rev", "error", "took_ms"}); stage AC1 adds the
        # blueprint catalog.
        self.catalogs = {"contracts": None, "goods": None, "blueprints": None, "shops": None, "guild": None}
        self._save_now = False           # a change from the page: save state.json on this turn
        self._save_failing = False       # the last save of state.json raised: retried at the loop's pace only
        self._save_lock = threading.Lock()  # one writer of state.json at a time, never under self._lock
        self._snap_seq = 0               # snapshots of state.json taken (under self._lock)
        self._snapshot = None            # the newest: (number, object)
        self._written_seq = 0            # the newest on disk
        self._pending_save = None        # a snapshot the lock's holder is to write once it lets go
        self._first_read_done = False    # the log read once: until then a change is refused (503)
        self._closing = False            # a stop was asked for: changes are refused (503)
        self._error_lock = threading.Lock()  # _error is called from the loop, the changes and the saves
        self._unmapped_dirty = False     # entries in memory not yet in unmapped.json
        self._unmapped_warned = False
        self._next_unmapped_try = 0.0
        self._last_read_due = False      # no game at start: the last log is still to be read once
        self._pending = []               # session summaries not yet written: (summary, why)
        self._next_summary_try = 0.0
        self._run_due = False            # run.json still to be written
        self._next_run_try = 0.0
        self._run_give_up = None         # when an instance nothing can find stops trying
        self._links_logged = set()       # junctions and links already reported
        self._exit_code = EXIT_OK        # what run() returns once the loop ends
        self._setup_record()             # stage R3: the session recorder's switch (before anything gets on_event)
        self._setup_frames(frame_source)  # T619 stage F3: the frame capture's switch (no thread while off)
        self._setup_stats(stats_sources)  # T658 stage S2: the stats panel's switch (no thread while off)
        self._setup_actions()            # the actions list's start-up step, or none (SCDASH_ACTIONS)
        # Stage S4: the terminal's switch in force, from
        # terminal.enabled at the start (load_settings' judgment), then from the live look in a live
        # instance (`_take_terminal`). In a replay it only lays the page out (`replay --terminal`).
        self.term_on = (self.settings.get("terminal") or {}).get("enabled") is True
        self._term_from = "config.json" if self.term_on else "default"   # the first look settles it
        self._term_refused = None        # the fixed words of a value the switch could not use
        self._setup_terminal(terminal_lead, private_dir)   # stage 4b-B; since S4 in every live instance
        # Stage 4: the window follows the game (`window.with_game`), in live mode only. It opens in
        # a thread of its own and is closed from the loop's turn (window.GameWindow). Made after the
        # terminal (stage 4b-C): it gets the window key's ticket, the drop of a ticket no launch
        # carried, and the hold on its close while the terminal is in use; since stage S4 in every
        # live instance, the switch on or off (the hold says no while it is off).
        wk = self.window_key
        self.gamewin = windowlib.GameWindow(s, live=(mode == "live"), port=lambda: self.port,
                                            pages=lambda: self.hub.clients, log=self.log, mono=lambda: self.mono(),
                                            ticket=wk.make_ticket if wk else None,
                                            hold=self.terminal.busy if wk else None,
                                            drop_ticket=wk.drop_ticket if wk else None,
                                            orientation=lambda: self.page_orientation,   # T059: the live Layout setting
                                            on_event=self._rec_event,                    # stage R3: the recorder's marks
                                            on_launcher_end=self._launcher_ended,        # plan T452: the wait's wake-up
                                            launcher_name=self.launcher_process)         # ... and the name it watches
        self._setup_after_quit()         # stage LW: the launcher's window after a game quit (a block of its own)
        self._setup_readouts(readouts)   # stage 6b-B: the game's stream, live with telemetry.enabled (or a test's)
        self._setup_rig(riginput)        # stage M2: the rig's buttons, live with rig_input.enabled (or a test's)

    # ------------------------------------------------------------------ logging

    def _make_logger(self, console):
        lg = logging.getLogger("scdash.%s.%x" % (self.mode, id(self)))
        lg.setLevel(logging.DEBUG)
        lg.propagate = False
        try:
            self.paths.data.mkdir(parents=True, exist_ok=True)
            if link_on_the_way(self.paths.data, self.paths.log, include_self=True) is not None:
                # Appending opens the file in place, so a link there would be written through.
                self.notes.append("%s is a junction or a link: nothing is logged to it" % self.paths.log.name)
                raise OSError("service.log is a link")
            # backslashreplace: a line with a code point UTF-8 cannot encode (a lone surrogate)
            # is written with it escaped, instead of being lost to a logging error.
            fh = logging.handlers.RotatingFileHandler(
                str(self.paths.log), maxBytes=int(self.settings["log_max_bytes"]),
                backupCount=int(self.settings["log_backups"]), encoding="utf-8", errors="backslashreplace")
            fh.setLevel(logging.INFO)
            fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            lg.addHandler(fh)
        except OSError:
            pass
        if console and sys.stderr is not None:
            sh = logging.StreamHandler(sys.stderr)
            sh.setLevel(logging.INFO)
            sh.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%I:%M:%S %p"))
            lg.addHandler(sh)
        return lg

    def close(self):
        if getattr(self, "_st_sampler", None) is not None:
            self._st_stop()                            # T658 stage S2: no sampling thread outlives the service
        for h in list(self.log.handlers):
            try:
                h.close()
            finally:
                self.log.removeHandler(h)

    def _error(self, where):
        """An error caught and passed over. Logged in full the first time its kind is seen (where
        it was caught, the exception's type, and the file and line it was raised at: `error_key`),
        and again at most every ERROR_FULL_AGAIN_SECONDS; repeats in between are counted, with a
        line at 10, 100, 1,000 and every 10,000. A save that failed every 10 s used to log a full
        traceback each time, because each one named a new temporary file (stage 2 review), and
        two errors that took turns were each logged in full every time. Thread-safe: a save is
        written outside the main lock."""
        key = (where,) + error_key()
        with self._error_lock:
            self.errors += 1
            if remember(self._error_kinds, key, time.monotonic(), config.ERROR_FULL_AGAIN_SECONDS,
                        config.MAX_ERROR_KINDS):
                self._error_counts = {k: v for k, v in self._error_counts.items() if k in self._error_kinds}
                self._error_counts[key] = 0
                self.log.error("error in %s (carrying on):\n%s", where, traceback.format_exc().rstrip())
                return
            n = self._error_counts.get(key, 0) + 1
            self._error_counts[key] = n
            if n in (10, 100, 1000) or n % 10000 == 0:
                self.log.error("the same error in %s, %d times now", where, n + 1)

    # ------------------------------------------------------------------ life cycle

    def run(self):
        """The whole life of the service. Returns the process exit code."""
        try:
            return self._run()
        except Exception:                              # noqa: BLE001
            self.log.exception("the service failed")
            return EXIT_SETUP
        finally:
            self.close()

    def _run(self):
        lg = self.log
        lg.info("start: scdash %s, pid %d, mode %s, data %s, log %s, port %d", __version__, os.getpid(),
                self.mode, self.paths.data, self.log_path, self.port)
        for note in self.notes:
            lg.warning("config: %s", note)
        if not config.is_default_joysticks(self.expected_joysticks):     # T207: said only when not the MOZA pair
            if self.expected_joysticks:
                lg.info("preflight: the joysticks expected are %s (joysticks.expected)",
                        ", ".join(w["label"] for w in self.expected_joysticks))
            else:
                lg.info("preflight: the joystick check is off (joysticks.expected is empty)")
        if isinstance(self.probe, ProcessProbe) and self.probe.name != self.settings["game_process"]:
            # T141 (review T143): a run that is not a test but has the tests' variable set would
            # never see the game, and nothing else says so (`status` names the setting).
            lg.warning("%s is set: the game process %s is never looked for (the tests' fence)",
                       GAME_FENCE_ENV, self.settings["game_process"])
        if isinstance(self.probe, ProcessProbe) and self.probe.launcher == FENCED_LAUNCHER:
            lg.warning("%s is set: the RSI Launcher's process is never looked for (the tests' fence)", GAME_FENCE_ENV)
        if self._ffb_fenced:                           # plan T693 stage B3b-1
            lg.warning("%s is set: the force feedback service's files are never read (the tests' fence)", GAME_FENCE_ENV)
        if self._td_fenced:                            # plan T943 stage TD2
            lg.warning("%s is set: the trade desk starts no trade reader (the tests' fence)", GAME_FENCE_ENV)
        if self._td is not None:                       # plan T943 stage TD2: the switch at the start
            lg.info("trade desk: %s", "on" if self._td_on else "off (%s)" % self._td_why_off)
        if self.background and self.paths.stopped.exists():
            lg.info("not starting: stopped on purpose (the marker %s; `start` removes it)", self.paths.stopped.name)
            self.refusal = ("stopped",)
            return EXIT_OK
        lock = self.paths.lock()
        if not lock.acquire():
            lg.warning("not starting: another instance holds the lock for this data folder")
            self.refusal = ("lock",)
            return EXIT_RUNNING
        try:
            if winutil.below_normal_priority():
                lg.info("running at below-normal priority")
            swept = sweep_temp_files(self.paths.data)
            if not self._linked(self.paths.sessions, include_self=True):
                swept += sweep_temp_files(self.paths.sessions)
            if not self._linked(self.paths.telemetry, include_self=True):    # stage 6b-B: the stream's layout
                swept += sweep_temp_files(self.paths.telemetry)
            rec_dir = self.paths.data / recorderlib.FOLDER                    # stage R3: the recorder's index
            if rec_dir.is_dir() and not self._linked(rec_dir, include_self=True):
                swept += sweep_temp_files(rec_dir)
            if swept:
                lg.info("removed %d temporary file(s) a stopped instance left half-written", swept)
            if port_answering(self.port):
                kind, why = probe_health(self.port)
                return self._port_taken(kind, why, None)
            self._refresh_theme()                     # the first look: /theme.css and `status` right from the start
            self.token = secrets.token_urlsafe(32)
            self.started = time.time()                # before the server answers health checks
            self.started_iso = iso(self.started)
            self.server = Server(self.port, self.token, page_vars=self._page_vars(), logger=lg)
            self._register(self.server)
            if self.terminal is not None:
                self.terminal.begin()                  # terminal.json read, the first status, its timer thread
            self._beat()                               # the stream is live from the first answer (T141)
            try:
                self.server.start()
            except OSError as e:
                self.server = None
                kind, why = probe_health(self.port)
                return self._port_taken(kind, why, e)
            self.port = self.server.port
            self._write_run()
            lg.info("listening on http://127.0.0.1:%d/", self.port)
            self._start_actions()                     # its build waits for the first read, on its own thread
            self._install_signals()
            self._start_readouts()                    # stage 6b-B: the reader's thread, idle until the gate opens
            self._rig_at_start()                      # stage M2: one log line; the thread waits for the game
            self._watchdog = threading.Thread(target=self._watchdog_run, name="scdash-heartbeat", daemon=True)
            self._watchdog.start()                    # T141: the one judge of the loop's heartbeat
            self._loop()
            return self._exit_code
        finally:
            self._closing = True                       # changes get 503 from here on
            self._stop_readouts()                      # stage 6b-B: never blocks; joined after the last save
            self._stop_rig()                           # stage M2: never blocks; joined after the last save
            if self.terminal is not None:              # stage 4b-B: the terminal first, before the server stops
                self._close_terminal()
            self.gamewin.stop()                        # an opener's wait ends; nothing is closed
            if self.feeder is not None:
                self.feeder.stop()
            if self.server is not None:
                self.server.stop()                     # new connections; requests in flight finish
            try:
                self._last_save_at_stop()
            except Exception:                          # noqa: BLE001
                self._error("the last save")
            if self.names.kept.changed:
                self._save_places()                    # T1109: what the stream said is in no log to read again
            self._rec_stop()                           # stage R3: the close queued, the writer asked to end (no wait)
            self._fr_stop()                            # T619 stage F3: the capture's end and reading queued (no wait)
            self._st_stop()                            # T658 stage S2: the sampler stopped (at most sysstats.STOP_S)
            self._join_readouts()                      # stage 6b-B: at most READOUTS_JOIN_SECONDS, outside the lock
            self._join_rig()                           # stage M2: at most RIG_JOIN_SECONDS, outside the lock
            self._rec_join()                           # stage R3: at most RECORD_JOIN_SECONDS, outside the lock
            self._fr_join()                            # T619 stage F3: at most FRAMES_JOIN_SECONDS, outside the lock
            self._remove_run()
            lock.release()
            lg.info("stopped")

    def _port_taken(self, kind, why, err):
        if kind == "scdash":
            text = "another dashboard instance (pid %s, a different data folder) is using port %d" % (
                why.get("pid"), self.port)
        else:
            text = "port %d is taken by another program, not this dashboard (%s)" % (
                self.port, why or (err.__class__.__name__ if err else "it answers"))
        self.log.error("not starting: %s. Set \"port\" in %s to another number.", text, self.paths.config.name)
        self.refusal = ("port", kind, text)
        return EXIT_PORT

    def _write_run(self):
        """run.json: how the commands find this instance and its token. Until it is written,
        `status` and `stop` see a held lock and nothing they can talk to, and nothing can stop the
        instance. So a write that fails is tried again every RUN_JSON_RETRY_SECONDS (a file held
        for a moment), and after RUN_JSON_GIVE_UP_SECONDS the instance stops with exit 3; the next
        start, or the scheduled relaunch, tries again."""
        now = self.mono()
        if self._run_give_up is None:
            self._run_give_up = now + config.RUN_JSON_GIVE_UP_SECONDS
        self._run_due = True
        self._next_run_try = now + config.RUN_JSON_RETRY_SECONDS
        try:
            written = self._write(self.paths.run, {
                "program": PROGRAM, "version": __version__, "pid": os.getpid(), "port": self.port,
                "started": self.started_iso, "token": self.token, "mode": self.mode,
                "data_dir": str(self.paths.data), "log": str(self.log_path) if self.log_path else None,
                "python": sys.executable, "created": winutil.process_created()})
        except Exception:                              # noqa: BLE001 - tried again from tick()
            self._error("writing run.json")
            written = False
        if written:
            self._run_due = False
            return
        if now >= self._run_give_up:
            self.log.error("stopping: %s could not be written in %.0f s, so no command could find this instance, "
                           "read its token or stop it (exit %d; the next start tries again)",
                           self.paths.run.name, config.RUN_JSON_GIVE_UP_SECONDS, EXIT_SETUP)
            self._exit_code = EXIT_SETUP
            self._halt()

    def _write(self, path, obj, indent=1):
        """write_json for a file in the data folder, never through a junction or a link on the way
        to it: such a write is skipped (reported once). True when written; a failed
        write raises."""
        if self._linked(path):
            return False
        write_json(path, obj, indent)
        return True

    def _linked(self, path, include_self=False):
        """Is there a junction or a link below the data folder on the way to `path`? Reported once."""
        bad = link_on_the_way(self.paths.data, path, include_self)
        if bad is None:
            return False
        if str(bad) not in self._links_logged:
            self._links_logged.add(str(bad))
            self.log.error("%s is a junction or a link: nothing is written or swept through it", bad)
        return True

    def _remove_run(self):
        run = read_json(self.paths.run)
        if valid_run(run) and run["pid"] == os.getpid() and run["started"] == self.started_iso:
            try:
                self.paths.run.unlink()
            except OSError:
                pass

    def request_stop(self):
        self._halt()

    def _halt(self):
        """End the loop: the stop flag, and the loop's wait cut short. From here on a change from
        the page gets a 503 (it could be answered and then lost at the stop: finding F)."""
        self._closing = True
        self._stop.set()
        self._wake.set()

    def _install_signals(self):
        if threading.current_thread() is not threading.main_thread():
            return
        for name in ("SIGTERM", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is not None:
                try:
                    signal.signal(sig, lambda *_: self._halt())
                except (OSError, ValueError):
                    pass

    def _page_vars(self):
        """What the page is served with: its layout, its mode, and which instance served it (pid
        and start), so it can tell from the first stream message on whether the service it talks
        to was restarted and its token is dead."""
        return {"terminal": "on" if self.term_on else "off", "mode": self.mode,   # the switch in force (S4)
                "instance": "%d/%s" % (os.getpid(), self.started_iso),
                "orient": self.page_orientation}            # data-orient: the first paint is already the layout chosen

    def _register(self, srv):
        """Every endpoint, behind its guard. Stage 3's four changes to the user block are CHANGE
        routes (dashboard/STATE.md, "The message and the endpoints"); stage 4b adds the terminal
        (CHANGE for keystrokes, a Hub of its own behind PRIVATE for its output, both with the
        window's key since stage 4b-C: WINDOW_CHANGE, WINDOW_PRIVATE; `enter` is CHANGE)."""
        srv.route("GET", "/theme.css", self._theme_css, READ)
        srv.route("GET", "/api/health", self._api_health, READ)
        srv.route("GET", "/api/status", self._api_status, READ)
        srv.route("GET", "/api/state", self._api_state, READ)
        srv.stream("/api/stream", self.hub, READ)
        srv.route("POST", "/api/shutdown", self._api_shutdown, CHANGE)
        srv.route("POST", "/api/view", self._api_view, CHANGE)
        srv.route("POST", "/api/view/live", self._api_live, CHANGE)
        srv.route("POST", "/api/timers/add", self._api_timer_add, CHANGE)
        srv.route("POST", "/api/timers/remove", self._api_timer_remove, CHANGE)
        srv.route("POST", "/api/settings", self._api_settings, CHANGE)   # settings stage S3: one key of config.json
        srv.route("POST", "/api/picks/ores", self._api_picks_ores, CHANGE)     # PLAN T277 stage P1: the picks
        srv.route("POST", "/api/picks/place", self._api_picks_place, CHANGE)
        srv.route("POST", "/api/picks/show", self._api_picks_show, CHANGE)
        srv.route("POST", "/api/picks/group", self._api_picks_group, CHANGE)   # stage FW1
        srv.route("POST", "/api/picks/group/show", self._api_picks_group_show, CHANGE)
        srv.route("POST", "/api/picks/pin", self._api_picks_pin, CHANGE)
        srv.route("POST", "/api/contracts/dismiss", self._api_contracts_dismiss, CHANGE)    # stage FW5
        srv.route("POST", "/api/dismiss", self._api_dismiss, CHANGE)          # plan DX §5.4: a box's x
        srv.route("POST", "/api/ffb", self._api_ffb, CHANGE)                  # plan T693 stage B3b-1: one setting
        srv.route("POST", "/api/trade/ask", self._api_trade_ask, CHANGE)      # plan T943 stage TD2: a desk run
        srv.route("POST", "/api/trade/pin", self._api_trade_pin, CHANGE)      # a row pinned, or none
        srv.route("POST", "/api/trade/gone", self._api_trade_gone, CHANGE)    # plan T964 H-V6: a load not carried
        srv.route("POST", "/api/daylight", self._api_daylight, CHANGE)        # plan T1108: a sunrise or sunset seen
        srv.route("GET", "/rig/actions.json", self._rig_actions, READ)   # from the data folder
        srv.route("GET", "/api/catalog", self._api_catalog, READ)        # PLAN T277 stage P2: built once per run
        srv.route("GET", "/api/catalog/contracts", self._api_catalog_contracts, READ)   # stage FW3
        srv.route("GET", "/api/catalog/goods", self._api_catalog_goods, READ)
        srv.route("GET", "/api/catalog/shops", self._api_catalog_shops, READ)
        srv.route("GET", "/api/catalog/blueprints", self._api_catalog_blueprints, READ)
        srv.route("GET", "/api/guild", self._api_guild, READ)            # plan T1127: the guild jobs' whole strategy
        if self.terminal is not None:                  # stage 4b-B (dashboard/STATE.md, "The terminal")
            # Stage 4b-C: behind the window's key, and `enter`, where a window trades its ticket for it.
            # Stage S4: registered in every live instance, the switch on or off: while it is off each
            # answers its refusal after its guard has run (`_terminal_route`, the stream's gate).
            srv.stream("/api/terminal/out", self.terminal_stream, WINDOW_PRIVATE)
            srv.route("POST", "/api/terminal/in", self._terminal_in, WINDOW_CHANGE)
            srv.route("POST", "/api/terminal/size", self._terminal_size, WINDOW_CHANGE)
            srv.route("POST", "/api/terminal/start", self._terminal_start, WINDOW_CHANGE)
            srv.route("POST", "/api/terminal/stop", self._terminal_stop, WINDOW_CHANGE)
            self._register_window_key(srv)
            srv.set_terminal(self.term_on)             # stage S4: the vendor files and the nonce follow it

    # ------------------------------------------------------------------ changes from the page

    def _api_view(self, req):
        """Pick a view by hand: {"view": "<name>"}, one of plan.VIEWS ("reference" included)."""
        try:
            name = body_fields(req.json, ("view",))["view"]
            if not isinstance(name, str) or name not in VIEW_NAMES:
                raise BadRequest("view must be one of: %s" % ", ".join(VIEW_NAMES))
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            if self._busy_since is not None:
                # A pick is kept under the context it was made in; made on a half-read state, it
                # would be dropped the moment the rest is read.
                return 503, {"error": "still reading the log: pick again in a moment"}
            # The model the last turn left (stage 6b-B: only the loop samples), the one the next
            # build gets, so the pick is made in the context it is kept in.
            rec = boardlib.pick(self.reader.state, self.plans, name, bool(self.game_running), now,
                                readouts=self._ro_model, rig=self._rig_model(),
                                user=self.user_data)   # ruling U12: the pin build sees (read by FW6)
            if rec is None:
                return 400, {"error": "not a view that can be picked"}
            self._change_user(("view", rec))
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_live(self, req):
        """Back to Live: the hand pick (the reference cards included) is forgotten. {}."""
        try:
            body_fields(req.json, ())
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            had = self.user_data.get("view") is not None
            if had or not self._user_loaded:
                self._change_user(("view", None))
            return 200, {"ok": True, "had_pick": had}
        return self._locked_change(do)

    def _api_timer_add(self, req):
        """A quick timer: {"label": "<1 to 60 characters>", "minutes": <0.5 to 1440>}."""
        try:
            body = body_fields(req.json, ("label", "minutes"))
            label, minutes = body["label"], body["minutes"]
            if not isinstance(label, str) or not label.strip() or len(label) > MAX_LABEL_IN:
                raise BadRequest("label must be a text of 1 to %d characters" % MAX_LABEL_IN)
            # A lone surrogate ("\ud800" in the body's JSON) is taken out like a control
            # character: it is no character, and kept it would make the saved block and the
            # page's message unencodable (stage 3 review).
            label = SURROGATES.sub("", label)
            if not label.strip():
                raise BadRequest("label must be a text of 1 to %d characters" % MAX_LABEL_IN)
            if not any(visible(ch) for ch in label):
                # Only invisible characters (zero-width ones, a soft hyphen, tag characters, a
                # combining mark alone) would show as an empty timer: the wiring review, finding C.
                raise BadRequest("label must have at least one visible character")
            lo, hi = MINUTES_RANGE
            try:
                m = float(minutes) if isinstance(minutes, (int, float)) and not isinstance(minutes, bool) else None
            except OverflowError:
                m = None
            if m is None or not math.isfinite(m) or not lo <= m <= hi:
                raise BadRequest("minutes must be a number from %g to %g" % (lo, hi))
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            new = boardlib.add_quick_timer(self.user_data, label, m, now)
            if new is None:
                return 400, {"error": "the label has no text left once control characters are taken out"}
            timer = new["timers"][-1]
            self._change_user(("add", timer))
            return 200, {"ok": True, "timer": {"id": "quick:" + timer["id"], "label": timer["label"],
                                               "ready_at": timer["ready_at"]}}
        return self._locked_change(do)

    def _api_timer_remove(self, req):
        """Remove a quick timer by the id the payload gives it: {"id": "quick:<id>"}."""
        try:
            tid = body_fields(req.json, ("id",))["id"]
            if not isinstance(tid, str) or not QUICK_ID_RE.fullmatch(tid):
                raise BadRequest("id must be a quick timer's id as the payload gives it (quick:...)")
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            timers = self.user_data.get("timers") if isinstance(self.user_data.get("timers"), list) else []
            present = any(isinstance(x, dict) and x.get("id") == tid[6:] for x in timers)
            if present or not self._user_loaded:       # unread: it may be in the file
                self._change_user(("remove", tid))
            return 200, {"ok": True, "removed": present}
        return self._locked_change(do)

    # ------------------------------------------------------------------ the picks (PLAN T277 §4.2)

    def _picks_table(self, *parts):
        """The state's reference tables, or None while ores.json is missing, or while one of
        `parts` ("ores", "spots") of it is not an object (`RefData.ore_table_has`; PLAN T277 §4.2,
        round 4): the 409. The ores route needs both (an ore's spawn record is read from the
        spots), the place route the spots, the show route neither."""
        ref = self.reader.state.ref
        return ref if ref.ore_table_has(*parts) else None

    NO_ORE_TABLE = (409, {"error": "the ore table is missing: nothing to pick from"})

    def _api_picks_ores(self, req):
        """The picked ores, set whole: {"ores": [{"ore": "<name>", "min_quality": <1 to 1000 or null>}, ...]},
        0 to 6 entries (an empty list clears them). Each is stored as ores.json's own key; `ores_at`
        is stamped and `over` set to the current plan key."""
        try:
            entries = body_fields(req.json, ("ores",))["ores"]
            if not isinstance(entries, list) or len(entries) > pickslib.MAX_PICK_ORES:
                raise BadRequest("ores must be a list of at most %d" % pickslib.MAX_PICK_ORES)
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            ref = self._picks_table("ores", "spots")
            if ref is None:
                return self.NO_ORE_TABLE
            try:
                ores = pickslib.ores_from_request(entries, ref)
            except ValueError as e:
                return 400, {"error": SURROGATES.sub("", str(e))}
            self._change_user(("picks_ores", {"ores": ores, "ores_at": iso(now),
                                              "over": pickslib.plan_key(self.plans.plan)}))
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_picks_place(self, req):
        """The place picked by hand: {"spot": "<ores.json spot key>"} or {"spot": null} to clear it. On a spot
        listed by its ground (Nyx I) an optional `town`, the place key of one of its towns (T1081).
        Stored with the service's clock, the log's last event time and the anchor
        (`picks.place_record`). 503 while catching up on a large log, as `/api/view`: a pick anchored
        to a half-read state would be dropped at once."""
        try:
            body = body_fields(req.json, ("spot",), ("town",))
            spot, town = body["spot"], body.get("town")
            if spot is not None and not isinstance(spot, str):
                raise BadRequest("no such place: %s" % pickslib.error_name(spot))
            if town is not None and (spot is None or not isinstance(town, str)):
                raise BadRequest("no such town: %s" % pickslib.error_name(town))
        except BadRequest as e:
            return 400, {"error": SURROGATES.sub("", str(e))}

        def do(now):
            if self._busy_since is not None:
                return 503, {"error": "still reading the log: pick again in a moment"}
            ref = self._picks_table("spots")
            if ref is None:
                return self.NO_ORE_TABLE
            if spot is None:
                self._change_user(("picks_place", None))
                return 200, {"ok": True}
            # The table's own key is stored; a name with a control or bidi character matches none.
            info = ref.spot_info(spot) if pickslib.valid_name(spot) else None
            if info is None:
                return 400, {"error": SURROGATES.sub("", "no such place: %s" % pickslib.error_name(spot))}
            state = self.reader.state
            if town is not None and not (ref.spot_ground(info["spot"]) and state.names.town_code(town, info["name"])):
                return 400, {"error": SURROGATES.sub("", "no such town: %s" % pickslib.error_name(town))}
            self._change_user(("picks_place", pickslib.place_record(state, info["spot"], now, town)))
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_picks_show(self, req):
        """Which list Mining shows when both exist: {"show": "picks"} sets `over` to the current plan
        key, {"show": "plan"} sets it to null. The ores are kept either way."""
        try:
            show = body_fields(req.json, ("show",))["show"]
            if show not in ("picks", "plan") or not isinstance(show, str):
                raise BadRequest("show must be one of: picks, plan")
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            if self._picks_table() is None:
                return self.NO_ORE_TABLE
            self._change_user(("picks_show", pickslib.plan_key(self.plans.plan) if show == "picks" else None))
            return 200, {"ok": True}
        return self._locked_change(do)

    # ------------------------------------------------------------------ the pick groups (stage FW1)

    def _api_picks_group(self, req):
        """A pick group set whole: {"group": "contracts" or "goods" or "crafts",
        "items": [{"key": "<key>"}, ...]}, a contracts entry also {"key", "up_to": "<tier>"}; an empty
        list clears the group. Refusals in this order (`pickgroups.items_shape`, then
        `items_from_request` under the lock: 409 with the group's table missing). Each key is stored
        as the table's own; `at` is stamped, and goods' `over` set to the current plan key."""
        try:
            body = body_fields(req.json, ("group", "items"))
            name, items = body["group"], body["items"]
            if not isinstance(name, str) or name not in pickgroups.GROUPS:
                raise BadRequest("no such group: %s" % pickslib.error_name(name))
            pickgroups.items_shape(name, items)
        except (BadRequest, ValueError) as e:
            return 400, {"error": SURROGATES.sub("", str(e))}

        def do(now):
            try:
                stored = pickgroups.items_from_request(name, items, self.reader.state.ref)
            except pickgroups.TableMissing as e:
                return 409, {"error": str(e)}
            except ValueError as e:
                return 400, {"error": SURROGATES.sub("", str(e))}
            over = pickgroups.plan_key(self.plans.plan) if name == "goods" else None
            self._change_user(("picks_group", {"group": name, "value": pickgroups.set_group(name, stored, now, over)}))
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_picks_group_show(self, req):
        """Which goods Cargo shows when both exist: {"group": "goods", "show":
        "picks"} sets the goods group's `over` to the current plan key, {"show": "plan"} to null. The
        picked goods are kept either way. Any group but goods is no such group."""
        try:
            body = body_fields(req.json, ("group", "show"))
            group, show = body["group"], body["show"]
            if not isinstance(group, str) or group != "goods":
                raise BadRequest("no such group: %s" % pickslib.error_name(group))
            if not isinstance(show, str) or show not in ("picks", "plan"):
                raise BadRequest("show must be one of: picks, plan")
        except BadRequest as e:
            return 400, {"error": SURROGATES.sub("", str(e))}

        def do(now):
            self._change_user(("picks_group_show", pickgroups.plan_key(self.plans.plan) if show == "picks" else None))
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_picks_pin(self, req):
        """The contract that leads: {"mission": "<mission id>"} pins a contract whose
        status is active in the state, {"mission": null} clears the pin. Stored with the service's
        clock and the log's last event time (`pickgroups.pin_record`). 503 while catching up on a
        large log, as `/api/view`: the state is half read."""
        try:
            mission = body_fields(req.json, ("mission",))["mission"]
            if mission is not None and pickgroups.valid_key(mission) is None:
                raise BadRequest("no such contract held")       # no id in the words (review T453): the toast says it
        except BadRequest as e:
            return 400, {"error": SURROGATES.sub("", str(e))}

        def do(now):
            if self._busy_since is not None:
                return 503, {"error": "still reading the log: pick again in a moment"}
            state = self.reader.state
            if mission is None:
                self._change_user(("picks_pin", None))
                self._rec_mark("pin cleared")           # ruling U127 (check K7): the word alone, never the id
                return 200, {"ok": True}
            if not pickgroups.is_active(pickgroups.contract_of(state, mission)):
                return 400, {"error": "no such contract held"}
            self._change_user(("picks_pin", pickgroups.pin_record(state, mission, now)))
            self._rec_mark("pin set")                   # ruling U127 (check K7): the word alone, never the id
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_contracts_dismiss(self, req):
        """Stage FW5: {"mission": "<mission id>"} takes a carried contract out of
        the tracker: 400 "no such carried contract" unless the id is a carried row now (the ledger's
        rows less those the current state holds, `ledger.carried_now`); else the operation
        ("tracker_dismiss", id) and the ledger's hints worked out again (`_work_ledger`), so the next
        message has it. 503 while catching up on a large log, as `/api/picks/pin`: the state is half
        read. A refusal changes nothing."""
        try:
            mission = body_fields(req.json, ("mission",))["mission"]
        except BadRequest as e:
            return 400, {"error": SURROGATES.sub("", str(e))}

        def do(now):
            if self._busy_since is not None:
                return 503, {"error": "still reading the log: try again in a moment"}
            key = ledgerlib.mission_key(mission)
            rows = ledgerlib.carried_now(self.board_hints.get("ledger"), self.reader.state)
            if key is None or key not in {r.get("id") for r in rows}:
                return 400, {"error": "no such carried contract"}
            self._change_user(("tracker_dismiss", key))
            self._work_ledger(now)
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_dismiss(self, req):
        """Plan DX §5.4: {"key": "<box key>"} hides a box (an alert, the plan's note) until it
        changes. 400 for a body whose fields are not exactly `key` (body_fields' own words) and for a
        key that is not a box's key in its shape (dismiss.KEY_RE, whole); 503 while catching up on a
        large log. A key that is a box now (`board.held_keys` at this moment), dismissed already or
        not, is stored with the operation ("dismiss", key): {"ok": true, "hidden": true}. A key of
        the right shape that is no box now (it went between the draw and the click) changes nothing,
        not even the user block's version: {"ok": true, "hidden": false}. Every text in an answer is
        a fixed one: the request's key is never echoed."""
        try:
            key = body_fields(req.json, ("key",))["key"]
        except BadRequest as e:
            return 400, {"error": SURROGATES.sub("", str(e))}
        if not dismisslib.is_key(key):
            return 400, {"error": "key must be a box's key as the page was sent it"}

        def do(now):
            if self._busy_since is not None:
                return 503, {"error": "still reading the log: try again in a moment"}
            if key not in boardlib.held_keys(self.reader.state, self.plans, now, bool(self.game_running),
                                             readouts=self._ro_model, stream_alerts=self._stream_alerts):
                return 200, {"ok": True, "hidden": False}
            self._change_user(("dismiss", key))
            return 200, {"ok": True, "hidden": True}
        return self._locked_change(do)

    def _locked_change(self, do):
        """One change from the page, under the main loop's lock so the state is never read while
        an event is half applied. `do(now)` returns (status, answer); on 200 the board is rebuilt
        and sent (`_after_change`), and the answer carries the view the page will be shown.

        503 when the change cannot be made now: the log not read once yet (a change on an empty
        state would publish a board built on nothing, and a pick made then is dropped as soon as
        the read comes in: finding G), a stop asked for (finding F), or a main loop holding the
        lock past CHANGE_LOCK_SECONDS (reading the rest of a very large log).

        The user block is saved before the answer goes out, but outside the lock: a snapshot is
        taken under it and written after (`_write_snapshot`, in order, newest first), so a slow
        save of state.json delays the change's own answer and never the loop or another change
        (finding E); the rarer writes made under the lock are listed in `_after_read`. A write
        that fails does not change the answer: the change is made, kept in memory and sent, and
        written when a save next succeeds (the loop tries every state_save_seconds)."""
        if not self._lock.acquire(timeout=config.CHANGE_LOCK_SECONDS):
            return 503, {"error": "busy reading the log: try again in a moment"}
        seq = None
        try:
            if self._closing:
                return 503, {"error": "shutting down"}
            if not self._first_read_done:
                return 503, {"error": "still reading the log: try again in a moment"}
            now = self.clock.now()
            status, answer = do(now)
            if status == 200:
                self._after_change(now)
                v = (self.board or {}).get("view") or {}
                answer = dict(answer, view={"name": v.get("name"), "auto": v.get("auto"),
                                            "picked": bool(v.get("picked"))})
            seq = self._take_pending_save()
        finally:
            self._lock.release()
        if seq:
            self._write_snapshot(seq)
        self._wake.set()                                # the loop recomputes its wait (a new timer's moment)
        return status, answer

    def _change_user(self, op):
        """Change the user block (`apply_user_op`); saved on this turn, not after 10 s: it is the
        only record of what the user entered. Before state.json could be read, the
        change is also kept, to be applied on top of what the file holds once it can be."""
        self.user_data = apply_user_op(self.user_data, op)
        if not self._user_loaded:
            self._user_ops.append(op)
            del self._user_ops[:-config.MAX_USER_OPS]
        self._user_version += 1
        self._unsaved = True
        self._save_now = True

    def _after_change(self, now):
        """After a change from the page: the board rebuilt and sent, the user block saved. While
        the reader catches up on a large log the loop does it once caught up (nothing half-read
        goes out). While saves of state.json are failing, this one is left to the loop's own
        retry (`_save_due`): a file held by another program costs a save about 2 s of retries,
        and taken under the lock by every change that would have made the page's changes wait
        on each other, three of them long enough for a 503."""
        if self._busy_since is not None:
            return
        try:
            self._after_read(now, page=True, write=False)  # the snapshot is written after the lock
        except Exception:                              # noqa: BLE001 - the change itself is made
            self._error("a change from the page")

    # ------------------------------------------------------------------ the settings pop-up (stage S3)

    def _api_settings(self, req):
        """POST /api/settings, {"key": "<name>", "value": "<text>"}:
        one of theme.base, theme.appearance, page.orientation and (stage S4)
        terminal.enabled, "on" or "off" on the wire and true
        or false in the file (409 in a replay), and (plan DX §5.7) page.controls, "show" or "hide",
        (T619 F3, T658 S2, T943 TD2) frames.enabled, stats.enabled and trade.enabled as terminal.enabled, and (T658 S5)
        stats.limits, "recommended" or one pair or more (the rows in force: `_st_rows`) merged pair by
        pair (`_write_limits`),
        written into config.json,
        then read back through the live look, which is the one way a setting takes effect. Not
        written means not applied: nothing is set from the request itself. The write runs under the
        main lock like the other rare writes (a file held by another program costs up to 2 s)."""
        try:
            body = body_fields(req.json, ("key", "value"))
            key = body["key"]
            value = setting_value(key, body["value"], self._st_rows())
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            if key == "theme.base" and self.theme_flag is not None:
                return 409, {"error": "the base color is fixed for this run: the service was started with --base"}
            if key == "terminal.enabled" and self.terminal is None:   # stage S4: a replay's config.json is a temporary one
                return 409, {"error": "a replay has no terminal"}
            if key == "frames.enabled" and self.mode != "live":       # T619 stage F3: a replay never captures
                return 409, {"error": "a replay captures no frames"}
            if key in ("stats.enabled", "stats.limits") and self.mode != "live":   # T658 S2, S5: a replay never samples
                return 409, {"error": "a replay samples no stats"}
            if key == "trade.enabled" and self.mode != "live":        # plan T943 R-S1 (review T951 F-f): a replay
                return 409, {"error": "a replay has no trade desk"}    # runs no trade reader
            try:
                changed = self._write_setting(key, value)
                self._rec_mark("setting", {"key": key, "value": stats_limits_words(value)   # stage R3: a key and a value
                                           if key == "stats.limits" else value})            # (S5: in words and numbers)
            except SettingRefused as e:
                return e.status, {"error": e.error}
            except OSError as e:                       # the write itself: held past 2 s, a full disk
                return 503, {"error": "%s could not be written (%s): nothing was changed"
                                      % (CONFIG_SHOWN, e.__class__.__name__)}
            self._look_now()
            return 200, {"ok": True, "value": value, "changed": changed, "applied": self._setting_applied(key, value),
                         "settings": self._settings_in_force(), "theme": self._theme_block(),
                         "page": {"orientation": self.page_orientation, "controls": self.page_controls}}
        return self._locked_change(do)

    def _api_ffb(self, req):
        """POST /api/ffb, {"key": "<name>", "value": <value>} (plan T693 stage B3b-1; dashboard/STATE.md,
        "Force feedback"): `enabled` and `<effect>.on` take "on" or "off", `master` and `<effect>.strength` a
        whole number 0 to 100, and an effect must be one the block in force lists. The change is written by
        the force feedback service's own `set` (`ffblib.Writer`), its arguments from `ffblib.parse_change`
        alone, its script and folder from the service's making. On a write both files are read again at
        once and the answer carries the new block; nothing is set from the request itself."""
        try:
            body = body_fields(req.json, ("key", "value"))
            name, set_key, set_value = ffblib.parse_change(body["key"], body["value"])
        except (BadRequest, ValueError) as e:
            return 400, {"error": str(e)}
        shown = body["value"]

        def do(now):
            if self.mode != "live":
                return 409, {"error": ffblib.REPLAY_ERROR}
            if self._ffb_writer is None or not ffblib.installed(self._ffb_folder):
                return 409, {"error": ffblib.NOT_INSTALLED_ERROR}
            current = self._ffb_block
            if current is None:                    # installed since the last look: look now
                current = self._ffb_read()[2]
            if name is not None and name not in [e.get("name") for e in (current or {}).get("effects") or ()]:
                return 400, {"error": "the force feedback service lists no effect %r" % name}
            if ffblib.read_settings(self._ffb_folder)[0] == "invalid":
                return 409, {"error": ffblib.INVALID_ERROR}
            got = self._ffb_writer.set(set_key, set_value)
            if got == "invalid" and ffblib.read_settings(self._ffb_folder)[0] != "invalid":
                got = "failed"                       # exit 1 on a file that reads valid: the script itself failed
            self.log.info("force feedback: %s set to %s: %s", set_key, shown, got)
            if got == "invalid":
                return 409, {"error": ffblib.INVALID_ERROR}
            if got == "refused":
                return 409, {"error": ffblib.REFUSED_ERROR}
            if got != "ok":
                return 503, {"error": ffblib.FAILED_ERROR}
            self._ffb_gen += 1
            _, look, block, status = self._ffb_read()
            self._ffb_set(look, block, status)
            return 200, {"ok": True, "ffb": block}
        return self._locked_change(do)

    def _write_setting(self, key, value):
        """Set `key` to `value` in config.json (under the lock): True when the file was written,
        False when it held that value already (compared after parsing: "#0000FF" holds 0,0,255),
        and then nothing is written. A missing file is made holding only the key's group. Raises
        SettingRefused with the answer for a file it will not change, or OSError from the write."""
        path = self.paths.config
        if self._linked(path, include_self=True):
            raise not_a_settings_file("it is a link, or a link is on the way to it")
        sig = config.config_signature(path)
        if sig is None:                                # a folder in its place, or the stat failed
            raise SettingRefused(503, "%s cannot be read right now: try again in a moment" % CONFIG_SHOWN)
        crlf, doubled = False, []
        if sig == "missing":
            obj = {}
        else:
            kind, obj = config.read_config(path, doubled=doubled)
            if kind == "missing":                      # gone between the stat and the read
                raise SettingRefused(503, "%s changed while it was being written: nothing was changed, try again"
                                     % CONFIG_SHOWN)
            if kind == "unreadable":
                raise SettingRefused(503, "%s cannot be read right now: try again in a moment" % CONFIG_SHOWN)
            if kind == "damaged":                      # an empty file is worded as one, not as "not JSON"
                raise not_a_settings_file("it is empty" if sig[0] == 0 else obj)
            try:                                       # its own line ends: the reader hands on the object only
                with open(path, "rb") as f:
                    crlf = b"\r\n" in f.read(config.MAX_CONFIG_BYTES + 1)
            except OSError:
                raise SettingRefused(503, "%s cannot be read right now: try again in a moment" % CONFIG_SHOWN)
        if doubled:
            raise not_a_settings_file("it holds the key %s twice" % _shown_key(doubled[0]))
        if json_depth_over(obj, CONFIG_DEPTH_MAX):
            raise not_a_settings_file("nested deeper than %d" % CONFIG_DEPTH_MAX)
        group, name = key.split(".")
        if group in obj and not isinstance(obj[group], dict):
            raise not_a_settings_file("%s is there and is not an object" % _shown_key(group))
        held = obj[group].get(name) if group in obj else None
        if key == "stats.limits":                      # T658 stage S5: pair by pair, never the whole key
            return self._write_limits(path, obj, crlf, sig, held, group in obj and name in obj[group], value)
        stored = value
        if key == "theme.base":
            parsed = themelib.parse_base(held) if held is not None else None
            same = parsed is not None and "%d,%d,%d" % tuple(parsed) == value
        elif key in SWITCH_KEYS:                       # stage S4 (F3 too): JSON true or false; a 1 or "true" is another value
            stored = value == "on"
            same = held is stored
        else:
            same = isinstance(held, str) and held == value
        if same:
            settings_text(obj, crlf)                   # refused as any other change would be (step 4 before 5)
            return False
        obj.setdefault(group, {})[name] = stored       # a new key or group goes last; every other key stays
        data = settings_text(obj, crlf)
        replace_if_unchanged(path, data, sig)
        self.log.info("%s: %s set to %s from the page", config.CONFIG_NAME, key,
                      json.dumps(stored) if isinstance(stored, bool) else stored)   # as the file holds it
        return True

    def _write_limits(self, path, obj, crlf, sig, held, had, value):
        """T658 stage S5 (plan section 9): `stats.limits` in `obj` (config.json as read, `held` its
        `stats.limits`, `had` whether the key is there), under the lock, through the settings' own
        write path: the pairs named replace theirs in place, a new one goes last; then every pair equal to
        its recommended numbers (`_st_recommended`, `gpu_temp`'s with the card) is taken out, so it
        follows them; with no entry left, or with STATS_RESET, the key itself is taken out, and
        `stats.enabled` and every other key stay as they were (an empty `stats` group too). An entry the
        pop-up does not write (a "_" comment, a pair a hand edit left unusable) is kept. A `stats.limits`
        that is not an object is refused as not a settings file, but for STATS_RESET, which takes it out.
        True when the file was written, False when it held that already (nothing written)."""
        group, name = "stats", "limits"
        if value == STATS_RESET:
            limits = None
        else:
            if had and not isinstance(held, dict):
                raise not_a_settings_file("%s is there and is not an object" % _shown_key("stats.limits"))
            rec = self._st_recommended()
            merged = dict(held) if had else {}
            merged.update(value)
            limits = {k: v for k, v in merged.items() if not (k in rec and v == rec[k])} or None
        if (limits is None and not had) or (limits is not None and had and held == limits):
            settings_text(obj, crlf)                   # refused as any other change would be
            return False
        if limits is None:
            del obj[group][name]
        else:
            obj.setdefault(group, {})[name] = limits
        data = settings_text(obj, crlf)
        replace_if_unchanged(path, data, sig)
        self.log.info("%s: stats.limits set to %s from the page", config.CONFIG_NAME, stats_limits_words(value))
        return True

    def _setting_applied(self, key, value):
        """The answer's `applied`: the setting in force is the value written. For `stats.limits` (T658
        stage S5), each pair named is in force, and with STATS_RESET every pair is at its recommended
        numbers."""
        running = self._running_setting(key)
        if key != "stats.limits":
            return running == value
        want = self._st_recommended() if value == STATS_RESET else value
        return all(running.get(name) == pair for name, pair in want.items())

    def _look_now(self):
        """The live look on the file just written, at once and whatever its signature (two writes of
        one size within about 1 ms can share one), so what the service runs with is what
        the file says, read back through the one reader. A look that cannot read it records nothing,
        and the loop's next look picks it up."""
        self._theme_sig = None
        try:
            self._look_at_theme()
        except Exception:                              # noqa: BLE001 - derive and the reader never raise; guarded anyway
            self._error("looking at the theme in %s" % config.CONFIG_NAME)

    def _running_setting(self, key):
        return self._settings_in_force()[key]

    def _settings_in_force(self):
        """The settings the service runs with now (the answer's `settings`; page.controls since
        plan DX §5.7, frames.enabled since T619 F3, stats.enabled since T658 S2, stats.limits since
        T658 S5: the pairs in force (`_st_in_force`), {name: {"warn", "bad"}}). The terminal's
        switch as its word on the wire: "on" only in a live instance with it on (a replay runs no
        terminal, whatever `--terminal` lays out)."""
        return {"theme.base": self.theme.text, "theme.appearance": self.theme.appearance,
                "page.orientation": self.page_orientation,
                "terminal.enabled": "on" if self.term_on and self.terminal is not None else "off",
                "page.controls": self.page_controls,                    # plan DX §5.7
                "frames.enabled": "on" if self._fr_on else "off",       # T619 stage F3: only in a live instance
                "stats.enabled": "on" if self._st_on else "off",        # T658 stage S2: the same
                "stats.limits": self._st_in_force(),                    # T658 stage S5: the pairs in force
                "trade.enabled": "on" if self._td_on else "off"}        # plan T943 stage TD2

    def _theme_block(self):
        """`service.theme`: the theme's own block and `fixed`, true when --base fixes the base."""
        return dict(self.theme.block(), fixed=self.theme_flag is not None)

    # ------------------------------------------------------------------ endpoints

    def _api_health(self, req):
        return 200, {"program": PROGRAM, "pid": os.getpid(), "started": self.started_iso}

    def _theme_css(self, req):
        """GET /theme.css: the 13 derived colors of the current base, as one `:root` rule that
        also carries its revision (`--theme-rev`). Routed by the path alone, so the page's
        `?v=<rev>` changes nothing; no-store, as every answer."""
        t = self.theme                                 # one reference: the loop replaces it whole
        return 200, (t.css, "text/css; charset=utf-8")

    def _api_state(self, req):
        text = self.hub.latest
        if text is None:
            return 503, {"error": "no state yet"}
        return 200, (text.encode("utf-8"), "application/json; charset=utf-8")

    def _api_shutdown(self, req):
        why = req.json.get("reason") if isinstance(req.json.get("reason"), str) else "a request"
        # repr() keeps the reason on this one line: raw, its line breaks could write lines of their
        # own into the log, the launch check's included.
        self.log.info("shutdown asked for (%s)", repr(why[:80]))
        self._halt()
        return 200, {"ok": True, "pid": os.getpid()}

    def _api_status(self, req):
        return 200, self.status()

    def status(self):
        """The instance's own figures. The session id is the log's first line, so every text goes
        through `clean_all` (no control or bidi character reaches a console or a script), and
        through `scrub` (the plan's notice, a pick's name: no lone surrogate either). Paths are
        shown with the user's profile folder as %USERPROFILE% (`shown_path`): the interpreter's
        full path held the Windows user name (the wiring review, privacy)."""
        st = self.reader.state.session
        shown = (self._last_state or {}).get("session") or {}
        f = self.reader.follower
        t = os.times()
        b = self.board or {}                       # one reference, read once: the loop may replace it
        v = b.get("view") or {}
        problems = [p for p in b.get("problems") or [] if isinstance(p, str)]
        bplan = b.get("plan") or {}
        nxt = b.get("next_change_ms")
        timers = self.user_data.get("timers") if isinstance(self.user_data.get("timers"), list) else []
        pick = self.user_data.get("view") if isinstance(self.user_data.get("view"), dict) else None
        return scrub(clean_all({
            "program": PROGRAM, "version": __version__, "pid": os.getpid(), "started": self.started_iso,
            "uptime_s": round(time.time() - self.started, 1), "mode": self.mode, "port": self.port,
            "loop": self._loop_block(),                # T141: the main loop's last turn
            "data_dir": shown_path(self.paths.data), "python": shown_path(sys.executable),
            "below_normal_priority": winutil.is_below_normal(),
            "game": {"process": self.settings["game_process"] if self.mode == "live" else None,
                     "running": bool(self.game_running), "since": iso(self.game_since),
                     "last_seen": iso(self.game_last_seen)},
            "log": {"path": shown_path(self.log_path) if self.log_path else None, "status": self.log_status,
                    "offset": f.offset, "sessions_read": f.sessions},
            "session": {"id": st["id"], "game": st["game"], "last_event": iso(st["last_t"]),
                        "events": st["events"], "unreadable": shown.get("unreadable", 0),
                        "withheld": shown.get("withheld", 0), "withheld_tips": shown.get("withheld_tips", 0)},
            "memory": winutil.own_memory(), "cpu_s": round(t.user + t.system, 2),
            "pages": self.hub.clients, "publishes": self.publishes,
            "requests": self.server.requests if self.server else 0,
            "refused": self.server.refused if self.server else 0,
            "errors": self.errors, "summaries_written": self.summaries_written,
            "replay": self._replay_block(),
            "board": {"view": v.get("name"), "auto": v.get("auto"), "rule": v.get("rule"), "why": v.get("why"),
                      "picked": bool(v.get("picked")), "builds": self.board_builds,
                      "next_change": iso(nxt / 1000.0) if isinstance(nxt, (int, float)) else None,
                      "problems": len(problems), "problem_list": problems[:10]},
            "plan": {"path": shown_path(self.plans.path), "loaded": self.plans.plan is not None,
                     "notice": self.plans.notice, "updated": bplan.get("updated"), "run": bplan.get("run")},
            "user": {"read": self._user_loaded, "quick_timers": sum(1 for x in timers if isinstance(x, dict)),
                     "pick": pick.get("view") if pick else None,
                     "dismissed_keys": len(_dismissed_keys_of(self.user_data))},   # plan DX R18
            "reference_tables": list(refdata.shared().loaded),
            "window": self.gamewin.status(),
            "theme": dict(self._theme_block(), **{"from": self._theme_from}),   # `fixed` too (stage S3)
            "page": {"orientation": self.page_orientation, "from": self._page_from,
                     "controls": self.page_controls},                      # plan DX §5.7
            "actions": self._actions_status(),
            "terminal": self._terminal_status(),
            "telemetry": self._telemetry_status(),      # stage 6b-B: never a reading value
            "rig_input": self._rig_status(),            # stage M2: never a button state
            "record": self._rec_status(),              # stage R3: the switch and counts, never a recorded value
            "frames": self._fr_status(),               # T619 stage F3: the switch and the capture's state
            "stats": self._st_status(),                # T658 stage S2: the switch and the sampler's figures
            "ffb": dict(self._ffb_look),              # plan T693 stage B3b-1: what was read, in words
            "trade": self._td_block(),                # plan T943 stage TD2: R-S8, never the balance
            "daylight": {"sightings": len(self._dl.lines), "skipped": self._dl.skipped,    # plan T1108
                         "clocks": (self.board_hints["daylight"] or {}).get("clocks")},
        }))

    # ------------------------------------------------------------------ the actions list

    def _setup_actions(self):
        """The switch, read once, when the service is made (`actionslib.switch`). Live: the route
        serves this data folder's list, and unless the switch is `off` a step checks it once at the
        start (`_start_actions`). A replay runs no step (its data folder is temporary): with the
        switch unset its route serves the default data folder's list, read-only, and its message
        carries a `ready` block read from that list once; `off` or a script path: no block, 404."""
        kind, builder = actionslib.switch()
        # Stage K4: the list read for the keys (once per change of its size and time, and only when
        # `_keys_due` is set: at the start, when the step publishes, when a game run ends), its KY-M6
        # word, and the hands context last recorded (`ctx` lines).
        self._keys = None
        self._keys_pack = {"snap": None, "word": "none"}
        self._keys_version = 0
        self._keys_due = True
        self._ctx_last = None
        self._actions = None
        self._actions_block = None       # service.actions in the message; replaced whole, never changed in place
        if self.mode == "replay":
            self._actions_list = actionslib.list_path(config.DATA_DIR) if kind == "builder" else None
            return
        self._actions_list = actionslib.list_path(self.paths.data)
        if kind == "off":
            return
        live = config.live_folder(self.settings)
        self._actions = actionslib.Step(
            self.paths.data, live, builder, self.log, publish=self._actions_changed,
            linked=lambda path: self._linked(path, include_self=True), write=self._write, error=self._error,
            ready=lambda: self._first_read_done, stopping=lambda: self._closing,
            game=lambda: bool(self.game_running))   # KY-F3: no build after a game run while it runs again

    def _start_actions(self):
        """At the start, once the server listens: the step's first block (`checking`) and its thread,
        whose build waits for the log's first read; the temporary files a stopped instance left in
        data/rig/ swept first. In a replay, the block read from the default folder's list."""
        if self._actions is not None:
            rig = self.paths.data / actionslib.RIG_DIR
            if not self._linked(rig, include_self=True):
                swept = sweep_temp_files(rig)
                if swept:
                    self.log.info("removed %d temporary file(s) a stopped instance left in %s/", swept, rig.name)
            self._actions.start()
        elif self.mode == "replay" and self._actions_list is not None:
            block = actionslib.replay_block(self._actions_list)
            if block is not None:
                with self._lock:
                    self._actions_block = block
                    self._dirty = True

    def _actions_changed(self, block):
        """The step's block changed (`checking`, `building`, then `ready` or `failed`): stored and sent
        at once, the way a change from the page is (`_after_change`), from the step's own thread, so
        the result does not wait for the loop's next turn (10 s with no game). Before the log's
        first read, and while the reader catches up on a large log, it is only stored: the loop's
        own next message carries it (nothing half-read goes out). After a stop, nothing."""
        seq = None
        with self._lock:
            if self._closing:
                return
            self._actions_block = dict(block)
            self._keys_due = True                      # stage K4: the list may be new
            self._dirty = True
            if self._first_read_done:
                self._after_change(self.clock.now())
                seq = self._take_pending_save()
        if seq:
            self._write_snapshot(seq)

    def _actions_status(self):
        """`status`'s `actions`: the block, and the record's result, exit code and time. No path."""
        block = self._actions_block
        if block is None:
            return None
        outcome = self._actions.outcome if self._actions is not None else {}
        return dict(block, result=outcome.get("result"), code=outcome.get("code"), took_ms=outcome.get("took_ms"))

    # ------------------------------------------------------------------ the terminal (stage 4b-B; dashboard/STATE.md, "The terminal")

    def _setup_terminal(self, lead, private_dir):
        """The terminal's stream and its deciding object, made in every live instance since stage S4
        (before, only with `terminal.enabled` true): the switch (`term_on`) is a gate in front of
        them, opened and closed while the service runs (`_take_terminal`). A replay has none of it
        (`--terminal` only lays the page out). The block's other keys are read here, once; a change
        of them needs a restart. `lead` is code's (the tests' stand-in): no setting, environment
        variable, request or option gives it."""
        self.terminal = self.terminal_stream = None
        self.window_key = None                         # stage 4b-C: made with the terminal (_setup_window_key)
        self.private = PrivateFiles(self.paths.data, private_dir)
        block = dict(config.DEFAULTS["terminal"], **(self.settings.get("terminal") or {}))
        if self.mode != "live":
            return
        self.terminal_stream = ByteStream(replay_bytes=int(block["replay_kb"]) * 1024,
                                          keepalive=self.settings["keepalive_seconds"], retry_ms=self.settings["retry_ms"],
                                          log=self.log)
        self.terminal_stream.set_gate(self.term_on)    # stage S4: closed while the switch is off
        self.terminal = terminallib.Terminal(block, config.REPO_ROOT, self.private, self.terminal_stream,
                                             lead=lead, log=self.log, clock=lambda: self.mono(),
                                             enabled=self.term_on, on_event=self._rec_event)   # stage R3
        self._setup_window_key()                       # stage 4b-C

    def _close_terminal(self):
        """At the stop: the program and its tree end before the server stops (at most 5 s), a run
        being ended by a switch-off included (stage S4: `Terminal.close` joins its thread)."""
        try:
            self.terminal.close(terminallib.STOP_SECONDS)
        except Exception:                              # noqa: BLE001 - the stop goes on
            self._error("stopping the terminal")

    def _terminal_status(self):
        """`status`'s `terminal` block: no conversation id, no path. Stage S4: in a live instance
        `enabled` is the switch in force, `from` where it came from ("config.json", "default", or
        "refused" with `refused` beside it: fixed words, no value from the file), `window_key`
        true, and the rest of the block (`Terminal.info()`) whether it is on or off. In a replay
        `{"enabled": false}`."""
        if self.terminal is None:
            return {"enabled": False}
        out = {"enabled": bool(self.term_on), "from": self._term_from, "window_key": self.window_key is not None}
        if self._term_from == "refused":
            out["refused"] = self._term_refused
        out.update((k, v) for k, v in self.terminal.info().items() if k != "enabled")
        return out

    def _terminal_route(self, req, required, check, gated=True):
        """A terminal route's body checked exactly (`body_fields`), then `check(body)` -> (status,
        answer). 503 from the moment a stop is asked for, and (stage S4) while the switch is off,
        but for `enter` (`gated` false: the window's key, whatever the switch). The guard has run
        before this. The terminal's own check, under its lock, is the one that closes the race;
        this one saves the work. Not through `_locked_change()`: a key must never wait for the main
        loop's lock, which a long log read holds."""
        if self._closing:
            return 503, {"error": "shutting down"}
        if gated and not self.term_on:
            return 503, {"error": terminallib.OFF_ERROR}
        try:
            return check(body_fields(req.json, required))
        except BadRequest as e:
            return 400, {"error": str(e)}

    def _terminal_in(self, req):
        def check(body):
            seq, d = body["seq"], body["d"]
            if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
                raise BadRequest("seq must be a whole number, 0 or more")
            if not isinstance(d, str) or not 1 <= len(d) <= TERMINAL_KEYS_MAX:
                raise BadRequest("d must be a text of 1 to %d characters" % TERMINAL_KEYS_MAX)
            if SURROGATES.search(d):
                raise BadRequest("d holds a lone surrogate")
            out = self.terminal.keys(seq, d)
            self._rec_keys_in(d)                       # stage R3: counted, never the text
            return out
        return self._terminal_route(req, ("seq", "d"), check)

    def _terminal_size(self, req):
        def check(body):
            cols, rows = body["cols"], body["rows"]
            for name, v, (lo, hi) in (("cols", cols, terminallib.COLS), ("rows", rows, terminallib.ROWS)):
                if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                    raise BadRequest("%s must be a whole number from %d to %d" % (name, lo, hi))
            return self.terminal.size(cols, rows)
        return self._terminal_route(req, ("cols", "rows"), check)

    def _terminal_start(self, req):
        def check(body):
            if not isinstance(body["resume"], bool):
                raise BadRequest("resume must be true or false")
            return self.terminal.start(body["resume"])
        return self._terminal_route(req, ("resume",), check)

    def _terminal_stop(self, req):
        return self._terminal_route(req, (), lambda body: self.terminal.stop())

    # ------------------------------------------------------------------ the window's key (stage 4b-C; dashboard/STATE.md, "The terminal")

    def _setup_window_key(self):
        """With the terminal: the key's keeper (windowkey.WindowKey, in the private folder). The
        window with the game, made after the terminal, gets its ticket (`make_ticket`), the drop of a
        ticket no launch carried (`drop_ticket`) and the hold on its close (`self.terminal.busy`)
        through its constructor (`__init__`); with the terminal off it has none of them."""
        self.window_key = windowkeylib.WindowKey(self.private, self.log)

    def _register_window_key(self, srv):
        """At the start, before the server answers: window.json's hash to the guard, `enter`, the
        stream's second look at the key when a reader attaches, and what stage D's xterm.js needs
        (its three files and the style nonce)."""
        srv.route("POST", "/api/terminal/enter", self._terminal_enter, CHANGE)
        self.window_key.attach(srv, self.terminal_stream)
        self.terminal_stream.admit = srv.window_ok
        srv.serve_xterm()

    def _terminal_enter(self, req):
        """POST /api/terminal/enter `{"ticket": "<text>"}`: the page token and the origin, as every
        change (never a read, never from the address). Stage S4: the switch on or off, so a window
        opened while it is off has its key when it is turned on."""
        return self._terminal_route(req, ("ticket",), lambda body: self.window_key.enter(body["ticket"]), gated=False)

    def _rig_actions(self, req):
        """GET /rig/actions.json, from the data folder, by rig.json's rules: a plain folder and a plain
        file of at most 1 MiB, read from disk at each request; a 404 for anything else, and before
        the first build. The record beside it has no route."""
        return actionslib.serve(self._actions_list)

    # ------------------------------------------------------------------ the catalog (PLAN T277 §4.4, stage P2)

    def _build_catalog(self):
        """Build the catalog once per run (`catalog.make`, with the views' `RefData` and this service's
        place names), at the start of `start_reading`, before the first board is built and outside the
        loop's lock: the files are read and the answer encoded with the lock free; only the result is
        set under it, with `board_hints["catalog_rev"]`, so the first message carries the `rev`. A
        catalog that cannot be built leaves the hint null and the route answering 503 with the
        exception's type; it is logged on one line and never raises. A second call does nothing."""
        if self.catalog is not None:
            return
        st = self.reader.state
        ref = getattr(st, "ref", None) or refdata.shared()
        t0 = time.perf_counter()
        try:
            data, rev = cataloglib.make(ref, getattr(st, "names", None) or self.names)
            out = {"bytes": data, "rev": rev, "error": None}
        except Exception as e:                         # noqa: BLE001 - said in the answer and the log
            out = {"bytes": None, "rev": None, "error": cataloglib.cut(type(e).__name__, 60) or "Exception"}
        out["took_ms"] = int(round((time.perf_counter() - t0) * 1000))
        if out["error"] is None:
            self.log.info("the catalog: %d bytes, built in %d ms", len(out["bytes"]), out["took_ms"])
        else:
            self.log.warning("the catalog could not be built: %s", out["error"])
        with self._lock:
            self.catalog = out
            self.board_hints["catalog_rev"] = out["rev"]

    def _api_catalog(self, req):
        """GET /api/catalog: the catalog's bytes as built at the start, or 503 with why (STATE.md)."""
        c = self.catalog
        if c is None:
            return 503, {"error": cataloglib.NOT_BUILT}
        if c["bytes"] is None:
            return 503, {"error": "the catalog could not be built: %s" % c["error"]}
        return 200, (c["bytes"], "application/json; charset=utf-8", ())

    # ------------------------------------------------------------------ the contract and goods catalogs (stage FW3)

    def _build_catalogs(self):
        """Build the contract, goods, blueprint and shop catalogs once per run (`catalogs.build_contracts`,
        `catalogs.build_goods`, `catalogs.build_blueprints`, `shops.build_shops`, with the views' `RefData` and this
        service's place names), right after the ore catalog in `start_reading`, before the first board
        is built and with the loop's lock free; only the results are set under it, with
        `board_hints["catalog_revs"]`. A catalog that cannot be built leaves its rev null and its route
        answering 503 with the exception's type; it is logged on one line and never raises. A second
        call does nothing."""
        if all(v is not None for v in self.catalogs.values()):
            return
        st = self.reader.state
        ref = getattr(st, "ref", None) or refdata.shared()
        names = getattr(st, "names", None) or self.names
        built = {}
        for name, make in (("contracts", lambda: catalogslib.build_contracts(ref)),
                           ("goods", lambda: catalogslib.build_goods(ref, names)),
                           ("blueprints", lambda: catalogslib.build_blueprints(ref)),
                           ("shops", lambda: shoplib.build_shops(ref)),
                           ("guild", lambda: guildlib.make(ref))):               # plan T1127: `GET /api/guild`
            t0 = time.perf_counter()
            try:
                data, rev = make()
                out = {"bytes": data, "rev": rev, "error": None}
            except Exception as e:                     # noqa: BLE001 - said in the answer and the log
                out = {"bytes": None, "rev": None, "error": cataloglib.cut(type(e).__name__, 60) or "Exception"}
            out["took_ms"] = int(round((time.perf_counter() - t0) * 1000))
            if out["error"] is None:
                self.log.info("the %s catalog: %d bytes, built in %d ms", name, len(out["bytes"]), out["took_ms"])
            else:
                self.log.warning("the %s catalog could not be built: %s", name, out["error"])
            built[name] = out
        with self._lock:
            self.catalogs = built
            self.board_hints["catalog_revs"] = {"contracts": built["contracts"]["rev"], "goods": built["goods"]["rev"],
                                                "blueprints": built["blueprints"]["rev"], "shops": built["shops"]["rev"]}

    def _serve_catalog(self, name):
        c = self.catalogs.get(name)
        if c is None:
            return 503, {"error": catalogslib.NOT_BUILT}
        if c["bytes"] is None:
            return 503, {"error": "the catalog could not be built: %s" % c["error"]}
        return 200, (c["bytes"], "application/json; charset=utf-8", ())

    def _api_guild(self, req):
        """GET /api/guild: how to open a site and every guild job's strategy, as built at the start, or 503 with why
        (STATE.md; plan T1127)."""
        return self._serve_catalog("guild")

    def _api_catalog_contracts(self, req):
        """GET /api/catalog/contracts: one row per contract family, as built at the start, or 503 with
        why (STATE.md, "The contract catalog")."""
        return self._serve_catalog("contracts")

    def _api_catalog_goods(self, req):
        """GET /api/catalog/goods: one row per commodity with a price, as built at the start, or 503
        with why (STATE.md, "The goods catalog")."""
        return self._serve_catalog("goods")

    def _api_catalog_shops(self, req):
        """GET /api/catalog/shops: every shop, and every good a shop was reported to sell, as built at the
        start, or 503 with why (STATE.md, "The shop catalog"; T1079)."""
        return self._serve_catalog("shops")

    def _api_catalog_blueprints(self, req):
        """GET /api/catalog/blueprints: one row per player blueprint, as built at the start, or 503 with
        why (STATE.md, "The blueprint catalog"; stage AC1)."""
        return self._serve_catalog("blueprints")

    # ------------------------------------------------------------------ the game's stream (stage 6b-B; dashboard/CLAUDE.md, "Stage 6 in the service")

    def _setup_readouts(self, given):
        """The stream's reader (`readouts.Readouts`), made only in a live instance with
        `telemetry.enabled` true that follows a log; a test hands one in (`given`), which is used
        whatever the mode and the setting say. Made, it connects to nothing: its thread starts in
        `run()` (`_start_readouts`) and idles until the gate opens (`_ro_gate`), which it does only
        on a port this run of the game announced in its log. A replay never makes one
        (readings are not history).

        The program file the gate asks for is the one beside the log that is
        followed, `<the log's folder>/Bin64/<game_process>`: LIVE\\Bin64\\StarCitizen.exe for the
        real service. Never `settings["live"]` or `config.default_live()`: it never opens the real
        program file, which `default_live()` would hand a test instance (the repo sits inside the
        game install). Only the name of `game_process` is used, so the file is always in that
        folder. A test instance (a log in a temporary folder, a stand-in process name) has no such
        file, and **the gate asks that it exists** (`_ro_gate`, one stat, nothing opened), so such
        an instance never starts CIG's bridge (plan T1009 4.5).

        5.0 (plan T981 stage A4): the reader is made with the log's folder as the game's folder
        (`live_dir`): the bridge reads the passphrase there itself, and the gate reads the game's
        switches there (`_ro_side_turn`), never the passphrase.

        With none made, `_ro_why_off` says why, for `status`: "config", "replay" or "no log";
        `_ro_refused` holds config.telemetry_setting's words when the setting was refused (a wrong
        value, or a config.json that could not be read at the start, means off).

        The reader is CIG's bridge (plan T1009; the one reader since stage S7). With
        `telemetry.capture` true it records to `<data>/telemetry/capture/<UTC
        yyyymmdd-hhmmss>.sctlm`, one file per start of the bridge (`_ro_capture_file`; nothing in
        that folder is ever deleted by the service). Under the tests' fence a reader made here gets
        FENCED_BRIDGE as its program, so no test instance can start the bridge."""
        block = self.settings.get("telemetry") or {}
        self._ro_capture = False         # the bridge is asked to record each of its runs
        self._ro_fenced = False          # the bridge pointed at FENCED_BRIDGE (the tests' fence)
        self._ro_enabled = block.get("enabled") is True if isinstance(block, dict) else False
        self._ro_refused = block.get("refused") if isinstance(block, dict) and isinstance(block.get("refused"), str) else None
        self.readouts = None
        self._ro_why_off = None
        self._ro_exe = None              # the program file the gate looks for (one stat), beside the followed log
        if self.log_path is not None:
            name = Path(str(self.settings.get("game_process") or config.DEFAULTS["game_process"])).name
            self._ro_exe = self.log_path.parent / "Bin64" / name
        if given is not None:
            self.readouts = given
        elif self.mode != "live":
            self._ro_why_off = "replay"
        elif not self._ro_enabled:
            self._ro_why_off = "config"
        elif self.log_path is None:
            self._ro_why_off = "no log"
        else:
            bridge = None
            if os.environ.get(GAME_FENCE_ENV):
                bridge = {"program": self.paths.telemetry / FENCED_BRIDGE}
                self._ro_fenced = True
            self._ro_capture = config.telemetry_capture(block)
            self.readouts = readoutslib.Readouts(live_dir=self.log_path.parent, bridge=bridge,
                                                 capture_file=self._ro_capture_file if self._ro_capture else None,
                                                 texts=config.telemetry_texts(block),
                                                 say=lambda text: self.log.warning("telemetry: %s", text))
        self._ro_model = None            # the model the last turn sampled: replaced whole, never changed in place
        self._ro_version = 0             # moves each time that model changes (a board input)
        self._ro_base = None             # follower.sessions when the game process appeared (the gate's third condition)
        self._ro_in_game = False         # the log said "in_game" on the last turn (the nudge)
        self._ro_was_open = False        # the gate was open on the last turn (`lost`)
        self._ro_stale_turns = 0         # turns whose model was stale
        self._ro_lost = 0                # times a model went to None while the gate stayed open
        # The condition last seen by the turn (its log line). It starts as "idle", the word a first
        # turn with no game gives, so that turn logs nothing: it ran after the first message, and a
        # test counting the log's lines at that message lost the race (the review T077, A).
        self._ro_condition = "idle"
        self._ro_lines = 0               # condition lines logged for this run of the game
        # Plan T981 stage A4: the game's side as the gate last read it (`Readouts.game_side()`:
        # fixed words, numbers and a count, never a text), when (the interval clock), and the
        # cautions already logged in this run of the game. All three are dropped when the game goes.
        self._ro_side = None
        self._ro_side_t = None
        self._ro_warned = set()
        # Plan T1009 stage S4a (`_ro_bridge_turn`): the bridge's start and exit counts last seen, and
        # the lines logged of them in this run of the game.
        self._ro_bridge_counts = (0, 0)
        self._ro_bridge_lines = 0

    def _ro_capture_file(self):
        """`<data>/telemetry/capture/<UTC yyyymmdd-hhmmss>.sctlm` for one start of the bridge, asked for
        by the reader's thread at each start: the bridge creates its file anew, so with one name per run
        of the service every launch of the game wrote over the last capture (T1044, Dec 19, 2026). A
        start in the same second as a file that is there gets "-2" and so on. The folder is made here (no
        junction or link on the way, as `_write` asks); None when it cannot be."""
        folder = self.paths.telemetry / CAPTURE_FOLDER
        try:
            if self._linked(folder, include_self=True):
                return None
            folder.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
            path, n = folder / (stamp + ".sctlm"), 1
            while path.exists():
                n += 1
                path = folder / ("%s-%d.sctlm" % (stamp, n))
            return path
        except Exception:                              # noqa: BLE001 - no capture rather than no stream
            self._error("making the stream's capture folder")
            return None

    def _start_readouts(self):
        """In `run()`, once the server listens and before the loop: the reader's thread, idle until
        the gate opens. A `Service` driven in this process (`start_reading()` and `tick()`, the
        tests) never gets here, and every step below works on a reader never started."""
        if self.readouts is None:
            if self._ro_why_off == "config" and self._ro_refused:
                # The user's decision (2026-11-29): a setting that cannot be used means off, said once.
                self.log.warning("telemetry: not read (%s)", self._ro_refused)
                return
            self.log.info("telemetry: not read (%s)", {
                "config": "telemetry.enabled is false in %s" % config.CONFIG_NAME, "replay": "a replay",
                "no log": "no log is followed"}.get(self._ro_why_off, self._ro_why_off))
            return
        if self._ro_fenced:                            # plan T1009 stage S4a
            self.log.warning("%s is set: the stream's bridge is never started (the tests' fence)", GAME_FENCE_ENV)
        try:
            self.readouts.start()
        except Exception:                              # noqa: BLE001 - the dashboard runs without the stream
            self._error("starting the stream's reader")
            return
        self.log.info("telemetry: source sdk%s",       # plan T1009 stage S4a: which reader, said once
                      "; the bridge records to the capture folder" if self._ro_capture else "")
        self.log.info("telemetry: on; the stream is read only on a port this run of the game announces in its log,"
                      " or, on 5.0, when the game's own files say telemetry is on")

    def _stop_readouts(self):
        """At the stop, right after `_closing` is set: the reader asked to end and any connection
        closed. It never blocks; not called under the service's lock."""
        if self.readouts is None:
            return
        try:
            self.readouts.stop()
        except Exception:                              # noqa: BLE001 - the stop goes on
            self._error("stopping the stream's reader")

    def _join_readouts(self):
        """After the last save: the reader's thread waited for, at most READOUTS_JOIN_SECONDS. One
        that has not ended by then is one log line, and the stop goes on (it is a daemon thread).
        Not under the service's lock."""
        if self.readouts is None:
            return
        try:
            ended = self.readouts.join(READOUTS_JOIN_SECONDS)
        except Exception:                              # noqa: BLE001 - the stop goes on
            self._error("waiting for the stream's reader")
            return
        if not ended:
            self.log.warning("telemetry: the stream's reader had not ended %.0f s after the stop; stopping without "
                             "waiting for it", READOUTS_JOIN_SECONDS)

    def _ro_announced(self):
        """(announced, port): the gate's second and third conditions, whatever the game process.
        The log's current session announced the stream (`state.stream` holds a valid port), and
        that session began after the game process appeared (`follower.sessions` past
        `_ro_base`; a service started with the game already running has no such mark, and the log
        read from the top counts). `port` is that announcement's, else None."""
        port = self._ro_log_port()
        if port is None:
            return False, None
        base = self._ro_base
        if base is not None and self.reader.follower.sessions <= base:
            return False, None
        return True, port

    def _ro_log_port(self):
        """The port the log's current session announced (`state.stream`), when it is a valid one;
        else None. Whether that session counts is `_ro_announced`'s question."""
        stream = self.reader.state.stream
        port = stream.get("port") if isinstance(stream, dict) else None
        if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
            return None
        return port

    def _ro_gate(self):
        """(on, port, condition): the stream's gate, the one rule the turn and `status` use. Open
        only when all four hold: the game process runs; the log's current session announced the
        stream; that session began after the game appeared (`_ro_announced`); the program file
        beside the log exists (`_ro_exe`, one stat, nothing opened).

        Why the third: with no game the service does not follow the log, so `state.stream` is the
        last session's announcement until a poll sees the log emptied; without it, the gate would
        open on that old line the moment a new game process appears. Why the fourth: a test instance
        has no program file beside its log, so none ever starts CIG's bridge (`_setup_readouts`). Shut, the port is None: a `Readouts` keeps an
        earlier port, so an `allow(True, ...)` with no port of this session's would connect to the
        last one, and it is never made. `condition`: "idle" (the game is not running), "not
        announced" (it runs, the gate shut), "no program file" (announced, and the game's program is
        not in `Bin64` beside the log) or "open"."""
        if self.game_running is not True:
            return False, None, "idle"
        announced, port = self._ro_announced()
        if not announced:
            port = self._ro_side_port()
            if port is None:
                side = self._ro_side if isinstance(self._ro_side, dict) else {}
                return False, None, ("off in game" if side.get("enabled") is False else "not announced")
        try:
            there = self._ro_exe is not None and os.path.isfile(self._ro_exe)
        except Exception:                              # noqa: BLE001 - not known to be there: shut
            there = False
        if not there:
            return False, None, "no program file"
        return True, port, "open"

    def _ro_side_port(self):
        """The gate's second way in (plan T981 5.6 b, and the lead's ruling of Dec 18 in plan T1009),
        for when the log announced nothing this run: the game's side as last read (`_ro_side`) says
        Game Telemetry is not off (`enabled` not False) and the bridge passes its check (`built`:
        built, its hash, its pin). No passphrase is asked for: the bridge reads the profile itself,
        and says `no-passphrase` (the condition "refused") when there is none. The port is the
        game's side's own (`user.cfg` or the environment), else READOUTS_DEFAULT_PORT; None when the
        way is shut. The program file is the gate's own check after it."""
        side = self._ro_side
        if not isinstance(side, dict) or side.get("enabled") is False or side.get("built") is not True:
            return None
        port = side.get("port")
        if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
            port = READOUTS_DEFAULT_PORT
        return port

    def _ro_bridge_turn(self, ro):
        """Plan T1009 stage S4a, each turn: one INFO line for each start and each exit of the bridge
        (its `starts` and `exits` counters moving), at most READOUTS_BRIDGE_LINES per run of the game.
        Counters and fixed words only."""
        if self.game_running is not True:
            self._ro_bridge_lines = 0
        read = getattr(ro, "bridge_status", None)
        st = read() if callable(read) else None
        if not isinstance(st, dict):
            return
        num = lambda v: v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0   # noqa: E731
        starts, exits = num(st.get("starts")), num(st.get("exits"))
        was_starts, was_exits = self._ro_bridge_counts
        self._ro_bridge_counts = (starts, exits)
        for kind, now_n, was_n in (("started", starts, was_starts), ("exited", exits, was_exits)):
            if now_n > was_n and self._ro_bridge_lines < READOUTS_BRIDGE_LINES:
                self._ro_bridge_lines += 1
                self.log.info("telemetry: the bridge %s (%s %d since the service started)", kind,
                              "start" if kind == "started" else "exit", now_n)

    def _ro_side_turn(self):
        """Each turn, before the gate: the game's side read again (`Readouts.game_side()`, a few
        small files), only while the game runs and the gate was shut on the last turn, and at most
        every READOUTS_SIDE_SECONDS. With no game, what was read and the cautions logged are
        dropped, so the next run of the game reads afresh and logs its cautions again. A reader
        without `game_side` (a test's stand-in) or made without the game's folder gives None:
        today's gate."""
        if self.game_running is not True:
            self._ro_side = self._ro_side_t = None
            self._ro_warned = set()
            return
        if self._ro_was_open:
            return                                     # open: what was read last stands
        now = self.mono()
        if self._ro_side_t is not None and now - self._ro_side_t < READOUTS_SIDE_SECONDS:
            return
        self._ro_side_t = now
        read = getattr(self.readouts, "game_side", None)
        self._ro_side = _side_words(read() if callable(read) else None)

    def _ro_caution_turn(self):
        """The two cautions of plan T981 5.6: one WARNING line each in the service's log per run of
        the game, when the game's side as last read (`_ro_side`) says its Trigger Actions option is on
        (`triggers` True) or that its local services accept other computers (`external` True)."""
        side = self._ro_side
        if not side:
            return
        for key, words in READOUTS_CAUTIONS:
            if side.get(key) is True and key not in self._ro_warned:
                self._ro_warned.add(key)
                self.log.warning("telemetry: caution: %s", words)

    def _ro_detail(self, gate):
        """A few fixed words on why the condition is what it is, where the service knows more than
        the reader's own reason (`status`'s `detail`, and the condition's log line); else None.
        Never a reading value, a path or a text from the game or the file."""
        if self.readouts is None:
            return self._ro_refused if self._ro_why_off == "config" else None
        if gate == "not announced" and self.game_running is True and self._ro_log_port() is not None:
            return "the log's announcement is from before this run of the game"
        if gate == "no program file":
            return "the game's program is not in Bin64 beside its log"
        if gate == "off in game":
            return "the game's side says Game Telemetry is off"
        if gate == "not announced" and isinstance(self._ro_side, dict) and self._ro_side.get("built") is False:
            return "CIG's bridge is not built"         # plan T1009 S4a: the second way in needs it
        return None

    def _ro_condition_of(self, gate, model, reader_status):
        """One word for the stream, from the gate and the model, never from the socket's own state
        (in the menu a silent stream is dropped and tried again every 30 s, which would flip it
        for ever): "off" (no reader: `why_off` says why), "idle", "not announced", "no program
        file" (the game's program is not in `Bin64` beside the log), "no bridge" (CIG's bridge cannot run), "refused" and "off in
        game" (the game's answer), "streaming" (the gate open and the last sample gave a model, stale
        included), "waiting" (the gate open, anything else)."""
        if self.readouts is None:
            return "off"
        if gate != "open":                             # the gate shut: its own word (`_ro_gate`)
            return gate
        if model is not None:
            return "streaming"
        state = reader_status.get("state") if isinstance(reader_status, dict) else None
        if state == "no bridge":                       # plan T1009 S4a: CIG's bridge cannot run
            return "no bridge"
        if state in ("refused", "off in game"):        # plan T981 A3's states: the game's answer
            return state
        return "waiting"

    def _readouts_turn(self):
        """Each turn of the loop, under its lock, after the turn's read and before a catch-up's
        early return: the gate set, a nudge when the log has just reached the game world, one
        sample, the counters and the log line. One guarded step: an exception is logged (`_error`),
        the model becomes None, and the turn goes on. Nothing here waits on the reader (`sample()`
        decodes at most one message, about 0.3 ms). Only this samples: a change from the page uses
        the model the last turn left."""
        ro = self.readouts
        if ro is None:
            return
        on, gate, model, reader_status = False, None, None, None
        port = None
        try:
            self._ro_side_turn()
            on, port, gate = self._ro_gate()
            ro.allow(on, port)
            in_game = self.reader.state.session.get("game") == "in_game"
            if in_game and not self._ro_in_game:
                # The stream is said to be silent until the character spawns [ref: T029's notes],
                # and by then the reader may be on its once-a-minute step: try now.
                ro.nudge()
            self._ro_in_game = in_game
            model = ro.sample()
            if gate == "open" and model is None:
                reader_status = ro.status()
            self._ro_caution_turn()
            self._ro_bridge_turn(ro)
        except Exception:                              # noqa: BLE001 - the turn goes on without readings
            self._error("the stream's readings")
            model = None
        if isinstance(model, dict) and model.get("stale") is True:
            self._ro_stale_turns += 1
        if model is None and self._ro_model is not None and on and self._ro_was_open:
            self._ro_lost += 1
        self._ro_was_open = on
        if model != self._ro_model:                    # readouts.version moved (or an error took the model)
            self._ro_model = model
            self._ro_version += 1
            self._dirty = True
        self._ro_note(self._ro_condition_of(gate, model, reader_status), reader_status, gate, port)

    @staticmethod
    def _ro_reason(condition, reader_status):
        """The reader's own reason for a condition, cleaned and cut, or "": only for "waiting" and
        the bridge's and the game's refusals, and never while the reader's state is still "idle". The reader takes up an
        opened gate on its own thread, so on the turn that opens it its reason is the one it gave
        while shut ("game not running"), which would be false (the review T077, F1)."""
        st = reader_status if isinstance(reader_status, dict) else {}
        if condition not in ("waiting", "refused", "off in game", "no bridge") or st.get("state") == "idle":
            return ""
        return clean_text(str(st.get("reason") or ""))[:120]

    def _ro_note(self, condition, reader_status, gate=None, port=None):
        """One INFO line in the service's log when the condition changes, with the reader's own
        reason (its fixed words and numbers) or the service's own detail (`_ro_detail`), and the
        port: at most READOUTS_LOG_LINES for one run of the game (counted afresh when the game
        appears), then one line saying no more are logged. Never a reading value, never a text the
        game sent."""
        if condition == self._ro_condition:
            return
        self._ro_condition = condition
        if self._ro_lines > READOUTS_LOG_LINES:
            return
        self._ro_lines += 1
        if self._ro_lines > READOUTS_LOG_LINES:
            self.log.info("telemetry: the condition changed %d times in this run of the game; no more changes "
                          "are logged until the game starts again", READOUTS_LOG_LINES)
            return
        detail = self._ro_detail(gate)
        if detail is None and reader_status is None and condition in ("waiting", "streaming", "refused",
                                                                       "off in game", "no bridge"):
            try:
                reader_status = self.readouts.status()
            except Exception:                          # noqa: BLE001 - the line goes without the reason
                reader_status = None
        if port is None:
            _, port = self._ro_announced()
        bits = []
        if port is not None and condition not in ("idle", "not announced"):
            bits.append("port %d" % port)
        reason = detail or self._ro_reason(condition, reader_status)
        if reason:
            bits.append(reason)
        self.log.info("telemetry: %s%s", condition, " (%s)" % "; ".join(bits) if bits else "")

    def _telemetry_status(self):
        """`status`'s `telemetry` block (dashboard/STATE.md, the `GET /api/status` row): the setting,
        why there is no reader, the gate's announcement and port, the condition, two counters, and
        the reader's own status nested under `reader` (it has a `port` of its own, None until set:
        merged flat, one would hide the other). `detail` is the service's own few fixed words on
        why (`_ro_detail`: a refused setting, an announcement from before this run of the game, no
        program file), else None. Never a reading value: of the model only whether there is one is
        looked at; the reader's status holds counters and states only."""
        announced, port = self._ro_announced()
        _, gate_port, gate = self._ro_gate()
        if port is None:
            port = gate_port                           # opened by the game's side (plan T981 5.6 b)
        reader = None
        if self.readouts is not None:
            try:
                got = self.readouts.status()
            except Exception:                          # noqa: BLE001 - status never fails on the reader
                got = None
            reader = dict(got) if isinstance(got, dict) else None
        out = {"enabled": self._ro_enabled, "why_off": self._ro_why_off, "announced": announced, "port": port,
               "condition": self._ro_condition_of(gate, self._ro_model, reader), "detail": self._ro_detail(gate),
               "stale_turns": self._ro_stale_turns, "lost": self._ro_lost, "reader": reader,
               "source": "sdk"}                        # the one reader there is (the key stays from when there were two)
        # Plan T981 stage A4: the game's side as the gate last read it (fixed words and numbers, never a
        # text), present only once it was read.
        if self._ro_side is not None:
            out["game_side"] = dict(self._ro_side)
        return out

    # ------------------------------------------------------------------ stage M2: the rig's inputs

    def _setup_rig(self, given):
        """Stage M2 (dashboard/CLAUDE.md, "The rig's inputs"): the reader of
        the stick's and the throttle's buttons (`riginput.RigReader`), made only in a live instance with
        `rig_input.enabled` true; a test hands one in (`given`), used whatever the mode and the setting
        say. Made, it reads nothing: its thread starts and stops in `_rig_turn`, only while the game
        process runs. Its backend is `HidBackend` (stage H1), or the fenced one under the tests' variable
        (`riginput.default_backend`), so no test instance can read the real devices.

        The operator mode (`operatormode.Tracker`) is made in every instance; its model goes to
        `board.build` and `board.pick` (`_rig_model`) and nowhere else. `_rig_why_off` says why there
        is no reader ("config" or "replay"); `_rig_refused` holds config.rig_input_setting's words.
        `_rig_outside` counts the presses made while another window was in front (stage H2), since
        the service started: the one thing of them `status` shows."""
        block = self.settings.get("rig_input") or {}
        self._rig_enabled = block.get("enabled") is True if isinstance(block, dict) else False
        self._rig_refused = block.get("refused") if isinstance(block, dict) and isinstance(block.get("refused"), str) else None
        self.riginput = None
        self._rig_why_off = None
        self._rig_own = given is None    # the service made its reader (the default backend, fenced under the tests)
        if given is not None:
            self.riginput = given
        elif self.mode != "live":
            self._rig_why_off = "replay"
        elif not self._rig_enabled:
            self._rig_why_off = "config"
        else:
            self.riginput = self._rec_reader()   # a press ends the loop's wait; stage R3: the recorder's sink while on
        self.operator = operatorlib.Tracker()
        self._rig_version = 0            # moves with every change of the operator mode (a board input)
        self._rig_key = None             # (seat, ship class) the last turn saw; None before the first turn
        self._rig_entries = None         # the stream's seat_entries the last turn saw
        self._rig_condition = "idle"     # the last condition word (the log line); a first idle turn logs nothing
        self._rig_lines = 0              # condition lines logged for this run of the game
        self._rig_leak_said = False      # the full leak list logged (once in the service's life)
        self._rig_outside = 0            # stage H2: presses made while another window was in front (a count)
        self._rig_outside_said = False   # ... the first of a run of the game logged

    def _rig_model(self):
        """The operator mode for board.build and board.pick: the tracker's model (a dict replaced
        whole at every change), or None when the rig's buttons are not read."""
        return self.operator.model if self.riginput is not None else None

    def _rig_at_start(self):
        """In `run()`, once the server listens: one line on whether the buttons will be read."""
        if self.riginput is None:
            if self._rig_why_off == "config" and self._rig_refused:
                self.log.warning("rig input: not read (%s)", self._rig_refused)
            else:
                self.log.info("rig input: not read (%s)", {
                    "config": "rig_input.enabled is false in %s" % config.CONFIG_NAME,
                    "replay": "a replay"}.get(self._rig_why_off, self._rig_why_off))
            return
        if self._rig_own and riginputlib.fenced():
            self.log.warning("%s is set: the rig's buttons are never read (the tests' fence)", GAME_FENCE_ENV)
        self.log.info("rig input: on; the stick's and the throttle's buttons are read only while the game runs")

    def _rig_turn(self):
        """Each turn of the loop, under its lock, after the stream's turn: the reader's thread
        started while the game runs and stopped when it is gone; the operator mode made unknown
        again (`Tracker.reset`) when the game is gone, when the stream's (seat, ship class) differs
        from the last turn's (a ship appearing or going, a model going away included), and when the
        stream's `seat_entries` rose (an ACTOR_ENTER_SEAT); then the presses since the last turn,
        in order. A reset comes before the turn's presses: a press made in the second before a seat
        change is lost with it, and one made right after a seat entry the stream reports late is
        dropped by that report [verify: how late the stream reports a seat]. One guarded step.
        Task T218: after a reset and before the presses, the seat's operator-mode lists and the
        stream's master word go to the tracker (`_rig_seat`), so a master switch is the rule's event
        and a press the seat's lists refuse changes nothing.

        **A press made outside the game** (stage H2, the user's "Show
        unknown"): each press carries the foreground window's process id as the reader's thread read
        it when it found the press; one that is not among the game's (`_rig_game_ids`, the probe's
        `game_pids` from its last look) makes the operator mode unknown (`Tracker.outside`, as a
        reset) instead of taking the table's step. No foreground window, and game ids not known (no
        look has read them, or the probe has none), count as outside (rule 1). The id is compared
        here and dropped: only a count reaches `status` (`outside`), and the log says the first of a
        run of the game, without an id.

        **The game opens its devices first** (stage H1): the thread starts
        only once the log session being read began after the game process appeared (the stream's
        rule, `_ro_announced`: `follower.sessions` past `_ro_base`; with no base, a service started
        with the game running, the log read from the top counts) and that session has logged its
        joystick list (`state.preflight["ok"]` not None); `_rig_condition_of` says so, and the
        gate is part of `want`, checked every turn."""
        rd = self._rec_follow_reader()                 # stage R3: made again when the recorder's switch changed
        if rd is None:
            return
        try:
            want = (self.game_running is True and not self._closing
                    and self._rig_condition_of() != "waiting for the game's joystick list")
            if want and not rd.running():
                rd.start()
            elif not want and rd.running():
                rd.stop()                              # never blocks; the thread ends within a poll
            presses = rd.take(with_seq=True) if self._rec_sinked else rd.take()   # R3: with its btn line's seq
            m = self._ro_model if isinstance(self._ro_model, dict) else None
            ship = m.get("ship") if m is not None and isinstance(m.get("ship"), dict) else {}
            key = (m.get("seat") if m is not None else None, ship.get("class"))
            entries = m.get("seat_entries") if m is not None else None
            self._rec_pre_reset(want, key, entries)    # stage R3: why it would reset, for the reset line
            reset = not want
            if self._rig_key is not None and key != self._rig_key:
                reset = True
            self._rig_key = key
            if isinstance(entries, int) and not isinstance(entries, bool):
                if self._rig_entries is not None and entries > self._rig_entries:
                    reset = True
                self._rig_entries = entries
            changed = self.operator.reset() if reset else False
            self._rec_reset(reset)                     # stage R3
            # Stage B2 (plan T1009, R-B4): the game's own operator word, when the stream sends one, is the
            # cell's, the joystick list logged or not; None (nothing sent, no seat) hands the
            # cell back to the rule, which runs underneath all along.
            said = ship.get("operator")
            changed = self.operator.stream(said.get("word") if isinstance(said, dict) else None) or changed
            if want:
                # task T218: the seat's lists and the master word, before the turn's presses
                self.operator.seat, word = self._rig_seat(m, ship)
                was = self.operator.state              # stage R3: the master line
                changed = self.operator.master(word) or changed
                self._rec_master(was)
                game = self._rig_game_ids()
                for device, button, pid, *seq in presses:
                    was = self.operator.state          # stage R3: the rule line's operator before
                    if pid is not None and pid in game:
                        changed = self.operator.press(device, button) or changed
                    else:
                        changed = self.operator.outside() or changed
                        self._rig_outside += 1
                        self._rig_outside_note()
                    self._rec_rule(seq, pid is not None and pid in game, was)
            if changed:
                self._rig_version += 1
                self._dirty = True
            self._rig_note(self._rig_condition_of())
        except Exception:                              # noqa: BLE001 - the turn goes on without the rig
            self._error("the rig's inputs")

    def _rig_seat(self, m, ship):
        """Task T218 (T216's DIAGNOSIS §4.3): (the seat's operator-mode lists, the master word) for the
        operator rule this turn. The lists are the ship class's pilot seat record (reference ships.json,
        `RefData.operator_modes`) only while the stream's seat is the pilot's: another seat (a turret, a
        co-pilot's) has lists of its own that the table does not carry. Without that record (another
        seat, no seat reported, a class the table lacks or has none for) the rule gets every distinct
        record of the table (`RefData.operator_records`) and shows a word only when they all give it
        (fix round T252, review T235 item 3: the user's rule that unknown shows "?"); None only with no
        table. The master word is the stream model's ("SCM", "NAV" or None, which the tracker ignores:
        a master going to None and back is no switch), None in a class the ships table calls a ground
        vehicle, which has no master mode (as `views._mode` drops it)."""
        cls = ship.get("class") if isinstance(ship.get("class"), str) else None
        ref = getattr(getattr(self.reader, "state", None), "ref", None) or refdata.shared()
        seat = ref.operator_modes(cls) if cls and m is not None and m.get("seat") == "pilot" else None
        if seat is None:
            seat = ref.operator_records() or None
        word = ship.get("master") if ship.get("master") in ("SCM", "NAV") else None
        if word is not None and cls and (ref.ship(cls) or {}).get("kind") == "ground vehicle":
            word = None
        return seat, word

    def _rig_game_ids(self):
        """The game's process ids from the probe's last look (`ProcessProbe.game_pids`), as a frozenset
        of ints; empty when no look has read them or the probe has none (a press then counts as
        outside the game)."""
        ids = getattr(self.probe, "game_pids", None)
        if not isinstance(ids, (tuple, list, set, frozenset)):
            return frozenset()
        return frozenset(i for i in ids if isinstance(i, int) and not isinstance(i, bool) and i > 0)

    def _rig_outside_note(self):
        """The first press made outside the game in a run of the game: one INFO line, no id (the
        count is in `status`)."""
        if self._rig_outside_said:
            return
        self._rig_outside_said = True
        self.log.info("rig input: a press was made while another window was in front: the operator mode is "
                      "unknown until a press made with the game in front (logged once a run of the game; "
                      "status counts them)")

    def _rig_condition_of(self):
        """One word: "off" (no reader: `why_off` says why), "idle" (the game is not running),
        "waiting for the game's joystick list" (the game runs, and the log session that began after it
        appeared has not logged its `Connected joystick` lines yet: the gate), "starting"
        (the thread has not looked for the devices yet), "devices not found" (it looked and found
        neither), "reading" (it reads one or both: `found` says which)."""
        rd = self.riginput
        if rd is None:
            return "off"
        if self.game_running is not True:
            return "idle"
        base = self._ro_base
        preflight = self.reader.state.preflight
        if ((base is not None and self.reader.follower.sessions <= base)
                or not isinstance(preflight, dict) or preflight.get("ok") is None):
            return "waiting for the game's joystick list"
        st = rd.status()
        if not st.get("looked"):
            return "starting"
        return "reading" if any((st.get("found") or {}).values()) else "devices not found"

    def _rig_found_words(self):
        st = self.riginput.status() if self.riginput is not None else {}
        found = st.get("found") or {}
        return "MTQ %s, AB6 %s" % ("found" if found.get(riginputlib.MTQ) else "not found",
                                   "found" if found.get(riginputlib.AB6) else "not found")

    def _rig_note(self, condition):
        """One INFO line when the condition or the devices found change: at most RIG_LOG_LINES for one
        run of the game (counted afresh when the game appears), then one line saying no more are
        logged. Never a button state. "starting" is not logged (it lasts one poll). A full leak list
        (`_rig_detail`'s words) is logged once, as a WARNING, for the service's life."""
        if not self._rig_leak_said and self._rig_detail() == RIG_LEAK_WORDS:
            self._rig_leak_said = True
            self.log.warning("rig input: %s", RIG_LEAK_WORDS)
        if condition == "starting":
            return
        if condition == "reading" or condition == "devices not found":
            word = "%s (%s)" % (condition, self._rig_found_words())
        else:
            word = condition
        if word == self._rig_condition:
            return
        if condition != "idle" and self._rig_condition == "idle":
            self._rig_lines = 0                        # a new run of the game
            self._rig_outside_said = False             # stage H2: its first press outside is logged again
        self._rig_condition = word
        if self._rig_lines > RIG_LOG_LINES:
            return
        self._rig_lines += 1
        if self._rig_lines > RIG_LOG_LINES:
            self.log.info("rig input: the condition changed %d times in this run of the game; no more changes "
                          "are logged until the game starts again", RIG_LOG_LINES)
            return
        self.log.info("rig input: %s", word)

    def _rig_detail(self):
        """A few fixed words on why, for `status`: a refused setting, the tests' fence, a full leak
        list (review T188 finding 3: reads whose cancel never completed fill `riginput._LEAKED`,
        module-wide, and the backend then opens nothing until the service restarts); else None."""
        if self.riginput is None:
            return self._rig_refused if self._rig_why_off == "config" else None
        if self.riginput.status().get("fenced") is True:
            return "the tests' fence: no device is read"
        if len(riginputlib._LEAKED) >= riginputlib.MAX_LEAKED:
            return RIG_LEAK_WORDS
        return None

    def _rig_status(self):
        """`status`'s `rig_input` block (dashboard/STATE.md, the `GET /api/status` row): the setting,
        why there is no reader, whether its thread runs, which devices it found (yes or no each), the
        condition, fixed words on why, and (stage H2) how many presses were made while another window
        was in front since the service started. Never a button state, never the operator mode, never
        a process id."""
        st = self.riginput.status() if self.riginput is not None else {}
        found = st.get("found") or {}
        out = {"enabled": self._rig_enabled, "why_off": self._rig_why_off,
               "running": bool(st.get("running")),
               "found": {riginputlib.MTQ: bool(found.get(riginputlib.MTQ)),
                         riginputlib.AB6: bool(found.get(riginputlib.AB6))},
               "condition": self._rig_condition_of(), "detail": self._rig_detail(),
               "outside": self._rig_outside}
        if "record" in st:                             # stage R3: with the recorder's sink, what each device records
            out["record"] = st["record"]
        return out

    def _stop_rig(self):
        """At the stop, right after `_closing` is set: the reader's thread asked to end. Never blocks."""
        if self.riginput is None:
            return
        try:
            self.riginput.stop()
        except Exception:                              # noqa: BLE001 - the stop goes on
            self._error("stopping the rig's reader")

    def _join_rig(self):
        """After the last save: the reader's thread waited for, at most RIG_JOIN_SECONDS (it ends within
        one poll). Not under the service's lock."""
        if self.riginput is None:
            return
        try:
            ended = self.riginput.join(RIG_JOIN_SECONDS)
        except Exception:                              # noqa: BLE001 - the stop goes on
            self._error("waiting for the rig's reader")
            return
        if not ended:
            self.log.warning("rig input: the reader had not ended %.0f s after the stop; stopping without waiting",
                             RIG_JOIN_SECONDS)

    # ------------------------------------------------------------------ the session recorder (stage R3)

    def _setup_record(self):
        """Stage R3 (T220's DESIGN.md §4.1, §4.2, §4.5 to §4.8, §6; dashboard/CLAUDE.md, "The session
        recorder in the service"): the switch, `record.enabled`, as `config.record_setting` judged it at
        the start, then as the live look reads it (`_rec_take_switch`). Off (the code's default, a
        refused block, a replay, or switched off): no `Recorder` is made or called, the rig reader gets no
        sink and no `classify`, nothing is written and no `data/record` folder is made. On: one recording
        per run of the game, opened when the game process appears (or at the start, or when switched on,
        with the game running) and closed RECORD_TAIL_SECONDS after it is gone, at the next appearance
        (which opens the next one), when switched off, at the stop. Everything this block does under the
        main lock is a `Recorder.emit`, `open` or `close`: each only enqueues (the writer thread does the
        disk); the stop joins the writer outside the lock for at most RECORD_JOIN_SECONDS."""
        block = self.settings.get("record") if isinstance(self.settings.get("record"), dict) else {}
        refused = block.get("refused") if isinstance(block.get("refused"), str) else None
        self.recorder = None             # made at the first time the switch is on, never before
        self._rec_on = False             # the switch in force
        self._rec_why_off = None         # fixed words while off
        if self.mode != "live":
            self._rec_why_off = "a replay"
        elif refused:
            self._rec_why_off = refused
            self.log.warning("recorder: off (%s)", refused)
        elif block.get("enabled") is True:
            self._rec_on = True
        else:
            self._rec_why_off = REC_OFF_WORDS
        self._rec_asked = False          # a recording asked for (an open queued, no close since)
        self._rec_tail = None            # when the open recording closes, the game gone (self.mono())
        self._rec_tel = None             # the readings dict last emitted (identity: one line a new snapshot)
        self._rec_clients = None         # the page streams last emitted
        self._rec_session = None         # the log session last emitted (its first line's time)
        self._rec_log_base = None        # follower.sessions when the game process last appeared (T278, fault A)
        self._rec_conds = {}             # "rig" / "stream" -> the condition word last emitted
        self._rec_actions = False        # the actions list's start-up time emitted (once a service)
        self._rec_keys_lock = threading.Lock()
        self._rec_keys = [0, 0, 0]       # terminal input since the last keys line: characters, non-ASCII, astral
        self._rec_keys_due = None        # when the keys line is due (self.mono())
        self._rec_game = frozenset()     # the game's process ids (the reader's thread reads it: classify)
        self._rec_dash = None            # the process id of the window the service opened, or None
        self._rec_sinked = False         # the service's own reader was made with the recorder's sink
        self._rec_pre = None             # (why, the tracker's state) before this turn's reset
        self._rec_events = 0             # marks that failed (on_event from another thread): status.record.errors
        self._rec_refused = 0            # ... and the words and texts a mark carried that were not kept: refused
        self._rec_started = False        # the first turn with the switch on has run (the start's own open)
        # The foreground look for the start's mark: the rig backend's read-only look (fenced under the tests).
        self._rec_look = lambda: riginputlib.default_backend().foreground()

    def _rec_reader(self):
        """The service's own rig reader (`_setup_rig`, and again when the switch changes): with the
        recorder's sink, `classify` and the service's log for `say` while the switch is on (riginput has
        no logger; the service's does not propagate), without any of them while it is off."""
        kw = dict(sink=self._rec_sink, classify=self._rec_classify, say=self.log.warning) if self._rec_on else {}
        self._rec_sinked = self._rec_on
        return riginputlib.RigReader(on_press=self._wake.set, **kw)

    def _rec_follow_reader(self):
        """At the top of `_rig_turn`: the service's own reader made again when its sink differs from the
        switch (stopped first: its thread ends within a poll; the new one starts in this turn when the
        game runs, with a settle window of its own). A reader a test handed in is left as it is.
        Returns the reader in force."""
        rd = self.riginput
        if rd is None or not self._rig_own or self._rec_sinked == self._rec_on:
            return rd
        try:
            rd.stop()
        except Exception:                              # noqa: BLE001 - the stop goes on
            self._error("stopping the rig's reader")
        self.riginput = self._rec_reader()
        return self.riginput

    def _rec_sink(self, kind, mono_ns, fields):
        """The rig reader's sink (its thread): one line into the open recording, or nothing."""
        rec = self.recorder
        if rec is not None and self._rec_asked:
            rec.emit(kind, mono_ns, fields)

    def _rec_classify(self, pid):
        """The foreground word for a process id (the reader's thread, once a poll with an edge; never
        blocks: two references read). "none" for no foreground window, "game" for one of the probe's
        `game_pids` (as the last turn read them), "dash" for the window this service opened (GameWindow's
        own record of it [verify: a browser that hands its window to another process shows as "other"]),
        "other" for anything else when the game's ids are known, "unknown" when they are not. No id
        leaves it."""
        if pid is None:
            return "none"
        if not isinstance(pid, int) or isinstance(pid, bool):
            return "unknown"
        if pid == self._rec_dash:
            return "dash"
        game = self._rec_game
        if not game:
            return "unknown"
        return "game" if pid in game else "other"

    def _rec_emit(self, kind, fields):
        """One line of the service's own (under the main lock or from a server thread): an enqueue."""
        rec = self.recorder
        if rec is not None and self._rec_asked:
            rec.emit(kind, time.monotonic_ns(), fields)

    def _rec_mark(self, what, fields=None):
        """One `svc` line: `what` a fixed word, `fields` fixed words and numbers."""
        if self._rec_asked:
            self._rec_emit("svc", dict(fields or {}, what=what))

    def _rec_event(self, what, fields=None):
        """`on_event` for GameWindow, LauncherWatch and Terminal (their own threads): one `svc` line
        with the word, and of the fields only null, bools, numbers and the texts of REC_EVENT_WORDS (any
        other text, a window title say, is dropped and counted in `status.record.refused`, as the writer
        counts what its own rules refuse: a filter working, not a fault). A mark that fails is counted in
        `status.record.errors`. Never raises."""
        try:
            if not self._rec_asked:
                return
            if not isinstance(what, str):
                self._rec_refused += 1
                return
            kept = {}
            for k, v in (fields or {}).items():
                if not isinstance(k, str) or k == "what":
                    continue
                if v is None or isinstance(v, (bool, int, float)) or (isinstance(v, str) and v in REC_EVENT_WORDS):
                    kept[k] = v                        # a text only when it is one of the marks' own words
                else:
                    self._rec_refused += 1             # a window title, a path, ...: never written
            self._rec_emit("svc", dict(kept, what=what))
        except Exception:                              # noqa: BLE001 - a mark never reaches its caller
            self._rec_events += 1

    def _rec_open(self, why):
        """Queue a new recording (the one open is closed first by the writer)."""
        if not self._rec_on:
            return
        if self.recorder is None:
            self.recorder = recorderlib.Recorder(self.paths.data, self.log)
        head = {"rig": "on" if self.riginput is not None and self._rec_sinked else "off",   # the reader records here
                "tel": "on" if self.readouts is not None else "off",
                "keep": recorderlib.KEEP,                # T539: the readings kept as values, `o.` names
                "tz": recorderlib.utc_offset(int(time.time() * 1000))}
        self.recorder.open(why, head)
        self._rec_asked = True
        self._rec_tail = None
        self._rec_tel = None
        self._rec_clients = None
        self._rec_session = None
        self._rec_conds = {}
        with self._rec_keys_lock:
            self._rec_keys = [0, 0, 0]
        self._rec_keys_due = None
        self._rec_page()                               # the page's projection as it stands (a keyframe)

    def _rec_close(self, why):
        if self.recorder is not None and self._rec_asked:
            self._rec_flush_keys()
            self.recorder.close(why)
        self._rec_asked = False
        self._rec_tail = None

    def _rec_game_appeared(self):
        """At the top of `_game_appeared`: the recording of this run of the game (the one in its tail
        closed first, "game appeared"). A service started with the game running opens its first one in
        `_rec_turn` ("service started"): `start_reading` sets `game_running` without this hook.

        T278 (fault A [seen, the recordings of 2026-12-04]): here, before this turn's read, the log
        still holds the last run's session (the game has not emptied it yet), so only a session the
        follower starts from now on is this run's `log` line (`_rec_turn`), as `_ro_base` does for the
        stream; taken whether or not the switch is on, for a switch-on later in this run."""
        self._rec_log_base = self.reader.follower.sessions
        if not self._rec_on:
            return
        if self._rec_asked:
            self._rec_close("game appeared")
        self._rec_open("game appeared")
        self._rec_mark("game appeared")

    def _rec_fg_now(self):
        try:
            return self._rec_classify(self._rec_look())
        except Exception:                              # noqa: BLE001 - the look failed: a word for it
            return "unknown"

    def _rec_game_gone(self):
        """In `_game_gone`: the mark, and the tail's end set."""
        if self._rec_asked:
            self._rec_mark("game gone")
            self._rec_tail = self.mono() + recorderlib.RECORD_TAIL_SECONDS

    def _rec_take_switch(self, value):
        """From the live look (`_look_at_theme`), with the judged file's object (None for a missing file,
        which changes nothing, as for the terminal): off closes the open recording at once
        ("switched off"); on opens one at once when the game runs. Only in a live instance."""
        if self.mode != "live" or value is None:
            return
        block = config.record_setting("object", value)
        on = block.get("enabled") is True
        refused = block.get("refused")
        why = refused if refused else (None if on else REC_OFF_WORDS)
        if on == self._rec_on:
            self._rec_why_off = None if on else why
            return
        if on:
            self._rec_on, self._rec_why_off = True, None
            self.log.info("recorder: on (was off)")
            self._rec_follow_reader()                  # the service's own reader made again, with the sink
            if self.game_running is True:
                self._rec_open("switched on")
        else:
            self._rec_close("switched off")
            self._rec_on, self._rec_why_off = False, why
            self._rec_follow_reader()                  # ... and without it: no sink, no classify
            self.log.info("recorder: off (was on)%s", " (%s)" % refused if refused else "")

    # -- T619 stage F3: the frame capture ----------------------------------------------------------

    def _setup_frames(self, source):
        """T619 stage F3 (dashboard/CLAUDE.md, "The frame capture"): the switch, `frames.enabled`, as
        `config.frames_setting` judged it at the start, then as the live look reads it
        (`_fr_take_switch`). Off (the code's default, a refused block, a replay, or switched off): no
        thread, no `FrameCapture`, nothing read or written under data/frames/. On, in a live instance:
        one run per run of the game, asked for when the game process appears (or at the start, or when
        switched on, with the game running) by the game's process id from the probe's look, ended when it
        is gone, when switched off and at the stop, and then read: one readings line per place. Every
        start, stop and reading runs on one worker thread, in the order asked (`_fr_work`); the loop only
        queues jobs and stamps the place (`_fr_turn`). `source`: the frame source's factory (the tests');
        None is PresentMon's SDK (`framecap.PmApiSource`), or `FencedFrameSource` under the tests' fence."""
        block = self.settings.get("frames") if isinstance(self.settings.get("frames"), dict) else {}
        refused = block.get("refused") if isinstance(block.get("refused"), str) else None
        self.framecap = None             # the current or last run's FrameCapture: one per run (its row maker is per run)
        self._fr_source = source
        self._fr_on = False              # the switch in force
        self._fr_why_off = None          # fixed words while off
        if self.mode != "live":
            self._fr_why_off = "a replay"
        elif refused:
            self._fr_why_off = refused
            self.log.warning("frame capture: off (%s)", refused)
        elif block.get("enabled") is True:
            self._fr_on = True
        else:
            self._fr_why_off = FRAMES_OFF_WORDS
        self._fr_lock = threading.Lock()   # the place in force and the capture's place calls: one order for both threads
        self._fr_place = (None, None, None)   # (code, name, seat) last stamped
        self._fr_jobs = None             # the worker's queue and thread, made at the first job
        self._fr_thread = None
        self._fr_cancel = threading.Event()   # a stop was asked: a start still waiting for Game.log gives up
        self._fr_asked = False           # a run asked for in this run of the game (a start queued, no stop since)
        self._fr_caught_up = False       # the reading of runs left unread queued (once a service)
        self._fr_run = None              # the run file the worker started, until it is read (the worker's)
        self._fr_phase = None            # "starting" while the worker waits for Game.log's display line
        self._fr_no_pid = False          # the line on a game with no known process id said (this run of the game)
        self._fr_log_base = None         # follower.sessions when the game process last appeared (None: a service
                                         # started with the game running, whose log read from the top is this run's)
        self._fr_last_block = None       # the message's block last sent
        self._fr_head = None             # T658 stage S2: (the FrameCapture, its run head), for the stats sampler

    def _fr_folder(self):
        return self.paths.data / frameslib.FOLDER

    def _fr_factory(self):
        if self._fr_source is not None:
            return self._fr_source
        if os.environ.get(GAME_FENCE_ENV):
            return FencedFrameSource
        return framecaplib.PmApiSource

    def _fr_put(self, job):
        """Queue a job for the worker, made at the first job (never while the switch has been off)."""
        if self._fr_jobs is None:
            self._fr_jobs = queue.Queue()
            self._fr_thread = threading.Thread(target=self._fr_work, name="scdash-frames-jobs", daemon=True)
            self._fr_thread.start()
        self._fr_jobs.put(job)

    def _fr_catch_up_once(self):
        if not self._fr_caught_up and self._fr_on and self.mode == "live":
            self._fr_caught_up = True
            self._fr_put(("catchup",))

    def _fr_game_appeared(self):
        """In `_game_appeared`, after `game_running` moves and before this turn's read (T624): the follower's
        session count, so that only a session it starts from now on is this run's log (the log still holds
        the last run's lines until the game empties it in place), as `_ro_base` and `_rec_log_base` do;
        taken whether or not the switch is on, for a switch-on later in this run. Then this run's capture
        is asked for."""
        self._fr_log_base = self.reader.follower.sessions
        self._fr_ask_start()

    def _fr_ask_start(self):
        """Under the main lock: a run asked for when the switch is on in a live instance and the game runs,
        once per run of the game, for the lowest of the game's process ids in the probe's last look."""
        if not self._fr_on or self.mode != "live" or self._fr_asked or self.game_running is not True:
            return
        ids = self._rig_game_ids()
        if not ids:
            if not self._fr_no_pid:
                self._fr_no_pid = True
                self.log.warning("frame capture: the game's process id is not known; nothing is captured yet")
            return
        self._fr_no_pid = False
        self._fr_asked = True
        self._fr_catch_up_once()
        self._fr_put(("start", min(ids), self._fr_log_base))

    def _fr_ask_stop(self, why):
        """The run of this game ended with `why`, then read (both on the worker). Nothing when none was
        asked for."""
        self._fr_no_pid = False
        if not self._fr_asked:
            return
        self._fr_asked = False
        self._fr_cancel.set()
        self._fr_put(("stop", why))

    def _fr_take_switch(self, value):
        """From the live look (`_look_at_theme`), with the judged file's object (None for a missing file,
        which changes nothing, as for the recorder): off ends the run at once ("switched off") and reads
        it; on starts one at once when the game runs. Only in a live instance."""
        if self.mode != "live" or value is None:
            return
        block = config.frames_setting("object", value)
        on = block.get("enabled") is True
        refused = block.get("refused")
        why = refused if refused else (None if on else FRAMES_OFF_WORDS)
        if on == self._fr_on:
            self._fr_why_off = None if on else why
            return
        if on:
            self._fr_on, self._fr_why_off = True, None
            self.log.info("frame capture: on (was off)")
            self._fr_catch_up_once()
            self._fr_ask_start()
        else:
            self._fr_ask_stop("switched off")
            self._fr_on, self._fr_why_off = False, why
            self.log.info("frame capture: off (was on)%s", " (%s)" % refused if refused else "")
        self._dirty = True

    def _fr_turn(self, busy):
        """Each turn, under the main lock, no I/O: the run asked for when due (the service's start with the
        game running, a process id known late), the place stamped when it changed (not while catching up
        on a large log: its places are history), and the message marked when the pop-up's words moved."""
        if self.mode != "live":
            return
        if self._fr_on:
            self._fr_ask_start()
            if not busy:
                place = self._fr_where()
                if place != self._fr_place:
                    with self._fr_lock:
                        self._fr_place = place
                        cap = self.framecap
                        if cap is not None:
                            cap.place(*place)
        block = self._fr_block()
        if block != self._fr_last_block:
            self._fr_last_block = block
            self._dirty = True

    def _fr_where(self):
        """(code, name, seat) for a `place` line. The code: the state's location while it is not left
        (else null: in transit, or no place yet), named as the state names a place. The seat: true in a
        vehicle's seat and false on foot by the stream's seat word (in the game world), else false when the
        log recorded leaving the seat of the ship boarded, else null. The log never records sitting down,
        so being aboard is not taken as seated."""
        st = self.reader.state
        loc = st.location
        code = loc.get("code") if isinstance(loc, dict) and loc.get("left") is None else None
        code = code if isinstance(code, str) and code else None
        name = None
        if code:
            try:
                name = st.place_word(code)
            except Exception:                          # noqa: BLE001 - a name is a nicety: the code stands
                name = None
        return code, name, self._fr_seat()

    def _fr_seat(self):
        st = self.reader.state
        if st.session.get("game") != "in_game":
            return None
        model = getattr(self, "_ro_model", None)
        seat = model.get("seat") if isinstance(model, dict) else None
        if seat in ("pilot", "seat"):
            return True
        if seat == "foot":
            return False
        sh = st.ship
        if isinstance(sh, dict) and sh.get("seated") is False:
            return False
        return None

    def _fr_state(self):
        """(state, words, capture status) for the pop-up and `status`: "off", "starting", "capturing",
        "unavailable", "failed" or "waiting" (see dashboard/STATE.md, `service.frames`)."""
        if not self._fr_on:
            return "off", None, None
        cap = self.framecap
        st = cap.status() if cap is not None else None
        state = st["state"] if st else "idle"
        if self._fr_phase == "finishing":                # T626: the last run, still being written, holds this start
            return "starting", "Starting: the last run is still being written", st
        if state == "capturing":
            return "capturing", "Capturing since %s" % self._fr_clock(st["since"]), st
        if self._fr_phase == "starting":
            return "starting", "Starting: waiting for the game's display line in Game.log", st
        if self.game_running is True and self._fr_no_pid:
            return "failed", "The game's process id is not known: nothing is captured yet", st
        if state == "unavailable":
            return "unavailable", self._fr_cut(st["words"] or "The frame source is unavailable"), st
        if state == "failed":
            return "failed", self._fr_cut(fr_failure_words(st["words"])), st
        return "waiting", "Waiting for the game", st

    @staticmethod
    def _fr_cut(text):
        text = " ".join(str(text).split())
        return text if len(text) <= FRAMES_WORDS_MAX else text[:FRAMES_WORDS_MAX - 3] + "..."

    @staticmethod
    def _fr_clock(t):
        """A run's start in words: "7:30 PM" today, "Dec 11, 7:30 PM" another day (the machine's zone)."""
        if not isinstance(t, (int, float)) or isinstance(t, bool):
            return "?"
        same = time.localtime(t)[:3] == time.localtime()[:3]
        return clock(t, seconds=False) if same else day_clock(t)

    def _fr_block(self):
        """`service.frames` in the message: the switch in force and the pop-up's words (they change only
        with the state, never with the rows)."""
        state, words, _ = self._fr_state()
        return {"on": bool(self._fr_on), "state": state, "text": words}

    def _fr_status(self):
        """`status.frames`: the switch, why it is off, the state and its words, the run file's name and its
        rows so far."""
        state, words, st = self._fr_state()
        return {"enabled": bool(self._fr_on), "why_off": self._fr_why_off, "state": state, "text": words,
                "since": iso(st["since"]) if st and st.get("since") else None,
                "run": st["run"] if st else None, "rows": st["rows"] if st else 0}

    def _fr_stop(self):
        """At the service's stop (outside the lock, no wait): the run ended ("service stop") and read, and
        the worker asked to end."""
        if self._fr_jobs is None:
            return
        self._fr_ask_stop("service stop")
        self._fr_jobs.put(("end",))

    def _fr_join(self):
        if self._fr_thread is None:
            return
        self._fr_thread.join(FRAMES_JOIN_SECONDS)
        if self._fr_thread.is_alive():
            self.log.warning("frame capture: the reading at the stop did not finish in %.0f s; a run left "
                             "unread is read at the next start", FRAMES_JOIN_SECONDS)

    # The worker thread: every disk read and write of the capture's machinery, one job at a time.

    def _fr_work(self):
        while True:
            job = self._fr_jobs.get()
            if job[0] == "end":
                return
            try:
                if job[0] == "catchup":
                    self._fr_catch_up()
                elif job[0] == "start":
                    self._fr_start(job[1], job[2])
                elif job[0] == "stop":
                    self._fr_end(job[1])
            except Exception:                          # noqa: BLE001 - the worker carries on with the next job
                self._error("the frame capture's %s" % job[0])
            finally:
                self._fr_phase = None
                self._wake.set()                       # the loop's next turn sends the new words

    def _fr_start(self, pid, base=None):
        """The worker: wait for Game.log's display line (a game just started has not written it yet, and
        without the refresh rate every frame neither GPU-bound nor waiting reads as unknown), at most
        FRAMES_HEAD_WAIT_SECONDS and never past a stop; then a FrameCapture for this run, its row maker
        `frames.second_row` with the refresh interval when the log gave a rate, its head the graphics
        settings and the rules, and the place in force stamped first.

        T624: the picture (the display line, the renderer, the scale) is read only from the log the service
        has seen begin for this run. `base` is the follower's session count when the game process appeared
        (`_fr_game_appeared`): until a session starts past it, the file still holds the last run's lines (the
        game empties it in place at its launch, and the follower compares its first line at every poll, SV-6),
        and the picture is left null; a run that starts so after the wait has no refresh rate. With no base
        (a service started with the game running) the log read from the top counts, as for the stream's gate
        (`_ro_announced`). The count is an int the loop's thread alone changes, read here without the lock.

        T626 (review T625, finding 3): when the last run is still being written (its stop timed out, a write
        stuck on the disk), this start waits for it to end, polling every FRAMES_HEAD_POLL_SECONDS and never
        past a stop, the pop-up saying so (`_fr_phase` "finishing"); then the last run is read (`_fr_end`
        left it unread) and this run of the game starts as any other. Before, the start returned: the run
        stayed asked for (`_fr_asked`), so this run of the game was never captured, and the pop-up showed
        the last run's "Capturing since"."""
        cur = self.framecap
        if cur is not None and cur.status()["state"] == "capturing":
            last = cur.status()["run"]
            self._fr_phase = "finishing"
            self.log.warning("frame capture: %s is still being written; this run starts once it has ended", last)
            while cur.status()["state"] == "capturing":
                if self._fr_cancel.wait(FRAMES_HEAD_POLL_SECONDS):
                    return                             # a stop: this run of the game is over; read at the next start
            if last:
                self._fr_read([last])
        self._fr_phase = "starting"
        live = self.log_path.parent if self.log_path is not None else None
        waited = 0.0
        while True:
            if self._fr_cancel.is_set():
                return
            began = base is None or self.reader.follower.sessions > base
            head = (frameslib.graphics_settings(live) if live is not None
                    else {"settings": None, "picture": None})
            if not began:                              # the last run's lines: no picture from them
                head = dict(head, picture={"renderer": None, "mode": None, "hz": None, "scale": None})
            picture = head.get("picture") if isinstance(head.get("picture"), dict) else {}
            if picture.get("mode") is not None:
                break
            if waited >= FRAMES_HEAD_WAIT_SECONDS:
                if began:
                    self.log.warning("frame capture: Game.log had no display line after %.0f s; the run starts "
                                     "without the refresh rate", FRAMES_HEAD_WAIT_SECONDS)
                else:
                    self.log.warning("frame capture: this run's Game.log had not begun after %.0f s; the run "
                                     "starts without the refresh rate", FRAMES_HEAD_WAIT_SECONDS)
                break
            self._fr_cancel.wait(FRAMES_HEAD_POLL_SECONDS)
            waited += FRAMES_HEAD_POLL_SECONDS
        hz = picture.get("hz")
        if isinstance(hz, (int, float)) and not isinstance(hz, bool) and math.isfinite(hz) and hz > 0:
            make_row = functools.partial(frameslib.second_row, refresh_ms=1000.0 / hz)
        else:
            make_row = frameslib.second_row
        cap = framecaplib.FrameCapture(self._fr_folder(), self.log, make_row, self._fr_factory())
        self._fr_head = (cap, head)                    # T658 stage S2: one reference, read by the loop's turn
        self.framecap = cap
        if cap.start(pid, dict(head, rules=dict(frameslib.RULES))):
            self._fr_run = cap.status()["run"]
            with self._fr_lock:
                cap.place(*self._fr_place)

    def _fr_end(self, why):
        """The worker: the run ended with `why` (within 2 s, `FrameCapture.stop`), then read."""
        self._fr_cancel.clear()
        cap = self.framecap
        if cap is not None:
            cap.stop(why)
            if cap.status()["state"] == "capturing":
                self.log.warning("frame capture: %s is still being written; it is read at the next start", self._fr_run)
                self._fr_run = None
                return
        name, self._fr_run = self._fr_run, None
        if name:
            self._fr_read([name])

    def _fr_catch_up(self):
        """The worker, first of all: every run file with no line in the readings file and not in the list
        of runs read (a run cut by a power loss, or a service stopped before its reading), read now. No run
        file is being written then: the worker starts runs only after this job."""
        folder = self._fr_folder()
        if not folder.exists():
            return
        if self._linked(folder, include_self=True) or not folder.is_dir():
            self.log.warning("frame capture: data/%s is a link or not a folder; nothing is read", frameslib.FOLDER)
            return
        try:
            done = self._fr_done(folder)
            names = sorted(os.listdir(folder))
        except OSError as e:
            self.log.warning("frame capture: the runs left unread could not be looked for (%s)", e.__class__.__name__)
            return
        todo = []
        for name in names:
            if not framecaplib.is_run_name(name) or name in done:
                continue
            try:
                st = os.lstat(folder / name)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and not getattr(st, "st_file_attributes", 0) & 0x400:   # no reparse point
                todo.append(name)
        if todo:
            self.log.info("frame capture: %d run file(s) with no reading, read now", len(todo))
            self._fr_read(todo)

    def _fr_done(self, folder):
        """The run files already read: each `run` of the readings file and each name of the list. Raises
        OSError when either cannot be read (then nothing is read again, never twice)."""
        done = {r["run"] for r in frameslib.read_readings(folder / frameslib.READINGS) if isinstance(r.get("run"), str)}
        try:
            text = (folder / FRAMES_READ_LIST).read_bytes().decode("utf-8", "replace")
        except FileNotFoundError:
            text = ""
        done.update(x.strip() for x in text.splitlines() if x.strip())
        return done

    def _fr_read(self, names):
        """The worker: the readings of the run files `names` (`frames.places`), appended to the readings
        file in one rename (a cut last line ended first), then the names added to the list of runs read.
        A run that cannot be read is logged in one line and left as it is (tried again at the next start)."""
        folder = self._fr_folder()
        read, lines = [], []
        for name in names:
            try:
                got = frameslib.places(frameslib.read_run(folder / name), run=name)
            except Exception as e:                     # noqa: BLE001 - one line, and the file left as it is
                self.log.warning("frame capture: %s could not be read (%s: %s); the run file is left as it is",
                                 name, e.__class__.__name__, self._fr_cut(e))
                continue
            read.append(name)
            lines.extend(got)
        if not read:
            return
        try:
            if lines:
                path = folder / frameslib.READINGS
                try:
                    old = path.read_bytes()
                except FileNotFoundError:
                    old = b""
                if old and not old.endswith(b"\n"):
                    old += b"\n"
                new = "".join(json_text(x, separators=(",", ":")) + "\n" for x in lines).encode("utf-8")
                atomic_write(path, old + new)
            listed = []
            try:
                text = (folder / FRAMES_READ_LIST).read_bytes().decode("utf-8", "replace")
                listed = [x.strip() for x in text.splitlines() if x.strip() and (folder / x.strip()).exists()]
            except FileNotFoundError:
                pass
            atomic_write(folder / FRAMES_READ_LIST, "".join(x + "\n" for x in listed + [n for n in read if n not in listed]))
        except OSError as e:
            self.log.warning("frame capture: the readings could not be written (%s); read again at the next start",
                             e.__class__.__name__)
            return
        self.log.info("frame capture: %s read: %d place(s) in %s", read[0] if len(read) == 1 else "%d runs" % len(read),
                      len(lines), frameslib.READINGS)

    # -- T658 stage S2: the stats panel's sampler ---------------------------------------------------

    def _setup_stats(self, sources):
        """T658 stage S2 (dashboard/STATE.md, "The stats event"): the switch, `stats.enabled`, as
        `config.stats_setting` judged it at the start, then as the live look reads it (`_st_take_switch`),
        with the limits beside it. Off (the code's default, a refused block, a replay, or switched off): no
        sampler and no thread. On, in a live instance: one `sysstats.Sampler` for the service's life, its
        thread started and stopped by the loop to match the switch (`_st_apply`, outside the main lock);
        it publishes the `stats` side event on the state stream while a page is open, and reads nothing
        while none is. It takes no lock of the loop's: each turn hands it a new snapshot of the game
        (`_st_turn`), and the loop waits for it only in `stop`, at most sysstats.STOP_S, at a switch-off
        and at the service's stop. `sources`: name -> source (the tests'); None is the system's own
        (`sysstats.real_sources`), or `fenced_stats_sources` under the tests' fence."""
        block = self.settings.get("stats") if isinstance(self.settings.get("stats"), dict) else {}
        refused = block.get("refused") if isinstance(block.get("refused"), str) else None
        limits = block.get("limits")
        self._st_sources = sources
        self._st_limits = limits if isinstance(limits, dict) else config.stats_limits(None)[0]
        self.board_hints["stats_limits"] = self._st_limits      # plan T1049 7.3: the Game page judges by them too
        self._st_problems = None         # the limits' problem lines last logged
        self._st_on = False              # the switch in force
        self._st_why_off = None          # fixed words while off
        self._st_sampler = None          # made at the first switch-on in a live instance
        self._st_started = False         # its thread started and not stopped since (the loop's own)
        self._st_snap = {"state": "off", "recent": None, "head": None}   # replaced whole each turn
        self._st_gpu = None              # T658 stage S5: the sampler's GPU source, for the card's threshold
        self._st_rec_temp = self._st_recommended()["gpu_temp"]   # gpu_temp's recommended pair last sent
        if self.mode != "live":
            self._st_why_off = "a replay"
        elif refused:
            self._st_why_off = refused
            self.log.warning("stats: off (%s)", refused)
        elif block.get("enabled") is True:
            self._st_on = True
        else:
            self._st_why_off = STATS_OFF_WORDS
        if self.mode == "live":
            self._st_say_problems(block.get("problems"))

    def _st_say_problems(self, problems):
        """The limits' problem lines (`config.stats_setting`), logged once each time they change."""
        problems = list(problems) if isinstance(problems, list) else []
        if problems == self._st_problems or (not problems and self._st_problems is None):
            self._st_problems = problems
            return
        self._st_problems = problems
        for line in problems:
            self.log.warning("stats: %s", line)

    def _st_factory(self):
        if self._st_sources is not None:
            return dict(self._st_sources)
        if os.environ.get(GAME_FENCE_ENV):
            return fenced_stats_sources()
        return sysstatslib.real_sources()

    def _st_make(self):
        live = self.log_path.parent if self.log_path is not None else None
        sources = self._st_factory()
        self._st_gpu = sources.get("gpu")              # T658 stage S5: its `static` once it has opened (R28)
        return sysstatslib.Sampler(sources, publish=self._st_publish, pages=self._st_pages,
                                   game=self._st_game, limits=self._st_limits_now, live=live, log=self.log,
                                   stream=self._st_stream)

    def _st_publish(self, text):
        """The sampler's `publish`, on its own thread: the side event on the state stream."""
        self.hub.publish_side(STATS_EVENT, text)

    def _st_pages(self):
        """The sampler's `pages`: the pages on the state stream."""
        return self.hub.clients

    def _st_game(self):
        """The sampler's `game`: the last turn's snapshot (one reference, replaced whole)."""
        return self._st_snap

    def _st_limits_now(self):
        """The sampler's `limits`: the limits in force (one reference, replaced whole by the live look)."""
        return self._st_limits

    def _st_stream(self):
        """The sampler's `stream` (plan T1009 stage B6a): the last turn's model of the game's stream, or None
        (one reference, replaced whole by the loop, never changed in place)."""
        return self._ro_model

    def _st_take_switch(self, value):
        """From the live look (`_look_at_theme`), with the judged file's object (None for a missing file,
        which changes nothing, as for the frame capture): the switch and the limits, in a live instance.
        The sampler itself is started or stopped by the loop's next `_st_apply`."""
        if self.mode != "live" or value is None:
            return
        block = config.stats_setting("object", value)
        limits = block.get("limits")
        limits = limits if isinstance(limits, dict) else config.stats_limits(None)[0]
        if limits != self._st_limits:
            self._dirty = True                         # T658 stage S5: the message's limits block (R24, R27)
        self._st_limits = limits
        self.board_hints["stats_limits"] = limits
        self._st_say_problems(block.get("problems"))
        on = block.get("enabled") is True
        refused = block.get("refused")
        why = refused if refused else (None if on else STATS_OFF_WORDS)
        if on == self._st_on:
            self._st_why_off = None if on else why
            return
        self._st_on, self._st_why_off = on, (None if on else why)
        if on:
            self.log.info("stats: on (was off)")
        else:
            self.log.info("stats: off (was on)%s", " (%s)" % refused if refused else "")
        self._dirty = True

    def _st_turn(self):
        """Each turn, under the main lock, no I/O: the sampler's snapshot of the game, replaced whole; and
        (T658 stage S5, R28) the message sent again when `gpu_temp`'s recommended pair moved with the card."""
        if self._st_gpu is not None:
            rec = self._st_recommended()["gpu_temp"]
            if rec != self._st_rec_temp:
                self._st_rec_temp = rec
                self._dirty = True
        if self.mode != "live" or not self._st_on:
            return
        self._st_snap = self._st_snapshot()

    def _st_snapshot(self):
        """{"state", "recent", "head"} for the sampler: the state word of dashboard/STATE.md ("off" with the
        game not running, "capture_off" with the frame capture switched off, then the capture's own state:
        waiting or starting as "starting", "capturing", "unavailable", "failed"), and while capturing the
        capture's `recent` and its run head. `no_frames` is the sampler's to tell, from the rows."""
        if self.game_running is not True:
            return {"state": "off", "recent": None, "head": None}
        if not self._fr_on:
            return {"state": "capture_off", "recent": None, "head": None}
        state, _, _ = self._fr_state()
        cap = self.framecap
        if state == "capturing" and cap is not None:
            held = self._fr_head
            head = held[1] if isinstance(held, tuple) and held[0] is cap else None
            return {"state": "capturing", "recent": cap.recent, "head": head}
        return {"state": STATS_GAME_STATES.get(state, "failed"), "recent": None, "head": None}

    def _st_apply(self):
        """On the loop's thread, outside the main lock: the sampler's thread started or stopped to match the
        switch. A start refused while a stopped thread is still held in a source call is tried again at
        the next turn; a stop is asked once per start (so a hung source costs the loop STOP_S once)."""
        if self.mode != "live":
            return
        if self._st_on and not self._stop.is_set():
            if not self._st_started:
                if self._st_sampler is None:
                    self._st_snap = self._st_snapshot()
                    self._st_sampler = self._st_make()
                self._st_started = bool(self._st_sampler.start())
        elif self._st_started:
            self._st_stop()

    def _st_stop(self):
        """The sampler stopped, if it runs: at most sysstats.STOP_S (a switch-off, the service's stop)."""
        if not self._st_started or self._st_sampler is None:
            return
        self._st_started = False
        self._st_sampler.stop()

    def _st_rows(self):
        """The limits' rows in force: the six (config.STATS_LIMIT_ROWS) and, only in a live instance, the
        game's server numbers after them (config.STATS_SERVER_ROWS; plan T1009 stage B6a): a replay never
        shows those."""
        if self.mode == "live":
            return config.STATS_LIMIT_ROWS + config.STATS_SERVER_ROWS
        return config.STATS_LIMIT_ROWS

    def _st_recommended(self):
        """T658 stage S5: each pair's recommended numbers (of the rows in force), whole (rounded half up), by
        the levels' own rule (`sysstats.limit_pair` with no limits): config.DEFAULTS', but for `gpu_temp`'s,
        which are the card's threshold's once the GPU source has read it, 83 and 93 before and without one
        (R28)."""
        static = getattr(self._st_gpu, "static", None)
        static = static if isinstance(static, dict) else None
        names = [row[0] for row in self._st_rows()]
        out = {}
        for level_name, (name, _low, _words) in sysstatslib.LEVELS.items():
            if name not in names:
                continue
            warn, bad = sysstatslib.limit_pair(level_name, {}, static)
            out[name] = {"warn": _whole_half_up(warn), "bad": _whole_half_up(bad)}
        return out

    def _st_in_force(self, rec=None):
        """T658 stage S5: the pairs in force (`_st_rows`), {name: {"warn", "bad"}} in the pop-up's order: the
        file's usable pair (`config.stats_limits`), else the recommended one."""
        rec = rec if rec is not None else self._st_recommended()
        held = self._st_limits if isinstance(self._st_limits, dict) else {}
        out = {}
        for name, *_rest in self._st_rows():
            given = held.get(name)
            out[name] = {"warn": given["warn"], "bad": given["bad"]} if isinstance(given, dict) else dict(rec[name])
        return out

    def _st_block(self):
        """`service.stats` in the message: the switch in force, and (T658 stage S5, plan section 9) the
        limits' rows the settings pop-up draws, in its order (`_st_rows`): each with its
        label, unit, whether low is bad, the numbers in force, the recommended pair and its range; `custom`
        true when a pair in force is not its recommended one (a pair of the file that differs: one the
        reader refused is not in force). The same in a replay, with `on` false. It changes with the
        switch, the limits (the live look) and `gpu_temp`'s recommended pair (`_st_turn`)."""
        rec = self._st_recommended()
        force = self._st_in_force(rec)
        rows = [{"key": name, "label": label, "unit": unit, "low": name in config.STATS_LOW_IS_BAD,
                 "warn": force[name]["warn"], "bad": force[name]["bad"], "rec": dict(rec[name]), "min": lo, "max": hi}
                for name, label, unit, lo, hi in self._st_rows()]
        return {"on": bool(self._st_on), "custom": force != rec, "limits": rows}

    def _st_status(self):
        """`status.stats`: the switch, why it is off, whether it samples, the pages open, the samples so far,
        the mean CPU time of a sample and each source's state (dashboard/STATE.md)."""
        st = self._st_sampler.status() if self._st_sampler is not None else None
        return {"enabled": bool(self._st_on), "why_off": self._st_why_off,
                "sampling": bool(st and st["sampling"] and self._st_started), "pages": self.hub.clients,
                "samples": st["samples"] if st else 0, "last_ms": st["last_ms"] if st else None,
                "sources": dict(st["sources"]) if st else {name: "not read yet" for name in sysstatslib.SOURCE_NAMES}}

    # -- plan T539 §5.8: the closing state on the page ---------------------------------------------

    def _last_turn(self):
        """Each turn, before the board is judged: the hint `board_hints["last"]`, the closing state's few
        figures (`closing.glance`'s dict) or None (dashboard/CLAUDE.md, "The closing state on the page").
        Off (`_rec_on` false: the switch off, a refused block, a replay): None, and nothing is read. Once
        after the start and after each switch-on: last.json read (`lastread.read_last`), a problem other
        than "missing" said once in the log, with no value. While no game runs: a `Recorder.closing()`
        object not taken yet (by identity) whose recording has a "game gone" mark or an end. One of a
        recording still open is never taken: its state is no closing state. While the game runs the hint
        stays as it stood when the game appeared, until a build draws a live balance (`_last_after_build`)."""
        if not self._rec_on:
            self._last_read, self._last_taken, self._last_live = False, None, False
            self.board_hints["last"] = None
            self._td_last = None                       # T997: no closing state, so no "last flown" ship either
            return
        if not self._last_read:
            self._last_read = True
            from . import lastread as lastreadlib
            try:
                items, rec, problem = lastreadlib.read_last(self.paths.data)
            except Exception as e:                     # noqa: BLE001 - the page goes without it
                items, rec, problem = {}, None, "last.json met a fault (%s)" % e.__class__.__name__
            if problem and problem != "last.json is missing" and problem not in self._last_said:
                self._last_said.add(problem)
                self.log.warning("the closing state for the page: %s", problem)
            self.board_hints["last"] = closinglib.glance(items, rec)   # `_last_live` is False here: reset with the switch
        if self.game_running is True:
            return
        self._last_live = False
        obj = self.recorder.closing() if self.recorder is not None else None
        if obj is None or obj is self._last_taken:
            return
        rec = obj.get("recording") if isinstance(obj, dict) else None
        if not isinstance(rec, dict) or (rec.get("game_gone") is None and rec.get("end") is None):
            return
        self._last_taken = obj
        self.board_hints["last"] = closinglib.glance(*closinglib.load(obj))

    def _last_after_build(self, payload):
        """Plan T539 §5.8 part 3: after a build whose payload draws a live balance (the game running,
        `readouts.balance` not null, a view rule other than "no_game" and "menu"), the hint is None
        until the game is gone, whatever the stream does afterwards: an old figure never comes back in
        the middle of a session. The trade desk keeps the glance it clears (`_td_last`, T997): a press on
        foot before boarding still sends the closing state's last ship (`_td_ship` step 4)."""
        if self.game_running is not True or self.board_hints.get("last") is None and self._last_live:
            return
        ro = payload.get("readouts") if isinstance(payload, dict) else None
        rule = (payload.get("view") or {}).get("rule") if isinstance(payload, dict) else None
        if isinstance(ro, dict) and ro.get("balance") is not None and rule not in ("no_game", "menu"):
            self._last_live = True
            self._td_last = self.board_hints.get("last")
            self.board_hints["last"] = None

    def _rec_turn(self):
        """Each turn of the loop, under its lock, after the rig's turn: the ids `classify` reads, the
        tail's end, and while a recording is asked for: the readings (one `tel` line a new snapshot,
        while the game runs), the page streams, the log's new session, the rig's and the stream's
        condition words, the actions list's start-up time, the terminal's keys (a line per
        REC_KEYS_SECONDS). Nothing of it touches the disk."""
        if not self._rec_on:
            return
        try:
            self._rec_game = self._rig_game_ids()
            own = getattr(self.gamewin, "_own", None)     # GameWindow's own record, replaced whole
            pid = own.get("pid") if isinstance(own, dict) else None
            self._rec_dash = pid if isinstance(pid, int) and not isinstance(pid, bool) else None
            mono = self.mono()
            if self._rec_tail is not None and mono >= self._rec_tail:
                self._rec_close("tail over")
            if not self._rec_asked and self.game_running is True:
                # The game runs and nothing is asked for: the service's start with the game running
                # (its first turn), or a recording a switch-on found no game for and the game since.
                first = not self._rec_started
                self._rec_open("service started" if first else "game running")
                if first:
                    self._rec_mark("service started", {"fg": self._rec_fg_now()})
            self._rec_started = True
            if not self._rec_asked:
                return
            if self.game_running is True and self.readouts is not None:
                r, vtol, other = self.readouts.readings()
                if r is not self._rec_tel:             # a new snapshot: told by its readings dict alone
                    self._rec_tel = r
                    # T262's L1: the snapshot's withheld vtol beside its readings (a copy; the reader's
                    # dict is never changed). A vtol of None is no reading, as an absent one. T539: the
                    # snapshot's `other` tree as `o` (left out when empty or None), handed over read
                    # only: the writer keeps its numbers and flags and drops every text.
                    fields = {"r": r if r is None or vtol is None else dict(r, vtol=vtol)}
                    if r is not None and other:
                        fields["o"] = other
                    self._rec_emit("tel", fields)
            n = self.hub.clients
            if n != self._rec_clients:
                self._rec_clients = n
                self._rec_emit("page", {"clients": n})
            s = self.reader.state.session
            first = s.get("start")
            base = self._rec_log_base               # T278: the last run's session is no line of this run's
            if base is not None and self.reader.follower.sessions <= base:
                first = None
            if isinstance(first, (int, float)) and not isinstance(first, bool) and first != self._rec_session:
                self._rec_session = first
                build = s.get("build")
                change = int(build) if isinstance(build, str) and build.isdigit() and len(build) <= 15 else None
                self._rec_emit("log", {"what": "session", "first": iso_ms(first), "change": change})
            for what, word in (("rig", self._rig_condition if self.riginput is not None else None),
                               ("stream", getattr(self, "_ro_condition", None) if self.readouts is not None else None)):
                if word is not None and self._rec_conds.get(what) != word:
                    self._rec_conds[what] = word
                    self._rec_mark(what, {"cond": word})
            m = self._ro_model if isinstance(self._ro_model, dict) and self._ro_model.get("stale") is not True else {}
            uni, game = (m.get("debug") or {}).get("universe_ms"), (m.get("stream") or {}).get("game_time_ms")
            off = uni - UNIVERSE_RATE * game if uni and game else None
            if off is not None and abs(off - self._rec_conds.get("universe", float("inf"))) > UNIVERSE_MOVED_MS:
                # Plan T1108 R12: does a shard or a patch move the universe's clock? Once a recording, and when it moves.
                self._rec_conds["universe"] = off
                self._rec_mark("universe clock", {"off_ms": off, "rate": UNIVERSE_RATE})
            if not self._rec_actions:
                took = (self._actions.outcome or {}).get("took_ms") if self._actions is not None else None
                if isinstance(took, (int, float)) and not isinstance(took, bool):
                    self._rec_actions = True
                    self._rec_mark("actions", {"took_ms": took})
            if self._rec_keys_due is not None and mono >= self._rec_keys_due:
                self._rec_flush_keys()
        except Exception:                              # noqa: BLE001 - the turn goes on without the recorder
            self._error("the recorder")

    def _rec_wait(self, wait, mono):
        """`_next_wait`: while a recording is asked for, a turn at least every REC_LOOK_SECONDS (so the
        switch and the tail's end are taken within it with no game running); else unchanged."""
        if not self._rec_asked:
            return wait
        return min(wait, REC_LOOK_SECONDS)

    def _rec_keys_in(self, text):
        """`_terminal_in` (a server thread): the characters typed, counted (never the text)."""
        if not self._rec_asked:
            return
        non_ascii = sum(1 for ch in text if ord(ch) > 127)
        astral = sum(1 for ch in text if ord(ch) > 0xFFFF) if non_ascii else 0
        with self._rec_keys_lock:
            k = self._rec_keys
            k[0] += len(text)
            k[1] += non_ascii
            k[2] += astral
            if self._rec_keys_due is None:
                self._rec_keys_due = self.mono() + REC_KEYS_SECONDS

    def _rec_flush_keys(self):
        with self._rec_keys_lock:
            n, non_ascii, astral = self._rec_keys
            self._rec_keys = [0, 0, 0]
            self._rec_keys_due = None
        if n:
            self._rec_mark("keys", {"n": n, "non_ascii": non_ascii, "astral": astral})

    def _rec_page(self):
        """In `_publish`, when the message changed (and at an open): DESIGN §4.6's projection of the
        board, the board's own words only. Alerts as kind:level (never an id, a title or a text), the
        balance as whether it is shown, the scan readings as their figures."""
        if not self._rec_asked:
            return
        try:
            self._rec_emit("page", page_projection(self.board))
        except Exception:                              # noqa: BLE001
            self._error("the recorder's page line")

    def _rec_rule(self, seq, inside, was):
        """In `_rig_turn`, after each press the rule took: its `rule` line."""
        if not self._rec_asked:
            return
        st = self.operator.state
        self._rec_emit("rule", {"seq": seq[0] if seq and isinstance(seq[0], int) else None,
                                "take": "in" if inside else "out",
                                "op": [was.get("operator"), st.get("operator")], "master": st.get("master")})

    def _rec_master(self, was):
        """In `_rig_turn`, after the tracker got the stream's master word: a `master` line when it switched."""
        if self._rec_asked and was.get("master") != self.operator.state.get("master"):
            self._rec_emit("master", {"master": self.operator.state.get("master")})

    def _rec_pre_reset(self, want, key, entries):
        """In `_rig_turn`, before its reset is decided: why it would reset (the same tests, in order:
        the game gone, a seat or ship change, a seat entry) and the tracker's state before."""
        if not self._rec_asked:
            self._rec_pre = None
            return
        if not want:
            why = "game gone"
        elif self._rig_key is not None and key != self._rig_key:
            why = "seat"
        elif (isinstance(entries, int) and not isinstance(entries, bool) and self._rig_entries is not None
              and entries > self._rig_entries):
            why = "entry"
        else:
            why = None
        self._rec_pre = (why, self.operator.state)

    def _rec_reset(self, reset):
        """In `_rig_turn`, after the reset: a `reset` line for a seat change or entry, and for the game
        gone when it changed the tracker (not once a turn while it stays gone)."""
        pre, self._rec_pre = self._rec_pre, None
        if not reset or pre is None or pre[0] is None or not self._rec_asked:
            return
        why, before = pre
        if why != "game gone" or before != self.operator.state:
            self._rec_emit("reset", {"why": why})

    def _rec_stop(self):
        """At the stop, after the last save (not under the lock): the stop's mark, the close queued, the
        writer asked to end. Never blocks."""
        if self.recorder is None:
            return
        try:
            self._rec_mark("service stopped")
            self._rec_close("service stopped")
            self.recorder.stop()
        except Exception:                              # noqa: BLE001 - the stop goes on
            self._error("stopping the recorder")

    def _rec_join(self):
        """At the stop, outside the lock: the writer waited for, at most RECORD_JOIN_SECONDS. One still
        alive (a stalled disk) is left behind; the recorder says so once in the log."""
        if self.recorder is None:
            return
        try:
            self.recorder.join(recorderlib.RECORD_JOIN_SECONDS)
        except Exception:                              # noqa: BLE001
            self._error("waiting for the recorder")

    def _rec_status(self):
        """`status`'s `record` (DESIGN §6): the switch and the recorder's counts, and when the closing
        state was last written (`closing_written`, an ISO time, T539). No recorded value."""
        out = {"enabled": self._rec_on, "why_off": self._rec_why_off, "open": False, "file": None, "lines": 0,
               "bytes": 0, "dropped": 0, "errors": self._rec_events, "refused": self._rec_refused, "wakeups": 0,
               "closing_written": None}
        if self.recorder is not None:
            st = self.recorder.status()
            cw = st.get("closing_written")
            out.update(open=st["open"], file=shown_path(st["file"]) if st["file"] else None, lines=st["lines"],
                       bytes=st["bytes"], dropped=st["dropped"], errors=st["errors"] + self._rec_events,
                       refused=st["refused"] + self._rec_refused, wakeups=st["wakeups"],
                       closing_written=iso_ms(cw / 1000) if isinstance(cw, int) and not isinstance(cw, bool) else None)
        return out

    # ------------------------------------------------------------------ the loop

    def _loop(self):
        try:
            self._loop_main()
        finally:
            self._loop_over = True                     # a loop that ended is not a hung one (T141)
            self._stalled = False
            self._loop_ended.set()                     # the watchdog ends within a second

    def _loop_main(self):
        try:
            try:
                self.start_reading()
            except Exception:                          # noqa: BLE001 - what failed is tried again by tick()
                self._error("the first read")
                self._stop.wait(1.0)
            while not self._stop.is_set() and not self._server_gone():
                try:
                    busy = self.tick()
                except Exception:                      # noqa: BLE001 - the loop carries on
                    self._error("the main loop")
                    busy = False
                    self._stop.wait(1.0)
                if busy:
                    continue
                self._wait()
        except KeyboardInterrupt:
            self.log.info("Ctrl+C")

    def _wait(self):
        """The pause between turns. A stop ends it; a change from the page (`_wake`) only makes it
        look again at when the next turn is due (a new quick timer can come due sooner), without
        a turn of its own: the change has already published and saved, and a turn per change
        polled the log once per change (the wiring review, finding I: 260 turns a second under a
        flood of changes).

        It waits in slices of at most WAIT_SLICE_SECONDS against its monotonic deadline (T141,
        review T143): a wait's time-out does not count time asleep, the monotonic clock does, so
        one wait of up to 10 s could leave the loop asleep for seconds after the PC woke, with its
        heartbeat old, and the streams refused."""
        deadline = self.mono() + self._next_wait()
        while not self._stop.is_set():
            left = deadline - self.mono()
            if left <= 0:
                return
            if not self._wake.wait(min(left, WAIT_SLICE_SECONDS)):
                continue                               # a slice ended: the deadline is looked at again
            self._wake.clear()
            if self._stop.is_set():
                return
            deadline = min(deadline, self.mono() + self._next_wait())

    def _server_gone(self):
        """Has the web server's front-end thread ended, though nothing stopped it? Then nothing
        can reach this instance, and it must not stay up holding the lock: logged, exit 4, and the
        next start (or the scheduled relaunch) brings up one that works."""
        if self.server is None or self.server.alive():
            return False
        self.log.error("stopping: the web server's thread has ended, so nothing can reach this instance "
                       "(exit %d; the next start brings up one that works)", EXIT_SERVER)
        self._exit_code = EXIT_SERVER
        self._halt()
        return True

    # ------------------------------------------------------------------ the loop's heartbeat (T141)

    def _beat(self):
        """The loop turned (a turn, or a piece of a read). After a stall it says so in the log."""
        now = time.monotonic()
        with self._stall_lock:                         # the stamp under the lock (review T143's
            gap = now - self._beat_at                  # confirming round): else a turn landing between
            self._beat_at = now                        # the watchdog's check and its set left the
            self._stalled = False                      # verdict on a fresh stamp until the next turn;
            said, self._stall_said = self._stall_said, False   # pages may connect from this turn on
        if said:
            self.log.warning("the main loop turns again, after %d s without a turn: pages may connect", gap)

    def loop_age(self):
        """Seconds since the loop last turned (real time)."""
        return max(0.0, time.monotonic() - self._beat_at)

    def _loop_stalled(self):
        """The state stream's `stalled` (server.Hub), from each page's thread: the watchdog's verdict."""
        return self._stalled

    def _watchdog_run(self):
        """The heartbeat's one judge (T141, review T143), on a thread of its own from just before the
        loop starts: a look every WATCH_SECONDS until the loop ends."""
        while not self._loop_ended.wait(WATCH_SECONDS):
            try:
                self._watch(time.monotonic())
            except Exception:                          # noqa: BLE001 - the next look tries again
                self._error("the loop's watchdog")
        self._stalled = False

    def _watch(self, now):
        """One look at the heartbeat at `now` (monotonic): the loop counts as stalled once its stamp is
        older than LOOP_STALE_SECONDS and has stayed so, unmoved, for LOOP_CONFIRM_SECONDS of these
        looks. Sets the verdict, says the stall once in the log, and returns it. Never a stall once
        the loop has ended (a stop)."""
        if self._loop_over:
            self._stalled = False
            return False
        beat = self._beat_at
        if now - beat <= LOOP_STALE_SECONDS:
            self._stale_seen = None
            return self._stalled                       # cleared by the turn that moved the stamp
        seen = self._stale_seen
        if seen is None or seen[0] != beat:
            self._stale_seen = (beat, now)             # the first sight of this stale stamp
            return self._stalled
        if now - seen[1] < LOOP_CONFIRM_SECONDS:
            return self._stalled
        with self._stall_lock:
            if self._beat_at != beat:                  # the loop turned meanwhile
                return self._stalled
            self._stalled = True
            say = not self._stall_said
            self._stall_said = True
        if say:
            self.log.error("the main loop has not turned for %d s: the page's stream is ended and refused "
                           "until it turns, so the page shows no connection", now - beat)
        return True

    def _loop_block(self):
        """`status`'s `loop`: the last turn's age, and the watchdog's verdict, the same one the state
        stream's refusal reads (review T143: they differed by the confirm window)."""
        age = self.loop_age()
        return {"last_turn_s": round(age, 1), "turning": not self._stalled,
                "stale_after_s": LOOP_STALE_SECONDS, "streams_refused": self.hub.ended_stalled}

    def _next_wait(self):
        s = self.settings
        mono = self.mono()
        wait = s["poll_seconds"] if self.game_running else max(0.05, self._next_probe - mono)
        if self._unsaved:
            wait = min(wait, max(0.05, self._last_save + s["state_save_seconds"] - mono))
        if not self._user_loaded:
            wait = min(wait, max(0.05, self._next_user_try - mono))
        if self._backup_checks:
            wait = min(wait, max(0.05, self._backup_checks[0] - mono))
        nxt = self._board_next_ms
        if nxt is not None:
            # The board changes by itself at that moment (an alert expiring, a timer due): the loop
            # wakes for it. The service's clock runs `rate` times faster in a replay, 0 once frozen.
            rate = self.clock.anchor().get("rate") or 0.0
            if rate > 0:
                wait = min(wait, max(0.05, (nxt / 1000.0 - self.clock.now()) / rate))
        if self._run_due:
            wait = min(wait, max(0.05, self._next_run_try - mono))
        due = self.gamewin.next_due()                  # the window's close, and the look after it
        if due is not None:
            wait = min(wait, max(0.05, due - mono))
        due = self._launcher_due()                     # stage L1 (T191): a look for the launcher alone
        if due is not None:
            wait = min(wait, max(0.05, due - mono))
        if self.riginput is not None and self.riginput.pending():
            wait = min(wait, RIG_PRESS_WAIT_SECONDS)   # stage M2: a press is taken by a turn this soon
        if self._ffb_look.get("installed"):           # plan T693 stage B3b-1: the force feedback look
            wait = min(wait, max(0.05, self._ffb_next - mono))
        wait = self._rec_wait(wait, mono)              # stage R3: a turn a second while a recording is asked for
        # The server is looked at every turn: at least every SERVER_CHECK_SECONDS.
        return min(wait, s["process_check_seconds"], config.SERVER_CHECK_SECONDS)

    def start_reading(self):
        """The first look: is the game running? Then read the log once (no game) or from the top.
        First of all, what the user entered on the page comes back from state.json (`_load_user`).
        A read or a write that fails here raises to the loop, which logs it; what is left (the
        last log's read, a summary, the save) is done by a later `tick()`.

        With the game running, nothing is sent yet: the first `tick()` reads the log and sends
        the state it arrives at, so a page that connects to a restarted service never gets an
        empty state, or a board built on one (the Preflight view for a moment). Changes from the
        page get a 503 until then (`_first_read_done`).

        Before all that, and before taking the lock, the catalog is built (PLAN T277 §4.4), then the
        contract and goods catalogs (stage FW3)."""
        self._build_catalog()
        self._build_catalogs()                         # stage FW3: the contract and goods catalogs
        with self._lock:
            self._beat()
            try:
                self._load_user()
            except Exception:                          # noqa: BLE001 - never aborts the first read
                self._error("reading the user block of %s" % self.paths.state.name)
            if self.feeder is not None and not self.feeder.is_alive() and not self.feeder.done:
                self.feeder.start()
            running = self._probe()
            self.game_running = running
            self._log_facts("at start, game %s" % ("running" if running else "not running"))
            if self._fr_on:                            # T619 stage F3: runs left unread first, then this run's capture
                self._fr_catch_up_once()
                self._fr_ask_start()
            if running:
                self.log.info("the game is running: reading the current log from the top")
                self.gamewin.game_started(restart=True)     # waits for the old page before deciding
            else:
                self.log.info("no game running: reading the last log once")
                self._last_read_due = True
            self._next_probe = self.mono() + self.settings["process_check_seconds"]
            self._launcher_look()                      # stage L1: the same snapshot's launcher
            self._dirty = True
            if self._last_read_due:
                self._read_last_log()
            self._flush_summaries()
            seq = self._take_pending_save() if running else None
        if not running:
            # The last log is read whole. Stage FW5: the ledger's walk for its session runs
            # now, outside the lock, so the first board is built with the ledger's hints (a stored
            # pin is judged against the carried rows, not against none). Changes are refused (503)
            # until the first read is marked done below, so none is taken in between. The first read
            # is done before the board is built, so its hint `caught_up` (stage FW1) is true at that
            # build (T344 finish).
            self._refresh_ledger()
            with self._lock:
                self._first_read_done = True
                self._after_read(self.clock.now(), write=False)
                seq = self._take_pending_save()
        if seq:
            self._write_snapshot(seq)
        self._refresh_last_seen()                      # PLAN T277 §4.3: the loop's first turn sends it

    def _read_last_log(self):
        self._read_to_end()
        self._end_session("the game is not running")
        self._last_read_due = False

    def _load_user(self):
        """What the user entered on the page, back from state.json. It is the only record of it,
       so the file is never saved over before it has been read: True once it has (or
        there is none). A file that cannot be opened now (held by another program, or a folder in
        its place) is tried again every `state_save_seconds` and before each save.

        Changes made on the page before the file could be read are not lost, and neither is what
        the file holds: they are applied again, in order, on top of the file's user block (a
        timer added then is added to the file's timers, a view picked then replaces the file's).

        The block is taken through `user_block_from_file` (bounded, ids as the page shows them),
        and only then is it marked read. A file that does not parse, or is not a JSON object, or
        is over MAX_DATA_FILE_BYTES, is never saved over: it is moved aside first
        (`state.damaged.json`, one copy), and until that works nothing is saved. Never raises: a
        fault while taking the block is logged, the block stays unread, and nothing is saved
        over the file (it is called from the first read and from every save)."""
        if self._user_loaded:
            return True
        try:
            return self._take_user_block()
        except Exception:                              # noqa: BLE001 - see above
            self._error("reading the user block of %s" % self.paths.state.name)
            return False

    def _take_user_block(self):
        old = self._read_data_file(self.paths.state)
        if old is _UNREADABLE:
            if not self._user_warned:
                self._user_warned = True
                self.log.warning("%s cannot be read now: nothing is saved over it until it can be",
                                 self.paths.state.name)
            return False
        if old is _DAMAGED:
            if not self._move_aside(self.paths.state):
                return False                               # not moved: never saved over; tried again
            old = None
        raw = old.get("user") if isinstance(old, dict) else None
        base, left_out = user_block_from_file(raw)
        if left_out:
            self.log.warning("%s's user block: left out %s", self.paths.state.name,
                             "; ".join(left_out[:10]) + ("; ..." if len(left_out) > 10 else ""))
        if self._user_warned:
            self.log.info("%s can be read again", self.paths.state.name)
        if base:
            self.log.info("what the user entered on the page is back from %s", self.paths.state.name)
        ops = self._user_ops
        for op in ops:
            base = apply_user_op(base, op)
        if ops:
            self.log.info("%d change(s) made on the page while %s could not be read are merged into it",
                          len(ops), self.paths.state.name)
            self._save_now = self._unsaved = True        # the merged block is the record now
        if left_out:
            self._unsaved = True                         # the bounded block replaces the file's
        if base or ops or self.user_data or raw:
            self.user_data = base
            self._user_version += 1
        self._user_ops = []
        self._user_loaded = True                         # only now: the file's block is taken
        self._work_ledger(self.clock.now())             # stage FW5: with the file's dismissed ids
        return True

    def _read_data_file(self, path):
        """A JSON file of the data folder, for a file the service saves over (state.json,
        unmapped.json): its value, None when there is no such file, _UNREADABLE when it cannot be
        read now (held, a folder in its place), or _DAMAGED when it was read and is not a JSON
        object (not UTF-8, not JSON, nested deeper than json can read, or over
        MAX_DATA_FILE_BYTES). A UTF-8 byte-order mark is allowed: Windows PowerShell 5.1 writes
        one (`Set-Content -Encoding UTF8`), and a hand-saved file with it is not damaged (the
        wiring review's second round; plan.json is read the same way). Never raises."""
        try:
            with open(path, "rb") as f:
                data = f.read(config.MAX_DATA_FILE_BYTES + 1)
        except FileNotFoundError:
            return None
        except OSError:
            return _UNREADABLE
        if len(data) > config.MAX_DATA_FILE_BYTES:
            return _DAMAGED
        try:
            obj = json.loads(data.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError, RecursionError, MemoryError):
            return _DAMAGED
        return obj if isinstance(obj, dict) else _DAMAGED

    def _move_aside(self, path):
        """A damaged data file (see `_read_data_file`) renamed beside it so that it is never saved
        over and lost: to `<stem>.damaged<suffix>`, or, when that copy exists already, to the
        first free `<stem>.damaged-<n><suffix>` (n = 2 to MAX_DAMAGED_COPIES). The first copy is
        never replaced: it is the one most likely to hold what the user entered before anything
        went wrong (the wiring review's second round: a second damage replaced it). Once every
        name is taken, the last one is replaced, and the log says so. True when the file is out
        of the way. Never through a link."""
        names = ["%s.damaged%s" % (path.stem, path.suffix)] + [
            "%s.damaged-%d%s" % (path.stem, n, path.suffix) for n in range(2, config.MAX_DAMAGED_COPIES + 1)]
        free = [n for n in names if not os.path.lexists(path.with_name(n))]
        dest = path.with_name(free[0] if free else names[-1])
        if self._linked(dest, include_self=True) or self._linked(path, include_self=True):
            return False
        try:
            if free:
                os.rename(path, dest)                  # never over a copy that appeared meanwhile
            else:
                os.replace(path, dest)
        except OSError as e:
            if str(path) not in self._links_logged:
                self._links_logged.add(str(path))
                self.log.error("%s is damaged and could not be moved aside (%s): nothing is saved over it",
                               path.name, e.__class__.__name__)
            return False
        if free:
            self.log.warning("%s could not be read as a JSON object: moved aside to %s; the dashboard starts "
                             "it afresh", path.name, dest.name)
        else:
            self.log.warning("%s could not be read as a JSON object: moved aside to %s, replacing the copy that "
                             "was there (the %d earlier copies are kept); the dashboard starts it afresh",
                             path.name, dest.name, len(names) - 1)
        return True

    def _retry_user_load(self):
        """state.json's user block, tried again every `state_save_seconds` until it is read, so
        what the user entered shows once the file can be opened, though nothing needs saving."""
        if self._user_loaded:
            return
        mono = self.mono()
        if mono < self._next_user_try:
            return
        self._next_user_try = mono + self.settings["state_save_seconds"]
        self._load_user()

    def tick(self):
        """One turn of the loop. Returns True while catching up on a large log (no pause). A
        save the turn decided on is written after the lock is released (`_write_snapshot`)."""
        with self._lock:
            busy = self._tick()
            seq = self._take_pending_save()
        if seq:
            self._write_snapshot(seq)
        self._st_apply()                               # T658 stage S2: the sampler started or stopped, outside the lock
        if self._refresh_last_seen():
            busy = True                                # the next turn at once: it sends the new hint
        if self._refresh_ledger():
            busy = True                                # stage FW5: the same for the ledger's hints
        if self._refresh_gamepad():
            busy = True                                # T630: the next turn builds with the new reading
        if self._refresh_ffb():
            busy = True                                # plan T693 stage B3b-1: the next turn sends the new block
        return busy

    def _refresh_gamepad(self):
        """T630: the Xbox controller's reading, `board_hints["gamepad"]` (gamepad.py; the Preflight view's
        row), every process_check_seconds, read outside the lock on the loop's own thread (about 2 ms,
        the first read about 14 ms [seen Dec 11]) and set under it. A change of link is said once in
        the log, and the first failed read. True when the hint changed (`_board_inputs()` then makes the
        next turn build). Nothing in a replay, nor under the tests' fence unless a test gives a reader."""
        if self.gamepad is None:
            return False
        mono = self.mono()
        if mono < self._next_pad:
            return False
        self._next_pad = mono + self.settings["process_check_seconds"]
        reading = self.gamepad.read()
        link = reading["link"] if reading else None
        if link is not None and link != self._pad_said:
            self.log.info("gamepad: %s: %s", gamepadlib.NAME, gamepadlib.WORDS[link][0])
        if link is not None:
            self._pad_said = link
        if getattr(self.gamepad, "failures", 0) and not self._pad_failed_said:
            self._pad_failed_said = True
            self.log.warning("gamepad: a read of the Xbox controller failed; the Preflight view shows no row then")
        with self._lock:
            changed = self.board_hints.get("gamepad") != reading
            self.board_hints["gamepad"] = reading
        return changed

    def _refresh_ffb(self):
        """Plan T693 stage B3b-1: `service.ffb` (scdash/ffb.py), looked at every ffblib.LOOK_SECONDS while the
        force feedback service is installed (its `lock` exists), else one stat of `lock` every
        process_check_seconds. The files are read outside the lock on the loop's own thread, the block set
        under it. True when the block changed: it carries no age and no time, so a message goes out only
        when a word or a value changes. A look begun before a change from the page is dropped: that
        change set a newer block. Nothing in a replay, nor under the tests' fence unless a test names a
        folder."""
        if self._ffb_folder is None:
            return False
        mono = self.mono()
        if mono < self._ffb_next:
            return False
        gen = self._ffb_gen
        now_installed, look, block, status = self._ffb_read()
        self._ffb_next = mono + (ffblib.LOOK_SECONDS if now_installed else self.settings["process_check_seconds"])
        with self._lock:
            if gen != self._ffb_gen:
                return False
            return self._ffb_set(look, block, status)

    def _ffb_read(self):
        """(installed, status.ffb, service.ffb, the status in use): one look at the force feedback folder."""
        if not ffblib.installed(self._ffb_folder):
            return False, ffblib.look_words(False, None, None, None), None, None
        status, status_word = ffblib.status_look(self._ffb_folder, self._ffb_wall(), self._ffb_last)
        word, named = ffblib.read_settings(self._ffb_folder)
        return (True, ffblib.look_words(True, status, status_word, word),
                ffblib.block(True, status, word, named), status)

    # ------------------------------------------------------------------ the trade desk (plan T943 stage TD2)

    def _setup_trade(self, trade):
        """The desk (`tradelib.Desk`): its script and folder fixed here, never from a request. `trade` is a
        test's (script, folder). Live with none given: tools/trade.py and data/trade/; under the tests'
        fence the script named by SCDASH_TEST_TRADE (folder data/trade/ of the instance), else no desk, so
        no test instance starts the real reader. A replay: none. The switch, `trade.enabled`, as
        `config.trade_setting` judged it, then as the live look reads it (`_td_take_switch`)."""
        self._td, self._td_fenced, self._td_on, self._td_why_off = None, False, False, None
        self._td_version = 0                      # one higher at each change of hints["trade"]
        self._td_balance = None                   # (balance, wall seconds) of the newest fresh reading this run
        self._td_hold = None                      # plan T964 H-V1: the hold this turn (`hold.build`), or None
        block = self.settings.get("trade") if isinstance(self.settings.get("trade"), dict) else {}
        if self.mode != "live":
            self._td_why_off = "a replay"
            return
        script, folder = config.REPO_ROOT / tradelib.SCRIPT, self.paths.data / tradelib.FOLDER
        if trade is not None:
            script, folder = Path(trade[0]), Path(trade[1])
        elif os.environ.get(GAME_FENCE_ENV):
            named = os.environ.get(tradelib.TEST_ENV)
            if not named:
                self._td_fenced = True
                return
            script = Path(named)
        self._td = tradelib.Desk(script, folder, write_json, on_done=self._wake.set,
                                 log=lambda words: self.log.info("%s", words))
        if isinstance(block.get("refused"), str):
            self._td_why_off = block["refused"]
        elif block.get("enabled") is True:
            self._td_on = True
        else:
            self._td_why_off = TRADE_OFF_WORDS

    def _td_take_switch(self, value):
        """From the live look, with the judged file's object (None for a missing file, which changes
        nothing): the switch in force. A run under way finishes; off hides the desk, and asks and pins
        answer 503."""
        if self._td is None or value is None:
            return
        block = config.trade_setting("object", value)
        on = block.get("enabled") is True
        self._td_why_off = None if on else (block.get("refused") or TRADE_OFF_WORDS)
        if on != self._td_on:
            self._td_on = on
            self.log.info("trade desk: %s", "on" if on else "off (%s)" % self._td_why_off)
            self._td_hint()

    def _td_block(self):
        """R-S8: `service.trade` and `/api/status`'s `trade`: {"enabled": false} with the switch off or no
        desk; else the state, since and the last run's end. Never the balance or the answer."""
        if self._td is None:
            return {"enabled": False}
        return self._td.service_block(self._td_on)

    def _td_turn(self):
        """Each turn of the loop, under its lock: the newest fresh balance from the stream's model (kept for
        this run with the time it was read), the pin's steps from the log's trades (R-N4, saved when they
        moved), and `hints["trade"]`. Nothing here waits; a fault costs the desk's hint for the turn only."""
        if self._td is None:
            return
        try:
            m = self._ro_model
            if isinstance(m, dict) and m.get("stale") is not True and tradelib.budget_arg(m.get("balance")):
                self._td_balance = (m["balance"], self.clock.now())    # read this turn
            pin = self.user_data.get("trade_pin") if isinstance(self.user_data, dict) else None
            if isinstance(pin, dict):
                marked = tradelib.mark_done(pin, self.reader.state.trade)
                if marked is not pin:
                    self._change_user(("trade_pin", marked))
                    self.log.info("trade desk: a step of the pinned run marked done from the log")
            self._td_hold_turn()
            self._td_hint()
        except Exception:                              # noqa: BLE001 - the desk's hint waits for the next turn
            self._error("the trade desk's turn")

    def _td_hold_turn(self):
        """Plan T964 H-V1: the hold worked out from the state, the ledger hint's carried lots and the user
        block's `trade_gone` (`hold.build`), under a guard of its own: a fault costs `hints["trade"]["hold"]`
        for the turn (None) and nothing else."""
        try:
            state = self.reader.state
            ledger = self.board_hints.get("ledger")
            self._td_hold = holdlib.build(state.trade, state.kiosk_lists, state.lost, state.vehicles,
                                          ledger.get("lots") if isinstance(ledger, dict) else None,
                                          trade_gone_of(self.user_data), self.clock.now())
        except Exception:                              # noqa: BLE001 - the hold waits for the next turn
            self._td_hold = None
            self._error("the trade desk's hold")

    def _td_hint(self):
        """`board_hints["trade"]` (plan T943 section 6) made again, its count moved when it changed."""
        if self._td is None:
            return
        bal, at = self._td_balance if self._td_balance else (None, None)
        pin = self.user_data.get("trade_pin") if isinstance(self.user_data, dict) else None
        ship, how = self._td_ship()                    # what a press now would send (review T951 F-e)
        hint = self._td.hint(self._td_on, pin if isinstance(pin, dict) else None, bal, tradelib._iso_local(at),
                             ship, how, self._td_hold, self._td_system())
        if hint != self.board_hints.get("trade"):
            self.board_hints["trade"] = hint
            self._td_version += 1

    def _td_ship(self):
        """Plan T964 H-V9 (it replaces R-S3's two steps), the first that gives a name: (1) the ship the user
        is aboard, "aboard" (the reference table's name, else the state's own name, as before); (2) the ship
        selected on a commodity kiosk within tradelib.KIOSK_SHIP_S (15 minutes; `State.kiosk`, its class from `State.vehicles`),
        "on the kiosk": at a terminal the ship the cargo goes into; (3) the ship this session's state last
        had the user aboard (`State.ship`, not aboard), "last aboard"; (4) the closing state's last ship,
        "last flown" (`board_hints["last"]`, or while the page's rule holds that None mid-session the glance
        it cleared, `_td_last`: T997, on foot before boarding); else (None, None). Steps 2 to 4 give only a
        name of the reference table. The one
        source of the ship for both a press (`_api_trade_ask`) and `hints["trade"]` (`_td_hint`), so that
        the model shows the ship a press would send (review T951 F-e)."""
        state = self.reader.state
        sh = state.ship
        if isinstance(sh, dict) and sh.get("aboard"):
            info = state.ship_info() or {}
            name = info.get("name") or sh.get("name")
            if isinstance(name, str) and name.strip():
                return name, "aboard"
        k = state.kiosk if isinstance(getattr(state, "kiosk", None), dict) else {}
        vid, at = k.get("ship"), k.get("ship_t")
        if vid is not None and type(at) in (int, float) and 0 <= self.clock.now() - at <= tradelib.KIOSK_SHIP_S:
            v = state.vehicles.get(vid) if isinstance(state.vehicles, dict) else None
            cls = v.get("class") if isinstance(v, dict) else None
            info = (state.ref.ship(cls, None) or {}) if isinstance(cls, str) else {}
            if isinstance(info.get("name"), str):
                return info["name"], "on the kiosk"
        if isinstance(sh, dict) and not sh.get("aboard"):
            info = state.ship_info() or {}
            if isinstance(info.get("name"), str):
                return info["name"], "last aboard"
        last = self.board_hints.get("last")
        if last is None:
            last = self._td_last
        part = last.get("ship") if isinstance(last, dict) else None
        cls = part.get("v") if isinstance(part, dict) else None
        if isinstance(cls, str):
            info = state.ref.ship(cls, None) or {}
            if isinstance(info.get("name"), str):
                return info["name"], "last flown"
        return None, None

    def _td_system(self):
        """Plan T998 M-V1: the star system a press sends, the system the location table gives the newest place
        the log named (`State.location["code"]`), whether or not that place is left (a system changes only
        through a jump point); a name only when it passes `tradelib.safe_name`, else None (a place the table
        does not know, none named yet: the reader's anywhere mode). The service keeps no list of systems: the
        reader judges the name. The one source for both a press and `hints["trade"]["system"]`."""
        state = self.reader.state
        loc = state.location
        code = loc.get("code") if isinstance(loc, dict) else None
        if not isinstance(code, str) or not code:
            return None
        system = state.names.entry(code).get("system")
        return system if tradelib.safe_name(system) else None

    def _td_place(self):
        """R-S3 step 1: the name of the log's place while it stands (the location not left), else None."""
        state = self.reader.state
        loc = state.location
        if isinstance(loc, dict) and loc.get("left") is None and loc.get("code"):
            return state.place_word(loc["code"])
        return None

    def _api_trade_ask(self, req):
        """POST /api/trade/ask, exactly {} (plan T943 R-S1 to R-S4): a desk run for the ship and place the
        log's state gives, its budget the newest balance this run read from the game's stream (none when
        none was read), and the star system the log places the user in (`_td_system`, plan T998 M-V1). A run
        needs no ship (M-V2): with none it asks `sell` for the hold, `margins` and `market`. Answers before the
        reader finishes: 200 {"ok", "started": true, "trade"}; 200 with "started": false within 30 s of the
        last run's end; 409 while a run is under way; 503 with the switch off (or no desk: a replay, the tests'
        fence) and while the log is caught up."""
        try:
            body_fields(req.json, ())
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            if self._td is None or not self._td_on:
                return 503, {"error": tradelib.OFF_ERROR}
            if self._busy_since is not None:
                return 503, {"error": "still reading the log: ask again in a moment"}
            ship, how = self._td_ship()
            groups = tradelib.hold_groups(self._td_hold)         # plan T964 H-V2: what the press asks about
            bal, at = self._td_balance if self._td_balance else (None, None)
            got = self._td.ask(ship, self._td_place(), bal, tradelib._iso_local(at), groups, how, self._td_system())
            if got == "busy":
                return 409, {"error": tradelib.BUSY_ERROR}
            self._td_hint()
            return 200, {"ok": True, "started": got == "started", "trade": self._td_block()}
        return self._locked_change(do)

    def _api_trade_pin(self, req):
        """POST /api/trade/pin, {"key": "<a row key>"} or {"key": null} (plan T943 R-N2): the row of the
        answer in hand copied into the user block as `trade_pin`, replacing any pin; null unpins. A key that
        is no row of the answer in hand: 409, nothing changed. 503 with the switch off or no desk."""
        try:
            key = body_fields(req.json, ("key",))["key"]
            if key is not None and (not isinstance(key, str) or tradelib.KEY_RE.fullmatch(key) is None):
                raise BadRequest("key must be a row's key or null")
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            if self._td is None or not self._td_on:
                return 503, {"error": tradelib.OFF_ERROR}
            if key is None:
                self._change_user(("trade_pin", None))
            else:
                rec = tradelib.pin_record(self._td.answer, key, now, tradelib.hold_groups(self._td_hold))
                if rec is None:
                    return 409, {"error": tradelib.STALE_KEY_ERROR}
                self._change_user(("trade_pin", tradelib.mark_done(rec, ())))
            self._rec_mark("trade pin set" if key is not None else "trade pin cleared")
            self._td_hint()
            return 200, {"ok": True}
        return self._locked_change(do)

    def _api_trade_gone(self, req):
        """POST /api/trade/gone, exactly {"lot": "h<24 hex>", "gone": true | false} (plan T964 H-V6). true:
        the lot must be an open lot of the hold in hand, and the ids of every open lot of its resource (the
        group the page draws as one) go into the user block's `trade_gone` (ids only, the oldest past 30
        dropped), saved like a pick; false: the id must be in `trade_gone`, and it and every other id there
        of the same resource among the hold's `gone` lots come out. Else 409, nothing changed. 409 in a
        replay (as the settings route's), 503 with the switch off or no desk."""
        try:
            body = body_fields(req.json, ("lot", "gone"))
            lot, gone = body["lot"], body["gone"]
            if not isinstance(lot, str) or tradelib.LOT_RE.fullmatch(lot) is None:
                raise BadRequest("lot must be a lot's id")
            if not isinstance(gone, bool):
                raise BadRequest("gone must be true or false")
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            if self.mode != "live":
                return 409, {"error": tradelib.REPLAY_ERROR}
            if self._td is None or not self._td_on:
                return 503, {"error": tradelib.OFF_ERROR}
            self._td_hold_turn()                       # the hold as the log stands now
            h = self._td_hold if isinstance(self._td_hold, dict) else {}
            ids = trade_gone_of(self.user_data)
            if gone:
                lots = [x for x in h.get("lots") or [] if isinstance(x, dict)]
                hit = next((x for x in lots if x.get("id") == lot), None)
                if hit is None:
                    return 409, {"error": tradelib.GONE_ERROR}
                add = [x["id"] for x in lots if x.get("resource") == hit.get("resource") and isinstance(x.get("id"), str)]
                new = [x for x in ids if x not in add] + add
            else:
                if lot not in ids:
                    return 409, {"error": tradelib.GONE_ERROR}
                taken = [x for x in h.get("gone") or [] if isinstance(x, dict)]
                hit = next((x for x in taken if x.get("id") == lot), None)
                res = hit.get("resource") if hit else None
                drop = {lot} | {x.get("id") for x in taken if res is not None and x.get("resource") == res}
                new = [x for x in ids if x not in drop]
            self._change_user(("trade_gone", new))
            self._rec_mark("trade load not carried" if gone else "trade load carried again")
            self._td_hold_turn()
            self._td_hint()
            return 200, {"ok": True}
        return self._locked_change(do)

    def _ffb_set(self, look, block, status):
        """Under the lock: a look's results kept; True (and the turn dirty) when the block changed."""
        self._ffb_look, self._ffb_last = look, status
        if block == self._ffb_block:
            return False
        self._ffb_block = block
        self._dirty = True
        return True

    def _refresh_last_seen(self):
        """PLAN T277 §4.3: work out the place suggestion (`board_hints["last_seen"]`) at the
        service's start and at each session start, that is whenever the reader's session is not
        the one it was last worked out for. The walk reads files, so it runs outside the lock, on
        the loop's own thread (the only one that changes the reader's state); the hint is set under
        it. True when the hint changed (`_board_inputs()` then makes the next turn build)."""
        sid = self.reader.state.session["id"]
        if sid == self._hint_session:
            return False
        self._hint_session = sid
        st = self.reader.state
        hint, skipped = last_seen(self.paths.sessions, sid, st.names, st.ref,
                                  linked=lambda p: self._linked(p, include_self=True))
        if skipped:
            self.log.info("the place suggestion passed over %d session summaries that could not be read", skipped)
        with self._lock:
            changed = self.board_hints.get("last_seen") != hint
            self.board_hints["last_seen"] = hint
        return changed

    def _refresh_ledger(self):
        """Stage FW5: the ledger's walk (`ledger_walk`) at the service's start and at
        each session start, that is whenever the reader's session is not the one it was last
        started for, as `_refresh_last_seen`. The walk reads files, so it runs outside the lock, on
        the loop's own thread (the only one that changes the reader's state or queues summaries);
        what it found is taken under the lock (`_take_ledger_walk`), which sets the hints `ledger`,
        `carried_ids` and `carried_for` together. Until then they still name the walk before, so a
        new session's first boards (built before its walk) neither mark nor drop the pin.

        The session before the new one is in the walk even when its summary is not written yet:
        the reader queues it (`_queue_summary`) in the read that starts the new session, the turn's
        `_flush_summaries` writes it before this runs, and a summary still queued (its write failed,
        or waits for the retry) is handed to the walk from `_pending`. True when a hint changed.
        Never raises: a fault is logged and the hints are left as they were (the pin then waits on
        nothing and is not dropped)."""
        try:
            sid = self.reader.state.session["id"]
            if sid == self._ledger_session:
                return False
            self._ledger_session = sid
            with self._lock:
                pending = [sm for sm, _ in self._pending]
            walk = ledger_walk(self.paths.sessions, sid, self.clock.now(), pending,
                               linked=lambda p: self._linked(p, include_self=True))
            with self._lock:
                return self._take_ledger_walk(sid, walk)
        except Exception:                              # noqa: BLE001 - the ledger never stops the service
            self._error("working out the ledger")
            return False

    def _take_ledger_walk(self, sid, walk):
        """Under the lock: keep what the walk for session `sid` read (its digests, whether it
        reached back 7 days, how many it skipped; one log line for those) and work the hints out."""
        digests, reached_back, skipped, opened = walk
        if skipped:
            self.log.info("the ledger passed over %d session summaries that could not be read", skipped)
        self._ledger_walked = (digests, reached_back, skipped)
        self._ledger_for = sid
        return self._work_ledger(self.clock.now())

    def _dismissed_ids(self):
        t = self.user_data.get("tracker") if isinstance(self.user_data, dict) else None
        ids = t.get("dismissed") if isinstance(t, dict) else None
        return [x for x in ids if ledgerlib.mission_key(x) is not None] if isinstance(ids, list) else []

    def _work_ledger(self, now):
        """Under the lock: the hints `ledger`, `carried_ids` and `carried_for` worked out from the
        kept walk (`ledger.build`, pure, no file) with the dismissed ids of the user block. Done after
        each walk, after a dismiss and once the user block is read. Whenever the carried rows are
        worked out, a dismissed id that is not a carried row of the newest world summary is taken out
        of `tracker.dismissed` (the operation ("tracker_prune", kept ids)). True when a hint changed."""
        if self._ledger_walked is None:
            return False
        digests, reached_back, skipped = self._ledger_walked
        dismissed = self._dismissed_ids()
        rows = set(ledgerlib.carried_candidates(digests, now, digested=True))
        keep = [x for x in dismissed if x in rows]
        t = self.user_data.get("tracker") if isinstance(self.user_data, dict) else None
        stored = t.get("dismissed") if isinstance(t, dict) else None
        if isinstance(stored, list) and stored != keep:
            self._change_user(("tracker_prune", keep))
        hint = ledgerlib.build(digests, now, keep, reached_back, skipped, digested=True)
        ids = [r["id"] for r in hint["carried"]["rows"]] if hint["carried"] else []
        h = self.board_hints
        changed = (h.get("ledger"), h.get("carried_ids"), h.get("carried_for")) != (hint, ids, self._ledger_for)
        h.update(ledger=hint, carried_ids=ids, carried_for=self._ledger_for)
        return changed

    def _tick(self):
        self._beat()                                   # under the lock: a turn that cannot start is no turn
        now = self.clock.now()
        mono = self.mono()
        waited = self._l_now                           # plan T452: the wait asked for a look (taken and cleared)
        if waited:
            self._l_now = False
        if mono >= self._next_probe or waited or self._launcher_alone(mono):
            # The whole check: the game's change first, then the launcher's look from the same snapshot,
            # so the launcher's exit is never taken on a stale game state (plan T452, W-R12). A look for
            # the launcher alone that found none while it was armed comes here too, in the same turn.
            self._next_probe = mono + self.settings["process_check_seconds"]
            running = self._probe()
            if running and not self.game_running:
                self._game_appeared(now)
            elif not running and self.game_running:
                self._game_gone()
            self._launcher_look(waited=waited)         # stage L1: the same snapshot's launcher, after the game's change
        try:
            self.gamewin.tick()                        # a close that is due (fast: no waiting)
        except Exception:                              # noqa: BLE001 - never stops the turn
            self._error("the window")
        if self._run_due and mono >= self._next_run_try:
            self._write_run()
        busy = False
        if self._last_read_due and not self.game_running:
            try:
                self._read_last_log()                  # the first read failed: again
            except Exception:
                self._first_read_done = True           # as below: never refuse changes for good
                raise
        elif self.game_running:
            try:
                busy = self._read(config.READ_BUDGET)
            except Exception:
                # A read that fails ends the catch-up: whether the reader is still behind is told
                # by the next turn that reads. Left set, the flag would refuse every pick (503) and
                # hold back every change from the page for as long as reads kept failing; for the
                # same reason a failed first read counts as the first read done.
                self._busy_since = None
                self._first_read_done = True
                raise
        if not busy:
            # The log has been read to its end once: changes are taken from here on, whatever a
            # later step of this turn does (the wiring review's second round: `_flags` raising
            # every turn kept every change at 503 for good). Nothing goes out in between: the
            # lock is held until the turn is over.
            self._first_read_done = True
        if self._pending and mono >= self._next_summary_try:
            self._flush_summaries()
        if self._backup_checks and mono >= self._backup_checks[0]:
            self._backup_checks.pop(0)
            self._log_backup("a while after the game started")
        # Stage 6b-B: the stream's gate and one sample, after the read (the gate sees what the log
        # says now) and before a catch-up's early return (so the gate follows the log while it is read).
        self._readouts_turn()
        self._places_turn(busy, now, mono)             # T1109: the stream's name for the jump's target, the names kept
        self._fr_turn(busy)                            # T619 stage F3: the place stamped into the run (no I/O), the pop-up's words
        self._st_turn()                                # T658 stage S2: the sampler's snapshot of the game (no I/O)
        self._rec_turn()                               # stage R3: the recorder's emits and its tail (enqueues only; before the rig's turn, so a recording is asked for before the reader starts)
        self._rig_turn()                               # stage M2: after the stream's turn (its seat is this turn's)
        self._last_turn()                              # plan T539 §5.8: the closing state's hint, before the board is judged
        self._td_turn()                                # plan T943 stage TD2: the balance, the pin's steps, the hint
        self._dl_turn(busy, now, mono)                 # plan T1108: the sightings' file, LAMP going on, the hint
        if busy:
            # Catching up on a large log (a restart mid-session): a half-read state is not sent,
            # or an alert that ended an hour ago (a downing) would flash up again for a moment.
            # Only a catch-up longer than CATCH_UP_PUBLISH_SECONDS sends one now and then.
            if self._busy_since is None:
                self._busy_since = mono
            if mono - self._busy_since < config.CATCH_UP_PUBLISH_SECONDS:
                return busy
            self._busy_since = mono
        else:
            self._busy_since = None
        self._after_read(now, write=False)             # a save is written by tick(), after the lock
        return busy

    def _probe(self):
        try:
            running = bool(self.probe.running())
        except Exception:                              # noqa: BLE001 - unknown: assume it runs, never end a session on a guess
            self._error("looking for the game")
            running = True if self.game_running is None else self.game_running
        if running:
            self.game_last_seen = time.time()
        return running

    def _game_appeared(self, now):
        self._rec_game_appeared()                     # stage R3: this run's recording (before game_running moves)
        self.game_running = True
        self.game_since = now
        self._finalized = None
        self._fr_game_appeared()                       # T619 stage F3, T624: this run's log base, then its capture
        self._last_read_due = False        # following the log now; a session that ends in it is summed up then
        self.log.info("the game process appeared")
        self._log_facts("the game started")
        mono = self.mono()
        self._backup_checks = [mono + 30, mono + 120]
        self._dirty = True
        self.gamewin.game_started()                    # opens the window in a thread of its own
        # Stage 6b-B: only a log session the follower starts from now on can announce this run's
        # stream (the log still holds the last session's until the game empties it); the
        # condition lines of the service's log are counted afresh for this run of the game.
        self._ro_base = self.reader.follower.sessions
        self._ro_lines = 0
        self._ctx_last = None                          # stage K4: this run's recording gets the context first

    def _game_gone(self):
        self.log.info("the game process is gone")
        self._rec_game_gone()                          # stage R3: the mark, and the tail's end
        self._fr_ask_stop("game gone")                 # T619 stage F3: the run ended, then read (off the loop)
        self._read_to_end()
        self._end_session("the game process went away")
        self.game_running = False
        self._log_facts("the game ended")
        self._keys_due = True                          # stage K4 (KY-M6): the build and the saved profile again
        self._keys_after_game()                        # KY-F2: a changed saved profile builds the list once
        self._dirty = True
        self.gamewin.game_ended()                      # the window it opened closes a few minutes later
        if self.mode == "replay" and self.exit_when_done:
            self._halt()

    def _read(self, budget):
        self._beat()                                   # each piece: a long _read_to_end is a turning loop
        f = self.reader.follower
        before_sessions, before_offset, before_first = f.sessions, f.offset, f.first_line
        status = self.reader.poll(budget=budget)
        if status != self.log_status:
            if status == "missing":
                self.log.info("the log is missing: %s", self.log_path)
            elif status == "waiting" and before_first is not None:
                self._log_facts("the log was emptied (no first line yet)")
        self.log_status = status
        if f.sessions != before_sessions:
            self.log.info("a new session starts in the log at offset 0: first line %s (was %s); read %d bytes so far",
                          _show(f.first_line), _show(before_first), f.offset)
            self._log_facts("new session")
            self._finalized = None
        for sm in self.reader.take_finished():
            self._queue_summary(sm, "a new session began in the same file")
        self._handle_look()
        if self.reader.take_lines() or status == "read":
            self._dirty = True
        self._quit_look()                              # stage LW: a game quit just read, live
        read_now = f.offset - (before_offset if f.sessions == before_sessions else 0)
        return status == "read" and read_now >= budget

    def _handle_look(self):
        """One warning a session when the user is in a world and the login line was not read (T1083): 5.0 changed that
        line, and for a day nothing said that no player's name could be told from the user's."""
        st = self.reader.state
        if st.handle_missing() and self._no_handle != st.session["id"]:
            self._no_handle = st.session["id"]
            self.log.warning("the log: %s", HANDLE_MISSING)

    def _read_to_end(self):
        while not self._stop.is_set():
            self._read(config.READ_BUDGET)
            if self.log_status != "read":
                break
        self.reader.finish()
        for sm in self.reader.take_finished():
            self._queue_summary(sm, "a new session began in the same file")
        self.reader.take_lines()
        self._dirty = True

    def _end_session(self, why):
        sid = self.reader.state.session["id"]
        if sid is None or sid == self._finalized:
            return
        self._finalized = sid
        self._queue_summary(self.reader.summary(complete=True), why)

    def _queue_summary(self, sm, why):
        """A finished session's summary, taken now and written by `_flush_summaries()`."""
        self._pending.append((sm, why))
        del self._pending[:-20]                        # bounded, should writes fail for a long time

    def _flush_summaries(self):
        """Write the waiting summaries, oldest first. A write that fails is logged and the summary
        kept, to be tried again after a pause: a failed write must neither lose a session nor stop
        the rest of the turn."""
        while self._pending:
            sm, why = self._pending[0]
            try:
                self.write_summary(sm, why)
            except Exception:                          # noqa: BLE001
                self._error("writing a session summary")
                self._next_summary_try = self.mono() + self.settings["state_save_seconds"]
                return
            self._pending.pop(0)

    # ------------------------------------------------------------------ stage L1: the RSI Launcher

    def _launcher_look(self, waited=False):
        """Stage L1: what the game check's own snapshot (or, since T191, a
        look for the launcher alone, `_launcher_alone`) found of the RSI Launcher (the probe's
        `launcher_pids`, taken once), handed to the window
        (`GameWindow.launcher_seen`). Nothing in a replay or with window.close_with_launcher off,
        and nothing for a look that did not read the list (a probe that raised, or one without
        the field): only a look that found no launcher counts toward its exit. `waited` (plan T452):
        this look is the one the wait on the launcher's end asked for (`_launcher_ended`), handed on
        for the window's mark. Never stops the turn."""
        if not self.launcher_looked:
            return
        pids = getattr(self.probe, "launcher_pids", None)
        if pids is None:
            return
        self.probe.launcher_pids = None
        try:
            if waited:
                self.gamewin.launcher_seen(pids, waited=True)
            else:
                self.gamewin.launcher_seen(pids)
        except Exception:                              # noqa: BLE001 - never stops the turn
            self._error("the RSI Launcher's look")

    def _launcher_ended(self):
        """Plan T452: called by the window's wait on the launcher's processes (`window.EndWatch`, from
        its thread, or from `watch()` in the main loop) as the last of them ends: the next turn makes
        the whole process check at once (`_tick`), and the main loop is woken for it. Nothing else."""
        self._l_now = True
        self._wake.set()

    def _launcher_due(self):
        """Stage L1 (T191): when the next look for the launcher alone is due (mono), or None: none is
        made (a replay, the setting off, a probe that cannot look for it alone) or wanted
        (`GameWindow.launcher_look_due`: while the launcher is seen and its exit not taken). Never
        before `_l_retry`, which a look that failed sets. Plan T452: with `_l_now` set, now."""
        if self.launcher_looked and self._l_now:
            return self.mono()
        if not self.launcher_looked or not callable(getattr(self.probe, "look_for_launcher", None)):
            return None
        due = self.gamewin.launcher_look_due()
        return None if due is None else max(due, self._l_retry)

    def _launcher_alone(self, mono):
        """Stage L1 (T191): between the game checks, a look for the launcher alone when one is due
        (`_launcher_due`), handed to the window as the game check's is (`_launcher_look`). The
        probe's `look_for_launcher`: one snapshot of the process list, no process opened; the game's
        state is not touched (its own check keeps `process_check_seconds`). A look that fails counts
        for nothing and is tried again GameWindow.LAUNCHER_LOOK_SECONDS later. Plan T452: a look that
        finds none while the launcher is armed is not handed on: True, and the turn makes the whole
        check at once, whose own snapshot the window gets (the game's change first). Never stops the
        turn."""
        due = self._launcher_due()
        if due is None or mono < due:
            return False
        try:
            self.probe.look_for_launcher()
        except Exception:                              # noqa: BLE001 - never stops the turn
            self.probe.launcher_pids = None
            self._error("the RSI Launcher's look")
        pids = getattr(self.probe, "launcher_pids", None)
        if pids is None:
            self._l_retry = mono + self.gamewin.LAUNCHER_LOOK_SECONDS
            return False
        if not pids and self.gamewin.launcher_armed():
            self.probe.launcher_pids = None
            return True
        self._launcher_look()
        return False

    # ------------------------------------------------------------------ stage LW: the launcher's window after a quit

    def _setup_after_quit(self):
        """Stage LW: the watch on the RSI Launcher's main window after a
        game quit (`window.LauncherWatch`), made in every instance (a replay's never starts one),
        with stage L1's launcher name (`launcher_process`, fenced under the tests) and the game's
        name as the probe looks for it (fenced the same way). The window's `status()` shows it as
        `after_quit`, and its `stop()` ends a watch that runs."""
        self.after_quit = windowlib.LauncherWatch(self.settings, live=(self.mode == "live"), log=self.log,
                                                 launcher=self.launcher_process,
                                                 game=fenced_game_name(self.settings["game_process"]),
                                                 on_event=self._rec_event)              # stage R3
        self.gamewin.after_quit = self.after_quit
        self._quit_taken = None          # (session id, log time) of the last quit looked at

    def _quit_look(self):
        """Stage LW, after each piece `_read` reads: a quit of the followed session just read
        (`state.session["ended"]["how"] == "quit"`, the game's `<SystemQuit>` line). Each quit is
        looked at once, by (session id, log time). Only one read in a live instance (checked here
        and again by the watch), while the game is followed (`game_running`, which `_game_gone`
        sets false only after reading the rest) and past the first read (`_first_read_done` was set
        before this read: the catch-up after a restart, and the last log read at the start, have
        it unset) goes to the watch, which acts only on a quit whose log time is at most
        QUIT_FRESH_SECONDS before the wall clock. A crash writes no quit: nothing. Never stops the read."""
        if self.mode != "live":
            return
        try:
            s = self.reader.state.session
            end = s.get("ended")
            if not isinstance(end, dict) or end.get("how") != "quit":
                return
            key = (s.get("id"), end.get("t"))
            if key == self._quit_taken:
                return
            self._quit_taken = key
            if self.game_running is not True or not self._first_read_done:
                return                                 # a catch-up: the quit is not today's news
            self.after_quit.quit_read(end.get("t"))
        except Exception:                              # noqa: BLE001 - never stops the read
            self._error("the launcher's window after a quit")

    def _session_reset(self, reader):
        f = reader.follower
        self._resets += 1                              # a new State follows: the board's input changed
        self._old_session = {"first": f.first_line, "offset": f.offset}
        self.log.info("the session %s ends in the same file, read to offset %d", _show(f.first_line), f.offset)

    # ------------------------------------------------------------------ what the page gets

    def _after_read(self, now, page=False, write=True):
        """After a turn's read (or a change from the page, `page`): the plan looked at, the
        message rebuilt and sent if anything changed, state.json saved when due. The save is a
        snapshot taken here, under the lock, and written by `_write_snapshot` outside it: at once
        with `write`, or by the caller once it has released the lock (`tick`, a change,
        `start_reading`), so the save of state.json never holds the lock (the wiring review,
        finding E). Some writes still run under it, all rare: unmapped.json when something new
        is first seen (`_note_unmapped`, here and in `_publish`), a session summary, run.json and
        a damaged file's rename (the review's second round measured a change waiting 2.7 s
        behind a mocked 3 s write of unmapped.json)."""
        self._retry_user_load()
        self._refresh_plan()
        self._refresh_theme()
        flags = self._flags(now)
        if flags != self._flags_last:
            self._flags_last = flags
            self._dirty = True
        if self._dirty or self._board_due(now):
            self._publish(flags, now)
        if self._unmapped_dirty and not page and self._last_state is not None \
                and self.mono() >= self._next_unmapped_try:
            # Entries waiting for an unmapped.json that could not be read (or written): tried again
            # at the save's pace, though the message may not change.
            self._next_unmapped_try = self.mono() + self.settings["state_save_seconds"]
            self._note_unmapped(self._last_state, self.board)
        if self._unsaved and self._save_due(page):
            self._save_now = False
            seq = self._take_snapshot()
            if seq:
                if write:
                    self._write_snapshot(seq)
                else:
                    self._pending_save = max(self._pending_save or 0, seq)

    def _take_pending_save(self):
        """The snapshot `_after_read` left for the lock's holder to write, or None (under the lock)."""
        seq, self._pending_save = self._pending_save, None
        return seq

    def _take_snapshot(self):
        """Under the lock: what state.json is to hold now, as the next numbered snapshot (its
        number is returned), or None when nothing needs saving, or when the file's user block has
        not been read yet (it is never saved over unread). The objects it refers to are never
        changed in place afterwards (each change makes a new user block, each message a new
        state), so it can be written outside the lock."""
        if self._last_state is None or not self._unsaved:
            return None
        self._last_save = self.mono()                  # a save that fails is tried after the same pause
        if not self._load_user():
            return None
        self._snap_seq += 1
        self._snapshot = (self._snap_seq, {"schema": 1, "saved": iso(time.time()), "mode": self.mode,
                                           "user": self.user_data, "state": self._last_state})
        self._unsaved = False
        return self._snap_seq

    def _write_snapshot(self, seq):
        """Write state.json so that snapshot `seq` is on disk: one writer at a time
        (`_save_lock`), never under the main lock. What is written is the newest snapshot, so
        changes made one after another share one write, and an older one is never written after
        a newer one. True when `seq` is on disk. A write that fails marks the state unsaved again
        and the saves failing: the loop then tries again every state_save_seconds."""
        with self._save_lock:
            if self._written_seq >= seq:
                return True
            n, obj = self._snapshot
            try:
                written = self._write(self.paths.state, obj, indent=None)
            except Exception:                          # noqa: BLE001 - tried again after state_save_seconds
                self._unsaved = self._save_failing = True
                self._error("saving %s" % self.paths.state.name)
                return False
            if not written:                            # a link on the way: skipped, logged once
                self._unsaved = True
                return False
            self._written_seq = n
            self._save_failing = False
            return True

    def _save_due(self, page):
        """Is state.json to be saved now? At once after a change from the page (it is the only
        record of what the user entered), unless the last save failed: then only the
        loop tries again, every state_save_seconds, so a held file costs the page's requests
        nothing. Otherwise every state_save_seconds."""
        if self._save_now and not self._save_failing:
            return True
        return not page and self.mono() - self._last_save >= self.settings["state_save_seconds"]

    def _refresh_plan(self):
        """data/plan.json, looked at on a loop turn at most every PLAN_CHECK_SECONDS: once a
        second while the game runs, once every 10 s or so without it (the loop's own pace, so it
        adds no wake-up). Each look is one stat; the file is read only when its size or time
        changed. A look that fails is logged and never ends the loop."""
        mono = self.mono()
        if mono < self._next_plan_check:
            return
        self._next_plan_check = mono + config.PLAN_CHECK_SECONDS
        try:
            changed = self.plans.refresh()
        except Exception:                              # noqa: BLE001 - PlanStore never raises; guarded anyway
            self._error("looking at %s" % config.PLAN_NAME)
            return
        if not changed:
            return
        self._plan_version += 1
        if self.plans.notice:
            self.log.info("%s: %s", config.PLAN_NAME, clean_text(self.plans.notice)[:300])
        else:
            self.log.info("%s read", config.PLAN_NAME)

    def _refresh_theme(self):
        """theme.base and theme.appearance in data/config.json, looked at live where plan.json is:
        at most every PLAN_CHECK_SECONDS, on a loop turn that runs anyway (no wake-up of its own).
        So a change shows within a second or two while a game process runs, and within one turn,
        about 10 s, while none does. With
        --base the file's theme.base is not read, and its theme.appearance still is.
       A look that fails is logged and the current theme stays: it
        never ends the loop."""
        mono = self.mono()
        if mono < self._next_theme_check:
            return
        self._next_theme_check = mono + config.PLAN_CHECK_SECONDS
        try:
            self._look_at_theme()
        except Exception:                              # noqa: BLE001 - derive and the reader never raise; guarded anyway
            self._error("looking at the theme in %s" % config.CONFIG_NAME)

    def _look_at_theme(self):
        """One look: one stat, and a read only when the file's signature (size, st_mtime_ns)
        differs from the one recorded. The signature is recorded only once the content has been
        judged (accepted or refused), and it is the one taken before the read, as PlanStore does:
        recorded before, a file held by an editor or a scanner for a moment would be skipped, and
        once the hold ended nothing about the file would change again, so it would never be read."""
        name = config.CONFIG_NAME
        sig = config.config_signature(self.paths.config)
        if sig is not None and sig == self._theme_sig:
            return
        if sig is None:
            return self._theme_not_read("cannot be looked at (a folder in its place, or the stat failed)")
        kind, value = ("missing", None) if sig == "missing" else config.read_config(self.paths.config)
        if kind == "missing" and sig != "missing":
            return                                     # gone between the stat and the read: the next look
        if kind == "unreadable":
            return self._theme_not_read(value)
        # The first look stands where the start's read stood a moment before: its notes were logged
        # then, and the running settings are the file's, so it notices no change. Once a look could
        # not use the file (`_theme_keys` is then {}), the next one that can is not first.
        first = self._theme_keys is None
        self._theme_unread = None
        if kind == "damaged":                          # an editor may be halfway through saving: kept
            self._theme_sig = sig
            self._started_on_defaults()
            self.log.warning("%s %s: the theme stays %s and the layout %s", name, value, self.theme.text,
                             self.page_orientation)                  # the layout too (review T076, nits)
            return
        flag = "%d,%d,%d" % self.theme_flag if self.theme_flag is not None else None
        if kind == "missing":
            vals, given, notes = config.theme_setting({}, flag)
            keys = {}
            if self._theme_file_seen:
                # Stage S4: a missing file changes nothing for the switch, said on the same line.
                term_words = ("; the terminal stays %s" % ("on" if self.term_on else "off")
                              if self.terminal is not None else "")
                if flag is None:
                    self.log.info("%s is gone: the theme takes its defaults, base %s and the %s look%s",
                                  name, vals["base"], vals["appearance"], term_words)
                else:                                  # the flag's base stays (the review T049's F7)
                    self.log.info("%s is gone: the theme takes the default look, %s; the base stays %s (--base)%s",
                                  name, vals["appearance"], flag, term_words)
            self._theme_file_seen = False
            page, page_given, page_notes = config.page_setting({})
            term = None                                # stage S4: the switch goes off only from a judged file
        else:
            # With the flag the file's theme.base is not read: theme_setting drops it before judging.
            vals, given, notes = config.theme_setting(value, flag)
            keys = self._setting_digests(value)
            self._theme_file_seen = True
            page, page_given, page_notes = config.page_setting(value)   # judged alone (stage S2)
            term = config.terminal_switch(value)       # stage S4: (on, from, refused), judged alone
        notes = list(notes) + list(page_notes)
        if term is not None and term[2] and self.terminal is not None:
            notes.append(term[2])                      # at the start, load_settings' own note stood for it
        base = self.theme_flag or themelib.parse_base(vals["base"])
        look = vals["appearance"]
        # Made before anything is recorded: if it raised, the file would count as judged and its
        # theme would be lost until the file changed again.
        new = Theme(base, look) if (base, look) != (self.theme.base, self.theme.appearance) else None
        if not first:                                  # at the start, load_settings' notes were logged already
            for note in notes:
                self.log.warning("config: %s", note)
        if not first:
            changed = sorted(k for k in set(keys) | set(self._theme_keys) if keys.get(k) != self._theme_keys.get(k))
            if changed:
                self.log.info("%s changed %s: a restart is needed for %s (only the theme, the page's "
                              "layout and terminal.enabled are read while the service runs)", name, ", ".join(changed),
                              "that" if len(changed) == 1 else "those")
        self._theme_keys = keys
        self._theme_sig = sig
        if self.theme_flag is None:
            self._theme_from = "config.json" if given else "default"
        if new is not None:
            if new.base != self.theme.base:
                self.log.info("theme base %s (was %s)", new.text, self.theme.text)
            if new.appearance != self.theme.appearance:
                self.log.info("theme appearance %s (was %s)", new.appearance, self.theme.appearance)
            self.theme = new
            self._dirty = True                         # the theme is no board input: this makes the turn publish
        self._take_page(page, page_given)
        if term is not None:
            self._take_terminal(*term)
        self._rec_take_switch(None if kind == "missing" else value)   # stage R3: record.enabled, read live
        self._fr_take_switch(None if kind == "missing" else value)    # T619 stage F3: frames.enabled, read live
        self._st_take_switch(None if kind == "missing" else value)    # T658 stage S2: stats.enabled and the limits
        self._td_take_switch(None if kind == "missing" else value)    # plan T943 stage TD2: trade.enabled, read live

    def _take_terminal(self, on, given, refused=None):
        """Stage S4: terminal.enabled from a
        judged look, in a live instance only (a replay has no terminal). Runs under the main lock
        where the look runs, and also at the first look, before the server exists and before
        `terminal.begin()`: then only `term_on` and the terminal's and the stream's switch are set,
        and `_register` tells the server and builds page_vars from `term_on`.

        The order, both ways: the terminal (its gate under its own lock, and on off the run ended on
        a thread of its own, never under this lock) and the stream's gate first, then `term_on`,
        then the page-facing parts last (the server's switch, page_vars replaced whole: a worker
        thread reads it for each page it serves), all before the message that carries the change
        goes out (`_dirty`: later in this turn, or by `_after_change` after the endpoint's look)."""
        if self.terminal is None:
            return
        self._term_from, self._term_refused = given, refused
        on = bool(on)
        if on == self.term_on:
            return
        self.terminal.switch(on)
        self.terminal_stream.set_gate(on)
        self.term_on = on
        if self.server is not None:
            self.server.set_terminal(on)
            self.server.page_vars = dict(self._page_vars())
        self.log.info("terminal %s (was %s)", "on" if on else "off", "off" if on else "on")
        self._dirty = True                             # not a board input either: the turn publishes

    def _take_page(self, page, given):
        """page.orientation from a judged look (stage S2): held, sent as service.page
        with the next message, and served as data-orient to a page opened afterwards. The server's
        page_vars is replaced whole (a worker thread reads it for each page it serves)."""
        self._page_from = "config.json" if given else "default"
        # Plan DX §5.7: page.controls first, before the return for an unchanged layout word (a change
        # of the controls alone must not be lost).
        controls = page.get("controls") if isinstance(page, dict) else None
        controls = controls if controls in config.CONTROLS else config.DEFAULTS["page"]["controls"]
        if controls != self.page_controls:
            self.log.info("page controls %s (was %s)", controls, self.page_controls)
            self.page_controls = controls
            self._dirty = True                         # not a board input: the turn publishes
        word = page.get("orientation") if isinstance(page, dict) else None
        word = word if word in config.ORIENTATIONS else "auto"
        if word == self.page_orientation:
            return
        self.log.info("page orientation %s (was %s)", word, self.page_orientation)
        self.page_orientation = word
        if self.server is not None:
            self.server.page_vars = dict(self._page_vars())
        self._dirty = True                             # not a board input either: the turn publishes

    def _started_on_defaults(self):
        """A look that could not use the file before any look had judged one: the start's read, a
        moment earlier, most likely could not either, and load_settings then gave every setting its
        default. So the other settings in force are none of the file's (digests {}), and the first
        look that can read it says which of them need a restart (the review, T034: after a start
        that found the file held or damaged, that line never came). The start's own read is not
        known here; one that worked, followed within the moment by a look that did not, would get
        that line for settings it already runs with."""
        if self._theme_keys is None:
            self._theme_keys = {}

    def _theme_not_read(self, why):
        """The file could not be read now: the current theme stays, nothing is recorded, and the
        next look tries again. Logged once per such state."""
        self._started_on_defaults()
        if why != self._theme_unread:
            self._theme_unread = why
            self.log.warning("%s %s: the theme stays %s and the layout %s; looked at again", config.CONFIG_NAME, why,
                             self.theme.text, self.page_orientation)

    @staticmethod
    def _setting_digests(obj):
        """The file's other settings, one short digest each, for the restart notice: only the
        settings the service knows (an unknown key does nothing at a restart either), and digests
        rather than the values, which a 1 MB file can make large. Stage S4: the `terminal` group
        without its `enabled` key, which is read live; a group with nothing else counts as no group
        (so the pop-up making a group that holds only the switch says nothing), and one that is not
        an object is digested whole, as before."""
        out = {}
        for k in config.DEFAULTS:
            if k in ("theme", "page", "record", "frames", "stats", "trade") or k not in obj:  # read live: no restart
                continue
            val = obj[k]
            if k == "terminal" and isinstance(val, dict):
                val = {name: v for name, v in val.items() if name != "enabled"}
                if not val:
                    continue
            try:
                text = json.dumps(val, sort_keys=True, separators=(",", ":"))
            except Exception:                          # noqa: BLE001 - nested too deep to write: counts as changed
                text = "\0%d" % id(obj[k])
            out[k] = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]
        return out

    def _board_inputs(self):
        """What board.build depends on besides the clock: the state (it changes only by an event
        applied, or a new State when a session ends in the same file), the plan, the user block,
        and whether the game runs; since stage 6b-B also the stream's model, by the number of times it
        changed (`_ro_version`)."""
        s = self.reader.state.session
        return (self._resets, s["id"], s["events"], s["unreadable"], self._plan_version, self._user_version,
                bool(self.game_running), self._ro_version,
                self._rig_version,                     # stage M2: moved by every change of the operator mode
                self._keys_version,                    # stage K4: a new list or keys word
                self._td_version,                      # plan T943 stage TD2: the trade hint, by its count of changes
                json_text({k: v for k, v in self._hints().items() if k != "trade"}))   # PLAN T277 §4.4 (kept last)

    # ------------------------------------------------------------------ the keys (stage K4)

    def _keys_now(self):
        """The list's snapshot and its KY-M6 word for board.build. Read again only when `_keys_due`
        (the start, the step's publish, a game run's end): never at every payload."""
        if self._keys_due:
            self._keys_due = False
            try:
                self._keys_refresh()
            except Exception:                          # noqa: BLE001 - the keys then read "none"
                self._error("reading the actions list for the keys")
                self._keys_pack = {"snap": None, "word": "none"}
        return self._keys_pack

    def _keys_refresh(self):
        if self._keys is None:
            self._keys = keyslib.Loader(self._actions_list)
        snap = self._keys.load()
        step = self._actions
        rec = actionslib.read_record(step.record) if step is not None else None
        inputs = (rec or {}).get("inputs") or {}
        known = step is not None and "saved" in inputs
        word = keyslib.keys_word(snap, self.reader.state.session.get("version"),
                                 actionslib.signature(step.saved) if known else None, inputs.get("saved"), known)
        if snap is not self._keys_pack["snap"] or word != self._keys_pack["word"]:
            self._keys_pack = {"snap": snap, "word": word}
            self._keys_version += 1

    def _keys_after_game(self):
        """KY-F2: when a game run ends and the saved profile's stat differs from the step's record, the
        step runs once more (its own thread and child), now that the game's process is gone."""
        step = self._actions
        if step is None or self.game_running:
            return
        try:
            if step.saved_changed() and step.rerun():
                self.log.info("actions list: the saved profile changed during the game run: checking again")
        except Exception:                              # noqa: BLE001 - the next start builds
            self._error("checking the actions list after the game run")

    def _rec_ctx(self, payload):
        """KY-M9: one `ctx` line at each change of the hands context or the tool's family, `{"c", "f"}`:
        no id, no class."""
        h = payload.get("hands") if isinstance(payload, dict) else None
        word = h.get("context") if isinstance(h, dict) else None
        if word not in keyslib.CONTEXTS:
            return
        fam = None
        if word == "tool":
            held = self.reader.state.held or {}
            snap = self._keys_pack.get("snap")
            tf = keyslib.tool_family(held.get("class"), held.get("head"),
                                     (snap.lists or {}).get("tools") if snap is not None else None)
            fam = tf[0] if tf else None
        if (word, fam) != self._ctx_last:
            self._ctx_last = (word, fam)
            self._rec_emit("ctx", {"c": word, "f": fam})

    def _hints(self):
        """`board_hints` with `caught_up` brought up to date (stage FW1): true when the log
        is not being caught up (`_busy_since` None) and was read once. Set here, where the build's
        inputs are read, so a board built and the signature it is kept under agree."""
        self.board_hints["caught_up"] = self._busy_since is None and bool(self._first_read_done)
        self._dl_judge()                               # plan T1108: the daylight clocks, for the session's build
        return self.board_hints

    def _board_due(self, now):
        """Is the board to be built again: an input changed, or the clock reached the last
        payload's next_change_ms? Never otherwise (it is not rebuilt every second)."""
        if self.board is None or self._board_sig != self._board_inputs():
            return True
        nxt = self._board_next_ms
        return nxt is not None and now * 1000.0 >= nxt

    def _update_board(self, now):
        if not self._board_due(now):
            return
        payload = self._build_board(now)
        view = payload.get("view") or {}
        if view.get("pick_dropped") and self._busy_since is None and self.user_data.get("view") is not None:
            # The context the view was picked in has changed: the pick is forgotten (a "reference"
            # pick never is; board.build never says so for it). Not while a large log is half
            # read: the pick's context comes back once the rest is in.
            old = self.user_data.get("view")
            self.log.info("the view picked by hand (%s) is dropped: its context changed",
                          old.get("view") if isinstance(old, dict) else "?")
            self._change_user(("view", None))
            payload = self._build_board(now)
        picks = self.user_data.get("picks") if isinstance(self.user_data.get("picks"), dict) else {}
        if (payload.get("picks") or {}).get("place_dropped") and self._busy_since is None and picks.get("place"):
            # PLAN T277 §4.2: the place picked by hand no longer fits what the log says (another
            # place, a newer arrival or quantum target, a spot the table lacks). It alone goes, and
            # not while a large log is half read.
            self.log.info("the place picked by hand (%s) is dropped: the log moved on", str(picks["place"].get("spot"))[:40])
            self._change_user(("picks_place", None))
            payload = self._build_board(now)
        picks = self.user_data.get("picks") if isinstance(self.user_data.get("picks"), dict) else {}
        shown = (payload.get("picks") or {}).get("pin") or {}
        if shown.get("dropped") and self._busy_since is None and isinstance(picks.get("pin"), dict) \
                and picks["pin"].get("mission") == shown.get("mission"):
            # The pinned contract ended, or is neither held nor carried once the log
            # is caught up (the block says so only then). The pin alone goes; the lists never do.
            self.log.info("the pinned contract is dropped: it ended or is no longer held")
            self._change_user(("picks_pin", None))
            payload = self._build_board(now)
        plan_block = payload.get("plan") if isinstance(payload.get("plan"), dict) else {}
        if plan_block.get("notice_dropped") is True:
            # Plan DX §5.5: the user block holds a dismissed note's key that is not this note's (the
            # plan's notice changed or went), and the store's last look judged the file. Every note
            # key but the current note's goes; the log's alerts' keys never do (only the cap removes them).
            # No `_busy_since` test: the notice does not come from the log.
            self.log.info("a dismissed note is forgotten: the plan's notice changed or went")
            self._change_user(("dismiss_notes", plan_block.get("notice_key")))
            payload = self._build_board(now)
        over = alertlib.stream_over(self._ro_model, _dismissed_keys_of(self.user_data)) if self._stream_alerts else []
        if over:
            # Stage EA (the lead's ruling, Dec 19): a dismissed warning of the stream's is over, so its next
            # lighting is a box again. The payload is not built again: it holds no box of that warning.
            self.log.info("a dismissed alert from the stream is forgotten: its warning is over")
            self._change_user(("dismiss_over", over))
        self.board = payload
        self._board_sig = self._board_inputs()
        self._rec_ctx(payload)                         # stage K4 (KY-M9): a `ctx` line at a change
        nxt = payload.get("next_change_ms")
        # A payload with no next change is one that failed to build: tried again in a minute.
        self._board_next_ms = nxt if isinstance(nxt, (int, float)) else int(round((now + 60.0) * 1000))
        self._log_problems(payload.get("problems"))
        self._last_after_build(payload)            # plan T539 §5.8: after the signature, so a dropped hint builds again

    def _build_board(self, now):
        """board.build, guarded: it is documented never to raise, but a fault there must not end
        the service. The page then gets the shape board.build gives a payload that failed."""
        self.board_builds += 1
        try:
            return boardlib.build(self.reader.state, self.plans, self.user_data, now, bool(self.game_running),
                                  readouts=self._ro_model,   # stage 6b-B: the model goes here, to pick and to held_keys, nowhere else
                                  rig=self._rig_model(),     # stage M2: so does the operator mode
                                  keys=self._keys_now(),     # stage K4: the list's snapshot and its word
                                  stream_alerts=self._stream_alerts,     # stage EA: the model's warnings as alerts
                                  hints=dict(self._hints()))  # PLAN T277 §4.4 (stages PR, P2 and FW1 fill it)
        except Exception as e:                         # noqa: BLE001
            self._error("building the board")
            return fallback_board(self.plans, e)

    def _log_problems(self, problems):
        """The board's problems, logged once per distinct set (not on every build)."""
        key = tuple(sorted({p for p in problems or [] if isinstance(p, str)}))
        if not key or key in self._problems_logged:
            return
        if len(self._problems_logged) >= config.MAX_PROBLEM_SETS:
            if len(self._problems_logged) == config.MAX_PROBLEM_SETS:
                self._problems_logged.add(("(more)",))
                self.log.warning("the board has shown %d different sets of problems; later ones are not logged",
                                 config.MAX_PROBLEM_SETS)
            return
        self._problems_logged.add(key)
        self.log.warning("the board left parts out: %s", "; ".join(repr(p[:120]) for p in key[:10]))

    def _flags(self, now):
        """Facts that depend on the clock (computed here, never inside the state)."""
        if not self.game_running:
            return {"hangar_stuck": False}
        facts = clock_facts(self.reader.state, now)
        return {"hangar_stuck": bool(facts["hangar_stuck"])}

    def _publish(self, flags, now):
        """The page's message (dashboard/STATE.md, "The message and the endpoints"): the stage 2
        parts and the board, sent only when it differs from the last one."""
        self._dirty = False
        self._update_board(now)
        state = self.reader.state.to_dict(private=False)
        # Stage K4: `hands` at the message's top level, beside `board` (the page reads it there), not in it.
        board, hands = _lift_hands(self.board)
        body = {"service": self._service_block(), "clock": self._clock_block(), "flags": flags, "state": state,
                "board": board, "hands": hands}
        # json_text: whatever the plan or the user block held, the message encodes and parses
        # (a lone surrogate becomes U+FFFD, a NaN null); the Hub checks the encoding once more.
        try:
            text = json_text(body, separators=(",", ":"))
        except Exception as e:                         # noqa: BLE001 - a board json cannot write (finding H)
            # A payload that is not JSON (a set, an object: a fault in board.build) is replaced by
            # the fallback board, as a payload that raised is, and built again in a minute.
            self._error("writing the page's message")
            self.board = fallback_board(self.plans, e)
            self._board_next_ms = int(round((now + 60.0) * 1000))
            body["board"], body["hands"] = _lift_hands(self.board)
            text = json_text(body, separators=(",", ":"))
        if text == self._last_text:
            return
        # state.json holds the state and the user block: a message that differs only in what is not
        # saved (a reading of the stream, once a second while it changes; the board; the clock) is no
        # reason to write it (stage 6b-B). A change of the user block asks for its save itself
        # (`_change_user`). The comparison costs about 0.004 ms (T029's measurement).
        changed = state != self._last_state
        self._last_text = text
        self._last_state = state
        self.hub.publish(text)
        self._rec_page()                               # stage R3: the page line (only when the message changed)
        self.publishes += 1
        if changed:
            self._unsaved = True
        self._note_unmapped(state, self.board)

    def _service_block(self):
        out = {"mode": self.mode, "pid": os.getpid(), "started": self.started_iso,
               "game_running": bool(self.game_running), "game_since": iso(self.game_since),
               "log_found": self.log_status not in ("missing", None),
               "replay": self._replay_block(), "terminal": bool(self.term_on),   # the switch in force (S4)
               "frames": self._fr_block(),              # T619 stage F3: the switch and the pop-up's state words
               "stats": self._st_block(),               # T658 stage S2: the switch; S5: the limits' rows
               "ffb": self._ffb_block,                  # plan T693 stage B3b-1: None when not installed
               "trade": self._td_block(),               # plan T943 stage TD2: R-S8
               "theme": self._theme_block(),            # with `fixed` (settings stage S3)
               "page": {"orientation": self.page_orientation,    # with `controls` (plan DX §5.7)
                        "controls": self.page_controls}}
        if self._actions_block is not None:           # absent with SCDASH_ACTIONS=off
            out["actions"] = dict(self._actions_block)
        return out

    def _replay_block(self):
        if self.replay_info is None:
            return None
        out = dict(self.replay_info)
        out["done"] = bool(self.feeder.done) if self.feeder is not None else True
        return out

    def _clock_block(self):
        a = self.clock.anchor()
        end = None
        if not self.game_running:
            s = self.reader.state.session
            if s["ended"]:
                end = s["ended"]["t"]
            else:
                known = [t for t in (s["last_t"], self.reader.parser.last_line_t) if t]
                end = max(known) if known else None
        a["session_end"] = round(end * 1000) if end else None
        return a

    def _save_state(self):
        """state.json saved now if anything changed: the snapshot taken under the lock, written
        after it. True when it is on disk, None when there was nothing to save."""
        with self._lock:
            seq = self._take_snapshot()
        return self._write_snapshot(seq) if seq else None

    def _last_save_at_stop(self):
        """The save at shutdown (the wiring review, finding F). Changes are refused from the
        moment the stop was asked for (`_closing`, 503); one already holding the lock is let
        finish, and the last snapshot is taken under the lock after it, then written after any
        write in flight, so a change answered 200 is never overwritten by an older state.

        Both waits are bounded, so a stop never hangs: the lock by SHUTDOWN_LOCK_SECONDS, and the
        write (which first waits for a write in flight, then makes its own) by
        SHUTDOWN_SAVE_SECONDS. A write that has not ended by then is left to its thread and the
        stop goes on, logged (the wiring review's second round: a write that never returned hung
        the stop). The file is written through a temporary file and a rename, so a write cut
        off at the exit leaves state.json as it was, and the next start sweeps the temporary file."""
        self._closing = True
        if not self._lock.acquire(timeout=config.SHUTDOWN_LOCK_SECONDS):
            self.log.error("the last save is skipped: a change held the lock for %.0f s (it saves itself)",
                           config.SHUTDOWN_LOCK_SECONDS)
            return
        try:
            self._take_snapshot()
        finally:
            self._lock.release()
        if self._snap_seq <= self._written_seq:
            return
        writer = threading.Thread(target=self._write_snapshot, args=(self._snap_seq,), name="scdash-last-save",
                                  daemon=True)
        writer.start()
        writer.join(config.SHUTDOWN_SAVE_SECONDS)
        if writer.is_alive():
            self.log.error("the last save did not end in %.0f s (a write that does not return): stopping without "
                           "waiting for it; %s keeps what it held", config.SHUTDOWN_SAVE_SECONDS,
                           self.paths.state.name)

    def _note_unmapped(self, state, payload=None):
        """data/unmapped.json: location codes the names table does not know (`locations`), and
        contracts the contract table could not place (`contracts`, from the board's
        `unmapped_contracts`, keyed by `contract_key`), merged across sessions, each kept to its
        cap with the oldest first seen going first.

        Like state.json, the file is never saved over unread (the wiring review, finding J): it
        is read once, when something new is first seen; while it cannot be read (held, a folder in
        its place), new entries wait in memory and the read is tried again with the next message;
        a file that is not a JSON object is moved aside (`unmapped.damaged.json`); a missing file
        is simply a new one. Every text is cleaned and bounded (`_text_or_none`) and goes through
        the state's name scrubber when it is written, so a player's name learned after the entry
        was first seen is hidden too."""
        codes = [c for c in state.get("unmapped") or [] if isinstance(c, str)]
        contracts = [c for c in (payload or {}).get("unmapped_contracts") or [] if isinstance(c, dict)]
        when = state["session"]["last_event"]
        sid = state["session"]["id"]
        for c in codes:
            if c not in self._unmapped:
                self._unmapped[c] = {"first_seen": when, "session": sid}
                self._unmapped_dirty = True
        for c in contracts:
            k = contract_key(c)
            if k not in self._unmapped_contracts:
                self._unmapped_contracts[k] = {"contract": _text_or_none(c.get("contract")),
                                               "generator": _text_or_none(c.get("generator")),
                                               "title": _text_or_none(c.get("title")),
                                               "first_seen": when, "session": sid}
                self._unmapped_dirty = True
        if not self._unmapped_dirty or not self._load_unmapped():
            return
        self._unmapped = _newest(self._unmapped, config.MAX_UNMAPPED)
        self._unmapped_contracts = _newest(self._unmapped_contracts, config.MAX_UNMAPPED_CONTRACTS)
        try:
            written = self._write(self.paths.unmapped, self.reader.state.scrub({
                "schema": 1,
                "about": "location codes the names table does not know yet, and contracts the contract table "
                         "could not place (reference/contracts.json's lookup found nothing)",
                "locations": self._unmapped, "contracts": self._unmapped_contracts}))
        except Exception:                              # noqa: BLE001 - kept in memory, tried again
            self._error("saving %s" % self.paths.unmapped.name)
            return
        if written:
            self._unmapped_dirty = False

    def _places_turn(self, busy, now, mono):
        """T1109: the stream's word for where the quantum drive goes, handed to the state, and what was learned saved. Not
        while the log is still being caught up: the jump the state holds then can be an old one."""
        if not busy and self.game_running:
            m = self._ro_model if isinstance(self._ro_model, dict) and self._ro_model.get("stale") is not True else {}
            qt, texts = (m.get(k) if isinstance(m.get(k), dict) else {} for k in ("qt", "texts"))
            try:
                if self.reader.state.stream_destination(now, qt.get("state"), texts.get("destination"), qt.get("eta_s")):
                    self._dirty = True
            except Exception:                          # noqa: BLE001 - the turn goes on without the name
                self._error("the stream's destination")
        if self.names.kept.changed and mono >= self._next_places_save:
            self._next_places_save = mono + config.PLACES_SAVE_SECONDS
            self._save_places()

    def _save_places(self):
        """data/places.json: what the file holds taken in first, the newer word winning (`scdash.py places` writes it
        too), then the whole saved. Like unmapped.json it is never saved over unread, and a damaged one is moved aside."""
        path, kept = self.paths.places, self.names.kept
        old = self._read_data_file(path)
        if old is _UNREADABLE or (old is _DAMAGED and not self._move_aside(path)):
            return False                               # tried again after PLACES_SAVE_SECONDS
        if isinstance(old, dict):
            kept.take(old)
        try:
            written = self._write(path, self.reader.state.scrub(kept.out()))
        except Exception:                              # noqa: BLE001 - kept in memory, tried again
            self._error("saving %s" % path.name)
            return False
        if written:
            kept.changed = False
        return written

    # ------------------------------------------------------------------ day and night (plan T1108, daylight.py)

    def _dl_turn(self, busy, now, mono):
        """The sightings' file looked at (one stat every LOOK_SECONDS), the clocks judged again when it or the build
        changed, and LAMP going on: False, then True, in the stream's next reading; never in a replay or while the log
        is still being read (R8). A fault costs the clock's news for the turn only."""
        try:
            sites = self.reader.state.ref.day_sites(self.names)
            live = self.mode == "live" and not busy and self.game_running and self._ro_model is not None
            lamp, was = ((self.readouts.readings()[0] if live else None) or {}).get("light_amplification"), self._dl_lamp
            self._dl_lamp = lamp
            if mono >= self._dl_next:
                self._dl_next = mono + daylightlib.LOOK_SECONDS
                self._dl.refresh(sites)
            self._dl_judge()
            place = daylightlib.stands(self.reader.state, sites) if lamp is True and was is False else None
            if place is not None:
                s = sites.by_place[place]
                if daylightlib.lamp_tells(self.board_hints["daylight"]["clocks"][s.body], sites.bodies[s.body], s, now):
                    self._dl_add(sites, now, place, daylightlib.LAMP_ON, "lamp")
        except Exception:                              # noqa: BLE001 - the turn goes on without it
            self._error("the daylight clock")

    def _dl_judge(self):
        """`hints["daylight"]`, judged when the sightings or the build changed, and every DL_AGE_SECONDS for the LAMP lines
        that are a day old by then; asked where the build's inputs are read (`_hints`), so the first board has it too. A
        fault leaves the hint None: the block then has its own (R11)."""
        change, now = self.reader.state.session["build"], self.clock.now()
        key = (self._dl.version, change, int(now // DL_AGE_SECONDS))
        if key == self._dl_key:
            return
        clocks = None
        try:
            sites = self.reader.state.ref.day_sites(self.names)
            if not self._dl.version:
                self._dl.refresh(sites)
            clocks = {k: daylightlib.judge(self._dl.lines, sites, k, change, now) for k in sites.bodies}
        except Exception:                              # noqa: BLE001 - costs the clock, never the board
            self._error("judging the daylight clock")
        told = [(x["place"], x["saw"], x["t"]) for x in self._dl.lines[-50:] if x["saw"] in daylightlib.CHANGES]
        self.board_hints["daylight"] = None if clocks is None else {"ask": self.mode == "live", "clocks": clocks, "told": told}
        self._dl_key = (self._dl.version,) + key[1:]                          # the version as read just now

    def _dl_add(self, sites, now, place, saw, by):
        """One sighting of the running build saved and the clocks judged with it. True when it was written; may raise
        OSError."""
        change = self.reader.state.session["build"]
        if change is None or self._linked(self.paths.daylight, include_self=True):
            return False
        self._dl.add(now, place, saw, by, change)
        self._dl.refresh(sites)
        self._dl_judge()
        return True

    def _api_daylight(self, req):
        """POST /api/daylight, exactly {"saw": "<a change>"} (R10): the change is seen here and now; the place and the
        time are the service's own. Only one the page asks about (`board.daylight.ask.options`), else 400. Told again
        within 20 minutes: nothing new is saved, and `had` is true."""
        try:
            saw = body_fields(req.json, ("saw",))["saw"]
            if not isinstance(saw, str) or saw not in daylightlib.CHANGES:
                raise BadRequest("saw must be one of: %s" % ", ".join(daylightlib.CHANGES))
        except BadRequest as e:
            return 400, {"error": str(e)}

        def do(now):
            if self._busy_since is not None:
                return 503, {"error": "still reading the log: press again in a moment"}
            sites = self.reader.state.ref.day_sites(self.names)
            asked = ((self.board or {}).get("daylight") or {}).get("ask") or {}
            place = daylightlib.stands(self.reader.state, sites)
            if self.mode == "live" and self._dl.had(now, place, saw):
                return 200, {"ok": True, "had": True}
            if place is None or asked.get("place") != place or saw not in asked["options"]:
                return 400, {"error": "not asked about here and now"}
            try:
                saved = self._dl_add(sites, now, place, saw, "page")
            except OSError:
                self._error("saving %s" % self.paths.daylight.name)
                saved = False
            return (200, {"ok": True, "had": False}) if saved else \
                (503, {"error": "it could not be saved: press again in a moment"})
        return self._locked_change(do)

    def _load_unmapped(self):
        """data/unmapped.json merged into what is in memory, once: True when that is done (or there
        is no file). An entry the file holds keeps its first seen; only its own fields are taken,
        each a cleaned, bounded text."""
        if self._unmapped_loaded:
            return True
        old = self._read_data_file(self.paths.unmapped)
        if old is _UNREADABLE:
            if not self._unmapped_warned:
                self._unmapped_warned = True
                self.log.warning("%s cannot be read now: nothing is saved over it until it can be",
                                 self.paths.unmapped.name)
            return False
        if old is _DAMAGED:
            if not self._move_aside(self.paths.unmapped):
                return False
            old = None
        old = old or {}
        if isinstance(old.get("locations"), dict):
            for k, v in old["locations"].items():
                if isinstance(k, str) and len(k) <= 200 and isinstance(v, dict):
                    self._unmapped[k] = {f: _text_or_none(v.get(f)) for f in ("first_seen", "session")}
        if isinstance(old.get("contracts"), dict):
            for k, v in old["contracts"].items():
                if isinstance(k, str) and len(k) <= 40 and isinstance(v, dict):
                    self._unmapped_contracts[k] = {f: _text_or_none(v.get(f)) for f in
                                                   ("contract", "generator", "title", "first_seen", "session")}
        if self._unmapped_warned:
            self.log.info("%s can be read again", self.paths.unmapped.name)
        self._unmapped_loaded = True
        return True

    # ------------------------------------------------------------------ session summaries

    def write_summary(self, sm, why):
        """Write a finished session's summary once. Returns True when a file was written."""
        if not sm or not sm.get("session") or (sm.get("ended") or {}).get("how") == "running":
            return False
        path = self.paths.sessions / summary_name(sm)
        if self._linked(path) or path.exists():
            return False
        self._write(path, sm)
        self.summaries_written += 1
        self.log.info("session summary written: %s (%s; %s)", path.name, sm["ended"]["how"], why)
        self._prune_sessions()
        return True

    def _prune_sessions(self):
        """Keep the newest `sessions_keep` summaries. Dated names sort by their start; a
        `session-<hash>` name (a log without a first line) sorts by its file's time."""
        keep = max(1, int(self.settings["sessions_keep"]))
        d = self.paths.sessions
        if self._linked(d, include_self=True):
            return
        try:
            names = sorted((p for p in os.listdir(d) if p.endswith(".json")), key=lambda n: summary_order(d, n))
        except OSError:
            return
        for name in names[:-keep]:
            try:
                os.remove(self.paths.sessions / name)
            except OSError:
                pass

    # ------------------------------------------------------------------ the rotation proof

    def _log_facts(self, why):
        """What proves the game's log rotation is undisturbed (stage 2): the log's
        size, file identity and first line, and where the follower stands."""
        p = self.log_path
        if p is None:
            return
        try:
            st = os.stat(p)
            facts = "size %d, file id %#x, volume %#x, created %s, modified %s" % (
                st.st_size, st.st_ino, st.st_dev, iso(getattr(st, "st_birthtime", st.st_ctime)), iso(st.st_mtime))
        except OSError as e:
            facts = "not readable (%s)" % e.__class__.__name__
        f = self.reader.follower
        self.log.info("log facts (%s): %s; first line %s; follower at offset %d, sessions read %d",
                      why, facts, _show(_first_line(p)), f.offset, f.sessions)
        if why.startswith("the game started") or why == "new session":
            self._log_backup(why)

    def _log_backup(self, why):
        p = self.log_path
        if p is None or self.mode != "live":
            return
        d = p.parent / "logbackups"
        newest = None
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.name.startswith("Game ") and e.name.endswith(".log"):
                        st = e.stat()
                        born = getattr(st, "st_birthtime", st.st_ctime)
                        if newest is None or born > newest[1]:
                            newest = (e.path, born)
        except OSError:
            return
        if newest is None:
            self.log.info("newest backup (%s): none", why)
            return
        path = newest[0]
        try:
            size = os.stat(path).st_size
        except OSError:
            size = None
        first = _first_line(path)
        text = "newest backup (%s): %s, size %s, created %s, first line %s" % (
            why, os.path.basename(path), size, iso(newest[1]), _show(first))
        old = self._old_session
        if old and old["first"] is not None and first == old["first"]:
            text += "; it is the session that ended in place, which we had read to offset %d: %s" % (
                old["offset"], "same size, rotation undisturbed" if size == old["offset"]
                else "sizes differ (the game wrote more after our last read, or the copy is not done)")
        self.log.info(text)


def _first_line(path):
    try:
        with winutil.open_shared(path) as f:
            head = f.read(512)
    except OSError:
        return None
    nl = head.find(b"\n")
    return (head[:nl] if nl >= 0 else head).rstrip(b"\r")


def _show(line):
    if line is None:
        return "(none)"
    if isinstance(line, bytes):
        line = line.decode("utf-8", "replace")
    return repr(line[:160])


# ---------------------------------------------------------------------------- talking to an instance

class NotListening(Exception):
    pass


def port_answering(port, timeout=0.5):
    """Is something listening on 127.0.0.1:<port>? A listener accepts at once; a refused connect
    on Windows takes about 2 s [seen 2026-11-27], so a short timeout means "nothing there"."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def _side_words(side):
    """`Readouts.game_side()`'s dict, kept only as READOUTS_SIDE_* allow (plan T981 A4); None for
    anything else. Whatever else the dict holds is dropped."""
    if not isinstance(side, dict):
        return None
    out = {k: (side.get(k) if side.get(k) is True or side.get(k) is False else None) for k in READOUTS_SIDE_FLAGS}
    port = side.get("port")
    out["port"] = port if isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535 else None
    out["profile"] = side.get("profile") if side.get("profile") in READOUTS_SIDE_PROFILE else None
    if "built" in side:                                # whether CIG's bridge passes its check (plan T1009 S4a)
        out["built"] = side.get("built") is True
    return out


def http_call(port, method, path, body=None, token=None, timeout=3.0, origin=True):
    """One request to 127.0.0.1:<port>. Returns (status, bytes). NotListening when nothing is there."""
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=0.5)
    except OSError:
        raise NotListening() from None
    sock.settimeout(timeout)
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    conn.sock = sock
    try:
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
            if origin:
                headers["Origin"] = "http://127.0.0.1:%d" % port
        if token:
            headers[TOKEN_HEADER] = token
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        return resp.status, resp.read(1 << 20)
    finally:
        conn.close()


def probe_health(port):
    """Who is on the port? ("none", None), ("scdash", health) or ("foreign", why)."""
    try:
        status, raw = http_call(port, "GET", "/api/health")
    except NotListening:
        return "none", None
    except (OSError, http.client.HTTPException) as e:
        return "foreign", "it does not answer like the dashboard (%s)" % e.__class__.__name__
    if status != 200:
        return "foreign", "it answers HTTP %d to the dashboard's health check" % status
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "foreign", "its answer to the health check is not the dashboard's"
    if isinstance(obj, dict) and obj.get("program") == PROGRAM and isinstance(obj.get("pid"), int) \
            and isinstance(obj.get("started"), str):
        return "scdash", obj
    return "foreign", "its answer to the health check is not the dashboard's"


def instance_info(paths, port=None):
    """What is known about the instance for a data folder, without changing anything."""
    run = read_json(paths.run)
    run = run if valid_run(run) else None
    lock_held = paths.lock().held_elsewhere()
    p = run["port"] if run else (port or config.PORT)
    kind, health = probe_health(p)
    note = health if kind == "foreign" else None
    matches = bool(kind == "scdash" and run and health["pid"] == run["pid"] and health["started"] == run["started"])
    if matches and not lock_held:
        # The mutex is the truth: nobody holds this folder's lock, so no instance of it is alive and
        # whatever answers is not ours, though it repeats run.json's pid and start. No command
        # talks to it as ours, and none sends it run.json's token.
        kind, health, matches = "foreign", None, False
        note = "it repeats this dashboard's health answer, but no instance for this data folder is running"
    healthy = bool(lock_held and matches)
    # Ours but not answering (hung, suspended, busy): the lock is held and run.json's process is
    # alive, a Python process created at the time run.json recorded. Without that time there is
    # no match: a live Python process with that id could be anyone's.
    alive = bool(run and lock_held and not healthy and run_process_alive(run))
    return {"run": run, "lock_held": lock_held, "port": p, "port_user": kind,
            "health": health if kind == "scdash" else None,
            "port_note": note, "healthy": healthy, "hung": alive}


def run_process_alive(run):
    """Is run.json's process still the one that wrote it? Its name must be python(w).exe and its
    creation time must match the one run.json recorded, to the millisecond; both come from one
    snapshot of the process table, which opens no process. A run.json without that time (an
    older one, or off Windows) matches nothing. Read-only: nothing is signalled or ended here, or
    anywhere in scdash."""
    recorded = run.get("created")
    if isinstance(recorded, bool) or not isinstance(recorded, (int, float)):
        return False
    entry = next((e for e in winutil.process_table() if e[0] == run["pid"]), None)
    if entry is None or entry[1].lower() not in winutil.PYTHON_NAMES:
        return False
    return entry[2] is not None and abs(entry[2] - recorded) < 0.001


def instance_status(info):
    """The running instance's own status, or None."""
    if not info["healthy"]:
        return None
    try:
        status, raw = http_call(info["port"], "GET", "/api/status")
        if status == 200:
            return json.loads(raw.decode("utf-8"))
    except (NotListening, OSError, http.client.HTTPException, ValueError):
        pass
    return None


def ask_to_stop(info, reason="the stop command"):
    status, _ = http_call(info["port"], "POST", "/api/shutdown", body={"reason": reason},
                          token=info["run"]["token"])
    return status == 200


def launch_background(args, cwd=config.REPO_ROOT):
    """Start the background process: `pythonw dashboard/scdash.py run --background <args>`.

    The one place that does it. In stage 4, with the logon task installed, `start` goes through
    the task instead (`schtasks /Run`), so the scheduler knows the instance it would otherwise
    start a second copy of; that switch belongs here. No console window: pythonw has
    none, and the process is detached from the caller's console. Returns the Popen object."""
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    cmd = [str(pyw if winutil.IS_WINDOWS and pyw.exists() else exe), str(SCRIPT), "run", "--background"] + list(args)
    kw = dict(cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              close_fds=True)
    if winutil.IS_WINDOWS:
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        try:
            # Out of the caller's job, so closing the terminal that ran `start` does not end it.
            return subprocess.Popen(cmd, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kw)
        except OSError:
            return subprocess.Popen(cmd, creationflags=flags, **kw)
    return subprocess.Popen(cmd, start_new_session=True, **kw)
