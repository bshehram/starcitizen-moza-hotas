"""Shared helpers for the ffb tests, and the tests' fence (R19).

Importing this sets SCFFB_TEST=1 (the service's own modules then load and fetch nothing real and
take only stand-in sources) and SCDASH_TEST_NO_GAME=1 (the imported dashboard HID backend finds
nothing), in this process and every process a test starts; and puts ffb/ on sys.path so that
`import scffb` finds the package. Import it before anything from scffb.

It also names the machine's hold file for the tests (plan 13.18 L7, R80): unless SCFFB_HOLD is
already set (and not empty), it is set to `hold.lock` in a temporary folder of this process, made
before `scffb` is imported and removed at the process's exit, so no test takes or meets the hold a
running service or bench holds. Processes a test starts inherit it.

`run(stream, ...)` drives a fixture's (time, snapshot) stream through the model, the effects and
the governor onto a FakeBase, one tick every TICK_S on a steppable clock.
"""
import atexit
import contextlib
import os
import shutil
import sys
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path
from unittest import mock

os.environ["SCFFB_TEST"] = "1"
os.environ["SCDASH_TEST_NO_GAME"] = "1"
if not os.environ.get("SCFFB_HOLD"):
    HOLD_DIR = tempfile.mkdtemp(prefix="scffb-hold-")
    atexit.register(shutil.rmtree, HOLD_DIR, True)
    os.environ["SCFFB_HOLD"] = os.path.join(HOLD_DIR, "hold.lock")
else:
    HOLD_DIR = None                     # named by whoever started this process

TESTS = Path(__file__).resolve().parent
FFB = TESTS.parent
PACKAGE = FFB / "scffb"
if str(FFB) not in sys.path:
    sys.path.insert(0, str(FFB))

from scffb import base, effects, governor, limits, model, settings  # noqa: E402

# THE PINS OF THE USER'S TWO CAPS: the tests' one copy of them, in percent of full torque, written out
# here so that a changed constant fails a test (test_fence, test_moza_effects). A new cap changes this
# line with the code's numbers (ffb/CLAUDE.md, "Changing the two caps") and no other test: what a test
# expects at the shipped caps it works out from these, and a test of a rule, or one whose figures were
# worked out by hand at other caps, runs at those (`at_caps`).
CAP, SIZE = 30.0, 20.0                  # limits.HARD_CAP_PCT and limits.SIZE_PCT (Dec 19, 2026, 11:37 AM)
SPRING_CAP = min(25.0, SIZE * 5 / 9)    # the cap of the spring we add: the same share of every size


def raw_of(pct):
    """A percent of full torque in the SDK's raw units at the measured 32767: the tests' own sum."""
    return int(round(pct * 32767 / 100))


def at_caps(cap, spring_cap=SPRING_CAP):
    """A context manager: the hard ceiling at `cap` % and our spring's cap at `spring_cap` % (the
    shipped one if not given), with everything that moves with them (the raw ceilings in moza.py, and
    the bench's own limits that a ceiling under 25 % lowers), here and in every Python process started
    meanwhile (child_caps/sitecustomize.py). The effects' sizes stay as shipped."""
    from scffb import bench, moza
    grip = min(25.0, cap)
    stack = contextlib.ExitStack()
    for module, name, value in (
            (limits, "HARD_CAP_PCT", float(cap)), (limits, "SPRING_CAP_PCT", spring_cap),
            (moza, "RAW_CEILING", raw_of(cap)), (moza, "SATURATION_CEILING", raw_of(spring_cap)),
            (moza, "BENCH_SATURATION_CEILING", min(8192, raw_of(cap))),
            (bench, "GRIP_CAP_PCT", grip), (bench, "GRIP_PRED_MAX", grip * 1.02),
            (bench, "GRIP_TRIP_PCT", grip * 1.1), (bench, "DAMPER_PUSH", min(11.0, cap - 10.0))):
        stack.enter_context(mock.patch.object(module, name, value))
    path = os.pathsep.join(p for p in (str(TESTS / "child_caps"), os.environ.get("PYTHONPATH")) if p)
    stack.enter_context(mock.patch.dict(os.environ, {
        "PYTHONPATH": path, "SCFFB_TEST_CAPS": "%r,%r" % (float(cap), float(spring_cap))}))
    return stack


def module_at(cap, spring_cap=SPRING_CAP):
    """In a test module's `setUpModule`: every test of the module runs at those caps (`at_caps`)."""
    unittest.addModuleCleanup(at_caps(cap, spring_cap).close)


# The plan's values (section 5.4, and 13.4 for SLOTS), written out here so that a changed constant
# fails a test rather than moving the tests' expectations with it. The caps are the pins above. The
# user's values of Dec 13: no rig mute (about 6:26 PM); and of Dec 14, about 4:30 PM: the gate's seat
# roles, a pilot's seat or a crew seat ("i dont want it disabled via the rig ... id ratgher keep it on").
PLAN_LIMITS = {"HARD_CAP_PCT": CAP, "SIZE_PCT": SIZE, "MAX_LIFE_MS": 500, "REFRESH_S": 0.2, "FRESH_S": 0.3,
               "TICK_S": 0.05, "IDLE_S": 10, "RETRY_S": 10, "MAX_CMDS_PER_S": 60,
               "SPRING_CAP_PCT": SPRING_CAP, "SEAT_ROLES": ("PILOT", "CREW"),
               "SLOTS": (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20,
                         21, 22, 23, 24),
               "PERIOD_MS": (10, 200),
               "STIFF_SLEW_PCT_PER_S": 40, "SETTLE_S": 0.5, "FAULT_LATCH": 10,
               "KNOB_DETENTS": (17, 18, 19, 20, 21), "MUTED_DETENTS": (),
               "SWITCH": None}

ON = governor.Flags(switch=None, knob=17, front=True, waiting="")   # every flag that allows play
SLOT_EFFECT = {v: k for k, v in effects.SLOT.items()}
SLOT_EFFECT.update({s: "stiffness" for s in effects.STIFF_SLOTS.values()})


class Clock:
    """A clock a test steps: `clock()` is the time."""

    def __init__(self, t=0.0):
        self.t = float(t)

    def __call__(self):
        return self.t

    def set(self, t):
        self.t = float(t)

    def step(self, dt):
        self.t += dt


Run = namedtuple("Run", "clock base governor model results")


def run(stream, flags=ON, flags_at=None, cfg=None, state=None, wanted=None, tail=1.0,
        reader_stale_s=None, fake=None):
    """Tick every TICK_S from the stream's first snapshot to its last plus `tail` s.

    At each tick the newest snapshot not after now is read (the model sees the same object until a
    newer one, as from the reader), with age = now - its time; with `reader_stale_s` set, an older
    one is handed over as None, as the reader's `latest()` does. `flags_at(now)` overrides `flags`.
    `results` is a list of (now, Result, Inputs)."""
    snaps = list(stream)
    clock = Clock(snaps[0][0] if snaps else 0.0)
    fake = fake if fake is not None else base.FakeBase(clock)
    fake.clock = clock
    if not fake.opened:
        fake.open()
    gov = governor.Governor(fake, clock, state=state, wanted=wanted)
    reader = model.Model()
    start, end = clock(), (snaps[-1][0] if snaps else 0.0) + tail
    results, i, newest, k = [], 0, None, 0
    while True:
        now = round(start + k * limits.TICK_S, 9)
        if now > end + 1e-9:
            break
        clock.set(now)
        while i < len(snaps) and snaps[i][0] <= now + 1e-9:
            newest = snaps[i]
            i += 1
        inputs = age = None
        if newest is not None:
            age = now - newest[0]
            if reader_stale_s is None or age <= reader_stale_s:
                inputs = reader.read(newest[1], newest[0])
        f = flags_at(now) if flags_at is not None else flags
        results.append((now, gov.tick(inputs, age, f, cfg), inputs))
        k += 1
    return Run(clock, fake, gov, reader, results)


def effect_calls(fake, effect, method=None, outcome="ok"):
    """The FakeBase's calls of one effect (by its slot): periodic or spring, and stop."""
    out = []
    for c in fake.calls:
        if c.outcome != outcome or c.method in ("open", "info", "torque", "stop_all", "close"):
            continue
        if SLOT_EFFECT.get(c.args[0]) == effect and (method is None or c.method == method):
            out.append(c)
    return out


def sends(fake, outcome="ok"):
    """Every periodic and spring call."""
    return [c for c in fake.calls if c.method in ("periodic", "spring") and c.outcome == outcome]


def cfg(**changes):
    """Settings: the defaults with `master`, `enabled`, or `<effect>=(on, strength)` changed."""
    obj = settings.to_obj(settings.DEFAULTS)
    for key, value in changes.items():
        if key in obj:
            obj[key] = value
        else:
            obj["effects"][key] = {"on": value[0], "strength": value[1]}
    return settings.from_obj(obj)


def stub(fn):
    """A `wanted` stand-in from fn(inputs) -> commands, called once per new snapshot; read again
    for the same snapshot it repeats only the continuous ones, as effects.wanted does."""
    memo = {}

    def wanted(inputs, previous, state, cfg_):
        if memo.get("seq") == inputs.seq:
            return [c for c in memo["out"] if c.continuous]
        memo["seq"], memo["out"] = inputs.seq, list(fn(inputs))
        return memo["out"]
    return wanted


def command(effect, slot, axis, magnitude, continuous=False, gap=None, kind="periodic",
            coefficient=None, duration=None):
    """A Command for the stand-in `wanted` functions."""
    if kind == "spring":
        return effects.Command(effect, slot, "spring", None, axis, magnitude, None,
                               limits.MAX_LIFE_MS, coefficient, True, None, "g_force")
    return effects.Command(effect, slot, "periodic", "sine", axis, magnitude, 50,
                           duration or (limits.MAX_LIFE_MS if continuous else 100), None,
                           continuous, gap, effect)
