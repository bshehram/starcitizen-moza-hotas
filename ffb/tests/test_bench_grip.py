"""The bench's `grip` step (plan T693 section 13.22, R113 to R120, R123 to R125): hands on, run only by
name. Every run here is --fake on the simulated clock, with FakeHand moving the stick and HeldTorque
reading the torque with a hand on (the G-A brief's fakes); no test opens a device or reads real HID
(the fence of scffb_testlib). R120's tests on BenchBase are in test_moza_effects.py, and the text
rules of R120 and R125 in test_fence.py."""
import argparse
import io
import json
import re
import subprocess
import sys
import unittest
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence; puts ffb/ on sys.path)
from scffb import base, bench, limits, moza
from test_bench import PASSED, Tmp

EFFECT_CALLS = ("spring_raw", "spring", "periodic", "constant", "damper", "stop", "stop_all")
FT = moza.FULL_TORQUE


def renderings():
    """Every line GRIP_WORDS can render."""
    out = {bench.grip_words(k) for k in bench.GRIP_WORDS if k not in ("move", "waiting", "count")}
    out |= {bench.grip_words(k, a) for k in ("move", "waiting") for a, _ in bench.GRIP_MOVES}
    return out | {bench.grip_words("count", n=n) for n in range(bench.GRIP_HOLD_S + 1)}


class Grip(Tmp):
    def grip(self, script=None, held=None, knobs=None, setup=None, steps=("grip",), record=True):
        """A fake `grip` run: (exit code, the stored step or None). `held` HeldTorque's arguments,
        `knobs` its attributes, `setup(bench, stick, fake base)` anything else, at the base's make."""
        if record:
            self.record("bench-scale.json", PASSED)
        clock = bench.SimClock()
        stick = bench.SimStick(clock)
        self.out, made = self.tmp / "bench-g.json", {}

        def make():
            b = made["fit"](bench.FakeBenchBase(clock))
            for k, v in (knobs or {}).items():
                setattr(b.held, k, v)
            stick.fake, self.fake = b, b
            if setup is not None:
                setup(self.b, stick, b)
            return b
        self.b = bench.Bench(make, stick, clock, clock.sleep, self.out, fake=True,
                             say=self.said.append, realtime=False)
        self.clock, self.stick = clock, stick
        self.hand, made["fit"] = bench.fake_grip(self.b, stick, script, **(held or {}))
        code = self.b.run(list(steps))
        return code, self.result()["steps"].get("grip")

    def calls(self, *methods):
        return [c for c in self.fake.calls if c.method in methods and c.outcome == "ok"]

    def phase_at(self, axis, t):
        """The step's phase in force on `axis` at clock `t` (its phase log)."""
        entries = [p for p in self.b.grip_log if p[0] == axis and p[2] <= t]
        return entries[-1][1] if entries else None


def at_phase(test, phase, nth, after, action):
    """A setup: `action(clock, stick)` once, `after` s into the nth entry `phase` of the log."""
    def setup(b, stick, fake):
        poll, done = stick.poll, []

        def wrapped():
            hits = [p[2] for p in b.grip_log if p[1] == phase]
            if not done and len(hits) >= nth and b.clock() >= hits[nth - 1] + after:
                done.append(b.clock())
                action(b.clock, stick)
            return poll()
        stick.poll = wrapped
        test.fired = done
    return setup


class ByName(Grip):
    def test_R113_grip_runs_only_by_name(self):
        self.assertNotIn("grip", bench.STEPS)
        self.assertIn("grip", bench.EXTRA_STEPS)
        seen = []
        with mock.patch.object(bench.Bench, "run", lambda self, steps: seen.append(steps) or 0):
            for step, start in ((None, None), (None, "smoke")):
                args = argparse.Namespace(child=None, fake=True, step=step, from_step=start,
                                          judge=None, out=str(self.tmp / "b.json"))
                bench.cmd_bench(args)
        self.assertEqual(len(seen), 2)
        for steps in seen:
            self.assertNotIn("grip", steps)
            self.assertNotIn("coef", steps)
        parser = argparse.ArgumentParser()
        bench.register(parser.add_subparsers())
        with self.assertRaises(SystemExit):
            with mock.patch("sys.stderr", io.StringIO()):
                parser.parse_args(["bench", "--from", "grip"])

    def test_R113_no_passed_scale_record_exits_7_with_nothing_sent(self):
        code, step = self.grip(record=False)
        self.assertEqual(code, bench.EXIT_GATE)
        self.assertIsNone(step)
        self.assertFalse(hasattr(self, "fake") and self.calls(*EFFECT_CALLS))


class Clean(Grip):
    def test_clean_run_passes_and_finds_32767(self):
        code, step = self.grip()
        self.assertEqual(code, bench.EXIT_OK, step["failed"])
        self.assertEqual((step["found"], step["unit"], step["sat_raw_max"]), ("32767", 32767, 8192))
        self.assertTrue(step["passed"])
        self.assertEqual([a["axis"] for a in step["axes"]], ["y", "x"])
        for a in step["axes"]:
            self.assertAlmostEqual(a["d_hold"], -49.8, delta=0.1)    # R123: no 30 % stop in a hold
            self.assertIsNone(a["stopped"])
            self.assertEqual(step["read"][a["axis"]]["life"], "ok")

    def test_R114_every_send_is_a_spring_on_the_held_axis_inside_a_level(self):
        self.grip()
        sends = self.calls("spring_raw")
        self.assertTrue(sends)
        self.assertEqual(self.calls("spring", "periodic", "constant", "damper"), [])
        for c in sends:
            axis = c.args[1]
            self.assertIn(self.phase_at(axis, c.t), ("A", "C", "B"), c)
            self.assertTrue(self.hand.displacement(c.t), c)             # the hand holds the stick
            self.assertEqual(c.args[4], limits.MAX_LIFE_MS)
            self.assertEqual(c.args[0], bench.SLOT_SPRING)
        for axis in ("y", "x"):         # sent again every REFRESH_S: no gap of a life in a level
            ts = [c.t for c in sends if c.args[1] == axis]
            gaps = [b - a for a, b in zip(ts, ts[1:]) if self.phase_at(axis, b) == self.phase_at(
                axis, a)]
            self.assertLessEqual(max(gaps), limits.REFRESH_S + 0.05)

    def test_R114_no_send_after_the_hand_lets_go(self):
        # Break (R114): the place check taken out of the pass; sends then go on after the let-go.
        script = [dict(m) for m in bench.FakeHand(None).script]
        script[0]["until"] = {"phase": "A", "nth": 4, "after": 0.5}
        code, step = self.grip(script)
        let_go = self.hand.released[0]
        self.assertEqual([c for c in self.calls("spring_raw") if c.t > let_go], [])
        self.assertEqual(step["stopped"], "released")

    def test_R114_no_hold_no_command(self):
        for name, script in (("never", []),
                             ("30 %", [{"cue": ("move", "y"), "after": 0.5, "axis": "y", "to": -0.30,
                                        "over": 3.0, "until": None}]),
                             ("other axis", [{"cue": ("move", "y"), "after": 0.5, "axis": "x",
                                              "to": -0.498, "over": 3.0, "until": None}])):
            with self.subTest(name):
                self.said = []
                code, step = self.grip(script)
                self.assertEqual(self.calls(*EFFECT_CALLS), [])
                self.assertEqual((step["stopped"], step["why"], step["end"]),
                                 ("not held", "not held", "end_not_held"))
                self.assertTrue(step["void"])
                self.assertEqual(self.said.count(bench.grip_words("waiting", "y")), 2)


class Ladder(Grip):
    def true_max(self):
        return max(p for _, _, p in self.fake.held.log)

    def test_R115_the_pull_never_passes_25_5_and_the_saturation_follows_the_unit(self):
        # Break (R115): GRIP_PRED_MAX taken out (the prediction dropped): unit 4000 reads over 25.5.
        for unit, top in ((10000, 2500), (32767, 8192), (65535, 16384), (4000, 2500)):
            with self.subTest(unit=unit):
                code, step = self.grip(held={"unit": unit, "noise": 0.0002})
                self.assertLessEqual(self.true_max(), bench.GRIP_PRED_MAX + 0.0002 * 100 / FT * 3)
                sends = self.calls("spring_raw")
                self.assertEqual(max(c.args[3] for c in sends), top)
                self.assertEqual([c.args[2] for c in sends][0], 100)        # the first at c 1
                if unit == 10000:
                    self.assertFalse(any(a["plateau"] for a in step["axes"]))
                if unit == 4000:
                    self.assertEqual(step["axes"][1]["a_end"], "cap")       # x: 70 would be 27

    def test_R115_a_reading_that_never_shows_the_spring(self):
        code, step = self.grip(knobs={"dead": True})
        self.assertLessEqual(max(c.args[2] for c in self.calls("spring_raw")), 1000)
        self.assertEqual(step["why"], "no signal")
        self.assertEqual([a["a_end"] for a in step["axes"]], ["no signal", "no signal"])
        self.assertEqual([lv["phase"] for lv in step["axes"][0]["levels"]], ["A"] * 4)

    def test_grip_rule_alone(self):
        self.assertEqual(bench.grip_rule("A", 1.0, None, 0.0), (None, None))
        self.assertEqual(bench.grip_rule("A", 2.5, None, 0.0)[1], "cap")
        blind = {"c": 10.0, "raw_s": 2500, "T": 0.1, "resolved": False}
        self.assertEqual(bench.grip_rule("A", 20.0, blind, 0.0), (None, "no signal"))
        seen = {"c": 40.0, "raw_s": 2500, "T": 15.0, "resolved": True}
        self.assertEqual(bench.grip_rule("A", 70.0, seen, 0.0)[1], "cap")       # 26.25
        self.assertEqual(bench.grip_rule("C", 4096, dict(seen, T=7.6), 0.0)[1], None)
        self.assertEqual(bench.grip_rule("C", 4096, dict(seen, resolved=False), 0.0)[1], "cap")


class Stops(Grip):
    def test_R116_let_go_in_a_level_stop_all_next_and_void(self):
        script = [dict(m) for m in bench.FakeHand(None).script]
        script[1]["until"] = {"phase": "C", "nth": 1, "after": 0.4}
        code, step = self.grip(script)
        let_go = self.hand.released[-1]
        after = [c for c in self.fake.calls if c.t >= let_go and c.method in EFFECT_CALLS]
        self.assertEqual(after[0].method, "stop_all")
        self.assertLessEqual(after[0].t - let_go, 0.05)
        self.assertEqual((step["stopped"], step["why"], step["end"]),
                         ("released", "released", "end_released"))
        self.assertTrue(step["void"])
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(self.said[-1], bench.grip_words("end_released"))

    def test_R116_each_stop_of_the_table(self):
        def jump(clock, stick):
            clock.t += 0.3
        cases = (("away", {"knobs": {"sign": -1.0}}),
                 ("tripped", {"knobs": {"jump": (20.0, 5.0)}}),
                 ("stalled", {"setup": at_phase(self, "A", 3, 0.5, jump)}),
                 ("silence", {"setup": at_phase(self, "A", 2, 0.4, lambda clock, stick: setattr(
                     stick, "mute", [(clock(), clock() + 1.0)]))}))
        for word, kw in cases:
            with self.subTest(word):
                self.said = []
                code, step = self.grip(**kw)
                self.assertEqual((step["stopped"], step["why"]), (word, word))
                self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")
                self.assertEqual(step["void"], word == "stalled")
                self.assertEqual(self.said[-1], bench.grip_words("end_stopped"))

    def test_R116_keyboard_interrupt_in_a_level_ends_with_stop_all(self):
        def setup(b, stick, fake):
            fake.fail_on("spring_raw", exc=KeyboardInterrupt, after=12)
        with self.assertRaises(KeyboardInterrupt):
            self.grip(setup=setup)
        self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")

    def test_R123_a_second_command_over_the_cap_on_the_held_axis_stops(self):
        clock = bench.SimClock()
        b = bench.Bench(lambda: bench.FakeBenchBase(clock), bench.SimStick(clock), clock,
                        clock.sleep, self.tmp / "b.json", fake=True, say=self.said.append)
        b.open()
        b.spring_raw(bench.SLOT_SPRING, "y", 10000, 16384, 500)         # counts as 25, not 163.84
        b.constant(bench.SLOT_A, "y", limits.HARD_CAP_PCT - limits.SPRING_CAP_PCT, 300)
        with self.assertRaises(bench.BenchStop):
            b.constant(bench.SLOT_B, "y", 0.1, 300)

    def test_rest_and_end_of_travel_refusals_send_nothing(self):
        for word, kw in (("motor full", {"held": {"base_slope": 2.0, "base_top": 96.0}}),
                         ("no base pull", {"held": {"base_slope": 0.0}}),
                         ("noisy", {"held": {"noise": 0.02}})):
            with self.subTest(word):
                self.said = []
                code, step = self.grip(**kw)
                self.assertEqual(self.calls(*EFFECT_CALLS), [])
                self.assertEqual((step["stopped"], step["end"]), (word, "end_full"))
                self.assertFalse(step["void"])
        self.said = []

        def shaky(b, stick, fake):
            stick.bump = ("x", 0.0)
            poll = stick.poll

            def moving():
                stick.bump = ("x", 0.004 if stick.bump[1] == 0.0 else 0.0)
                return poll()
            stick.poll = moving
        code, step = self.grip(setup=shaky)
        self.assertEqual((step["stopped"], step["end"]), ("not at rest", "end_not_rest"))
        self.assertEqual(self.calls(*EFFECT_CALLS), [])


class Pause(Grip):
    """The lead's ruling R126 (plan 13.22.13, Dec 14, 7:08 AM): after the `hands_off` line the step
    waits GRIP_OFF_WAIT_S (3 s) before its 1-second rest reading."""

    def leaving(self, until):
        """A hand still on the stick at the `hands_off` line, 5 % out on y and drifting 0.9 % of
        travel a second (a hand is never still), let go `until` s after the line; then the default
        clean holds."""
        return [{"cue": ("hands_off", None), "after": 0.0, "axis": "y", "to": 0.05, "over": 0.0,
                 "drift": 0.009, "until": until}] + bench.FakeHand(None).script

    def test_R126_a_hand_on_until_2_9_s_after_the_line_still_passes_the_rest(self):
        code, step = self.grip(script=self.leaving(2.9))
        self.assertEqual(code, bench.EXIT_OK, step["stopped"])
        self.assertIsNone(step["stopped"])
        self.assertTrue(step["passed"])
        self.assertLess(max(step["rest"]["noise_pp_pct"].values()), bench.GRIP_REST_PP_PCT)
        said = next(t for k, a, t in self.hand.heard if k == "hands_off")
        step_calls = [c for c in self.fake.calls if c.method not in ("open", "info")]   # the gate's
        self.assertGreaterEqual(step_calls[0].t, said + bench.GRIP_OFF_WAIT_S - 1e-9, step_calls[0])

    def test_R126_a_hand_held_past_4_s_still_fails_the_rest(self):
        code, step = self.grip(script=self.leaving(4.5))
        self.assertEqual((step["stopped"], step["end"]), ("not at rest", "end_not_rest"))
        self.assertEqual(self.calls(*EFFECT_CALLS), [])


class Life(Grip):
    def test_R117_life_read_in_the_lapse(self):
        code, step = self.grip()
        for a in step["axes"]:
            self.assertTrue(440 <= a["lapse"]["life_ms"] <= 580, a["lapse"]["life_ms"])
        code, step = self.grip(knobs={"keep_ms": 300})
        self.assertEqual((step["stopped"], step["why"]), ("life", "life"))
        self.assertGreater(step["axes"][0]["lapse"]["life_ms"], bench.GRIP_LIFE_LATE_MS)
        self.assertEqual(self.calls(*EFFECT_CALLS)[-1].method, "stop_all")

    def test_R117_a_weak_last_level_is_not_resolvable_and_fails_nothing(self):
        code, step = self.grip(held={"k": {"y": 0.01, "x": 0.01}})
        self.assertIsNone(step["stopped"])
        self.assertEqual([step["read"][a]["life"] for a in ("y", "x")], ["not resolvable"] * 2)


def made_axis(axis="y", t_a=(), t_c=(), t_b=(), a_end="top", plateau=False, c_end=None, b0=72.0,
              b1=None, noise=0.07, life_ms=512, top_c=None):
    """A made record of one direction (plan 13.22.5's shape) from its levels' T, percent of torque:
    each `med` is B0 less T (the side is -1, the base's reading negative)."""
    b0_raw, b1_raw = -b0 * FT / 100.0, -(b0 if b1 is None else b1) * FT / 100.0
    coefs = bench.GRIP_COEFS[:len(t_a)]
    top_c = (coefs[-1] if coefs else 100.0) if top_c is None else top_c
    rows = [("A", c, 2500, t) for c, t in zip(coefs, t_a)]
    rows += [("C", top_c, r, t) for r, t in zip(bench.GRIP_SAT_UP_RAW, t_c)]
    rows += [("B", top_c, r, t) for r, t in zip(bench.GRIP_SAT_LOW_RAW, t_b)]
    levels = [{"phase": p, "c": c, "raw_c": int(c * 100), "raw_s": r, "t": 1.5 + i, "pred": None,
               "med": b0_raw - t * FT / 100.0 + (b1_raw - b0_raw) * (1.5 + i - 0.75) / 20.45,
               "n": 36, "d": -49.8} for i, (p, c, r, t) in enumerate(rows)]
    last = len(t_a) + len(t_c) - 1
    return {"axis": axis, "side": -1, "d_hold": -49.8, "reach_s": 3.4, "stopped": None,
            "off": [{"t": 0.75, "B": b0_raw, "noise": noise * FT / 100.0, "n": 81},
                    {"t": 21.2, "B": b1_raw, "noise": noise * FT / 100.0, "n": 80}],
            "levels": levels, "a_end": a_end, "plateau": plateau, "c_end": c_end,
            "lapse": {"level": last, "last_send": 12.31, "life_ms": life_ms, "reads": []},
            "sweep": {"out": [[d, -min(1.5 * d, b0) * FT / 100.0, 5] for d in (5.0, 10.0, 25.0, 40.0)],
                      "in": [], "out_s": 3.1, "in_s": 2.8, "out_fast": False, "in_fast": False}}


def at_unit(unit, raws):
    return [r * 100.0 / unit for r in raws]


A_SLOPE = [0.0038 * c * 49.8 for c in bench.GRIP_COEFS]         # y at coefficient c, unclipped
U32 = made_axis(t_a=[min(t, 7.63) for t in A_SLOPE], plateau=True, c_end="slope",
                t_c=at_unit(32767, (4096, 6144)) + [18.92], t_b=at_unit(32767, bench.GRIP_SAT_LOW_RAW))
U10 = made_axis(t_a=A_SLOPE, t_b=[2.5, 5.0, 10.0, 15.0, 18.92])
U65 = made_axis(t_a=[min(t, 3.815) for t in A_SLOPE], plateau=True, c_end="slope",
                t_c=at_unit(65535, (4096, 6144, 8192, 12288)) + [18.92],
                t_b=at_unit(65535, bench.GRIP_SAT_LOW_RAW))
NO_CLIP = made_axis(t_a=[0.1 * t for t in A_SLOPE], t_b=[1.892] * 5)
OUTSIDE = made_axis(t_a=[min(t, 12.5) for t in A_SLOPE], plateau=True, c_end="cap",
                    t_c=at_unit(20000, (4096,)), t_b=at_unit(20000, bench.GRIP_SAT_LOW_RAW))
DISAGREE = made_axis(t_a=[min(t, 8.33) for t in A_SLOPE], plateau=True, c_end="top",
                     t_c=at_unit(30000, (4096, 6144)), t_b=[2.778, 5.556, 6.0, 7.0, 7.5])


def record(*axes, **kw):
    step = {"axes": [dict(a, axis=n) for a, n in zip(axes, ("y", "x"))], "stopped": None,
            "info_same": True}
    step.update(kw)
    return step


class Read(unittest.TestCase):
    """R118 on made records. Break: the on-the-line rule reduced to `resolved`; the no-clip record
    then has levels on the line (`why` "disagree", not "no clip")."""

    def test_R118_each_unit_is_found_from_its_rows(self):
        for made, band, n in ((U10, "10000", 5), (U32, "32767", 8), (U65, "65535", 10)):
            with self.subTest(band):
                r = bench.grip_read(record(made, made))
                self.assertEqual((r["found"], r["why"], r["unit"]), (band, "", int(band)))
                self.assertEqual(r["read"]["y"]["on_line"], n)
                self.assertTrue(r["passed"])
        r10 = bench.grip_read(record(U10, U10))["read"]["y"]
        self.assertAlmostEqual(r10["units"][-1], 10571, delta=30)      # raw 2,000 by its growth
        self.assertAlmostEqual(bench.grip_read(record(U32, U32))["read"]["y"]["slope_at_100"],
                               0.38, delta=0.005)

    def test_R118_what_gives_no_unit(self):
        for made, why in ((NO_CLIP, "no clip"), (OUTSIDE, "outside"), (DISAGREE, "disagree"),
                          (dict(U32, off=made_axis(b1=72.8)["off"]), "drift")):
            with self.subTest(why):
                r = bench.grip_read(record(made, made))
                self.assertEqual((r["read"]["y"]["why"], r["read"]["y"]["found"]), (why, None))
                self.assertEqual((r["found"], r["why"]), ("not known", why))
                self.assertFalse(r["passed"])
        r = bench.grip_read(record(U10, U32))
        self.assertEqual((r["found"], r["why"]), ("not known", "axes disagree"))

    def test_R118_a_near_full_level_is_never_on_the_line(self):
        full = dict(U32, off=made_axis(b0=78.0)["off"],
                    levels=made_axis(b0=78.0, t_a=U32_T["A"], t_c=U32_T["C"], t_b=U32_T["B"])[
                        "levels"])
        r = bench.grip_read(record(full, full))["read"]["y"]
        self.assertTrue(any(r["near_full"]))
        self.assertLess(r["on_line"], bench.grip_read(record(U32, U32))["read"]["y"]["on_line"])
        for t, near in zip(r["T"], r["near_full"]):
            self.assertEqual(near, 78.0 + t > 95.0)

    def test_R118_the_live_record_read_again_equals_its_result(self):
        t = Clean("test_clean_run_passes_and_finds_32767")
        t.setUp()
        try:
            code, step = t.grip()
        finally:
            t.doCleanups()
        again = bench.grip_read(step)
        self.assertEqual(again, {k: step[k] for k in again})


U32_T = {"A": [min(t, 7.63) for t in A_SLOPE], "C": at_unit(32767, (4096, 6144)) + [18.92],
         "B": at_unit(32767, bench.GRIP_SAT_LOW_RAW)}


class Judge(Tmp):
    def judge(self, step, extra=None):
        path = self.tmp / "bench-j.json"
        steps = {"grip": step}
        steps.update(extra or {})
        path.write_text(json.dumps({"steps": steps}), encoding="utf-8")
        lines = []
        return bench.judge(str(path), say=lines.append), lines

    def test_R119_the_lines_word_for_word(self):
        code, lines = self.judge(record(U32, U32))
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual(lines[0], (
            "grip, y: held at -49.8, the base 72.0 -> 72.0 % (noise 0.07); A c 1 2.5 5 10 20 40 70 "
            "100: T 0.2 0.5 0.9 1.9 3.8 7.6 7.6 7.6, end top, plateau; C raw 4096 6144 8192: T 12.5 "
            "18.8 18.9, end slope; B raw 250 500 1000 1500 2000: T 0.8 1.5 3.1 4.6 6.1; on the line "
            "8, units 32800 to 32800 (32767); slope at 100 0.38; full pull 18.9 at raw 8192 (slope); "
            "life 512 ms ok"))
        self.assertEqual(lines[2], 'grip: found 32767, why "", passed, unit 32767, largest '
                                   'saturation sent raw 8192')
        self.assertEqual(lines[3], "grip, y: the base at 5 10 25 40 % of travel 7.5 15.0 37.5 60.0; "
                                   "the spring at full load 1.9 3.8 9.5 15.2 (25 25 25 25 % more); "
                                   "at raw 32767 6.2 12.5 25.0 25.0 (83 83 67 42 % more)")
        self.assertEqual(len(lines), 5)

    def test_R119_a_grip_that_cannot_be_read_exits_2_and_plays_keep_their_code(self):
        broken = record(dict(U32, levels=[{"phase": "A"}]))
        code, lines = self.judge(broken)
        self.assertEqual((code, len(lines)), (bench.EXIT_USAGE, 1))
        self.assertTrue(lines[0].startswith("grip: cannot be judged"))
        play = {"rows": [{"name": "boost", "trace": [[0, 0.0]], "rest": 0.0, "axis": "y",
                          "bench_size": 7.5, "period_ms": 50, "duration_ms": 500}]}
        with mock.patch.object(bench, "_play_proof", return_value={"failed": []}):
            code, lines = self.judge(broken, {"periodic": play})
        self.assertEqual(code, bench.EXIT_OK)


class Words(Grip):
    BANNED = ("x", "y", "axis", "pitch", "roll", "yaw", "js1", "raw", "torque", "coefficient",
              "saturation", "spring", "slot", "hid")

    def test_R124_the_runs_say_only_the_tables_lines(self):
        released = [dict(m) for m in bench.FakeHand(None).script]
        released[0]["until"] = {"phase": "A", "nth": 2, "after": 0.3}
        allowed = renderings()
        for name, kw, end in (("passed", {}, "end_ok"), ("released", {"script": released},
                                                         "end_released"),
                              ("not held", {"script": []}, "end_not_held"),
                              ("motor full", {"held": {"base_slope": 2.0, "base_top": 96.0}},
                               "end_full")):
            with self.subTest(name):
                self.said = []
                self.grip(**kw)
                self.assertEqual([s for s in self.said if s not in allowed], [])
                self.assertEqual(self.said[:2], [bench.grip_words("intro"),
                                                 bench.grip_words("hands_off")])
                self.assertEqual(self.said[-1], bench.grip_words(end))

    def test_R124_plain_english(self):
        for line in renderings():
            words = set(re.findall(r"[a-z0-9]+", line.lower()))
            self.assertEqual(words & set(self.BANNED), set(), line)
            self.assertNotIn("%", line)
        y, x = bench.grip_words("move", "y"), bench.grip_words("move", "x")
        for key in ("move", "waiting"):
            y, x = bench.grip_words(key, "y"), bench.grip_words(key, "x")
            self.assertIn("all the way", y)
            self.assertIn("all the way", x)
            self.assertTrue("BACK" in y and "toward you" in y and "LEFT" not in y, y)
            self.assertTrue("LEFT" in x and "BACK" not in x, x)
        self.assertEqual([a for a, _ in bench.GRIP_MOVES], ["y", "x"])
        self.assertIn("HOLD", bench.grip_words("hold"))
        self.assertIn("%d seconds" % bench.GRIP_HOLD_S, bench.grip_words("hold"))
        for key in [k for k in bench.GRIP_WORDS if k.startswith("end_") or k == "done"]:
            line = bench.grip_words(key)
            has = "let go" in line or "Let go" in line
            self.assertEqual(has, key not in ("end_ok", "end_not_held", "end_not_rest"), key)

    def test_R124_the_count_in_place_on_a_console(self):
        class Tty(io.StringIO):
            def isatty(self):
                return True
        tty = Tty()

        def setup(b, stick, fake):
            cue = b.console.cue
            b.console = bench.GripConsole(stream=tty)
            b.console.cue = cue
        self.grip(setup=setup)
        text = tty.getvalue()
        counts = re.findall(r"\r(Keep holding: (\d+) seconds left)(\n?)", text)
        values = [int(n) for _, n, _ in counts]
        first = values[:next((i for i in range(1, len(values)) if values[i] > values[i - 1]),
                             len(values))]             # the first direction's count, until done
        self.assertEqual(first, list(range(22, 22 - len(first), -1)))
        self.assertGreaterEqual(len(first), 15)
        self.assertEqual(values[len(first)], 22)        # the second direction counts from 22
        self.assertEqual(sum(nl == "\n" for _, _, nl in counts), 2)     # each hold's next line ends it
        self.assertNotIn("\nKeep holding", text)
        self.assertEqual(text.count(bench.grip_words("done")), 2)
        self.assertNotIn("bench:", text)


class Command(Tmp):
    def test_R125_the_fake_command_with_stdin_closed_prints_only_the_table(self):
        self.record("bench-scale.json", PASSED)
        out = self.tmp / "bench-g.json"
        p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--step", "grip", "--fake",
                            "--out", str(out)], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        lines = p.stdout.splitlines()
        self.assertEqual([s for s in lines if s not in renderings()], [])
        self.assertEqual(lines[-1], bench.grip_words("end_ok"))
        step = json.loads(out.read_text(encoding="utf-8"))["steps"]["grip"]
        j = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--judge", str(out)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(j.returncode, 0)
        self.assertIn('grip: found %s, why "", passed' % step["found"], j.stdout)
        self.assertEqual(step["found"], "32767")


if __name__ == "__main__":
    unittest.main()
