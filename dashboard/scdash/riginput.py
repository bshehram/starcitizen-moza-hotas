"""Stage M2: the rig's own buttons, read only (design/modes/MODES.md §1, §2; dashboard/CLAUDE.md,
"The rig's inputs"). The operator rule that turns them into a mode is `scdash/operatormode.py`.

**Not to be switched on yet** (the user, 2026-12-02, about 2 PM): `rig_input.enabled` stays false
until a cheaper backend is designed, built and measured. The one backend so far, `WinmmBackend`,
costs about 2 to 4.5 % of one core while its thread runs, Windows' joystick layer's own cost and not
the poll rate's [seen 2026-12-02, T171: `WinmmBackend` below]; an HID backend is the planned
replacement.

**The backend** is the only part that touches a device. Today's interface is three members, enough
for winmm's, the fenced one and the tests' stand-ins:

- `find()` -> `{"mtq": int id or None, "ab6": int id or None}`: the devices by their USB ids alone
  (`DEVICES`). The thread takes only an `int` id. It may raise: the thread counts it as nothing found.
- `buttons(id)` -> a mask of buttons 1 to 32 (bit n-1 is button n), or None when the read failed
  (the device is then looked up again). It may raise, counted the same as None.
- `fenced`: True only for the tests' `FencedBackend`.

The thread makes its backend at each start, on itself (`backend_factory`), so nothing is loaded
before the game runs. **Four gaps an HID backend needs closed** (review T175 finding 1; the HID
design, T174, takes them): (a) no close member: the thread ends, and drops a device whose read
failed, without telling the backend, so open handles would leak; (b) while either device is missing,
`find()` is called every LOOKUP_SECONDS for both and the id of a device already held is ignored, so a
`find()` that opens handles would open the held one again each time; (c) only `int` ids are taken, so
a device path would never be acquired; (d) there is no "no state yet" result, and the settle window is
a fixed SETTLE_SECONDS: a backend whose device reports only on change, with no report read yet, would
have to give 0, and the resting knob would become a press at its first change after the window
[verify: whether the MTQ and the AB6 report continuously].

`WinmmBackend` uses Windows' joystick functions in winmm.dll, through ctypes: `joyGetNumDevs`,
`joyGetDevCapsW` (each device's `wMid` and `wPid`, its USB vendor and product ids) and `joyGetPosEx`
with JOY_RETURNBUTTONS only. They read a device's state shared with every other program: no exclusive
access, nothing sent to a device, no force feedback, no `joyConfigChanged` (it broadcasts a message
to every top-level window), no setting of Windows, MOZA Cockpit or the game touched.

- **Found by ids only**, never by name or order (root CLAUDE.md §1: the AB6 is VID 346E PID 1002, the
  MTQ VID 346E PID 1101). [seen 2026-12-02, T171's probe: winmm gives wMid 0x346E and wPid 0x1101 for
  the MTQ, 0x1002 for the AB6, each with 32 buttons (the MTQ has 65; winmm reports the first 32);
  bit n-1 of dwButtons is button n: at rest the MTQ held 17, 22, 26, 28 and 30, the knob on detent 1,
  the rocker's center and the three toggles down, as root CLAUDE.md §3.3 names them.]
- **Rising edges only,** of the MTQ's knob detents 17 to 21 and the AB6's 4 and 24 (`WATCHED`).
- **A baseline at every (re)acquire.** A device found (at the start, or again after it was missing or
  a read failed) is read for SETTLE_SECONDS before any edge counts: every read in that window
  replaces the baseline. A knob resting on a detent was never sent to the game, so it is never a
  press. Why a window and not the first read [seen 2026-12-02, T171's probe]: the first
  `joyGetPosEx` in a process returned success with no button at all in 4 of 5 fresh processes, and
  the held buttons about 21 ms later; a baseline of one read would have made the resting knob a press.
- **The thread** polls at POLL_HZ (60: a press of 35 ms or more is seen [inferred: a deliberate tap is
  longer]), sleeping with `time.sleep` (a high-resolution wait on Windows since Python 3.11; a lock's
  timed wait is held to the system tick). It runs only while the service says so (the game running and
  `rig_input.enabled`); a device missing, or one whose read failed, is looked up again every
  LOOKUP_SECONDS, never more often. It ends within one poll of `stop()`.
- **Nothing kept but the edges:** each rising edge waits in a short queue (MAX_PRESSES) for the
  service's next turn (`take`); `status()` says only whether the thread runs and which devices are
  found. No button state reaches a file, a log or `status`.
- **The tests' fence** (`FENCE_ENV`, the variable `service.GAME_FENCE_ENV` names, set by
  tests/scdash_testlib.py for the whole run and every process it starts): with it set,
  `default_backend()` gives `FencedBackend`, which finds no device and loads no DLL, so no test can
  reach the real stick and throttle. A test that wants a reader hands in a stand-in backend.

Standard library only.
"""
import ctypes
import os
import threading
import time
from collections import deque

FENCE_ENV = "SCDASH_TEST_NO_GAME"             # service.GAME_FENCE_ENV (a test holds them equal)

MTQ, AB6 = "mtq", "ab6"
# (name, (wMid, wPid)): the MOZA ids (root CLAUDE.md §1), looked for in this order.
DEVICES = ((MTQ, (0x346E, 0x1101)), (AB6, (0x346E, 0x1002)))
WATCHED = {MTQ: (17, 18, 19, 20, 21), AB6: (4, 24)}

POLL_HZ = 60.0
LOOKUP_SECONDS = 10.0
SETTLE_SECONDS = 0.5
MAX_PRESSES = 64                              # edges waiting for the service's turn; older ones are dropped
MAX_IDS = 16                                  # winmm's joystick ids (joyGetNumDevs gave 16 [seen])

# winmm (mmsystem.h)
_MAXPNAMELEN = 32
_MAX_JOYSTICKOEMVXDNAME = 260
_JOY_RETURNBUTTONS = 0x80
_JOYERR_NOERROR = 0


def _mask(buttons):
    m = 0
    for b in buttons:
        m |= 1 << (b - 1)
    return m


class _JOYCAPSW(ctypes.Structure):
    _fields_ = [("wMid", ctypes.c_uint16), ("wPid", ctypes.c_uint16),
                ("szPname", ctypes.c_wchar * _MAXPNAMELEN),
                ("wXmin", ctypes.c_uint), ("wXmax", ctypes.c_uint), ("wYmin", ctypes.c_uint),
                ("wYmax", ctypes.c_uint), ("wZmin", ctypes.c_uint), ("wZmax", ctypes.c_uint),
                ("wNumButtons", ctypes.c_uint), ("wPeriodMin", ctypes.c_uint), ("wPeriodMax", ctypes.c_uint),
                ("wRmin", ctypes.c_uint), ("wRmax", ctypes.c_uint), ("wUmin", ctypes.c_uint),
                ("wUmax", ctypes.c_uint), ("wVmin", ctypes.c_uint), ("wVmax", ctypes.c_uint),
                ("wCaps", ctypes.c_uint), ("wMaxAxes", ctypes.c_uint), ("wNumAxes", ctypes.c_uint),
                ("wMaxButtons", ctypes.c_uint),
                ("szRegKey", ctypes.c_wchar * _MAXPNAMELEN),
                ("szOEMVxD", ctypes.c_wchar * _MAX_JOYSTICKOEMVXDNAME)]


class _JOYINFOEX(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in (
        "dwSize", "dwFlags", "dwXpos", "dwYpos", "dwZpos", "dwRpos", "dwUpos", "dwVpos",
        "dwButtons", "dwButtonNumber", "dwPOV", "dwReserved1", "dwReserved2")]


class WinmmBackend:
    """The real devices through winmm.dll. Made by `default_backend()` only off the tests' fence;
    making one loads nothing: the DLL is loaded at the first `find()`, on the reader's thread.

    **Too costly to switch on** [seen 2026-12-02, T171, game closed]: a service running this
    backend's thread spent about 2 to 4.5 % of one core against 0.05 % without it, at 60 Hz, 10 Hz
    and 1 Hz alike, and with no MOZA device found at all. The cost is Windows' joystick layer's own:
    a bare process that made ONE `joyGetDevCapsW` or `joyGetPosEx` call and then slept spent 1.1 to
    1.5 % of one core for as long as it lived (`joyGetNumDevs` alone: nothing), so each joystick
    winmm touches keeps costing about 1 %, and a lookup touches every id (five joysticks on this PC).
    The calls themselves are cheap (`joyGetPosEx` 0.7 us). winmm has no call to close a joystick, so
    the cost would also outlive the thread, for the rest of the service's life [inferred from the bare
    process; not measured after a stop]. Kept as the first backend; an HID backend is the planned
    replacement (dashboard/CLAUDE.md, "The rig's inputs")."""

    fenced = False

    def __init__(self, devices=DEVICES):
        self.devices = tuple(devices)
        self._dll = None
        self._info = None

    def _lib(self):
        if self._dll is None:
            dll = ctypes.WinDLL("winmm")          # AttributeError off Windows: the reader finds nothing
            dll.joyGetNumDevs.restype = ctypes.c_uint
            dll.joyGetNumDevs.argtypes = []
            dll.joyGetDevCapsW.restype = ctypes.c_uint
            dll.joyGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.POINTER(_JOYCAPSW), ctypes.c_uint]
            dll.joyGetPosEx.restype = ctypes.c_uint
            dll.joyGetPosEx.argtypes = [ctypes.c_uint, ctypes.POINTER(_JOYINFOEX)]
            self._info = _JOYINFOEX()
            self._dll = dll
        return self._dll

    def find(self):
        """{name: winmm joystick id or None}, by (wMid, wPid) alone; the lowest id of a pair wins."""
        dll = self._lib()
        out = {name: None for name, _ in self.devices}
        n = min(int(dll.joyGetNumDevs()), MAX_IDS)
        for jid in range(n):
            caps = _JOYCAPSW()
            if dll.joyGetDevCapsW(jid, ctypes.byref(caps), ctypes.sizeof(caps)) != _JOYERR_NOERROR:
                continue
            ident = (caps.wMid, caps.wPid)
            for name, want in self.devices:
                if ident == want and out[name] is None:
                    out[name] = jid
        return out

    def buttons(self, jid):
        """Buttons 1 to 32 of one device as a mask (bit n-1 is button n), or None when the read failed."""
        dll = self._lib()
        info = self._info
        info.dwSize, info.dwFlags, info.dwButtons = ctypes.sizeof(_JOYINFOEX), _JOY_RETURNBUTTONS, 0
        if dll.joyGetPosEx(jid, ctypes.byref(info)) != _JOYERR_NOERROR:
            return None
        return int(info.dwButtons)


class FencedBackend:
    """Under the tests' fence: no device is ever found, and nothing is loaded or called."""

    fenced = True

    def find(self):
        return {name: None for name, _ in DEVICES}

    def buttons(self, jid):
        return None


def fenced():
    return bool(os.environ.get(FENCE_ENV))


def default_backend():
    """The backend a reader uses unless a test hands it one: the fenced one under the tests."""
    return FencedBackend() if fenced() else WinmmBackend()


class RigReader:
    """The reader's thread and its queue of rising edges. The service calls `start()` and `stop()`
    from its turn (the thread runs only while the game does and the setting is on), `take()` once a
    turn, and `status()` for its `status`. `on_press` (no argument) is called from the thread after
    edges were queued: the service's wake-up, so a press is taken within a fraction of a second.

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
        self.polls = 0                        # reads of the devices (for a measurement; never in `status`)
        self.lookups = 0
        self.errors = 0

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
        """The rising edges since the last call, oldest first: [(device, button), ...]."""
        with self._lock:
            out = list(self._presses)
            self._presses.clear()
        return out

    def pending(self):
        return bool(self._presses)

    def status(self):
        """Whether the thread runs, whether it has looked for the devices yet, and which it has found
        (yes or no each). No button state."""
        with self._lock:
            found, looked = dict(self._found), self._looked
        return {"running": self.running(), "looked": looked, "found": found, "fenced": self.fenced}

    # -- the thread -----------------------------------------------------------

    def _run(self, gen, stop):
        try:
            backend = self._factory()
        except Exception:                     # noqa: BLE001 - no backend: nothing is read
            self.errors += 1
            return
        self.fenced = bool(getattr(backend, "fenced", False))
        ids = {name: None for name, _ in DEVICES}
        prev = {name: None for name, _ in DEVICES}
        settle = {name: None for name, _ in DEVICES}
        watched = {name: _mask(WATCHED[name]) for name, _ in DEVICES}
        next_lookup = self._clock()
        next_poll = next_lookup
        while not stop.is_set():
            now = self._clock()
            if any(v is None for v in ids.values()) and now >= next_lookup:
                next_lookup = now + self.lookup_seconds
                self.lookups += 1
                try:
                    got = backend.find()
                except Exception:             # noqa: BLE001 - off Windows, or winmm failing: nothing found
                    self.errors += 1
                    got = {}
                for name in ids:
                    jid = got.get(name) if isinstance(got, dict) else None
                    if ids[name] is None and isinstance(jid, int):
                        ids[name], prev[name], settle[name] = jid, None, now + self.settle_seconds
                self._set_found(gen, ids, looked=True)
            edges = []
            for name, _ in DEVICES:
                jid = ids[name]
                if jid is None:
                    continue
                try:
                    mask = backend.buttons(jid)
                except Exception:             # noqa: BLE001 - a failed read: the device is looked up again
                    self.errors += 1
                    mask = None
                self.polls += 1
                if not isinstance(mask, int):
                    ids[name], prev[name] = None, None
                    self._set_found(gen, ids)
                    continue
                if prev[name] is None or now < settle[name]:
                    prev[name] = mask         # the baseline: a button held now was never pressed
                    continue
                rose = mask & ~prev[name] & watched[name]
                prev[name] = mask
                if rose:
                    edges.extend((name, b) for b in WATCHED[name] if rose >> (b - 1) & 1)
            if edges:
                self._queue(gen, edges)
            next_poll += self.period
            wait = next_poll - self._clock()
            if wait < -self.period:           # fell behind (a suspended PC): no burst to catch up
                next_poll = self._clock()
                wait = 0.0
            if wait > 0:
                self._sleep(wait)

    def _set_found(self, gen, ids, looked=False):
        with self._lock:
            if gen == self._gen:
                self._found = {name: ids[name] is not None for name in ids}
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
