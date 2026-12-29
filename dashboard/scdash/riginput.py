"""Stage M2: the rig's own buttons, read only (dashboard/CLAUDE.md,
"The rig's inputs"). The operator rule that turns them into a mode is `scdash/operatormode.py`.

**Not to be switched on yet** (the user, 2026-12-02, about 2 PM): `rig_input.enabled` stays false
until a cheaper reader is designed, built and measured. The first backend, winmm's, cost about 2 to
4.5 % of one core while its thread ran [seen 2026-12-02, T171] and is gone (its code is in the
history, `5f0e1d5`). `HidBackend` (stage H1) reads the MTQ and the AB6 as USB HID
devices instead. The hands-on check is done (2026-12-02); switching it on in the live config waits
for stages H1 and H2 on `main` (the user's word, 2026-12-02, 6:58 PM, read by the lead).

**The backend** is the only part that touches a device. Its interface (review T175's
four gaps closed):

- `find(names)` -> `{name: key or None}` for the names given only (the devices the thread does not
  hold); a device the backend holds already is answered with its key and never opened again. A key is
  any hashable value but None (HID's: the interface path's text, which is never logged or shown). It
  may raise: the thread counts it as nothing found.
- `buttons(key)` -> a mask (an int, bit n-1 is button n, any number of buttons): the newest state;
  or, when the watched buttons changed more than once since the last call, a tuple of masks in the
  order the device reported them, the state last (fix round 1 of review T188: the thread takes
  each one's rising edges in that order, so a quick knob turn ends on the right detent and a double
  tap is two presses); `NOT_YET` (held and healthy, no state read yet); or None or anything else
  when the read failed (the device is lost).
  It may raise, counted as a failed read.
- `release(key)`: the thread calls it every time it drops a device; a key not held is a no-op.
- `close()`: called once, in a `finally` at the end of the thread, whatever ends it; idempotent.
- `foreground()` (stage H2): the foreground window's process id, or None (no foreground
  window, or the look failed). Called by the thread only at a poll that found a rising edge, never at
  any other poll. It may raise, counted, and the poll's edges then carry None. A backend without it
  gives None for every edge.
- `fenced`: True only for the tests' `FencedBackend`.

**The thread** makes its backend at each start, on itself (`backend_factory`), so nothing is loaded
before the game runs.

- **Found by ids only**, never by name or order (root CLAUDE.md §1: the AB6 is VID 346E PID 1002, the
  MTQ VID 346E PID 1101).
- **Rising edges only,** of the MTQ's knob detents 17 to 21 and the AB6's 4 and 24 (`WATCHED`).
- **A baseline at every (re)acquire, from the device's first state.** The settle window
  (SETTLE_SECONDS) starts at the first state the backend gives after an acquire, not at the acquire:
  every state in the window replaces the baseline, so a knob resting on a detent (never sent to the
  game) is never a press, even from a device whose first state comes late. `NOT_YET` is neither a
  failure nor a baseline.
- **The poll** is POLL_HZ, 20 a second: the thread's own wake-ups were most of the cost
  [seen 2026-12-02, T174 probes F and G], and the HID backend looks at every report queued since the
  last poll, so a press shorter than a poll is still seen (one about 18 ms or
  shorter can fall in the gap between the device's queue of 32 reports and the next poll). The thread
  sleeps with `time.sleep` (a high-resolution wait on Windows since Python 3.11; cheaper per wake-up
  than `Event.wait` [seen, probe F]). It runs only while the service says so (the game running, the
  game's joystick list logged, `rig_input.enabled`); a device missing, or dropped, is looked up again
  every LOOKUP_SECONDS, never more often. It ends within one poll of `stop()`.
- **Nothing kept but the edges:** each rising edge waits in a short queue (MAX_PRESSES) for the
  service's next turn (`take`); `status()` says only whether the thread runs and which devices are
  found. No button state and no key reaches a file, a log or `status`. The poll intervals
  (`intervals`, `interval_max`, `interval_stats()`) are kept for a measurement only.
- **Each edge carries the foreground window's process id** (stage H2, the
  user's "Show unknown"): at a poll that found one or more rising edges the thread asks the backend
  once (`foreground()`: two read-only user32 calls, no handle to any process) and queues every edge of
  that poll with the answer, so `take()` gives (device, button, process id or None). The edges of
  one poll were found at one moment, so they share the look; a poll without an edge makes no call.
  The service compares the id with the game's (`ProcessProbe.game_pids`); the id is never logged,
  stored or in `status`. The look is taken when the poll finds the edge, up to a poll (about 50 ms,
  more when a wake is late) after the press: a window switched in that time is the one read.
- **The tests' fence** (`FENCE_ENV`, the variable `service.GAME_FENCE_ENV` names, set by
  tests/scdash_testlib.py for the whole run and every process it starts): with it set,
  `default_backend()` gives `FencedBackend`, which finds no device and loads no DLL, so no test can
  reach the real stick and throttle. A test that wants a reader hands in a stand-in backend, or an
  `HidBackend` whose loader gives fakes of the three DLLs.

**The session recorder's rig part** (stage R2, `.claude/scbot/notes/T220/DESIGN.md` §4.4): only with
a `sink` (`RigReader(..., sink=, classify=)`; the service hands it the recorder's `emit`).

- **No sink: the reader runs today's code.** No span finder, no axis work, no extra look; `take()`
  gives today's 3-tuples. Its edges are numbered (`take(with_seq=True)`), the watched rising edges
  only.
- **With a sink, every button's press and release** of both devices, in report order, a device after
  the other within a poll (MTQ first): the HID backend learns at the open the run of 128 bits in report
  id 1 holding usages 1 to 128 (`record_all()`: 16 bytes on the MTQ, 17 bytes with a shift of 4 on the
  AB6, whose usage 1 sits at bit 4 of byte 17), compares it report by report (one comparison for a
  batch of equal reports), and hands the changes on through `changes(key)`; `buttons()` gives what it
  gives today, its watched steps taken from the same finder. `take()`'s watched rising edges come from
  those edges and carry the `seq` of their `btn` line (one finder). A backend without `changes`
  (a stand-in) gives its edges from its masks, at the poll's time (`est` 0); an HID device whose
  button field is not that span records no buttons (`status()["record"]`, with the fixed words of
  why) and `take()` works as today for it. A fault while learning (a raise) reads the same way, its
  why naming the error's class (`LEARN_FAULT`); it is counted in `status()["record"]["errors"]` and
  said once through `say` (`RigReader(say=)`, the service's log).
- **The settle window holds for every button:** no edge in it, one `held` line at its end with the
  buttons down, at every acquire after a `found` line (and a `lost` line at a drop).
- **Times:** a `btn` line's stamp is the poll's `monotonic_ns` less the report's place in its batch at
  the device's report rate (`REPORT_NS`), `est` 1; a read left pending at the last poll is anchored
  there plus a report period; `gap` 1 for a change found at a full batch's first button report.
- **Axis spans** (`AXIS_QUIET_SECONDS`): the newest report's axis bytes against the last poll's, a
  span from the first change to 1 s without one, the value read once at its end
  (`HidP_GetUsageValue`, scaled by the cap's logical range); no value while it runs.
- **Bounds that never touch `take()`:** at most `RECORD_BTN_RATE` edges a second a device reach the
  sink (a `drop` line for the rest); a button past `MUTE_EDGES` in `MUTE_WINDOW` is muted until
  `MUTE_QUIET` passes with no edge of it. Every edge found after the settle window is numbered, so a
  muted or dropped one leaves a gap in the `btn` lines' numbers.
- **`rigstat`** every `RIGSTAT_SECONDS` a device; **`fg`** a word from `classify` (the process id goes
  no further); a `sink` or `classify` that raises is counted in `errors` and never stops the thread.
- **No new call to a device:** the recording's three functions (`_RECORD_SIGNATURES`) parse blank or
  received buffers only, and are looked up at the first open with a sink.

Standard library only.
"""
import ctypes
import ctypes.wintypes as wt
import os
import threading
import time
from collections import deque

FENCE_ENV = "SCDASH_TEST_NO_GAME"             # service.GAME_FENCE_ENV (a test holds them equal)

MTQ, AB6 = "mtq", "ab6"
# (name, (vendor id, product id)) as HID reads them (root CLAUDE.md §1), looked for in this order.
DEVICES = ((MTQ, (0x346E, 0x1101)), (AB6, (0x346E, 0x1002)))
WATCHED = {MTQ: (17, 18, 19, 20, 21), AB6: (4, 24)}

POLL_HZ = 20.0
LOOKUP_SECONDS = 10.0
SETTLE_SECONDS = 0.5
MAX_PRESSES = 64                              # edges waiting for the service's turn; older ones are dropped
INTERVAL_MS = 1000                            # the poll intervals' record: a count per whole ms, the last 1 s and more

NOT_YET = object()                            # buttons(): held and healthy, no state read yet (compared with `is`)

# The session recorder's rig part (stage R2, T220's DESIGN.md §4.4): only with a sink.
RECORD_BTN_RATE = 100                         # edges a second a device that reach the sink; the rest in a `drop` line
MUTE_EDGES = 120                              # a button with more edges than this in MUTE_WINDOW is muted ...
MUTE_WINDOW = 2.0
MUTE_QUIET = 5.0                              # ... until this long with no edge of it
AXIS_QUIET_SECONDS = 1.0                      # an axis span ends after this long with no change
LEARN_FAULT = "the button field could not be read"   # a raise while learning a device's shape: its `why`
RIGSTAT_SECONDS = 10                          # a `rigstat` line a device this often
RECORD_BUTTONS = 128                          # usages 1 to 128 of report id 1, one run of 128 bits
_ALL_BUTTONS = (1 << RECORD_BUTTONS) - 1
REPORT_NS = {MTQ: 1_000_000, AB6: 1_036_000}  # a report's period [seen 2026-12-02: 1,000.2 and 965.4 a second]
DEVICE_WORDS = {MTQ: "MTQ", AB6: "AB6"}
FG_WORDS = ("game", "dash", "other", "none", "unknown")
AXIS_NAMES = {0x30: "X", 0x31: "Y", 0x32: "Z", 0x33: "RX", 0x34: "RY", 0x35: "RZ", 0x36: "SL0", 0x37: "SL1"}
MAX_VALUE_CAPS = 64                           # HidP_GetValueCaps above this is not read


def _mask(buttons):
    m = 0
    for b in buttons:
        m |= 1 << (b - 1)
    return m


# ---------------------------------------------------------------------------- the HID backend

RELEASE_WAIT_SECONDS = 0.5      # release()/close(): every cancelled read waited for within this, in all
MAX_LEAKED = 4                  # records whose cancel never completed, kept whole for the process's life
DEFAULT_REPORTS = 64            # the buffer's reports when HidD_GetNumInputBuffers fails
MAX_REPORTS = 512               # a queue size above this is not believed (DEFAULT_REPORTS instead)
MAX_REPORT_BYTES = 1024         # an input report longer than this is refused
MAX_USAGES = 4096               # HidP_MaxUsageListLength above this is refused
MAX_LIST_CHARS = 1 << 20        # the interface list's size above this is refused (2 MB)
LIST_TRIES = 3                  # the interface list read again when it grew between the two calls

_GENERIC_READ = 0x80000000
_FILE_SHARE_READ, _FILE_SHARE_WRITE = 1, 2
_OPEN_EXISTING = 3
_FILE_FLAG_OVERLAPPED = 0x40000000
_ERROR_IO_INCOMPLETE = 996
_ERROR_IO_PENDING = 997
_WAIT_OBJECT_0 = 0
_HIDP_STATUS_SUCCESS = 0x00110000
_HIDP_INPUT = 0
_BUTTON_PAGE = 9
_CR_SUCCESS = 0
_CR_BUFFER_SMALL = 0x1A
_CM_PRESENT = 0                 # CM_GET_DEVICE_INTERFACE_LIST_PRESENT
_INVALID_HANDLE = ctypes.c_void_p(-1).value


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class _HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wt.ULONG), ("VendorID", wt.USHORT), ("ProductID", wt.USHORT),
                ("VersionNumber", wt.USHORT)]


class _HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT), ("InputReportByteLength", wt.USHORT),
                ("OutputReportByteLength", wt.USHORT), ("FeatureReportByteLength", wt.USHORT),
                ("Reserved", wt.USHORT * 17), ("NumberLinkCollectionNodes", wt.USHORT),
                ("NumberInputButtonCaps", wt.USHORT), ("NumberInputValueCaps", wt.USHORT),
                ("NumberInputDataIndices", wt.USHORT), ("NumberOutputButtonCaps", wt.USHORT),
                ("NumberOutputValueCaps", wt.USHORT), ("NumberOutputDataIndices", wt.USHORT),
                ("NumberFeatureButtonCaps", wt.USHORT), ("NumberFeatureValueCaps", wt.USHORT),
                ("NumberFeatureDataIndices", wt.USHORT)]


class _HIDP_BUTTON_CAPS(ctypes.Structure):
    # The union's Range form: UsageMin and UsageMax; in its NotRange form UsageMin is the one Usage.
    _fields_ = [("UsagePage", wt.USHORT), ("ReportID", ctypes.c_ubyte), ("IsAlias", ctypes.c_ubyte),
                ("BitField", wt.USHORT), ("LinkCollection", wt.USHORT), ("LinkUsage", wt.USHORT),
                ("LinkUsagePage", wt.USHORT), ("IsRange", ctypes.c_ubyte),
                ("IsStringRange", ctypes.c_ubyte), ("IsDesignatorRange", ctypes.c_ubyte),
                ("IsAbsolute", ctypes.c_ubyte), ("ReportCount", wt.USHORT), ("Reserved2", wt.USHORT),
                ("Reserved", wt.ULONG * 9), ("UsageMin", wt.USHORT), ("UsageMax", wt.USHORT),
                ("StringMin", wt.USHORT), ("StringMax", wt.USHORT), ("DesignatorMin", wt.USHORT),
                ("DesignatorMax", wt.USHORT), ("DataIndexMin", wt.USHORT), ("DataIndexMax", wt.USHORT)]


class _HIDP_VALUE_CAPS(ctypes.Structure):
    # hidpi.h's HIDP_VALUE_CAPS, 72 bytes [ref: Microsoft Learn, "HIDP_VALUE_CAPS structure (hidpi.h)",
    # written from the documented layout; no SDK header on this PC to compare]. The union's Range form:
    # in its NotRange form UsageMin is the one Usage, at the same offset.
    _fields_ = [("UsagePage", wt.USHORT), ("ReportID", ctypes.c_ubyte), ("IsAlias", ctypes.c_ubyte),
                ("BitField", wt.USHORT), ("LinkCollection", wt.USHORT), ("LinkUsage", wt.USHORT),
                ("LinkUsagePage", wt.USHORT), ("IsRange", ctypes.c_ubyte), ("IsStringRange", ctypes.c_ubyte),
                ("IsDesignatorRange", ctypes.c_ubyte), ("IsAbsolute", ctypes.c_ubyte),
                ("HasNull", ctypes.c_ubyte), ("Reserved", ctypes.c_ubyte), ("BitSize", wt.USHORT),
                ("ReportCount", wt.USHORT), ("Reserved2", wt.USHORT * 5), ("UnitsExp", wt.ULONG),
                ("Units", wt.ULONG), ("LogicalMin", wt.LONG), ("LogicalMax", wt.LONG),
                ("PhysicalMin", wt.LONG), ("PhysicalMax", wt.LONG), ("UsageMin", wt.USHORT),
                ("UsageMax", wt.USHORT), ("StringMin", wt.USHORT), ("StringMax", wt.USHORT),
                ("DesignatorMin", wt.USHORT), ("DesignatorMax", wt.USHORT), ("DataIndexMin", wt.USHORT),
                ("DataIndexMax", wt.USHORT)]


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]


_P = ctypes.POINTER
_USAGE_ARGS = [ctypes.c_int, wt.USHORT, wt.USHORT, _P(wt.USHORT), _P(wt.ULONG), ctypes.c_void_p,
               ctypes.c_char_p, wt.ULONG]
# Every function the backend calls, with its (restype, argtypes), set once at the load: handles and
# pointers pointer-wide (HANDLE and c_void_p). Nothing else is ever looked up in these DLLs: no
# function that writes to a device or asks it for anything, and in user32 nothing that
# sends a window or a process anything (stage H2).
_SIGNATURES = {
    "cfgmgr32": {
        "CM_Get_Device_Interface_List_SizeW": (wt.DWORD, [_P(wt.ULONG), _P(_GUID), wt.LPCWSTR, wt.ULONG]),
        "CM_Get_Device_Interface_ListW": (wt.DWORD, [_P(_GUID), wt.LPCWSTR, ctypes.c_void_p, wt.ULONG, wt.ULONG]),
    },
    "hid": {
        "HidD_GetHidGuid": (None, [_P(_GUID)]),
        "HidD_GetAttributes": (wt.BOOLEAN, [wt.HANDLE, _P(_HIDD_ATTRIBUTES)]),
        "HidD_GetPreparsedData": (wt.BOOLEAN, [wt.HANDLE, _P(ctypes.c_void_p)]),
        "HidD_FreePreparsedData": (wt.BOOLEAN, [ctypes.c_void_p]),
        "HidD_GetNumInputBuffers": (wt.BOOLEAN, [wt.HANDLE, _P(wt.ULONG)]),
        "HidP_GetCaps": (ctypes.c_long, [ctypes.c_void_p, _P(_HIDP_CAPS)]),
        "HidP_GetButtonCaps": (ctypes.c_long, [ctypes.c_int, _P(_HIDP_BUTTON_CAPS), _P(wt.USHORT),
                                               ctypes.c_void_p]),
        "HidP_GetUsages": (ctypes.c_long, list(_USAGE_ARGS)),
        "HidP_SetUsages": (ctypes.c_long, list(_USAGE_ARGS)),
        "HidP_MaxUsageListLength": (wt.ULONG, [ctypes.c_int, wt.USHORT, ctypes.c_void_p]),
    },
    "kernel32": {
        "CreateFileW": (wt.HANDLE, [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD,
                                    wt.HANDLE]),
        "CloseHandle": (wt.BOOL, [wt.HANDLE]),
        "CreateEventW": (wt.HANDLE, [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]),
        "ReadFile": (wt.BOOL, [wt.HANDLE, ctypes.c_void_p, wt.DWORD, _P(wt.DWORD), _P(_OVERLAPPED)]),
        "GetOverlappedResult": (wt.BOOL, [wt.HANDLE, _P(_OVERLAPPED), _P(wt.DWORD), wt.BOOL]),
        "CancelIoEx": (wt.BOOL, [wt.HANDLE, _P(_OVERLAPPED)]),
        "WaitForSingleObject": (wt.DWORD, [wt.HANDLE, wt.DWORD]),
    },
    # Stage H2: the foreground window's process id, read only. Loaded on its own,
    # at the first `foreground()` (a poll that found an edge), through the same `loader` seam; an
    # HWND is pointer-wide (c_void_p), the id comes back through a DWORD given by reference.
    "user32": {
        "GetForegroundWindow": (ctypes.c_void_p, []),
        "GetWindowThreadProcessId": (wt.DWORD, [ctypes.c_void_p, _P(wt.DWORD)]),
    },
}

# Stage R2 (the session recorder): the three functions the recording adds, all parsing a blank report
# made here or a report already received, nothing asked of a device. Looked up in hid.dll at the first
# open with recording on (`record_all()`), never without it, so the reader without a sink loads and
# signs exactly what it did before.
_RECORD_SIGNATURES = {
    "hid": {
        "HidP_GetValueCaps": (ctypes.c_long, [ctypes.c_int, _P(_HIDP_VALUE_CAPS), _P(wt.USHORT), ctypes.c_void_p]),
        "HidP_SetUsageValue": (ctypes.c_long, [ctypes.c_int, wt.USHORT, wt.USHORT, wt.USHORT, wt.ULONG,
                                               ctypes.c_void_p, ctypes.c_char_p, wt.ULONG]),
        "HidP_GetUsageValue": (ctypes.c_long, [ctypes.c_int, wt.USHORT, wt.USHORT, wt.USHORT, _P(wt.ULONG),
                                               ctypes.c_void_p, ctypes.c_char_p, wt.ULONG]),
    },
}

# Records whose cancelled read never completed within RELEASE_WAIT_SECONDS: each kept whole (its
# buffer, its OVERLAPPED and its event handle) for the rest of the process's life, so a late
# completion can neither write into freed memory nor signal a handle value Windows gave to something
# else. Module-wide, not the backend's: a backend is dropped when its thread ends.
_LEAKED = []
_LEAK_LOCK = threading.Lock()


class _Refused(Exception):
    """A candidate that fails a check: fixed words, never a path."""


class _Api:
    """The three DLLs, each the backend's own instance with `use_last_error=True` (never the shared
    `ctypes` loader attribute, which keeps no last error), every function's signature set once."""

    def __init__(self, loader):
        self.cfg = loader("cfgmgr32", use_last_error=True)
        self.hid = loader("hid", use_last_error=True)
        self.k32 = loader("kernel32", use_last_error=True)
        for dll, table in ((self.cfg, _SIGNATURES["cfgmgr32"]), (self.hid, _SIGNATURES["hid"]),
                           (self.k32, _SIGNATURES["kernel32"])):
            _sign(dll, table)


def _sign(dll, table):
    """Every function of `table` looked up in `dll` once, its argtypes and restype set."""
    for fname, (restype, argtypes) in table.items():
        fn = getattr(dll, fname)
        fn.argtypes = list(argtypes)
        fn.restype = restype


class _Device:
    """One device held for reading: its handle, event, preparsed data, buffer and OVERLAPPED, its
    report's shape, and what the reads have found so far."""

    def __init__(self, name, key, handle):
        self.name, self.key, self.h = name, key, handle
        self.ev = None
        self.pp = ctypes.c_void_p()
        self.length = 0                 # input report bytes, the report id byte included
        self.rid = None                 # the report id that holds every watched button
        self.left = ()                  # the watched buttons left out at the open (a `loose` name's only)
        self.places = {}                # byte offset -> (watched bits there, [(bit, button mask), ...])
        self.ulist = None               # HidP_GetUsages's list
        self.ulen = wt.ULONG(0)
        self.reports = 0                # the buffer's room, in reports (the handle's queue)
        self.buf = None
        self.ov = _OVERLAPPED()
        self.n = wt.DWORD(0)
        self.pending = False
        self.mask = None                # the newest state; None: no state yet
        self.last = None                # the report the state was parsed from
        self.tables = {}                # byte offset -> the watched buttons each of its 256 values holds
        self.wall = 0                   # every watched button
        self.wlast = None               # the watched buttons of the newest report taken; None before any
        self.steps = []                 # the watched buttons at each change since the last buttons(), in order
        # Stage R2, only with recording on (`HidBackend.record_all()`):
        self.bcap_ranges = ()           # (report id, first usage, last usage) of each page-9 cap
        self.nvalue = 0                 # the caps' NumberInputValueCaps
        self.span = None                # (first byte, end, shift) of usages 1 to 128 in report id 1; None: no buttons
        self.span_words = None          # why there is no span (fixed words)
        self.slast = None               # the span's bytes in the newest button report taken
        self.found = []                 # every button's changes in the last buttons() call: (button, 1/0, pos, gap)
        self.call_reports = 0           # reports taken in the last buttons() call
        self.call_full = 0              # full batches in it
        self.axes = ()                  # (name, usage, link collection, first byte, end, logical min, max, bits)
        self.axis_range = (0, 0)        # the bytes from the first axis to the last
        self.axis_seen = None           # those bytes at the last changes()
        self.newest = None              # the newest button report taken


class HidBackend:
    """The MTQ and the AB6 read as USB HID devices, read only. Made by
    `default_backend()` only off the tests' fence; making one loads nothing: the DLLs are loaded at the
    first `find()`, on the reader's thread, through `loader` (None: `ctypes.WinDLL`, looked up then).
    `devices` lets a measurement look for a product id no device has. `watched` gives the watched buttons
    of each name in `devices` ({name: button numbers}; None: the module's `WATCHED`): the force feedback
    service (`ffb/scffb/sources.py`) looks for an AB9 with it (T1220). The dashboard gives neither.
    `loose` holds the names it is not strict with, sticks of any make: there a watched button the device
    does not have, has in another report than most of the others, or has no single place for is left out
    and the device opens with the rest (its lowest button when none is left), and `unwatched(key)` says
    which were left out. The dashboard gives no `loose`, so every device of its own is checked in full.

    - **Finding:** cfgmgr32's list of present HID interface paths; a path is a candidate only when its
      text, lower case, holds `vid_346e&pid_1101` (the MTQ) or `vid_346e&pid_1002` (the AB6), so no
      other device (the Razer keyboard's controller, the Xbox pad) is ever opened. A candidate is
      opened with access 0, shared for read and write, checked (attributes, a joystick collection,
      page-9 buttons, every watched button in one report id's caps, each with a single bit of its own
      in that report) and closed; then opened for reading (GENERIC_READ, the same sharing, overlapped)
      and checked again. The first that passes wins. A name held is never opened a second time.
    - **Reading:** one overlapped `ReadFile` per poll with room for the handle's whole queue: it
      completes at once with every report queued, or stays pending while none is. The newest report
      of the watched buttons' report id is the state (`HidP_GetUsages` only when its bytes changed);
      every report of that id is looked at in order, at the watched buttons' places, and each
      change is handed on in that order, so a press shorter than a poll is a rising edge and a quick
      knob turn's detents come in the order they were passed. What no read can see: a press and
      release wholly inside the reports a full queue dropped.
    - **Releasing:** every pending read cancelled first (both devices' before any wait), then waited
      for, all within RELEASE_WAIT_SECONDS; a record whose cancel does not complete stays whole in
      `_LEAKED` (at most MAX_LEAKED: while the records kept and the ones held reach it, `find()` opens
      nothing and counts an error).
    - **Never called:** `WriteFile`, `HidD_SetOutputReport`, `HidD_SetFeature`, `HidD_GetFeature`,
      `HidD_GetInputReport`, `HidD_SetNumInputBuffers`, `HidD_FlushQueue`, `DeviceIoControl`; no open
      asks for more than read access or shares less than read and write.
    - **The foreground look** (`foreground()`, stage H2): `GetForegroundWindow` and
      `GetWindowThreadProcessId` from user32, loaded at the first look through the same `loader`;
      no handle to any window or process is opened, nothing is sent. The id is handed to the thread
      and nowhere else.
    - **One thread:** used from the reader's thread only; no lock. A key is the path's text, never
      logged, in `status` or in an exception's words.

    - **The recording** (stage R2, only after `record_all()`, which the reader calls when it has a
      sink): at the open, the span of usages 1 to 128 in report id 1 (each usage's place found with
      `HidP_SetUsages` on a blank report: one run of 128 bits, usage n at the run's bit n-1, 16 bytes
      or, when the run starts inside a byte as the AB6's does, 17) and each axis's bytes
      (`HidP_GetValueCaps`, then `HidP_SetUsageValue` on a blank report); a device whose span is not
      that records no buttons and reads as before; an axis with no single place is left out. Then
      every button report's span is compared with the one before and the changes kept for
      `changes(key)`, and the watched steps `buttons()` gives are taken from them (the tables are not
      used for that device).

    The counters (`reads`, `reports`, `batches`, `full_batches`, `parses`, `pends`, `handles_opened`,
    `handles_closed`, `errors`, `refusals`, and stage R2's `span_batches`) are for a measurement and
    the tests, never `status`."""

    fenced = False

    def __init__(self, devices=DEVICES, loader=None, watched=None, loose=()):
        self.devices = tuple(devices)
        self._watched = watched         # {name: button numbers}, or None: WATCHED
        self._loose = frozenset(loose)  # the names whose watched buttons may be left out (T1220)
        self._ids = {name: (int(vid), int(pid)) for name, (vid, pid) in self.devices}
        self._loader = loader
        self._api = None
        self._user = None               # user32, loaded at the first foreground() (stage H2)
        self._held = {}                 # name -> _Device
        self._record = False            # stage R2: record_all() called
        self._rec_signed = False        # the recording's functions looked up and signed
        self.reads = self.reports = self.batches = self.full_batches = self.parses = self.pends = 0
        self.handles_opened = self.handles_closed = self.errors = 0
        self.span_batches = 0           # batches the recording's span finder took (stage R2)
        self.refusals = {}              # fixed words -> count (a candidate that failed a check)

    # -- the recording (stage R2) ------------------------------------------------

    def record_all(self):
        """Every button and the axes from the next open on (the reader calls it, with a sink, before
        its first find). Idempotent. True: this backend records."""
        self._record = True
        return True

    def recorded(self, key):
        """What a held device records: (fixed words, number of axes, why), or None (not held, recording
        off). The words are "all buttons" or "no buttons"; `why` None with all buttons, else the fixed
        words of why not (`_learn_span`'s, or LEARN_FAULT and the error's class name)."""
        dev = self._held_by_key(key)
        if dev is None or not self._record:
            return None
        if dev.span is not None:
            return "all buttons", len(dev.axes), None
        return "no buttons", len(dev.axes), (dev.span_words or "no button run was found")

    def unwatched(self, key):
        """The watched buttons a held device of a `loose` name was opened without, a sorted tuple; () when
        none was left out, for any other name and for a key not held."""
        dev = self._held_by_key(key)
        return () if dev is None else dev.left

    def changes(self, key):
        """With recording on, what the last `buttons(key)` call found: (found, moved, reports, full);
        None when the key is not held or recording is off.

        `found`: every button's change in report order, (button, 1 pressed or 0 released, pos, gap),
        or None for a device that records no buttons. `pos` >= 0 is the report's place back from the
        newest of the call's last batch (0: the newest); `pos` < 0 a read left pending at the last
        call, -(i + 1) for its report i (the reader anchors it at the last poll). `gap` 1: found at a
        full batch's first button report (the change may lie in the part the queue dropped).
        `moved`: the axes whose bytes in the newest button report differ from those at the last call.
        `reports`, `full`: the reports and the full batches the call took."""
        dev = self._held_by_key(key)
        if dev is None or not self._record:
            return None
        moved = ()
        axes = dev.axes
        if axes and dev.newest is not None:
            a0, a1 = dev.axis_range
            cur = dev.newest[a0:a1]
            old = dev.axis_seen
            if old is not None and cur != old:
                moved = tuple(a[0] for a in axes if cur[a[3] - a0:a[4] - a0] != old[a[3] - a0:a[4] - a0])
            dev.axis_seen = cur
        return (dev.found if dev.span is not None else None), moved, dev.call_reports, dev.call_full

    def axis_value(self, key, name):
        """An axis's value in the newest button report, 0 to 1 by the cap's logical range (three
        decimals), or None (not held, no such axis, no report yet, or the parse failed: counted)."""
        dev = self._held_by_key(key)
        if dev is None or dev.newest is None:
            return None
        for ax in dev.axes:
            if ax[0] == name:
                break
        else:
            return None
        _, usage, link, _lo, _hi, lmin, lmax, bits = ax
        v = wt.ULONG(0)
        st = self._api.hid.HidP_GetUsageValue(_HIDP_INPUT, 1, link, usage, ctypes.byref(v), dev.pp, dev.newest,
                                              dev.length)
        if st != _HIDP_STATUS_SUCCESS:
            self.errors += 1
            return None
        raw = int(v.value) & ((1 << bits) - 1)
        if lmin < 0 and raw >= 1 << (bits - 1):
            raw -= 1 << bits                          # a signed field
        return round(min(1.0, max(0.0, (raw - lmin) / float(lmax - lmin))), 3)

    def _learn(self, api, dev):
        """The recording's shape of a device opened for reading: its button span and its axes. Never
        refuses the device: what cannot be learned is left out (a fault counted)."""
        dev.span, dev.axes = None, ()
        try:
            if not self._rec_signed:
                _sign(api.hid, _RECORD_SIGNATURES["hid"])
                self._rec_signed = True
            dev.span_words = self._learn_span(api, dev)
            dev.axes = self._learn_axes(api, dev)
        except Exception as e:                        # noqa: BLE001 - the device reads as before, recording nothing
            self.errors += 1
            # The class name only (a fixed identifier): the reader counts it and says it once (T232 item 3).
            dev.span, dev.axes, dev.span_words = None, (), "%s (%s)" % (LEARN_FAULT, e.__class__.__name__[:40])
        if dev.axes:
            dev.axis_range = (min(a[3] for a in dev.axes), max(a[4] for a in dev.axes))

    def _learn_span(self, api, dev):
        """Sets `dev.span` = (first byte, end, shift) when usages 1 to 128 are all in report id 1 and
        lie in one run of 128 bits, usage n at the run's bit n-1 (each place found on a blank report):
        16 bytes when the run starts on a byte, 17 when it starts inside one, as the AB6's does (usage
        1 at bit 4 of byte 17 [seen 2026-12-03, read only], where the MTQ's is at bit 0). Else fixed
        words. (T220's DESIGN §4.4 point 1 asks for 16 bytes; the AB6 would then record no buttons.)"""
        if dev.rid != 1:
            return "the buttons are not in report id 1"
        have = set()
        for rid, lo, hi in dev.bcap_ranges:
            if rid == 1:
                have.update(range(max(lo, 1), min(hi, RECORD_BUTTONS) + 1))
        if len(have) != RECORD_BUTTONS:
            return "the buttons 1 to 128 are not all in report id 1"
        base = None                                   # the run's first bit, counted from the report's start
        for b in range(1, RECORD_BUTTONS + 1):
            place = self._place(api, dev, b)
            if base is None and place is not None:
                base = place[0] * 8 + place[1].bit_length() - 1
            if place is None or place != ((base + b - 1) // 8, 1 << ((base + b - 1) % 8)):
                return "the buttons are not one run of 128 bits in report id 1"
        dev.span = (base // 8, (base + RECORD_BUTTONS - 1) // 8 + 1, base % 8)
        return None

    def _place(self, api, dev, usage):
        """A button usage's (byte, bit) on a blank report of id 1, or None (no single bit of its own)."""
        length = dev.length
        blank = ctypes.create_string_buffer(length)
        blank[0] = 1
        before = blank.raw
        one = wt.ULONG(1)
        st = api.hid.HidP_SetUsages(_HIDP_INPUT, _BUTTON_PAGE, 0, (wt.USHORT * 1)(usage), ctypes.byref(one), dev.pp,
                                    blank, length)
        after = blank.raw
        diff = [i for i in range(length) if after[i] != before[i]]
        if st != _HIDP_STATUS_SUCCESS or len(diff) != 1 or diff[0] == 0:
            return None
        bit = after[diff[0]] ^ before[diff[0]]
        return None if bit & (bit - 1) else (diff[0], bit)

    def _learn_axes(self, api, dev):
        """Each axis of the button report with a place of its own: one usage of page 1 (X to Dial) in one cap,
        not a range, one field; its bytes found by setting its largest value on a blank report, in a
        row, away from the report id and the button span. The rest left out."""
        n = dev.nvalue
        if not 1 <= n <= MAX_VALUE_CAPS:
            return ()
        arr = (_HIDP_VALUE_CAPS * n)()
        got = wt.USHORT(n)
        if api.hid.HidP_GetValueCaps(_HIDP_INPUT, arr, ctypes.byref(got), dev.pp) != _HIDP_STATUS_SUCCESS:
            return ()
        caps = [c for c in arr[:min(int(got.value), n)] if c.UsagePage == 1]
        count = {}                                    # how many caps name each axis usage
        for c in caps:
            first, last = int(c.UsageMin), (int(c.UsageMax) if c.IsRange else int(c.UsageMin))
            for u in range(max(first, 0x30), min(last, 0x37) + 1):
                count[u] = count.get(u, 0) + 1
        lo_b, hi_b = dev.span[:2] if dev.span is not None else (0, 0)
        length = dev.length
        out = []
        for c in caps:
            usage, bits = int(c.UsageMin), int(c.BitSize)
            if (usage not in AXIS_NAMES or count.get(usage) != 1 or c.IsRange or int(c.ReportID) != dev.rid
                    or int(c.ReportCount) != 1 or not 1 <= bits <= 32):
                continue
            blank = ctypes.create_string_buffer(length)
            blank[0] = dev.rid
            before = blank.raw
            st = api.hid.HidP_SetUsageValue(_HIDP_INPUT, 1, int(c.LinkCollection), usage, (1 << bits) - 1, dev.pp,
                                            blank, length)
            after = blank.raw
            diff = [i for i in range(length) if after[i] != before[i]]
            if (st != _HIDP_STATUS_SUCCESS or not diff or diff[0] == 0 or diff[-1] - diff[0] + 1 != len(diff)
                    or (diff[0] < hi_b and diff[-1] >= lo_b)):
                continue
            lmin, lmax = int(c.LogicalMin), int(c.LogicalMax)
            if lmax < lmin and lmin >= 0 and bits < 32:
                lmax &= (1 << bits) - 1                   # an unsigned maximum the descriptor wrote short
            if lmax <= lmin:
                continue
            out.append((AXIS_NAMES[usage], usage, int(c.LinkCollection), diff[0], diff[-1] + 1, lmin, lmax, bits))
        return tuple(sorted(out, key=lambda a: a[3]))

    # -- loading -------------------------------------------------------------

    def _lib(self):
        if self._api is None:
            loader = self._loader if self._loader is not None else ctypes.WinDLL   # off Windows: AttributeError
            self._api = _Api(loader)
        return self._api

    # -- the foreground look (stage H2) -------------------------------------------

    def foreground(self):
        """The foreground window's process id, or None: no foreground window (a desktop switch, a
        locked screen) or no id for it. Two read-only calls; user32 is loaded at the first, through
        `loader` (None: `ctypes.WinDLL`, looked up then), with `use_last_error=True`. May raise (the
        load failing, off Windows): the thread counts it and the poll's edges carry None."""
        if self._user is None:
            loader = self._loader if self._loader is not None else ctypes.WinDLL   # off Windows: AttributeError
            user = loader("user32", use_last_error=True)
            _sign(user, _SIGNATURES["user32"])
            self._user = user
        hwnd = self._user.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wt.DWORD(0)
        if not self._user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
            return None                                 # thread id 0: the window is gone, no id
        return int(pid.value) or None

    # -- finding -------------------------------------------------------------

    def find(self, names):
        """{name: key or None} for the names given; a name held is answered with its key, opening nothing."""
        out = {}
        want = []
        for name in names:
            dev = self._held.get(name)
            out[name] = dev.key if dev is not None else None
            if dev is None and name in self._ids:
                want.append(name)
        if not want:
            return out
        api = self._lib()
        with _LEAK_LOCK:
            full = len(_LEAKED) + len(self._held) >= MAX_LEAKED
        if full:
            self.errors += 1
            return out
        paths = self._paths(api)
        for name in want:
            vid, pid = self._ids[name]
            tag = "vid_%04x&pid_%04x" % (vid, pid)
            for path in paths:
                if tag not in path.lower():
                    continue
                with _LEAK_LOCK:
                    full = len(_LEAKED) + len(self._held) >= MAX_LEAKED
                if full:
                    self.errors += 1
                    return out
                dev = self._open(api, name, path, vid, pid)
                if dev is not None:
                    self._held[name] = dev
                    out[name] = dev.key
                    break
        return out

    def _paths(self, api):
        """Every present HID interface path (text only; nothing is opened)."""
        guid = _GUID()
        api.hid.HidD_GetHidGuid(ctypes.byref(guid))
        for _ in range(LIST_TRIES):
            size = wt.ULONG(0)
            if api.cfg.CM_Get_Device_Interface_List_SizeW(ctypes.byref(size), ctypes.byref(guid), None,
                                                          _CM_PRESENT) != _CR_SUCCESS:
                raise OSError("the HID interface list's size could not be read")
            n = int(size.value)
            if n <= 0 or n > MAX_LIST_CHARS:
                raise OSError("the HID interface list's size is out of bounds")
            buf = ctypes.create_unicode_buffer(n)
            r = api.cfg.CM_Get_Device_Interface_ListW(ctypes.byref(guid), None, buf, n, _CM_PRESENT)
            if r == _CR_BUFFER_SMALL:
                continue                              # the list grew between the two calls
            if r != _CR_SUCCESS:
                raise OSError("the HID interface list could not be read")
            return [p for p in buf[:n].split("\0") if p]
        raise OSError("the HID interface list kept growing")

    def _create(self, api, path, access, flags):
        h = api.k32.CreateFileW(path, access, _FILE_SHARE_READ | _FILE_SHARE_WRITE, None, _OPEN_EXISTING,
                                flags, None)
        if h is None or h == 0 or h == _INVALID_HANDLE:
            return None
        self.handles_opened += 1
        return h

    def _close_handle(self, api, h):
        if h:
            api.k32.CloseHandle(h)
            self.handles_closed += 1

    def _open(self, api, name, path, vid, pid):
        """A held `_Device` for this path, or None (a check failed, or it would not open: the next
        candidate is tried). Anything unexpected closes what this path opened, then raises."""
        h = self._create(api, path, 0, 0)            # access 0: attributes and caps only
        if h is None:
            return None
        probe = _Device(name, path, h)
        try:
            self._describe(api, probe, name, vid, pid)
        except _Refused as e:
            self._refused(str(e))
            return None
        finally:
            self._free(api, probe)
            self._close_handle(api, h)
        h = self._create(api, path, _GENERIC_READ, _FILE_FLAG_OVERLAPPED)
        if h is None:
            return None
        dev = _Device(name, path, h)
        try:
            self._describe(api, dev, name, vid, pid)  # checked again on the handle that reads
            if self._record:
                self._learn(api, dev)                 # stage R2: the button span and the axes
            n = wt.ULONG(0)
            reports = int(n.value) if api.hid.HidD_GetNumInputBuffers(h, ctypes.byref(n)) else 0
            dev.reports = reports if 2 <= reports <= MAX_REPORTS else DEFAULT_REPORTS
            dev.buf = ctypes.create_string_buffer(dev.length * dev.reports)
            ev = api.k32.CreateEventW(None, True, False, None)       # manual reset
            if not ev:
                raise _Refused("no event could be made")
            self.handles_opened += 1
            dev.ev = ev
            dev.ov.hEvent = ev
        except _Refused as e:
            self._discard(api, dev)
            self._refused(str(e))
            return None
        except BaseException:
            self._discard(api, dev)
            raise
        return dev

    def _describe(self, api, dev, name, vid, pid):
        """Fills `dev` from its handle, or raises _Refused: the attributes, the preparsed data (kept in
        `dev.pp`, freed by the caller), a joystick collection, the watched buttons' one report id and
        each one's single bit in that report."""
        hid = api.hid
        want = (WATCHED if self._watched is None else self._watched)[name]
        attrs = _HIDD_ATTRIBUTES()
        attrs.Size = ctypes.sizeof(attrs)
        if not hid.HidD_GetAttributes(dev.h, ctypes.byref(attrs)):
            raise _Refused("the attributes could not be read")
        if (attrs.VendorID, attrs.ProductID) != (vid, pid):
            raise _Refused("the attributes name another device")
        if not hid.HidD_GetPreparsedData(dev.h, ctypes.byref(dev.pp)) or not dev.pp.value:
            dev.pp = ctypes.c_void_p()
            raise _Refused("no preparsed data")
        caps = _HIDP_CAPS()
        if hid.HidP_GetCaps(dev.pp, ctypes.byref(caps)) != _HIDP_STATUS_SUCCESS:
            raise _Refused("the caps could not be read")
        if caps.UsagePage != 1 or caps.Usage not in (4, 5):
            raise _Refused("not a joystick collection")
        length = int(caps.InputReportByteLength)
        if not 2 <= length <= MAX_REPORT_BYTES:
            raise _Refused("an input report of an odd length")
        count = int(caps.NumberInputButtonCaps)
        bcaps = []
        if count:
            arr = (_HIDP_BUTTON_CAPS * count)()
            got = wt.USHORT(count)
            if hid.HidP_GetButtonCaps(_HIDP_INPUT, arr, ctypes.byref(got), dev.pp) == _HIDP_STATUS_SUCCESS:
                bcaps = [c for c in arr[:min(int(got.value), count)] if c.UsagePage == _BUTTON_PAGE]
        if not bcaps:
            raise _Refused("no buttons")
        if self._record:                              # stage R2: what _learn reads
            dev.bcap_ranges = tuple((int(c.ReportID), int(c.UsageMin), int(c.UsageMax if c.IsRange else c.UsageMin))
                                    for c in bcaps)
            dev.nvalue = int(caps.NumberInputValueCaps)
        def reports_of(button):
            return {int(c.ReportID) for c in bcaps
                    if (c.UsageMin <= button <= c.UsageMax if c.IsRange else c.UsageMin == button)}
        loose, asked = name in self._loose, want
        if loose:                                     # what the device has of them, or its lowest button (T1220)
            have = {button: reports_of(button) for button in asked}
            if not any(have.values()):
                have = next(({b: reports_of(b)} for b in range(1, RECORD_BUTTONS + 1) if reports_of(b)), {})
            count = {rid: sum(rid in ids for ids in have.values()) for rid in set().union(*have.values())}
            rid = min(count, key=lambda r: (-count[r], r)) if count else None
            want = [button for button, ids in have.items() if rid in ids]
        else:
            ids = None
            for button in want:
                have = reports_of(button)
                ids = have if ids is None else ids & have
            if not ids or len(ids) != 1:
                raise _Refused("the watched buttons are not in one report")
            rid = ids.pop()
        places, kept = {}, []
        for button in want:
            blank = ctypes.create_string_buffer(length)
            blank[0] = rid
            before = blank.raw
            usage = (wt.USHORT * 1)(button)
            one = wt.ULONG(1)
            st = hid.HidP_SetUsages(_HIDP_INPUT, _BUTTON_PAGE, 0, usage, ctypes.byref(one), dev.pp, blank, length)
            after = blank.raw
            diff = [i for i in range(length) if after[i] != before[i]]
            off = diff[0] if st == _HIDP_STATUS_SUCCESS and len(diff) == 1 else 0
            bit = after[off] ^ before[off]
            watched, pairs = places.get(off, (0, []))
            if off == 0 or bit & (bit - 1) or watched & bit:
                if loose:
                    continue
                raise _Refused("a watched button has no single place in its report")
            places[off] = (watched | bit, pairs + [(bit, 1 << (button - 1))])
            kept.append(button)
        if loose:
            if not kept:
                raise _Refused("a watched button has no single place in its report")
            want, dev.left = kept, tuple(sorted(set(asked) - set(kept)))
        maxu = int(hid.HidP_MaxUsageListLength(_HIDP_INPUT, _BUTTON_PAGE, dev.pp))
        if not 1 <= maxu <= MAX_USAGES:
            raise _Refused("an odd usage list length")
        dev.length, dev.rid, dev.places = length, rid, places
        dev.tables = {off: [sum(button for bit, button in pairs if v & bit) for v in range(256)]
                      for off, (watched, pairs) in places.items()}
        dev.wall = _mask(want)
        dev.ulist = (wt.USHORT * maxu)()

    def _refused(self, words):
        self.refusals[words] = self.refusals.get(words, 0) + 1

    def _free(self, api, dev):
        if dev.pp.value:
            api.hid.HidD_FreePreparsedData(dev.pp)
            dev.pp = ctypes.c_void_p()

    def _discard(self, api, dev):
        """A device that never read: its preparsed data freed, its event and handle closed."""
        self._free(api, dev)
        if dev.ev:
            self._close_handle(api, dev.ev)
            dev.ev = None
        self._close_handle(api, dev.h)
        dev.h = None

    # -- reading -------------------------------------------------------------

    def _held_by_key(self, key):
        for dev in self._held.values():
            try:
                if dev.key == key:
                    return dev
            except Exception:                         # noqa: BLE001 - an odd key is no key of ours
                return None
        return None

    def buttons(self, key):
        """The newest state, or the watched buttons' changes in order with the state last (`_result`),
        NOT_YET, or None (the device is lost)."""
        dev = self._held_by_key(key)
        if dev is None:
            return None
        if self._record:                              # stage R2: this call's changes, for changes()
            dev.found, dev.call_reports, dev.call_full = [], 0, 0
        k32 = self._api.k32
        if dev.pending:
            if not k32.GetOverlappedResult(dev.h, ctypes.byref(dev.ov), ctypes.byref(dev.n), False):
                if ctypes.get_last_error() == _ERROR_IO_INCOMPLETE:
                    return self._result(dev)          # still nothing queued: the last state
                dev.pending = False
                return None
            dev.pending = False
            self._take(dev, int(dev.n.value), True)   # then a new read in this same call
        self.reads += 1
        if k32.ReadFile(dev.h, dev.buf, dev.length * dev.reports, None, ctypes.byref(dev.ov)):
            if not k32.GetOverlappedResult(dev.h, ctypes.byref(dev.ov), ctypes.byref(dev.n), False):
                return None
            self._take(dev, int(dev.n.value))
        elif ctypes.get_last_error() == _ERROR_IO_PENDING:
            dev.pending = True                        # the queue was empty: it completes at the next report
            self.pends += 1
        else:
            return None
        return self._result(dev)

    def _result(self, dev):
        """NOT_YET; the state; or, when the watched buttons changed more than once since the last
        call, a tuple: the masks at each change in the order the device reported them, the state
        last. The state's watched buttons are the newest report's, read at their places (the same
        report `HidP_GetUsages` parses, and the same bits whenever it succeeds); its other buttons
        are `HidP_GetUsages`'. The changes are forgotten after the call."""
        steps, dev.steps = dev.steps, []
        if dev.mask is None:
            return NOT_YET
        rest = dev.mask & ~dev.wall
        state = rest | dev.wlast
        if len(steps) < 2:
            return state
        return tuple(rest | w for w in steps[:-1]) + (state,)

    def _take(self, dev, nbytes, pending=False):
        """The reports of one completed read: the watched buttons' changes in order, and the newest
        state. Every report of the watched buttons' report id is looked at, in order, the first
        against the newest report of the batch before; when every watched byte holds one value
        down the batch (at rest, and while only an axis moves), one look does for all of them.
        With recording on and a button span (stage R2) the span finder (`_take_span`) does this
        instead, for every button; `pending`: the read was left pending at the last call."""
        size = dev.length
        k = min(nbytes // size, dev.reports) if size else 0
        if k <= 0:
            return
        self.batches += 1
        self.reports += k
        if k == dev.reports:
            self.full_batches += 1
        end = k * size
        raw = ctypes.string_at(dev.buf, end)
        rid = dev.rid
        ids = raw[0:end:size]
        if self._record:
            dev.call_reports += k
            dev.call_full += k == dev.reports
        prev, steps, tables = dev.wlast, dev.steps, dev.tables
        if dev.span is not None:                      # stage R2: one finder for every button
            prev = self._take_span(dev, raw, k, ids, pending)
        elif ids.count(rid) == k:                     # every report is a button report: a slice a place
            cols = [(tables[off], raw[off:end:size]) for off in tables]
            if all(col.count(col[0]) == k for _, col in cols):
                w = 0                                 # the watched bytes held still: one look
                for table, col in cols:
                    w |= table[col[0]]
                if prev is not None and w != prev:
                    steps.append(w)
                prev = w
            else:                                     # they moved: every report, in order
                for i in range(k):
                    w = 0
                    for table, col in cols:
                        w |= table[col[i]]
                    if prev is not None and w != prev:
                        steps.append(w)
                    prev = w
        else:                                         # other ids between (force feedback): skipped
            offs = list(tables.items())
            for i in range(k):
                base = i * size
                if raw[base] != rid:
                    continue
                w = 0
                for off, table in offs:
                    w |= table[raw[base + off]]
                if prev is not None and w != prev:
                    steps.append(w)
                prev = w
        dev.wlast = prev
        i = ids.rfind(rid)
        if i < 0:
            return                                    # no button report in the batch: the state stands
        rep = raw[i * size:(i + 1) * size]
        if self._record:
            dev.newest = rep                          # stage R2: the axes' report
        if rep == dev.last:
            return
        self.parses += 1
        dev.ulen.value = len(dev.ulist)
        st = self._api.hid.HidP_GetUsages(_HIDP_INPUT, _BUTTON_PAGE, 0, dev.ulist, ctypes.byref(dev.ulen),
                                          dev.pp, rep, size)
        if st != _HIDP_STATUS_SUCCESS:
            self.errors += 1                          # the last state stands; the next poll tries again
            return
        mask = 0
        for u in dev.ulist[:min(int(dev.ulen.value), len(dev.ulist))]:
            if u >= 1:
                mask |= 1 << (u - 1)
        dev.mask, dev.last = mask, rep

    def _take_span(self, dev, raw, k, ids, pending):
        """Stage R2's finder: every button report's span of usages 1 to 128 against the one before,
        in report order; each changed bit one entry of `dev.found` (lowest button first within a
        report), each change of the watched bits one of `dev.steps`. A batch of equal reports takes
        one comparison. Gives the watched bits of the newest button report (`dev.wlast`)."""
        size, rid = dev.length, dev.rid
        lo, hi, shift = dev.span
        full = k == dev.reports and not pending       # a read left pending lost nothing before its first report
        self.span_batches += 1
        if raw.count(raw[:size]) == k:                # k equal reports (at rest): only the first counts
            where = ((0, raw[lo:hi]),) if raw[0] == rid else ()
        elif ids.count(rid) == k:                     # every report a button report: one span each
            where = enumerate([raw[j:j + hi - lo] for j in range(lo, k * size, size)])
        else:                                         # other ids between (force feedback): skipped
            where = [(i, raw[i * size + lo:i * size + hi]) for i in range(k) if ids[i] == rid]
        prev, wprev, wall = dev.slast, dev.wlast, dev.wall
        found, steps = dev.found, dev.steps
        first = True                                  # the batch's first button report
        for i, span in where:
            if span != prev:
                now = int.from_bytes(span, "little") >> shift & _ALL_BUTTONS
                if prev is not None:
                    diff = (int.from_bytes(prev, "little") >> shift & _ALL_BUTTONS) ^ now
                    pos = -(i + 1) if pending else k - 1 - i
                    gap = 1 if full and first else 0
                    while diff:
                        low = diff & -diff
                        found.append((low.bit_length(), 1 if now & low else 0, pos, gap))
                        diff ^= low
                w = now & wall
                if wprev is not None and w != wprev:
                    steps.append(w)
                wprev, prev = w, span
            first = False
        dev.slast, dev.wlast = prev, wprev
        return wprev

    # -- releasing -----------------------------------------------------------

    def release(self, key):
        """Close what is held for this key; a key not held does nothing."""
        dev = self._held_by_key(key)
        if dev is None:
            return
        del self._held[dev.name]
        self._finish([dev])

    def close(self):
        """Release every key (both devices' reads cancelled before any wait). Idempotent."""
        devs = list(self._held.values())
        self._held.clear()
        if devs:
            self._finish(devs)

    def _finish(self, devs):
        api = self._api
        k32 = api.k32
        pending = [d for d in devs if d.pending]
        for d in pending:                             # every cancel first ...
            k32.CancelIoEx(d.h, ctypes.byref(d.ov))
        deadline = time.monotonic() + RELEASE_WAIT_SECONDS
        kept = []
        for d in pending:                             # ... then the waits, within one shared limit
            left = max(0, int((deadline - time.monotonic()) * 1000))
            if k32.WaitForSingleObject(d.ev, left) == _WAIT_OBJECT_0:
                k32.GetOverlappedResult(d.h, ctypes.byref(d.ov), ctypes.byref(d.n), False)
                d.pending = False
            else:
                kept.append(d)
        for d in devs:
            self._free(api, d)
            if d in kept:
                self._close_handle(api, d.h)          # closing the file cancels too; the event stays open
                d.h = None
                with _LEAK_LOCK:
                    _LEAKED.append(d)                 # its buffer, OVERLAPPED and event kept whole
                self.errors += 1
            else:
                self._discard(api, d)


class FencedBackend:
    """Under the tests' fence: no device is ever found, and nothing is loaded or called."""

    fenced = True

    def find(self, names):
        return {name: None for name in names}

    def buttons(self, key):
        return None

    def release(self, key):
        pass

    def close(self):
        pass

    def foreground(self):
        return None


def fenced():
    return bool(os.environ.get(FENCE_ENV))


def default_backend():
    """The backend a reader uses unless a test hands it one: the fenced one under the tests."""
    return FencedBackend() if fenced() else HidBackend()


def interval_percentile(counts, q):
    """The q-th percentile (0 to 1) of an `intervals` record, in whole ms; None when it is empty."""
    total = sum(counts)
    if not total:
        return None
    need = q * total
    run = 0
    for ms, n in enumerate(counts):
        run += n
        if run >= need:
            return ms
    return len(counts) - 1


class RigReader:
    """The reader's thread and its queue of rising edges. The service calls `start()` and `stop()`
    from its turn (the thread runs only while the game does, its joystick list is logged and the
    setting is on), `take()` once a turn, and `status()` for its `status`. `on_press` (no argument) is
    called from the thread after edges were queued: the service's wake-up, so a press is taken within
    a fraction of a second.

    `backend_factory` makes the backend on the thread at each start (`default_backend`: fenced under
    the tests). `clock` and `sleep` are for the tests.

    Stage R2, the session recorder: `sink(kind, mono_ns, fields)` gets every button's edges and the
    rest of T220's DESIGN.md §4.4 ("The sink, exactly"); `classify(pid)` turns a foreground look into
    one of `FG_WORDS`; `clock_ns` gives the sink's `mono_ns` (`time.monotonic_ns` with the real clock,
    else `clock()` in ns). With no sink the reader runs as it did before them."""

    def __init__(self, backend_factory=default_backend, on_press=None, hz=POLL_HZ,
                 lookup_seconds=LOOKUP_SECONDS, settle_seconds=SETTLE_SECONDS,
                 clock=time.monotonic, sleep=time.sleep, sink=None, classify=None, clock_ns=None, say=None):
        self._factory = backend_factory
        self._say = say                       # with a sink: a callable(fmt, *args) for a fault said once (the log)
        self._said = set()
        self._on_press = on_press
        self.period = 1.0 / float(hz)
        self.lookup_seconds = float(lookup_seconds)
        self.settle_seconds = float(settle_seconds)
        self._clock = clock
        self._sleep = sleep
        self._sink = sink
        self._classify = classify
        if clock_ns is None:
            clock_ns = time.monotonic_ns if clock is time.monotonic else (lambda: int(round(clock() * 1e9)))
        self._clock_ns = clock_ns
        self._seq = 0                         # the edges numbered so far (every reader thread's, in turn)
        self._rec_info = {}                   # with a sink: device -> (fixed words, axes, why), for status()
        self.record_errors = 0                # a sink or classify that raised (also counted in errors)
        self._lock = threading.Lock()
        self._presses = deque(maxlen=MAX_PRESSES)
        self._found = {name: False for name, _ in DEVICES}
        self._looked = False                  # the running thread has looked for the devices once
        self._thread = None
        self._stop = None                     # the running thread's own stop event
        self._gen = 0                         # the running thread's generation: an older one queues nothing
        self.fenced = None                    # the last backend's `fenced` (None before a start)
        self.polls = 0                        # buttons() calls (for a measurement; never in `status`)
        self.lookups = 0
        self.looks = 0                        # foreground looks (stage H2; for the tests and a measurement)
        self.errors = 0
        self.intervals = [0] * (INTERVAL_MS + 1)  # poll intervals, a count per whole ms (a measurement's)
        self.interval_max = 0.0               # the longest poll interval, s

    # -- the service's side ---------------------------------------------------

    def running(self):
        t = self._thread
        return t is not None and t.is_alive() and not self._stop.is_set()

    def start(self):
        """Start the thread, unless one runs. Never blocks."""
        if self.running():
            return False
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._presses.clear()
            self._found = {name: False for name, _ in DEVICES}
            self._looked = False
            self._rec_info = {}
            stop = threading.Event()
            self._stop = stop
        t = threading.Thread(target=self._run, args=(gen, stop), name="scdash-riginput", daemon=True)
        self._thread = t
        t.start()
        return True

    def stop(self):
        """Ask the thread to end (within one poll). Never blocks; edges not yet taken are dropped."""
        with self._lock:
            if self._stop is not None:
                self._stop.set()
            self._gen += 1                    # a poll in flight queues nothing more
            self._presses.clear()
            self._found = {name: False for name, _ in DEVICES}
            self._looked = False
            self._rec_info = {}

    def join(self, timeout=None):
        """Wait for the thread to end, at most `timeout`. True when no thread is alive."""
        t = self._thread
        if t is None:
            return True
        t.join(timeout)
        return not t.is_alive()

    def alive(self):
        t = self._thread
        return t is not None and t.is_alive()

    def take(self, with_seq=False):
        """The rising edges since the last call, oldest first: [(device, button, pid), ...], `pid` the
        foreground window's process id when the poll found the edge, or None (stage H2). With
        `with_seq` (stage R2) each is (device, button, pid, seq): with a sink, the `seq` of the edge's
        `btn` line (or of the edge a mute or the rate bound kept from the sink); without, the count of
        watched rising edges."""
        with self._lock:
            out = list(self._presses)
            self._presses.clear()
        if with_seq:
            return out
        return [e[:3] for e in out]

    def pending(self):
        return bool(self._presses)

    def status(self):
        """Whether the thread runs, whether it has looked for the devices yet, and which it has found
        (yes or no each). No button state, no key."""
        with self._lock:
            found, looked = dict(self._found), self._looked
            info = dict(self._rec_info)
        out = {"running": self.running(), "looked": looked, "found": found, "fenced": self.fenced}
        if self._sink is not None:            # stage R2: what each device found records, in fixed words
            rec = {name: ({"buttons": info[name][0], "axes": info[name][1], "why": info[name][2]}
                          if name in info else None) for name, _ in DEVICES}
            rec["errors"] = self.record_errors    # a sink, classify or recorded() that raised, a learning fault
            out["record"] = rec
        return out

    def say_once(self, key, fmt, *args):
        """A fault in the recording said once through `say` (at most 50 kinds); nothing without one."""
        if self._say is None or key in self._said or len(self._said) >= 50:
            return
        self._said.add(key)
        try:
            self._say(fmt, *args)
        except Exception:                     # noqa: BLE001 - a log that raises changes nothing here
            pass

    def interval_stats(self):
        """For a measurement only (never `status` or the log): the poll intervals counted, their 95th
        percentile in whole ms, and the longest in ms."""
        return {"count": sum(self.intervals), "p95_ms": interval_percentile(self.intervals, 0.95),
                "max_ms": round(self.interval_max * 1000, 1)}

    # -- the thread -----------------------------------------------------------

    def _run(self, gen, stop):
        try:
            backend = self._factory()
        except Exception:                     # noqa: BLE001 - no backend: nothing is read, nothing to close
            self.errors += 1
            return
        try:
            self._loop(gen, stop, backend)
        finally:
            try:
                backend.close()               # once, whatever ended the loop
            except Exception:                 # noqa: BLE001 - counted; the thread ends all the same
                self.errors += 1

    def _loop(self, gen, stop, backend):
        self.fenced = bool(getattr(backend, "fenced", False))
        rec = _Recording(self, gen, backend) if self._sink is not None else None   # stage R2
        names = [name for name, _ in DEVICES]
        keys = {name: None for name in names}
        prev = {name: None for name in names}
        settle = {name: None for name in names}       # None: no state yet since the (re)acquire
        watched = {name: _mask(WATCHED[name]) for name in names}
        next_lookup = self._clock()
        next_poll = next_lookup
        last = None
        while not stop.is_set():
            now = self._clock()
            if last is not None:
                gap = now - last
                self.intervals[min(max(int(gap * 1000), 0), INTERVAL_MS)] += 1
                if gap > self.interval_max:
                    self.interval_max = gap
            last = now
            if rec is not None:
                rec.begin(now)
            missing = [name for name in names if keys[name] is None]
            if missing and now >= next_lookup:
                next_lookup = now + self.lookup_seconds
                self.lookups += 1
                try:
                    got = backend.find(list(missing))
                except Exception:             # noqa: BLE001 - off Windows, or the lookup failing: nothing found
                    self.errors += 1
                    got = {}
                if not isinstance(got, dict):
                    got = {}
                for name in missing:          # a key only for a name asked for
                    key = got.get(name)
                    if key is not None:
                        keys[name], prev[name], settle[name] = key, None, None
                        if rec is not None:
                            rec.found(name, key)
                self._set_found(gen, keys, looked=True)
            edges = []
            for name in names:
                key = keys[name]
                if key is None:
                    continue
                try:
                    got = backend.buttons(key)
                except Exception:             # noqa: BLE001 - a failed read: the device is dropped
                    self.errors += 1
                    got = None
                self.polls += 1
                if rec is not None:
                    rec.polled(name, key, now)
                if got is NOT_YET:
                    continue                  # held and healthy, no state yet: not a baseline, not a failure
                seq = got if isinstance(got, tuple) else (got,)
                if not seq or not all(isinstance(m, int) for m in seq):
                    keys[name] = prev[name] = settle[name] = None
                    try:
                        backend.release(key)
                    except Exception:         # noqa: BLE001 - counted; looked up again all the same
                        self.errors += 1
                    self._set_found(gen, keys)
                    if rec is not None:
                        rec.lost(name)
                    continue
                if settle[name] is None:      # the first state: the settle window starts now
                    settle[name] = now + self.settle_seconds
                    prev[name] = seq[-1]
                    continue
                if now < settle[name]:
                    prev[name] = seq[-1]      # the baseline: a button held now was never pressed
                    continue
                if rec is not None:           # stage R2: every button's edges, the watched ones among them
                    rec.device(name, key, seq, prev[name], now)
                    prev[name] = seq[-1]
                    continue
                for state in seq:             # in the order the device reported them, the state last
                    rose = state & ~prev[name] & watched[name]
                    prev[name] = state
                    if rose:
                        edges.extend((name, b) for b in WATCHED[name] if rose >> (b - 1) & 1)
            if rec is not None:
                rec.end(now)                  # the look, the sink's lines and the watched edges for take()
            elif edges:
                pid = self._look(backend)     # once for this poll's edges, never at a poll without one
                out = []
                for name, b in edges:
                    self._seq += 1
                    out.append((name, b, pid, self._seq))
                self._queue(gen, out)
            next_poll += self.period
            wait = next_poll - self._clock()
            if wait < -self.period:           # fell behind (a suspended PC): no burst to catch up
                next_poll = self._clock()
                wait = 0.0
            if wait > 0:
                self._sleep(wait)

    def _look(self, backend):
        """The foreground window's process id for this poll's edges (stage H2), or None: a
        backend without the look, no foreground window, or a look that raised (counted in errors).
        Anything but a positive int is None."""
        look = getattr(backend, "foreground", None)
        if look is None:
            return None
        self.looks += 1
        try:
            pid = look()
        except Exception:                     # noqa: BLE001 - the edges go on, outside the game
            self.errors += 1
            return None
        return pid if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0 else None

    def _set_found(self, gen, keys, looked=False):
        with self._lock:
            if gen == self._gen:
                self._found = {name: keys[name] is not None for name in keys}
                self._looked = self._looked or looked

    def _queue(self, gen, edges):
        with self._lock:
            if gen != self._gen:
                return
            self._presses.extend(edges)
        if self._on_press is not None:
            try:
                self._on_press()
            except Exception:                 # noqa: BLE001 - the service's wake-up never stops the thread
                self.errors += 1


class _Recording:
    """Stage R2 (T220's DESIGN.md §4.4): one run of the reader's thread with a sink. Made on the thread
    at the run's start and used from it only: the `found`, `lost` and `held` lines, every button's
    edges with their stamps, the axis spans, `rigstat`, the mute and the rate bound, the foreground
    word, the numbering, and the watched rising edges for `take()`, taken from the same edges.

    Each poll: `begin`, then for each device `polled` (every read: the backend's `changes()` and the
    read figures) and, after its settle window, `device` (its edges, kept for the poll), then `end`
    (one look for the poll's edges and axis starts, the numbers, the lines, `take()`'s edges). A sink
    or `classify` that raises is counted in the reader's `errors` and `record_errors`; a fault in a
    device's edges falls back to today's rule for its watched edges, so `take()` loses nothing."""

    def __init__(self, reader, gen, backend):
        self.r, self.gen, self.be = reader, gen, backend
        self.sink, self.classify, self.clock_ns = reader._sink, reader._classify, reader._clock_ns
        self.changes = getattr(backend, "changes", None)
        self.axis_value = getattr(backend, "axis_value", None)
        self.recorded = getattr(backend, "recorded", None)
        on = getattr(backend, "record_all", None)
        if on is not None:
            try:
                on()
            except Exception:                 # noqa: BLE001 - counted; its devices then record no buttons
                self.fault()
        self.wmask = {name: _mask(WATCHED[name]) for name, _ in DEVICES}
        self.ns = 0                           # this poll's monotonic_ns
        self.now = 0.0                        # and its reader clock
        self.ch = {}                          # device -> this poll's changes(), or None
        self.last_ns = {}                     # device -> its last read's ns
        self.prev_ns = {}                     # device -> the read before that (a pending read's anchor)
        self.held_due = {}                    # device -> its `held` line still to come
        self.spans = {}                       # device -> {axis: the time of its last change}
        self.stat = {}                        # device -> its `rigstat` window
        self.rate = {}                        # device -> [window start, edges handed on, edges dropped]
        self.recent = {}                      # (device, button) -> the times of its edges in MUTE_WINDOW
        self.muted = {}                       # (device, button) -> [the time of its last edge, edges not written]
        self.edges = []                       # this poll's: (device, button, v, ns, est or None, gap, watched rising)
        self.starts = []                      # this poll's axis spans begun: (device, axis)

    def fault(self):
        self.r.errors += 1
        self.r.record_errors += 1

    def emit(self, kind, ns, fields):
        try:
            self.sink(kind, ns, fields)
        except Exception:                     # noqa: BLE001 - counted; the thread goes on
            self.fault()

    def word(self, pid):
        """The foreground as one of FG_WORDS (`classify`'s, else "unknown"); the id goes no further."""
        if self.classify is None:
            return "unknown"
        try:
            w = self.classify(pid)
        except Exception:                     # noqa: BLE001 - counted
            self.fault()
            return "unknown"
        return w if isinstance(w, str) and w in FG_WORDS else "unknown"

    def _window(self):
        return {"start": self.now, "polls": 0, "full": 0, "reports": 0, "maxgap": 0.0, "iv": []}

    # -- the poll ----------------------------------------------------------------

    def begin(self, now):
        self.now, self.ns = now, self.clock_ns()

    def found(self, name, key):
        self.emit("found", self.ns, {"d": DEVICE_WORDS[name]})
        self.held_due[name] = True
        self.spans[name] = {}
        self.last_ns.pop(name, None)
        self.prev_ns.pop(name, None)
        self.stat[name] = self._window()
        info = None
        if self.recorded is not None:
            try:
                info = self.recorded(key)
            except Exception:                 # noqa: BLE001 - counted
                self.fault()
        if isinstance(info, tuple) and len(info) == 2:
            info = info + (None,)                 # a backend of the older form: no why
        if not (isinstance(info, tuple) and len(info) == 3):
            info = ("all buttons", 0, None) if self.changes is None else ("no buttons", 0, "not told")
        why = info[2]
        if isinstance(why, str) and why.startswith(LEARN_FAULT):
            self.fault()                          # a code fault, not a layout: counted and said once
            self.r.say_once(("learn", name, why), "rig reader: %s records no buttons: %s", DEVICE_WORDS[name], why)
        with self.r._lock:
            if self.gen == self.r._gen:
                self.r._rec_info[name] = info

    def lost(self, name):
        self.emit("lost", self.ns, {"d": DEVICE_WORDS[name]})
        self.spans[name] = {}
        self.stat.pop(name, None)
        self.held_due.pop(name, None)
        self.ch[name] = None
        with self.r._lock:
            if self.gen == self.r._gen:
                self.r._rec_info.pop(name, None)

    def polled(self, name, key, now):
        """Every read of a device: its changes and the read figures, a `rigstat` line when due."""
        ch = None
        if self.changes is not None:
            try:
                ch = self.changes(key)
            except Exception:                 # noqa: BLE001 - counted; this poll's edges from the masks
                self.fault()
        self.ch[name] = ch = ch if isinstance(ch, tuple) and len(ch) == 4 else None
        last = self.last_ns.get(name)
        self.prev_ns[name], self.last_ns[name] = last, self.ns
        st = self.stat.get(name)
        if st is None:
            return
        try:
            st["polls"] += 1
            iv = None
            if last is not None:
                iv = (self.ns - last) / 1e6
                st["iv"].append(iv)
            if ch is not None:
                st["reports"] += int(ch[2])
                st["full"] += int(ch[3])
                if ch[3] and iv is not None:
                    st["maxgap"] = max(st["maxgap"], iv - int(ch[2]) * REPORT_NS.get(name, 1_000_000) / 1e6)
            if now - st["start"] >= RIGSTAT_SECONDS:
                ivs = sorted(st["iv"])
                p95 = ivs[max(0, -(-95 * len(ivs) // 100) - 1)] if ivs else 0.0
                self.emit("rigstat", self.ns, {"d": DEVICE_WORDS[name], "polls": st["polls"], "full": st["full"],
                                               "reports": st["reports"], "maxgap": int(round(st["maxgap"])),
                                               "p95": int(round(p95))})
                self.stat[name] = self._window()
        except Exception:                     # noqa: BLE001 - a stand-in's odd figures: counted
            self.fault()
            self.stat[name] = self._window()

    def device(self, name, key, seq, base, now):
        """A device's read after its settle window: the `held` line when due, its edges kept for the
        poll, its axis spans. `seq` the masks `buttons()` gave, `base` the state before them."""
        try:
            self._device(name, key, seq, base, now)
        except Exception:                     # noqa: BLE001 - counted; the watched edges by today's rule
            self.fault()
            self.edges.extend(self._watched(name, seq, base))

    def _watched(self, name, seq, base):
        """Today's rule: the watched rising edges over the masks, with no `btn` line (est None)."""
        out, p, wmask = [], base, self.wmask[name]
        for state in seq:
            rose = state & ~p & wmask
            p = state
            if rose:
                out.extend((name, b, 1, self.ns, None, 0, True) for b in WATCHED[name] if rose >> (b - 1) & 1)
        return out

    def _device(self, name, key, seq, base, now):
        word = DEVICE_WORDS[name]
        ch, wmask, out = self.ch.get(name), self.wmask[name], []
        # the settle window's end: the buttons down, no edge for them (none from a device that records none)
        if self.held_due.pop(name, False) and not (ch is not None and ch[0] is None):
            self.emit("held", self.ns, {"d": word, "b": [b for b in range(1, base.bit_length() + 1)
                                                          if base >> (b - 1) & 1]})
        if ch is not None and ch[0] is not None:          # the backend's span finder: est 1
            period, prev_ns = REPORT_NS.get(name, 1_000_000), self.prev_ns.get(name)
            anchor = prev_ns if prev_ns is not None else self.ns
            for b, v, pos, gap in ch[0]:
                t = self.ns - pos * period if pos >= 0 else min(self.ns, anchor - pos * period)
                out.append((name, b, v, t, 1, gap, v == 1 and bool(wmask >> (b - 1) & 1)))
        elif ch is not None:                              # a device that records no buttons
            out = self._watched(name, seq, base)
        else:                                             # a backend without changes(): its masks, est 0
            p = base
            for state in seq:
                diff = state ^ p
                while diff:
                    low = diff & -diff
                    v = 1 if state & low else 0
                    out.append((name, low.bit_length(), v, self.ns, 0, 0, v == 1 and (wmask & low) != 0))
                    diff ^= low
                p = state
        moved = ch[1] if ch is not None else ()
        spans = self.spans.setdefault(name, {})
        for a in moved:
            if a not in spans:
                self.starts.append((name, a))
            spans[a] = now
        for a in [a for a, t in spans.items() if now - t >= AXIS_QUIET_SECONDS]:
            del spans[a]
            pos = None
            if self.axis_value is not None:
                try:
                    pos = self.axis_value(key, a)
                except Exception:             # noqa: BLE001 - counted
                    self.fault()
            ok = isinstance(pos, (int, float)) and not isinstance(pos, bool) and 0.0 <= pos <= 1.0
            # A value that could not be read is null, a reading that is not there: the writer's one form
            # for it (recorder._rig_value), so the line keeps its other fields and counts no fault.
            self.emit("axis", self.ns, {"d": word, "a": a, "s": 0, "pos": round(float(pos), 3) if ok else None})
        self.edges.extend(out)

    def end(self, now):
        """The poll's edges and axis starts: one look, the numbers, the watched rising edges to
        `take()`, then the lines (each edge through the mute and the rate bound); unmutes and rate
        drops when due."""
        edges, starts = self.edges, self.starts
        self.edges, self.starts = [], []
        r = self.r
        if self.gen != r._gen:                # a stopped run: nothing more
            return
        if edges or starts:
            pid = r._look(self.be)            # once for the poll, never at a poll without an edge or a start
            numbered, take = [], []
            for e in edges:
                r._seq += 1
                numbered.append((e, r._seq))
                if e[6]:
                    take.append((e[0], e[1], pid, r._seq))
            try:                              # the lines first, so a `btn` line is out before its take() edge
                fg = self.word(pid)
                for (name, b, v, t, est, gap, _w), s in numbered:
                    if est is not None and self.admit(name, b, now):
                        self.emit("btn", t, {"d": DEVICE_WORDS[name], "b": b, "v": v, "seq": s, "fg": fg,
                                             "est": est, "gap": gap})
                for name, a in starts:
                    self.emit("axis", self.ns, {"d": DEVICE_WORDS[name], "a": a, "s": 1, "fg": fg})
            except Exception:                 # noqa: BLE001 - counted; take() still gets its edges
                self.fault()
            if take:
                r._queue(self.gen, take)
        if self.muted:
            for k in [k for k, m in self.muted.items() if now - m[0] >= MUTE_QUIET]:
                n = self.muted.pop(k)[1]
                self.emit("mute", self.ns, {"d": DEVICE_WORDS[k[0]], "b": k[1], "s": 0, "n": n})
        for name, rt in self.rate.items():
            if rt[2] and now - rt[0] >= 1.0:
                self.emit("drop", self.ns, {"d": DEVICE_WORDS[name], "n": rt[2], "why": "rate"})
                rt[0], rt[1], rt[2] = None, 0, 0

    def admit(self, name, b, now):
        """Whether an edge reaches the sink: not while its button is muted (a button past MUTE_EDGES
        in MUTE_WINDOW, until MUTE_QUIET passes with no edge of it), and at most RECORD_BTN_RATE a
        second a device (the rest counted for a `drop` line)."""
        k = (name, b)
        m = self.muted.get(k)
        if m is not None:
            m[0] = now
            m[1] += 1
            return False
        q = self.recent.get(k)
        if q is None:
            q = self.recent[k] = deque()
        q.append(now)
        while now - q[0] > MUTE_WINDOW:
            q.popleft()
        if len(q) > MUTE_EDGES:
            del self.recent[k]
            self.muted[k] = [now, 1]
            self.emit("mute", self.ns, {"d": DEVICE_WORDS[name], "b": b, "s": 1})
            return False
        rt = self.rate.get(name)
        if rt is None:
            rt = self.rate[name] = [None, 0, 0]
        if rt[0] is None or now - rt[0] >= 1.0:
            if rt[2]:
                self.emit("drop", self.ns, {"d": DEVICE_WORDS[name], "n": rt[2], "why": "rate"})
            rt[0], rt[1], rt[2] = now, 0, 0
        if rt[1] >= RECORD_BTN_RATE:
            rt[2] += 1
            return False
        rt[1] += 1
        return True
