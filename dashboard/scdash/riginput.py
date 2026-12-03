"""Stage M2: the rig's own buttons, read only (design/modes/MODES.md §1, §2; dashboard/CLAUDE.md,
"The rig's inputs"). The operator rule that turns them into a mode is `scdash/operatormode.py`.

**Not to be switched on yet** (the user, 2026-12-02, about 2 PM): `rig_input.enabled` stays false
until a cheaper reader is designed, built and measured. The first backend, winmm's, cost about 2 to
4.5 % of one core while its thread ran [seen 2026-12-02, T171] and is gone (its code is in the
history, `5f0e1d5`). `HidBackend` (stage H1, design/modes/HID.md) reads the MTQ and the AB6 as USB HID
devices instead. The hands-on check is done (2026-12-02); switching it on in the live config waits
for stages H1 and H2 on `main` (the user's word, 2026-12-02, 6:58 PM, read by the lead).

**The backend** is the only part that touches a device. Its interface (HID.md §3.1, review T175's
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
- `foreground()` (stage H2, HID.md §6): the foreground window's process id, or None (no foreground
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
- **The poll** is POLL_HZ, 20 a second (HID.md D2): the thread's own wake-ups were most of the cost
  [seen 2026-12-02, T174 probes F and G], and the HID backend looks at every report queued since the
  last poll, so a press shorter than a poll is still seen (HID.md §3.3 step 6: one about 18 ms or
  shorter can fall in the gap between the device's queue of 32 reports and the next poll). The thread
  sleeps with `time.sleep` (a high-resolution wait on Windows since Python 3.11; cheaper per wake-up
  than `Event.wait` [seen, probe F]). It runs only while the service says so (the game running, the
  game's joystick list logged, `rig_input.enabled`); a device missing, or dropped, is looked up again
  every LOOKUP_SECONDS, never more often. It ends within one poll of `stop()`.
- **Nothing kept but the edges:** each rising edge waits in a short queue (MAX_PRESSES) for the
  service's next turn (`take`); `status()` says only whether the thread runs and which devices are
  found. No button state and no key reaches a file, a log or `status`. The poll intervals
  (`intervals`, `interval_max`, `interval_stats()`) are kept for a measurement only.
- **Each edge carries the foreground window's process id** (stage H2, design/modes/HID.md §6, the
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


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]


_P = ctypes.POINTER
_USAGE_ARGS = [ctypes.c_int, wt.USHORT, wt.USHORT, _P(wt.USHORT), _P(wt.ULONG), ctypes.c_void_p,
               ctypes.c_char_p, wt.ULONG]
# Every function the backend calls, with its (restype, argtypes), set once at the load: handles and
# pointers pointer-wide (HANDLE and c_void_p). Nothing else is ever looked up in these DLLs: no
# function that writes to a device or asks it for anything (HID.md §3.3), and in user32 nothing that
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
    # Stage H2 (HID.md §6, rule 3): the foreground window's process id, read only. Loaded on its own,
    # at the first `foreground()` (a poll that found an edge), through the same `loader` seam; an
    # HWND is pointer-wide (c_void_p), the id comes back through a DWORD given by reference.
    "user32": {
        "GetForegroundWindow": (ctypes.c_void_p, []),
        "GetWindowThreadProcessId": (wt.DWORD, [ctypes.c_void_p, _P(wt.DWORD)]),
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


class HidBackend:
    """The MTQ and the AB6 read as USB HID devices, read only (design/modes/HID.md §3.3). Made by
    `default_backend()` only off the tests' fence; making one loads nothing: the DLLs are loaded at the
    first `find()`, on the reader's thread, through `loader` (None: `ctypes.WinDLL`, looked up then).
    `devices` lets a measurement look for a product id no device has.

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
      release wholly inside the reports a full queue dropped (HID.md §3.3 step 7).
    - **Releasing:** every pending read cancelled first (both devices' before any wait), then waited
      for, all within RELEASE_WAIT_SECONDS; a record whose cancel does not complete stays whole in
      `_LEAKED` (at most MAX_LEAKED: while the records kept and the ones held reach it, `find()` opens
      nothing and counts an error).
    - **Never called:** `WriteFile`, `HidD_SetOutputReport`, `HidD_SetFeature`, `HidD_GetFeature`,
      `HidD_GetInputReport`, `HidD_SetNumInputBuffers`, `HidD_FlushQueue`, `DeviceIoControl`; no open
      asks for more than read access or shares less than read and write.
    - **The foreground look** (`foreground()`, stage H2, HID.md §6): `GetForegroundWindow` and
      `GetWindowThreadProcessId` from user32, loaded at the first look through the same `loader`;
      no handle to any window or process is opened, nothing is sent. The id is handed to the thread
      and nowhere else.
    - **One thread:** used from the reader's thread only; no lock. A key is the path's text, never
      logged, in `status` or in an exception's words.

    The counters (`reads`, `reports`, `batches`, `full_batches`, `parses`, `pends`, `handles_opened`,
    `handles_closed`, `errors`, `refusals`) are for a measurement and the tests, never `status`."""

    fenced = False

    def __init__(self, devices=DEVICES, loader=None):
        self.devices = tuple(devices)
        self._ids = {name: (int(vid), int(pid)) for name, (vid, pid) in self.devices}
        self._loader = loader
        self._api = None
        self._user = None               # user32, loaded at the first foreground() (stage H2)
        self._held = {}                 # name -> _Device
        self.reads = self.reports = self.batches = self.full_batches = self.parses = self.pends = 0
        self.handles_opened = self.handles_closed = self.errors = 0
        self.refusals = {}              # fixed words -> count (a candidate that failed a check)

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
        ids = None
        for button in WATCHED[name]:
            have = {int(c.ReportID) for c in bcaps
                    if (c.UsageMin <= button <= c.UsageMax if c.IsRange else c.UsageMin == button)}
            ids = have if ids is None else ids & have
        if not ids or len(ids) != 1:
            raise _Refused("the watched buttons are not in one report")
        rid = ids.pop()
        places = {}
        for button in WATCHED[name]:
            blank = ctypes.create_string_buffer(length)
            blank[0] = rid
            before = blank.raw
            usage = (wt.USHORT * 1)(button)
            one = wt.ULONG(1)
            st = hid.HidP_SetUsages(_HIDP_INPUT, _BUTTON_PAGE, 0, usage, ctypes.byref(one), dev.pp, blank, length)
            after = blank.raw
            diff = [i for i in range(length) if after[i] != before[i]]
            if st != _HIDP_STATUS_SUCCESS or len(diff) != 1 or diff[0] == 0:
                raise _Refused("a watched button has no single place in its report")
            off = diff[0]
            bit = after[off] ^ before[off]
            if bit & (bit - 1):
                raise _Refused("a watched button has no single place in its report")
            watched, pairs = places.get(off, (0, []))
            if watched & bit:
                raise _Refused("a watched button has no single place in its report")
            places[off] = (watched | bit, pairs + [(bit, 1 << (button - 1))])
        maxu = int(hid.HidP_MaxUsageListLength(_HIDP_INPUT, _BUTTON_PAGE, dev.pp))
        if not 1 <= maxu <= MAX_USAGES:
            raise _Refused("an odd usage list length")
        dev.length, dev.rid, dev.places = length, rid, places
        dev.tables = {off: [sum(button for bit, button in pairs if v & bit) for v in range(256)]
                      for off, (watched, pairs) in places.items()}
        dev.wall = _mask(WATCHED[name])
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
        k32 = self._api.k32
        if dev.pending:
            if not k32.GetOverlappedResult(dev.h, ctypes.byref(dev.ov), ctypes.byref(dev.n), False):
                if ctypes.get_last_error() == _ERROR_IO_INCOMPLETE:
                    return self._result(dev)          # still nothing queued: the last state
                dev.pending = False
                return None
            dev.pending = False
            self._take(dev, int(dev.n.value))         # then a new read in this same call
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

    def _take(self, dev, nbytes):
        """The reports of one completed read: the watched buttons' changes in order, and the newest
        state. Every report of the watched buttons' report id is looked at, in order, the first
        against the newest report of the batch before; when every watched byte holds one value
        down the batch (at rest, and while only an axis moves), one look does for all of them."""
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
        prev, steps, tables = dev.wlast, dev.steps, dev.tables
        if ids.count(rid) == k:                       # every report is a button report: a slice a place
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
    the tests). `clock` and `sleep` are for the tests."""

    def __init__(self, backend_factory=default_backend, on_press=None, hz=POLL_HZ,
                 lookup_seconds=LOOKUP_SECONDS, settle_seconds=SETTLE_SECONDS,
                 clock=time.monotonic, sleep=time.sleep):
        self._factory = backend_factory
        self._on_press = on_press
        self.period = 1.0 / float(hz)
        self.lookup_seconds = float(lookup_seconds)
        self.settle_seconds = float(settle_seconds)
        self._clock = clock
        self._sleep = sleep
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

    def take(self):
        """The rising edges since the last call, oldest first: [(device, button, pid), ...], `pid` the
        foreground window's process id when the poll found the edge, or None (stage H2)."""
        with self._lock:
            out = list(self._presses)
            self._presses.clear()
        return out

    def pending(self):
        return bool(self._presses)

    def status(self):
        """Whether the thread runs, whether it has looked for the devices yet, and which it has found
        (yes or no each). No button state, no key."""
        with self._lock:
            found, looked = dict(self._found), self._looked
        return {"running": self.running(), "looked": looked, "found": found, "fenced": self.fenced}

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
                    continue
                if settle[name] is None:      # the first state: the settle window starts now
                    settle[name] = now + self.settle_seconds
                    prev[name] = seq[-1]
                    continue
                if now < settle[name]:
                    prev[name] = seq[-1]      # the baseline: a button held now was never pressed
                    continue
                for state in seq:             # in the order the device reported them, the state last
                    rose = state & ~prev[name] & watched[name]
                    prev[name] = state
                    if rose:
                        edges.extend((name, b) for b in WATCHED[name] if rose >> (b - 1) & 1)
            if edges:
                pid = self._look(backend)     # once for this poll's edges, never at a poll without one
                self._queue(gen, [(name, b, pid) for name, b in edges])
            next_poll += self.period
            wait = next_poll - self._clock()
            if wait < -self.period:           # fell behind (a suspended PC): no burst to catch up
                next_poll = self._clock()
                wait = 0.0
            if wait > 0:
                self._sleep(wait)

    def _look(self, backend):
        """The foreground window's process id for this poll's edges (stage H2, HID.md §6), or None: a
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
