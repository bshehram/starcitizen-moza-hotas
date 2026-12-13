"""`python ffb/scffb.py bench [--step NAME] [--fake]`: the hands-off bench (plan T693 stage M2).

It plays effects on the AB6 and measures the stick's position over HID, with nothing touching the
stick, the game closed and MOZA Cockpit running. Every command passes `base.check_command` (25 % cap,
500 ms) and `moza.raw` (the raw ceiling of 2,500) in `moza.BenchBase`, the one class with a constant
push, a damper and the torque reading (R4: only this module names it). Each run writes its numbers
to `ffb/data/bench/bench-<stamp>.json`, with the base's settings as `info()` reads them.

- **Steps** (`STEPS`, in order; no `--step` runs them all): scale, smoke, rest, periodic, bursts,
  push, spring, damper, life, kill, second, after. A step that fails stops the bench there (exit 1).
- **`scale` first** (plan section 4.5 U4, R43): the first force this base gets from us. A staircase
  from 1 % (raw 100) to 25 % (raw 2,500), no value more than 1.55 times the one before, on y then on
  x, each value as a 40 Hz square and then as a 300 ms push, with the stick over HID and the motor's
  torque through the SDK. Its stop rules (the stick 10 % of travel from rest, a torque reading over
  0.51, or a next value that would pass either by the last one's reading) end it at once with
  `stop_all`. Its checks (axis, sign, mean, period) fail it. It finds E per axis and classifies the
  scale ("10000", "32767", "not known"); it never changes a unit.
- **The gate** (R43): `bench --step X` for any X but `scale` refuses with exit 7, sending nothing,
  unless the newest result file with a `scale` step (in the results folder, of the same kind, fake
  or real) has it passed and its `info` equals the base's `info()` now. A child that would send force
  (`--child sine`) checks the same itself (`--expect`).
- **Every push starts with the stick still:** within 1 % of travel of the rest center and moved
  less than 0.2 % in the last 100 ms, waited for up to 2 s.
- **The per-axis sum** (plan section 4.5 U6): the bench's own live commands on one axis never add up
  to more than 25, magnitudes and saturations together; a send that would is a stop.
- **The bench's own stop:** the stick more than 30 % of travel from its resting center, or no new
  HID report for 200 ms: `stop_all`, close, write what it has, exit 1.
- **`kill` and `second`** never load the SDK in the process that measures (a second SDK client sees
  no devices [ref: plan F8]): their children hold the base (`--child`), and when this process has
  loaded the SDK already it runs them in a fresh process of its own.
- **`--fake`:** every step on `FakeBenchBase` (`base.FakeBase` with the push, the damper and a
  simulated torque) and a simulated stick, on a simulated clock (the children's steps in real time).
- Position is 0 to 1 per axis (`riginput.HidBackend.axis_value`, three decimals). The `scale` step
  writes positions and displacements as fractions of travel; the other steps write percent of
  travel (`_pct`). Torques are the SDK's numbers (full 1.694). Exit codes: 0 every step passed, 1 a
  step failed or the bench stopped, 2 usage, 6 a full scale is None, 7 refused by the gate.
"""
import json
import math
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

from . import base, limits

STEPS = ("scale", "smoke", "rest", "periodic", "bursts", "push", "spring", "damper", "life", "kill",
         "second", "after")
NO_SDK_STEPS = ("kill", "second")          # the measuring process holds only the HID reader
DATA = Path(__file__).resolve().parent.parent / "data" / "bench"
ENTRY = Path(__file__).resolve().parent.parent / "scffb.py"
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_SCALE, EXIT_GATE = 0, 1, 2, 6, 7

MAX_EXCURSION = 0.30            # of travel from the resting center: the bench's own stop
HID_SILENCE_S = 0.2             # no new report for this long: the bench's own stop
POLL_S = 0.001                  # the HID poll; a new report is a sample (at least 200 a second)
MIN_RATE_HZ = 200
SMOKE_SPREAD = 0.10             # the three pushes within 10 % of the first
SMOKE_RETURN = 0.01             # back within 1 % of travel of the first rest
SMOKE_PUSH, SMOKE_PUSH_CHECK = 10, 11   # smoke's push, unless scale's 11 % push did not move y
MIN_PUSH = 0.002                # the first push must move the stick at least 0.2 % of travel
MEAN_LIMIT_PCT = 0.5            # a periodic effect's mean displacement, percent of travel (R4)
LIFE_TOL_MS, KILL_LIMIT_MS = 50, limits.MAX_LIFE_MS + 100
REST_S, GAP_S = 1.0, 0.3
SLOT_A, SLOT_B, SLOT_SPRING = 1, 2, 7
BURSTS = {"gear": ("square", "y", 15, 50, 100), "vtol": ("square", "x", 15, 50, 100),
          "touchdown": ("square", "y", 20, 60, 120), "countermeasure": ("square", "y", 18, 60, 60)}
CHILD_SINE = ("sine", "y", 10, 25)                             # the kill step's refreshed sine
LIVE_MARGIN_S = 0.05            # the sum guard counts a command live this long past its duration

# Every push starts with the stick still (brief M2, "Rules that are easy to break").
STILL_NEAR, STILL_MOVE, STILL_SPAN_S, STILL_WAIT_S = 0.01, 0.002, 0.1, 2.0
END_SPAN_S = 0.05               # a push's end displacement: the mean of its last 50 ms
MOVED = 0.005                   # a push "moved" the stick: 0.5 % of travel

# The scale step (plan section 4.5 U4; brief M2, "What section 4.5 adds", B).
SCALE_PCT = (1, 1.5, 2.25, 3.4, 5, 7.5, 11, 16.5, 25)          # raw 100 to 2,500
SCALE_AXES = ("y", "x")
SCALE_STOP_TRAVEL, SCALE_STOP_TORQUE = 0.10, 0.51               # 10 % of travel; 30 % of 1.694
SQUARE_PERIOD_MS, SQUARE_MS, SCALE_PUSH_MS = 25, 400, 300
SQUARE_WINDOW_S = (0.05, 0.35)  # the square torque: reads from 50 to 350 ms after the start
SCALE_GAP_S, SCALE_BACK_S, SCALE_BACK = 0.3, 0.5, 0.01
TORQUE_READS = 20
FIRST_TORQUE_S = 0.005
AXIS_RATIO = 3
SCALE_MEAN = 0.005              # a square's mean displacement within 0.5 % of travel of rest
PERIOD_PP, PERIOD_RANGE_MS = 0.004, (20, 30)
E_NOISE_TIMES, E_MIN_VALUES, E_MIN_READS, E_AXES_APART = 5, 4, 8, 0.25
E_BANDS = (("10000", 9000, 15000), ("32767", 29000, 48000))
STRENGTH_UNDER, STRENGTH_TOL = 0.9, 0.12

# The spring step (plan section 4.5 U6: the push and the saturation never more than 25 together).
SPRING_BASELINES = (5, 10, 15)
SPRING_GUARD = (5, 25, 5)                                      # (push, coefficient, saturation)
SPRING_STIFF = ((5, 25, 20), (5, 50, 20), (5, 100, 20))
SPRING_KNEE = ((10, 100, 5), (15, 100, 10), (20, 100, 5))
SPRING_LEAD_S = 0.1             # the push starts 100 ms after the spring
GUARD_TIMES, GUARD_FLOOR = 1.1, 0.002   # the guard: over 1.1 x the baseline AND 0.2 % of travel more
# The damper step: a push of 15 with and without a damper of saturation 10 (15 + 10 = 25).
DAMPER_PUSH, DAMPER_COEFFICIENT, DAMPER_SATURATION = 15, 100, 10
SETTLE_S, SETTLE_NEAR = 0.5, 0.005


class BenchStop(Exception):
    """The bench's own stop, or a step that failed: stop_all, close, write, exit 1."""


class NotStill(BenchStop):
    """The stick was not still within STILL_WAIT_S before a push."""


class GateRefused(BenchStop):
    """R43: no passed `scale` step for the base as it is set; nothing is sent, exit 7."""


class ScaleLine(Exception):
    """A stop rule of the scale step fired while a value played; the text names it."""


def scales_missing():
    """The full scales the bench needs, by name, that are None ([] when every one is set)."""
    from . import moza
    out = ["moza.FULL_SCALE[%r]" % k for k, v in sorted(moza.FULL_SCALE.items()) if v is None]
    if moza.PERIOD_RAW_PER_MS is None:
        out.append("moza.PERIOD_RAW_PER_MS")
    return out


def newest_scale(folder, fake, exclude=None):
    """(path, scale step) of the newest result file in `folder` that has a `scale` step and the
    same `fake` flag, or None. Files that do not read as a result are passed over."""
    best = None
    skip = Path(exclude).resolve() if exclude is not None else None
    for path in Path(folder).glob("*.json"):
        if skip is not None and path.resolve() == skip:
            continue
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
            mtime = path.stat().st_mtime
        except (OSError, ValueError):
            continue
        step = r.get("steps", {}).get("scale") if isinstance(r, dict) else None
        if not isinstance(step, dict) or r.get("fake") is not fake:
            continue
        if best is None or mtime > best[0]:
            best = (mtime, path, step)
    return None if best is None else (best[1], best[2])


def gate_word(step, info):
    """None when a scale step opens the gate for a base that reads `info` (None: not compared),
    else why not, in fixed words."""
    if not step.get("passed"):
        return "the newest scale step did not pass"
    if info is not None and step.get("info") != info:
        return "the base's settings differ from the newest passed scale step's"
    return None


# -- the stand-ins for --fake ---------------------------------------------------------------------

class SimClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeBenchBase(base.FakeBase):
    """FakeBase with the bench's push, damper and torque reading, under the same refusals as
    moza.BenchBase. The torque: a push or a square of p % reads p / 100 x 1.694 on its axis (so
    --fake finds the scale "10000"), with a little noise. With `lock`, open() holds that file
    exclusively (a second holder is BaseUnavailable, as plan F8 says a second SDK program is); with
    `trace`, every effect's end is appended to it (the kill step)."""

    def __init__(self, clock, lock=None, trace=None):
        super().__init__(clock)
        self._lock, self._trace, self._lock_fd = lock, trace, None

    def open(self):
        if self._lock is not None and self._lock_fd is None:
            try:
                self._lock_fd = os.open(str(self._lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                raise base.BaseUnavailable("held") from None
        return super().open()

    def close(self):
        super().close()
        if self._lock_fd is not None:
            os.close(self._lock_fd)
            self._lock_fd = None
            os.unlink(str(self._lock))

    def _traced(self, slot):
        if self._trace is not None and slot in self._live:
            with open(str(self._trace), "a", encoding="utf-8") as f:
                f.write("%.6f\n" % self._live[slot].end)

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        super().periodic(slot, wave, axis, magnitude, period_ms, duration_ms)
        self._traced(slot)

    def _extra(self, kind, args, slot, axis, magnitude, duration_ms, coefficient, check):
        t = self._enter(kind, args)
        self._need_open(t, kind, args)
        try:
            check()
        except base.Refused:
            self.calls.append(base.Call(t, kind, args, "refused", None))
            raise
        self._live[slot] = base.Live(slot, kind, None, axis, magnitude, None, duration_ms,
                                     coefficient, t, t + duration_ms / 1000.0)
        self.calls.append(base.Call(t, kind, args, "ok", self._sums(t)))

    def constant(self, slot, axis, magnitude, duration_ms):
        from .moza import check_constant
        self._extra("constant", (slot, axis, magnitude, duration_ms), slot, axis, magnitude,
                    duration_ms, None, lambda: check_constant(slot, axis, magnitude, duration_ms))

    def damper(self, slot, axis, coefficient, saturation, duration_ms):
        self._extra("damper", (slot, axis, coefficient, saturation, duration_ms), slot, axis,
                    saturation, duration_ms, coefficient,
                    lambda: base.check_command("spring", slot, axis, saturation, None, duration_ms,
                                               coefficient=coefficient))

    def torque(self):
        from .moza import FULL_TORQUE
        t = self.clock()
        if not self.opened:
            raise base.BaseUnavailable("closed")
        out = {"x": 0.0, "y": 0.0}
        for e in self.live(t).values():
            size = e.magnitude / 100.0 * FULL_TORQUE
            if e.kind == "constant":
                out[e.axis] += size
            elif e.kind == "periodic":
                phase = math.sin(2 * math.pi * (t - e.start) / (e.period_ms / 1000.0))
                out[e.axis] += (size if phase >= 0 else -size) if e.wave == "square" else size * phase
        n = 0.0005 * math.sin(t * 7333.0)
        return out["x"] + n, out["y"] - n


class SimStick:
    """A stick for --fake: a push of p % moves it `response(p)` of travel (p x 0.2 % unless a test
    sets another), less by an added spring; a periodic effect of m % shakes it +-m x 0.08 % around
    the center; a little noise. `trace`: the effects' ends a child wrote (the kill step), shaking the
    stick while one is live."""

    def __init__(self, clock, fake=None, trace=None, center=(0.5, 0.5)):
        self.clock, self.fake, self.trace, self.center = clock, fake, trace, center
        self.bump = None                    # a test sets (axis, travel) to move the stick
        self.response = lambda p: p * 0.002

    def poll(self):
        t = self.clock()
        pos = {"x": self.center[0], "y": self.center[1]}
        live = self.fake.live(t).values() if self.fake is not None and self.fake.opened else ()
        springs = {e.axis: e for e in live if e.kind == "spring"}
        for e in live:
            if e.kind == "constant":
                s = springs.get(e.axis)
                stiff = 1 + (3 * s.coefficient / 100.0 * s.magnitude / 10.0 if s else 0)
                pos[e.axis] += math.copysign(self.response(abs(e.magnitude)), e.magnitude) / stiff
            elif e.kind == "periodic":
                pos[e.axis] += e.magnitude * 0.0008 * math.sin(2 * math.pi * (t - e.start)
                                                               / (e.period_ms / 1000.0))
        if self.trace is not None and _trace_end(self.trace) > t:
            pos["y"] += 0.008 * math.sin(2 * math.pi * t / 0.025)
        if self.bump is not None:
            pos[self.bump[0]] += self.bump[1]
        n = 0.0002 * math.sin(t * 7919.0)
        return t, pos["x"] + n, pos["y"] - n


def _trace_end(path):
    try:
        lines = Path(path).read_text(encoding="utf-8").split()
        return float(lines[-1]) if lines else 0.0
    except (OSError, ValueError):
        return 0.0


class HidStick:
    """The AB6's position over HID, read only, through the dashboard's HidBackend (plan F6): a
    sample per call that found new reports, else None. Raises BenchStop when the AB6 is lost."""

    def __init__(self, clock=time.monotonic, backend=None):
        from scdash import riginput
        self.clock = clock
        self.backend = riginput.default_backend() if backend is None else backend
        if hasattr(self.backend, "record_all"):
            self.backend.record_all()
        self.key = self.backend.find([riginput.AB6]).get(riginput.AB6)
        if self.key is None:
            raise BenchStop("the AB6 was not found over HID")

    def poll(self):
        if self.backend.buttons(self.key) is None:
            raise BenchStop("the AB6 was lost over HID")
        changes = self.backend.changes(self.key)
        if not changes or not changes[2]:
            return None
        x, y = self.backend.axis_value(self.key, "X"), self.backend.axis_value(self.key, "Y")
        if x is None or y is None:
            return None
        return self.clock(), x, y

    def close(self):
        self.backend.close()


# -- the bench ------------------------------------------------------------------------------------

def _pct(v):
    return round(100.0 * v, 3)


def _r(v, n=5):
    return None if v is None else round(v, n)


class Bench:
    """The steps, on one base maker and one stick. `make_base()` gives a closed base; the bench
    opens it for the steps that need it and closes it before those that must not load the SDK."""

    def __init__(self, make_base, stick, clock, sleep, out, fake=False, say=print, realtime=True):
        self.make_base, self.stick, self.clock, self.sleep = make_base, stick, clock, sleep
        self.out, self.fake, self.say, self.realtime = out, fake, say, realtime
        self.base, self.sdk_loaded, self.center = None, False, None
        self.scale, self.gate_file, self.torque_rest = None, None, {"x": 0.0, "y": 0.0}
        self.sent_any, self._live = False, []
        self.result = {"stamp": out.stem.replace("bench-", ""), "fake": fake, "steps": {},
                       "stopped": None}

    # -- the base and the stick -------------------------------------------------------------
    def open(self):
        if self.base is None:
            self.base = self.make_base()
            self.sdk_loaded = self.sdk_loaded or not self.fake
            info = self.base.open()
            self.result.setdefault("info", info)        # the base's settings, with every run
        return self.base

    def close(self):
        b, self.base = self.base, None
        self._live = []
        if b is not None:
            b.close()

    # -- every command goes through these: the per-axis sum (U6) ----------------------------
    def _send(self, slot, axis, size, duration_ms, call):
        now = self.clock()
        self._live = [c for c in self._live if c[3] > now and c[0] != slot]
        total = size + sum(c[2] for c in self._live if c[1] == axis)
        if total > limits.HARD_CAP_PCT + 1e-9:
            raise BenchStop("the bench's commands on %s would sum to %s, over %s"
                            % (axis, total, limits.HARD_CAP_PCT))
        self.sent_any = True
        call()
        self._live.append((slot, axis, size, now + duration_ms / 1000.0 + LIVE_MARGIN_S))

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        self._send(slot, axis, abs(magnitude), duration_ms, lambda: self.base.periodic(
            slot, wave, axis, magnitude, period_ms, duration_ms))

    def constant(self, slot, axis, magnitude, duration_ms):
        self._send(slot, axis, abs(magnitude), duration_ms,
                   lambda: self.base.constant(slot, axis, magnitude, duration_ms))

    def spring(self, slot, axis, coefficient, saturation, duration_ms):
        self._send(slot, axis, abs(saturation), duration_ms,
                   lambda: self.base.spring(slot, axis, coefficient, saturation, duration_ms))

    def damper(self, slot, axis, coefficient, saturation, duration_ms):
        self._send(slot, axis, abs(saturation), duration_ms,
                   lambda: self.base.damper(slot, axis, coefficient, saturation, duration_ms))

    def stop_all(self):
        self.base.stop_all()
        self._live = []

    def start_ffb(self):
        if hasattr(self.base, "start_ffb"):
            self.sent_any = True
            self.base.start_ffb()           # MOZA's session start (guide section 4)

    # -- measuring --------------------------------------------------------------------------
    def measure(self, seconds, torque=False, line=None):
        """([(t, x, y)], [(t, torque x, torque y)]) for `seconds`: every new HID sample and, with
        `torque`, the motor's torque read back to back. The bench's own stop on an excursion or HID
        silence; with `line` = (travel, torque), the scale step's stop rules on every sample and
        read (ScaleLine)."""
        start = last = self.clock()
        samples, reads = [], []
        while self.clock() - start < seconds:
            begun = self.clock()
            s = self.stick.poll()
            now = self.clock()
            if s is None:
                if now - last > HID_SILENCE_S:
                    raise BenchStop("no HID report for %d ms" % round(HID_SILENCE_S * 1000))
            else:
                last = now
                samples.append(s)
                if self.center is not None:
                    far = max(abs(s[1] - self.center[0]), abs(s[2] - self.center[1]))
                    if far > MAX_EXCURSION:
                        raise BenchStop("the stick passed %d %% of travel from the center"
                                        % round(MAX_EXCURSION * 100))
                    if line is not None and far > line[0]:
                        raise ScaleLine("the stick passed %d %% of travel from its rest"
                                        % round(line[0] * 100))
            if torque:
                tx, ty = self.base.torque()
                reads.append((self.clock(), tx, ty))
                if line is not None and max(abs(tx), abs(ty)) > line[1]:
                    raise ScaleLine("a torque reading passed %s" % line[1])
            if self.clock() - begun < POLL_S:
                self.sleep(POLL_S)
        return samples, reads

    def hold(self, seconds):
        """Samples for `seconds`: [(t, x, y)]. The bench's own stop on an excursion or HID silence."""
        return self.measure(seconds)[0]

    def rest(self, seconds=REST_S):
        samples = self.hold(seconds)
        if not samples:
            raise BenchStop("no HID sample at rest")
        cx = sum(s[1] for s in samples) / len(samples)
        cy = sum(s[2] for s in samples) / len(samples)
        if self.center is None:
            self.center = (cx, cy)
        return {"x": cx, "y": cy, "n": len(samples), "rate_hz": round(len(samples) / seconds),
                "noise_pp_pct": {"x": _pct(_pp(samples, 1)), "y": _pct(_pp(samples, 2))}}

    def wait_still(self):
        """Until the stick is within STILL_NEAR of the rest center and moved less than STILL_MOVE
        in the last STILL_SPAN_S, on both axes; NotStill after STILL_WAIT_S."""
        start = self.clock()
        window = []
        while True:
            window += self.hold(0.02)
            now = self.clock()
            window = [s for s in window if s[0] >= now - STILL_SPAN_S]
            if now - start >= STILL_SPAN_S and window and \
                    abs(window[-1][1] - self.center[0]) <= STILL_NEAR and \
                    abs(window[-1][2] - self.center[1]) <= STILL_NEAR and \
                    _pp(window, 1) < STILL_MOVE and _pp(window, 2) < STILL_MOVE:
                return
            if now - start >= STILL_WAIT_S:
                raise NotStill("the stick was not still within %s s" % STILL_WAIT_S)

    def disp(self, samples, axis):
        """Displacements from the center on one axis, as fractions of travel."""
        i, c = (1, self.center[0]) if axis == "x" else (2, self.center[1])
        return [s[i] - c for s in samples]

    def play_hold(self, send, seconds, axis):
        send()
        d = self.disp(self.hold(seconds), axis)
        self.hold(GAP_S)
        return d

    def push(self, magnitude, axis, duration_ms=300, line=None, still=True):
        """A constant push from a still stick: its summary (fractions of travel, torques). With
        `still` False the caller waited for the stillness itself (before a spring or a damper)."""
        if still:
            self.wait_still()
        t0 = self.clock()
        self.constant(SLOT_A, axis, magnitude, duration_ms)
        samples, reads = self.measure(duration_ms / 1000.0, torque=True, line=line)
        return self._push_summary(t0, samples, reads, axis)

    def _push_summary(self, t0, samples, reads, axis):
        other = "x" if axis == "y" else "y"
        d, e = self.disp(samples, axis), self.disp(samples, other)
        tail = [i for i, s in enumerate(samples) if s[0] >= samples[-1][0] - END_SPAN_S] \
            if samples else []
        k, ko = (1, 2) if axis == "x" else (2, 1)
        late = [r for r in reads if r[0] >= t0 + SQUARE_WINDOW_S[0]]
        first = next((r[k] for r in reads if r[0] >= t0 + FIRST_TORQUE_S), None)
        return {"end": _r(sum(d[i] for i in tail) / len(tail)) if tail else None,
                "other": _r(sum(e[i] for i in tail) / len(tail)) if tail else None,
                "peak": _r(max(abs(v) for v in d)) if d else None,
                "torque": _r(_median([abs(r[k] - self.torque_rest[axis]) for r in late])),
                "torque_other": _r(_median([abs(r[ko] - self.torque_rest[other]) for r in late])),
                "first_torque": _r(first),
                "max_torque": _r(max((max(abs(r[1]), abs(r[2])) for r in reads), default=0.0)),
                "reads": len(reads), "samples": len(samples)}

    def push_peak(self, magnitude, axis, duration_ms=300):
        p = self.push(magnitude, axis, duration_ms)
        self.hold(GAP_S)
        return p["peak"] or 0.0

    # -- the steps ----------------------------------------------------------------------------
    def step_scale(self):
        """Plan section 4.5 U4: the units, from 1 % upward, hands off (brief M2, B)."""
        from .moza import FULL_TORQUE, raw
        b = self.open()
        out = {"passed": False, "failed_rule": None, "info": b.info(), "values": []}

        def fail(rule):
            out["failed_rule"] = rule
            out["failed"] = [rule]
            return out
        rest0 = self.rest(REST_S)
        reads, t_first = [], self.clock()
        for _ in range(TORQUE_READS):
            begun = self.clock()
            tx, ty = b.torque()
            reads.append((self.clock(), tx, ty))
            if self.clock() - begun < POLL_S:
                self.sleep(POLL_S)
        span = self.clock() - t_first
        mean = {"x": sum(r[1] for r in reads) / len(reads), "y": sum(r[2] for r in reads) / len(reads)}
        noise = max(max(abs(r[1] - mean["x"]), abs(r[2] - mean["y"])) for r in reads)
        self.start_ffb()
        info1 = b.info()
        rest1 = self.rest(0.5)
        out["rest"] = {"y": _r(rest0["y"]), "x": _r(rest0["x"]),
                       "noise": _r(max(_pp_rest(rest0, "x"), _pp_rest(rest0, "y"))),
                       "torque_noise": _r(noise), "torque_mean": {k: _r(v) for k, v in mean.items()},
                       "torque_reads_per_s": round(len(reads) / span) if span > 0 else None,
                       "hid_rate_hz": rest0["rate_hz"]}
        out["info_after_start"] = info1
        if info1 != out["info"]:
            return fail("opening: a parameter of info() moved at the session start")
        if max(abs(rest1["x"] - rest0["x"]), abs(rest1["y"] - rest0["y"])) > SCALE_BACK:
            return fail("opening: the rest position moved more than 1 % of travel")
        self.torque_rest = dict(mean)
        line = (SCALE_STOP_TRAVEL, SCALE_STOP_TORQUE)
        where = None
        try:
            for axis in SCALE_AXES:
                last = None
                for pct in SCALE_PCT:
                    where = "%s at %s %% (raw %d)" % (axis, pct, raw("magnitude", pct))
                    if last is not None:
                        k = pct / last["pct"]
                        if last["far"] * k > SCALE_STOP_TRAVEL:
                            return fail("next value: the last push's %s of travel times %.2f would "
                                        "pass 10 %%, %s not sent" % (last["far"], k, where))
                        if last["max_torque"] * k > SCALE_STOP_TORQUE:
                            return fail("next value: the last largest torque %s times %.2f would "
                                        "pass %s, %s not sent" % (last["max_torque"], k,
                                                                 SCALE_STOP_TORQUE, where))
                    row = self._scale_value(axis, pct, line, raw("magnitude", pct))
                    out["values"].append(row)
                    sq, pu = row["square"], row["push"]
                    self.say("scale: %s raw %d (%s %%): square pp %.2f %% mean %+.2f %%, push %+.2f %%"
                             " of travel, torque %.4f (%.1f %% of full)"
                             % (axis, row["raw"], pct, 100 * (sq["pp"] or 0), 100 * (sq["mean"] or 0),
                                100 * (pu["end"] or 0), sq["torque"] or 0,
                                100 * (sq["torque"] or 0) / FULL_TORQUE))
                    if not row["back"]:
                        return fail("the stick did not come back within 1 %% of travel, %s" % where)
                    last = {"pct": pct, "far": max(abs(pu["end"] or 0), abs(pu["other"] or 0)),
                            "max_torque": max(sq["max_torque"], pu["max_torque"])}
        except ScaleLine as e:
            self.stop_all()
            return fail("stop: %s, %s" % (e, where))
        except NotStill as e:
            return fail("%s, before %s" % (e, where))
        why = _scale_checks(out, noise)
        if why:
            return fail(why)
        out["passed"] = True
        return out

    def _scale_value(self, axis, pct, line, raw_value):
        self.wait_still()
        t0 = self.clock()
        self.periodic(SLOT_B, "square", axis, pct, SQUARE_PERIOD_MS, SQUARE_MS)
        samples, reads = self.measure(SQUARE_MS / 1000.0, torque=True, line=line)
        square = self._square_summary(t0, samples, reads, axis)
        self.hold(SCALE_GAP_S)
        push = self.push(pct, axis, SCALE_PUSH_MS, line=line)
        back = self.hold(SCALE_BACK_S)
        tail = [s for s in back if s[0] >= back[-1][0] - END_SPAN_S] if back else []
        ok = bool(tail) and \
            abs(sum(s[1] for s in tail) / len(tail) - self.center[0]) <= SCALE_BACK and \
            abs(sum(s[2] for s in tail) / len(tail) - self.center[1]) <= SCALE_BACK
        return {"axis": axis, "pct": pct, "raw": raw_value, "square": square, "push": push,
                "back": ok}

    def _square_summary(self, t0, samples, reads, axis):
        other = "x" if axis == "y" else "y"
        d, e = self.disp(samples, axis), self.disp(samples, other)
        k, ko = (1, 2) if axis == "x" else (2, 1)
        lo, hi = t0 + SQUARE_WINDOW_S[0], t0 + SQUARE_WINDOW_S[1]
        win = [r for r in reads if lo <= r[0] <= hi]
        inside = [(s[0], v) for s, v in zip(samples, d) if lo <= s[0] <= hi]
        return {"pp": _r(max(d) - min(d)) if d else None, "mean": _r(sum(d) / len(d)) if d else None,
                "pp_other": _r(max(e) - min(e)) if e else None,
                "mean_other": _r(sum(e) / len(e)) if e else None,
                "torque": _r(_median([abs(r[k] - self.torque_rest[axis]) for r in win])),
                "torque_other": _r(_median([abs(r[ko] - self.torque_rest[other]) for r in win])),
                "reads": len(win), "samples": len(samples),
                "max_torque": _r(max((max(abs(r[1]), abs(r[2])) for r in reads), default=0.0)),
                "period_ms": _period_ms(inside)}

    def smoke_push(self):
        """Smoke's push: 10 %, unless scale's 11 % push moved y less than 0.5 % of travel; then
        the smallest scale value whose push moved y that far; None when none did."""
        rows = [v for v in (self.scale or {}).get("values", []) if v["axis"] == "y"]
        check = next((v for v in rows if v["pct"] == SMOKE_PUSH_CHECK), None)
        if check is None or abs(check["push"]["end"] or 0) >= MOVED:
            return SMOKE_PUSH
        return (self.scale.get("first_moving_pct") or {}).get("y")

    def step_smoke(self):
        size = self.smoke_push()
        if size is None:
            return {"failed": ["the base holds the stick against the cap"]}
        b = self.open()
        info0 = b.info()
        rest0 = self.rest()
        self.start_ffb()
        info1 = b.info()
        pushes = [self.push_peak(size, "y")]
        d = self.play_hold(lambda: self.periodic(SLOT_B, "sine", "y", 5, 25, 200), 0.2, "y")
        self.stop_all()
        pushes.append(self.push_peak(size, "y"))
        self.close()
        b = self.open()
        pushes.append(self.push_peak(size, "y"))
        info2 = self.base.info()
        back = self.rest(0.5)
        out = {"info": info0, "info_after_start": info1, "info_end": info2, "rest": rest0,
               "push_size": size, "push_pct": [_pct(p) for p in pushes],
               "sine_pp_pct": _pct(max(d) - min(d)),
               "return_pct": {"x": _pct(back["x"] - rest0["x"]), "y": _pct(back["y"] - rest0["y"])}}
        why = []
        if not (info0 == info1 == info2):
            why.append("a parameter of info() changed")
        if pushes[0] < MIN_PUSH:
            why.append("the first push moved the stick less than %s %% of travel" % _pct(MIN_PUSH))
        if any(abs(p - pushes[0]) > SMOKE_SPREAD * pushes[0] for p in pushes[1:]):
            why.append("the three pushes differ by more than 10 % of the first")
        if max(abs(back["x"] - rest0["x"]), abs(back["y"] - rest0["y"])) > SMOKE_RETURN:
            why.append("the stick did not come back within 1 % of travel")
        out["failed"] = why
        return out

    def step_rest(self):
        self.open()
        return self.rest(2.0)

    def step_periodic(self):
        self.open()
        rows = []
        for axis in ("x", "y"):
            for magnitude in (5, 10, 15, 20, 25):
                for period in (15, 25, 50, 70, 100):
                    d = self.play_hold(lambda: self.periodic(SLOT_B, "sine", axis, magnitude, period,
                                                             400), 0.4, axis)
                    rows.append(_shake(axis, magnitude, period, d))
        bad = [r for r in rows if abs(r["mean_pct"]) > MEAN_LIMIT_PCT]
        return {"rows": rows, "failed": ["%d periodic means above %s %% of travel"
                                         % (len(bad), MEAN_LIMIT_PCT)] if bad else []}

    def step_bursts(self):
        self.open()
        rows = []
        for name, (wave, axis, magnitude, period, duration) in BURSTS.items():
            d = self.play_hold(lambda: self.periodic(SLOT_B, wave, axis, magnitude, period,
                                                     duration), 0.4, axis)
            row = _shake(axis, magnitude, period, d)
            row.update(name=name, duration_ms=duration)
            rows.append(row)
        return {"rows": rows}

    def step_push(self):
        self.open()
        rows = []
        for magnitude in (10, 25):
            for axis in ("x", "y"):
                for sign in (1, -1):
                    p = self.push(sign * magnitude, axis)
                    self.hold(GAP_S)
                    rows.append({"axis": axis, "magnitude": sign * magnitude,
                                 "peak_pct": _pct(p["peak"] or 0.0), "end_pct": _pct(p["end"] or 0.0),
                                 "torque": p["torque"], "first_torque": p["first_torque"]})
        return {"rows": rows}

    def spring_run(self, axis, push, coefficient=None, saturation=None):
        """One run: the stick still, the spring (500 ms), the push 100 ms later for 300 ms."""
        if coefficient is not None:
            self.wait_still()
            self.spring(SLOT_SPRING, axis, coefficient, saturation, limits.MAX_LIFE_MS)
            self.hold(SPRING_LEAD_S)
        p = self.push(push, axis, still=coefficient is None)
        self.hold(GAP_S)
        return {"axis": axis, "push": push, "coefficient": coefficient, "saturation": saturation,
                "end_pct": _pct(abs(p["end"] or 0.0)), "peak_pct": _pct(p["peak"] or 0.0),
                "torque": p["torque"], "first_torque": p["first_torque"]}

    def step_spring(self):
        """Plan section 4.5 U6 (brief M2, item 3): baselines, the guard, stiffness, the knee; per
        axis, never more than 25 live on an axis."""
        self.open()
        rows, failed = [], []
        for axis in ("y", "x"):
            base_rows = [self.spring_run(axis, p) for p in SPRING_BASELINES]
            rows += base_rows
            curve = [(0.0, 0.0)] + [(r["push"], r["end_pct"]) for r in base_rows]
            push, c, s = SPRING_GUARD
            guard = self.spring_run(axis, push, c, s)
            guard["run"] = "guard"
            rows.append(guard)
            b5 = base_rows[0]["end_pct"]
            if guard["end_pct"] > GUARD_TIMES * b5 and guard["end_pct"] - b5 > _pct(GUARD_FLOOR):
                failed.append("the spring pushed away from the center on %s" % axis)
                break
            for kind, runs in (("stiffness", SPRING_STIFF), ("knee", SPRING_KNEE)):
                for push, c, s in runs:
                    r = self.spring_run(axis, push, c, s)
                    r["run"] = kind
                    rows.append(r)
            for r in rows:
                if r["axis"] == axis and r["coefficient"] is not None:
                    eq = _equivalent_push(curve, r["end_pct"])
                    r["equivalent_push"] = eq
                    r["taken"] = None if eq is None else round(r["push"] - eq, 3)
                    r["taken_per_saturation"] = None if eq is None else \
                        round((r["push"] - eq) / r["saturation"], 3)
                elif r["axis"] == axis:
                    r["run"] = "baseline"
        return {"rows": rows, "failed": failed}

    def step_damper(self):
        """The settle time after a push of 15, without and with a damper of saturation 10."""
        self.open()
        out = {}
        for label, damper in (("without", False), ("with", True)):
            self.wait_still()
            if damper:
                self.damper(SLOT_SPRING, "y", DAMPER_COEFFICIENT, DAMPER_SATURATION,
                            limits.MAX_LIFE_MS)
                self.hold(SPRING_LEAD_S)
            p = self.push(DAMPER_PUSH, "y", still=False)
            if damper:                              # live through the settle
                self.damper(SLOT_SPRING, "y", DAMPER_COEFFICIENT, DAMPER_SATURATION,
                            limits.MAX_LIFE_MS)
            d = self.disp(self.hold(SETTLE_S), "y")
            settle = next((i for i in range(len(d)) if all(abs(v) < SETTLE_NEAR for v in d[i:])),
                          None)
            out[label + "_settle_ms"] = None if settle is None else round(settle / len(d) * 1000 *
                                                                          SETTLE_S)
            out[label + "_peak_pct"] = _pct(p["peak"] or 0.0)
            self.hold(GAP_S)
        return out

    def step_life(self):
        self.open()
        t0 = self.clock()
        self.periodic(SLOT_B, "sine", "y", 10, 25, limits.MAX_LIFE_MS)
        end = _vibration_end(self.hold(1.0), self.center[1], t0)
        ok = end is not None and abs(end - limits.MAX_LIFE_MS) <= LIFE_TOL_MS
        return {"end_ms": end, "failed": [] if ok else ["the vibration did not end at 500 ms"]}

    def step_kill(self):
        child = self.child("sine")
        try:
            self.hold(1.0)
            t_kill = self.clock()
            child.kill()
            child.wait(5)
            end = _vibration_end(self.hold(1.0), self.center[1], t_kill)
        finally:
            _end(child)
        ok = end is not None and end <= KILL_LIMIT_MS
        return {"end_after_kill_ms": end,
                "failed": [] if ok else ["the vibration outlived the killed process"]}

    def step_second(self):
        holder = self.child("hold")
        try:
            second = self.child("open", wait_ready=False)
            answer = second.stdout.readline().strip()
            second.wait(30)
        finally:
            _end(holder)
        return {"second_open": answer,
                "failed": [] if answer == "unavailable" else ["a second open was not refused"]}

    def step_after(self):
        info = self.open().info()
        first = self.result["steps"].get("smoke", {}).get("info")
        return {"info": info, "equals_smoke": None if first is None else info == first,
                "failed": ["info() differs from smoke's first reading"]
                if first is not None and info != first else []}

    # -- the gate (R43) ------------------------------------------------------------------------
    def gate(self, name):
        """Before a step but `scale` when this run has no passed scale step: the newest result file
        with a scale step must have it passed and, for a step that opens the SDK here, its `info`
        must equal the base's `info()` now (a read; nothing is sent). A NO_SDK step's force is its
        child's, which checks the info itself (`--expect`). GateRefused otherwise."""
        found = newest_scale(self.out.parent, self.fake, exclude=self.out)
        if found is None:
            raise GateRefused("no scale step on record (run --step scale first)")
        path, step = found
        info = None if name in NO_SDK_STEPS else self.open().info()
        why = gate_word(step, info)
        if why is not None:
            raise GateRefused("%s (%s)" % (why, path.name))
        self.scale, self.gate_file = step, path
        self.torque_rest = dict((step.get("rest") or {}).get("torque_mean") or self.torque_rest)
        self.result["gate"] = path.name

    # -- children ------------------------------------------------------------------------------
    def child(self, what, wait_ready=True):
        cmd = [sys.executable, str(ENTRY), "bench", "--child", what]
        if self.gate_file is not None:
            cmd += ["--expect", str(self.gate_file)]
        if self.fake:
            cmd += ["--fake", "--lock", str(self.out.with_suffix(".lock")),
                    "--trace", str(self.out.with_suffix(".trace"))]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        if wait_ready:
            word = p.stdout.readline().strip()
            if word != "ready":
                _end(p)
                raise BenchStop("the child did not start: %s (%s)" % (what, word or "no answer"))
        return p

    # -- the run -------------------------------------------------------------------------------
    def write(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.out.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.result, indent=1, default=str), encoding="utf-8")
        os.replace(str(tmp), str(self.out))

    def run(self, steps):
        try:
            for name in steps:
                if name != "scale" and self.scale is None:
                    self.gate(name)
                if name in NO_SDK_STEPS:
                    self.close()
                    if self.sdk_loaded or not self.realtime:   # children run in real time
                        self.result["steps"][name] = self.in_fresh_process(name)
                        self.write()
                        self.report(name)
                        if self.result["steps"][name].get("failed"):
                            raise BenchStop("%s failed" % name)
                        continue
                    if self.center is None:
                        self.rest()
                elif self.center is None and name not in ("smoke", "scale"):
                    self.open()
                    self.rest()
                self.result["steps"][name] = step = getattr(self, "step_" + name)()
                self.write()
                if name == "scale" and step.get("passed"):
                    self.scale, self.gate_file = step, self.out
                self.report(name)
                if step.get("failed"):
                    raise BenchStop("%s failed" % name)
            return EXIT_OK
        except GateRefused as e:
            self.result["stopped"] = "refused: %s" % e
            self.say("bench: refused: %s" % e)
            return EXIT_GATE
        except (BenchStop, base.BaseError) as e:
            self.result["stopped"] = "%s: %s" % (type(e).__name__, e)
            self.say("bench: stopped: %s" % self.result["stopped"])
            return EXIT_FAIL
        finally:
            try:
                if self.base is not None and self.sent_any:
                    self.stop_all()
            except base.BaseError:
                pass
            self.close()
            self.write()
            if self.fake:
                for suffix in (".lock", ".trace"):
                    try:
                        self.out.with_suffix(suffix).unlink()
                    except OSError:
                        pass

    def in_fresh_process(self, name):
        """A NO_SDK step in a new process that never loads the SDK; its results file is read back.
        That process runs the gate itself: it finds this run's file, whose scale step passed."""
        out = self.out.with_name(self.out.stem + "-" + name + ".json")
        cmd = [sys.executable, str(ENTRY), "bench", "--step", name, "--out", str(out)]
        if self.fake:
            cmd.append("--fake")
        code = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            r = json.loads(out.read_text(encoding="utf-8"))
            step = r["steps"][name]
        except (OSError, ValueError, KeyError):
            step = {"failed": ["the step's own process wrote no result (exit %d)" % code]}
        return step

    def report(self, name):
        r = self.result["steps"][name]
        if name == "scale":
            if r.get("passed"):
                self.say("scale: passed, found %s, E y %s x %s" % (r.get("found"), r["E"]["y"],
                                                                  r["E"]["x"]))
            else:
                self.say("scale: FAILED %s" % r.get("failed_rule"))
            return
        brief = {k: v for k, v in r.items() if k not in ("rows", "info", "info_after_start",
                                                         "info_end", "rest")}
        self.say("%s: %s %s" % (name, "FAILED" if r.get("failed") else "ok",
                                json.dumps(brief, default=str)))


def _pp(samples, i):
    vals = [s[i] for s in samples]
    return max(vals) - min(vals) if vals else 0.0


def _pp_rest(rest, axis):
    return rest["noise_pp_pct"][axis] / 100.0


def _median(values):
    return statistics.median(values) if values else None


def _shake(axis, magnitude, period, d):
    return {"axis": axis, "magnitude": magnitude, "period_ms": period,
            "pp_pct": _pct(max(d) - min(d)) if d else None,
            "mean_pct": _pct(sum(d) / len(d)) if d else None}


def _period_ms(points):
    """The median time, in ms, between upward crossings of the mean of [(t, v)], with a
    hysteresis of a quarter of the peak to peak (the HID's 0.1 % steps); None below 3 crossings."""
    if len(points) < 4:
        return None
    vals = [v for _, v in points]
    m, h = sum(vals) / len(vals), (max(vals) - min(vals)) / 4.0
    armed, ups = False, []
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if v1 < m - h:
            armed = True
        elif armed and v0 < m <= v1:
            ups.append(t0 + (t1 - t0) * (m - v0) / (v1 - v0))
            armed = False
    gaps = [b - a for a, b in zip(ups, ups[1:])]
    return round(1000 * statistics.median(gaps), 1) if len(gaps) >= 2 else None


def _equivalent_push(curve, disp_pct):
    """The baseline push that moves the stick as far as `disp_pct`, by a straight line between the
    baselines [(push, displacement %)] with 0 at 0; None when the baselines do not rise or the
    largest moved less than 0.5 % of travel ("not measurable", the breakout force)."""
    if curve[-1][1] < _pct(MOVED) or any(b[1] <= a[1] for a, b in zip(curve, curve[1:])):
        return None
    for (p0, d0), (p1, d1) in zip(curve, curve[1:]):
        if disp_pct <= d1:
            return round(p0 + (p1 - p0) * (disp_pct - d0) / (d1 - d0), 3)
    (p0, d0), (p1, d1) = curve[-2], curve[-1]
    return round(p0 + (p1 - p0) * (disp_pct - d0) / (d1 - d0), 3)


def _scale_e(rows, noise):
    """(E, None) for one axis's values, or (None, why not)."""
    from .moza import FULL_TORQUE
    q = [r for r in rows if r["square"]["torque"] is not None
         and r["square"]["torque"] >= E_NOISE_TIMES * noise]
    if len(q) < E_MIN_VALUES:
        return None, "fewer than %d values at 5 x the torque's rest noise" % E_MIN_VALUES
    if any(r["square"]["reads"] < E_MIN_READS for r in q):
        return None, "a value had fewer than %d torque reads in its window" % E_MIN_READS
    ts = [r["square"]["torque"] for r in q]
    if any(b <= a for a, b in zip(ts, ts[1:])):
        return None, "the square torques do not rise with the value"
    sxy = sum(r["raw"] * r["square"]["torque"] / FULL_TORQUE for r in q)
    sxx = sum(r["raw"] ** 2 for r in q)
    if sxy <= 0:
        return None, "no torque"
    return round(sxx / sxy), None


def _scale_checks(out, noise):
    """The end checks of the scale step (axis, sign, mean, period), and E, `found` and
    `strength_scales_sdk` written into `out`. The first failing check's words, or None."""
    vals = out["values"]
    by = {a: [v for v in vals if v["axis"] == a] for a in SCALE_AXES}
    out["push_positive_moves"], out["first_moving_pct"], out["period_ms"] = {}, {}, {}
    out["E"], out["E_note"] = {}, {}
    why = None
    for axis in SCALE_AXES:
        rows = by[axis]
        if not rows or rows[-1]["pct"] != SCALE_PCT[-1]:
            return "25 % was not reached on %s" % axis
        top = rows[-1]
        cmd, oth = abs(top["push"]["end"] or 0), abs(top["push"]["other"] or 0)
        if max(cmd, oth) >= MOVED:
            if cmd < AXIS_RATIO * oth:
                why = why or "axis: at 25 %% the push on %s moved the other axis %s, itself %s" \
                    % (axis, oth, cmd)
        else:
            tq, to = top["square"]["torque"] or 0, top["square"]["torque_other"] or 0
            if tq < E_NOISE_TIMES * noise or tq == 0:
                why = why or "axis: no response on %s" % axis
            elif tq < AXIS_RATIO * to:
                why = why or "axis: at 25 %% the square torque on %s is %s, the other's %s" \
                    % (axis, tq, to)
        moving = [r for r in rows if abs(r["push"]["end"] or 0) > MOVED]
        signs = {r["push"]["end"] > 0 for r in moving}
        if len(signs) > 1:
            why = why or "sign: a positive push moved %s both ways" % axis
        out["push_positive_moves"][axis] = None if not signs else ("+" if signs.pop() else "-")
        out["first_moving_pct"][axis] = next((r["pct"] for r in rows
                                              if abs(r["push"]["end"] or 0) >= MOVED), None)
        bad = [r["pct"] for r in rows if abs(r["square"]["mean"] or 0) > SCALE_MEAN]
        if bad:
            why = why or "mean: the square leaned on %s at %s %%" % (axis, bad[0])
        shaking = [r for r in rows if (r["square"]["pp"] or 0) > PERIOD_PP]
        period = shaking[-1]["square"]["period_ms"] if shaking else None
        out["period_ms"][axis] = "not measured" if period is None else period
        if period is not None and not PERIOD_RANGE_MS[0] <= period <= PERIOD_RANGE_MS[1]:
            why = why or "period: %s ms on %s at %s %%" % (period, axis, shaking[-1]["pct"])
        out["E"][axis], out["E_note"][axis] = _scale_e(rows, noise)
    ey, ex = out["E"]["y"], out["E"]["x"]
    out["found"] = "not known"
    if ey is not None and ex is not None and abs(ey - ex) <= E_AXES_APART * min(ey, ex):
        for word, low, high in E_BANDS:
            if low <= ey <= high and low <= ex <= high:
                out["found"] = word
    elif ey is not None and ex is not None:
        out["E_note"]["both"] = "E on the two axes differs by more than 25 % of the smaller"
    strength = out["info"].get("strength") if isinstance(out.get("info"), dict) else None
    out["strength_scales_sdk"] = None
    if out["found"] != "not known" and isinstance(strength, (int, float)) and \
            not isinstance(strength, bool) and 0 < strength / 100.0 < STRENGTH_UNDER:
        scale, s = int(out["found"]), strength / 100.0
        if all(abs(e - scale / s) <= STRENGTH_TOL * scale / s for e in (ey, ex)):
            out["strength_scales_sdk"] = True
        elif all(abs(e - scale) <= STRENGTH_TOL * scale for e in (ey, ex)):
            out["strength_scales_sdk"] = False
    return why


def _vibration_end(samples, center, t0, floor=0.002):
    """Ms from t0 to the last sample more than `floor` (0.2 % of travel, twice the HID reading's
    0.1 % step) from the center on y, or None when none was."""
    end = None
    for s in samples:
        if abs(s[2] - center) > floor:
            end = s[0]
    return None if end is None else round((end - t0) * 1000)


def _end(p):
    if p.poll() is None:
        p.kill()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        pass


# -- the children --------------------------------------------------------------------------------

def run_child(what, fake, lock=None, trace=None, expect=None, out=None):
    """`--child sine|hold|open`: hold the base for the parent (sine: a refreshed sine). A child
    that sends force (sine) or holds the base for one (hold) first checks the gate against the
    result file `expect` names, with the base's info() now, and answers "refused" otherwise. Its
    answers go to `out` (default: this process's standard output, kept ours under quiet())."""
    if out is None:
        out = os.fdopen(os.dup(1), "w", buffering=1)
    b = FakeBenchBase(time.monotonic, lock=lock, trace=trace) if fake else _real_base()
    try:
        b.open()
    except base.BaseUnavailable:
        out.write("unavailable\n")
        return EXIT_FAIL
    try:
        if what == "open":
            out.write("opened\n")
            return EXIT_OK
        why = "no result file named" if expect is None else _expected(expect, fake, b.info())
        if why is not None:
            out.write("refused\n")
            return EXIT_GATE
        wave, axis, magnitude, period = CHILD_SINE
        if what == "sine":
            b.periodic(SLOT_B, wave, axis, magnitude, period, limits.MAX_LIFE_MS)
        out.write("ready\n")
        while True:                                     # until the parent kills this process
            time.sleep(limits.REFRESH_S)
            if what == "sine":
                b.periodic(SLOT_B, wave, axis, magnitude, period, limits.MAX_LIFE_MS)
    finally:
        b.close()


def _expected(path, fake, info):
    try:
        r = json.loads(Path(path).read_text(encoding="utf-8"))
        step = r["steps"]["scale"]
    except (OSError, ValueError, KeyError, TypeError):
        return "no scale step in the result file"
    if r.get("fake") is not fake:
        return "the result file is of the other kind"
    return gate_word(step, info)


def _real_base():
    from .moza import BenchBase
    return BenchBase()


# -- the command ---------------------------------------------------------------------------------

def register(subparsers):
    p = subparsers.add_parser("bench", help="the hands-off bench runs")
    p.add_argument("--step", choices=STEPS)
    p.add_argument("--fake", action="store_true", help="FakeBase and a simulated stick (tests)")
    p.add_argument("--out", help="the results file (default ffb/data/bench/bench-<stamp>.json)")
    p.add_argument("--child", choices=("sine", "hold", "open"), help="(internal) hold the base")
    p.add_argument("--expect", help="(internal) the result file whose scale step opens the gate")
    p.add_argument("--lock", help="(internal, --fake) the fake base's hold")
    p.add_argument("--trace", help="(internal, --fake) the child's effects' ends")
    p.set_defaults(func=cmd_bench)


def cmd_bench(args):
    if args.child:
        return run_child(args.child, args.fake, args.lock, args.trace,
                         getattr(args, "expect", None))
    if not args.fake:
        missing = scales_missing()
        if missing:
            print("bench: refused, a full scale is not set: %s (plan section 4.5 sets each; "
                  "ffb/BENCH.md quotes the sources)." % ", ".join(missing))
            return EXIT_SCALE
        from .probe import GAME_PROCESS, process_names
        if GAME_PROCESS in process_names():
            print("bench: refused, the game is running")
            return EXIT_FAIL
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = Path(args.out) if args.out else DATA / ("bench-%s.json" % stamp)
    steps = (args.step,) if args.step else STEPS
    say_out = os.fdopen(os.dup(1), "w", buffering=1)    # stdout stays ours under the SDK's quiet()
    if args.fake:
        real_time = steps[0] in NO_SDK_STEPS and len(steps) == 1
        clock = SimClock()
        clock_fn, sleep = (time.monotonic, time.sleep) if real_time else (clock, clock.sleep)
        trace = out.with_suffix(".trace")
        holder = {}

        def make():
            holder["b"] = FakeBenchBase(clock_fn)
            stick.fake = holder["b"]
            return holder["b"]
        stick = SimStick(clock_fn, trace=trace if real_time else None)
        bench = Bench(make, stick, clock_fn, sleep, out, fake=True,
                      say=lambda s: say_out.write(s + "\n"), realtime=real_time)
    else:
        stick = HidStick()
        bench = Bench(_real_base, stick, time.monotonic, time.sleep, out,
                      say=lambda s: say_out.write(s + "\n"))
    try:
        code = bench.run(steps)
    finally:
        if hasattr(stick, "close"):
            stick.close()
    say_out.write("bench: %s, results in %s\n" % ({EXIT_OK: "done", EXIT_GATE: "refused"}.get(
        code, "stopped"), out.name))
    return code
