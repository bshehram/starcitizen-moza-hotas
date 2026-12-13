"""`python ffb/scffb.py bench [--step NAME] [--fake]`: the hands-off bench (plan T693 stage M2).

It plays effects on the AB6 and measures the stick's position over HID, with nothing touching the
stick, the game closed and MOZA Cockpit running. Every command passes `base.check_command` (25 % cap,
500 ms) in `moza.BenchBase`, the one class with a constant push and a damper (R4: only this module
names it). Each step writes its numbers to `ffb/data/bench/bench-<stamp>.json`.

- **Steps** (`STEPS`, in order; no `--step` runs them all): smoke, rest, periodic, bursts, push,
  spring, damper, life, kill, second, after. `smoke` fails, and the bench stops with exit 1, when a
  parameter of `info()` differs, the three pushes differ by more than 10 % of the first (or the first
  does not move the stick), or the stick does not come back within 1 % of travel of its first rest.
- **The bench's own stop:** the stick more than 30 % of travel from its resting center, or no new
  HID report for 200 ms: `stop_all`, close, write what it has, exit 1.
- **The full scales:** while any of `moza.FULL_SCALE` or `moza.PERIOD_RAW_PER_MS` is None the bench
  loads nothing and exits 6, naming what it waits for (MOZA's documents state none of them, T700).
- **`kill` and `second`** never load the SDK in the process that measures (a second SDK client sees
  no devices [ref: plan F8]): their children hold the base (`--child`), and when this process has
  loaded the SDK already it runs them in a fresh process of its own.
- **`--fake`:** every step on `FakeBenchBase` (`base.FakeBase` with the push and the damper) and a
  simulated stick, on a simulated clock (the children's steps in real time): for the tests.
- Position is 0 to 1 per axis (`riginput.HidBackend.axis_value`); every number written is percent of
  travel from the resting center. Exit codes: 0 every step passed, 1 a step failed or the bench
  stopped, 2 usage, 6 a full scale is not set.
"""
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

from . import base, limits

STEPS = ("smoke", "rest", "periodic", "bursts", "push", "spring", "damper", "life", "kill",
         "second", "after")
NO_SDK_STEPS = ("kill", "second")          # the measuring process holds only the HID reader
DATA = Path(__file__).resolve().parent.parent / "data" / "bench"
ENTRY = Path(__file__).resolve().parent.parent / "scffb.py"
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_SCALE = 0, 1, 2, 6

MAX_EXCURSION = 0.30            # of travel from the resting center: the bench's own stop
HID_SILENCE_S = 0.2             # no new report for this long: the bench's own stop
POLL_S = 0.001                  # the HID poll; a new report is a sample (at least 200 a second)
MIN_RATE_HZ = 200
SMOKE_SPREAD = 0.10             # the three pushes within 10 % of the first
SMOKE_RETURN = 0.01             # back within 1 % of travel of the first rest
MIN_PUSH = 0.002                # the first push must move the stick at least 0.2 % of travel
MEAN_LIMIT_PCT = 0.5            # a periodic effect's mean displacement, percent of travel (R4)
LIFE_TOL_MS, KILL_LIMIT_MS = 50, limits.MAX_LIFE_MS + 100
REST_S, GAP_S = 1.0, 0.3
SLOT_A, SLOT_B, SLOT_SPRING = 1, 2, 7
BURSTS = {"gear": ("square", "y", 15, 50, 100), "vtol": ("square", "x", 15, 50, 100),
          "touchdown": ("square", "y", 20, 60, 120), "countermeasure": ("square", "y", 18, 60, 60)}
SPRING_RUNS = ((0, 10), (50, 10), (100, 10), (100, 20))       # (coefficient, saturation)
CHILD_SINE = ("sine", "y", 10, 25)                             # the kill step's refreshed sine


class BenchStop(Exception):
    """The bench's own stop, or a step that failed: stop_all, close, write, exit 1."""


def scales_missing():
    """The full scales the bench waits for, by name ([] when every one is set)."""
    from . import moza
    out = ["moza.FULL_SCALE[%r]" % k for k, v in sorted(moza.FULL_SCALE.items()) if v is None]
    if moza.PERIOD_RAW_PER_MS is None:
        out.append("moza.PERIOD_RAW_PER_MS")
    return out


# -- the stand-ins for --fake ---------------------------------------------------------------------

class SimClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeBenchBase(base.FakeBase):
    """FakeBase with the bench's push and damper, under the same refusals as moza.BenchBase. With
    `lock`, open() holds that file exclusively (a second holder is BaseUnavailable, as plan F8 says
    a second SDK program is); with `trace`, every effect's end is appended to it (the kill step)."""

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


class SimStick:
    """A stick for --fake: a push of p % moves it p x 0.2 % of travel, less by an added spring; a
    periodic effect of m % shakes it +-m x 0.08 % around the center; a little noise. `trace`: the
    effects' ends a child wrote (the kill step), shaking the stick while one is live."""

    def __init__(self, clock, fake=None, trace=None, center=(0.5, 0.5)):
        self.clock, self.fake, self.trace, self.center = clock, fake, trace, center
        self.bump = None                    # a test sets (axis, travel) to move the stick

    def poll(self):
        t = self.clock()
        pos = {"x": self.center[0], "y": self.center[1]}
        live = self.fake.live(t).values() if self.fake is not None and self.fake.opened else ()
        springs = {e.axis: e for e in live if e.kind == "spring"}
        for e in live:
            if e.kind == "constant":
                s = springs.get(e.axis)
                stiff = 1 + (3 * s.coefficient / 100.0 * s.magnitude / 10.0 if s else 0)
                pos[e.axis] += e.magnitude * 0.002 / stiff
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


class Bench:
    """The steps, on one base maker and one stick. `make_base()` gives a closed base; the bench
    opens it for the steps that need it and closes it before those that must not load the SDK."""

    def __init__(self, make_base, stick, clock, sleep, out, fake=False, say=print, realtime=True):
        self.make_base, self.stick, self.clock, self.sleep = make_base, stick, clock, sleep
        self.out, self.fake, self.say, self.realtime = out, fake, say, realtime
        self.base, self.sdk_loaded, self.center = None, False, None
        self.result = {"stamp": out.stem.replace("bench-", ""), "fake": fake, "steps": {},
                       "stopped": None}

    # -- the base and the stick -------------------------------------------------------------
    def open(self):
        if self.base is None:
            self.base = self.make_base()
            self.sdk_loaded = self.sdk_loaded or not self.fake
            self.base.open()
        return self.base

    def close(self):
        b, self.base = self.base, None
        if b is not None:
            b.close()

    def hold(self, seconds):
        """Samples for `seconds`: [(t, x, y)]. The bench's own stop on an excursion or HID silence."""
        start = last = self.clock()
        out = []
        while self.clock() - start < seconds:
            s = self.stick.poll()
            now = self.clock()
            if s is None:
                if now - last > HID_SILENCE_S:
                    raise BenchStop("no HID report for %d ms" % round(HID_SILENCE_S * 1000))
            else:
                last = now
                out.append(s)
                if self.center is not None and (abs(s[1] - self.center[0]) > MAX_EXCURSION or
                                                abs(s[2] - self.center[1]) > MAX_EXCURSION):
                    raise BenchStop("the stick passed %d %% of travel from the center"
                                    % round(MAX_EXCURSION * 100))
            self.sleep(POLL_S)
        return out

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

    def disp(self, samples, axis):
        """Displacements from the center on one axis, as fractions of travel."""
        i, c = (1, self.center[0]) if axis == "x" else (2, self.center[1])
        return [s[i] - c for s in samples]

    def play_hold(self, send, seconds, axis):
        send()
        d = self.disp(self.hold(seconds), axis)
        self.hold(GAP_S)
        return d

    # -- the steps ----------------------------------------------------------------------------
    def step_smoke(self):
        b = self.open()
        info0 = b.info()
        rest0 = self.rest()
        if hasattr(b, "start_ffb"):
            b.start_ffb()               # MOZA's session start (guide section 4)
        info1 = b.info()
        pushes = [self.push_peak(10, "y")]
        d = self.play_hold(lambda: b.periodic(SLOT_B, "sine", "y", 5, 25, 200), 0.2, "y")
        b.stop_all()
        pushes.append(self.push_peak(10, "y"))
        self.close()
        b = self.open()
        pushes.append(self.push_peak(10, "y"))
        info2 = self.base.info()
        back = self.rest(0.5)
        out = {"info": info0, "info_after_start": info1, "info_end": info2, "rest": rest0,
               "push_pct": [_pct(p) for p in pushes], "sine_pp_pct": _pct(max(d) - min(d)),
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

    def push_peak(self, magnitude, axis, duration_ms=300):
        d = self.play_hold(lambda: self.base.constant(SLOT_A, axis, magnitude, duration_ms),
                           duration_ms / 1000.0, axis)
        return max(abs(v) for v in d) if d else 0.0

    def step_rest(self):
        self.open()
        return self.rest(2.0)

    def step_periodic(self):
        b = self.open()
        rows = []
        for axis in ("x", "y"):
            for magnitude in (5, 10, 15, 20, 25):
                for period in (15, 25, 50, 70, 100):
                    d = self.play_hold(lambda: b.periodic(SLOT_B, "sine", axis, magnitude, period,
                                                          400), 0.4, axis)
                    rows.append(_shake(axis, magnitude, period, d))
        bad = [r for r in rows if abs(r["mean_pct"]) > MEAN_LIMIT_PCT]
        return {"rows": rows, "failed": ["%d periodic means above %s %% of travel"
                                         % (len(bad), MEAN_LIMIT_PCT)] if bad else []}

    def step_bursts(self):
        b = self.open()
        rows = []
        for name, (wave, axis, magnitude, period, duration) in BURSTS.items():
            d = self.play_hold(lambda: b.periodic(SLOT_B, wave, axis, magnitude, period, duration),
                               0.4, axis)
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
                    rows.append({"axis": axis, "magnitude": sign * magnitude,
                                 "peak_pct": _pct(self.push_peak(sign * magnitude, axis))})
        return {"rows": rows}

    def step_spring(self):
        b = self.open()
        rows = []
        for coefficient, saturation in SPRING_RUNS:
            b.spring(SLOT_SPRING, "y", coefficient, saturation, 500)
            self.hold(0.1)
            rows.append({"coefficient": coefficient, "saturation": saturation,
                         "peak_pct": _pct(self.push_peak(25, "y"))})
        free = rows[0]["peak_pct"] or None
        for r in rows:
            r["ratio_to_free"] = round(free / r["peak_pct"], 3) if free and r["peak_pct"] else None
        return {"rows": rows, "saturated_at_10": rows[2]["peak_pct"] > rows[3]["peak_pct"] * 1.05}

    def step_damper(self):
        b = self.open()
        out = {}
        for label, damper in (("without", False), ("with", True)):
            if damper:
                b.damper(SLOT_SPRING, "y", 100, 15, 500)
            b.constant(SLOT_A, "y", 10, 300)
            self.hold(0.3)
            d = self.disp(self.hold(0.6), "y")
            settle = next((i for i in range(len(d)) if all(abs(v) < 0.005 for v in d[i:])), None)
            out[label + "_settle_ms"] = None if settle is None else round(settle / len(d) * 600)
        return out

    def step_life(self):
        b = self.open()
        t0 = self.clock()
        b.periodic(SLOT_B, "sine", "y", 10, 25, limits.MAX_LIFE_MS)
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

    # -- children ------------------------------------------------------------------------------
    def child(self, what, wait_ready=True):
        cmd = [sys.executable, str(ENTRY), "bench", "--child", what]
        if self.fake:
            cmd += ["--fake", "--lock", str(self.out.with_suffix(".lock")),
                    "--trace", str(self.out.with_suffix(".trace"))]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        if wait_ready and p.stdout.readline().strip() != "ready":
            _end(p)
            raise BenchStop("the child did not start: %s" % what)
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
                if name in NO_SDK_STEPS:
                    self.close()
                    if self.sdk_loaded or not self.realtime:   # children run in real time
                        self.result["steps"][name] = self.in_fresh_process(name)
                        self.report(name)
                        continue
                    if self.center is None:
                        self.rest()
                elif self.center is None and name != "smoke":
                    self.open()
                    self.rest()
                self.result["steps"][name] = getattr(self, "step_" + name)()
                self.write()
                self.report(name)
                if self.result["steps"][name].get("failed"):
                    raise BenchStop("%s failed" % name)
            return EXIT_OK
        except (BenchStop, base.BaseError) as e:
            self.result["stopped"] = "%s: %s" % (type(e).__name__, e)
            self.say("bench: stopped: %s" % self.result["stopped"])
            return EXIT_FAIL
        finally:
            try:
                if self.base is not None:
                    self.base.stop_all()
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
        """A NO_SDK step in a new process that never loads the SDK; its results file is read back."""
        out = self.out.with_name(self.out.stem + "-" + name + ".json")
        cmd = [sys.executable, str(ENTRY), "bench", "--step", name, "--out", str(out)]
        if self.fake:
            cmd.append("--fake")
        code = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            step = json.loads(out.read_text(encoding="utf-8"))["steps"][name]
        except (OSError, ValueError, KeyError):
            step = {"failed": ["the step's own process wrote no result (exit %d)" % code]}
        return step

    def report(self, name):
        r = self.result["steps"][name]
        brief = {k: v for k, v in r.items() if k not in ("rows", "info", "info_after_start",
                                                         "info_end", "rest")}
        self.say("%s: %s %s" % (name, "FAILED" if r.get("failed") else "ok",
                                json.dumps(brief, default=str)))


def _pp(samples, i):
    vals = [s[i] for s in samples]
    return max(vals) - min(vals) if vals else 0.0


def _shake(axis, magnitude, period, d):
    return {"axis": axis, "magnitude": magnitude, "period_ms": period,
            "pp_pct": _pct(max(d) - min(d)) if d else None,
            "mean_pct": _pct(sum(d) / len(d)) if d else None}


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

def run_child(what, fake, lock=None, trace=None):
    """`--child sine|hold|open`: hold the base for the parent (sine: a refreshed sine)."""
    out = os.fdopen(os.dup(1), "w", buffering=1)        # stdout stays ours under the SDK's quiet()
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
    p.add_argument("--lock", help="(internal, --fake) the fake base's hold")
    p.add_argument("--trace", help="(internal, --fake) the child's effects' ends")
    p.set_defaults(func=cmd_bench)


def cmd_bench(args):
    if args.child:
        return run_child(args.child, args.fake, args.lock, args.trace)
    if not args.fake:
        missing = scales_missing()
        if missing:
            print("bench: refused, a full scale is not set: %s. MOZA's documents state none; an "
                  "Architect sets each from a cited source (ffb/BENCH.md)." % ", ".join(missing))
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
    say_out.write("bench: %s, results in %s\n" % ("done" if code == EXIT_OK else "stopped",
                                                 out.name))
    return code
