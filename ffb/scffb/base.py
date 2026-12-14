"""The base protocol (plan T693 section 5.3), its errors, the one check every effect command passes,
and FakeBase, the stand-in the tests and `run --dry` use.

`moza.MozaBase` and `FakeBase` implement `Base`; the governor is its only caller (R16 keeps the DLL
in `moza.py`). Magnitudes are percent of the base's full force, 0 to 100, as numbers; durations and
periods are ms. No method takes an offset or a center: every periodic effect is zero-mean and the
spring is centered where the base's own spring is (plan A3).

`check_command` is the single list of refusals (R2, R3): `FakeBase` calls it, and `moza.MozaBase`
calls it before any DLL call, so the fake and the real base refuse exactly the same commands.
"""
import math
from collections import namedtuple

from . import limits

WAVES = ("sine", "square")
AXES = ("x", "y")                      # x is roll, y is pitch
KINDS = ("periodic", "spring")
COEFFICIENT_MAX = 100                  # a spring's coefficient, percent


class BaseError(Exception):
    """Anything a base call can raise on purpose."""


class BaseUnavailable(BaseError):
    """The base is not found, is held by another program, is closed, or MOZA Cockpit is not
    running."""


class BaseHeld(BaseUnavailable):
    """Another program of ours holds the base (plan 13.18 L2)."""


class BaseFault(BaseError):
    """A call into the base failed."""


class Refused(BaseError):
    """A command outside the limits, refused before it reached the base. The text is a fixed word
    naming the field, never the value."""


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_command(kind, slot, axis, magnitude, period_ms, duration_ms, wave=None,
                  coefficient=None):
    """Raise Refused unless the command is inside every limit; return None.

    `kind` is "periodic" or "spring". For a periodic effect `magnitude` is its amplitude and `wave`
    and `period_ms` are required; for a spring `magnitude` is its saturation, `coefficient` is
    required, and `wave` and `period_ms` must be None. Refused: a kind, slot, axis or wave not
    known; a magnitude or saturation that is not a finite number from 0 to HARD_CAP_PCT; a duration
    that is not a finite number from 1 to MAX_LIFE_MS (zero, negative, missing or larger); a period
    outside PERIOD_MS; a coefficient outside 0 to 100. A bool is not a number here."""
    if not isinstance(kind, str) or kind not in KINDS:
        raise Refused("kind")
    if not (isinstance(slot, int) and not isinstance(slot, bool) and slot in limits.SLOTS):
        raise Refused("slot")
    if not isinstance(axis, str) or axis not in AXES:
        raise Refused("axis")
    if not _number(magnitude) or magnitude < 0 or magnitude > limits.HARD_CAP_PCT:
        raise Refused("magnitude")
    if not _number(duration_ms) or duration_ms < 1 or duration_ms > limits.MAX_LIFE_MS:
        raise Refused("duration")
    if kind == "periodic":
        if not isinstance(wave, str) or wave not in WAVES:
            raise Refused("wave")
        low, high = limits.PERIOD_MS
        if not _number(period_ms) or period_ms < low or period_ms > high:
            raise Refused("period")
        if coefficient is not None:
            raise Refused("coefficient")
    else:
        if wave is not None or period_ms is not None:
            raise Refused("wave")
        if not _number(coefficient) or coefficient < 0 or coefficient > COEFFICIENT_MAX:
            raise Refused("coefficient")


class Base:
    """The protocol. Every method may raise BaseError; the effect methods raise Refused for a
    command `check_command` refuses."""

    def open(self):
        """Open the device: {"model", "mode", "strength", "spring", "damper", "inertia", "ffb_on"}.
        Raises BaseUnavailable when it is not found, is held, or Cockpit is not running."""
        raise NotImplementedError

    def info(self):
        """The same dict as `open`, read again (reads only)."""
        raise NotImplementedError

    def torque(self):
        """A read (plan section 13.6): the motor's torque reading per axis as the bench reads it,
        {"x": 0.0304, "y": -0.0012}, or None when it cannot be read. Sends nothing."""
        raise NotImplementedError

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        """A zero-mean periodic effect on one axis, for `duration_ms` from now; a second command
        to a live slot replaces it and restarts its duration."""
        raise NotImplementedError

    def spring(self, slot, axis, coefficient, saturation, duration_ms):
        """An added centering spring on one axis, for `duration_ms` from now; as `periodic`."""
        raise NotImplementedError

    def stop(self, slot):
        raise NotImplementedError

    def stop_all(self):
        raise NotImplementedError

    def close(self):
        """stop_all, then release the device; idempotent."""
        raise NotImplementedError


# One recorded call: the clock's time, the method's name, its arguments, and "ok", "refused" or
# "raised". `sums` is {axis: live sum} right after an effect call that worked, else None.
Call = namedtuple("Call", "t method args outcome sums")

# One effect live on the fake base. A spring's `magnitude` is its saturation.
Live = namedtuple("Live", "slot kind wave axis magnitude period_ms duration_ms coefficient start end")

DEFAULT_INFO = {"model": "AB6", "mode": "integrated", "strength": 100, "spring": 75,
                "damper": 0, "inertia": 0, "ffb_on": True}


class FakeBase(Base):
    """A base that sends nothing anywhere: it records every call with `clock()`'s time, refuses
    what `check_command` refuses, and knows which effects are live at a given time. A command lives
    for its duration from its start (`end = start + duration_ms / 1000`, live while `t < end`), a
    second command to its slot restarts it, and `stop` and `stop_all` end it.

    `fail_on(method, ...)` makes a method raise. It starts closed: an effect call before `open`
    raises BaseUnavailable, as the real one would. `torque()` returns `torque_reading`, which a
    test sets (default None), and records the call as `info()` does."""

    def __init__(self, clock, info=None):
        self.clock = clock
        self.calls = []
        self._info = dict(DEFAULT_INFO if info is None else info)
        self._live = {}
        self._fail = {}                 # method -> [exception, good calls left, failures left]
        self._made = {}                 # method -> calls made so far
        self.opened = False
        self.torque_reading = None      # what torque() returns

    # --- what the tests ask -----------------------------------------------------------------
    def fail_on(self, method, exc=BaseFault, after=0, times=None):
        """Make `method` raise `exc` once it has been called `after` times without failing, then
        on each call (`times` None) or on the next `times` calls."""
        self._fail[method] = [exc, after, times]

    def live(self, t=None):
        """{slot: Live} of the effects live at time `t` (default: now)."""
        t = self.clock() if t is None else t
        return {s: e for s, e in self._live.items() if e.start <= t < e.end}

    def live_sum(self, axis, t=None):
        return sum(e.magnitude for e in self.live(t).values() if e.axis == axis)

    def made(self, method, outcome="ok"):
        """The recorded calls of one method with one outcome."""
        return [c for c in self.calls if c.method == method and c.outcome == outcome]

    # --- the protocol -------------------------------------------------------------------------
    def _enter(self, method, args):
        """Record the call; raise when `fail_on` says so."""
        t = self.clock()
        n = self._made.get(method, 0)
        self._made[method] = n + 1
        rule = self._fail.get(method)
        if rule is not None:
            exc, after, times = rule
            if after > 0:
                rule[1] = after - 1
            elif times is None or times > 0:
                if times is not None:
                    rule[2] = times - 1
                self.calls.append(Call(t, method, args, "raised", None))
                raise exc("fake")
        return t

    def _need_open(self, t, method, args):
        if not self.opened:
            self.calls.append(Call(t, method, args, "raised", None))
            raise BaseUnavailable("closed")

    def _sums(self, t):
        return {a: self.live_sum(a, t) for a in AXES}

    def open(self):
        t = self._enter("open", ())
        self.opened = True
        self.calls.append(Call(t, "open", (), "ok", None))
        return dict(self._info)

    def info(self):
        t = self._enter("info", ())
        self._need_open(t, "info", ())
        self.calls.append(Call(t, "info", (), "ok", None))
        return dict(self._info)

    def torque(self):
        t = self._enter("torque", ())
        self._need_open(t, "torque", ())
        self.calls.append(Call(t, "torque", (), "ok", None))
        reading = self.torque_reading
        return dict(reading) if isinstance(reading, dict) else reading

    def _start(self, t, method, args, live):
        try:
            check_command(live.kind, live.slot, live.axis, live.magnitude, live.period_ms,
                          live.duration_ms, wave=live.wave, coefficient=live.coefficient)
        except Refused:
            self.calls.append(Call(t, method, args, "refused", None))
            raise
        self._live[live.slot] = live
        self.calls.append(Call(t, method, args, "ok", self._sums(t)))

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        args = (slot, wave, axis, magnitude, period_ms, duration_ms)
        t = self._enter("periodic", args)
        self._need_open(t, "periodic", args)
        end = t + duration_ms / 1000.0 if _number(duration_ms) else t
        self._start(t, "periodic", args, Live(slot, "periodic", wave, axis, magnitude, period_ms,
                                               duration_ms, None, t, end))

    def spring(self, slot, axis, coefficient, saturation, duration_ms):
        args = (slot, axis, coefficient, saturation, duration_ms)
        t = self._enter("spring", args)
        self._need_open(t, "spring", args)
        end = t + duration_ms / 1000.0 if _number(duration_ms) else t
        self._start(t, "spring", args, Live(slot, "spring", None, axis, saturation, None,
                                             duration_ms, coefficient, t, end))

    def stop(self, slot):
        t = self._enter("stop", (slot,))
        self._need_open(t, "stop", (slot,))
        if not (isinstance(slot, int) and not isinstance(slot, bool) and slot in limits.SLOTS):
            self.calls.append(Call(t, "stop", (slot,), "refused", None))
            raise Refused("slot")
        self._live.pop(slot, None)
        self.calls.append(Call(t, "stop", (slot,), "ok", self._sums(t)))

    def stop_all(self):
        t = self._enter("stop_all", ())
        self._need_open(t, "stop_all", ())
        self._live.clear()
        self.calls.append(Call(t, "stop_all", (), "ok", self._sums(t)))

    def close(self):
        t = self._enter("close", ())
        self._live.clear()
        self.opened = False
        self.calls.append(Call(t, "close", (), "ok", None))
