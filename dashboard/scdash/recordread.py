"""The session recorder's reader (stage R4 of T220's design): `scdash.py record`.

Reads the recordings `recorder.py` writes under `data/record/` (DESIGN §4.2: one JSON-lines file per
run of the game), the matching `Game.log` through `timeline.run` cut to a whitelist, and the Game Bar
captures' names, and prints the merged timeline (`render_text`), the list (`render_list`) or the same
as data (`as_json`). The checks and the controls' verdicts are `recordcheck.py`'s. Read only: nothing
here writes anywhere, and the output goes to the console alone.

**Time** (DESIGN §4.3). Every line has `t` (UTC ms, stamped by the writer from the latest `sync`) and
`m` (ms on the recording's monotonic clock). The reader orders the lines and measures every duration
(a hold, a check's window) by `m`, never by `t`, and shows each line at `m` plus the offset of the
latest `sync` at or before it: a `sync` whose wall time disagrees with the running offset by more than
STEP_MS is a step of the PC's clock, said as a problem and as an SVC line, and the times after it are
re-based. A log entry or a capture, timed by the wall clock, is placed on the recording's clock through
the segment whose wall range holds it: a log's entries in their order, so that a step back of the clock
under them is followed (`Recording.place`), a capture by the first epoch that holds it (`Recording.to_m`).
Lengths are on the recording's clock too (`length_ms`), and a capture is inside a recording when a
segment's wall range holds it (`covers`).

**What a file can be.** A torn last line (a cut write), lines that are not JSON, and lines whose values
are not of the type their kind's lines have (`SHAPES`; an int beyond 2**53, a float that is not finite or
nesting deeper than DEPTH_MAX makes a line unreadable too) are skipped and said, never fatal; a file with
no `end` line is open when its last line (in file order) is at most OPEN_FRESH_S old, not in the future,
and the index does not have it closed (the writer's `sync` every 60 s while open: T278, T299), else it was cut short (a crash, a power loss, a writer left on a stalled disk, or a write that
failed: the index's `why` then says "write failed" or "fault", printed only when it is one of the
writer's words, `INDEX_WHYS`, else as "other"), and an axis span or a
mute still open at a `lost`, at the next `found` of its device or at the file's end is cut (T239 note
6): no end position, no unmute count. A release with no press is said, unless its button was in the
device's `held` line (a maintained switch leaving its position).

**Privacy** (DESIGN §5). From the log only `LOG_FIELDS`' kinds and fields: never a handle, a shard, an
address, a session id, a location code, an id or a text. A capture's title is printed only when it is
"Star Citizen" or the dashboard window's own title, else "another window", and its file name only
then; folders are shown as `%USERPROFILE%\\...` (`service.shown_path`). Every text printed goes
through `words.clean_text`.
"""
import bisect
import json
import math
import os
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from . import alerts, config, guildjobs, pipeline, recorder, rules
from .words import clean_text

STEP_MS = 1000                      # a sync whose wall offset moved more than this: the PC's clock stepped
CAPTURE_SLACK_S = 120               # a capture's file time this far from its name's time is said
CAPTURE_PRESSES_S = 10              # a capture shows the presses of the 10 s before it
CAPTURE_LOG_S = 30                  # ... and the log entries within 30 s
SPEED_SHOWN = 5.0                   # TEL shows a speed move of 5 m/s or more (or to or from 0) unless --all
# The readings a TEL line shows without --all (plan T539 §5.6): the names the writer kept before that plan
# (`recorder.TEL_KEPT` at f3ab418), fixed here, so that a timeline pasted as evidence holds no balance and
# none of the stream's other numbers unless asked for. --all and --json show every name.
TEL_SHOWN = frozenset((
    "boost_critical", "boost_engaged", "boost_reserves_frac", "coupled", "crew_role", "decoys", "doors_locked",
    "doors_open", "esp", "fuel_hydrogen_frac", "fuel_quantum_frac", "g_safe", "gear", "in_vehicle", "landed",
    "light_amplification", "lights_on", "locomotion", "master_mode", "master_mode_spooled", "noise",
    "power_engines", "power_powerplants", "power_shield_emitters", "power_shield_generators", "power_weapons",
    "shield_faces", "shield_level", "speed_limiter", "speed_mps", "vehicle_class", "vehicle_type", "vtol",
    "warn_cool", "warn_hit", "warn_misl", "warn_prox", "warn_pwr", "warn_qdrv", "warn_radr", "warn_shld",
    "warn_thr", "warn_wpn", "weapon_preset"))
TEXT_MAX = 120
CHECK_LINES = 8                     # `record --checks` prints this many evidence lines of an item, then says how many more
LOG_SLACK_MS = 60_000               # by time, a log session that ended this long before the recording still counts
OPEN_FRESH_S = 2 * recorder.RECORD_SYNC_SECONDS + 30   # no end line, last line this recent: open (T278, fault C)
VIDEOS_ID = "18989B1D-99B5-455B-841C-AB7C74E4DDFC"   # FOLDERID_Videos
CAPTURE_RE = re.compile(r"(?P<title>.*?) +(?P<mo>\d{1,2})_(?P<d>\d{1,2})_(?P<y>\d{4}) "
                        r"(?P<h>\d{1,2})_(?P<mi>\d{2})_(?P<s>\d{2}) (?P<ap>AM|PM)\.(?P<ext>png|jxr)", re.I)
TITLES = ("Star Citizen", "SC Dashboard")     # printed as they are; any other title is "another window"
DEVICE_OF = {"js1": "AB6", "js2": "MTQ"}
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,64}")
NUM_MAX = 1 << 53                   # an int beyond this, or a float that is not finite, makes a line unreadable
DEPTH_MAX = 4                       # ... and so does nesting deeper than this

# The words the writer puts in an index entry's `why` (recorder.py's closes and its fault, R3's closes):
# a cut-short file's problem prints only these, anything else as "other".
INDEX_WHYS = ("fault", "write failed", "bound", "reopened", "service stopped", "tail over", "game appeared",
              "switched off")

UNIVERSE = "universe clock"                           # plan T1108 R12
# The `svc` words the reader knows (R3 emits them; DOCS.md lists them for the lead): their lines are
# printed with their fields (`_svc_text`). Any other word is printed alone, without its fields (the
# writer lets only short ASCII words through).
SVC_WORDS = ("game appeared", "game gone", "service started", "service stopped", "rig", "stream",
             "setting", "actions", "keys", "window opened", "window close asked", "window close held",
             "window closed", "launcher gone", "launcher post", "terminal on", "terminal off",
             "window minimized", "window covered", "window shown", "window brought back",   # T1243: window.WATCH_MARKS
             "window left down",
             "terminal started", "terminal ended",
             "pin set", "pin cleared",                # stage RC1 (ruling U127): the pin route's marks, no field
             UNIVERSE)

# The log's whitelist (DESIGN §7): kind -> the fields kept, each judged by `_log_field`.
CONTRACT_KINDS = ("contract_accepted", "contract_complete", "contract_failed", "contract_withdrawn",
                  "objective_new", "objective_complete", "objective_failed", "objective_withdrawn",
                  "mission_ended", "mission_marker", "reward")
ALERT_KINDS = ("incapacitated", "emergency_services", "injury", "crimestat", "crime_committed",
               "crime_against_you", "fined", "impounded", "monitored_down", "hangar_queue", "hangar_ready",
               "refinery_done", "quantum_obstructed", "thrown_out")
LOG_FIELDS = {"session_start": ("build",), "joystick": ("index", "device"), "profile_loaded": ("profile",),
              "stream_announced": (), "spawned": (), "quantum_target": ("vehicle_class",), "route_start": (),
              "quantum_arrived": ("vehicle_class",), "seat_left": ("vehicle_class",), "ship_retrieved": (),
              "vehicle_destroyed": ("vehicle_class",), "fatal_collision": ("vehicle_class", "player_pilot"),
              "quit": ()}
LOG_FIELDS.update({k: () for k in CONTRACT_KINDS + ALERT_KINDS})

# Stage RC1 part R (checks K1 to K7): what the checks read of the log. Each field is a bool, a word of
# a fixed list or a small number, read from the event and from the state just before and just after it
# was applied (`_FactReader`); never an id, a title, a handle, an amount or a place.
#   `new` on an accept: the number of active contracts rose by one (a re-accept raises nothing).
#   On an end line (the HUD notice, `<EndMission>`, the MissionEnded push, the player-left line): `ends`, the active count fell
#   by one on this line; `end`, the contract's end word after it (views.END_WORDS's, else "other");
#   and on the line that ended it, `lines`, the families of end line that came for that contract in the
#   whole log (END_FAMILY's words, in order of their first line; grouped in memory by mission id).
#   `cargo` on an objective notice or push: the contract's view is "cargo"; `up` on an objective
#   complete notice: it completed an objective still open (a push may have done it first).
#   On a push: `state`, its state word (PUSH_STATES', else "other"); on an objective push `notice`:
#   "open" when a notice named that objective and it is still open (the push completes it), "done" when
#   a notice named it and it is no longer open, "none" when no notice named it.
#   On `vehicle_destroyed`: `by_user`, this line raised the tally's kill side (the state's own test:
#   its destroyed or crippled count rose); `own`, the vehicle is the user's (the state's own test,
#   read before the line); `level`, the level it went to (0 to 9, else null); `reason`, the line's
#   reason word (REASONS, else "other").
OBJECTIVE_KINDS = ("objective_new", "objective_complete", "objective_failed", "objective_withdrawn")
END_FAMILY = {"contract_complete": "notice", "contract_failed": "notice", "contract_withdrawn": "notice",
              "mission_ended": "end_mission", "mission_ended_push": "push",
              "mission_left": "left"}
END_WORD = {"complete": "Complete", "failed": "Failed", "abandoned": "Abandoned", "withdrawn": "Withdrawn"}
PUSH_STATES = {"MISSION_OBJECTIVE_STATE_COMPLETED": "completed", "MISSION_OBJECTIVE_STATE_INPROGRESS": "in progress",
               "MISSION_STATE_COMPLETED": "completed"}
REASONS = ("Combat", "Collision", "SelfDestruct", "GameRules", "Ejection")
FACT_FIELDS = ("new", "ends", "end", "lines", "cargo", "up", "state", "notice", "by_user", "own", "level", "reason")
MAX_END_LINES = 8                   # end lines remembered for one contract
MAX_END_MISSIONS = 4096             # contracts whose end lines are remembered (memory only)
LOG_FIELDS["contract_accepted"] = ("new",)
LOG_FIELDS.update({k: ("ends", "end", "lines") for k in END_FAMILY})
LOG_FIELDS["mission_ended_push"] = ("state", "ends", "end", "lines")
LOG_FIELDS.update({k: ("cargo",) for k in OBJECTIVE_KINDS})
LOG_FIELDS["objective_complete"] = ("cargo", "up")
LOG_FIELDS["objective_upserted"] = ("state", "notice", "cargo")
LOG_FIELDS.update({"commodity_buy": (), "commodity_sell": ()})
LOG_FIELDS["vehicle_destroyed"] = ("vehicle_class", "by_user", "own", "level", "reason")
# Log kinds the plain `record` printout leaves out (the lead's ruling on review T591 G1): the objective
# pushes, 1,356 lines over the 48 recordings on this PC on Dec 10 (T596). They stay in `entries`
# (`--json`) and in the checks' log (`--checks` evidence).
PLAIN_HIDDEN = ("objective_upserted",)

# Stage RC2 (checks K8 to K15): what the checks read of the log beyond RC1's fields.
# One new kind, the ship channel's joined notice, with `own` (the state's own test: the channel's owner
# is the user); the ship's name and the owner are never kept. The other facts are read as RC1's are
# (from the state just before and just after the event), but go only into the checks' own log
# (`log_read`'s third value, which `_context` merges into `Context.log`), not into `log_entries`, `--json`
# or the plain printout: RC1's entries stay exactly as they were (T599, option b):
#   `reason` on an <EndMission> line: "timeout" when its Reason[...] text is one of TIMEOUT_REASONS,
#   "other" for any other text, null with none; never the text. `since_s`: whole seconds of event time
#   from that contract's accept to this line, null when the log has no accept for it. `record`: the
#   contract's row was found in briefs.json by its internal name (held in memory only, never printed);
#   `deadline`: that row's figure as the records hold it, with no unit.
#   `first_ms` on an accept that raised the count: ms of event time to that contract's first objective
#   notice, null when none followed in the log.
#   `was` and `tracker` on an accept, an end line, an objective notice or push: rule `contracts`'s own
#   condition (rules._tracker; no pin, the log holds none) on the reader's state before and after the
#   event. `worked` on an objective notice or push: the view word (rules._contract_kind) of the contract
#   whose `worked_t` the event set (the state's own test, state._worked), else null.
#   `listed` on `vehicle_destroyed`: when the leading contract before the line (rules.leading, no pin)
#   has an encounter with `classes` in briefs.json, whether the destroyed class is in one of the
#   groups' lists, else null; `lists`, how many groups have one.
#   `alert` on a law notice (LAW_KINDS): the "kind:level" word of the alert it raised, as the page's
#   `alerts` hold it (alerts.EVENT_ALERTS), null when it raised none (a CrimeStat decrease).
# K9 reads two logs: the mission ids held at the end of the log before (`held_at_end`, memory only) and,
# in the recording's own, when and how each was first named again (`again`: times and AGAIN_HOW's words).
# Which Reason[...] text the game prints for a time-out is not seen in a log yet: the
# candidates are the game's own end-reason strings for one [game: global.ini of build 4.10.201, read
# 2026-12-10 with tools/gamedata.py's reader, T599].
TIMEOUT_REASONS = ("Delivery Window Expired",   # haulcargo_fail_timeout: a haul's MissionDeadline
                   "Time expired")              # hexpenetrator_incursion_failure_outoftime: the one other end
LAW_KINDS = ("crimestat", "crime_committed", "crime_against_you", "fined", "impounded")
VIEW_WORDS = ("combat", "cargo", "mission", "mining", "salvage")
LOG_FIELDS["channel_joined"] = ("own",)
K_FIELDS = {"contract_accepted": ("first_ms", "was", "tracker"), "vehicle_destroyed": ("listed", "lists")}
K_FIELDS.update({k: ("was", "tracker") for k in END_FAMILY})
K_FIELDS["mission_ended"] = ("reason", "since_s", "record", "deadline", "was", "tracker")
K_FIELDS.update({k: ("was", "tracker", "worked") for k in OBJECTIVE_KINDS + ("objective_upserted",)})
K_FIELDS.update({k: ("alert",) for k in LAW_KINDS})
AGAIN_HOW = {"contract_accepted": "accepted anew", "objective_upserted": "an objective push", "mission_marker": "a marker line"}
AGAIN_HOW.update({k: "an objective notice" for k in OBJECTIVE_KINDS})
AGAIN_HOW.update({k: "an end line" for k in END_FAMILY})
BRIEFS = config.REFERENCE_DIR / "briefs.json"


# ---------------------------------------------------------------------------- finding recordings

def record_dir(data_dir):
    return Path(data_dir) / recorder.FOLDER


def recordings(data_dir):
    """Every recording's path, oldest first (by the UTC time in its name)."""
    d = record_dir(data_dir)
    if not d.is_dir():
        return []
    names = [n for n in os.listdir(d) if recorder.NAME_RE.fullmatch(n)]
    return [d / n for n in sorted(names, key=recorder.name_key)]


def find_recording(arg, data_dir):
    """`arg`: a recording's name or a piece of it; None for the newest. SystemExit when none or more
    than one matches."""
    paths = recordings(data_dir)
    if not paths:
        raise SystemExit("No recordings in %s" % shown(record_dir(data_dir)))
    if arg is None:
        return paths[-1]
    exact = [p for p in paths if arg in (p.name, p.stem)]
    if exact:
        return exact[0]                       # "run-X" picks run-X.jsonl, though run-X-1.jsonl holds it too
    hits = [p for p in paths if arg in p.name]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise SystemExit("More than one recording matches %r:\n  %s" % (arg, "\n  ".join(p.name for p in hits)))
    raise SystemExit("No recording matches %r" % arg)


def read_index(data_dir):
    """index.json's entries by name ({} when it cannot be read): only the `why` and `end` are used."""
    p = record_dir(data_dir) / recorder.INDEX
    try:
        if p.is_symlink() or p.stat().st_size > recorder.INDEX_MAX_BYTES:
            return {}
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for e in (doc.get("recordings") if isinstance(doc, dict) else None) or []:
        if isinstance(e, dict) and isinstance(e.get("name"), str):
            out[e["name"]] = e
    return out


def shown(path):
    from .service import shown_path
    return shown_path(path)


# ---------------------------------------------------------------------------- loading one recording

class Recording:
    """One recording read whole: its lines in `m` order, the series the checks walk, and what was
    wrong with the file (`problems`)."""

    def __init__(self, path, why=None, now=None, closed=False):
        self.path = Path(path)
        self.name = self.path.name
        self.head = None
        self.end = None
        self.lines = []
        self.problems = []
        self.steps = []                       # (m, delta_ms) of each clock step
        self.index_why = why
        self.open = False                     # still being written (T278, fault C): see _read
        self._now = time.time() if now is None else now
        self._closed = closed
        self._read()
        self._segments()
        self._build()

    # -- the file
    def _read(self):
        raw = self.path.read_bytes()
        pieces = raw.split(b"\n")
        last = pieces.pop()                   # b"" when the file ends with a line end
        bad, first_bad, odd, first_odd = 0, None, 0, None
        rows = []
        for i, piece in enumerate(pieces + ([last] if last else [])):
            torn = bool(last) and i == len(pieces)
            line, fault = _parse(piece)
            if line is None:
                if torn and fault == "json":
                    self.problems.append("the last line is cut short (%d bytes): skipped" % len(piece))
                elif fault == "shape":
                    odd += 1
                    first_odd = first_odd or i + 1
                elif piece.strip():
                    bad += 1
                    first_bad = first_bad or i + 1
                continue
            if torn:
                self.problems.append("the last line has no line end")
            rows.append((line["m"], i, line))
        if bad:
            self.problems.append("%d unreadable line%s skipped (the first is line %d)" % (bad, "s"[:bad != 1], first_bad))
        if odd:
            self.problems.append("%d line%s with values of an unexpected type or size skipped (the first is line %d)"
                                 % (odd, "s"[:odd != 1], first_odd))
        rows.sort(key=lambda r: (r[0], r[1]))
        self.lines = [r[2] for r in rows]
        heads = [x for x in self.lines if x["k"] == "head"]
        ends = [x for x in self.lines if x["k"] == "end"]
        self.head = heads[0] if heads else None
        self.end = ends[-1] if ends else None
        if self.head is None:
            self.problems.append("no head line")
        # T278 (fault C [seen, 2026-12-04]): no end line is not always a cut: the writer writes a `sync`
        # line at least every RECORD_SYNC_SECONDS while a recording is open (the game running, or the
        # service's tail after it), so a file whose last line is that recent, and that the index does not
        # have closed, is open. A torn last line is then the write in hand, not a fault.
        # T299 (F5): the age is the last line's in file order (a clock set back mid-recording leaves an
        # earlier line later in `t`), and a last line in the future (the clock set back since it, with no
        # sync after) is no proof of an open one: cut short, as a PC waking from sleep reads until its sync.
        last_t = max(rows, key=lambda r: r[1])[2]["t"] if rows else None
        if self.end is None and not self._closed and self.index_why is None and last_t is not None \
                and 0 <= self._now - last_t / 1000 <= OPEN_FRESH_S:
            self.open = True
            self.problems = [p for p in self.problems if not p.startswith(("the last line is cut short",
                                                                         "the last line has no line end"))]
        elif self.end is None:
            said = self.index_why if self.index_why in INDEX_WHYS else "other"
            why = " (the index says: %s)" % said if self.index_why else ""
            self.problems.append("no end line: the recording was cut short%s; spans and mutes still open are cut" % why)

    # -- time
    def _segments(self):
        first = self.head or (self.lines[0] if self.lines else None)
        off = (first["t"] - first["m"]) if first else 0
        self._seg_m, self._seg_off = [-(1 << 62)], [off]
        for x in self.lines:
            if x["k"] != "sync":
                continue
            new = x["t"] - x["m"]
            if abs(new - off) > STEP_MS:
                self.steps.append((x["m"], new - off))
            off = new
            self._seg_m.append(x["m"])
            self._seg_off.append(new)
        for m, delta in self.steps:
            self.problems.append("the PC's clock stepped by %s at %s (a sync): the times after it are re-based"
                                 % (signed_span(delta), "m=%d" % m))
        # Each segment's wall range, from its first moment (the first line's for the first segment) to
        # the next segment's start (the last line's for the last), and its epoch: a step back makes a
        # later segment's range overlap an earlier one's, so the segments are cut into epochs at each
        # backward step; within an epoch the ranges do not overlap.
        n, lo_m, hi_m = len(self._seg_m), (self.lines[0]["m"] if self.lines else 0), self.last_m
        self._ranges, self._epoch = [], []
        for i in range(n):
            a = (lo_m if i == 0 else self._seg_m[i]) + self._seg_off[i]
            b = (self._seg_m[i + 1] if i + 1 < n else max(hi_m, self._seg_m[i])) + self._seg_off[i]
            self._ranges.append((a, b))
            back = i and self._seg_off[i] < self._seg_off[i - 1] - STEP_MS
            self._epoch.append((self._epoch[-1] + 1 if back else self._epoch[-1]) if i else 0)

    def offset(self, m):
        return self._seg_off[bisect.bisect_right(self._seg_m, m) - 1]

    def wall(self, m):
        """UTC ms of a moment on the recording's clock."""
        return m + self.offset(m)

    def _in_epoch(self, wall_ms, epoch):
        """m of a wall-clock moment within one epoch: the segment whose range holds it, else the
        nearest of the epoch's (a moment before the recording, or after it, or in a forward step)."""
        best = None
        for i, (a, b) in enumerate(self._ranges):
            if self._epoch[i] != epoch:
                continue
            if a <= wall_ms <= b:
                return wall_ms - self._seg_off[i]
            dist = min(abs(wall_ms - a), abs(wall_ms - b))
            if best is None or dist < best[0]:
                best = (dist, wall_ms - self._seg_off[i])
        return best[1]

    def to_m(self, wall_ms):
        """m of a wall-clock moment whose order among the recording's is not known (a capture): the
        first epoch whose wall range holds it, else the nearest segment's."""
        for i, (a, b) in enumerate(self._ranges):
            if a <= wall_ms <= b:
                return self._in_epoch(wall_ms, self._epoch[i])
        best = min(range(len(self._ranges)), key=lambda i: min(abs(wall_ms - self._ranges[i][0]),
                                                                abs(wall_ms - self._ranges[i][1])))
        return wall_ms - self._seg_off[best]

    def place(self, walls):
        """m of each wall-clock moment of a series given in the order it happened (a log's entries):
        the moments run in one epoch until they jump back by more than STEP_MS, which is the PC's
        clock stepping back under them too: the moments after the jump are in the next epoch."""
        out, epoch, prev, last = [], 0, None, self._epoch[-1]
        for w in walls:
            if prev is not None and w < prev - STEP_MS and epoch < last:
                epoch += 1
            out.append(self._in_epoch(w, epoch))
            prev = w
        return out

    def covers(self, wall_ms):
        """True when a wall-clock moment falls inside the recording (in any segment's range)."""
        return bool(self.lines) and any(a <= wall_ms <= b for a, b in self._ranges)

    @property
    def start_ms(self):
        return self.wall(self.head["m"]) if self.head else (self.wall(self.lines[0]["m"]) if self.lines else None)

    @property
    def end_ms(self):
        return self.wall(self.lines[-1]["m"]) if self.lines else None

    @property
    def length_ms(self):
        """The recording's length on its own clock: a step of the PC's clock does not change it."""
        return (self.last_m - self.lines[0]["m"]) if self.lines else None

    @property
    def last_m(self):
        return self.lines[-1]["m"] if self.lines else 0

    # -- the series the checks walk
    def _build(self):
        self.tel = {}                         # reading -> [(m, value)]; None when gone
        self.page = {}                        # page key (band.x for the band) -> [(m, value)]
        self.presses, self.orphans, self.rules, self.resets, self.masters = [], [], [], [], []
        self.svcs, self.logs, self.axes, self.mutes, self.held, self.found, self.lost = [], [], [], [], [], [], []
        self.rigstats, self.drops = [], []
        tel_now, page_now = {}, {}
        open_press, open_axis, open_mute, held = {}, {}, {}, {}
        for x in self.lines:
            k, m = x["k"], x["m"]
            if k == "tel":
                _apply(self.tel, tel_now, m, x.get("r"), x.get("full") == 1)
            elif k == "page":
                body = {kk: vv for kk, vv in x.items() if kk not in ("t", "m", "k", "full")}
                band = body.pop("band", recorder._MISSING)
                full = x.get("full") == 1
                _apply(self.page, page_now, m, body, full, keep=("band",))
                if band is not recorder._MISSING or full:
                    self._band(page_now, m, band if band is not recorder._MISSING else None, full)
            elif k == "btn":
                key = (x.get("d"), x.get("b"))
                if x.get("v") == 1:
                    if key in open_press:
                        open_press.pop(key)["note"] = "no release"
                    p = {"m": m, "d": key[0], "b": key[1], "fg": x.get("fg"), "seq": x.get("seq"),
                         "est": x.get("est"), "gap": x.get("gap"), "release": None, "hold": None, "note": None}
                    self.presses.append(p)
                    open_press[key] = p
                elif key in open_press:
                    p = open_press.pop(key)
                    p["release"], p["hold"] = m, m - p["m"]
                elif key[1] in held.get(key[0], ()):
                    held[key[0]].discard(key[1])
                else:
                    self.orphans.append({"m": m, "d": key[0], "b": key[1]})
            elif k == "held":
                held[x.get("d")] = set(x.get("b") or ())
                self.held.append(x)
            elif k in ("found", "lost"):
                d = x.get("d")
                for key in [kk for kk in open_axis if kk[0] == d]:
                    open_axis.pop(key)["cut"] = True
                for key in [kk for kk in open_mute if kk[0] == d]:
                    open_mute.pop(key)["cut"] = True
                for key in [kk for kk in open_press if kk[0] == d]:
                    open_press.pop(key)["note"] = "device %s" % k
                (self.found if k == "found" else self.lost).append(x)
            elif k == "axis":
                key = (x.get("d"), x.get("a"))
                if x.get("s") == 1:
                    if key in open_axis:
                        open_axis.pop(key)["cut"] = True
                    span = {"m": m, "d": key[0], "a": key[1], "fg": x.get("fg"), "end": None, "pos": None, "cut": False}
                    self.axes.append(span)
                    open_axis[key] = span
                elif key in open_axis:
                    span = open_axis.pop(key)
                    span["end"], span["pos"] = m, x.get("pos")
            elif k == "mute":
                key = (x.get("d"), x.get("b"))
                if x.get("s") == 1:
                    mute = {"m": m, "d": key[0], "b": key[1], "end": None, "n": None, "cut": False}
                    self.mutes.append(mute)
                    open_mute[key] = mute
                elif key in open_mute:
                    mute = open_mute.pop(key)
                    mute["end"], mute["n"] = m, x.get("n")
            elif k == "rule":
                self.rules.append(x)
            elif k == "reset":
                self.resets.append(x)
            elif k == "master":
                self.masters.append(x)
            elif k == "svc":
                self.svcs.append(x)
            elif k == "log":
                self.logs.append(x)
            elif k == "rigstat":
                self.rigstats.append(x)
            elif k == "drop":
                self.drops.append(x)
        for p in open_press.values():
            p["note"] = p["note"] or "no release"
        for s in list(open_axis.values()) + list(open_mute.values()):
            s["cut"] = True

    def _band(self, page_now, m, band, full):
        if band is None:
            _set(self.page, page_now, "band", m, None)
            for key in [kk for kk in page_now if kk.startswith("band.")]:
                _set(self.page, page_now, key, m, None)
            return
        if not isinstance(band, dict):
            return
        if page_now.get("band") is None:
            _set(self.page, page_now, "band", m, True)
        if full:
            for key in [kk for kk in page_now if kk.startswith("band.") and kk[5:] not in band]:
                _set(self.page, page_now, key, m, None)
        for kk, vv in band.items():
            _set(self.page, page_now, "band." + kk, m, vv)


def _parse(piece):
    """(line, None), or (None, "json") for a line that is not a JSON object with a kind and int `t`, `m`,
    or (None, "shape") for one whose values are not of the shape its kind's lines have (`SHAPES`)."""
    try:
        line = json.loads(piece.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None, "json"
    if not (isinstance(line, dict) and isinstance(line.get("k"), str)):
        return None, "json"
    for key in ("t", "m"):
        if not _int(line.get(key)):
            return None, "json"
    if not _plain(line):
        return None, "shape"
    for key, ok in SHAPES.get(line["k"], {}).items():
        if not ok(line.get(key)):
            return None, "shape"
    if line["k"] in ("tel", "page", "svc", "head", "end", "sync", "log") and not _flat(line):
        return None, "shape"
    return line, None


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool) and -NUM_MAX <= v <= NUM_MAX


def _num(v):
    return _int(v) or (isinstance(v, float) and math.isfinite(v))


def _scalar(v):
    return v is None or isinstance(v, (bool, str)) or _num(v)


def _opt(check):
    return lambda v: v is None or check(v)


def _plain(v, depth=0):
    """True when `v` is JSON of a sane size: ints within NUM_MAX, finite floats, nesting at most DEPTH_MAX."""
    if isinstance(v, (bool, str)) or v is None:
        return True
    if isinstance(v, (int, float)):
        return _num(v)
    if depth >= DEPTH_MAX:
        return False
    if isinstance(v, list):
        return all(_plain(x, depth + 1) for x in v)
    if isinstance(v, dict):
        return all(_plain(x, depth + 1) for x in v.values())
    return False


def _flat(line):
    """A line whose values are scalars or lists of scalars, but for a `tel` line's `r` (a dict of
    scalars or lists of scalars: the readings, 5.0's `shield_faces` a list the writer keeps) and a
    `page` line's values, which may also be dicts of those (the band; the writer's `_page_value` allows
    one level). Until review K1's finding F2 a list in `r` skipped the whole line, its other readings
    with it."""
    for key, v in line.items():
        if line["k"] == "tel" and key == "r":
            if v is not None and not (isinstance(v, dict) and all(_scalar(x) or _scalars(x) for x in v.values())):
                return False
        elif line["k"] == "page" and isinstance(v, dict):
            if not all(_scalar(x) or _scalars(x) for x in v.values()):
                return False
        elif not (_scalar(v) or _scalars(v)):
            return False
    return True


def _scalars(v):
    return isinstance(v, list) and all(_scalar(x) for x in v)


def _ints(v):
    return isinstance(v, list) and all(_int(x) for x in v)


def _edge(v):
    return _int(v) and v in (0, 1)


def _str(v):
    return isinstance(v, str)


def _bool(v):
    return isinstance(v, bool)


# The values the reader uses of each kind, by type (DESIGN §4.2, recorder.py's RIG_FIELDS): a line
# whose value is of another type is skipped and said, never let through to crash the reader.
SHAPES = {
    "btn": {"d": _str, "b": _int, "v": _edge, "seq": _opt(_int), "fg": _opt(_str), "est": _opt(_int), "gap": _opt(_int)},
    "held": {"d": _str, "b": _opt(_ints)},
    "found": {"d": _str}, "lost": {"d": _str},
    "axis": {"d": _str, "a": _str, "s": _edge, "pos": _opt(_num), "fg": _opt(_str)},
    "mute": {"d": _str, "b": _int, "s": _edge, "n": _opt(_int)},
    "rule": {"seq": _opt(_int), "take": _opt(_str), "master": _opt(_str),
             "op": _opt(lambda v: isinstance(v, list) and all(x is None or isinstance(x, str) for x in v))},
    "reset": {"why": _opt(_str)}, "master": {"master": _opt(_str)},
    "rigstat": {"d": _str, "polls": _opt(_int), "full": _opt(_int), "reports": _opt(_int), "maxgap": _opt(_int),
                "p95": _opt(_int)},
    "drop": {"n": _opt(_int), "why": _opt(_str), "d": _opt(_str)},
    "svc": {"what": _str}, "log": {"first": _opt(_str)},
    "ctx": {"c": _str, "f": _opt(_str)},                    # stage K4: the hands context
    "tel": {"full": _opt(_int)},
    # Stage RC1 (ruling U126): the eleven keys of the page's projection, each of the shape the writer
    # lets through (recorder.PAGE_RULES); absent, as in a recording from before RC1, they read null.
    "page": {"full": _opt(_int), "held": _opt(_int), "trades": _opt(_int), "cards": _opt(_int),
             "pinned": _opt(_bool), "brief": _opt(_bool), "bought": _opt(_bool), "ended": _opt(_str),
             "run": _opt(_bool),            # stage RC1 part R: whether a plan run is current (check K6)
             "guild": guildjobs.projected,  # plan T1127: the guild job's step, the site's rating, the clock
             "obj": _opt(_ints), "tally": _opt(_ints), "manifest": _opt(_ints),
             "site": _opt(lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v))},
}


def _set(series, now, key, m, value):
    if key in now and now[key] == value and type(now[key]) is type(value):
        return
    if key not in now and value is None:
        now[key] = None
        return
    now[key] = value
    series.setdefault(key, []).append((m, value))


def _apply(series, now, m, body, full, keep=()):
    if body is None and not full:
        body = {}
    if not isinstance(body, dict):
        body = {}
    if full:
        for key in [kk for kk in now if kk not in body and kk not in keep and not kk.startswith("band.")]:
            _set(series, now, key, m, None)
    for key, value in body.items():
        _set(series, now, key, m, value)


def value_at(series, m, default=None):
    """The value a series held at `m` (its last change at or before `m`)."""
    if not series:
        return default
    i = bisect.bisect_right(series, (m, _HIGH)) - 1
    return series[i][1] if i >= 0 else default


class _High:
    def __lt__(self, other):
        return False

    def __gt__(self, other):
        return True

    def __eq__(self, other):
        return isinstance(other, _High)

    __hash__ = object.__hash__


_HIGH = _High()


def changes(series, lo, hi):
    """The changes of a series with lo < m <= hi."""
    if not series:
        return []
    i = bisect.bisect_right(series, (lo, _HIGH))
    out = []
    while i < len(series) and series[i][0] <= hi:
        out.append(series[i])
        i += 1
    return out


def load(path, data_dir=None, index=None, now=None):
    """One recording with what the index says of it (`index`: read_index's, else read from `data_dir`):
    the `why` of one with no end, and whether the index has it closed (an `end` or a `why`)."""
    why, closed = None, False
    if index is None and data_dir is not None:
        index = read_index(data_dir)
    e = (index or {}).get(Path(path).name)
    if e:
        closed = e.get("end") is not None or e.get("why") is not None
        if e.get("end") is None and isinstance(e.get("why"), str):
            why = e["why"]
    return Recording(path, why, now=now, closed=closed)


# ---------------------------------------------------------------------------- the log

def log_for(rec, live, rows=None):
    """(path, how) of the Game.log or backup this recording matches: by its `log` lines' first-line
    times, else by time overlap; (None, why) when none. `rows`: timeline.list_sessions' (read once).

    A `log` line counts only when its session's span (first line to last) overlaps the recording's
    (T278, fault A [seen, the recordings of 2026-12-04]): a recording opened at "game appeared" by the
    service before T278 carries the last run's session as its first `log` line, a session that ended
    before the recording began. By time, the session overlapping the recording most is taken (a
    session that ended within LOG_SLACK_MS before it counts, with the overlap it lacks against it)."""
    from . import timeline
    if live is None:
        return None, "no LIVE folder known"
    if rows is None:
        rows = timeline.list_sessions(Path(live))
    if not rec.lines:
        return None, "the recording is empty"
    s, e = min(a for a, _ in rec._ranges), max(b for _, b in rec._ranges)

    def overlap(r):
        rs, re_ = r["start"] * 1000, (r["end"] or r["start"]) * 1000
        return min(re_, e) - max(rs, s)
    firsts = []
    for x in rec.logs:
        f = x.get("first")
        if isinstance(f, str):
            try:
                firsts.append(datetime.strptime(f[:23], "%Y-%m-%dT%H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp())
            except ValueError:
                pass
    for f in firsts:
        for r in rows:
            if r["start"] is not None and abs(r["start"] - f) < 1.0 and overlap(r) >= 0:
                return _row_path(live, r), "by the recording's log line"
    near = [r for r in rows if r["start"] is not None and overlap(r) >= -LOG_SLACK_MS]
    if near:
        return _row_path(live, max(near, key=lambda r: (overlap(r), r["start"]))), "by time"
    return None, "no log session overlaps it"


def _row_path(live, r):
    if r["current"]:
        return config.game_log(Path(live))
    return config.backups_dir(Path(live)) / r["file"]


def _active(st):
    return sum(1 for c in st.contracts.values() if c.get("status") == "active")


def _contract_of(st, mid):
    """The contract an event names, as State._contract_for finds it, without making one."""
    if mid:
        return st.contracts.get(mid)
    return next((c for c in reversed(list(st.contracts.values())) if c.get("status") == "active"), None)


def _done(c):
    return sum(1 for o in (c or {}).get("objectives") or () if o.get("state") == "complete")


def _tally_sum(st):
    t = getattr(st, "tally", None) or {}
    return (t.get("destroyed") or 0, t.get("crippled") or 0)


class _FactReader(pipeline.LogReader):
    """Stage RC1 part R: a LogReader that keeps, for each event of the kinds checks K1 to K7 read, the
    fields of FACT_FIELDS read from the state just before and just after it applied the event (the
    plain reader's state is the one after the whole log). It wraps each new state's `apply`; the
    events are kept (keep_events), so an event's id names it until the reader goes. Mission ids are
    held in memory only, to group the end lines (`lines`); no fact is an id."""

    def __init__(self, *a, briefs=None, prev_ids=(), **k):
        self.facts = {}                    # id(event) -> {field: value}
        self._ends = {}                    # mission id -> [family, ...] (memory only)
        self._enders = []                  # (id(event), mission id) of each line that ended a contract
        self.kfacts = {}                   # stage RC2: id(event) -> K_FIELDS' values (the checks' log only)
        self._briefs = briefs              # briefs.json read whole (`load_briefs`), or None
        self._prev = set(prev_ids or ())   # K9: mission ids held at the end of the log before (memory only)
        self._named = set()
        self.again = []                    # K9: (t, how) of the first line naming each of them again
        self._first = {}                   # K13: mission id -> (id(accept), t) still awaiting a notice
        super().__init__(*a, **k)

    def _new_state(self):
        st = super()._new_state()
        plain = st.apply

        def apply(ev):
            self._again(ev)
            pre, kpre = self._before(st, ev), self._kbefore(st, ev)
            out = plain(ev)
            if pre is not None:
                self.facts[id(ev)] = self._after(st, ev, pre)
            if kpre is not None:
                self.kfacts[id(ev)] = self._kafter(st, ev, kpre)
            return out
        st.apply = apply
        return st

    @staticmethod
    def _before(st, ev):
        k = ev.kind
        if k == "contract_accepted" or k in END_FAMILY:
            return {"n": _active(st)}
        if k in OBJECTIVE_KINDS or k == "objective_upserted":
            c = _contract_of(st, getattr(ev, "mission_id", None))
            pre = {"done": _done(c)}
            if k == "objective_upserted":
                o = next((o for o in (c or {}).get("objectives") or () if o.get("id") == ev.objective_id), None)
                pre["notice"] = "none" if o is None else ("open" if o.get("state") == "active" else "done")
            return pre
        if k == "channel_joined":
            return {}
        if k == "vehicle_destroyed":
            pid = st.me.get("player_id")
            return {"own": ev.vehicle_id in st.vehicles or (pid is not None and ev.owner_id == pid),
                    "tally": _tally_sum(st)}
        return None

    def _after(self, st, ev, pre):
        k, f = ev.kind, {}
        if k == "contract_accepted":
            f["new"] = _active(st) == pre["n"] + 1
        elif k in END_FAMILY:
            f["ends"] = _active(st) == pre["n"] - 1
            c = st.contracts.get(ev.mission_id)
            status = c.get("status") if c else None
            f["end"] = END_WORD.get(status) or (None if status in (None, "active") else "other")
            if k == "mission_ended_push":
                f["state"] = PUSH_STATES.get(ev.state, "other")
            if ev.mission_id:
                if ev.mission_id in self._ends or len(self._ends) < MAX_END_MISSIONS:
                    fam = self._ends.setdefault(ev.mission_id, [])
                    if END_FAMILY[k] not in fam and len(fam) < MAX_END_LINES:
                        fam.append(END_FAMILY[k])
                if f["ends"]:
                    self._enders.append((id(ev), ev.mission_id))
        elif k in OBJECTIVE_KINDS or k == "objective_upserted":
            c = _contract_of(st, getattr(ev, "mission_id", None))
            f["cargo"] = bool(c) and c.get("view") == "cargo"
            if k == "objective_complete":
                f["up"] = _done(c) > pre["done"]
            if k == "objective_upserted":
                f["state"], f["notice"] = PUSH_STATES.get(ev.state, "other"), pre["notice"]
        elif k == "channel_joined":                  # stage RC2 (K15): the state's own test, `_mine(owner)`
            f["own"] = bool(st.ship) and st.ship.get("own") is True
        elif k == "vehicle_destroyed":
            d0, c0 = pre["tally"]
            d1, c1 = _tally_sum(st)
            f["by_user"] = d1 > d0 or c1 > c0
            f["own"] = bool(pre["own"])
            lv = ev.level_to
            f["level"] = lv if isinstance(lv, int) and not isinstance(lv, bool) and 0 <= lv <= 9 else None
            f["reason"] = ev.reason if ev.reason in REASONS else "other"
        return f

    def _again(self, ev):
        """K9: the first line naming a mission id held at the end of the log before, with how it named it."""
        mid = getattr(ev, "mission_id", None)
        if self._prev and isinstance(mid, str) and mid in self._prev and mid not in self._named:
            self._named.add(mid)
            self.again.append((ev.t, AGAIN_HOW.get(ev.kind, "another line")))

    @staticmethod
    def _kbefore(st, ev):
        k = ev.kind
        if k not in K_FIELDS:
            return None
        pre = {}
        if "tracker" in K_FIELDS[k]:
            pre["was"] = _tracker_now(st)
        if "worked" in K_FIELDS[k]:
            c = _contract_of(st, getattr(ev, "mission_id", None))
            pre["c"], pre["wt"] = c, (c or {}).get("worked_t")
        if k == "vehicle_destroyed":
            pre["lead"] = rules.leading(st, None)
        if k in LAW_KINDS:
            pre["note"] = st.notable[-1] if st.notable else None
        return pre

    def _kafter(self, st, ev, pre):
        k, f = ev.kind, {}
        if "tracker" in K_FIELDS[k]:
            f["was"], f["tracker"] = pre["was"], _tracker_now(st)
        if "worked" in K_FIELDS[k]:
            c = pre["c"] if pre["c"] is not None else _contract_of(st, getattr(ev, "mission_id", None))
            wt = (c or {}).get("worked_t")
            f["worked"] = _view_word(c) if c is not None and wt is not None and wt != pre["wt"] else None
        mid = getattr(ev, "mission_id", None)
        if k == "mission_ended":
            c = st.contracts.get(mid) if mid else None
            r = ev.reason.strip() if isinstance(ev.reason, str) else ""
            f["reason"] = ("timeout" if r in TIMEOUT_REASONS else "other") if r else None
            acc = (c or {}).get("accepted")
            ok = isinstance(acc, (int, float)) and not isinstance(acc, bool) and ev.t >= acc
            f["since_s"] = int(round(ev.t - acc)) if ok else None
            row = _brief_row(self._briefs, (c or {}).get("internal"))
            d = (row or {}).get("deadline")
            f["record"], f["deadline"] = row is not None, d if _whole_num(d) else None
        elif k == "contract_accepted":
            f["first_ms"] = None
            if isinstance(mid, str) and mid and (self.facts.get(id(ev)) or {}).get("new") is True:
                self._first[mid] = (id(ev), ev.t)
        elif k in OBJECTIVE_KINDS and isinstance(mid, str) and mid in self._first:
            eid, t0 = self._first.pop(mid)
            if eid in self.kfacts:
                self.kfacts[eid]["first_ms"] = int(round((ev.t - t0) * 1000))
        elif k == "vehicle_destroyed":
            lists = _class_lists(self._briefs, (pre["lead"] or {}).get("internal"))
            cls = getattr(ev, "vehicle_class", None)
            f["lists"] = len(lists) if lists else None
            f["listed"] = any(cls in x for x in lists) if lists and isinstance(cls, str) else None
        elif k in LAW_KINDS:
            last = st.notable[-1] if st.notable else None
            spec = alerts.EVENT_ALERTS.get(last.get("kind")) if last is not None and last is not pre["note"] else None
            f["alert"] = "%s:%s" % (spec[1], spec[0]) if spec else None
        return f

    def seal_facts(self):
        """After the whole log: each ending line's `lines`, every family that came for its contract."""
        for eid, mid in self._enders:
            if eid in self.facts:
                self.facts[eid]["lines"] = list(self._ends.get(mid) or ())


def log_entries(path, joysticks=None, names=None):
    """(entries, preflight_ok) of one log, cut to LOG_FIELDS: each {"t": UTC ms, "kind", fields}. The log
    is read as `timeline.run` reads it, by `_FactReader` (stage RC1 part R), so a field can be read from
    the state at its event."""
    out, ok, _k, _a = log_read(path, joysticks, names)
    return out, ok


def _tracker_now(st):
    """Rule `contracts`'s condition on this state, with no pin (stage RC2, check K12): rules' own test."""
    cs = st.current_contracts()
    return bool(rules._tracker(SimpleNamespace(active=cs, pin_stands=False, worked=rules._worked_since_accept(cs))))


def _view_word(c):
    v = rules._contract_kind(c)
    return v if v in VIEW_WORDS else "other"


def _whole_num(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < NUM_MAX


def load_briefs(path=None):
    """briefs.json read whole (checks K8 and K14: the slim loader in RefData drops an encounter's
    `classes`, ruling U36), or None when it cannot be read. Read once per file and change."""
    p = Path(path) if path else BRIEFS
    try:
        st = p.stat()
        key = (str(p), st.st_size, st.st_mtime_ns)
        if key not in _BRIEF_CACHE:
            _BRIEF_CACHE.clear()
            doc = json.loads(p.read_text(encoding="utf-8"))
            _BRIEF_CACHE[key] = doc if isinstance(doc, dict) else None
        return _BRIEF_CACHE[key]
    except (OSError, ValueError):
        return None


_BRIEF_CACHE = {}


def _brief_row(briefs, internal):
    """A contract's row by its internal name (a sub row: its parent's, as RefData.brief_row), or None."""
    cs = (briefs or {}).get("contracts")
    if not isinstance(cs, dict) or not isinstance(internal, str):
        return None
    row = cs.get(internal)
    if not isinstance(row, dict):
        return None
    parent = cs.get(row.get("sub_of")) if isinstance(row.get("sub_of"), str) else None
    return parent if isinstance(parent, dict) else row


def _class_lists(briefs, internal):
    """The group lists of a contract's encounter `classes`, the null entries left out;
    None with no row, no encounter or no list."""
    row = _brief_row(briefs, internal)
    enc = ((briefs or {}).get("encounters") or {}).get(row.get("encounter")) if row and isinstance(row.get("encounter"), str) else None
    lists = [x for x in (enc or {}).get("classes") or () if isinstance(x, list)] if isinstance(enc, dict) else []
    return lists or None


def held_at_end(path, joysticks=None, names=None):
    """Check K9: the mission ids of the contracts active at the end of a log (memory only, never printed)."""
    from . import timeline
    key = str(path)
    try:
        st = Path(path).stat()
        key = (key, st.st_size, st.st_mtime_ns)
    except OSError:
        return set()
    if key not in _HELD_CACHE:
        reader = pipeline.LogReader(path, names if names is not None else timeline.load_names(), keep_events=False,
                                    joysticks=joysticks)
        while reader.poll() == "read":
            pass
        reader.finish()
        _HELD_CACHE.clear()
        _HELD_CACHE[key] = {c["mission_id"] for c in reader.state.contracts.values()
                            if c.get("status") == "active" and isinstance(c.get("mission_id"), str)}
    return set(_HELD_CACHE[key])


_HELD_CACHE = {}


def log_read(path, joysticks=None, names=None, briefs=None, prev_ids=()):
    """(entries, preflight_ok, kfacts, again): `log_entries`' two values; stage RC2's K_FIELDS for each
    entry, in a list beside them (the checks' log only); and check K9's namings, [(UTC ms, how)] of the
    first line naming each of `prev_ids` (the ids held at the end of the log before) again."""
    from . import timeline
    if not timeline.is_session_log(path):
        raise SystemExit("%s is a launcher shader-cache run, not a game session" % Path(path).name)
    reader = _FactReader(path, names if names is not None else timeline.load_names(), keep_events=True,
                         joysticks=joysticks, briefs=briefs, prev_ids=prev_ids)
    while reader.poll() == "read":
        pass
    reader.finish()
    reader.seal_facts()
    expected = joysticks if joysticks is not None else config.EXPECTED_JOYSTICKS
    out, ks = [], []
    for ev in reader.events:
        kind = ev.kind
        if kind not in LOG_FIELDS:
            continue
        e = {"t": int(round(ev.t * 1000)), "kind": kind}
        facts = reader.facts.get(id(ev)) or {}
        for f in LOG_FIELDS[kind]:
            e[f] = facts.get(f) if f in FACT_FIELDS else _log_field(ev, f, expected)
        out.append(e)
        kf = reader.kfacts.get(id(ev)) or {}
        ks.append({f: kf.get(f) for f in K_FIELDS.get(kind, ())})
    again = [(int(round(t * 1000)), how) for t, how in reader.again]
    return out, reader.state.preflight.get("ok"), ks, again


def _log_field(ev, f, expected):
    if f == "build":
        b = getattr(ev, "build", None)
        return b if isinstance(b, str) and b.isdigit() else None
    if f == "index":
        return ev.index + 1
    if f == "device":
        for j in expected:
            if ev.name.strip() == j["name"]:
                return j["label"]
        return "other device"
    if f == "profile":
        return "MOZA" if ev.name == "MOZA" else "another"
    if f == "vehicle_class":
        v = getattr(ev, "vehicle_class", None)
        return v if isinstance(v, str) and CLASS_RE.fullmatch(v) else None
    if f == "player_pilot":
        return bool(ev.player_pilot)
    return None


# ---------------------------------------------------------------------------- captures

def default_captures():
    from . import winutil
    v = winutil._known_folder(VIDEOS_ID) if hasattr(winutil, "_known_folder") else None
    return (Path(v) if v else Path.home() / "Videos") / "Captures"


def captures(folder, tz=None):
    """Game Bar's captures in `folder`: names and file times only, a .png and .jxr of one name once.
    Each {"t": UTC ms, "title": a word, "file": the name or None, "note": None or why}."""
    folder = Path(folder)
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    by_stem = {}
    for n in names:
        mt = CAPTURE_RE.fullmatch(n)
        if not mt:
            continue
        stem = n[:-4]
        if stem in by_stem:
            continue
        h = int(mt["h"]) % 12 + (12 if mt["ap"].upper() == "PM" else 0)
        try:
            naive = datetime(int(mt["y"]), int(mt["mo"]), int(mt["d"]), h, int(mt["mi"]), int(mt["s"]))
        except ValueError:
            continue
        t = naive.replace(tzinfo=tz).timestamp() if tz is not None else naive.timestamp()
        title = mt["title"].strip()
        word = title if title in TITLES else "another window"
        note = None
        try:
            mtime = (folder / n).stat().st_mtime
            if abs(mtime - t) > CAPTURE_SLACK_S:
                note = "the file's time differs from its name by %s" % signed_span(int(round((mtime - t) * 1000)))
        except OSError:
            pass
        by_stem[stem] = {"t": int(round(t * 1000)), "title": word,
                         "file": (stem + ".png") if word != "another window" else None, "note": note}
    return sorted(by_stem.values(), key=lambda c: c["t"])


# ---------------------------------------------------------------------------- the merged timeline

def fmt_clock(wall_ms, tz=None):
    dt = datetime.fromtimestamp(wall_ms / 1000, tz) if tz is not None else datetime.fromtimestamp(wall_ms / 1000).astimezone()
    return dt.strftime("%H:%M:%S.") + "%03d" % (wall_ms % 1000)


def fmt_day(wall_ms, tz=None):
    """The local date of a moment, YYYY-MM-DD (T278, fault F: never the UTC date of a recording's name)."""
    dt = datetime.fromtimestamp(wall_ms / 1000, tz) if tz is not None else datetime.fromtimestamp(wall_ms / 1000).astimezone()
    return dt.strftime("%Y-%m-%d")


def fmt_local(wall_ms, tz=None, ms=False):
    dt = datetime.fromtimestamp(wall_ms / 1000, tz) if tz is not None else datetime.fromtimestamp(wall_ms / 1000).astimezone()
    out = dt.strftime("%m/%d/%Y ") + dt.strftime("%I:%M:%S %p").lstrip("0")
    return out


def iso_local(wall_ms, tz=None):
    dt = datetime.fromtimestamp(wall_ms / 1000, tz) if tz is not None else datetime.fromtimestamp(wall_ms / 1000).astimezone()
    return dt.isoformat(timespec="milliseconds")


def signed_span(ms):
    sign = "-" if ms < 0 else "+"
    ms = abs(int(ms))
    h, rest = divmod(ms, 3_600_000)
    mi, rest = divmod(rest, 60_000)
    s, msr = divmod(rest, 1000)
    return "%s%d:%02d:%02d.%03d" % (sign, h, mi, s, msr)


def span_words(ms):
    s = int(ms // 1000)
    if s < 60:
        return "%.1f s" % (ms / 1000)
    h, rest = divmod(s, 3600)
    mi, s = divmod(rest, 60)
    return ("%d h %d min" % (h, mi)) if h else ("%d min %d s" % (mi, s))


def _txt(v):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return ("%.3f" % v).rstrip("0").rstrip(".")
    if isinstance(v, (list, tuple)):
        return " ".join(_txt(x) for x in v) or "[]"
    return clean_text(str(v))[:TEXT_MAX]


def _fields(x, skip=()):
    return ", ".join("%s %s" % (k, _txt(v)) for k, v in x.items() if k not in ("t", "m", "k") + tuple(skip))


def entries(rec, log=None, caps=None, show_all=False, all_names=None):
    """The merged timeline: a list of {"m", "t", "src", "text", "data"} in recording time. `all_names`
    (default: `show_all`): TEL shows every reading's name, not only TEL_SHOWN's."""
    out = []

    def add(m, src, text, data=None, t=None):
        out.append({"m": m, "t": rec.wall(m) if t is None else t, "src": src, "text": text, "data": data or {}})

    # A recording of the morning of Dec 23, 2026, has a universe clock every 1.4 s, each a difference that grew with the
    # time (no `rate`, T1118): they say one thing, so they are one line.
    old = [x for x in rec.svcs if x.get("what") == UNIVERSE and "rate" not in x]
    for x in rec.lines:
        k, m = x["k"], x["m"]
        if k == "head":
            add(m, "SVC", "recording opened (%s), rig %s, telemetry %s" % (_txt(x.get("why")), _txt(x.get("rig")), _txt(x.get("tel"))))
        elif k == "end":
            add(m, "SVC", "recording ended (%s), %s lines, %s dropped" % (_txt(x.get("why")), _txt(x.get("lines")), _txt(x.get("dropped"))))
        elif k == "svc":
            if x.get("what") != UNIVERSE or "rate" in x:
                add(m, "SVC", _svc_text(x), {"what": x.get("what")})
            elif x is old[0]:
                add(m, "SVC", _svc_text(x) + (", and %d more like it" % (len(old) - 1) if len(old) > 1 else ""), {"what": UNIVERSE})
        elif k == "log":
            add(m, "SVC", "log session (build %s)" % _txt(x.get("change")))
        elif k == "drop":
            add(m, "SVC", "%s lines dropped (%s)" % (_txt(x.get("n")), _txt(x.get("why"))))
        elif k in ("found", "lost"):
            add(m, "RIG", "%s %s" % (_txt(x.get("d")), k))
        elif k == "held":
            add(m, "RIG", "%s held %s" % (_txt(x.get("d")), _txt(x.get("b"))))
        elif k == "rule":
            op = x.get("op") if isinstance(x.get("op"), list) else [None, None]
            p = _press_of(rec, x.get("seq"))
            ctl = "%s %s" % (p["d"], p["b"]) if p else "seq %s" % _txt(x.get("seq"))
            mark = "  (order differs from the presses' times)" if _order_differs(rec, x) else ""
            add(m, "RULE", "%s %s: %s to %s (%s)%s" % (ctl, _txt(x.get("take")), _txt(op[0] if op else None),
                                                       _txt(op[1] if len(op) > 1 else None), _txt(x.get("master")), mark))
        elif k == "reset":
            add(m, "RULE", "reset (%s)" % _txt(x.get("why")))
        elif k == "master":
            add(m, "RULE", "master %s" % _txt(x.get("master")))
        elif k == "mute":
            pass                                   # from rec.mutes below
    for p in rec.presses:
        if p["hold"] is not None:
            what = "held %d ms" % p["hold"]
        else:
            what = p["note"] or "no release"
        gap = "  (in an unseen gap)" if p.get("gap") == 1 else ""
        add(p["m"], "RIG", "%s %s  %s  %s%s" % (p["d"], p["b"], what, _txt(p["fg"]), gap),
            {"d": p["d"], "b": p["b"], "hold_ms": p["hold"], "fg": p["fg"]})
    for o in rec.orphans:
        add(o["m"], "RIG", "%s %s  release with no press" % (o["d"], o["b"]))
    for s in rec.axes:
        if s["cut"]:
            add(s["m"], "RIG", "%s %s moved, cut (no end)  %s" % (s["d"], s["a"], _txt(s["fg"])))
        else:
            add(s["m"], "RIG", "%s %s moved to %s (%s)  %s" % (s["d"], s["a"], _txt(s["pos"]), span_words(s["end"] - s["m"]), _txt(s["fg"])))
    for mu in rec.mutes:
        tail = "cut (no unmute)" if mu["cut"] else "unmuted after %s, %s edges not written" % (span_words(mu["end"] - mu["m"]), _txt(mu["n"]))
        add(mu["m"], "RIG", "%s %s muted, %s" % (mu["d"], mu["b"], tail))
    for m, delta in rec.steps:
        add(m, "SVC", "the PC's clock stepped by %s: times re-based" % signed_span(delta))
    _series_entries(rec, add, show_all, all_names)
    for e, m in zip(log or [], rec.place([e["t"] for e in log or []])):
        add(m, "LOG", _log_text(e), {kk: vv for kk, vv in e.items() if kk != "t"}, t=e["t"])
    for c in caps or []:
        m = rec.to_m(c["t"])
        add(m, "CAP", "capture: %s%s" % (c["title"], ("  (%s)" % c["note"]) if c["note"] else ""), {"title": c["title"]}, t=c["t"])
    order = {"SVC": 0, "LOG": 1, "RIG": 2, "RULE": 3, "TEL": 4, "PAGE": 5, "CAP": 6}
    out.sort(key=lambda e: (e["m"], order.get(e["src"], 9)))
    return out


def _series_entries(rec, add, show_all, all_names=None):
    by_m = {}
    for name, series in rec.tel.items():
        if not (show_all if all_names is None else all_names) and name not in TEL_SHOWN:
            continue
        shown_speed = None
        for m, v in series:
            if name == recorder.TEL_SPEED and not show_all:
                if _num(v) and shown_speed is not None and not (
                        abs(v - shown_speed) >= SPEED_SHOWN or (v == 0) != (shown_speed == 0)):
                    continue
                shown_speed = v if _num(v) else None
            by_m.setdefault(("TEL", m), []).append((name, v))
    for name, series in rec.page.items():
        for m, v in series:
            by_m.setdefault(("PAGE", m), []).append((name, v))
    for (src, m), pairs in by_m.items():
        add(m, src, ", ".join("%s %s" % (n, _txt(v)) for n, v in sorted(pairs)))


def _svc_text(x):
    """An `svc` line's text: a word of SVC_WORDS with its fields, any other word alone (the writer lets
    only short ASCII words through; their fields are printed only for the words the reader knows)."""
    what = _txt(x.get("what"))
    if x.get("what") not in SVC_WORDS:
        return what
    if x.get("what") == "keys":
        return "keys %s (%s non-ASCII, %s astral)" % (_txt(x.get("n")), _txt(x.get("non_ascii")), _txt(x.get("astral")))
    rest = _fields(x, skip=("what",))
    return what + ((", " + rest) if rest else "")


def _log_text(e):
    rest = ", ".join("%s %s" % (k, _txt(v)) for k, v in e.items() if k not in ("t", "kind") and v is not None)
    return e["kind"].replace("_", " ") + ((" " + rest) if rest else "")


def _press_of(rec, seq):
    if not hasattr(rec, "_by_seq"):
        rec._by_seq = {p["seq"]: p for p in rec.presses if p["seq"] is not None}
    return rec._by_seq.get(seq)


def _bound(rec, p):
    """The error bound of an edge's time (DESIGN §4.3): two report periods, plus the largest unseen
    gap of its device's rigstat window for a `gap` edge."""
    b = 3
    if p.get("gap") == 1:
        gaps = [x.get("maxgap") for x in rec.rigstats if x.get("d") == p["d"] and isinstance(x.get("maxgap"), int)]
        b += max(gaps) if gaps else 0
    return b


def _order_differs(rec, rule):
    i = rec.rules.index(rule)
    if i == 0:
        return False
    cur, prev = _press_of(rec, rule.get("seq")), _press_of(rec, rec.rules[i - 1].get("seq"))
    if not cur or not prev:
        return False
    return prev["m"] - cur["m"] > _bound(rec, prev) + _bound(rec, cur)


def capture_context(rec, caps, entries_list=None):
    """For each capture inside the recording: the page then, the presses of the 10 s before, the
    readings then and the log entries within 30 s."""
    out = []
    for c in caps:
        inside = rec.covers(c["t"])
        item = dict(c, inside=inside)
        if inside:
            m = rec.to_m(c["t"])
            item["page"] = {k: value_at(s, m) for k, s in rec.page.items() if value_at(s, m) is not None}
            item["readings"] = {k: value_at(s, m) for k, s in rec.tel.items() if value_at(s, m) is not None}
            item["presses"] = ["%s %s, %.1f s before" % (p["d"], p["b"], (m - p["m"]) / 1000)
                               for p in rec.presses if m - CAPTURE_PRESSES_S * 1000 <= p["m"] <= m]
            item["log"] = [e["text"] for e in (entries_list or [])
                           if e["src"] == "LOG" and abs(e["t"] - c["t"]) <= CAPTURE_LOG_S * 1000]
        out.append(item)
    return out


# ---------------------------------------------------------------------------- the outputs

def stats(rec):
    holds = {}
    for p in rec.presses:
        if p["hold"] is not None:
            holds.setdefault("%s %s" % (p["d"], p["b"]), []).append(p["hold"])
    counts = {}
    for p in rec.presses:
        key = "%s %s" % (p["d"], p["b"])
        counts[key] = counts.get(key, 0) + 1
    buttons = {k: {"count": n, "shortest": min(holds[k]) if k in holds else None,
                   "median": statistics.median(holds[k]) if k in holds else None,
                   "longest": max(holds[k]) if k in holds else None} for k, n in sorted(counts.items())}
    devices = {}
    for x in rec.rigstats:
        d = devices.setdefault(x.get("d"), {"polls": 0, "full": 0, "maxgap": 0, "p95": 0})
        for f in ("polls", "full"):
            d[f] += x.get(f) if isinstance(x.get(f), int) else 0
        for f in ("maxgap", "p95"):
            d[f] = max(d[f], x.get(f) if isinstance(x.get(f), int) else 0)
    return {"buttons": buttons, "devices": devices}


def summary_row(rec, log_how=None, n_caps=0, tz=None):
    end = rec.end
    return {"name": rec.name, "start": iso_local(rec.start_ms, tz) if rec.start_ms is not None else None,
            "end": iso_local(rec.end_ms, tz) if rec.end_ms is not None else None,
            "length_ms": rec.length_ms,
            "lines": len(rec.lines), "dropped": end.get("dropped") if end else sum(
                x.get("n") for x in rec.drops if isinstance(x.get("n"), int)),
            "ended": (end.get("why") if end else None), "clean": end is not None, "open": rec.open,
            "log": log_how, "captures": n_caps, "problems": list(rec.problems)}


def render_list(rows, tz=None):
    out = ["%-38s %-22s %-12s %8s %7s  %-24s %-34s %s" % ("Recording", "Local start", "Length", "Lines", "Dropped",
                                                          "Ended", "Log", "Captures")]
    for r in rows:
        start = r["_start"]
        out.append("%-38s %-22s %-12s %8s %7s  %-24s %-34s %s" % (
            r["name"], fmt_local(start, tz) if start is not None else "?",
            span_words(r["length_ms"]) if r["length_ms"] is not None else "?", r["lines"], _txt(r["dropped"]),
            (r["ended"] or ("open" if r.get("open") else "cut short"))[:24], (r["log"] or "none")[:34], r["captures"]))
    return "\n".join(clean_text(x) for x in out) + "\n"


def render_text(rec, ents, verdicts=None, tz=None, caps_folder=None, log_how=None):
    out = ["Recording %s" % rec.name]
    if rec.start_ms is not None:
        # T278 (fault F): the end's time alone when it falls on the start's local date, else its date too
        end = fmt_local(rec.end_ms, tz)
        if end.split(" ", 1)[0] == fmt_local(rec.start_ms, tz).split(" ", 1)[0]:
            end = end.split(" ", 1)[1]
        if rec.open:
            out.append("Started   %s    open: its last line so far at %s    %s so far" % (
                fmt_local(rec.start_ms, tz), end, span_words(rec.length_ms)))
        else:
            out.append("Started   %s    ended %s (%s)    %s" % (
                fmt_local(rec.start_ms, tz), end, _txt(rec.end.get("why")) if rec.end else "cut short",
                span_words(rec.length_ms)))
    if rec.head:
        out.append("Rig %s    Telemetry %s    Lines %d" % (_txt(rec.head.get("rig")), _txt(rec.head.get("tel")), len(rec.lines)))
    out.append("Log       %s" % (log_how or "none found"))
    if caps_folder is not None:
        out.append("Captures  %s" % shown(caps_folder))
    for p in rec.problems:
        out.append("Problem   %s" % p)
    out.append("")
    day = fmt_day(rec.start_ms, tz) if rec.start_ms is not None else None
    for e in ents:
        if e["src"] == "LOG" and (e.get("data") or {}).get("kind") in PLAIN_HIDDEN:
            continue
        if fmt_day(e["t"], tz) != day:            # T278 (fault F): past local midnight, the new date on a line
            day = fmt_day(e["t"], tz)
            out.append("      %s" % day)
        out.append("%-4s  %s  %s" % (e["src"], fmt_clock(e["t"], tz), e["text"]))
    if verdicts:
        out.append("")
        for v in verdicts:
            out.append("%-6s %-10s %s" % (v["id"], v["verdict"], v["label"]))
            for line in v.get("evidence", [])[:6]:
                out.append("         %s" % line)
    return "\n".join(clean_text(x) for x in out) + "\n"


def as_json(rec, ents, caps_ctx, checks, bindings, st, tz=None, log_how=None):
    return {"recording": summary_row(rec, log_how, sum(1 for c in caps_ctx if c.get("inside")), tz),
            "entries": [{"t": iso_local(e["t"], tz), "utc": iso_local(e["t"], timezone.utc), "m": e["m"],
                         "src": e["src"], "text": clean_text(e["text"]), "data": e["data"]} for e in ents],
            "captures": [dict({k: v for k, v in c.items() if k != "t"}, t=iso_local(c["t"], tz)) for c in caps_ctx],
            "checks": checks, "bindings": bindings, "stats": st}


def dumps(obj):
    from .words import clean_all
    return json.dumps(clean_all(obj), indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------- the command

def _context(path, data_dir, live, rows, caps, joysticks, tz, names, vtol_before=()):
    from . import recordcheck
    rec = load(path, data_dir)
    log_path, how = log_for(rec, live, rows)
    log, ok, ks, again, held = [], None, [], [], set()
    if log_path is not None:
        prev = _log_before(live, rows, log_path)
        held = held_at_end(prev, joysticks, names) if prev is not None else set()
        log, ok, ks, again = log_read(log_path, joysticks=joysticks, names=names, briefs=load_briefs(), prev_ids=held)
    # Stage RC2: the checks' log gains K_FIELDS; the printout (`log_raw`) keeps RC1's entries
    ctx = recordcheck.Context(rec, [dict(e, **k) for e, k in zip(log, ks)], ok, caps, tz, vtol_before)
    ctx.how, ctx.log_raw = how, log
    ctx.again = {"held": len(held), "again": again} if held else None
    return ctx


def _log_before(live, rows, log_path):
    """Check K9: the game session's log just before `log_path` among `rows` (timeline.list_sessions',
    by start), or None."""
    from . import timeline
    rs = sorted((r for r in rows or () if r.get("start") is not None), key=lambda r: r["start"])
    i = next((n for n, r in enumerate(rs) if _row_path(live, r) == log_path), None)
    for r in reversed(rs[:i] if i else ()):
        p = _row_path(live, r)
        try:
            if timeline.is_session_log(p):
                return p
        except OSError:
            continue
    return None


def vtol_history(paths):
    """The classes whose VTOL reading went out in any of these recordings (DESIGN §7.2's VTOL rules,
    T262 R1: an outgoing move, never the power-on move)."""
    from . import recordcheck
    out = set()
    for p in paths:
        try:
            if b'"vtol"' in p.read_bytes():
                out |= recordcheck.vtol_went_out(Recording(p))
        except OSError:
            pass
    return out


VALIDATOR = Path(__file__).resolve().parents[2] / "tools" / "validate_actionmaps.py"
VALIDATOR_TIMEOUT_S = 30
VALIDATOR_COUNTS = ("OK", "MISMATCH", "INPUT-DIFF", "LEFTOVER", "NOT-IN-EXPORT")
COUNTS_RE = re.compile(r"OK: (\d+)\s+MISMATCH: (\d+)\s+INPUT-DIFF: (\d+)\s+LEFTOVER: (\d+)\s+NOT-IN-EXPORT: (\d+)")


def parse_validator(code, text):
    """Item 28's validator result from its exit code and output: {"exit", "counts", "note"}, the counts
    line alone kept (its other lines name paths and actions: never printed here)."""
    hit = COUNTS_RE.search(text or "")
    counts = dict(zip(VALIDATOR_COUNTS, (int(x) for x in hit.groups()))) if hit else None
    note = any(line.startswith("NOTE:") for line in (text or "").splitlines())
    return {"exit": code, "counts": counts, "note": note}


def run_validator(script=VALIDATOR, timeout=VALIDATOR_TIMEOUT_S):
    """Runs `tools/validate_actionmaps.py` as a child process (no window, output captured, a time
    limit) for item 28 (T262 R8): its result by `parse_validator` (exit None when it did not finish in
    time), or None when it could not be started."""
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run([sys.executable, str(script)], cwd=str(Path(script).resolve().parents[1]),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired:
        return {"exit": None, "counts": None, "note": False}
    except (OSError, ValueError):
        return None
    return parse_validator(done.returncode, done.stdout.decode("utf-8", "replace"))


def command(data_dir, run=None, list_=False, json_=False, show_all=False, checks=False, captures_folder=None,
            live=None, joysticks=None, tz=None, names=None, validator=None):
    """The text `scdash.py record` prints (pure but for the reads; `tz` None is the PC's zone).
    `validator`: item 28's validator result (`run_validator`), or None when it was not run."""
    from . import recordcheck, timeline
    caps_folder = Path(captures_folder) if captures_folder else default_captures()
    caps = captures(caps_folder, tz)
    rows = timeline.list_sessions(Path(live)) if live is not None else []
    if list_:
        out = []
        idx = read_index(data_dir)
        for p in recordings(data_dir):
            rec = load(p, index=idx)
            _, how = log_for(rec, live, rows)
            n = sum(1 for c in caps if rec.covers(c["t"]))
            row = summary_row(rec, how, n, tz)
            row["_start"] = rec.start_ms
            out.append(row)
        if json_:
            return dumps([{k: v for k, v in r.items() if k != "_start"} for r in out]) + "\n"
        return render_list(out, tz)
    paths = recordings(data_dir)
    if checks:
        chosen = [find_recording(run, data_dir)] if run else paths
        if not chosen:
            raise SystemExit("No recordings in %s" % shown(record_dir(data_dir)))
        ctxs, seen_v = [], vtol_history([p for p in paths if recorder.name_key(p.name) < recorder.name_key(chosen[0].name)])
        for p in chosen:
            ctx = _context(p, data_dir, live, rows, caps, joysticks, tz, names, seen_v)
            seen_v |= recordcheck.vtol_went_out(ctx.rec)
            ctxs.append(ctx)
        res = recordcheck.run_checks(ctxs, validator)
        if json_:
            return dumps({"checks": res, "bindings": recordcheck.binding_verdicts(ctxs)}) + "\n"
        return render_checks(res, len(ctxs))
    path = find_recording(run, data_dir)
    before = [p for p in paths if recorder.name_key(p.name) < recorder.name_key(path.name)]
    ctx = _context(path, data_dir, live, rows, caps, joysticks, tz, names, vtol_history(before))
    rec = ctx.rec
    ents = entries(rec, ctx.log_raw, [c for c in caps if rec.covers(c["t"])],
                   show_all, all_names=show_all or json_)
    if json_:
        st = dict(stats(rec), **recordcheck.stats_extra(ctx))
        doc = as_json(rec, ents, capture_context(rec, caps, ents), recordcheck.run_checks([ctx], validator),
                      recordcheck.binding_verdicts([ctx]), st, tz, ctx.how)
        return dumps(doc) + "\n"
    return render_text(rec, ents, tz=tz, caps_folder=caps_folder, log_how=ctx.how)


def render_checks(res, n):
    out = ["Checks over %d recording%s (DESIGN 8: the 28, when it comes up, the MODE test)" % (n, "s"[:n != 1]), ""]
    for v in res:
        parts = (" (%s)" % ", ".join("%s %s" % kv for kv in v["parts"].items())) if v["parts"] else ""
        out.append("%-4s %-10s %-8s %s%s" % (v["id"], v["verdict"], v["bucket"], v["label"], parts))
        for line in v["evidence"][:CHECK_LINES]:
            out.append("       %s" % line)
        if len(v["evidence"]) > CHECK_LINES:
            n = len(v["evidence"]) - CHECK_LINES
            out.append("       ... %d more line%s (--json lists them)" % (n, "s"[:n != 1]))
        if v["ask"] and v["verdict"] == "seen":
            out.append("       Ask: %s" % v["ask"])
    return "\n".join(clean_text(x) for x in out) + "\n"
