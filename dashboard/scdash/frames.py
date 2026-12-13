"""The frame-rate reading core (T619 stage F1): the one copy of the rules for reading frames.

The plan is `reference/PERFORMANCE.md` (*Reading a capture*, *What counts as a real gain*); the
data shapes (the run file, the readings file) are the crew's design for T619. Standard library only,
pure functions and file reads: no thread, no service, no PresentMon. The game's own files (`Game.log`,
`attributes.xml`) are read only through `winutil.open_shared`, which shares delete too, so a read of
ours never stops the game renaming or replacing one (SV-6, review T625; off Windows it is a plain
open). The command line
(`python dashboard/scdash.py frames read|last|compare`), the capture (`framecap.py`) and the
service call it. Tests: `python -m unittest discover -s dashboard/tests -p "test_frames.py"`.

**A frame's reading** (`classify`, the ruling of 2026-12-11 on "capped"), with T its frame time,
g = GPU busy / T, w = CPU wait / T, the first that fits: not shown is "drop" (counted, not
classified); g >= GPU_BOUND is "gpu" (GPU-bound); w >= CPU_WAIT is "cap" (capped: the CPU waited
while the GPU had slack); the second locked to the refresh is "cap" (held to the refresh grid,
however the game waited for it); the second's lock not known is "unk"; else "cpu" (CPU-bound).
**The lock** (`locked_second`), per second, with R the screen's refresh interval: not known (None)
without R or with fewer than LOCK_MIN_FRAMES frames; True when LOCK_SHARE of the second's frames, or
more, have T within LOCK_TOL * R of a whole multiple k >= 1 of R; else False. [seen, T620's proof,
2026-12-11] with a Vulkan swap chain on FIFO the wait for the refresh showed up inside CPU busy (7.9
of 8.1 ms) and CPU wait was 0.15 ms: CPU wait alone cannot show a frame held to the refresh. The
thresholds are the Architect's choice, to be checked against the first capture.

**A second's row** (`second_row`), the run file's `s` line: `n` frames, `ms` the sum of their frame
times, `max` the longest, `gpu` / `cpu` / `cap` / `unk` the milliseconds of frame time in each reading
(they sum to `ms` less the time of the frames not shown), `lock` the second's lock (1, 0 or null),
`drop` the frames not shown, and `h` the
frame-time histogram (band number as a string -> count, empty bands left out). Every frame, shown or
not, is in `n`, `ms`, `max` and `h`: a dropped frame still took its time (the design is silent on
this), so the histogram's counts add up to `n`.

**The bands** (`band`, `band_middle`): band i holds frame times from BAND_BASE * BAND_RATIO**i ms up
to the next band's start; band 0 also holds everything shorter, band BANDS-1 everything longer. A
band is counted at its geometric middle, so a median or a 1 % low read from a histogram is within
2.47 % of the exact value at the same rank (when it falls between 2 ms and about 496 ms); the
figures written round it to 0.1 on top of that.

**A place's figures** (`figures`): `seconds` (the number of rows), `frames`, `fps` (frames over the
time they took, the sum of `ms`: frames / seconds when every second has its row, and still right
across a stall longer than a second), `median_ms` and `low1_fps` (1,000 / the frame time that 99 %
of frames beat), both from the summed histogram by nearest rank, the four shares **of the time of
the frames shown** (`gpu_share`, `cpu_share`, `capped_share`, `unknown_share`: they add up to 1),
`locked_share` (the share of all the rows' time, `ms`, that is in locked seconds), `reading`
("GPU-bound", "CPU-bound", "capped" or "unknown" when one of the four holds NAMED_AT of the time or
more, else "mixed") and `dropped`.

**A run's places** (`places`): a place is (code, seat) from the run's `place` lines; rows before
any place line, and rows under a place line whose code is null, belong to the place named
"unknown" (one per seat value). Each place's stretches are added up; a place with under MIN_STRETCH
rows is left out. Each readings-file line also carries `halves_ms`, the median frame time of the
first and the second half of the place's rows: *What counts as a real gain* lets the two halves of
one capture stand in for the noise until two captures with nothing changed exist.

**The gain rule** (`compare`): a place's readings grouped by their `settings`; the newest group
against the one before it; the noise from the older group (the largest difference in median frame
time between two of its readings as a share of the larger; with one reading, its two halves; never
under NOISE_FLOOR). A real gain: a median lower by GAIN or more and by more than the noise, in two
runs after the change, with the 1 % low no worse by more than the noise; or lower by GAIN_ONCE or
more and by more than twice the noise, in one. One run after the change that passes the first test
only is "not enough captures". Two settings groups that differ in more than one attribute are "more
than one change", never judged, except a difference wholly inside one CHANGE_SETS set, which is one
change named for the set (`settings_change`): the film effects (PERFORMANCE.md change 5: MotionBlur,
FilmGrain, ChromaticAberration; the lead's word of 2026-12-12, T662), and the film effects with the FOV
(the FOV was made 55 to 49 on 2026-12-12 before change 5's verdict, so the two are one step; T675). An
attribute absent from a reading's settings and one read as null are the same state, in both compares
(`state_key`).

**The groups** (`grouped`, `group_compare`, the owner's rule of 2026-12-12, PERFORMANCE.md decision 6):
`frames compare` judges groups, not single places. A group is a star system and a kind of place
(`where_of`, from dashboard/reference/locations.json: stations, cities, outposts, planets and moons,
fields, belts and jump points; a mission's made-up code "mission sites", a null code "no place", a
code not in the table "places not in the table", each with "system not known"). Inside a group, in a
seat, on foot and seat not known are rows, and under each a row per ship: the ship the dashboard's
own reading of the run's session log (`ship_timeline`, the log of LIVE that overlaps the run most)
has the user aboard (its channel open) at each second, "unknown ship" in a seat with none; on foot
"<ship>'s channel open" or "no ship channel open" (the channel stays open on foot outside the ship,
so on foot it never says aboard), "channel not known" with no log. Every second of a row in every run of a
settings state pools (no MIN_STRETCH per place), and `group_verdict` applies the gain rule to the
pooled figures: two runs of MIN_STRETCH seconds or more there after the change, or one for a fall of
GAIN_ONCE; the noise from the state before (`side_noise`); "loss shown" the same rule the other way.
`frames compare places` and `frames compare <code>` still give the verdicts place by place.

**Activity** (`activity_at`, T662, the owner's words of 2026-12-12; PERFORMANCE.md decision 6 and
*Reading a capture*): inside each situation, after the ship rows, a row per activity, every ship
pooled. Each second gets one, the first that fits: a jump-point transit (from a press of the MTQ's
"FD" key, *Request Jump*, to the first place line in another system within JUMP_MAX: the log has no
line for the tunnel), whose seconds go to a group of their own, TRANSITS, whatever the gateway; in a
seat, the operator mode of the page (`page` lines' `op`): mining, salvage or scanning; Guns or Missile
mode with a fire press within FIRE_WINDOW, ship combat; with the rig recorded, flying (a strafe,
reverse or boost press, or a stick, twist or throttle axis moving, within FLY_WINDOW) or "seated, rig
idle"; on foot, a combat job of the owner's list in progress (from the session log's contracts, never
at a station or a city), EVA (the telemetry's `locomotion`), a search job in progress, or "on foot,
other" (the telemetry's ON_FOOT); anything else "activity unknown" (no recording, the telemetry silent,
a seat not known). The recording is the one in data/record that overlaps the run most
(`_record_finder`, `read_recording`); the Xbox pad's presses are not recorded, so the telemetry's
locomotion stands for it. The windows were checked against the recordings of December (PERFORMANCE.md,
*Reading a capture*); FIRE_WINDOW could not be: no recording has a fire press in Guns or Missile mode.

**GPU memory** (T684, 2026-12-13): a run file may hold `vram` lines, one a second,
`{"k": "vram", "t", "used", "total"}` in whole MiB: the card's memory in use by every program, read
through NVML by the capture's source (framecap.py, *GPU memory*), not the game's share. `gather` joins
them to the rows (`join_vram`): each row gets the highest sample of its own second and of the whole
seconds its longest frame ran on into, before the next row's second (so a stall's memory goes with the
frame that stalled), and each run's worst seconds are marked: the WORST_SHARE of its rows with a sample
(at least one) whose longest frame is longest. `vram_figures` gives, for any set of rows: the seconds
sampled, the peak and the median (nearest rank), the seconds near full (NEAR_FULL of the card's total or
more), and how many of the runs' worst seconds fall in the set and how many of those were near full.
`frames compare` prints them per group, situation, ship and activity for each settings state that has a
sample (`render_vram`), and `frames read <run>` per place. A run from before T684 has no `vram` line and
gives no figure.

**What a reader takes:** a run file with no `end` line and a last line cut short (a power loss), a
line of an unknown kind (skipped), a row whose fields are not usable numbers (skipped, `row_ok`). A
`head` of another version is an error that names it. A PresentMon CSV in either spelling of the
columns.
"""
import bisect
import csv
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path

from .winutil import open_shared

# The numbers (the design's; do not change them without the plan).
GPU_BOUND = 0.90        # GPU busy / frame time at or over it: GPU-bound
CPU_WAIT = 0.10         # below GPU_BOUND: CPU wait / frame time at or over it is capped
LOCK_TOL = 0.06         # a frame time within this share of R of a whole multiple of R is on the refresh grid
LOCK_SHARE = 0.80       # a second is locked when this share of its frames, or more, is on the grid
LOCK_MIN_FRAMES = 5     # a second of fewer frames has no lock reading (None)
NAMED_AT = 0.60         # a stretch is named for a reading that holds this share of its time, else "mixed"
GAIN = 0.10             # a real gain: the median frame time lower by this, in two runs...
GAIN_ONCE = 0.20        # ... or by this (and more than twice the noise), in one
NOISE_FLOOR = 0.05      # the noise is never taken as less
MIN_STRETCH = 60        # seconds of rows a place needs to be read
BAND_BASE = 2.0         # the histogram's first band starts here (ms)
BAND_RATIO = 1.05       # each band is this much wider than the one before
BANDS = 114             # bands 0 to 113 (2 ms to about 496 ms)
NEAR_FULL = 0.95        # GPU memory (T684): a second at this share of the card's total or more is near full
WORST_SHARE = 0.01      # ... and a run's worst seconds are this share of its sampled seconds (at least one)

VERSION = 1                                  # the run file's `head` version this reader reads
KINDS = ("head", "place", "s", "vram", "end")    # the run file's kinds of line (`vram` since T684)
FOLDER = "frames"                            # under the data folder: run files and the readings file
READINGS = "readings.jsonl"
PROCESS = "StarCitizen.exe"                  # a CSV's rows of other processes are left out
NAMES = {"gpu": "GPU-bound", "cpu": "CPU-bound", "cap": "capped", "unk": "unknown"}
KIND_KEYS = ("gpu", "cpu", "cap", "unk")     # an `s` row's milliseconds per reading
RULES = {"gpu": GPU_BOUND, "wait": CPU_WAIT, "lock_tol": LOCK_TOL, "lock_share": LOCK_SHARE}   # the head's `rules`
UNKNOWN = "unknown"                          # the name of a place with no code

# graphics_settings: the attributes of the game's settings file that touch the frame rate.
SETTINGS = ("SysSpec", "Upscaling", "UpscalingTechnique", "UpscalingModel", "VSync", "WindowMode", "HDR",
            "MotionBlur", "FilmGrain", "ChromaticAberration", "Sharpening",
            "FOV")    # the vertical angle (T675): runs recorded by a service from before T675 do not carry it
SETTINGS_PREFIX = "SysSpec_"                 # and every attribute named so
ATTRIBUTES = ("user", "client", "0", "Profiles", "default", "attributes.xml")   # under the LIVE folder

# Game.log's start lines [seen 2026-12-11]: "[VK] Chosen Vulkan GPU Device (...)", "Change resolution:
# <w>x<h> HDR (Borderless at <hz>Hz)", "Reallocating render resources with scale factor 0.50 (<w>x<h>)".
# No D3D line is in any log on this PC, so the D3D pattern is a guess [verify].
_VULKAN = re.compile(r"Chosen Vulkan GPU Device")
_D3D = re.compile(r"\b(D3D1[12])\b.*\b(?:adapter|device)\b", re.IGNORECASE)
_MODE = re.compile(r"Change resolution:[^(]*\(\s*([A-Za-z]+)(?:\s+at\s+([0-9]+(?:\.[0-9]+)?)\s*Hz)?")
_SCALE = re.compile(r"Reallocating render resources with scale factor ([0-9]+(?:\.[0-9]+)?)")

# A PresentMon capture CSV's columns, the capture app's spelling first, the console's second
# [ref, PERFORMANCE.md's table, from Intel's two README files].
CSV_COLUMNS = (("app", ("Application",)),
               ("busy", ("CPUBusy", "MsCPUBusy")),
               ("wait", ("CPUWait", "MsCPUWait")),
               ("gpu", ("GPUBusy", "MsGPUBusy")),
               ("shown", ("DisplayedTime",)))
CSV_FRAME = ("FrameTime", "MsBetweenAppStart")      # absent: CPU busy + CPU wait (they equal it)
CSV_SWAPCHAIN = "SwapChainAddress"                  # several: the one with the most frames is read
CSV_MOST_COMMON = (("present_mode", "PresentMode"), ("sync_interval", "SyncInterval"),
                   ("allows_tearing", "AllowsTearing"))
# Optional telemetry columns, matched by the start of their name (units may follow) [verify: the
# names are not checked against a real capture].
CSV_TELEMETRY = (("gpu_mem_max", "GPUMemUsed", "max"), ("gpu_power_avg", "GPUPower", "avg"),
                 ("cpu_power_avg", "CPUPower", "avg"))


# ---------------------------------------------------------------------------- one frame


def _number(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s is not a number: %r" % (what, value))
    if not math.isfinite(value):
        raise ValueError("%s is not a finite number: %r" % (what, value))
    return float(value)


def classify(frame_ms, cpu_wait_ms, gpu_busy_ms, shown, locked):
    """"gpu", "cpu", "cap", "unk" or "drop" for one frame, `locked` its second's lock (True, False or
    None, from `locked_second`), by the ruling's six steps. A frame time of 0 or less, a value that is
    not a finite number (also for a frame not shown) or a lock that is not True, False or None raises
    ValueError."""
    t = _number(frame_ms, "frame time")
    w = _number(cpu_wait_ms, "CPU wait")
    g = _number(gpu_busy_ms, "GPU busy")
    if t <= 0:
        raise ValueError("frame time is not above 0: %r" % (frame_ms,))
    if locked is not None and locked is not True and locked is not False:
        raise ValueError("a lock is True, False or None: %r" % (locked,))
    if not shown:
        return "drop"
    if g / t >= GPU_BOUND:
        return "gpu"
    if w / t >= CPU_WAIT:
        return "cap"
    if locked is True:
        return "cap"
    if locked is None:
        return "unk"
    return "cpu"


def locked_second(frame_times, refresh_ms):
    """Is a second's frame pacing locked to the screen's refresh? None when `refresh_ms` (R) is None or
    not a number above 0, or with fewer than LOCK_MIN_FRAMES frame times; True when LOCK_SHARE of them
    or more are within LOCK_TOL * R of the nearest whole multiple k >= 1 of R; else False. A frame
    time that is not a finite number raises ValueError."""
    times = [_number(v, "frame time") for v in frame_times]
    if (refresh_ms is None or isinstance(refresh_ms, bool) or not isinstance(refresh_ms, (int, float))
            or not math.isfinite(refresh_ms) or refresh_ms <= 0 or len(times) < LOCK_MIN_FRAMES):
        return None
    r = float(refresh_ms)
    on = sum(1 for v in times if abs(v - max(1, round(v / r)) * r) <= LOCK_TOL * r + 1e-9)
    return on >= LOCK_SHARE * len(times) - 1e-9


def _band_start(i):
    return BAND_BASE * BAND_RATIO ** i


def band(ms):
    """The histogram band (0 to BANDS-1) of a frame time in ms."""
    v = _number(ms, "frame time")
    if v < _band_start(1):
        return 0
    if v >= _band_start(BANDS - 1):
        return BANDS - 1
    i = min(max(int(math.floor(math.log(v / BAND_BASE) / math.log(BAND_RATIO))), 0), BANDS - 1)
    while i < BANDS - 1 and v >= _band_start(i + 1):      # the logarithm can land one off at an edge
        i += 1
    while i > 0 and v < _band_start(i):
        i -= 1
    return i


def band_middle(i):
    """The frame time (ms) a band is counted at: its geometric middle."""
    if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < BANDS:
        raise ValueError("no band %r: the bands run from 0 to %d" % (i, BANDS - 1))
    return BAND_BASE * BAND_RATIO ** (i + 0.5)


# ---------------------------------------------------------------------------- one second


def second_row(t, frames, refresh_ms=None):
    """The run file's `s` row for the whole second `t` (Unix time, or seconds from a CSV's start) from
    a list of (frame_ms, cpu_busy_ms, cpu_wait_ms, gpu_busy_ms, shown) tuples, every frame (shown or
    not) counted in the second's lock with `refresh_ms` (the screen's refresh interval, None when not
    known); None for an empty list. Floats are rounded to 0.1 ms. CPU busy is carried in the tuple and
    not used by the rules. A frame `classify` refuses raises its ValueError, and so does a `t` that is
    not a whole number. This signature is fixed: the capture (framecap.py) calls it as
    `second_row(t, frames)`, the service through `functools.partial(second_row, refresh_ms=...)`."""
    frames = list(frames)
    if not frames:
        return None
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) or t != int(t):
        raise ValueError("not a whole second: %r" % (t,))
    locked = locked_second([f[0] for f in frames], refresh_ms)
    spent = dict.fromkeys(KIND_KEYS, 0.0)
    total = longest = 0.0
    dropped = 0
    hist = Counter()
    for frame_ms, _cpu_busy_ms, cpu_wait_ms, gpu_busy_ms, shown in frames:
        kind = classify(frame_ms, cpu_wait_ms, gpu_busy_ms, shown, locked)
        frame_ms = float(frame_ms)
        total += frame_ms
        longest = max(longest, frame_ms)
        hist[band(frame_ms)] += 1
        if kind == "drop":
            dropped += 1
        else:
            spent[kind] += frame_ms
    return {"k": "s", "t": int(t), "n": len(frames), "ms": round(total, 1), "max": round(longest, 1),
            "gpu": round(spent["gpu"], 1), "cpu": round(spent["cpu"], 1), "cap": round(spent["cap"], 1),
            "unk": round(spent["unk"], 1), "lock": None if locked is None else int(locked),
            "drop": dropped, "h": {str(i): hist[i] for i in sorted(hist)}}


def _count(v, low):
    return isinstance(v, int) and not isinstance(v, bool) and v >= low


def _ms(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def row_ok(row):
    """True for an `s` row whose fields a reader can use: counts whole numbers, times finite and not
    negative, `lock` 1, 0 or null, a histogram with at least one band, each within range. Readers skip
    any other row."""
    if not isinstance(row, dict) or not _count(row.get("n"), 1) or not _count(row.get("drop"), 0):
        return False
    if not all(_ms(row.get(key)) for key in ("ms", "max") + KIND_KEYS):
        return False
    if "lock" not in row or row["lock"] not in (0, 1, None) or isinstance(row["lock"], (bool, float)):
        return False
    h = row.get("h")
    if not isinstance(h, dict) or not h:
        return False
    for key, count in h.items():
        if not (isinstance(key, str) and key.isdigit() and int(key) < BANDS and _count(count, 1)):
            return False
    return True


# ---------------------------------------------------------------------------- figures


def histogram(rows):
    """The summed histogram (band -> count) of usable `s` rows."""
    hist = Counter()
    for row in rows:
        for key, count in row["h"].items():
            hist[int(key)] += count
    return hist


def rank_ms(hist, share):
    """The frame time (a band's middle) at the nearest rank of `share` of the histogram's frames."""
    total = sum(hist.values())
    rank = max(1, math.ceil(share * total - 1e-9))
    seen = 0
    for i in sorted(hist):
        seen += hist[i]
        if seen >= rank:
            return band_middle(i)
    return band_middle(max(hist))


def figures(rows):
    """One place's figures from its `s` rows (the readings file's keys), or None with no usable row."""
    rows = [row for row in rows if row_ok(row)]
    if not rows:
        return None
    frames = sum(row["n"] for row in rows)
    total = sum(row["ms"] for row in rows)
    spent = {kind: sum(row[kind] for row in rows) for kind in KIND_KEYS}
    shown_time = sum(spent.values())
    locked_time = sum(row["ms"] for row in rows if row["lock"] == 1)
    share = {kind: (spent[kind] / shown_time if shown_time > 0 else 0.0) for kind in spent}
    hist = histogram(rows)
    reading = "mixed"
    for kind in KIND_KEYS:
        if share[kind] >= NAMED_AT:
            reading = NAMES[kind]
    return {"seconds": len(rows), "frames": frames,
            "fps": round(1000.0 * frames / total, 1) if total > 0 else None,
            "median_ms": round(rank_ms(hist, 0.50), 1), "low1_fps": round(1000.0 / rank_ms(hist, 0.99), 1),
            "gpu_share": round(share["gpu"], 2), "cpu_share": round(share["cpu"], 2),
            "capped_share": round(share["cap"], 2), "unknown_share": round(share["unk"], 2),
            "locked_share": round(locked_time / total, 2) if total > 0 else 0.0, "reading": reading,
            "dropped": sum(row["drop"] for row in rows)}


# ---------------------------------------------------------------------------- run files


def _note(problems, text):
    if problems is not None:
        problems.append(text)


def read_run(path, problems=None):
    """Yield a run file's lines as dicts. A line that is not whole JSON (one cut short) and a line of
    an unknown kind are skipped, each noted in `problems` when a list is given. A `head` whose `v` is
    not VERSION raises ValueError naming the version."""
    path = Path(path)
    with open(path, "rb") as f:
        for number, raw in enumerate(f, 1):
            text = raw.strip()
            if not text:
                continue
            try:
                line = json.loads(text.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                _note(problems, "line %d is not whole (cut short?)" % number)
                continue
            if not isinstance(line, dict) or line.get("k") not in KINDS:
                kind = line.get("k") if isinstance(line, dict) else None
                _note(problems, "line %d is of an unknown kind (%s)" % (number, json.dumps(kind)[:40]))
                continue
            if line["k"] == "head":
                v = line.get("v")
                if not (type(v) is int and v == VERSION):
                    raise ValueError("%s is a run file of version %s; this reader reads version %d"
                                     % (path.name, json.dumps(v)[:20], VERSION))
            yield line


def _place_key(line):
    code = line.get("code")
    seat = line.get("seat")
    return (code if isinstance(code, str) and code else None, seat if isinstance(seat, bool) else None)


def gather(lines):
    """(head, end time, places) of a run's lines: places maps (code, seat) to {"name", "rows"}, in the
    order they first had a row. The end time is the `end` line's, else the latest time seen."""
    head = None
    end = None
    last = None
    here = (None, None)
    names = {}
    groups = {}
    mem = {}
    for line in lines:
        kind = line.get("k")
        t = line.get("t")
        if _count(t, 0):
            last = t if last is None else max(last, t)
        if kind == "head" and head is None:
            head = line
        elif kind == "place":
            here = _place_key(line)
            name = line.get("name")
            if here[0] is None:
                names[here] = UNKNOWN
            elif isinstance(name, str) and name:
                names[here] = name
        elif kind == "s" and row_ok(line):
            groups.setdefault(here, {"name": None, "rows": []})["rows"].append(line)
        elif kind == "vram" and vram_ok(line):
            if t not in mem or line["used"] > mem[t][0]:
                mem[t] = (line["used"], line["total"])
        elif kind == "end" and _count(t, 0):
            end = t
    for key, group in groups.items():
        group["name"] = names.get(key) or key[0] or UNKNOWN
    join_vram([row for group in groups.values() for row in group["rows"]], mem)
    return head, (end if end is not None else last), groups


def vram_ok(line):
    """True for a `vram` line a reader can use: `t` and `used` whole numbers not below 0, `total` above 0."""
    return (isinstance(line, dict) and _count(line.get("t"), 0) and _count(line.get("used"), 0)
            and _count(line.get("total"), 1))


def join_vram(rows, samples):
    """Join a run's GPU memory to its `s` rows, in place (called again, it gives the same): `_vram` and
    `_vram_total` on a row are the highest sample (MiB) of the row's own second and of the whole seconds
    its longest frame ran on into, before the next row's second, with that sample's total; a row none of
    whose seconds has a sample gets neither. Then `_worst` marks the run's worst seconds: the WORST_SHARE
    of the rows with a sample (at least one) whose longest frame is longest, the earlier first on a tie.
    `samples`: second -> (used MiB, total MiB)."""
    timed = sorted((r for r in rows if _count(r.get("t"), 0)), key=lambda r: r["t"])
    for r in timed:
        for key in ("_vram", "_vram_total", "_worst"):
            r.pop(key, None)
    if not samples:
        return
    times = sorted(samples)
    for i, r in enumerate(timed):
        last = r["t"] + int(r["max"] // 1000)
        if i + 1 < len(timed):
            last = min(last, timed[i + 1]["t"] - 1)
        lo, hi = bisect.bisect_left(times, r["t"]), bisect.bisect_right(times, last)
        if lo < hi:
            r["_vram"], r["_vram_total"] = max((samples[x] for x in times[lo:hi]), key=lambda s: s[0])
    sampled = [r for r in timed if "_vram" in r]
    if sampled:
        worst = max(1, math.ceil(WORST_SHARE * len(sampled) - 1e-9))
        for r in sorted(sampled, key=lambda r: (-r["max"], r["t"]))[:worst]:
            r["_worst"] = True


def vram_figures(rows):
    """The GPU memory of some rows, joined by `join_vram` (any runs): None when none has a sample; else
    {"seconds": the rows with a sample, "total_mib": the largest total among them, "peak_mib", "median_mib"
    (nearest rank), "near_seconds": the rows at NEAR_FULL of their sample's total or more, "worst": the rows
    marked among their run's worst seconds, "worst_near": those of them near full}."""
    rows = [r for r in rows if "_vram" in r]
    if not rows:
        return None

    def near(r):
        return r["_vram"] >= NEAR_FULL * r["_vram_total"]
    used = sorted(r["_vram"] for r in rows)
    worst = [r for r in rows if r.get("_worst")]
    return {"seconds": len(rows), "total_mib": max(r["_vram_total"] for r in rows), "peak_mib": used[-1],
            "median_mib": used[max(1, math.ceil(0.5 * len(used) - 1e-9)) - 1],
            "near_seconds": sum(1 for r in rows if near(r)), "worst": len(worst),
            "worst_near": sum(1 for r in worst if near(r))}


def places(lines, run=None):
    """One readings-file line per place the run spent MIN_STRETCH seconds of rows or more in (all its
    stretches there added up), the head's `settings` and `picture` copied in. `run`: the run file's
    name, for the line's `run`."""
    head, end, groups = gather(lines)
    return [reading_line(run, end, key, group, head) for key, group in groups.items()
            if len(group["rows"]) >= MIN_STRETCH]


def reading_line(run, end, key, group, head):
    """The readings-file line of one place of `gather`."""
    rows = group["rows"]
    line = {"run": run, "end": end, "code": key[0], "name": group["name"], "seat": key[1]}
    line.update(figures(rows))
    half = len(rows) // 2
    line["halves_ms"] = [round(rank_ms(histogram(part), 0.50), 1) if part else None
                         for part in (rows[:half], rows[half:])]
    head = head or {}
    line["settings"] = head.get("settings") if isinstance(head.get("settings"), dict) else None
    line["picture"] = head.get("picture") if isinstance(head.get("picture"), dict) else None
    return line


def read_readings(path):
    """The readings file's lines (dicts), a line cut short or not an object skipped; [] when the file
    does not exist."""
    path = Path(path)
    if not path.exists():
        return []
    out = []
    with open(path, "rb") as f:
        for raw in f:
            try:
                line = json.loads(raw.strip().decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue
            if isinstance(line, dict):
                out.append(line)
    return out


# ---------------------------------------------------------------------------- PresentMon CSV


def _float(text):
    try:
        v = float(text)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _column(where, spellings, path):
    for name in spellings:
        if name in where:
            return where[name]
    raise ValueError("%s has no column %s" % (path.name, " or ".join(spellings)))


def _refresh(hz):
    """The refresh interval (ms) of a refresh rate, None for None; anything but a number above 0 raises."""
    if hz is None:
        return None
    if isinstance(hz, bool) or not isinstance(hz, (int, float)) or not math.isfinite(hz) or hz <= 0:
        raise ValueError("not a refresh rate: %r" % (hz,))
    return 1000.0 / hz


def read_csv_detail(path, hz=None):
    """(rows, skipped, extras) of a PresentMon capture CSV: the `s` rows of StarCitizen.exe's frames
    (`second_row`; `t` counts whole seconds from the capture's first frame, by the frames' own times
    added up, so no time column is needed; each second's lock with `hz`, the screen's refresh rate,
    and without it not known, so frames neither GPU-bound nor waiting read "unk"), the number of the
    game's rows that could not be read, and
    `extras`: the most common present mode, sync interval and tearing flag, the telemetry columns'
    figures when the file has them, and the number of swap chains. A file with neither spelling of a
    needed column raises ValueError naming it."""
    path = Path(path)
    refresh_ms = _refresh(hz)
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = [name.strip() for name in next(reader, [])]
        where = {}
        for i, name in enumerate(header):
            where.setdefault(name, i)
        at = {key: _column(where, spellings, path) for key, spellings in CSV_COLUMNS}
        at["frame"] = next((where[n] for n in CSV_FRAME if n in where), None)
        chain_at = where.get(CSV_SWAPCHAIN)
        common = {key: (where.get(name), Counter()) for key, name in CSV_MOST_COMMON}
        telemetry = {}
        for key, prefix, how in CSV_TELEMETRY:
            i = next((n for i_name, n in where.items() if i_name.startswith(prefix)), None)
            if i is not None:
                telemetry[key] = (i, how, [])
        need = max(i for i in at.values() if i is not None)
        chains = {}
        skipped = 0
        for row in reader:
            if len(row) <= at["app"] or row[at["app"]].strip().lower() != PROCESS.lower():
                continue
            if len(row) <= need:
                skipped += 1
                continue
            shown = row[at["shown"]].strip().upper() not in ("", "NA")
            busy, wait, gpu = (_float(row[at[key]]) for key in ("busy", "wait", "gpu"))
            if at["frame"] is not None:
                frame = _float(row[at["frame"]])
            else:
                frame = busy + wait if busy is not None and wait is not None else None
            if not shown:              # a frame never shown is not classified: its CPU and GPU may be NA
                busy, wait, gpu = (0.0 if v is None else v for v in (busy, wait, gpu))
            if frame is None or frame <= 0 or None in (busy, wait, gpu):
                skipped += 1
                continue
            chain = row[chain_at].strip() if chain_at is not None and chain_at < len(row) else ""
            chains.setdefault(chain, []).append((frame, busy, wait, gpu, shown))
            for i, counter in common.values():
                if i is not None and i < len(row):
                    counter[row[i].strip()] += 1
            for i, _how, values in telemetry.values():
                v = _float(row[i]) if i < len(row) else None
                if v is not None:
                    values.append(v)
    frames = max(chains.values(), key=len) if chains else []
    rows = []
    clock = 0.0
    second = None
    held = []
    for frame in frames:
        s = int(math.floor(clock / 1000.0))
        if second is not None and s != second:
            rows.append(second_row(second, held, refresh_ms))
            held = []
        second = s
        held.append(frame)
        clock += frame[0]
    if held:
        rows.append(second_row(second, held, refresh_ms))
    extras = {key: (counter.most_common(1)[0][0] if counter else None) for key, (_i, counter) in common.items()}
    for key, _prefix, _how in CSV_TELEMETRY:
        values = telemetry[key][2] if key in telemetry else []
        if not values:
            extras[key] = None
        elif telemetry[key][1] == "max":
            extras[key] = round(max(values), 1)
        else:
            extras[key] = round(sum(values) / len(values), 1)
    extras["swap_chains"] = len(chains)
    return rows, skipped, extras


def read_csv(path, hz=None):
    """The `s` rows of a PresentMon capture CSV (see read_csv_detail)."""
    return read_csv_detail(path, hz)[0]


# ---------------------------------------------------------------------------- the settings in force


def graphics_settings(live):
    """{"settings": {...}, "picture": {...}} for a game LIVE folder. Settings: SysSpec, every SysSpec_*
    of attributes.xml and the rest of SETTINGS, each its value as the file writes it (a string), null
    when not in the file (the game's default). Picture: `renderer`, `mode`, `hz` (the refresh rate) and
    `scale` from the last matching start lines of Game.log, null when not found. Reads only; a missing
    or unreadable file gives nulls. No width, height or device name goes into the result (the refresh
    rate does, by the ruling of 2026-12-11: the run file is private). Both files are opened through
    `open_shared` (SV-6): the settings file read whole and closed before it is parsed, the log read a
    line at a time through the shared handle; never Python's own open, whose handle does not share
    delete and so stops the game renaming or replacing the file while it is held."""
    live = Path(live)
    attrs = {}
    try:
        with open_shared(live.joinpath(*ATTRIBUTES)) as f:
            data = f.read()
        root = ET.fromstring(data)
        for attr in root.iter("Attr"):
            name, value = attr.get("name"), attr.get("value")
            if name is not None:
                attrs[name] = value
    except (OSError, ET.ParseError):
        attrs = {}
    names = [SETTINGS[0]] + sorted(n for n in attrs if n.startswith(SETTINGS_PREFIX)) + list(SETTINGS[1:])
    settings = {name: attrs.get(name) for name in names}
    picture = {"renderer": None, "mode": None, "hz": None, "scale": None}
    try:
        with open_shared(live / "Game.log") as raw, \
                io.TextIOWrapper(io.BufferedReader(raw), encoding="utf-8", errors="replace") as f:
            for text in f:
                if _VULKAN.search(text):
                    picture["renderer"] = "Vulkan"
                    continue
                m = _D3D.search(text)
                if m:
                    picture["renderer"] = m.group(1).upper()
                    continue
                m = _MODE.search(text)
                if m:
                    picture["mode"] = m.group(1)
                    picture["hz"] = float(m.group(2)) if m.group(2) else None
                    continue
                m = _SCALE.search(text)
                if m:
                    picture["scale"] = float(m.group(1))
    except OSError:
        picture = {"renderer": None, "mode": None, "hz": None, "scale": None}
    return {"settings": settings, "picture": picture}


# ---------------------------------------------------------------------------- the gain rule


def _reading_ok(r):
    return (isinstance(r, dict) and _ms(r.get("median_ms")) and r["median_ms"] > 0
            and _ms(r.get("low1_fps")) and r["low1_fps"] > 0)


def _settings_of(r):
    return r.get("settings") if isinstance(r.get("settings"), dict) else None


def _when(r):
    return r.get("end") if _count(r.get("end"), 0) else 0


def noise_of(readings):
    """The noise at a place from readings with nothing changed between them: the largest difference in
    median frame time between two of them, as a share of the larger; with one reading, its two halves
    (`halves_ms`); never under NOISE_FLOOR."""
    medians = [r["median_ms"] for r in readings]
    spread = 0.0
    if len(medians) >= 2:
        spread = (max(medians) - min(medians)) / max(medians)
    elif readings:
        halves = readings[0].get("halves_ms")
        if isinstance(halves, list) and len(halves) == 2 and all(_ms(h) and h > 0 for h in halves):
            spread = abs(halves[0] - halves[1]) / max(halves)
    return max(spread, NOISE_FLOOR)


def _summary(group):
    return {"captures": len(group), "runs": sorted({r["run"] for r in group if isinstance(r.get("run"), str)}),
            "median_ms": round(sum(r["median_ms"] for r in group) / len(group), 1),
            "low1_fps": round(sum(r["low1_fps"] for r in group) / len(group), 1),
            "settings": _settings_of(group[-1])}


# The plan's changes that are one change made of several attributes (PERFORMANCE.md, *The changes,
# ranked*): a difference wholly inside one of these sets is judged as one change, named so (the lead's
# word of 2026-12-12, ~11:46 AM, T662: change 5 was made while change 2 was still measured, and the
# DLSS-only runs are its before state). The first set that holds every difference names it, so the film
# effects alone stay "film effects". "film effects + FOV" (T675): the FOV was made 55 to 49 on
# 2026-12-12, ~3:15 PM, before change 5's verdict, so from the next session the settings differ from the
# DLSS-only runs in both; the runs before T675 carry no FOV, so its "from" reads "-".
CHANGE_SETS = (("film effects", ("MotionBlur", "FilmGrain", "ChromaticAberration")),
               ("film effects + FOV", ("MotionBlur", "FilmGrain", "ChromaticAberration", "FOV")))


def settings_change(old, new):
    """(changes, change) between two settings dicts: `changes` every attribute that differs, sorted;
    `change` {"setting", "from", "to"} when they differ in one attribute, or only in attributes of one
    CHANGE_SETS set (then `setting` is the set's name with its attributes, and `from` / `to` the set's
    values in its order joined by "/", "-" for an attribute not set); else None."""
    old, new = old or {}, new or {}
    changes = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    if len(changes) == 1:
        return changes, {"setting": changes[0], "from": old.get(changes[0]), "to": new.get(changes[0])}
    for word, names in CHANGE_SETS:
        if changes and set(changes) <= set(names):
            def values(s):
                return "/".join("-" if s.get(n) is None else str(s.get(n)) for n in names)
            return changes, {"setting": "%s (%s)" % (word, ", ".join(names)), "from": values(old), "to": values(new)}
    return changes, None


def compare(readings, code, seat):
    """*What counts as a real gain* at the place (code, seat), from readings-file lines: a dict with
    `verdict` ("real gain", "no gain shown", "not enough captures" or "more than one change"),
    `before` and `after` (captures, their runs, mean median frame time and 1 % low, settings),
    `change` ({"setting", "from", "to"} or None), `changes` (every setting that differs), `noise`,
    `fall` (of the mean median) and `falls` (each later reading's). The newest settings group is
    judged against the group before it (groups ordered by their newest reading's `end`)."""
    mine = sorted((r for r in readings if _reading_ok(r) and r.get("code") == code and r.get("seat") == seat),
                  key=_when)
    out = {"code": code, "seat": seat, "name": next((r.get("name") for r in reversed(mine) if r.get("name")), None),
           "verdict": "not enough captures", "before": None, "after": None, "change": None, "changes": [],
           "noise": None, "fall": None, "falls": []}
    groups = {}
    for r in mine:
        groups.setdefault(state_key(_settings_of(r)), []).append(r)    # absent == null, as group_compare
    ordered = sorted(groups.values(), key=lambda g: _when(g[-1]))
    if not ordered:
        return out
    out["after"] = _summary(ordered[-1])
    if len(ordered) < 2:
        return out
    older, newer = ordered[-2], ordered[-1]
    out["before"] = _summary(older)
    old = _settings_of(older[-1]) or {}
    new = _settings_of(newer[-1]) or {}
    out["changes"], out["change"] = settings_change(old, new)
    if out["change"] is None:
        out["verdict"] = "more than one change"
        return out
    noise = noise_of(older)
    before_ms = sum(r["median_ms"] for r in older) / len(older)
    before_low = sum(r["low1_fps"] for r in older) / len(older)
    after_ms = sum(r["median_ms"] for r in newer) / len(newer)
    out["noise"] = round(noise, 3)
    out["fall"] = round((before_ms - after_ms) / before_ms, 3)
    once, passed = False, set()
    for r in newer:
        fall = (before_ms - r["median_ms"]) / before_ms
        low_ok = (before_low - r["low1_fps"]) / before_low <= noise
        out["falls"].append(round(fall, 3))
        if low_ok and fall >= GAIN_ONCE and fall > 2 * noise:
            once = True
        if low_ok and fall >= GAIN and fall > noise:
            passed.add(r["run"] if isinstance(r.get("run"), str) else id(r))
    if once or len(passed) >= 2:
        out["verdict"] = "real gain"
    elif passed and len(newer) < 2:
        out["verdict"] = "not enough captures"
    else:
        out["verdict"] = "no gain shown"
    return out


# ---------------------------------------------------------------------------- groups (T659)

# The owner's rule of 2026-12-12 (PERFORMANCE.md, decision 6): judge by group, not by single place. A
# group is a star system and a kind of place; inside it, in a seat and on foot are separate rows, and
# under each the ship (the client draws each ship's model and interior, and the stations share their
# assets). A place's kind is its kind in dashboard/reference/locations.json, read only.
KIND_WORDS = (("stations", ("station", "gateway")),
              ("cities", ("landing zone",)),
              ("outposts", ("outpost", "asteroid base", "point of interest", "comm array")),
              ("planets and moons", ("planet", "moon")),
              ("fields, belts and jump points", ("field", "asteroid cluster", "belt", "jump point",
                                                 "transit point", "orbital marker", "star", "system")))
MISSION_SITES = "mission sites"          # a code made up per mission or player (names.DYNAMIC_RE): in no table
BETWEEN = "no place"                     # a null code: in transit, in open space, or before the first place
NOT_IN_TABLE = "places not in the table"
OTHER_KIND = "other places"              # a table kind KIND_WORDS does not name
NO_SYSTEM = "system not known"
SITUATIONS = ((True, "in a seat"), (False, "on foot"), (None, "seat not known"))
PLACES = "places"                        # `frames compare places`: the verdicts place by place (readings file)
RUN_GLOB = "run-*.jsonl"


def where_of(code, names=None):
    """(system, kind) of a place code, the group it belongs to: the system and the kind word from the
    location table `names` (a names.LocationNames); NO_SYSTEM where the table gives no system; a null
    code BETWEEN, a code made up per mission MISSION_SITES, a code the table does not hold
    NOT_IN_TABLE. Never a guess from the code's spelling."""
    if not isinstance(code, str) or not code:
        return NO_SYSTEM, BETWEEN
    from .names import DYNAMIC_RE
    if DYNAMIC_RE.match(code):
        return NO_SYSTEM, MISSION_SITES
    entry = names.entry(code) if names is not None else {}
    if not entry:
        return NO_SYSTEM, NOT_IN_TABLE
    system = entry.get("system") if isinstance(entry.get("system"), str) and entry.get("system") else NO_SYSTEM
    kind = entry.get("kind")
    return system, next((word for word, kinds in KIND_WORDS if kind in kinds), OTHER_KIND)


def state_key(settings):
    """A settings state's key: its attributes with a value, sorted (an attribute absent from the game's
    file and one read as null are the same state)."""
    return json.dumps({k: v for k, v in (settings or {}).items() if v is not None}, sort_keys=True)


def group_title(system, kind):
    if kind == TRANSITS:
        return "%s (between systems)" % TRANSITS
    return "%s %s" % (system, kind) if system != NO_SYSTEM else "%s (%s)" % (kind, NO_SYSTEM)


def ship_timeline(log_path, names=None):
    """The ship the dashboard's own log reading (scdash/state.py) has the user aboard, through one
    session log: [(t, ship name or None, aboard)], one entry each time either changes. Aboard is the
    ship's channel joined and not left (`State.ship`); the log never records sitting down, and a
    channel notice can be missing [ref, state.py], so `aboard` is the log's word, no more."""
    return log_timeline(log_path, names)[0]


def log_timeline(log_path, names=None):
    """One read of a session log: (`ship_timeline`'s marks, `jobs_of` the log's contracts), the
    contracts as the dashboard's own reading keeps them (`State.contracts`: title, accepted, ended), a
    contract with no end running to the log's last event."""
    from .pipeline import LogReader
    marks = []
    states = []
    last = [None]

    class _Reader(LogReader):
        def _new_state(self):
            st = LogReader._new_state(self)
            apply = st.apply

            def tracked(ev):
                out = apply(ev)
                sh = st.ship if isinstance(st.ship, dict) else {}
                name = sh.get("name") if isinstance(sh.get("name"), str) and sh.get("name") else None
                now = (name, bool(sh.get("aboard")) and name is not None)
                t = getattr(ev, "t", None)
                if _time(t):
                    last[0] = t if last[0] is None else max(last[0], t)
                if isinstance(t, (int, float)) and not isinstance(t, bool) and (not marks or marks[-1][1:] != now):
                    marks.append((float(t),) + now)
                return out
            st.apply = tracked
            states.append(st)
            return st

    reader = _Reader(log_path, names)
    while reader.poll() == "read":
        pass
    reader.finish()
    contracts = [c for st in states for c in (st.contracts.values() if isinstance(st.contracts, dict) else ())]
    return marks, jobs_of(contracts, last[0])


def ship_at(marks, t):
    """(ship name or None, aboard) at time `t` from `ship_timeline`'s marks; None when `marks` is None
    (no log for the run) or `t` is not a number."""
    if marks is None or isinstance(t, bool) or not isinstance(t, (int, float)):
        return None
    now = (None, False)
    for mark in marks:
        if mark[0] > t:
            break
        now = mark[1:]
    return now


def ship_word(seat, now):
    """The ship row's words for a second: in a seat, the ship whose channel is open, else "unknown
    ship"; on foot, "<ship>'s channel open" or "no ship channel open", never "aboard": the channel stays
    open on foot outside the ship [seen: Dec 12, 448 s on foot in the Moraine base with the M80's
    channel open]; with no log "channel not known"; no ship row for a seat not known (None)."""
    if seat is None:
        return None
    name, aboard = now if now is not None else (None, False)
    if seat is True:
        return name if (now is not None and aboard and name) else "unknown ship"
    if now is None:
        return "channel not known"
    return "%s's channel open" % name if aboard and name else "no ship channel open"


# What the user was doing, second by second (T662, the owner's words of 2026-12-12, PERFORMANCE.md
# decision 6 and *Reading a capture*): a split inside each group, so a verdict compares like with like.
# The sources: the session recording of the run (data/record, recorder.py: the rig's presses and axis
# spans, the telemetry's locomotion, the page's operator mode), the session log's contracts (the
# dashboard's own reading, state.py), and the run's own place lines. Anything they do not show is
# ACT_UNKNOWN, never a guess.
RECORD_FOLDER = "record"                 # beside the frames folder: the session recorder's files
ACT_UNKNOWN = "activity unknown"
TRANSITS = "jump-point transits"         # the group the transit seconds are pooled in, whatever the gateway
ACT_TRANSIT = "jump-point transit"
ACT_MINING = "mining"
ACT_SALVAGE = "salvage"
ACT_SCAN = "scanning"
ACT_SHIP_COMBAT = "ship combat"
ACT_FLYING = "flying"
ACT_IDLE = "seated, rig idle"
ACT_FOOT_COMBAT = "on-foot combat job"
ACT_EVA = "EVA"
ACT_SEARCH = "on foot, search job"
ACT_FOOT = "on foot, other"
ACTIVITIES = (ACT_TRANSIT, ACT_MINING, ACT_SALVAGE, ACT_SCAN, ACT_SHIP_COMBAT, ACT_FLYING, ACT_IDLE,
              ACT_FOOT_COMBAT, ACT_EVA, ACT_SEARCH, ACT_FOOT, ACT_UNKNOWN)
# The owner's classification of the jobs (Dec 12, ~11:22 AM): matched in the contract's title, case
# ignored. "Moraine Data Retrieval" is the Moraine asteroid base's job [inferred: the base Story 2 was
# fought in]; a stronghold's title holds the word.
COMBAT_JOBS = ("ship in distress", "idea for isaac", "stronghold", "moraine data retrieval")
SEARCH_JOBS = ("missing mining team", "crew hasn't checked in", "missing persons")
# The page's operator word (service.py's `op`: MINING in Mining mode while the laser is not tracked,
# operatormode.py) and the rule's (MINE, SALV) both counted.
OP_ACTIVITY = {"MINING": ACT_MINING, "MINE": ACT_MINING, "FRACTURE": ACT_MINING, "EXTRACT": ACT_MINING,
               "SALV": ACT_SALVAGE, "SALVAGE": ACT_SALVAGE, "SCN": ACT_SCAN}
COMBAT_OPS = ("GUN", "MSL")
JUMP_BUTTON = ("MTQ", 9)                 # the "FD" key: Jump Drive - Request Jump (root CLAUDE.md, section 4)
FIRE_BUTTONS = (("AB6", 1), ("AB6", 6), ("AB6", 2))      # guns group 1, group 2, launch missiles
FLY_BUTTONS = (("AB6", 25), ("AB6", 26), ("AB6", 27), ("AB6", 28), ("AB6", 29), ("MTQ", 65))   # strafes, reverse, boost
FLY_AXES = (("AB6", "X"), ("AB6", "Y"), ("AB6", "RZ"), ("MTQ", "RX"), ("MTQ", "RY"))         # stick, twist, throttle
# The windows, checked against the recordings of Dec 9 to 12 (PERFORMANCE.md, *Reading a capture*).
JUMP_MAX = 300           # seconds from the FD press to the arrival in another system, at most
FIRE_WINDOW = 60         # a fire press this near (either side) makes a second in Guns or Missile mode combat
FLY_WINDOW = 10          # a fly press or a moving axis this near (either side) makes a seated second flying
STAY_KINDS = ("stations", "cities")      # on foot here, a job in progress is not taken for the job's work


def read_recording(path):
    """The activity sources of one session recording (recorder.py's lines; a line it cannot read is
    skipped): {"start", "end" (epoch seconds), "rig" (the head's `rig` "on"), "loco" [(t, the
    telemetry's locomotion word or None)], "op" [(t, the page's operator word or None)], "presses"
    {(device, button): [t of each press]}, "moving" [(start, end) of each FLY_AXES span, from its
    `s` 1 line to its `s` 0 line, or the recording's end]}."""
    out = {"start": None, "end": None, "rig": False, "loco": [], "op": [], "presses": {}, "moving": []}
    spans = {}
    last = None
    with open(path, "rb") as f:
        for raw in f:
            try:
                d = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue
            if not isinstance(d, dict) or not _time(d.get("t")):
                continue
            t = d["t"] / 1000.0
            last = t if last is None else max(last, t)
            k = d.get("k")
            if k == "head" and out["start"] is None:
                out["start"], out["rig"] = t, d.get("rig") == "on"
            elif k == "end":
                out["end"] = t
            elif k == "tel" and isinstance(d.get("r"), dict) and "locomotion" in d["r"]:
                word = d["r"]["locomotion"]
                out["loco"].append((t, word if isinstance(word, str) else None))
            elif k == "page" and "op" in d:
                out["op"].append((t, d["op"] if isinstance(d["op"], str) else None))
            elif k == "btn" and d.get("v") == 1 and isinstance(d.get("d"), str) and type(d.get("b")) is int:
                out["presses"].setdefault((d["d"], d["b"]), []).append(t)
            elif k == "axis" and (d.get("d"), d.get("a")) in FLY_AXES:
                key = (d["d"], d["a"])
                if d.get("s") == 1:
                    spans.setdefault(key, t)
                elif d.get("s") == 0 and key in spans:
                    out["moving"].append((spans.pop(key), t))
    if out["end"] is None:
        out["end"] = last
    for begin in spans.values():
        out["moving"].append((begin, out["end"]))
    for times in out["presses"].values():
        times.sort()
    out["moving"].sort()
    return out


def _time(v):
    """A time or a count: a finite number, not a bool, not below 0."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def job_kind(title):
    """"combat" or "search" for a contract title of the owner's lists, else None."""
    low = title.lower() if isinstance(title, str) else ""
    if any(w in low for w in COMBAT_JOBS):
        return "combat"
    if any(w in low for w in SEARCH_JOBS):
        return "search"
    return None


def jobs_of(contracts, end=None):
    """[(accepted, ended, kind)] of the contracts (state.py's dicts) whose title is a job of the owner's
    lists; one not ended runs to `end` (the log's last event), or is left out without one."""
    out = []
    for c in contracts:
        kind = job_kind(c.get("title")) if isinstance(c, dict) else None
        start = c.get("accepted") if kind else None
        if not _time(start):
            continue
        stop = c.get("ended") if _time(c.get("ended")) else end
        if _time(stop) and stop >= start:
            out.append((float(start), float(stop), kind))
    return out


def transits_of(presses, where, names=None):
    """[(press, arrival)]: each FD press followed, within JUMP_MAX seconds, by a place line (`where`:
    [(t, code)] in order) whose system is known and differs from the system of the place at the press.
    The log has no line for the tunnel itself [seen: Dec 12, nothing between the request and the
    arrival], so the span runs from the request to the arrival on the other side."""
    out = []
    for p in presses:
        here = None
        for t, code in where:
            if t > p:
                break
            here = code
        system = where_of(here, names)[0]
        if system == NO_SYSTEM:
            continue
        for t, code in where:
            if t <= p:
                continue
            if t - p > JUMP_MAX:
                break
            other = where_of(code, names)[0]
            if other not in (NO_SYSTEM, system):
                out.append((p, t))
                break
    return out


def activity_source(rec=None, jobs=None, where=(), names=None):
    """What `activity_at` reads for one run: the recording (`read_recording`) or None, the log's jobs or
    None, and the jump-point transits worked out from the recording's FD presses and the run's place
    lines `where`."""
    presses = rec["presses"] if rec else {}

    def times(keys):
        return sorted(t for key in keys for t in presses.get(key, ()))
    return {"rec": rec, "jobs": jobs, "fire": times(FIRE_BUTTONS), "fly": times(FLY_BUTTONS),
            "transits": transits_of(presses.get(JUMP_BUTTON, ()), list(where), names) if rec else [],
            "loco_t": [m[0] for m in rec["loco"]] if rec else [], "op_t": [m[0] for m in rec["op"]] if rec else [],
            "moving_start": [s for s, _e in rec["moving"]] if rec else [],
            "moving_end": _running_max(rec["moving"]) if rec else []}


def _running_max(spans):
    """The spans' ends as a running maximum, in the spans' order (by start): for `_moving_near`."""
    out, top = [], None
    for _s, e in spans:
        top = e if top is None else max(top, e)
        out.append(top)
    return out


def _step(marks, times, t):
    """The value of the last mark at or before `t` (marks and their times in order), None before the
    first."""
    i = bisect.bisect_right(times, t)
    return marks[i - 1][1] if i else None


def _near(times, t, w):
    i = bisect.bisect_left(times, t - w)
    return i < len(times) and times[i] <= t + w


def _moving_near(src, t, w):
    i = bisect.bisect_right(src["moving_start"], t + w)       # spans starting by t + w
    return i > 0 and src["moving_end"][i - 1] >= t - w


def activity_at(t, seat, kind, src):
    """What the user was doing in the second at `t`, the first that fits (`seat` the run's seat, `kind`
    the group's kind word, `src` from `activity_source`; None: ACT_UNKNOWN):
    - inside a jump-point transit (`transits_of`): ACT_TRANSIT;
    - in a seat, inside the recording: in Mining, Salvage or Scan mode, that mode's activity; in Guns or
      Missile mode with a fire press within FIRE_WINDOW, ACT_SHIP_COMBAT; with the rig recorded, a fly
      press or a stick or throttle axis moving within FLY_WINDOW ACT_FLYING, else ACT_IDLE;
    - on foot: a combat job in progress, away from a station or a city, ACT_FOOT_COMBAT; the telemetry
      saying EVA, ACT_EVA; a search job in progress away from a station or a city, ACT_SEARCH; the
      telemetry saying on foot, ACT_FOOT;
    - else ACT_UNKNOWN (no recording, the telemetry silent, a seat not known)."""
    if src is None or not _time(t):
        return ACT_UNKNOWN
    rec = src["rec"]
    if any(a <= t < b for a, b in src["transits"]):
        return ACT_TRANSIT
    inside = rec is not None and _time(rec["start"]) and _time(rec["end"]) and rec["start"] <= t <= rec["end"]
    if seat is True:
        if not inside:
            return ACT_UNKNOWN
        op = _step(rec["op"], src["op_t"], t)
        if op in OP_ACTIVITY:
            return OP_ACTIVITY[op]
        if op in COMBAT_OPS and _near(src["fire"], t, FIRE_WINDOW):
            return ACT_SHIP_COMBAT
        if not rec["rig"]:
            return ACT_UNKNOWN
        return ACT_FLYING if _near(src["fly"], t, FLY_WINDOW) or _moving_near(src, t, FLY_WINDOW) else ACT_IDLE
    if seat is False:
        away = kind not in STAY_KINDS
        job = {k for a, b, k in (src["jobs"] or ()) if a <= t <= b} if away else set()
        if "combat" in job:
            return ACT_FOOT_COMBAT
        loco = _step(rec["loco"], src["loco_t"], t) if inside else None
        if loco == "EVA":
            return ACT_EVA
        if "search" in job:
            return ACT_SEARCH
        if loco == "ON_FOOT":
            return ACT_FOOT
    return ACT_UNKNOWN


def _record_finder(folder):
    """A function (start, end) -> the recording in `folder` that overlaps that span most, or None. A
    recording's span: its head's time to its last line's."""
    found = []
    for path in sorted(Path(folder).glob(RUN_GLOB)) if Path(folder).is_dir() else []:
        try:
            with open(path, "rb") as f:
                first = json.loads(f.readline().decode("utf-8"))
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - 65536))
                tail = f.read().decode("utf-8", "replace").splitlines()
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        end = None
        for text in reversed(tail):
            try:
                d = json.loads(text)
            except ValueError:
                continue
            if isinstance(d, dict) and _time(d.get("t")):
                end = d["t"] / 1000.0
                break
        if isinstance(first, dict) and first.get("k") == "head" and _time(first.get("t")) and end is not None:
            found.append((first["t"] / 1000.0, end, path))

    def find(start, end):
        best, most = None, 0
        for s, e, path in found:
            overlap = min(e, end) - max(s, start)
            if overlap > most:
                best, most = path, overlap
        return best
    return find


def run_parts(lines, names=None, marks=None, rec=None, jobs=None):
    """(head, end, parts) of a run's lines: parts maps (system, kind, seat, ship words, activity) to the
    `s` rows there, every row of the run (no MIN_STRETCH here: a group pools every second; a second of
    jump-point transit goes to the group TRANSITS, system not known, whatever the gateway). `marks` is
    the run's `ship_timeline`, or None when no log was found for it; `rec` the run's recording
    (`read_recording`) or None, `jobs` the log's `jobs_of` or None (`activity_at`)."""
    head, end, groups = gather(lines)
    where = [(line["t"], _place_key(line)[0]) for line in lines
             if isinstance(line, dict) and line.get("k") == "place" and _count(line.get("t"), 0)]
    src = activity_source(rec, jobs, where, names)
    parts = {}
    for (code, seat), group in groups.items():
        system, kind = where_of(code, names)
        for row in group["rows"]:
            ship = ship_word(seat, ship_at(marks, row.get("t")))
            act = activity_at(row.get("t"), seat, kind, src)
            if act == ACT_TRANSIT:            # a group of its own: the tunnel is the same whichever gateway
                parts.setdefault((NO_SYSTEM, TRANSITS, seat, ship, act), []).append(row)
            else:
                parts.setdefault((system, kind, seat, ship, act), []).append(row)
    return head, end, parts


def _side(runs, key):
    """The pooled figures of one row (key: system, kind, seat, ship words or None for every ship
    together, activity or None for every activity together) over the runs of one settings state, or
    None when no run has a second there."""
    per = []
    for r in runs:
        rows = [row for k, part in r["parts"].items()
                if k[:3] == key[:3] and (key[3] is None or k[3] == key[3]) and (key[4] is None or k[4] == key[4])
                for row in part]
        if rows:
            per.append((r["run"], sorted(rows, key=lambda row: row.get("t") if _count(row.get("t"), 0) else 0)))
    if not per:
        return None
    pooled = [row for _, rows in per for row in rows]
    f = figures(pooled)
    counted = [rows for _, rows in per if len(rows) >= MIN_STRETCH]
    half = len(counted[0]) // 2 if len(counted) == 1 else 0
    return {"seconds": f["seconds"], "runs": len(per), "counted": len(counted), "median_ms": f["median_ms"],
            "low1_fps": f["low1_fps"], "reading": f["reading"], "gpu_share": f["gpu_share"],
            "run_medians": [round(rank_ms(histogram(rows), 0.50), 1) for rows in counted],
            "halves_ms": ([round(rank_ms(histogram(part), 0.50), 1) for part in (counted[0][:half], counted[0][half:])]
                          if half else None),
            "vram": vram_figures(pooled)}


def side_noise(side):
    """The noise of a row with nothing changed: the largest difference between the median frame times of
    its runs of MIN_STRETCH seconds or more, as a share of the larger; with one such run, its two halves;
    never under NOISE_FLOOR."""
    meds = side["run_medians"] if side else []
    spread = 0.0
    if len(meds) >= 2:
        spread = (max(meds) - min(meds)) / max(meds)
    elif side and side.get("halves_ms") and all(h > 0 for h in side["halves_ms"]):
        spread = abs(side["halves_ms"][0] - side["halves_ms"][1]) / max(side["halves_ms"])
    return max(spread, NOISE_FLOOR)


def group_verdict(before, after, noise):
    """*What counts as a real gain*, on pooled seconds: "real gain", "loss shown", "no gain shown" or
    "not enough samples". A side needs MIN_STRETCH seconds pooled, and the state before one run of
    MIN_STRETCH seconds or more there (for the noise). A real gain: the pooled median lower by GAIN or
    more and by more than the noise, with two runs of MIN_STRETCH seconds or more after the change, and
    the pooled 1 % low no worse by more than the noise; or lower by GAIN_ONCE or more and by more than
    twice the noise, with one. A loss shown is the same rule the other way (the median higher)."""
    if (before is None or after is None or before["seconds"] < MIN_STRETCH or after["seconds"] < MIN_STRETCH
            or not before["counted"] or not after["counted"]):
        return "not enough samples"
    fall = (before["median_ms"] - after["median_ms"]) / before["median_ms"]
    low_ok = (before["low1_fps"] - after["low1_fps"]) / before["low1_fps"] <= noise
    runs = after["counted"]
    for change, word, ok in ((fall, "real gain", low_ok), (-fall, "loss shown", True)):
        if ok and change >= GAIN_ONCE and change > 2 * noise:
            return word
        if ok and change >= GAIN and change > noise:
            return word if runs >= 2 else "not enough samples"
    return "no gain shown"


def group_compare(runs):
    """The grouped verdicts from runs ({"run", "start", "settings", "parts"}, `parts` from `run_parts`):
    the runs grouped by their `settings`, the newest state against the one before it (states ordered by
    their newest run's start), every second of a row in a state pooled. A dict: `before` / `after`
    (the states' runs, None for a state that is not there), `change` and `changes` as `compare` has
    them, and `rows`, one per group, situation, ship and activity: {"system", "kind", "seat", "ship"
    (None for the situation's row and the activity rows, every ship pooled), "activity" (None for the
    situation's row and the ship rows, every activity pooled), "before", "after" (`_side`), "noise",
    "change" (the median's change, after over before less 1), "verdict"}. Two states that differ in
    more than one setting (`settings_change`) are "more than one change", never judged."""
    states = {}
    for r in sorted(runs, key=lambda r: r["start"] if _count(r.get("start"), 0) else 0):
        states.setdefault(state_key(r["settings"]), []).append(r)
    ordered = sorted(states.values(), key=lambda g: g[-1]["start"] if _count(g[-1].get("start"), 0) else 0)
    out = {"before": None, "after": None, "change": None, "changes": [], "rows": []}
    if not ordered:
        return out
    newer = ordered[-1]
    older = ordered[-2] if len(ordered) >= 2 else []
    out["after"] = [r["run"] for r in newer]
    if older:
        out["before"] = [r["run"] for r in older]
        out["changes"], out["change"] = settings_change(older[-1]["settings"], newer[-1]["settings"])
    keys = set()
    for r in older + newer:
        for system, kind, seat, ship, act in r["parts"]:
            keys.add((system, kind, seat, None, None))
            if ship is not None:
                keys.add((system, kind, seat, ship, None))
            keys.add((system, kind, seat, None, act))
    seat_order = {seat: i for i, (seat, _) in enumerate(SITUATIONS)}
    act_order = {a: i for i, a in enumerate(ACTIVITIES)}
    for key in sorted(keys, key=lambda k: (k[0] == NO_SYSTEM, k[0], k[1], seat_order[k[2]],
                                           0 if k[3] is None and k[4] is None else 1 if k[4] is None else 2,
                                           k[3] or "", act_order.get(k[4], len(ACTIVITIES)), k[4] or "")):
        before, after = _side(older, key), _side(newer, key)
        noise = side_noise(before) if before else None
        row = {"system": key[0], "kind": key[1], "seat": key[2], "ship": key[3], "activity": key[4],
               "before": before, "after": after,
               "noise": round(noise, 3) if noise is not None else None, "change": None}
        if before and after:
            row["change"] = round(after["median_ms"] / before["median_ms"] - 1, 3)
        if not older:
            row["verdict"] = "not enough samples"
        elif out["change"] is None:
            row["verdict"] = "more than one change"
        else:
            row["verdict"] = group_verdict(before, after, noise)
        out["rows"].append(row)
    return out


def _run_head(path):
    """A run file's head line, or None when its first line is not a head of VERSION."""
    with open(path, "rb") as f:
        first = f.readline()
    try:
        line = json.loads(first.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(line, dict) or line.get("k") != "head" or not (type(line.get("v")) is int and line["v"] == VERSION):
        return None
    return line


def _log_finder(live):
    """A function (start, end) -> the session log of `live` that overlaps that span most, or None."""
    from . import config, timeline
    sessions = timeline.list_sessions(live) if live is not None else []

    def find(start, end):
        best, most = None, 0
        for row in sessions:
            s, e = row.get("start"), row.get("end")
            if s is None or e is None:
                continue
            overlap = min(e, end) - max(s, start)
            if overlap > most:
                best, most = row, overlap
        if best is None:
            return None
        return config.game_log(live) if best.get("current") else config.backups_dir(live) / best["file"]
    return find


def grouped(folder, names=None, live=None, ships=None, acts=None):
    """`group_compare` over the run files in `folder`, and notes: (result, notes). Only the runs of the
    two newest settings states are read whole. `ships`: run name -> marks (tests); else each run's
    ship timeline is read from the session log of `live` that overlaps it most (none: no ship rows
    are named, "channel not known" on foot and "unknown ship" in a seat). `acts`: run name -> (rec,
    jobs) (tests); else the recording is the one in `folder`'s sibling RECORD_FOLDER that overlaps the
    run most (`_record_finder`), and the jobs come from the same session log as the ships."""
    folder = Path(folder)
    notes = []
    heads = []
    for path in sorted(folder.glob(RUN_GLOB)):
        h = _run_head(path)
        if h is None or not isinstance(h.get("settings"), dict) or not _count(h.get("start"), 0):
            notes.append("%s left out: no head this reader reads" % path.name)
            continue
        heads.append((h["start"], path, h))
    states = {}
    for start, path, h in sorted(heads, key=lambda x: x[0]):
        states.setdefault(state_key(h["settings"]), []).append((start, path, h))
    ordered = sorted(states.values(), key=lambda g: g[-1][0])[-2:]
    find = None
    find_rec = None
    runs = []
    found = recorded = 0
    for start, path, h in [x for g in ordered for x in g]:
        lines = list(read_run(path))
        end = gather(lines)[1] or start
        jobs = rec = None
        if ships is not None:
            marks = ships.get(path.name)
        else:
            if find is None:
                find = _log_finder(live)
            log = find(start, end)
            try:
                marks, jobs = log_timeline(log, names) if log is not None else (None, None)
            except (OSError, ValueError):
                marks = jobs = None
        if acts is not None:
            rec, jobs = acts.get(path.name, (None, jobs))
        else:
            if find_rec is None:
                find_rec = _record_finder(folder.parent / RECORD_FOLDER)
            rpath = find_rec(start, end)
            try:
                rec = read_recording(rpath) if rpath is not None else None
            except OSError:
                rec = None
        found += marks is not None
        recorded += rec is not None
        head, end, parts = run_parts(lines, names, marks, rec, jobs)
        runs.append({"run": path.name, "start": start, "settings": h["settings"], "parts": parts})
    if runs:
        notes.append("ships read from the session logs for %d of %d runs" % (found, len(runs)))
        notes.append("activity: recordings found for %d of %d runs (PERFORMANCE.md, *Reading a capture*)"
                     % (recorded, len(runs)))
    return group_compare(runs), notes


def _side_words(side):
    if not side:
        return "-", "-", "-"
    return ("%d s %d run%s" % (side["seconds"], side["runs"], "" if side["runs"] == 1 else "s"),
            "%.1f" % side["median_ms"], "%.1f" % side["low1_fps"])


def render_groups(result, notes=()):
    """`frames compare`: the grouped table: per group (system and kind), the situation's row (every ship
    and activity pooled), and under it a row per ship, then a row per activity (every ship pooled),
    each with its seconds and runs on both sides."""
    if not result["rows"]:
        return "no captures yet\n"
    out = ["groups pooled over every run of a settings state (PERFORMANCE.md, decision 6)"]
    if result["change"]:
        c = result["change"]
        out.append("change: %s %s -> %s" % (c["setting"], "-" if c["from"] is None else c["from"],
                                             "-" if c["to"] is None else c["to"]))
    elif len(result["changes"]) > 1:
        out.append("changed: %s (more than one change: not judged)" % ", ".join(result["changes"]))
    elif result["before"] is None:
        out.append("one settings state only: nothing to compare yet")
    for words, runs in (("before", result["before"]), ("after", result["after"])):
        if runs:
            out.append("%s: %s" % (words, ", ".join(runs)))
    out.extend(notes)
    out.append("change = the median frame time after over before, less 1 (lower is faster); noise from before")
    out.append("%-46s %15s %15s %13s %13s %6s %5s  %s" % ("group / situation / ship", "before", "after",
                                                          "median ms", "1% low fps", "change", "noise", "verdict"))
    title = None
    for row in result["rows"]:
        t = group_title(row["system"], row["kind"])
        if t != title:
            out.append(t)
            title = t
        b, a = _side_words(row["before"]), _side_words(row["after"])
        label = _row_label(row)
        out.append("%-46s %15s %15s %13s %13s %6s %5s  %s" % (
            label[:46], b[0], a[0], "%s > %s" % (b[1], a[1]), "%s > %s" % (b[2], a[2]),
            "%+d %%" % round(100 * row["change"]) if row["change"] is not None else "-",
            _pct(row["noise"]) if row["noise"] is not None else "-", row["verdict"]))
    out.extend(render_vram(result))
    return "\n".join(out) + "\n"


def _row_label(row):
    if row.get("activity") is not None:
        return "    activity: " + row["activity"]
    return ("  " + dict(SITUATIONS)[row["seat"]]) if row["ship"] is None else "    " + row["ship"]


def _gb(mib):
    return "%.2f" % (mib / 1024.0)


VRAM_FORMAT = "%-46s %9s %8s %9s %15s %16s"


def render_vram(result):
    """`frames compare`'s GPU memory lines (T684): for each settings state (before, after) with a sample,
    a row per group, situation, ship and activity, as in the table above: the seconds sampled, the peak
    and the median in GB (GiB, as the stats panel), the seconds near full (NEAR_FULL of the card's total
    or more) with their share, and "W of N": of the N runs' worst seconds in that row (`join_vram`), W
    were near full. One line when no run has a sample."""
    out = []
    for words in ("before", "after"):
        rows = [r for r in result["rows"] if r.get(words) and r[words].get("vram")]
        if not rows:
            continue
        total = max(r[words]["vram"]["total_mib"] for r in rows)
        out.append("GPU memory, %s: one sample a second; the card's total %s GB, near full at %d %% of it (%s GB) "
                   "or more; worst = each run's worst %g %% of seconds by longest frame"
                   % (words, _gb(total), round(100 * NEAR_FULL), _gb(NEAR_FULL * total), 100 * WORST_SHARE))
        out.append(VRAM_FORMAT % ("group / situation / ship", "sampled", "peak GB", "median GB", "near full",
                                  "worst near full"))
        title = None
        for row in rows:
            t = group_title(row["system"], row["kind"])
            if t != title:
                out.append(t)
                title = t
            v = row[words]["vram"]
            out.append(VRAM_FORMAT % (_row_label(row)[:46], "%d s" % v["seconds"], _gb(v["peak_mib"]),
                                      _gb(v["median_mib"]), "%d s (%d %%)" % (v["near_seconds"], round(
                                          100.0 * v["near_seconds"] / v["seconds"])),
                                      "%d of %d" % (v["worst_near"], v["worst"])))
    if not out:
        out.append("GPU memory: no samples in these runs (the capture records one a second since 2026-12-13)")
    return out


def _vram_line(v):
    return ("  GPU memory: peak %s GB, median %s GB of %s GB; near full (%d %% or more) %d of %d s sampled; "
            "the run's worst seconds here %d, %d of them near full"
            % (_gb(v["peak_mib"]), _gb(v["median_mib"]), _gb(v["total_mib"]), round(100 * NEAR_FULL),
               v["near_seconds"], v["seconds"], v["worst"], v["worst_near"]))


# ---------------------------------------------------------------------------- the command line


def _seat_words(seat):
    return {True: "in a seat", False: "on foot"}.get(seat, "seat not known")


def _pct(v):
    return "%d %%" % round(100 * v) if isinstance(v, (int, float)) and not isinstance(v, bool) else "-"


def _figure_lines(f):
    fps = "%.1f fps" % f["fps"] if f.get("fps") is not None else "- fps"
    return ["  %d s, %d frames, %s; median %.1f ms, 1 %% low %.1f fps"
            % (f["seconds"], f["frames"], fps, f["median_ms"], f["low1_fps"]),
            "  time: GPU-bound %s, CPU-bound %s, capped %s, unknown %s: %s; %d not shown; locked to the refresh %s"
            % (_pct(f["gpu_share"]), _pct(f["cpu_share"]), _pct(f["capped_share"]), _pct(f.get("unknown_share")),
               f["reading"], f["dropped"], _pct(f.get("locked_share")))]


def _place_title(r):
    name = r.get("name") or r.get("code") or UNKNOWN
    code = " (%s)" % r["code"] if r.get("code") and r.get("code") != name else ""
    return "%s, %s%s" % (name, _seat_words(r.get("seat")), code)


def _settings_words(settings):
    if not isinstance(settings, dict):
        return "not known"
    return ", ".join("%s %s" % (k, "-" if v is None else v) for k, v in settings.items()) or "none"


def _is_csv(path):
    with open(path, "rb") as f:
        start = f.read(64).lstrip(b"\xef\xbb\xbf").lstrip()
    return not start.startswith(b"{")


def find_file(data, name):
    """A run file or CSV named on the command line: a path, else a name in the data folder's frames/."""
    p = Path(name)
    if p.is_file():
        return p
    q = Path(data) / FOLDER / name
    if q.is_file():
        return q
    raise ValueError("no such file: %s" % name)


def _render_csv(path, hz=None):
    rows, skipped, extras = read_csv_detail(path, hz)
    f = figures(rows)
    if f is None:
        return "%s: no frames of %s\n" % (path.name, PROCESS)
    out = ["%s: one capture, the frames of %s" % (path.name, PROCESS)] + _figure_lines(f)
    out.append("  present mode %s; sync interval %s; tearing allowed %s"
               % (extras["present_mode"], extras["sync_interval"], extras["allows_tearing"]))
    if str(extras["present_mode"] or "").startswith("Composed"):
        out.append("  the desktop's compositor draws the game's frames (a Composed present mode)")
    tele = [("highest GPU memory", "gpu_mem_max"), ("average GPU power", "gpu_power_avg"),
            ("average CPU power", "cpu_power_avg")]
    found = ["%s %s" % (words, extras[key]) for words, key in tele if extras.get(key) is not None]
    if found:
        out.append("  " + "; ".join(found))
    if extras["swap_chains"] > 1:
        out.append("  %d swap chains: the one with the most frames is read" % extras["swap_chains"])
    if skipped:
        out.append("  %d of the game's rows could not be read and were left out" % skipped)
    if hz is None:
        out.append("  no refresh rate given (--hz): frames neither GPU-bound nor waiting read as unknown")
    return "\n".join(out) + "\n"


def render_read(path, hz=None):
    """`frames read`: a PresentMon CSV as one place (`hz`: the screen's refresh rate, for the lock), or
    a run file's places (the short ones named; its rows were read when they were captured)."""
    path = Path(path)
    if _is_csv(path):
        return _render_csv(path, hz)
    problems = []
    head, end, groups = gather(read_run(path, problems))
    kept = [(k, g) for k, g in groups.items() if len(g["rows"]) >= MIN_STRETCH]
    short = [(k, g) for k, g in groups.items() if len(g["rows"]) < MIN_STRETCH]
    out = ["%s: %d place%s read" % (path.name, len(kept), "" if len(kept) == 1 else "s")]
    for key, group in kept:
        r = reading_line(path.name, end, key, group, head)
        out.append(_place_title(r))
        out.extend(_figure_lines(r))
        v = vram_figures(group["rows"])
        if v is not None:
            out.append(_vram_line(v))
    for key, group in short:
        out.append("left out (under %d s): %s, %d s" % (MIN_STRETCH, _place_title(
            {"name": group["name"], "code": key[0], "seat": key[1]}), len(group["rows"])))
    if not groups:
        out.append("no frames in this run")
    elif vram_figures([row for g in groups.values() for row in g["rows"]]) is None:
        out.append("GPU memory: no samples in this run")
    head = head or {}
    out.append("settings: %s" % _settings_words(head.get("settings")))
    picture = head.get("picture") if isinstance(head.get("picture"), dict) else {}
    out.append("picture: renderer %s, mode %s, %s Hz, scale %s" % tuple(
        "-" if picture.get(k) is None else picture.get(k) for k in ("renderer", "mode", "hz", "scale")))
    if problems:
        out.append("%d line%s skipped, the first: %s" % (len(problems), "" if len(problems) == 1 else "s",
                                                         problems[0]))
    return "\n".join(out) + "\n"


def render_last(readings):
    """`frames last`: the newest run's lines of the readings file, as a table."""
    good = [r for r in readings if _reading_ok(r)]
    if not good:
        return "no captures yet\n"
    newest = max(good, key=_when)
    run = newest.get("run")
    mine = [r for r in good if r.get("run") == run]
    when = datetime.fromtimestamp(newest["end"]).strftime("%Y-%m-%d %H:%M") if _count(newest.get("end"), 0) else "-"
    out = ["%s, ended %s" % (run, when),
           "%-34s %6s %6s %7s %7s %5s %5s %5s %5s  %s" % ("place", "s", "fps", "median", "1% low", "GPU", "CPU",
                                                         "cap", "unk", "reading")]
    for r in mine:
        fps = "%.1f" % r["fps"] if isinstance(r.get("fps"), (int, float)) else "-"
        out.append("%-34s %6s %6s %7.1f %7.1f %5s %5s %5s %5s  %s" % (
            _place_title(r)[:34], r.get("seconds", "-"), fps, r["median_ms"], r["low1_fps"], _pct(r.get("gpu_share")),
            _pct(r.get("cpu_share")), _pct(r.get("capped_share")), _pct(r.get("unknown_share")), r.get("reading", "-")))
    return "\n".join(out) + "\n"


def render_compare(readings, code=None):
    """`frames compare [CODE]`: the verdict at each place (code, seat), or at CODE's."""
    good = [r for r in readings if _reading_ok(r)]
    if not good:
        return "no captures yet\n"
    keys = []
    for r in sorted(good, key=_when):
        key = (r.get("code"), r.get("seat"))
        if key not in keys and (code is None or r.get("code") == code):
            keys.append(key)
    if not keys:
        return "no captures of %s yet\n" % code
    out = []
    for key in keys:
        c = compare(good, *key)
        out.append("%s: %s" % (_place_title(c), c["verdict"]))
        if c["change"]:
            out.append("  change: %s %s -> %s" % (c["change"]["setting"], c["change"]["from"], c["change"]["to"]))
        elif len(c["changes"]) > 1:
            out.append("  changed: %s" % ", ".join(c["changes"]))
        for words, part in (("before", c["before"]), ("after", c["after"])):
            if part:
                out.append("  %s: %d capture%s, median %.1f ms, 1 %% low %.1f fps" % (
                    words, part["captures"], "" if part["captures"] == 1 else "s", part["median_ms"], part["low1_fps"]))
        if c["noise"] is not None:
            out.append("  fall %s, noise %s" % (_pct(c["fall"]), _pct(c["noise"])))
    return "\n".join(out) + "\n"


def command(data, what, target=None, hz=None, live=None):
    """`scdash.py frames read|last|compare`: (text, exit code). Errors raise ValueError or OSError.
    `compare` alone is the grouped table (`grouped`, the run files, the ships from the session logs of
    `live`, else of `config.live_folder`); `compare places` the verdicts place by place, and
    `compare <code>` one place's, both from the readings file."""
    if what == "read":
        return render_read(find_file(data, target), hz), 0
    if what == "compare" and target is None:
        from . import config
        from .names import LocationNames
        if live is None:
            live = config.live_folder(config.load_settings(Path(data))[0])
        result, notes = grouped(Path(data) / FOLDER, LocationNames.load(config.LOCATIONS_FILE), live)
        return render_groups(result, notes), 0
    readings = read_readings(Path(data) / FOLDER / READINGS)
    if what == "last":
        return render_last(readings), 0
    if what == "compare":
        return render_compare(readings, None if target == PLACES else target), 0
    raise ValueError("no such frames command: %s" % what)
