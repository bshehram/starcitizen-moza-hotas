"""The session recorder's writer: one JSON-lines file per run of the game under data/record/.

The design is T220's (`.claude/scbot/notes/T220/DESIGN.md`, git-ignored, §4.2 to §4.8 and §5); the
docs are dashboard/CLAUDE.md, "The session recorder". This module is its first stage (R1): the
`Recorder`, its file, its index, its bounds and its rotation. The rig reader (`riginput.py`) and the
service (`service.py`) are what call it.

**Nothing but the writer thread touches the disk.** `emit()`, `open()` and `close()` each append one
entry to a deque under the recorder's own small lock and return: none blocks, none raises (a fault
is counted in `status()["errors"]`), each costs microseconds, from the service's main loop (which
holds its main lock), the rig reader's thread or any other. The writer, the daemon thread
`scdash-record` started at the first `open()`, runs the entries in order: the open (the folder made,
the link checks, the name, the `O_EXCL` open, the plain-file check, the salt, the `head` line, the
rotation, the index), the emits (written by the second: each beat one `write` of every line queued
since the last), the `sync` line every RECORD_SYNC_SECONDS, the close (the `end` line, `fsync`, the
index). With no file open and nothing queued it waits with no timeout: no wake-up without a
recording (`status()["wakeups"]` counts them). A stop asks it to end once the queue is run; the
caller joins it for at most RECORD_JOIN_SECONDS, and a writer still stuck on a stalled disk then is
left behind, said once in the log (`join`).

**Every line is judged by the writer**, whatever its emitter sent (DESIGN §5, §9's rules): a field
of a shape its kind does not take is dropped and counted (`status()["refused"]`, apart from the disk's
faults in `errors`; each kind said once in the log), never written. What the filters judge is shape,
names and, for words, page texts and an alert's kind, that they do not read as a path (PATH_RE: a
drive letter, `//` or `\\`, `%NAME%`, `~/`, `/Users/`, `/home/` or `/Documents and Settings/`, and a
bare `users`, `home` or `documents and settings` too). They cannot tell a place name or a ship's
name from a player's handle written in the same shape: for `page` and the service's kinds, keeping
such text out is the emitter's part (R3: the board's scrubbed words, fixed words in `svc`).

- The rig reader's kinds (`found`, `lost`, `held`, `btn`, `axis`, `rigstat`, `mute`, `drop`) take
  exactly DESIGN §4.4's fields and values: device words, button numbers 1 to 128, 0 or 1, counts,
  axis names, a position 0 to 1 or null (a value the reader could not read), and the foreground as
  one of five words (anything else, a process id say, is written "unknown").
- `tel` takes the reading names and shapes of DESIGN §4.5 only (`TEL_*` below): bools as they are,
  enum words only when they are one of the field's names in the game's schema [game: build 4.10.201's
  descriptors, read by T164], numbers finite and rounded, `vehicle_class` only as `[A-Za-z0-9_]{1,64}`
  (else "?"), and `weapon_preset` only as the first 8 hex digits of SHA-256 over a salt made at each
  open (`os.urandom(16)`, never written) and the text. Every other reading (the wallet balance, the
  vehicle entity, the seat, the manufacturer, the vitals, the `other` tree, ...) is dropped. A line
  holds what changed since the last (`speed_mps` alone only by 1 m/s or more, or to or from 0), a
  reading gone as null, and every RECORD_KEYFRAME_SECONDS a whole one (`full` 1).
- `page` takes the service's projection of what it sent the page (DESIGN §4.6) and only its keys
  (PAGE_KEYS; any other, a window title say, is refused): plain values or a list of them, `band` the
  one object (of BAND_KEYS) or null (a text, a list or a figure in its place is refused), `balance`
  only a bool (shown or not: never the figure), each text cleaned of control and bidi characters and
  cut to PAGE_TEXT characters, and `alerts` only as `kind:level` with a level of bad, warn or ok and a
  kind that does not read as a path. The eleven keys of stage RC1 (ruling U126, PAGE_RULES) each take
  only their own shape: `held`, `trades` and `cards` a whole number 0 to PAGE_COUNT; `pinned`, `brief`
  and `bought` a bool; `obj`, `tally` and `manifest` a list of 2, 3 and 4 such numbers; `ended` one of
  ENDED_WORDS; `site` a list of at most PAGE_SITE texts (cleaned, cut and judged as the other texts);
  each also null. `run` (stage RC1 part R, for check K6: whether a plan run is current, never its
  name) is a bool or null too. Any other value (a text for a count, a title for `ended`, a float, a list of
  another length, a number over PAGE_COUNT) is refused and counted, and the line's other keys stand.
  An emit's
  top-level keys update the projection (a key not sent keeps its value, so `{"clients": 2}` alone is
  a change of `clients`); an object value replaces the one before whole, and the line holds only its
  keys that changed, a key gone as null. Every RECORD_KEYFRAME_SECONDS a whole one (`full` 1).
- The service's other kinds (`rule`, `master`, `reset`, `log`, `svc`) and the `head` line's fields
  take names `[a-z][a-z0-9_]{0,23}` and values that are null, a bool, a bounded number, a short word
  of ASCII letters, digits and a little punctuation (no backslash, and nothing PATH_RE reads as a
  path), or a list of up to 16 of those.

**Time** (DESIGN §4.3): every line has `t` (UTC epoch milliseconds), `m` (milliseconds since the
recording's monotonic anchor, taken at the `open()` call) and `k`. An emit's `t` is worked out by the
writer from its `mono_ns` and the latest `sync` pair (or the anchor), so a step of the wall clock shows
as a `sync` whose wall and monotonic times disagree, and the lines after it are re-based.

**The folder's rules** (DESIGN §4.8): `data/record` and the file are never reached through a link
(`service.link_on_the_way`, `server._plain`); a name that exists already, a file or a junction or
anything, is passed over for the next (`-1`, `-2`, ...); the file is opened `O_EXCL`. A recording ends
with an `end` line at RECORD_MAX_BYTES or RECORD_MAX_LINES ("bound"), or after three failed writes in
a row ("write failed"), and takes nothing more until the next `open()`. The queue holds RECORD_QUEUE
entries; past it new emits are counted, and a `drop` line says how many once the writer gets to them.
After each open, closed recordings older than RECORD_MAX_AGE_DAYS, then the oldest while there are
more than RECORD_KEEP or they hold more than RECORD_MAX_TOTAL bytes, are removed: only names of the
recording pattern, plain files, never the open one; a file that cannot be removed (a reader holds
it) is left for the next open. The index, `data/record/index.json`, lists every recording on disk
(name, start, end, lines, bytes, dropped, why it closed, the log sessions it covered), written with
`atomic_write` on the writer thread, never through a link.

Standard library only. The service's helpers (`atomic_write`, `link_on_the_way`) are imported inside
the writer's functions: the service imports this module, so a top-level import would be circular.
"""
import calendar
import collections
import hashlib
import json
import math
import os
import re
import stat
import threading
import time
from pathlib import Path

from . import guildjobs
from . import server
from .words import clean_text

# ---------------------------------------------------------------------------- the bounds and times

RECORD_TAIL_SECONDS = 330            # the service closes a recording this long after the game is gone
RECORD_KEYFRAME_SECONDS = 300        # a whole `tel` and `page` line at least this often
RECORD_SYNC_SECONDS = 60             # a fresh wall and monotonic pair (`sync`) this often
RECORD_JOIN_SECONDS = 2.0            # the stop waits this long for the writer
RECORD_QUEUE = 4000                  # entries waiting for the writer (about 1.5 MB at worst)
RECORD_MAX_BYTES = 64 << 20          # one recording, its `end` line included
RECORD_MAX_LINES = 1_000_000         # ... and in lines
RECORD_KEEP = 200                    # recordings kept in the folder
RECORD_MAX_TOTAL = 512 << 20         # ... and their bytes together
RECORD_MAX_AGE_DAYS = 30             # a closed recording older than this is removed at the next open

# Not in the design's list, the writer's own:
RECORD_WRITE_SECONDS = 1.0           # the writer's beat while a recording is open ("written by the second")
RECORD_FAILED_WRITES = 3             # failed writes in a row that close a recording
RECORD_COMMANDS = 100                # room past RECORD_QUEUE kept for open and close
END_RESERVE = 256                    # bytes kept for the `end` line under RECORD_MAX_BYTES
INDEX_MAX_BYTES = 4 << 20            # a larger index.json is not read (it is made again)
MAX_SESSIONS = 50                    # log sessions named in one recording's index entry
MAX_NAME_TRIES = 1000                # names tried for one recording (-1 ... -999)
# The closing state (T539 PLAN §5.5): last.json written again this often while a recording is open
# and its state changed; a larger last.json is not read; closings.jsonl cut to its newest half past
# CLOSINGS_MAX_BYTES; RECORD_CLOSINGS False keeps no closings.jsonl (PLAN Q2's answer B).
RECORD_LAST_SECONDS = 30
LAST_MAX_BYTES = 1 << 20
CLOSINGS_MAX_BYTES = 32 << 20
RECORD_CLOSINGS = True

FOLDER = "record"
INDEX = "index.json"
LAST = "last.json"
CLOSINGS = "closings.jsonl"
KEEP = 2                             # the service's head field `keep`: these rules of what a `tel` line keeps (T539); none before
NAME_RE = re.compile(r"run-([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2})-([0-9]{2})-([0-9]{2})-([0-9]{3})Z"
                     r"(?:-([1-9][0-9]{0,5}))?\.jsonl")
VERSION = 1

# os.open's flags for a recording: a new file only, appended, binary, not inherited by a child.
OPEN_FLAGS = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND | getattr(os, "O_BINARY", 0)
              | getattr(os, "O_NOINHERIT", 0))
# ... and for closings.jsonl: the same, but the file may exist (appended to).
APPEND_FLAGS = (os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0)
                | getattr(os, "O_NOINHERIT", 0))

# The writer's two calls to the disk that a test may hold up or fail (looked up at each call).
_os_open = os.open
_os_write = os.write

# ---------------------------------------------------------------------------- what a line may hold

DEVICES = ("MTQ", "AB6")
FOREGROUND = ("game", "dash", "other", "none", "unknown")
AXES = ("X", "Y", "Z", "RX", "RY", "RZ", "SL0", "SL1")
MAX_COUNT = 1 << 53

# The game's own enum names [game: .claude/scbot/notes/T164/schema_4.10.txt, build 4.10.201], and
# master_mode's from a 5.0 test build [ref: CSR schema-ptu-5.0.201.txt, as telemetry_readings has it].
_DEPLOY = ("UNSPECIFIED", "RETRACTED", "DEPLOYING", "DEPLOYED", "RETRACTING")
_ANNUNCIATOR = ("UNSPECIFIED", "NOMINAL", "OFF", "MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")
TEL_ENUMS = {
    "locomotion": ("UNSPECIFIED", "ON_FOOT", "EVA", "SEATED"),
    "crew_role": ("UNSPECIFIED", "PILOT", "GUNNER", "CREW"),
    "vehicle_type": ("UNSPECIFIED", "SPACESHIP", "GROUND", "GRAVLEV", "BOAT"),
    "gear": _DEPLOY,
    "vtol": _DEPLOY,
    "transformation": _DEPLOY,
    "doors_open": ("UNSPECIFIED", "OPENED", "CLOSED"),
    "doors_locked": ("UNSPECIFIED", "UNLOCKED", "LOCKED"),
    "master_mode": ("UNSPECIFIED", "NAVIGATION", "SCM", "STEALTH"),
    # plan T1009 stage B1's 5.0 readings, kept by their kinds (T1029; the user's answer to plan Q2: every
    # LIVE 5.0 session may be recorded): the words of fixed sets here, the flags, fractions, counts and
    # numbers below. Never a text the game sent (`qt_destination`, `jurisdiction`, the place and system).
    "qt_state": ("UNSPECIFIED", "OFF", "IDLE", "ALIGNING", "TRAVELING", "COOLDOWN"),
    "operator_mode": ("UNSPECIFIED", "INACTIVE", "FLIGHT", "COMBAT", "TURRET", "MISSILE", "SCANNING", "MINING",
                      "QUANTUM_NAVIGATION", "REFUEL", "SALVAGE"),
    "game_state": ("UNSPECIFIED", "FRONT_END", "LOADING", "IN_GAME"),
}
TEL_ENUMS.update({"warn_" + f: _ANNUNCIATOR
                  for f in ("pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr", "prox", "hit", "misl")})
_ASSISTS = ("coupled", "esp", "gravity_compensation", "g_safe", "cruise", "speed_limiter", "proximity_assist",
            "proximity_assist_landing", "stability", "ifcs_core", "wind_compensation", "command_behaviour")
TEL_BOOLS = ("in_vehicle", "speed_limiter", "esp", "coupled", "lights_on", "light_amplification",
             "power_powerplants", "power_engines", "power_weapons", "power_shield_generators",
             "power_shield_emitters", "master_mode_spooled", "landed", "g_safe", "boost_engaged",
             "boost_critical", "power_coolers", "power_life_support", "power_gravity_generators",
             "power_sensors", "menu_open", "armistice",
             # plan T1049 stage EM (2026-12-19), here and in the kinds below: every other reading of 5.0's
             # stream. Not recorded: `frame_sequence` and `debug_universe_ms` (each moves every frame),
             # `game_mode` (a text), and any text. The weapons list stays what it was, its flags alone, under
             # the `o.` names (`keep_other`, which keeps no string).
             ) + tuple(a + "_available" for a in _ASSISTS) + (
             "gravity_compensation", "cruise", "proximity_assist", "proximity_assist_landing", "stability",
             "ifcs_core", "wind_compensation", "command_behaviour",
             "spacebrake_boost", "g_safe_off_by_boost", "hud_scm", "hud_nav", "hud_labels", "course_prediction",
             "wpn_fallback_convergence", "wpn_magnified_ui", "wpn_precision_lines", "wpn_staggered_fire",
             "wpn_lag_pips", "wpn_single_pips", "wpn_fading_pips", "wpn_gimbals_locked",
             "breathable", "in_turret", "turret_light_amplification")
TEL_FRACTIONS = ("fuel_hydrogen_frac", "fuel_quantum_frac", "boost_reserves_frac",
                 "qt_spool_frac", "qt_calibration_frac", "boost_output_frac")    # to 0.001
TEL_COUNTS = ("decoys", "noise", "crime_stat", "intoxication", "weapon_preset_index", "debug_server_hitches")
TEL_SPEED = "speed_mps"              # to 0.1; a change alone counts from 1 m/s, or to or from 0
TEL_CLASS = "vehicle_class"          # only as CLASS_RE, else "?"
TEL_PRESET = "weapon_preset"         # only as a salted hash
TEL_SHIELDS = ("shield_level", "shield_faces")    # 5.0: a number or up to 8, to 0.001
TEL_BALANCE = "balance_auec"         # the wallet's whole aUEC, 0 to 2**53 (_count); written on any change
# T539 PLAN §5.1: the stepped readings, {name: (digits, step, relative)}: rounded to `digits` (0: a
# whole number, an int), written again only when the value moved by `step` from the value last
# written, or by `relative` times that value when that is more; a move to or from 0, or to or from
# null, always. A number not finite, or TEL_MAX or more in size, is no reading.
TEL_STEPS = {
    "health": (1, 1.0, 0.0), "hunger": (1, 1.0, 0.0), "thirst": (1, 1.0, 0.0),
    "oxygen_frac": (3, 0.01, 0.0),
    "body_temperature_c": (1, 0.5, 0.0),
    "g_force": (2, 0.5, 0.0), "g_limit": (2, 0.5, 0.0),
    "altitude_m": (0, 5.0, 0.02), "radar_altitude_m": (0, 5.0, 0.02),
    "vertical_speed_mps": (1, 1.0, 0.0),
    "heading_deg": (0, 5.0, 0.0),
    "hull_health": (3, 0.01, 0.0),
    # plan T1009 stage B1's 5.0 numbers (T1029): the quantum trip's time and distance, and the game's
    # Debug Info statistics
    "qt_eta_s": (0, 1.0, 0.0), "qt_distance_m": (0, 1000.0, 0.01),
    "debug_fps": (1, 1.0, 0.0), "debug_frame_ms": (1, 1.0, 0.0), "debug_main_ms": (1, 1.0, 0.0),
    "debug_render_ms": (1, 1.0, 0.0), "debug_gpu_ms": (1, 1.0, 0.0),
    "debug_vram_used_mb": (0, 64.0, 0.0), "debug_vram_budget_mb": (0, 64.0, 0.0),
    "debug_ping_ms": (0, 5.0, 0.0), "debug_loss_pct": (1, 0.5, 0.0), "debug_server_fps": (1, 1.0, 0.0),
    # plan T1049 6.5, stage EM
    "heart_rate_bpm": (0, 5.0, 0.0), "gravity_g": (2, 0.05, 0.0), "pressure_atm": (2, 0.05, 0.0),
    "external_temperature_c": (1, 2.0, 0.0), "radiation_rate": (3, 0.05, 0.0), "atmospheric_density": (3, 0.05, 0.1),
    "health_max": (1, 1.0, 0.0), "oxygen_max": (1, 1.0, 0.0), "hunger_max": (1, 1.0, 0.0), "thirst_max": (1, 1.0, 0.0),
    "body_temperature_max": (1, 1.0, 0.0),
    "debug_server_min_ms": (1, 5.0, 0.25), "debug_server_max_ms": (1, 5.0, 0.25),
    "debug_net_in_bps": (0, 1000.0, 0.5), "debug_net_out_bps": (0, 1000.0, 0.5),
}
TEL_CIRCLE = "heading_deg"           # its step is measured around the circle (359 to 2 is 3)
TEL_MAX = 1e15
TEL_KEPT = (frozenset(TEL_ENUMS) | frozenset(TEL_BOOLS) | frozenset(TEL_FRACTIONS) | frozenset(TEL_COUNTS)
            | {TEL_SPEED, TEL_CLASS, TEL_PRESET, TEL_BALANCE} | frozenset(TEL_SHIELDS) | frozenset(TEL_STEPS))
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,64}")
# T539 PLAN §5.2: the snapshot's `other` tree, numbers and flags only, under OTHER_PREFIX names.
OTHER_PREFIX = "o."
OTHER_PART_RE = re.compile(r"[a-z][a-z0-9_]{0,47}")    # the game's own field names [game]
OTHER_MAX_PATH = 120                 # characters of a path, without the prefix
OTHER_MAX_DEPTH = 8                  # steps from the tree's root to a leaf (a key or a list's index each)
OTHER_MAX_LEAVES = 256               # leaves looked at (kept or not); the rest of the tree is left out
OTHER_MAX_VISITS = 4096              # keys and list items looked at in all, whatever they hold
OTHER_STEP = 0.05                    # a float written again when it moved by this share of the value last written
OTHER_MIN_STEP = 0.01                # ... and at least by this
TEL_OTHER_STEPS = {"o.actor.vitals.heart_rate": 10.0}  # an absolute step where the share floods (PLAN §4)

KEY_RE = re.compile(r"[a-z][a-z0-9_]{0,23}")
WORD_RE = re.compile(r"[A-Za-z0-9 _.,:;/()+%#=?!'-]{0,80}")
# A text that reads as a path is refused wherever a word or a page text is taken (T232 item 8): a
# drive letter (`C:/`, `C:\`), a UNC or URL start (`//`, `\\`), an environment variable (`%NAME%`),
# a home folder (`~/`, `/Users/`, `/home/`, `/Documents and Settings/`). An alert's kind is judged
# by it too (T254 finding 1).
PATH_RE = re.compile(r"(?i)(?:(?<![a-z0-9])[a-z]:[\\/]|[\\/]{2}|%[a-z_][a-z0-9_]*%|(?<![a-z0-9])~[\\/]"
                     r"|(?:^|[\\/])(?:users|home|documents and settings)(?:[\\/]|$))")
# The page's projection (DESIGN §4.6), the only keys a `page` line takes: `balance` a bool (shown or
# not) or null, `band` an object of BAND_KEYS or null, `alerts` kind:level pairs (the alerts that
# hold, dismissed on the page or not: the service adds those the user dismissed after those it sent,
# plan DX §5.4), `scan` the scan readings' figures (the list the page draws in Mining and Salvage;
# DESIGN names no key for it).
# Stage RC1 (ruling U126): the eleven keys of `service.contract_projection`, each with its own rule
# (PAGE_RULES below). Plan T1127: `guild`, [the step, the site's rating, does the clock run] or null.
PAGE_KEYS = frozenset({"view", "auto", "rule", "picked", "state", "where", "ship", "mode", "master", "op",
                       "stale", "verified", "balance", "band", "alerts", "clients", "scan",
                       "held", "pinned", "obj", "ended", "tally", "brief", "site", "manifest", "trades",
                       "bought", "cards", "run", "guild"})
BAND_KEYS = frozenset({"fuel", "qt", "dash", "gear", "vtol", "flight", "lights", "lamp", "power", "decoys",
                       "noise"})
ALERT_RE = re.compile(r"[^:]{1,40}:(bad|warn|ok)")
RESERVED = frozenset({"t", "m", "k", "full"})
MAX_FIELDS = 16
MAX_LIST = 16
PAGE_TEXT = 120                      # a text of the page's projection, cut to this
PAGE_LIST = 64                       # a list in it (the scan figures), at most this long
PAGE_FIELDS = 40
PAGE_COUNT = 9999                    # a count of the projection (`held`, `obj`, `tally`, ...), at most this
PAGE_SITE = 8                        # `site`, at most this many words
ENDED_WORDS = ("Complete", "Failed", "Abandoned", "Withdrawn")   # `ended`: views.END_WORDS's words, no other

RIG_KINDS = ("found", "lost", "held", "btn", "axis", "rigstat", "mute", "drop")
SERVICE_KINDS = ("rule", "master", "reset", "log", "svc", "ctx")   # ctx: stage K4's hands context
EMIT_KINDS = frozenset(RIG_KINDS + SERVICE_KINDS + ("tel", "page"))

_MISSING = object()
_NEVER = object()


def _count(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_COUNT


def _bit(v):
    return isinstance(v, int) and not isinstance(v, bool) and v in (0, 1)


def _button(v):
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 128


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _rig_value(kind, key, v):
    """(ok, value) for one field of a rig reader's line (DESIGN §4.4's table)."""
    if key == "d":
        return v in DEVICES and isinstance(v, str), v
    if key == "fg":
        return True, (v if isinstance(v, str) and v in FOREGROUND else "unknown")
    if key == "b":
        if kind == "held":
            ok = (isinstance(v, (list, tuple)) and len(v) <= 128 and all(_button(x) for x in v)
                  and len(set(v)) == len(v))
            return ok, (sorted(v) if ok else None)
        return _button(v), v
    if key in ("v", "s", "est", "gap"):
        return _bit(v), v
    if key == "a":
        return isinstance(v, str) and v in AXES, v
    if key == "pos":
        if v is None:
            return True, None                         # a value that could not be read (riginput's one form)
        ok = _number(v) and -0.001 <= v <= 1.001
        return ok, (round(min(max(float(v), 0.0), 1.0), 3) if ok else None)
    if key == "why":
        return v == "rate", v
    return _count(v), v


RIG_FIELDS = {
    "found": ("d",), "lost": ("d",),
    "held": ("d", "b"),
    "btn": ("d", "b", "v", "seq", "fg", "est", "gap"),
    "axis": ("d", "a", "s", "fg", "pos"),
    "rigstat": ("d", "polls", "full", "reports", "maxgap", "p95"),
    "mute": ("d", "b", "s", "n"),
    "drop": ("d", "n", "why"),
}


def _scalar(v):
    """(ok, value) for a value of the service's kinds and the head line."""
    if v is None or isinstance(v, bool):
        return True, v
    if isinstance(v, int):
        return abs(v) <= MAX_COUNT, v
    if isinstance(v, float):
        return math.isfinite(v), (round(v, 3) if math.isfinite(v) else None)
    if isinstance(v, str):
        return WORD_RE.fullmatch(v) is not None and PATH_RE.search(v) is None, v
    return False, None


def _generic(fields, faults):
    """The service's kinds: names KEY_RE, values `_scalar` or a list of up to MAX_LIST of them."""
    out = {}
    if not isinstance(fields, dict):
        faults[0] += 1
        return out
    for k, v in fields.items():
        if not (isinstance(k, str) and KEY_RE.fullmatch(k)) or k in RESERVED or len(out) >= MAX_FIELDS:
            faults[0] += 1
            continue
        if isinstance(v, (list, tuple)):
            vals = [_scalar(x) for x in v[:MAX_LIST + 1]]
            if len(v) > MAX_LIST or not all(ok for ok, _ in vals):
                faults[0] += 1
                continue
            out[k] = [x for _, x in vals]
            continue
        ok, val = _scalar(v)
        if not ok:
            faults[0] += 1
            continue
        out[k] = val
    return out


def _rig(kind, fields, faults):
    out = {}
    if not isinstance(fields, dict):
        faults[0] += 1
        return out
    allowed = RIG_FIELDS[kind]
    for k, v in fields.items():
        if k not in allowed:
            faults[0] += 1
            continue
        ok, val = _rig_value(kind, k, v)
        if not ok:
            faults[0] += 1
            continue
        if k == "fg" and val != v:
            faults[0] += 1                            # a word it does not know, written as "unknown"
        out[k] = val
    return out


def _page_value(v, depth=0):
    """(ok, value): a value of the page's projection."""
    if v is None or isinstance(v, bool):
        return True, v
    if isinstance(v, int):
        return abs(v) <= MAX_COUNT, v
    if isinstance(v, float):
        return math.isfinite(v), (round(v, 3) if math.isfinite(v) else None)
    if isinstance(v, str):
        s = server.encodable(clean_text(v))
        return PATH_RE.search(s) is None, s[:PAGE_TEXT]
    if isinstance(v, (list, tuple)) and depth <= 1:
        if len(v) > PAGE_LIST:
            return False, None
        vals = [_page_value(x, 2) for x in v]
        return all(ok for ok, _ in vals), [x for _, x in vals]
    if isinstance(v, dict) and depth == 0:
        out = {}
        for k, x in v.items():
            if not (isinstance(k, str) and KEY_RE.fullmatch(k)) or len(out) >= PAGE_FIELDS:
                return False, None
            ok, val = _page_value(x, 1)
            if not ok:
                return False, None
            out[k] = val
        return True, out
    return False, None


def _page_count(v):
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= PAGE_COUNT)


def _page_counts(n):
    return lambda v: v is None or (isinstance(v, (list, tuple)) and len(v) == n and all(
        x is not None and _page_count(x) for x in v))


def _page_site(v):
    if v is None:
        return True, None
    if not isinstance(v, (list, tuple)) or len(v) > PAGE_SITE or not all(isinstance(x, str) for x in v):
        return False, None
    out = [server.encodable(clean_text(x)) for x in v]
    if any(PATH_RE.search(x) is not None for x in out):
        return False, None
    return True, [x[:PAGE_TEXT] for x in out]


def _rule(test):
    return lambda v: (True, list(v) if isinstance(v, tuple) else v) if test(v) else (False, None)


# Stage RC1 (ruling U126): key -> (ok, value) for the eleven keys of the contract tracker, Combat, Cargo
# and Crafting. A value of another type or out of bounds is a fault, counted, and not written (the
# writer refuses; it does not trust the projection).
PAGE_RULES = {
    "held": _rule(_page_count), "trades": _rule(_page_count), "cards": _rule(_page_count),
    "pinned": _rule(lambda v: v is None or isinstance(v, bool)),
    "brief": _rule(lambda v: v is None or isinstance(v, bool)),
    "bought": _rule(lambda v: v is None or isinstance(v, bool)),
    "run": _rule(lambda v: v is None or isinstance(v, bool)),     # part R: a plan run current, never its name
    "obj": _rule(_page_counts(2)), "tally": _rule(_page_counts(3)), "manifest": _rule(_page_counts(4)),
    "ended": _rule(lambda v: v is None or (isinstance(v, str) and v in ENDED_WORDS)),
    "site": _page_site,
    "guild": _rule(guildjobs.projected),          # plan T1127
}


def _page(fields, faults):
    out = {}
    if not isinstance(fields, dict):
        faults[0] += 1
        return out
    for k, v in fields.items():
        if not isinstance(k, str) or k not in PAGE_KEYS:
            faults[0] += 1                            # only DESIGN §4.6's projection (a window title, a balance's figure ...)
            continue
        if k == "balance":
            if v is None or isinstance(v, bool):
                out[k] = v
            else:
                faults[0] += 1                        # shown or not, never the figure
            continue
        if k in PAGE_RULES:
            ok, val = PAGE_RULES[k](v)
            if ok:
                out[k] = val
            else:
                faults[0] += 1                        # stage RC1: a count, a bool or the board's own word only
            continue
        if k == "band" and not (v is None or isinstance(v, dict)):
            faults[0] += 1                            # an object or null, never a text, a list or a figure (T254)
            continue
        if k == "band" and isinstance(v, dict) and not all(isinstance(x, str) and x in BAND_KEYS for x in v):
            faults[0] += 1
            continue
        if k != "band" and isinstance(v, dict):
            faults[0] += 1                            # only the band is an object
            continue
        if k == "alerts":
            if v is None:
                out[k] = None
                continue
            if not isinstance(v, (list, tuple)) or len(v) > PAGE_LIST:
                faults[0] += 1
                continue
            kept = []
            for a in v:
                a = server.encodable(clean_text(a)) if isinstance(a, str) else None
                if a is None or ALERT_RE.fullmatch(a) is None or PATH_RE.search(a.rpartition(":")[0]) is not None:
                    faults[0] += 1                    # an id, a text that is not kind:level, a kind that reads as a path
                    continue
                kept.append(a)
            out[k] = kept
            continue
        ok, val = _page_value(v)
        if not ok:
            faults[0] += 1
            continue
        out[k] = val
    return out


def preset_hash(salt, text):
    """A weapon preset's name as the recording holds it: 8 hex digits of SHA-256 over the salt and
    the text, so a change shows within a recording and the text never."""
    return hashlib.sha256(salt + text.encode("utf-8", "surrogatepass")).hexdigest()[:8]


def keep_readings(r, salt):
    """The readings of DESIGN §4.5 in their kept shapes, from a snapshot's `readings` dict."""
    out = {}
    for k, v in r.items():
        if not isinstance(k, str) or k not in TEL_KEPT:
            continue                                  # the balance, the entity, the seat, `other`, ...
        if v is None:
            out[k] = None
        elif k in TEL_ENUMS:
            if isinstance(v, str) and v in TEL_ENUMS[k]:
                out[k] = v
        elif k in TEL_BOOLS:
            if isinstance(v, bool):
                out[k] = v
        elif k in TEL_FRACTIONS:
            if _number(v):
                out[k] = round(float(v), 3)
        elif k in TEL_COUNTS:
            if _count(v):
                out[k] = v
        elif k == TEL_SPEED:
            if _number(v):
                out[k] = round(float(v), 1)
        elif k == TEL_CLASS:
            out[k] = v if isinstance(v, str) and CLASS_RE.fullmatch(v) else "?"
        elif k == TEL_PRESET:
            if isinstance(v, str):
                out[k] = preset_hash(salt, v)
        elif k in TEL_SHIELDS:
            if _number(v):
                out[k] = round(float(v), 3)
            elif isinstance(v, (list, tuple)) and len(v) <= 8 and all(_number(x) for x in v):
                out[k] = [round(float(x), 3) for x in v]
        elif k == TEL_BALANCE:
            if _count(v):
                out[k] = v
        elif k in TEL_STEPS:
            if _number(v) and abs(v) < TEL_MAX:
                digits = TEL_STEPS[k][0]
                out[k] = int(round(v)) if digits == 0 else round(float(v), digits)
    return out


def _speed_moved(a, b):
    if a is None or b is None:
        return (a is None) != (b is None)
    return abs(a - b) >= 1.0 - 1e-6 or ((a == 0) != (b == 0))     # 1.4 - 0.4 is 0.9999999999999999


def _stepped_moved(k, a, b):
    """A stepped reading of TEL_STEPS (or a float of `other`) moved enough from `a`, the value last
    written, to `b` to be written again."""
    if a is None or b is None:
        return (a is None) != (b is None)
    if not (_number(a) and _number(b)):
        return a != b or type(a) is not type(b)
    if (a == 0) != (b == 0):
        return True
    if k in TEL_STEPS:
        _, step, rel = TEL_STEPS[k]
    else:
        step, rel = TEL_OTHER_STEPS.get(k, OTHER_MIN_STEP), (0.0 if k in TEL_OTHER_STEPS else OTHER_STEP)
    d = abs(b - a)
    if k == TEL_CIRCLE:
        d = d % 360.0
        d = min(d, 360.0 - d)
    return d >= max(step, rel * abs(a)) - 1e-9


def _other_value(v):
    """A leaf of `other` as kept, or _MISSING: a bool, an int under 2**53 in size, a finite float under
    TEL_MAX in size to 4 significant digits. Every string (an enum's word too), null and anything else
    is left out."""
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return v if abs(v) < MAX_COUNT else _MISSING
    if isinstance(v, float) and math.isfinite(v) and abs(v) < TEL_MAX:
        return float("%.4g" % v)
    return _MISSING


def keep_other(o):
    """T539 PLAN §5.2: the numbers and flags of a snapshot's `other` tree as flat names for the same
    `r` dict of a `tel` line: `o.` and the path, its parts joined by `.`, a list of messages (a list
    whose items are all dicts) as `name[0]`, `name[1]` (as `telemetry_readings.flatten` names them).
    Each key must be OTHER_PART_RE; a path over OTHER_MAX_PATH characters, a leaf deeper than
    OTHER_MAX_DEPTH, anything past OTHER_MAX_LEAVES leaves or OTHER_MAX_VISITS items looked at, every
    string, every null, and any dict key or list that is not a list of messages is left out. The tree
    is only read, never changed. Never raises for any tree of JSON's kinds or Python's containers."""
    out = {}
    if not isinstance(o, dict):
        return out
    leaves = visits = 0
    stack = [(o, "", 0)]                              # (container, path so far, its depth)
    while stack:
        node, path, depth = stack.pop()
        if isinstance(node, dict):
            items = []
            for k in list(node.keys()):
                if not isinstance(k, str) or not OTHER_PART_RE.fullmatch(k):
                    continue                          # a text as a key: never written
                items.append(("%s.%s" % (path, k) if path else k, node[k]))
        else:
            items = [("%s[%d]" % (path, i), x) for i, x in enumerate(node)]
        children = []
        for p, v in items:
            visits += 1
            if visits > OTHER_MAX_VISITS or leaves >= OTHER_MAX_LEAVES:
                return out
            if len(p) > OTHER_MAX_PATH or depth + 1 > OTHER_MAX_DEPTH:
                continue
            if isinstance(v, dict):
                children.append((v, p, depth + 1))
            elif isinstance(v, (list, tuple)):
                if v and all(isinstance(x, dict) for x in v):
                    children.append((v, p, depth + 1))
            else:
                leaves += 1
                kept = _other_value(v)
                if kept is not _MISSING:
                    out[OTHER_PREFIX + p] = kept
        stack.extend(reversed(children))              # walk in the tree's own order
    return out


# ---------------------------------------------------------------------------- names and times

def recording_name(wall_ms, n=0):
    """`run-<UTC to the millisecond>.jsonl`, with `-<n>` before `.jsonl` for n > 0."""
    secs, ms = divmod(int(wall_ms), 1000)
    stem = "run-%s-%03dZ" % (time.strftime("%Y-%m-%dT%H-%M-%S", time.gmtime(secs)), ms)
    return "%s%s.jsonl" % (stem, "-%d" % n if n else "")


def name_key(name):
    """(start in UTC epoch ms, the counter) of a recording's name, or None for another name."""
    m = NAME_RE.fullmatch(name)
    if not m:
        return None
    y, mo, d, h, mi, s, ms = (int(x) for x in m.groups()[:7])
    try:
        secs = calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))
    except (ValueError, OverflowError):
        return None
    return secs * 1000 + ms, int(m.group(8) or 0)


def utc_offset(wall_ms):
    """The PC's offset from UTC at that time, as "-08:00"."""
    try:
        secs = int(wall_ms) // 1000
        off = calendar.timegm(time.localtime(secs)) - secs
    except (OverflowError, OSError, ValueError):
        return "?"
    sign = "-" if off < 0 else "+"
    off = abs(int(off)) // 60
    return "%s%02d:%02d" % (sign, off // 60, off % 60)


def _same_file(a, b):
    return (a.st_ino, a.st_dev) == (b.st_ino, b.st_dev) and a.st_ino != 0


def _is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


# ---------------------------------------------------------------------------- the writer's state

class _Buf:
    """The lines of one batch, encoded, their bytes, and the dicts encoded (for the closing state)."""
    __slots__ = ("items", "size", "lines")

    def __init__(self):
        self.items, self.size, self.lines = [], 0, []


class _Rec:
    """One open recording, the writer's own. `closing` its closing state (closing.Closing, fed each
    line written), `last_at` when last.json was last due, `last_due` a write asked for at the next
    beat (a "game gone" mark, or a write that failed), `kept` whether its closing was saved at its end."""
    __slots__ = ("fd", "path", "name", "gen", "start_ms", "anchor", "base_wall", "base_mono", "last_sync",
                 "lines", "bytes", "dropped", "fails", "salt", "tel_last", "tel_full_at", "page_last",
                 "page_full_at", "sessions", "end_ms", "why", "failed", "closing", "last_at", "last_due",
                 "kept")

    def __init__(self, fd, path, gen, wall_ms, mono, salt):
        self.fd, self.path, self.name, self.gen = fd, path, path.name, gen
        self.start_ms, self.anchor = wall_ms, mono
        self.base_wall, self.base_mono, self.last_sync = wall_ms, mono, mono
        self.lines = self.bytes = self.dropped = self.fails = 0
        self.salt = salt
        self.tel_last, self.tel_full_at = _NEVER, None
        self.page_last, self.page_full_at = {}, None
        self.sessions = []
        self.end_ms, self.why, self.failed = None, None, False
        self.closing, self.last_at, self.last_due, self.kept = None, mono, False, False

    def stamp(self, mono):
        return self.base_wall + (mono - self.base_mono) // 1_000_000, (mono - self.anchor) // 1_000_000


class Recorder:
    """See the module docstring. `data_dir` is the service's data folder (the recordings go in
    `<data_dir>/record`); `log` a logging.Logger (or anything with `warning`); `clock` the wall clock
    in seconds, `mono_ns` the monotonic clock in nanoseconds (both injected by tests)."""

    def __init__(self, data_dir, log, clock=time.time, mono_ns=time.monotonic_ns):
        self.data = Path(data_dir)
        self.folder = self.data / FOLDER
        self.log = log
        self._clock = clock
        self._mono_ns = mono_ns
        self._cv = threading.Condition(threading.Lock())
        self._q = collections.deque()
        self._overflow = 0                  # emits refused by the queue's bound since the writer last looked
        self._overflow_at = 0               # ... and the queue's length when the first of them came
        self._commands = 0                 # opens and closes queued since the writer last looked
        self._accept = False               # is a recording asked for (an open queued and not closed since)?
        self._gen = 0                       # opens asked for; a failed open or a bound refuses only its own
        self._stopping = False
        self._thread = None
        self._idle = False                  # the writer is in its untimed wait
        # Counted since the recorder was made (status):
        self._dropped = 0
        self._errors = 0
        self._refused = 0                   # fields (or whole emits) the writer's filters refused: not faults of the disk
        self._wakeups = 0
        # The writer's own:
        self._rec = None
        self._last = None
        self._index = None                  # name -> entry, read at the first open
        self._said = set()
        self._join_said = False
        self._base = None                   # the closing items a new recording starts from (None: last.json not read yet)
        self._closing_obj = None            # the closing object as last written (under self._cv)
        self._closing_written = None        # ... its `written`

    # -- the calls from any thread: each only enqueues ---------------------------------------------

    def emit(self, kind, mono_ns, fields):
        """One line for the open recording: `kind` a word of EMIT_KINDS, `mono_ns` the moment it
        stands for (time.monotonic_ns()'s clock), `fields` a dict the recorder may keep. Returns None;
        never blocks, never raises."""
        try:
            with self._cv:
                if not self._accept:
                    self._dropped += 1
                    return
                if len(self._q) >= RECORD_QUEUE:
                    if not self._overflow:
                        self._overflow_at = len(self._q)    # the drop line goes where the first was lost
                    self._overflow += 1
                    self._dropped += 1
                    return
                self._q.append(("e", kind, mono_ns, fields))
        except Exception:                                  # noqa: BLE001 - a recorder fault never reaches its caller
            self._tally(errors=1)

    def open(self, why, head_fields=None):
        """Ask for a new recording (the one open, if any, is closed first). `why` a few words for its
        `head` line, `head_fields` a dict of more (as the service's kinds take them). The anchor is
        this call's moment. Never blocks, never raises."""
        try:
            wall, mono = self._clock(), self._mono_ns()
            with self._cv:
                if self._stopping or len(self._q) >= RECORD_QUEUE + RECORD_COMMANDS:
                    self._errors += 1
                    return
                self._gen += 1
                self._accept = True
                self._q.append(("o", self._gen, why, head_fields, wall, mono))
                self._commands += 1
                if self._thread is None:
                    self._thread = threading.Thread(target=self._run, name="scdash-record", daemon=True)
                    self._thread.start()
                self._cv.notify()
        except Exception:                                  # noqa: BLE001
            self._tally(errors=1)

    def close(self, why):
        """End the open recording with an `end` line saying `why`. Emits after this call are not
        recorded. Never blocks, never raises."""
        try:
            mono = self._mono_ns()
            with self._cv:
                self._accept = False
                if self._thread is None:
                    return
                if len(self._q) >= RECORD_QUEUE + RECORD_COMMANDS:
                    self._errors += 1
                    return
                self._q.append(("c", self._gen, why, mono))
                self._commands += 1
                self._cv.notify()
        except Exception:                                  # noqa: BLE001
            self._tally(errors=1)

    def stop(self):
        """Ask the writer to end once it has run what is queued (a recording still open then is
        closed, "service stopped"). Nothing is taken after this call. Never blocks."""
        try:
            with self._cv:
                self._stopping = True
                self._accept = False
                self._cv.notify()
        except Exception:                                  # noqa: BLE001
            self._tally(errors=1)

    def join(self, timeout=RECORD_JOIN_SECONDS):
        """Wait at most `timeout` for the writer to end. True when it has (or never ran). A writer
        still alive then (a stalled disk) is left behind, said once in the log."""
        th = self._thread
        if th is None:
            return True
        th.join(timeout)
        if not th.is_alive():
            return True
        if not self._join_said:
            self._join_said = True
            self._say("the recorder's writer did not end within %s s; its recording is left without an end line",
                      ("%g" % timeout,))
        return False

    def status(self):
        """{open, file, lines, bytes, dropped, errors, refused, wakeups}: `file` the open recording's
        path (or the last one's), as a str (shown_path it before showing it); `lines` and `bytes` that
        recording's; `dropped` the entries lost since the recorder was made (the queue full, no
        recording to take them, past a bound, a failed write's lines); `errors` the faults since then
        (a call that raised, an open, a close or a command the queue refused, a failed open, write,
        fsync or index); `refused` the fields the filters refused (an emit of no known kind counts
        one), apart, so a steady mismatch between an emitter and the writer shows; each kind of either
        is said once in the log; `wakeups` the writer's returns from its wait; `closing_written` the
        `written` (UTC epoch ms) of the last closing state this recorder wrote to last.json, or None.
        No value of the closing state is in it."""
        with self._cv:
            rec = self._rec if self._rec is not None else self._last
            return {"open": self._rec is not None, "file": str(rec.path) if rec is not None else None,
                    "lines": rec.lines if rec is not None else 0, "bytes": rec.bytes if rec is not None else 0,
                    "dropped": self._dropped, "errors": self._errors, "refused": self._refused,
                    "wakeups": self._wakeups, "closing_written": self._closing_written}

    def closing(self):
        """The closing state's object (closing.Closing.as_dict's, the content of last.json) as this
        recorder last wrote it, or None. The writer makes a new object at each write and never changes
        one it handed over, so this is a plain hand-over. Never blocks for long, never raises."""
        try:
            with self._cv:
                return self._closing_obj
        except Exception:                                  # noqa: BLE001
            return None

    # -- the writer thread --------------------------------------------------------------------------

    def _run(self):
        next_beat = 0.0
        while True:
            with self._cv:
                if not self._stopping and not self._commands:
                    if self._rec is None:
                        if not self._q:
                            self._idle = True
                            self._cv.wait()                 # nothing open: no timeout, no wake-up
                            self._idle = False
                            self._wakeups += 1
                    else:
                        # A recording open: the emits wait for the beat (they do not wake the
                        # writer); an open, a close or the stop does.
                        wait = next_beat - time.monotonic()
                        if wait > 0:
                            self._cv.wait(wait)
                            self._wakeups += 1
                batch, self._q = self._q, collections.deque()
                overflow, self._overflow = self._overflow, 0
                overflow_at = self._overflow_at
                self._commands = 0
                stopping = self._stopping
            next_beat = time.monotonic() + RECORD_WRITE_SECONDS
            try:
                self._run_batch(batch, overflow, overflow_at)
                self._beat()
                if stopping:
                    with self._cv:
                        more = bool(self._q)
                    if not more:
                        self._close("service stopped", self._mono_ns())
                        return
            except Exception as e:                          # noqa: BLE001 - the writer never dies of a fault
                self._tally(errors=1)
                self._say_once("fault", "the recorder's writer met a fault (%s); the recording is closed",
                               (e.__class__.__name__,))
                self._abandon()
                if stopping:
                    return

    def _run_batch(self, batch, overflow, overflow_at=0):
        """Run one batch in order. Emits the queue's bound refused (`overflow` of them, the first
        when the queue held `overflow_at` entries) are said by one `drop` line at that place: after
        the emits queued before them, before an open or a close queued after (the recording they
        were meant for), stamped with the last emit's time before them."""
        buf = _Buf()
        last_mono = None
        for i, entry in enumerate(batch):
            if overflow and i == overflow_at:
                self._drop_line(buf, overflow, last_mono)
                overflow = 0
            op = entry[0]
            if op == "e":
                if isinstance(entry[2], int) and not isinstance(entry[2], bool):
                    last_mono = entry[2]
                if self._rec is None:
                    self._tally(dropped=1)
                    continue
                try:
                    line = self._line(entry[1], entry[2], entry[3])
                except Exception as e:                      # noqa: BLE001 - an emit that cannot be judged is lost alone
                    self._tally(errors=1, dropped=1)
                    self._say_once("judge:" + e.__class__.__name__, "the recorder could not judge an emit (%s); it is lost",
                                   (e.__class__.__name__,))
                    continue
                if line is not None:
                    self._add(buf, line, entry[2])
            elif op == "o":
                self._flush(buf)
                self._open(*entry[1:])
            elif op == "c":
                self._flush(buf)
                self._close(entry[2], entry[3])           # the queue keeps order: it is the open one's
        if overflow:
            self._drop_line(buf, overflow, last_mono)
        self._flush(buf)

    def _drop_line(self, buf, n, mono):
        """The `drop` line for `n` emits the queue's bound refused (already counted in `dropped`);
        nothing when no recording is open to take it."""
        rec = self._rec
        if rec is None:
            return
        if mono is None:
            mono = self._mono_ns()
        t, m = rec.stamp(mono)
        rec.dropped += n
        self._add(buf, {"t": t, "m": m, "k": "drop", "n": n, "why": "queue full"}, mono)

    def _beat(self):
        """A `sync` line when one is due; then last.json when due (T539 PLAN §5.5): at the first beat
        after a "game gone" mark, or every RECORD_LAST_SECONDS while the closing state changed (a
        write that failed is tried again then)."""
        rec = self._rec
        if rec is None:
            return
        mono = self._mono_ns()
        if mono - rec.last_sync >= RECORD_SYNC_SECONDS * 1_000_000_000:
            wall_ms = int(round(self._clock() * 1000))
            line = {"t": wall_ms, "m": (mono - rec.anchor) // 1_000_000, "k": "sync"}
            buf = _Buf()
            if self._add(buf, line, mono):
                self._flush(buf)
            rec.base_wall, rec.base_mono, rec.last_sync = wall_ms, mono, mono
        rec = self._rec
        if rec is None or rec.closing is None:
            return
        if rec.last_due or (mono - rec.last_at >= RECORD_LAST_SECONDS * 1_000_000_000 and rec.closing.changed):
            rec.last_at = mono
            rec.last_due = not self._save_last(rec)

    # -- lines --------------------------------------------------------------------------------------

    def _line(self, kind, mono, fields):
        rec = self._rec
        faults = [0]
        if not isinstance(kind, str) or kind not in EMIT_KINDS or not isinstance(mono, int) or isinstance(mono, bool):
            self._tally(dropped=1)
            self._refused_fields("emit", 1)
            return None
        t, m = rec.stamp(mono)
        line = {"t": t, "m": m, "k": kind}
        if kind == "tel":
            body = self._tel(rec, mono, fields, faults)
        elif kind == "page":
            body = self._page_line(rec, mono, fields, faults)
        elif kind in RIG_FIELDS:
            body = _rig(kind, fields, faults)
            if kind == "drop":
                n = body.get("n")
                rec.dropped += n if isinstance(n, int) else 0
        else:
            body = _generic(fields, faults)
            if kind == "log" and body.get("what") == "session" and isinstance(body.get("first"), str) \
                    and len(rec.sessions) < MAX_SESSIONS and body["first"] not in rec.sessions:
                rec.sessions.append(body["first"])
        self._refused_fields(kind, faults[0])
        if body is None:
            return None
        line.update(body)
        return line

    def _tel(self, rec, mono, fields, faults):
        if not isinstance(fields, dict):
            faults[0] += 1
            return None
        faults[0] += sum(1 for k in fields if k not in ("r", "o"))
        r = fields.get("r")
        if r is not None and not isinstance(r, dict):
            faults[0] += 1
            r = None
        o = fields.get("o")
        if o is not None and not isinstance(o, dict):
            faults[0] += 1
            o = None
        kept = keep_readings(r, rec.salt) if r is not None else None
        if kept is not None and o:
            for k, v in keep_other(o).items():        # `o.` names: never one of the table's
                kept[k] = v
        last = rec.tel_last
        if kept is None:
            if last is None:
                return None
            full = last is _NEVER
            rec.tel_last, rec.tel_full_at = None, (mono if full else rec.tel_full_at)
            return {"full": 1, "r": None} if full else {"r": None}
        due = rec.tel_full_at is None or mono - rec.tel_full_at >= RECORD_KEYFRAME_SECONDS * 1_000_000_000
        if last is _NEVER or last is None or due:
            rec.tel_last, rec.tel_full_at = dict(kept), mono
            return {"full": 1, "r": kept}
        changed = {}
        for k, v in kept.items():
            if k not in last:
                changed[k] = v
            elif k == TEL_SPEED:
                if _speed_moved(last[k], v):
                    changed[k] = v
            elif k in TEL_STEPS or (k.startswith(OTHER_PREFIX) and isinstance(v, float)
                                    and isinstance(last[k], float)):
                if _stepped_moved(k, last[k], v):     # against the value last written (rec.tel_last)
                    changed[k] = v
            elif last[k] != v or type(last[k]) is not type(v):
                changed[k] = v
        for k in last:
            if k not in kept:
                changed[k] = None
        if not changed:
            return None
        new = dict(last)
        for k, v in changed.items():
            if k in kept:
                new[k] = v
            else:
                new.pop(k, None)
        rec.tel_last = new
        return {"r": changed}

    def _page_line(self, rec, mono, fields, faults):
        clean = _page(fields, faults)
        last = rec.page_last
        merged = dict(last)
        changed = {}
        for k, v in clean.items():
            old = last.get(k, _MISSING)
            if isinstance(v, dict) and isinstance(old, dict):
                sub = {kk: vv for kk, vv in v.items() if kk not in old or old[kk] != vv
                       or type(old[kk]) is not type(vv)}
                sub.update({kk: None for kk in old if kk not in v})
                if sub:
                    changed[k] = sub
            elif old is _MISSING or old != v or type(old) is not type(v):
                changed[k] = v
            merged[k] = v
        rec.page_last = merged
        due = rec.page_full_at is None or mono - rec.page_full_at >= RECORD_KEYFRAME_SECONDS * 1_000_000_000
        if due and merged:
            rec.page_full_at = mono
            out = {"full": 1}
            out.update(merged)
            return out
        return changed or None

    def _encode(self, line):
        return (server.json_text(line, separators=(",", ":")) + "\n").encode("utf-8")

    def _add(self, buf, line, mono):
        """Put one line in the batch, or end the recording at a bound (False then: the batch is
        written first and nothing more of it is)."""
        rec = self._rec
        if rec is None:
            self._tally(dropped=1)
            return False
        data = self._encode(line)
        if (rec.lines + len(buf.items) + 2 > RECORD_MAX_LINES
                or rec.bytes + buf.size + len(data) + END_RESERVE > RECORD_MAX_BYTES):
            self._flush(buf)
            self._tally(dropped=1)
            rec.dropped += 1
            self._close("bound", mono)
            return False
        buf.items.append(data)
        buf.size += len(data)
        buf.lines.append(line)
        return True

    def _take(self, rec, lines):
        """The closing state takes the lines written (the dicts that were encoded, after the filters):
        nothing reaches it that is not in the recording. A fault here never touches the recording."""
        if rec.closing is None:
            return
        try:
            for line in lines:
                rec.closing.take(line)
                if line.get("k") == "svc" and line.get("what") == "game gone":
                    rec.last_due = True                 # last.json at the next beat
        except Exception as e:                          # noqa: BLE001
            self._tally(errors=1)
            self._say_once("closing:" + e.__class__.__name__, "the recorder: the closing state met a fault (%s)",
                           (e.__class__.__name__,))

    def _flush(self, buf):
        rec = self._rec
        items, buf.items, buf.size = buf.items, [], 0
        lines, buf.lines = buf.lines, []
        if rec is None or not items:
            return
        data = b"".join(items)
        n = len(items)
        if self._write(rec, data):
            rec.lines += n
            rec.bytes += len(data)
            rec.fails = 0
            self._take(rec, lines)
            return
        rec.dropped += n
        self._tally(dropped=n)
        rec.fails += 1
        if rec.fails >= RECORD_FAILED_WRITES:
            rec.failed = True
            self._say("the recorder: %d writes in a row failed; the recording is closed until the next run",
                      (RECORD_FAILED_WRITES,))
            self._close("write failed", self._mono_ns())

    def _write(self, rec, data):
        try:
            view = memoryview(data)
            while view:
                n = _os_write(rec.fd, view)
                if not n:
                    raise OSError("nothing written")
                view = view[n:]
            return True
        except OSError as e:
            self._tally(errors=1)
            self._say_once("write:" + e.__class__.__name__, "the recorder: a write failed (%s)", (e.__class__.__name__,))
            return False

    # -- opening and closing ------------------------------------------------------------------------

    def _refuse(self, gen):
        with self._cv:
            if self._gen == gen:
                self._accept = False

    def _open(self, gen, why, head_fields, wall, mono):
        from .service import link_on_the_way
        if self._rec is not None:
            self._close("reopened", mono)
        try:
            wall_ms = int(round(float(wall) * 1000))
        except (TypeError, ValueError, OverflowError):
            wall_ms = int(round(self._clock() * 1000))
        try:
            if link_on_the_way(self.data, self.folder, include_self=True) is not None:
                raise _Refused("data/%s is a junction or a link" % FOLDER)
            self.folder.mkdir(parents=True, exist_ok=True)
            if link_on_the_way(self.data, self.folder, include_self=True) is not None \
                    or not server._plain(self.folder, folder=True):
                raise _Refused("data/%s is a junction, a link or not a folder" % FOLDER)
            path, fd = self._create(wall_ms)
        except _Refused as e:
            self._tally(errors=1)
            self._say_once("refused:" + str(e), "the recorder: not recording, %s", (str(e),))
            self._refuse(gen)
            return
        except (OSError, ValueError, OverflowError) as e:
            self._tally(errors=1)
            self._say_once("open:" + e.__class__.__name__, "the recorder: a recording could not be opened (%s)",
                           (e.__class__.__name__,))
            self._refuse(gen)
            return
        rec = self._rec = _Rec(fd, path, gen, wall_ms, mono, os.urandom(16))
        self._start_closing(rec)
        faults = [0]
        head = {"t": wall_ms, "m": 0, "k": "head", "v": VERSION,
                "why": why if _scalar(why)[0] and isinstance(why, str) else "?"}
        if head["why"] == "?" and why != "?":
            faults[0] += 1
        for k, v in _generic(head_fields if head_fields is not None else {}, faults).items():
            if k not in head:
                head[k] = v
        head["tz"] = utc_offset(wall_ms)
        self._refused_fields("head", faults[0])
        buf = _Buf()
        if self._add(buf, head, mono):
            self._flush(buf)
        if self._rec is not rec:
            return
        self._index_put(rec)
        removed = self._rotate(rec.name)
        self._write_index(removed)

    def _create(self, wall_ms):
        """(path, fd) of a new recording: the first name of the pattern nothing holds yet."""
        for n in range(MAX_NAME_TRIES):
            path = self.folder / recording_name(wall_ms, n)
            if os.path.lexists(path):
                continue                                      # a file, a junction, a link: the next name
            try:
                fd = _os_open(str(path), OPEN_FLAGS, 0o644)
            except FileExistsError:
                continue
            try:
                if not (server._plain(path) and _same_file(os.fstat(fd), os.lstat(path))):
                    raise _Refused("its file is not a plain file")
            except BaseException:
                os.close(fd)
                raise
            return path, fd
        raise _Refused("no free name for a recording")

    def _close(self, why, mono):
        rec = self._rec
        if rec is None:
            return
        try:
            mono = int(mono)
        except (TypeError, ValueError):
            mono = self._mono_ns()
        t, m = rec.stamp(mono)
        if not rec.failed:
            end = {"t": t, "m": m, "k": "end", "why": why if isinstance(why, str) and _scalar(why)[0] else "?",
                   "lines": rec.lines, "bytes": rec.bytes, "dropped": rec.dropped}
            if self._write(rec, self._encode(end)):
                self._take(rec, (end,))
        try:
            os.fsync(rec.fd)
        except OSError as e:
            self._tally(errors=1)
            self._say_once("fsync:" + e.__class__.__name__, "the recorder: a recording could not be flushed (%s)",
                           (e.__class__.__name__,))
        try:
            os.close(rec.fd)
        except OSError as e:
            self._tally(errors=1)
            self._say_once("fclose:" + e.__class__.__name__, "the recorder: a recording could not be closed (%s)",
                           (e.__class__.__name__,))
        rec.end_ms, rec.why = t, (why if isinstance(why, str) and _scalar(why)[0] else "?")
        with self._cv:
            self._rec, self._last = None, rec
        self._refuse(rec.gen)
        self._index_put(rec)
        self._write_index(())
        self._end_closing(rec)

    def _abandon(self):
        """After a fault: the file closed as it is (no end line), the recording refused, its closing
        state kept as it stands."""
        rec = self._rec
        if rec is None:
            return
        try:
            os.close(rec.fd)
        except OSError:
            pass
        rec.why = "fault"
        with self._cv:
            self._rec, self._last = None, rec
        self._refuse(rec.gen)
        try:
            self._end_closing(rec)
        except Exception:                                   # noqa: BLE001 - the writer goes on
            self._tally(errors=1)

    # -- the closing state (T539 PLAN §5.4, §5.5) ---------------------------------------------------

    def _closing_path(self, name):
        return self.folder / name

    def _start_closing(self, rec):
        """A new recording's closing state: from the items of last.json at the first open (the line
        of a recording the service died in appended to closings.jsonl first), else from the items of
        the recording before."""
        try:
            from . import closing as closinglib
            if self._base is None:
                items, recording, obj = self._read_last()
                self._base = items
                if RECORD_CLOSINGS and isinstance(recording, dict) and recording.get("end") is None \
                        and recording.get("name") is not None:
                    written = obj.get("written") if isinstance(obj, dict) else None
                    written = written if _count(written) else None
                    if not self._closing_kept(recording["name"], written):
                        self._append_closing({"v": closinglib.VERSION, "written": written,
                                              "recording": recording, "items": items})
            rec.closing = closinglib.Closing(dict(self._base))
            rec.closing.set_name(rec.name)
        except Exception as e:                          # noqa: BLE001 - recorded without a closing state
            rec.closing = None
            self._tally(errors=1)
            self._say_once("closing:" + e.__class__.__name__, "the recorder: the closing state met a fault (%s)",
                           (e.__class__.__name__,))

    def _closing_kept(self, name, written):
        """True when closings.jsonl's last line is already the closing line of recording `name` as last
        written at `written`: a service that died again before last.json was written anew appends the
        line of the recording it died in once, not at every start (review K1, finding F5). Reads only
        the file's tail (a closing line is never larger than last.json), never through a link."""
        from .service import link_on_the_way
        path = self._closing_path(CLOSINGS)
        if link_on_the_way(self.data, path, include_self=True) is not None:
            return False
        try:
            if not os.path.lexists(path) or not server._plain(path):
                return False
            with open(path, "rb") as f:
                size = f.seek(0, os.SEEK_END)
                f.seek(max(0, size - (LAST_MAX_BYTES + 2)))
                tail = f.read(LAST_MAX_BYTES + 2)
        except OSError:
            return False
        try:
            obj = json.loads(tail.rstrip(b"\n").rsplit(b"\n", 1)[-1].decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return False
        recording = obj.get("recording") if isinstance(obj, dict) else None
        return isinstance(recording, dict) and recording.get("name") == name and obj.get("written") == written

    def _end_closing(self, rec):
        """At a recording's end (after its `end` line): its line in closings.jsonl, then last.json; its
        items are what the next recording starts from."""
        if rec.closing is None or rec.kept:
            return
        rec.kept = True
        try:
            self._base = rec.closing.items()
        except Exception:                               # noqa: BLE001
            self._tally(errors=1)
        self._save_last(rec, closings=RECORD_CLOSINGS)

    def _read_last(self):
        """(items, recording, obj) of data/record/last.json as closing.load judges it: never through a
        link, a plain file, at most LAST_MAX_BYTES; ({}, None, None) for anything else."""
        from . import closing as closinglib
        from .service import link_on_the_way
        path = self._closing_path(LAST)
        if link_on_the_way(self.data, path, include_self=True) is not None:
            return {}, None, None
        try:
            if not os.path.lexists(path) or not server._plain(path):
                return {}, None, None
            with open(path, "rb") as f:
                data = f.read(LAST_MAX_BYTES + 1)
        except OSError:
            return {}, None, None
        if len(data) > LAST_MAX_BYTES:
            return {}, None, None
        try:
            obj = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return {}, None, None
        items, recording = closinglib.load(obj)
        return (items if isinstance(items, dict) else {}), recording, obj

    def _save_last(self, rec, closings=False):
        """last.json (and with `closings`, first, the recording's line in closings.jsonl) from `rec`'s
        closing state. True when last.json was written. A failure is counted, said once, and closes
        nothing."""
        try:
            wall_ms = int(round(self._clock() * 1000))
            obj = rec.closing.as_dict(wall_ms)
        except Exception as e:                          # noqa: BLE001
            self._tally(errors=1)
            self._say_once("closing:" + e.__class__.__name__, "the recorder: the closing state met a fault (%s)",
                           (e.__class__.__name__,))
            return False
        if closings:
            self._append_closing(obj)
        from .service import atomic_write, link_on_the_way
        path = self._closing_path(LAST)
        if link_on_the_way(self.data, path, include_self=True) is not None:
            self._tally(errors=1)
            self._say_once("last-link", "the recorder: %s/%s is a junction or a link; the closing state is not written",
                           ("data/" + FOLDER, LAST))
            return False
        try:
            atomic_write(path, server.json_text(obj, separators=(",", ":")) + "\n")
        except (OSError, ValueError, TypeError) as e:
            self._tally(errors=1)
            self._say_once("last:" + e.__class__.__name__, "the recorder: the closing state could not be written (%s)",
                           (e.__class__.__name__,))
            return False
        with self._cv:
            self._closing_obj = obj
            self._closing_written = obj.get("written") if isinstance(obj, dict) else None
        return True

    def _append_closing(self, obj):
        """One line in closings.jsonl: `obj` with its items cut to those at or after its recording's
        start (what that recording itself saw). Opened as a recording is (O_APPEND, a plain file, the
        same file as its name, never through a link); cut first when the file and the line together
        would be over CLOSINGS_MAX_BYTES (`_cut_closings`), so the file never ends over the readers'
        limit (review K1, finding F3); a line that alone is over it is not kept. A failure is counted
        and said once."""
        from .service import link_on_the_way
        path = self._closing_path(CLOSINGS)
        try:
            recording = obj.get("recording") if isinstance(obj.get("recording"), dict) else {}
            start = recording.get("start")
            items = obj.get("items") if isinstance(obj.get("items"), dict) else {}
            if isinstance(start, int) and not isinstance(start, bool):
                items = {k: e for k, e in items.items()
                         if isinstance(e, dict) and isinstance(e.get("t"), int) and e["t"] >= start}
            line = dict(obj, items=dict(sorted(items.items())))
            data = (server.json_text(line, separators=(",", ":")) + "\n").encode("utf-8")
            if len(data) > CLOSINGS_MAX_BYTES:
                raise ValueError("a closing line over the file's limit")
            if link_on_the_way(self.data, path, include_self=True) is not None:
                raise _Refused("is a junction or a link")
            self._cut_closings(path, len(data))
            fd = _os_open(str(path), APPEND_FLAGS, 0o644)
            try:
                if not (server._plain(path) and _same_file(os.fstat(fd), os.lstat(path))):
                    raise _Refused("is not a plain file")
                view = memoryview(data)
                while view:
                    n = _os_write(fd, view)
                    if not n:
                        raise OSError("nothing written")
                    view = view[n:]
            finally:
                os.close(fd)
        except _Refused as e:
            self._tally(errors=1)
            self._say_once("closings-refused", "the recorder: %s/%s %s; no closing line is kept",
                           ("data/" + FOLDER, CLOSINGS, str(e)))
        except Exception as e:                          # noqa: BLE001
            self._tally(errors=1)
            self._say_once("closings:" + e.__class__.__name__, "the recorder: a closing line could not be kept (%s)",
                           (e.__class__.__name__,))

    def _cut_closings(self, path, incoming=0):
        """closings.jsonl that with `incoming` more bytes would be over CLOSINGS_MAX_BYTES: its newest
        half (by lines) written back, less its oldest lines while the new line would still not fit."""
        from .service import atomic_write
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return
        if _is_link(st) or not stat.S_ISREG(st.st_mode):
            raise _Refused("is not a plain file")
        if st.st_size + incoming <= CLOSINGS_MAX_BYTES:
            return
        with open(path, "rb") as f:
            lines = f.read(st.st_size).splitlines(keepends=True)
        if lines and not lines[-1].endswith(b"\n"):
            lines[-1] += b"\n"
        keep = lines[len(lines) - len(lines) // 2:]
        size, first = sum(len(x) for x in keep), 0
        while first < len(keep) and size + incoming > CLOSINGS_MAX_BYTES:
            size -= len(keep[first])
            first += 1
        atomic_write(path, b"".join(keep[first:]))

    # -- the index and the rotation -----------------------------------------------------------------

    def _index_path(self):
        return self.folder / INDEX

    def _load_index(self):
        from .service import link_on_the_way
        self._index = {}
        path = self._index_path()
        if link_on_the_way(self.data, path, include_self=True) is not None:
            return
        try:
            with open(path, "rb") as f:
                data = f.read(INDEX_MAX_BYTES + 1)
        except OSError:
            return
        if len(data) > INDEX_MAX_BYTES:
            return
        try:
            obj = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return
        items = obj.get("recordings") if isinstance(obj, dict) else None
        for e in items if isinstance(items, list) else ():
            entry = self._entry_from(e)
            if entry is not None:
                self._index[entry["name"]] = entry

    @staticmethod
    def _entry_from(e):
        """An index entry read back: only its own fields, each of its shape."""
        if not isinstance(e, dict) or not isinstance(e.get("name"), str) or name_key(e["name"]) is None:
            return None
        out = {"name": e["name"]}
        for k in ("start", "end", "lines", "bytes", "dropped"):
            v = e.get(k)
            out[k] = v if _count(v) else None
        why = e.get("why")
        out["why"] = why if isinstance(why, str) and WORD_RE.fullmatch(why) else None
        s = e.get("sessions")
        out["sessions"] = [x for x in s[:MAX_SESSIONS] if isinstance(x, str) and WORD_RE.fullmatch(x)] \
            if isinstance(s, list) else []
        return out

    def _index_put(self, rec):
        if self._index is None:
            self._load_index()
        self._index[rec.name] = {"name": rec.name, "start": rec.start_ms, "end": rec.end_ms, "lines": rec.lines,
                                 "bytes": rec.bytes, "dropped": rec.dropped, "why": rec.why,
                                 "sessions": list(rec.sessions)}

    def _listing(self):
        """[(name, size, mtime)] of the recordings in the folder: plain files of the pattern."""
        out = []
        try:
            names = os.listdir(self.folder)
        except OSError:
            return None
        for name in names:
            if name_key(name) is None:
                continue
            try:
                st = os.lstat(self.folder / name)
            except OSError:
                continue
            if _is_link(st) or not stat.S_ISREG(st.st_mode):
                continue
            out.append((name, st.st_size, st.st_mtime))
        out.sort(key=lambda e: name_key(e[0]))
        return out

    def _rotate(self, open_name):
        """Remove what the bounds in all say (module docstring). Returns the names removed."""
        from .service import link_on_the_way
        removed = []
        if link_on_the_way(self.data, self.folder, include_self=True) is not None:
            return removed
        listing = self._listing()
        if listing is None:
            return removed
        now = self._clock()
        keep = []
        for name, size, mtime in listing:
            if name != open_name and now - mtime > RECORD_MAX_AGE_DAYS * 86400 and self._remove(name):
                removed.append(name)
                continue
            keep.append((name, size, mtime))
        total = sum(e[1] for e in keep)
        i = 0
        while (len(keep) > RECORD_KEEP or total > RECORD_MAX_TOTAL) and i < len(keep):
            name, size, _ = keep[i]
            if name != open_name and self._remove(name):
                removed.append(name)
                total -= size
                del keep[i]
            else:
                i += 1                                          # the open one, or held: the next oldest
        return removed

    def _remove(self, name):
        path = self.folder / name
        try:
            st = os.lstat(path)
            if _is_link(st) or not stat.S_ISREG(st.st_mode):
                return False
            os.remove(path)                                     # removes the name; never follows one
            return True
        except OSError:
            return False                                        # held by a reader: tried again next open

    def _write_index(self, removed):
        from .service import atomic_write, link_on_the_way
        if self._index is None:
            self._load_index()
        for name in removed:
            self._index.pop(name, None)
        listing = self._listing()
        if listing is not None:
            on_disk = {e[0] for e in listing}
            for name in list(self._index):
                if name not in on_disk:
                    del self._index[name]
            for name in on_disk:
                if name not in self._index:
                    self._index[name] = {"name": name, "start": name_key(name)[0], "end": None, "lines": None,
                                         "bytes": None, "dropped": None, "why": None, "sessions": []}
        entries = sorted(self._index.values(), key=lambda e: name_key(e["name"]))
        path = self._index_path()
        if link_on_the_way(self.data, path, include_self=True) is not None:
            self._tally(errors=1)
            self._say_once("index-link", "the recorder: %s/%s is a junction or a link; the index is not written",
                           ("data/" + FOLDER, INDEX))
            return
        try:
            atomic_write(path, server.json_text({"v": VERSION, "recordings": entries}, indent=1) + "\n")
        except OSError as e:
            self._tally(errors=1)
            self._say_once("index:" + e.__class__.__name__, "the recorder: the index could not be written (%s)",
                           (e.__class__.__name__,))

    # -- the counters and the log -------------------------------------------------------------------

    def _tally(self, dropped=0, errors=0, refused=0):
        """Add to `status()`'s counters under the lock the emits take theirs under (never called with
        it held; a line with nothing to add takes no lock)."""
        if not (dropped or errors or refused):
            return
        try:
            with self._cv:
                self._dropped += dropped
                self._errors += errors
                self._refused += refused
        except Exception:                                   # noqa: BLE001
            pass

    def _refused_fields(self, kind, n):
        """`n` fields of a `kind` line refused by the filters: counted in `refused`, said once a kind."""
        if not n:
            return
        self._tally(refused=n)
        self._say_once("refused:" + kind, "the recorder refused a field of a line of kind %s (later ones of this kind are "
                       "only counted: status refused)", (kind,))

    def _say(self, fmt, args=()):
        try:
            self.log.warning(fmt, *args)
        except Exception:                                   # noqa: BLE001
            pass

    def _say_once(self, key, fmt, args=()):
        if key in self._said or len(self._said) > 100:
            return
        self._said.add(key)
        self._say(fmt, args)


class _Refused(Exception):
    """An open the folder's rules refuse."""
