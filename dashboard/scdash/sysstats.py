"""The stats panel's service side (T658 stage S1): the PC's load, temperatures, power and memory, the
game's frame rate and its graphics settings, worded once a second as one `stats` event.

The plan is `.claude/scbot/notes/T658/PLAN.md` (git-ignored); its *Data shapes* is the event's contract
and `dashboard/STATE.md` gets the event's section in stage S2, which also wires this module into the
service. Nothing here writes to disk, and nothing is logged per sample.

**The sources**, one class each, each with `open()`, `read()` and `close()`; a source that cannot be read
raises `SourceGone(words)`, and off Windows every `open()` does:

- `CpuSource`: the busy share of all logical processors since the last read, from the system's own
  idle, kernel and user times (`GetSystemTimes`; kernel time includes idle). The first read after
  `open`, and a read more than GAP_S after the last one, give no load (a new start, not an average of
  the gap).
- `MemSource`: memory used and total (`GlobalMemoryStatusEx`), in GiB.
- `GpuSource`: NVIDIA's own `nvml.dll`, loaded by its full path in `%SystemRoot%\\System32`, device 0
  [seen, the plan's probe, 2026-12-12: 0.2 ms a sample]. `open()` keeps `static`: the card's name, its
  "GPU max" temperature threshold and its power limit. Each value of a read is None when its own call
  fails; a read in which every call fails raises (the source is then closed and tried again).
- `CpuPowerSource`: the CPU package's power from Windows' performance counter
  `\\Energy Meter(rapl_package0_pkg)\\Power` (milliwatts), added by its English name. The first collect
  of a query, and a collect more than GAP_S after the last, give no value; a read less than PDH_MIN_S
  after the last collect gives the last value without collecting (read more often than about once a
  second the counter gives nonsense [seen, the probe]).

None of them opens a handle to any process or starts a program: they ask the system and the GPU
driver for system-wide figures (DECISIONS SV-6). Standard library and `ctypes` only, with `frames`
(`figures`, `row_ok`, `ATTRIBUTES`) and `winutil` (`open_shared`).

**The settings line**: `read_settings(live)` reads the game's `attributes.xml` through
`winutil.open_shared`, whole, closed before it is parsed; `settings_parts` words it in the plan's order
(renderer, size, upscaler, preset, VSync, refresh rate), the renderer and the refresh rate only from a
capture's run head. A number the word tables do not know is shown as its name and number.

**Levels**: `level` gives "ok", "warn" or "bad" (None for no value), entered at the limit's number (at
or over it for a high-is-bad value, under it for the frame rate) and left for a better one only once the
value is back past that number by MARGIN. `build` makes the event from the readings, the card's static
values, the game's state with the capture's recent rows, the settings and the limits; it is pure (the
time comes in as `now`).

**The game's own numbers** (plan T1009 stage B6a): with Star Citizen 5.0's stream read through CIG's SDK
and the game's *Game Telemetry Debug Info* option on, the stream's model has a `debug` block, and the
event then gains `server` (the server's frame rate, the ping and the packet loss, `_server`), and
`gpu.vram` is the game's own video memory figures, marked `"from": "game"` (`_game_vram`). Without that
block (no model, another telemetry source, the option off) neither key is there and the event is the one it
was before, byte for byte. No text the game sent is read here: the block is numbers, and `game.state` is
only compared with MENU_STATES.

**The sampler**: one daemon thread, `scdash-stats`. Every EVERY_S it asks `pages()`; with no page it
calls no source at all. Otherwise it reads each source alone (a source that raises gives nulls, is
closed and is tried again no sooner than RETRY_S later, with one log line when its state changes),
reads the settings at its first sample, when the game's state moves between "off" and anything else,
and every SETTINGS_S, asks `stream()` once for the stream's model (it belongs to the service's loop, which
replaces it whole: read, never changed and never kept), builds the event and hands its text to `publish`.
When `limits()` gives other
limits than at its last sample, the levels' memory is dropped first (T658 stage S5, R27), so no level is
held by an old number's margin. `stop()` returns within STOP_S
even when a source call never returns; that thread is then left behind, publishes nothing more, and
closes its sources when the call returns; a new `start()` waits for it to end.

`python -m scdash.sysstats` (from `dashboard/`) opens the real sources, prints one event and the CPU
time of a sample.
"""
import collections
import copy
import ctypes
import json
import math
import os
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from . import frames, winutil

EVERY_S = 1.0               # one sample a second while a page is open
RETRY_S = 60.0              # a source that failed is tried again no sooner than this
SETTINGS_S = 60.0           # attributes.xml is read again at least this often while sampling
STOP_S = 1.9                # `stop`'s whole time (R4: under 2 s)
GAP_S = 3.0                 # a CPU load or CPU power read more than this after the last is a new start
PDH_MIN_S = 0.9             # the power counter is collected at most this often
FRESH_S = 10                # the newest row's second must have ended at most this long before now
FPS_ROWS = 3                # the frame rate: the last 3 rows
LOW_ROWS = 60               # the 1 % low: the last 60 rows ...
LOW_MIN_ROWS = 10           # ... and none under 10
LIMIT_ROWS = 10             # what limits the frame rate: the last 10 rows
GRAPH_STEP_S = 5            # the graph: 5-second buckets, on Unix seconds divisible by 5 ...
GRAPH_POINTS = 60           # ... 60 of them (5 minutes) ...
GRAPH_LAG_S = 3             # ... the newest one whose last second ended at least this long ago (rows lag 2 to 3 s)
GRAPH_TOP = 60              # the graph's scale: 60, or the highest point rounded up to the next 10
MARGIN = 2                  # a level is left once the value is back past its number by this
MARGINS = {"loss": 0.5}     # ... but for a row whose numbers are small: packet loss, 2 % amber (Dec 18, T1032)
GPU_TEMP_UNDER = 10         # gpu_temp from the card: amber this far under its maximum, red at it
GPU_TEMP_FALLBACK = (83, 93)    # ... and these when the card gives no maximum
COST_WINDOW = 60            # `status()["last_ms"]`: the mean over the last this many samples
COST_SAMPLES = 1000         # `main`: samples timed back to back for the cost line
WORDS_MAX = 160             # a source's words in `status()`
IS_WINDOWS = os.name == "nt"

SOURCE_NAMES = ("cpu", "mem", "gpu", "cpu_power")
STATES = {"off": "Game not running", "capture_off": "Capture off", "starting": "Starting", "capturing": None,
          "no_frames": "No frames", "unavailable": "Capture unavailable", "failed": "Capture failed"}
LIMIT_WORDS = {"GPU-bound": "GPU-bound", "CPU-bound": "CPU-bound", "capped": "Capped", "mixed": "Mixed"}
# Each level's row of the plan's *Levels*: its key in `stats.limits`, low-is-bad, and its two words.
LEVELS = {"fps": ("fps", True, ("LOW", "VERY LOW")),
          "gpu_temp": ("gpu_temp", False, ("WARM", "HOT")),
          "gpu_power": ("gpu_power_pct", False, ("NEAR LIMIT", "AT LIMIT")),
          "vram": ("vram_pct", False, ("NEAR FULL", "FULL")),
          "cpu_load": ("cpu_load", False, ("HIGH", "MAXED")),
          "mem": ("mem_pct", False, ("NEAR FULL", "FULL")),
          "server_fps": ("server_fps", True, ("LOW", "VERY LOW")),       # the game's server (`_server`)
          "ping": ("ping", False, ("HIGH", "VERY HIGH")),
          "loss": ("loss", False, ("HIGH", "VERY HIGH"))}
_ORDER = ("ok", "warn", "bad")
MENU_STATES = ("front_end", "loading")      # the model's `game.state` while no server is joined: the dash
NO_SERVER = "\u2013"                        # the en dash
UNKNOWN = "?"
MIB_PER_GIB = 1024.0

# The settings line's words [game: the presets' numbers, sys_spec_Full.cfg; seen: the menus' order and
# the defaults, the user's captures of 2026-12-12; a list's value being its place from 0 is inferred,
# seen once: 2 = DLSS] (the plan's F14).
TECHNIQUES = {0: "TSR", 1: "FSR", 2: "DLSS"}
UPSCALING = {0: "Native", 1: "Auto", 2: "Quality", 3: "Balanced", 4: "Performance"}
PRESETS = {1: "Low", 2: "Medium", 3: "High", 4: "Very High"}
VSYNC = {0: "VSync off", 1: "VSync on"}
GAME_DEFAULTS = {"UpscalingTechnique": "0", "VSync": "1"}     # an attribute not in the file is at its default
SEPARATOR = " \u00b7 "


class SourceGone(Exception):
    """A source cannot be read: its words say why."""


def _describe(e):
    words = str(e).strip()
    if isinstance(e, SourceGone):
        return words or "no reading"
    return "%s: %s" % (e.__class__.__name__, words) if words else e.__class__.__name__


def _windows(what):
    if not IS_WINDOWS:
        raise SourceGone("%s: not on Windows" % what)


def _num(v):
    """A finite number as a float, else None (True and False are not numbers here)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def _half_up(v):
    return int(math.floor(v + 0.5))


# ================================================================================ the sources

class _FileTime(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64)]


def _system_times():
    """A function giving (idle, kernel, user) in 100 ns units, system-wide."""
    fn = ctypes.WinDLL("kernel32", use_last_error=True).GetSystemTimes
    fn.argtypes = [ctypes.POINTER(_FileTime)] * 3
    fn.restype = ctypes.c_int

    def call():
        i, k, u = _FileTime(), _FileTime(), _FileTime()
        if not fn(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
            raise SourceGone("GetSystemTimes failed (error %d)" % ctypes.get_last_error())
        return tuple((x.hi << 32) | x.lo for x in (i, k, u))
    return call


def _memory_status():
    """A function giving (total, available) physical memory in bytes."""
    fn = ctypes.WinDLL("kernel32", use_last_error=True).GlobalMemoryStatusEx
    fn.argtypes = [ctypes.POINTER(_MemoryStatus)]
    fn.restype = ctypes.c_int

    def call():
        m = _MemoryStatus()
        m.dwLength = ctypes.sizeof(_MemoryStatus)
        if not fn(ctypes.byref(m)):
            raise SourceGone("GlobalMemoryStatusEx failed (error %d)" % ctypes.get_last_error())
        return m.ullTotalPhys, m.ullAvailPhys
    return call


class CpuSource:
    """The load of all logical processors since the last read. `times` (tests) is a function giving
    (idle, kernel, user); `mono` a monotonic clock."""
    name = "cpu"

    def __init__(self, times=None, mono=time.monotonic, gap=GAP_S):
        self._given, self._mono, self._gap = times, mono, gap
        self._call = None
        self._last = None

    def open(self):
        if self._given is None:
            _windows("CPU load")
        self._call = self._given if self._given is not None else _system_times()
        self._last = None

    def read(self):
        if self._call is None:
            raise SourceGone("not open")
        idle, kernel, user = self._call()
        now = self._mono()
        last, self._last = self._last, (now, idle, kernel, user)
        if last is None or now - last[0] > self._gap:
            return {"load": None}
        total = (kernel - last[2]) + (user - last[3])
        rest = idle - last[1]
        if total <= 0 or not 0 <= rest <= total:
            return {"load": None}
        return {"load": round(100.0 * (total - rest) / total, 1)}

    def close(self):
        self._call = None
        self._last = None


class MemSource:
    """Memory used and total, in GiB. `status` (tests) is a function giving (total, available) bytes."""
    name = "mem"

    def __init__(self, status=None):
        self._given = status
        self._call = None

    def open(self):
        if self._given is None:
            _windows("memory")
        self._call = self._given if self._given is not None else _memory_status()

    def read(self):
        if self._call is None:
            raise SourceGone("not open")
        total, avail = self._call()
        if not total or total <= 0 or avail < 0 or avail > total:
            raise SourceGone("the memory figures make no sense")
        return {"used_gb": (total - avail) / 2 ** 30, "total_gb": total / 2 ** 30}

    def close(self):
        self._call = None


class _NvUtil(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvMemory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class _Nvml:
    """NVIDIA's nvml.dll by its full path, initialized, device 0. Each call gives its value or None."""

    def __init__(self):
        path = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "nvml.dll"
        try:
            dll = ctypes.WinDLL(str(path))
        except OSError as e:
            raise SourceGone("nvml.dll could not be loaded (%s)" % _describe(e))
        u, p = ctypes.c_uint, ctypes.c_void_p
        sig = {"nvmlInit_v2": [], "nvmlShutdown": [],
               "nvmlDeviceGetHandleByIndex_v2": [u, ctypes.POINTER(p)],
               "nvmlDeviceGetName": [p, ctypes.c_char_p, u],
               "nvmlDeviceGetTemperatureThreshold": [p, ctypes.c_int, ctypes.POINTER(u)],
               "nvmlDeviceGetPowerManagementLimit": [p, ctypes.POINTER(u)],
               "nvmlDeviceGetUtilizationRates": [p, ctypes.POINTER(_NvUtil)],
               "nvmlDeviceGetTemperature": [p, ctypes.c_int, ctypes.POINTER(u)],
               "nvmlDeviceGetPowerUsage": [p, ctypes.POINTER(u)],
               "nvmlDeviceGetMemoryInfo": [p, ctypes.POINTER(_NvMemory)]}
        try:
            for name, args in sig.items():
                fn = getattr(dll, name)
                fn.argtypes, fn.restype = args, ctypes.c_int
        except AttributeError as e:
            raise SourceGone("nvml.dll lacks a call (%s)" % _describe(e))
        self._dll = dll
        st = dll.nvmlInit_v2()
        if st != 0:
            raise SourceGone("nvmlInit_v2 returned %d" % st)
        self._dev = p()
        st = dll.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self._dev))
        if st != 0:
            dll.nvmlShutdown()
            raise SourceGone("no NVIDIA device 0 (NVML %d)" % st)

    def _uint(self, fn, *args):
        v = ctypes.c_uint()
        return v.value if fn(self._dev, *args, ctypes.byref(v)) == 0 else None

    def name(self):
        buf = ctypes.create_string_buffer(96)
        if self._dll.nvmlDeviceGetName(self._dev, buf, 96) != 0:
            return None
        return buf.value.decode("ascii", "replace") or None

    def threshold(self, kind):
        return self._uint(self._dll.nvmlDeviceGetTemperatureThreshold, kind)

    def power_limit_mw(self):
        return self._uint(self._dll.nvmlDeviceGetPowerManagementLimit)

    def utilization(self):
        v = _NvUtil()
        return v.gpu if self._dll.nvmlDeviceGetUtilizationRates(self._dev, ctypes.byref(v)) == 0 else None

    def temperature(self):
        return self._uint(self._dll.nvmlDeviceGetTemperature, 0)      # NVML_TEMPERATURE_GPU

    def power_mw(self):
        return self._uint(self._dll.nvmlDeviceGetPowerUsage)

    def memory(self):
        v = _NvMemory()
        return (v.used, v.total) if self._dll.nvmlDeviceGetMemoryInfo(self._dev, ctypes.byref(v)) == 0 else None

    def shutdown(self):
        self._dll.nvmlShutdown()


NVML_GPU_MAX = 3            # NVML_TEMPERATURE_THRESHOLD_GPU_MAX


class GpuSource:
    """The card's load, temperature, power and memory. `lib` (tests) is a function making an object with
    `_Nvml`'s calls; it raises SourceGone when the library cannot be had."""
    name = "gpu"

    def __init__(self, lib=None):
        self._factory = lib
        self._nv = None
        self.static = None

    def open(self):
        if self._factory is None:
            _windows("the GPU")
        nv = (self._factory or _Nvml)()
        self._nv = nv
        limit = _num(nv.power_limit_mw())
        self.static = {"name": nv.name(), "temp_max": _num(nv.threshold(NVML_GPU_MAX)),
                       "power_limit_w": None if limit is None else limit / 1000.0}

    def read(self):
        nv = self._nv
        if nv is None:
            raise SourceGone("not open")
        power, mem = _num(nv.power_mw()), nv.memory()
        used = total = None
        if isinstance(mem, tuple) and len(mem) == 2 and _num(mem[0]) is not None and _num(mem[1]):
            used, total = mem[0] / 2 ** 30, mem[1] / 2 ** 30
        out = {"load": _num(nv.utilization()), "temp": _num(nv.temperature()),
               "power_w": None if power is None else power / 1000.0, "mem_used_gb": used, "mem_total_gb": total}
        if all(v is None for v in out.values()):
            raise SourceGone("NVML answered none of its calls")
        return out

    def close(self):
        nv, self._nv = self._nv, None
        if nv is not None:
            try:
                nv.shutdown()
            except Exception:                                           # noqa: BLE001
                pass


class _CounterValue(ctypes.Structure):
    _fields_ = [("status", ctypes.c_uint32), ("pad", ctypes.c_uint32), ("value", ctypes.c_double)]


PDH_FMT_DOUBLE = 0x200


class _Pdh:
    """One PDH query holding one counter, added by its English name."""

    def __init__(self, path):
        pdh = ctypes.WinDLL("pdh")
        p, st = ctypes.c_void_p, ctypes.c_uint32
        for name, args in (("PdhOpenQueryW", [ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(p)]),
                           ("PdhAddEnglishCounterW", [p, ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(p)]),
                           ("PdhCollectQueryData", [p]),
                           ("PdhGetFormattedCounterValue", [p, st, ctypes.POINTER(st), ctypes.POINTER(_CounterValue)]),
                           ("PdhCloseQuery", [p])):
            fn = getattr(pdh, name)
            fn.argtypes, fn.restype = args, st
        self._pdh = pdh
        self._query = p()
        status = pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query))
        if status:
            raise SourceGone("PdhOpenQueryW returned 0x%08x" % status)
        self._counter = p()
        status = pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(self._counter))
        if status:
            pdh.PdhCloseQuery(self._query)
            raise SourceGone("the counter %s is not on this PC (0x%08x)" % (path, status))

    def collect(self):
        status = self._pdh.PdhCollectQueryData(self._query)
        if status:
            raise SourceGone("PdhCollectQueryData returned 0x%08x" % status)

    def value(self):
        v = _CounterValue()
        if self._pdh.PdhGetFormattedCounterValue(self._counter, PDH_FMT_DOUBLE, None, ctypes.byref(v)):
            return None
        return v.value if v.status in (0, 1) else None                 # PDH_CSTATUS_VALID_DATA, _NEW_DATA

    def close(self):
        self._pdh.PdhCloseQuery(self._query)


class CpuPowerSource:
    """The CPU package's power in watts. `lib` (tests) is a function of the counter's path making an
    object with `_Pdh`'s calls; `mono` a monotonic clock."""
    name = "cpu_power"
    COUNTER = r"\Energy Meter(rapl_package0_pkg)\Power"

    def __init__(self, lib=None, mono=time.monotonic, min_gap=PDH_MIN_S, gap=GAP_S):
        self._factory, self._mono = lib, mono
        self.min_gap, self.gap = min_gap, gap
        self._q = None
        self._at = None
        self._last = None

    def open(self):
        if self._factory is None:
            _windows("CPU power")
        self._q = (self._factory or _Pdh)(self.COUNTER)
        self._at = self._last = None

    def read(self):
        q = self._q
        if q is None:
            raise SourceGone("not open")
        now = self._mono()
        if self._at is not None and now - self._at < self.min_gap:
            return {"power_w": self._last}
        follows = self._at is not None and now - self._at <= self.gap
        q.collect()
        self._at = now
        value = _num(q.value()) if follows else None
        self._last = value / 1000.0 if value is not None and value >= 0 else None
        return {"power_w": self._last}

    def close(self):
        q, self._q = self._q, None
        self._at = self._last = None
        if q is not None:
            try:
                q.close()
            except Exception:                                           # noqa: BLE001
                pass


def real_sources():
    """The four sources over the system's own calls, unopened."""
    return {"cpu": CpuSource(), "mem": MemSource(), "gpu": GpuSource(), "cpu_power": CpuPowerSource()}


# ================================================================================ the settings line

def read_settings(live):
    """The `Attr` name-to-value dict of the game's attributes.xml under the LIVE folder `live`, or None
    when it cannot be read or parsed. Opened only through `winutil.open_shared`, read whole and closed
    before it is parsed."""
    if live is None:
        return None
    try:
        with winutil.open_shared(Path(live).joinpath(*frames.ATTRIBUTES)) as f:
            data = f.read()
        root = ET.fromstring(data)
    except (OSError, ET.ParseError, ValueError):
        return None
    attrs = {}
    for attr in root.iter("Attr"):
        name, value = attr.get("name"), attr.get("value")
        if name is not None and value is not None:
            attrs[name] = value
    return attrs


def _whole(text):
    """The whole number a settings value spells ("2", "2.0"), else None."""
    try:
        v = float(str(text).strip())
    except ValueError:
        return None
    return int(v) if math.isfinite(v) and v == int(v) else None


def _shown(text):
    return "".join(c if " " <= c <= "~" else "?" for c in str(text).strip())[:16]


def _word(table, name, text):
    n = _whole(text)
    return table[n] if n in table else "%s %s" % (name, _shown(text))


def _differs(a, b):
    x, y = _whole(a), _whole(b)
    if x is not None and y is not None:
        return x != y
    return str(a).strip() != str(b).strip()


def settings_parts(attrs, head):
    """The settings line's parts, in order: the renderer, `<Width>x<Height>`, the upscaler, the preset
    (`Custom (<preset>)` when any SysSpec_* differs from SysSpec), VSync, the refresh rate. `head` is the
    capture's run head (its `picture` gives the renderer and the refresh rate) or None (no renderer and
    no refresh part then). A part whose value is missing is left out, but for the two attributes whose
    default is known (the upscaling technique, VSync); a number the tables do not know is shown as its
    name and number. [] for no attributes."""
    if not isinstance(attrs, dict):
        return []
    picture = head.get("picture") if isinstance(head, dict) else None
    picture = picture if isinstance(picture, dict) else {}
    parts = []
    renderer = picture.get("renderer")
    if isinstance(renderer, str) and renderer.strip():
        parts.append(_shown(renderer))
    w, h = _whole(attrs.get("Width")), _whole(attrs.get("Height"))
    if w and h and w > 0 and h > 0:
        parts.append("%dx%d" % (w, h))
    upscaler = _word(TECHNIQUES, "UpscalingTechnique", attrs.get("UpscalingTechnique", GAME_DEFAULTS["UpscalingTechnique"]))
    if attrs.get("Upscaling") is not None:
        upscaler += " " + _word(UPSCALING, "Upscaling", attrs["Upscaling"])
    parts.append(upscaler)
    spec = attrs.get("SysSpec")
    if spec is not None:
        preset = _word(PRESETS, "SysSpec", spec)
        custom = any(_differs(v, spec) for k, v in attrs.items() if k.startswith(frames.SETTINGS_PREFIX))
        parts.append("Custom (%s)" % preset if custom else preset)
    parts.append(_word(VSYNC, "VSync", attrs.get("VSync", GAME_DEFAULTS["VSync"])))
    hz = _num(picture.get("hz"))
    if hz is not None and hz > 0:
        parts.append("%d Hz" % _half_up(hz))
    return parts


# ================================================================================ levels and the event

def level(value, warn, bad, prev=None, margin=0, low=False):
    """"ok", "warn" or "bad" for `value` (None for None). High is bad, entered at or over the number;
    with `low`, entered under it. With `prev` (the last level), a level is left for a better one only
    once the value is past its number by `margin` (at or under the number less the margin, 0 always
    being enough; with `low`, at or over the number plus the margin), one level at a time."""
    if value is None:
        return None

    def worse(number):
        return value < number if low else value >= number
    raw = "bad" if worse(bad) else "warn" if worse(warn) else "ok"
    if prev not in ("warn", "bad") or _ORDER.index(raw) >= _ORDER.index(prev):
        return raw
    numbers = {"warn": warn, "bad": bad}
    held = prev
    while held != raw:
        n = numbers[held]
        if not (value >= n + margin if low else value <= max(n - margin, 0)):
            break
        held = _ORDER[_ORDER.index(held) - 1]
    return held


def _default_limits():
    from . import config                                                # the one reader of the limits
    return config.stats_limits(None)[0]


def limit_pair(name, limits, static):
    """(warn, bad) for a level row (a name of LEVELS): the limits' own pair; `gpu_temp` null from the
    card's maximum, else GPU_TEMP_FALLBACK; a pair that is not two numbers takes the recommended one.
    With `limits` {} it is the recommended pair: the service words the settings pop-up's `rec` with it
    (T658 stage S5), so the pop-up and the levels use one rule."""
    key = LEVELS[name][0]
    given = limits.get(key) if isinstance(limits, dict) else None
    if isinstance(given, dict) and _num(given.get("warn")) is not None and _num(given.get("bad")) is not None:
        return _num(given["warn"]), _num(given["bad"])
    if name == "gpu_temp":
        top = _num((static or {}).get("temp_max"))
        return (top - GPU_TEMP_UNDER, top) if top is not None and top > 0 else GPU_TEMP_FALLBACK
    pair = _default_limits()[key]
    return float(pair["warn"]), float(pair["bad"])


def _int_text(v):
    return None if v is None else str(_half_up(v))


def _dec_text(v):
    return None if v is None else "%.1f" % v


def _loss_shown(v):
    """A packet loss as the number shown, rounded half up once: to a tenth under 10, whole from there (9.96
    is 10, 12.46 is 12)."""
    tenths = _half_up(v * 10.0) / 10.0
    return float(_half_up(v)) if tenths >= 10 else tenths


def _loss_text(v):
    """`_loss_shown`'s number as text: whole from 10 up and for none at all ("0"), else one decimal."""
    return None if v is None else "%d" % v if v >= 10 or v == 0 else "%.1f" % v


def _judged(name, value, limits, static, prev, levels):
    """(level, word) of a level row (a name of LEVELS) for `value`, (None, None) for no value; the level
    is put in `levels`, the memory the next call gets back as `prev`."""
    if value is None:
        levels[name] = None
        return None, None
    warn, bad = limit_pair(name, limits, static)
    lvl = level(value, warn, bad, prev.get(name), MARGINS.get(name, MARGIN), LEVELS[name][1])
    levels[name] = lvl
    words = LEVELS[name][2]
    return lvl, words[0] if lvl == "warn" else words[1] if lvl == "bad" else None


def _debug_of(stream):
    """The stream's `debug` block, or None: no model, or a model without one (plan T1009 5.4)."""
    debug = stream.get("debug") if isinstance(stream, dict) else None
    return debug if isinstance(debug, dict) else None


def _server(stream, limits, prev, levels):
    """The event's `server`, or None (the key is then left out) when the model has no `debug` block: the
    server's frame rate (whole), the ping in ms (whole, "1,240") and the packet loss in percent, each
    {"text", "level", "word"}. `state` "stale": the model is stale, every text `?`; "none": the game is in
    its menu or loading, so no server is joined, every text the en dash; else "ok", where a number the
    stream did not send is `?`. Each is judged on the number shown, as the frame rate is. Pure but for
    `levels`, which takes the three levels while the block is there."""
    debug = _debug_of(stream)
    if debug is None:
        return None
    game = stream.get("game")
    state = "stale" if stream.get("stale") is True else \
        "none" if isinstance(game, dict) and game.get("state") in MENU_STATES else "ok"
    fps, ping, loss = (_num(debug.get(key)) if state == "ok" else None
                       for key in ("server_fps", "ping_ms", "loss_pct"))
    fps, ping = (None if v is None else _half_up(v) for v in (fps, ping))
    loss = None if loss is None else _loss_shown(loss)
    missing = NO_SERVER if state == "none" else UNKNOWN
    out = {"state": state}
    for key, name, value, text in (("fps", "server_fps", fps, _int_text(fps)),
                                   ("ping", "ping", ping, None if ping is None else "{:,}".format(ping)),
                                   ("loss", "loss", loss, _loss_text(loss))):
        lvl, word = _judged(name, value, limits, None, prev, levels)
        out[key] = {"text": missing if text is None else text, "level": lvl, "word": word}
    return out


def _game_vram(stream):
    """(used, budget) in GiB from the game's own figures, or None: no `debug` block, a stale model, or not
    two numbers with a budget above 0. The GPU memory row is then the card's, as without a stream."""
    debug = _debug_of(stream)
    if debug is None or stream.get("stale") is True:
        return None
    used, budget = _num(debug.get("vram_used_mb")), _num(debug.get("vram_budget_mb"))
    if used is None or budget is None or budget <= 0:
        return None
    return used / MIB_PER_GIB, budget / MIB_PER_GIB


def _fill(v, of):
    if v is None or of is None or of <= 0:
        return None
    return round(min(1.0, max(0.0, v / of)), 2)


def _newest_t(rows):
    ts = [r["t"] for r in rows if isinstance(r.get("t"), int) and not isinstance(r.get("t"), bool)]
    return max(ts) if ts else None


def _graph(now, rows):
    end = int(math.floor((now - GRAPH_LAG_S) / GRAPH_STEP_S)) * GRAPH_STEP_S
    start = end - GRAPH_STEP_S * GRAPH_POINTS
    sums = [[0, 0.0] for _ in range(GRAPH_POINTS)]
    for row in rows:
        t = row.get("t")
        if isinstance(t, bool) or not isinstance(t, int) or not start <= t < end or not frames.row_ok(row):
            continue
        cell = sums[(t - start) // GRAPH_STEP_S]
        cell[0] += row["n"]
        cell[1] += row["ms"]
    points = [_half_up(1000.0 * n / ms) if ms > 0 else None for n, ms in sums]
    peak = max((p for p in points if p is not None), default=0)
    return {"step_s": GRAPH_STEP_S, "top": max(GRAPH_TOP, int(math.ceil(peak / 10.0)) * 10), "fps": points}


def build(now, readings, static, game, attrs, limits, prev, stream=None):
    """(event, levels): the `stats` event of the plan's *Data shapes* as a dict, and the levels to pass
    back as `prev` next time. `readings`: {"cpu", "mem", "gpu", "cpu_power"}, each a source's reading or
    None; `static`: the GPU's static values or None; `game`: {"state", "rows", "head"} ("capturing"
    turns into "no_frames" when no row's second ended within FRESH_S of `now`; a state it does not know
    is "failed"); `attrs`: `read_settings`'s dict or None; `limits`: `stats.limits` as
    `config.stats_setting` gives them (None: the recommended ones); `prev`: the last call's levels or
    None; `stream`: the stream's model (`Readouts.sample`) or None, read and never changed: with a `debug`
    block in it the event has `server` and, when the game sent them, its own GPU memory figures. Pure: no
    clock, no I/O. Every value that cannot be read is null, and so are its fill, level and word."""
    readings = readings if isinstance(readings, dict) else {}
    static = static if isinstance(static, dict) else {}
    game = game if isinstance(game, dict) else {}
    prev = prev if isinstance(prev, dict) else {}
    limits = limits if isinstance(limits, dict) else _default_limits()
    levels = {}

    def judged(name, value):
        return _judged(name, value, limits, static, prev, levels)

    def part(name):
        got = readings.get(name)
        return got if isinstance(got, dict) else {}

    state = game.get("state")
    state = state if state in STATES and state != "no_frames" else "failed"
    rows = [r for r in (game.get("rows") or []) if isinstance(r, dict)]
    if state == "capturing":
        newest = _newest_t(rows)
        if newest is None or now - (newest + 1) > FRESH_S:
            state = "no_frames"

    fps = dict.fromkeys(("text", "level", "word", "low", "ms", "limit"))
    graph = None
    levels["fps"] = None
    if state == "capturing":
        last3 = frames.figures(rows[-FPS_ROWS:])
        rate = _num(last3["fps"]) if last3 else None
        if rate is not None and rate > 0:
            shown = _half_up(rate)
            fps["text"], fps["ms"] = str(shown), "%.1f" % (1000.0 / rate)
            fps["level"], fps["word"] = judged("fps", shown)
        last60 = frames.figures(rows[-LOW_ROWS:])
        if last60 and last60["seconds"] >= LOW_MIN_ROWS and _num(last60["low1_fps"]):
            fps["low"] = _int_text(last60["low1_fps"])
        last10 = frames.figures(rows[-LIMIT_ROWS:])
        if last10:
            fps["limit"] = LIMIT_WORDS.get(last10["reading"])
        graph = _graph(now, rows)

    gpu = part("gpu")
    load = _num(gpu.get("load"))
    load = None if load is None else min(100.0, max(0.0, load))
    temp = _num(gpu.get("temp"))
    temp_shown = None if temp is None else _half_up(temp)
    t_level, t_word = judged("gpu_temp", temp_shown)
    power, limit_w = _num(gpu.get("power_w")), _num(static.get("power_limit_w"))
    limit_w = limit_w if limit_w is not None and limit_w > 0 else None
    p_level, p_word = judged("gpu_power", None if power is None or limit_w is None else 100.0 * power / limit_w)
    used, total = _num(gpu.get("mem_used_gb")), _num(gpu.get("mem_total_gb"))
    in_game = _game_vram(stream)
    if in_game is not None:                                             # the game's own figures lead
        used, total = in_game
    total = total if total is not None and total > 0 else None
    used = used if total is not None else None
    v_level, v_word = judged("vram", None if used is None else 100.0 * used / total)
    gpu_block = {"load": {"text": _int_text(load), "fill": _fill(load, 100.0)},
                 "temp": {"text": _int_text(temp_shown), "level": t_level, "word": t_word},
                 "power": {"text": _int_text(power), "of": _int_text(limit_w), "fill": _fill(power, limit_w),
                           "level": p_level, "word": p_word},
                 "vram": {"text": _dec_text(used), "of": _dec_text(total), "fill": _fill(used, total),
                          "level": v_level, "word": v_word}}
    if in_game is not None:
        gpu_block["vram"]["from"] = "game"

    cpu_load = _num(part("cpu").get("load"))
    cpu_load = None if cpu_load is None else min(100.0, max(0.0, cpu_load))
    c_level, c_word = judged("cpu_load", None if cpu_load is None else _half_up(cpu_load))
    cpu_power = _num(part("cpu_power").get("power_w"))
    cpu_power = cpu_power if cpu_power is not None and cpu_power >= 0 else None
    cpu_block = {"load": {"text": _int_text(cpu_load), "fill": _fill(cpu_load, 100.0), "level": c_level,
                          "word": c_word},
                 "power": {"text": _int_text(cpu_power)},
                 "temp": None}

    mem = part("mem")
    m_used, m_total = _num(mem.get("used_gb")), _num(mem.get("total_gb"))
    m_total = m_total if m_total is not None and m_total > 0 else None
    m_used = m_used if m_total is not None else None
    m_level, m_word = judged("mem", None if m_used is None else 100.0 * m_used / m_total)
    mem_block = {"text": _dec_text(m_used), "of": _dec_text(m_total), "fill": _fill(m_used, m_total),
                 "level": m_level, "word": m_word}

    head = game.get("head") if state in ("capturing", "no_frames") else None
    parts = settings_parts(attrs, head) if isinstance(attrs, dict) else []
    settings = {"text": SEPARATOR.join(parts) if parts else None, "parts": parts}

    event = {"v": 1, "t": int(math.floor(now)), "game": {"state": state, "word": STATES[state]},
             "fps": fps, "graph": graph, "gpu": gpu_block, "cpu": cpu_block, "mem": mem_block,
             "settings": settings}
    server = _server(stream, limits, prev, levels)
    if server is not None:
        event["server"] = server
    return event, levels


def dumps(event):
    """The event as one line of ASCII JSON."""
    return json.dumps(event, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


# ================================================================================ the sampler

class Sampler:
    """The sampling thread. `sources`: name -> source ("cpu", "mem", "gpu", "cpu_power"; a name left out
    is never read). `publish(text)`: hands on one event's text. `pages()`: the number of pages open.
    `game()`: the game's snapshot, {"state": <word>, "recent": <a function giving the capture's rows> or
    "rows": [...], "head": <the run head> or None}. `limits()`: the limits as `config.stats_setting`
    gives them. `live`: the game's LIVE folder or None. `log`: a `logging.Logger` or None. `mono` (the
    retry and settings times), `clock` (the event's time) and `cpu_time` (a sample's cost) are for
    tests; `settings` reads attributes.xml (`read_settings`). `stream()`: the stream's model (`build`'s
    `stream`), asked once a sample; None, or one that raises, is no stream for that sample."""

    def __init__(self, sources, publish, pages, game, limits, live, log=None, mono=time.monotonic,
                 clock=time.time, cpu_time=time.thread_time, every=EVERY_S, settings=read_settings,
                 stream=None):
        self._sources = {name: sources[name] for name in SOURCE_NAMES if name in sources}
        self._publish, self._pages, self._game, self._limits = publish, pages, game, limits
        self._live, self._log = live, log
        self._mono, self._clock, self._cpu_time, self._every = mono, clock, cpu_time, every
        self._settings = settings
        self._game_stream = stream              # plan T1009 stage B6a
        self._lock = threading.Lock()           # the thread handle and the status fields
        self._thread = None
        self._halt = None
        self._sampling = False
        self._samples = 0
        self._costs = collections.deque(maxlen=COST_WINDOW)
        self._open = {name: False for name in self._sources}
        self._retry_at = {name: None for name in self._sources}
        self._said_state = {name: None for name in self._sources}   # "ok" / "unavailable", for the log
        self._status = {name: "not read yet" for name in self._sources}
        self._static = None                     # the GPU's static values from its last good open
        self._prev = None
        self._prev_limits = None                # the limits the last sample used (a copy), for R27
        self._attrs = None
        self._attrs_at = None
        self._attrs_off = None
        self._said = set()

    # -- what the service calls -------------------------------------------------------------------

    def start(self):
        """Start the thread. True when it runs (it already did, or it starts now); False while a stopped
        thread is still held inside a source call (start again later)."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return not self._halt.is_set()
            halt = threading.Event()
            thread = threading.Thread(target=self._main, args=(halt,), name="scdash-stats", daemon=True)
            self._thread, self._halt = thread, halt
        thread.start()
        return True

    def stop(self):
        """Stop the thread; returns within STOP_S even when a source call never returns."""
        t0 = time.monotonic()
        with self._lock:
            thread, halt = self._thread, self._halt
            if halt is not None:
                halt.set()
            self._sampling = False
        if thread is not None and thread is not threading.current_thread():
            thread.join(max(0.0, STOP_S - (time.monotonic() - t0)))

    def status(self):
        """{"sampling", "samples", "last_ms", "sources"}: `last_ms` is the mean CPU time of the last
        COST_WINDOW samples (a single sample's thread time moves in 15.6 ms steps on Windows [seen,
        2026-12-12]), None before the first; each source "ok", "unavailable: <words>" or "not read yet"."""
        with self._lock:
            alive = self._thread is not None and self._thread.is_alive() and not self._halt.is_set()
            costs = list(self._costs)
            return {"sampling": bool(alive and self._sampling), "samples": self._samples,
                    "last_ms": round(sum(costs) / len(costs), 2) if costs else None,
                    "sources": dict(self._status)}

    def close(self):
        """Close the open sources. Only with no thread running (after `stop` returned with the thread
        ended, or when only `sample` was used)."""
        for name in self._sources:
            if self._open[name]:
                self._close(name)

    # -- the thread -------------------------------------------------------------------------------

    def _main(self, halt):
        try:
            due = time.monotonic()
            while not halt.wait(max(0.0, due - time.monotonic())):
                try:
                    self.sample(halt)
                except Exception as e:                                  # noqa: BLE001
                    self._say_once("sample:" + e.__class__.__name__, "stats: a sample failed (%s)", _describe(e))
                due += self._every
                if due < time.monotonic():
                    due = time.monotonic() + self._every
        finally:
            self.close()

    def sample(self, halt=None):
        """One sample: nothing when no page is open (None), else the event's text, published."""
        try:
            pages = int(self._pages())
        except Exception:                                               # noqa: BLE001
            pages = 0
        if pages <= 0:
            self._sampling = False
            return None
        self._sampling = True
        c0 = self._cpu_time()
        readings = {}
        for name in SOURCE_NAMES:
            if halt is not None and halt.is_set():
                return None
            readings[name] = self._read(name) if name in self._sources else None
        game = self._snapshot()
        attrs = self._settings_now(game["state"])
        try:
            limits = self._limits()
        except Exception:                                               # noqa: BLE001
            limits = None
        if limits != self._prev_limits:                                 # T658 stage S5 (R27): new numbers
            self._prev = None                                           # drop the levels' memory
            self._prev_limits = copy.deepcopy(limits)
        event, self._prev = build(self._clock(), readings, self._static, game, attrs, limits, self._prev,
                                  stream=self._stream_now())
        text = dumps(event)
        if halt is not None and halt.is_set():
            return None
        try:
            self._publish(text)
        except Exception as e:                                          # noqa: BLE001
            self._say_once("publish:" + e.__class__.__name__, "stats: an event could not be handed on (%s)",
                           _describe(e))
        cost = (self._cpu_time() - c0) * 1000.0
        with self._lock:
            self._samples += 1
            self._costs.append(cost)
        return text

    def _snapshot(self):
        try:
            snap = self._game() if self._game is not None else None
        except Exception:                                               # noqa: BLE001
            snap = None
        snap = snap if isinstance(snap, dict) else {"state": "failed"}
        state = snap.get("state")
        rows = []
        if state == "capturing":
            recent = snap.get("recent")
            try:
                rows = list(recent()) if callable(recent) else list(snap.get("rows") or [])
            except Exception:                                           # noqa: BLE001
                rows = []
        head = snap.get("head")
        return {"state": state, "rows": rows, "head": head if isinstance(head, dict) else None}

    def _stream_now(self):
        """The stream's model as it is now, or None (no callable, or one that raises)."""
        try:
            return self._game_stream() if self._game_stream is not None else None
        except Exception:                                               # noqa: BLE001
            return None

    def _settings_now(self, state):
        now = self._mono()
        off = state == "off"
        if self._attrs_at is None or now - self._attrs_at >= SETTINGS_S or off != self._attrs_off:
            try:
                self._attrs = self._settings(self._live) if self._live is not None else None
            except Exception:                                           # noqa: BLE001
                self._attrs = None
            self._attrs_at, self._attrs_off = now, off
        return self._attrs

    def _read(self, name):
        source = self._sources[name]
        now = self._mono()
        if not self._open[name]:
            if self._retry_at[name] is not None and now < self._retry_at[name]:
                return None
            try:
                source.open()
            except Exception as e:                                      # noqa: BLE001
                self._gone(name, e, now)
                return None
            self._open[name] = True
            if name == "gpu":
                static = getattr(source, "static", None)
                self._static = dict(static) if isinstance(static, dict) else None
        try:
            got = source.read()
            if not isinstance(got, dict):
                raise SourceGone("its reading is not a set of values")
        except Exception as e:                                          # noqa: BLE001
            self._gone(name, e, now)
            return None
        self._mark(name, "ok", "ok")
        return got

    def _gone(self, name, e, now):
        self._close(name)
        self._retry_at[name] = now + RETRY_S
        words = _describe(e)[:WORDS_MAX]
        self._mark(name, "unavailable", "unavailable: " + words)

    def _close(self, name):
        self._open[name] = False
        try:
            self._sources[name].close()
        except Exception:                                               # noqa: BLE001
            pass

    def _mark(self, name, state, status):
        """A source's state: one log line when it changes (a first "ok" is not news, a first failure is)."""
        with self._lock:
            self._status[name] = status
        before, self._said_state[name] = self._said_state[name], state
        if state != before and (before is not None or state != "ok"):
            if state == "ok":
                self._say("stats: %s is read again", name)
            else:
                self._say("stats: %s cannot be read (%s); tried again in %d s", name, status[len("unavailable: "):],
                          int(RETRY_S))

    def _say(self, fmt, *args):
        if self._log is None:
            return
        try:
            self._log.warning(fmt, *args)
        except Exception:                                               # noqa: BLE001
            pass

    def _say_once(self, key, fmt, *args):
        if key in self._said or len(self._said) > 100:
            return
        self._said.add(key)
        self._say(fmt, *args)


# ================================================================================ the command

def main():
    """`python -m scdash.sysstats` from `dashboard/`: one event from the real sources, and the CPU time of
    a sample, the mean of COST_SAMPLES samples taken back to back (the power counter collected at each:
    its 0.9 s rule set aside for the count only, so the cost is a full sample's)."""
    from . import config
    settings, _notes = config.load_settings(config.DATA_DIR)
    live = config.live_folder(settings)
    limits = settings["stats"]["limits"]
    sources = real_sources()
    sampler = Sampler(sources, publish=lambda text: None, pages=lambda: 1, game=lambda: {"state": "off"},
                      limits=lambda: limits, live=live)
    try:
        sampler.sample()                    # opens the sources: the first CPU load and power are no reading
        time.sleep(1.0)
        text = sampler.sample()
        print(json.dumps(json.loads(text), indent=2, ensure_ascii=True))
        for name, words in sampler.status()["sources"].items():
            if words != "ok":
                print("%s: %s" % (name, words))
        sources["cpu_power"].min_gap, sources["cpu_power"].gap = 0.0, float("inf")
        c0 = time.thread_time()
        for _ in range(COST_SAMPLES):
            sampler.sample()
        cost = (time.thread_time() - c0) * 1000.0 / COST_SAMPLES
    finally:
        sampler.close()
    print("sample: %.2f ms of CPU" % cost)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
