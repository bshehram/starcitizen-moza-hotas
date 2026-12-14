"""bench.py after K3 (plan T693 section 13.17, R73 to R76): the real clock (V1), each play against
its own rest with a 600 ms tail and its reads kept (V2, V3), the length rule (V4), the period judged
where the reads resolve it (V5), a failed proof that does not stop the run (V6), `bench --judge`
(V7), on FakeBenchBase's knobs (V8). Every run here is --fake on the simulated clock; no test opens a
device or reads real HID (the fence of scffb_testlib).

Two places where section 13.17.5's words did not fit the fake as V8 words it, and what the tests do:
- R75's "hold (0.7, 140) ... end_ms over length + 100": a hold that falls in a straight line from
  0.7 of a command to 0 over 140 ms is over a third of a command for 73 ms, so the 100 ms squares'
  `end_ms` is about length + 73 (past the old bound of length + 50, which is what the case tests).
  The test asserts that, and K3's own size of late end (125 to 141 ms) with a hold of (0.7, 250).
- R76's "with overplay_ms 120, bench --from smoke runs every later step": `life` judges its own end
  (440 to 550 ms) and is not a carry-on step, so an over-play of every periodic stops the run there.
  The test holds the over-play to `periodic` and `bursts` (it is put back to 0 before `push`)."""
import contextlib
import io
import json
import math
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence; puts ffb/ on sys.path)
from scffb import bench, moza
from test_bench import PASSED, Tmp

V3_KEYS = ("send_ms", "rest", "rest_after", "rest_shift", "trace", "stick", "onset_ms", "end_ms",
           "quiet_ms", "last_flip_ms", "late_flips")
OWN = 7.5 / 100.0 * moza.FULL_TORQUE          # a play's command at its bench size, in the reading


def rows_of(result, step):
    return {r["name"]: r for r in result["steps"][step]["rows"]}


class Clock(unittest.TestCase):
    """R73 (V1)."""

    def test_R73_the_real_clock_is_perf_counter_everywhere(self):
        self.assertIs(bench.REAL_CLOCK, time.perf_counter)
        text = Path(bench.__file__).read_text(encoding="utf-8")
        self.assertNotIn("time.monotonic", text)
        self.assertNotIn("monotonic", text)

    def test_R73_hidstick_and_the_real_bench_read_real_clock(self):
        riginput = types.SimpleNamespace(AB6="ab6", default_backend=lambda: None)
        backend = types.SimpleNamespace(find=lambda keys: {"ab6": 1}, close=lambda: None)
        pkg = types.ModuleType("scdash")
        pkg.riginput = riginput
        with mock.patch.dict(sys.modules, {"scdash": pkg, "scdash.riginput": riginput}):
            stick = bench.HidStick(backend=backend)
        self.assertIs(stick.clock, bench.REAL_CLOCK)
        made = []

        class Seen:
            def __init__(self, make_base, stick, clock, sleep, out, **kw):
                made.append((clock, kw.get("fake", False)))

            def run(self, steps):
                return bench.EXIT_OK
        from scffb import probe
        for argv in (dict(fake=False, step="smoke"), dict(fake=True, step="kill"),
                     dict(fake=True, step="smoke")):
            args = types.SimpleNamespace(child=None, judge=None, from_step=None,
                                         out=str(Path(tl.FFB) / "data" / "nowhere" / "x.json"),
                                         **argv)
            with mock.patch.object(bench, "Bench", Seen), \
                    mock.patch.object(bench, "HidStick", lambda: types.SimpleNamespace()), \
                    mock.patch.object(bench, "scales_missing", lambda: []), \
                    mock.patch.object(probe, "process_names", lambda: set()), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bench.cmd_bench(args), bench.EXIT_OK)
        self.assertIs(made[0][0], bench.REAL_CLOCK)            # the real bench
        self.assertIs(made[1][0], bench.REAL_CLOCK)            # the fake in real time (kill)
        self.assertIsInstance(made[2][0], bench.SimClock)      # the fake on its simulated clock
        seen = []
        real = bench.FakeBenchBase

        def fake_base(clock, **kw):
            seen.append(clock)
            return real(clock, **kw)
        with mock.patch.object(bench, "FakeBenchBase", fake_base):
            self.assertEqual(bench.run_child("open", True, out=io.StringIO()), bench.EXIT_OK)
        self.assertEqual(seen, [bench.REAL_CLOCK])             # the child's times cross to us


class Capture(Tmp):
    """R74 (V2, V3)."""

    def run_steps(self, steps, **attrs):
        self.record("bench-g.json", PASSED)
        b = self.bench(attrs=attrs)
        code = b.run(steps)
        return code, self.result()

    def test_R74_every_row_has_v3s_keys_a_long_trace_and_the_stick(self):
        code, r = self.run_steps(("periodic", "bursts", "response"))
        self.assertEqual(code, bench.EXIT_OK, self.said)
        for step in ("periodic", "bursts", "response"):
            rows = r["steps"][step]["rows"]
            # the plays of 13.4, 13.10.4 (R71) and 13.16.4 (RW8: 2 and 18), and response's 22
            self.assertEqual(len(rows), {"periodic": 13, "bursts": 33, "response": 22}[step])
            for row in rows:
                self.assertTrue(all(k in row for k in V3_KEYS), (step, sorted(row)))
                length = row.get("duration_ms", bench.RESPONSE_MS)
                self.assertGreaterEqual(row["trace"][-1][0], length + 550, (step, row["period_ms"]))
                self.assertTrue(all(len(t) == 3 for t in row["trace"]))
                self.assertGreaterEqual(len(row["stick"]), 2)
                self.assertEqual(row["stick"][0][0], row["trace"][0][0])
                self.assertIsInstance(row["send_ms"], float)
                self.assertEqual(set(row["rest"]), {"x", "y"})
            self.assertEqual(set(r["steps"][step]["torque_rest"]), {"x", "y", "noise"})
        self.assertEqual(bench.PLAY_TAIL_S, 0.6)

    def test_R74_each_play_against_its_own_rest(self):
        # y's resting reading moves 0.013 (a fifth of a command) after every play, as N6 saw; each
        # play's rest is read just before it, so the x plays after the y plays stay clean
        code, r = self.run_steps(("periodic",), rest_drift={"y": 0.013})
        self.assertEqual(code, bench.EXIT_OK, (self.said, r["steps"]["periodic"]["failed"]))
        rows = r["steps"]["periodic"]["rows"]
        for i, row in enumerate(rows):
            self.assertAlmostEqual(row["rest"]["y"] - rows[0]["rest"]["y"], 0.013 * i, delta=0.001)
            self.assertAlmostEqual(row["rest_shift"], 0.013 if row["axis"] == "y" else 0.0,
                                   delta=0.001)
        x = rows_of(r, "periodic")["buffet"]
        self.assertLess(x["torque_other"], 0.002)
        self.assertEqual(x["failed"], [])


class LengthRule(Tmp):
    """R75 (V4, V5)."""

    def periodic(self, steps=("periodic",), read_s=0.0, period_map=None, **attrs):
        self.record("bench-g.json", PASSED)
        b = self.bench(attrs=attrs, read_s=read_s, period_map=period_map)
        code = b.run(steps)
        return code, self.result()

    def test_R75_the_default_fake_passes(self):
        code, r = self.periodic(("periodic", "bursts"))
        self.assertEqual(code, bench.EXIT_OK, self.said)
        for step in ("periodic", "bursts"):
            for row in r["steps"][step]["rows"]:
                self.assertEqual((row["failed"], row["late_flips"]), ([], []), row["name"])
                self.assertLessEqual(row["quiet_ms"], row["duration_ms"] + bench.QUIET_MS)

    def test_R75_k3s_case_the_spring_holding_after_a_slow_square_passes(self):
        for hold, late in (((0.7, 140), 50), ((0.7, 250), 100)):
            code, r = self.periodic(hold=hold)
            self.assertEqual(code, bench.EXIT_OK, (hold, r["steps"]["periodic"]["failed"]))
            rows = rows_of(r, "periodic")
            for name in ("boost critical", "gunfire"):           # the 100 ms squares
                row = rows[name]
                self.assertGreater(row["end_ms"], row["duration_ms"] + late, (hold, name))
                self.assertEqual(row["late_flips"], [])

    def test_R75_an_overplay_of_120_ms_goes_on_past_its_length(self):
        code, r = self.periodic(overplay_ms=120)
        self.assertEqual(code, bench.EXIT_FAIL)
        failed = r["steps"]["periodic"]["failed"]
        for name, row in rows_of(r, "periodic").items():
            if row["period_ms"] >= 70:
                # since plan 13.20 BR2 (R98) the words carry the onset and the stick's place
                self.assertTrue(any(w.startswith("the %s play went on past its length (a flip at "
                                                 % name) and (" ms, onset %s ms, 500 expected; "
                                                              "the stick up to " % row["onset_ms"])
                                    in w and w.endswith(" % of travel out after it)")
                                    for w in failed), (name, failed))
                self.assertTrue(all(f > 550 for f in row["late_flips"]) and row["late_flips"])

    def test_R75_a_play_cut_150_ms_short_ended_early(self):
        code, r = self.periodic(overplay_ms=-150)
        self.assertEqual(code, bench.EXIT_FAIL)
        for name, row in rows_of(r, "periodic").items():
            self.assertTrue(row["failed"] and row["failed"][0].startswith(
                "the %s play ended early (" % name), row["failed"])

    def test_R75_a_hold_that_does_not_fall_is_not_quiet(self):
        code, r = self.periodic(hold=(0.7, 1e9))
        self.assertEqual(code, bench.EXIT_FAIL)
        row = rows_of(r, "periodic")["gunfire"]
        self.assertAlmostEqual(row["rest_shift"], 0.7 * OWN, delta=0.002)
        self.assertEqual(row["failed"], ["the motor was not quiet after the gunfire play (resting "
                                         "0.70 commands off)"])

    def test_R75_a_hold_settling_on_the_other_side_of_rest_has_no_late_flip(self):
        # the hold (+0.6 of a command after the squares' last negative half) falls to a resting
        # reading 0.24 of a command below where it was: past the 0.2 band, inside LATE_DEAD's 0.5
        code, r = self.periodic(hold=(0.6, 140), rest_drift={"y": -0.015})
        self.assertEqual(code, bench.EXIT_OK, r["steps"]["periodic"]["failed"])
        for row in r["steps"]["periodic"]["rows"]:
            self.assertEqual(row["late_flips"], [], row["name"])
        row = rows_of(r, "periodic")["gunfire"]
        self.assertLess(row["rest_shift"], -0.2 * OWN)
        dev = [(t, v - row["rest"]["y"]) for t, x, v in row["trace"]]
        self.assertTrue([f for f in bench._torque_flips(dev, 0.2 * OWN) if f > 550])

    def test_R75_reads_every_17_7_ms_judge_buffet_not_gunfire_2(self):
        code, r = self.periodic(read_s=0.0177)
        self.assertEqual(code, bench.EXIT_OK, (self.said, r["steps"]["periodic"]["failed"]))
        rows = rows_of(r, "periodic")
        self.assertEqual(bench.READS_PER_PERIOD, 3.5)
        self.assertEqual(rows["buffet"]["period_check"], "ok")
        self.assertTrue(rows["gunfire 2"]["period_check"].startswith("not resolvable: a read every"))
        self.assertTrue(rows["thrust"]["period_check"].startswith("not resolvable: a read every"))

    def test_R75_a_period_a_fifth_off_fails_where_judged(self):
        code, r = self.periodic(period_map=lambda ms: 1.2 * ms)
        self.assertEqual(code, bench.EXIT_FAIL)
        failed = r["steps"]["periodic"]["failed"]
        for name, row in rows_of(r, "periodic").items():
            self.assertEqual(row["period_check"], "off")
            self.assertIn("the %s play's period is %s ms, %d asked"
                          % (name, row["period_read_ms"], row["period_ms"]), failed)


def trace(period, length, every=1.0, rest=0.0, extra=lambda t: 0.0, axis="y", tail=600):
    """A made-up trace of a square of OWN on `axis` read every `every` ms to length + tail."""
    out, t = [], 0.0
    while t <= length + tail:
        v = (OWN if (t % period) < period / 2 else -OWN) if t < length else 0.0
        v += rest + extra(t)
        out.append([round(t, 1), round(rest if axis == "y" else v, 4),
                    round(v if axis == "y" else rest, 4)])
        t += every
    return out


class PlayProof(unittest.TestCase):
    """V4 and V5 on made-up rows: the one function's words."""

    def proof(self, tr, period=100, length=500, rest=0.0, **kw):
        return bench._play_proof(tr, {"x": rest, "y": rest}, "y", 7.5, period, length, 5,
                                 "gunfire", "play", **kw)

    def test_clean_square(self):
        p = self.proof(trace(100, 500))
        self.assertEqual((p["failed"], p["period_check"], p["late_flips"]), ([], "ok", []))
        self.assertEqual((p["onset_ms"], p["end_ms"]), (0.0, 499.0))
        self.assertTrue(440 <= p["last_flip_ms"] <= 551)

    def test_a_late_push_on_one_side_is_not_quiet(self):
        # 0.5 of a command held from 500 to 850 ms, then gone: no flip, the rest back, quiet at 850
        p = self.proof(trace(100, 500, extra=lambda t: 0.5 * OWN if 500 <= t < 850 else 0.0))
        self.assertEqual(p["late_flips"], [])
        self.assertEqual(p["failed"], ["the motor was not quiet after the gunfire play (849.0 ms)"])

    def test_the_order_of_the_rules_and_the_mean(self):
        p = self.proof(trace(100, 500, extra=lambda t: 0.0), mean_pct=0.6)
        self.assertEqual(p["failed"], ["the gunfire play left the stick leaning"])
        p = self.proof([[t, 0.0, 0.0] for t in range(0, 1100)])
        self.assertEqual(p["failed"][-1], "the gunfire play does not show in the torque reading")
        # flips that stop at 300 ms, then one side to the length: the last flip is early, the end not
        tr = [[t, 0.0, (OWN if (t % 100) < 50 else -OWN) if t < 300 else (OWN if t < 500 else 0.0)]
              for t in range(0, 1101)]
        p = self.proof(tr)
        self.assertEqual(p["end_ms"], 499)
        self.assertEqual(p["failed"], ["the gunfire play ended early (%s ms, 500 expected)"
                                       % p["last_flip_ms"]])
        self.assertLess(p["last_flip_ms"], 300)

    def test_the_other_axis(self):
        tr = trace(100, 500)
        tr = [[t, round(0.5 * y, 4), y] for t, x, y in tr]
        self.assertEqual(self.proof(tr)["failed"], ["the gunfire play shows on the other axis"])


class PeriodBound(unittest.TestCase):
    """The lead's ruling on V5 (Dec 13, T746): a period is judged only where the flips' own timing
    error, 2 g / (n - 1) for a read gap g and n flips, is within PERIOD_TOL of it. A flip is timed
    between two reads, so with 3 flips the period can be off by a whole gap: jettison's 100 ms square
    of 200 ms read every 22 ms read 88 on the fake and failed, though it played right."""

    def burst(self, tr, period=100, length=200, name="jettison"):
        return bench._play_proof(tr, {"x": 0.0, "y": 0.0}, "y", 7.5, period, length,
                                 bench.BURST_FLIPS, name, "burst")

    def test_the_error_a_gap_allows(self):
        self.assertAlmostEqual(bench.period_error_ms(17.7, 3), 17.7)
        self.assertAlmostEqual(bench.period_error_ms(17.7, 13), 2.95)
        self.assertEqual(bench.period_error_ms(17.7, 1), float("inf"))

    def test_a_3_flip_burst_read_every_22_or_17_7_ms_is_not_resolvable(self):
        # the 22 ms reads time the flips at 55, 99 and 143 ms: 88 ms if it were judged
        p = self.burst(trace(100, 200, every=22.0))
        self.assertEqual(p["period_check"], "not resolvable: a read every 22.0 ms, 3 flips read "
                         "the period to 22.0 ms, 10.0 allowed")
        self.assertEqual((p["failed"], p["period_read_ms"]), ([], None))
        for every, period, length in ((17.7, 100, 200), (17.7, 80, 160), (17.0, 60, 120)):
            p = self.burst(trace(period, length, every=every), period, length)
            self.assertTrue(p["period_check"].startswith(
                "not resolvable: a read every %s ms, 3 flips" % every), (period, p["period_check"]))
            self.assertEqual(p["failed"], [], period)

    def test_a_3_flip_burst_read_every_ms_is_judged_both_ways(self):
        p = self.burst(trace(100, 200))
        self.assertEqual((p["period_check"], p["period_read_ms"], p["failed"]), ("ok", 100.0, []))
        p = self.burst(trace(120, 200))           # played at 120: flips at 60, 120 and 180
        self.assertEqual((p["period_check"], p["period_read_ms"]), ("off", 120.0))
        self.assertEqual(p["failed"], ["the jettison burst's period is 120.0 ms, 100 asked"])

    def test_the_bound_is_inclusive(self):
        # 3 flips at 10 ms reads: off by at most 10 ms, a tenth of 100: judged; at 10.5 not
        self.assertEqual(self.burst(trace(100, 200, every=10.0))["period_check"], "ok")
        self.assertTrue(self.burst(trace(100, 200, every=10.5))["period_check"].startswith(
            "not resolvable: a read every 10.5 ms, 3 flips read the period to 10.5 ms"))

    def test_a_13_flip_periodic_read_every_17_7_ms_is_still_judged(self):
        # buffet's 70 ms for 500 ms: 13 flips, off by at most 2.95 ms of 7 allowed
        p = bench._play_proof(trace(70, 500, every=17.7), {"x": 0.0, "y": 0.0}, "y", 7.5, 70, 500,
                              bench.PERIODIC_FLIPS, "buffet", "play")
        self.assertEqual((p["period_check"], p["failed"]), ("ok", []))
        self.assertLessEqual(abs(p["period_read_ms"] - 70), 2.95)
        p = bench._play_proof(trace(84, 500, every=17.7), {"x": 0.0, "y": 0.0}, "y", 7.5, 70, 500,
                              bench.PERIODIC_FLIPS, "buffet", "play")
        self.assertEqual(p["period_check"], "off")


class CarryOn(Tmp):
    """R76 (V6, V7)."""

    def from_smoke(self, overplay=0):
        b = self.bench(out="bench-s.json")
        self.assertEqual(b.run(("scale",)), bench.EXIT_OK)
        self.said.clear()
        b = self.bench(out="bench-l.json", attrs={"overplay_ms": overplay})
        real_push = bench.Bench.step_push

        def push(bb):                   # `life` judges its own end: the over-play stops here
            bb.base.overplay_ms = 0
            return real_push(bb)
        with mock.patch.object(bench.Bench, "step_push", push):
            code = b.run(bench.STEPS[bench.STEPS.index("smoke"):])
        return code, self.result()

    def judged(self, path):
        lines = []
        code = bench.judge(path, say=lines.append)
        return code, lines

    def test_R76_a_failed_proof_carries_on_and_judge_names_the_same_plays(self):
        code, r = self.from_smoke(overplay=120)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(list(r["steps"]), list(bench.STEPS[1:]))         # every later step ran
        self.assertEqual(r["failed_steps"], ["periodic", "bursts"])
        self.assertIsNone(r["stopped"])
        self.assertIn("bench: finished, failed: periodic, bursts", self.said)
        failed_rows = ["%s, %s" % (s, row["name"]) for s in ("periodic", "bursts")
                       for row in r["steps"][s]["rows"] if row["failed"]]
        self.assertTrue(failed_rows)
        code, lines = self.judged(self.out)
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual([ln.split(":")[0] for ln in lines[:-4] if not ln.endswith(": ok")],
                         failed_rows)
        self.assertEqual(lines[-4], "judge: FAILED, %d plays" % len(failed_rows))
        # then the spring read again (plan 13.18.5, R82): a line an axis and its finding
        self.assertEqual([ln.split(":")[0] for ln in lines[-3:]], ["spring, y", "spring, x", "spring"])
        self.assertEqual(lines[-1], 'spring: found 10000, why ""')
        for s in ("periodic", "bursts"):                 # the same words, play by play
            for row in r["steps"][s]["rows"]:
                self.assertIn("%s, %s: %s" % (s, row["name"], "; ".join(row["failed"]) or "ok"),
                              lines)

    def test_R76_judge_passes_a_passing_file_and_refuses_one_with_no_trace(self):
        code, r = self.from_smoke()
        self.assertEqual(code, bench.EXIT_OK, self.said)
        self.assertNotIn("failed_steps", r)
        before = sorted(p.name for p in self.tmp.iterdir())
        p = subprocess.run([sys.executable, str(bench.ENTRY), "bench", "--judge", str(self.out)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.strip().splitlines()[-4], "judge: ok")
        self.assertEqual(p.stdout.strip().splitlines()[-1], 'spring: found 10000, why ""')
        self.assertEqual(len(p.stdout.strip().splitlines()), 13 + 33 + 1 + 3)   # RW8: 2 + 18
        for s in ("periodic", "bursts"):                      # as K3's file: figures, no reads
            for row in r["steps"][s]["rows"]:
                row.pop("trace")
        bare = self.tmp / "bare.json"
        bare.write_text(json.dumps(r), encoding="utf-8")
        self.assertEqual(self.judged(bare)[0], bench.EXIT_OK)     # judged for its spring alone
        r["steps"].pop("spring")
        bare.write_text(json.dumps(r), encoding="utf-8")
        self.assertEqual(self.judged(bare)[0], bench.EXIT_USAGE)
        self.assertEqual(self.judged(self.tmp / "missing.json")[0], bench.EXIT_USAGE)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()),
                         sorted(before + ["bare.json"]))
        args = types.SimpleNamespace(judge=str(self.out), child=None, step="smoke", from_step=None,
                                     fake=True, out=None)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(bench.cmd_bench(args), bench.EXIT_USAGE)        # --judge goes alone

    def test_R76_judge_opens_nothing_and_decides_by_play_proof_alone(self):
        code, r = self.from_smoke()
        self.assertEqual(code, bench.EXIT_OK, self.said)
        no = mock.Mock(side_effect=AssertionError("opened"))
        args = types.SimpleNamespace(judge=str(self.out), child=None, step=None, from_step=None,
                                     fake=False, out=None)
        with mock.patch.object(bench, "FakeBenchBase", no), mock.patch.object(bench, "HidStick", no), \
                mock.patch.object(bench, "_real_base", no), \
                mock.patch.object(bench, "scales_missing", no), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(bench.cmd_bench(args), bench.EXIT_OK)
        self.assertIn("judge: ok\n", said.getvalue())
        self.assertTrue(said.getvalue().endswith('spring: found 10000, why ""\n'))
        real = bench._play_proof

        def stricter(*a, **kw):
            out = real(*a, **kw)
            out["failed"] = out["failed"] + ["a rule of the one judge"]
            return out
        with mock.patch.object(bench, "_play_proof", stricter):
            code, lines = self.judged(self.out)
        self.assertEqual((code, lines[-4]), (bench.EXIT_FAIL, "judge: FAILED, 46 plays"))

    def test_R76_a_stick_not_back_still_ends_the_run_at_that_step(self):
        for steps, where in ((("periodic", "bursts"), "periodic"), (("response", "push"), "response")):
            self.record("bench-g.json", PASSED)
            b = self.bench()
            real = bench.Bench.periodic

            def parks(bb, *a):
                real(bb, *a)
                bb.stick.bump = ("y", 0.02)           # parked 2 % out: never back within 1 %
            with mock.patch.object(bench.Bench, "periodic", parks):
                self.assertEqual(b.run(steps), bench.EXIT_FAIL)
            r = self.result()
            self.assertEqual(list(r["steps"]), [where])
            self.assertIs(r["steps"][where]["halt"], True)
            self.assertNotIn("failed_steps", r)
            self.assertEqual(r["stopped"], "BenchStop: %s failed" % where)
            self.assertEqual(len(r["steps"][where]["rows"]), 1)


# --- plan 13.20 (tuning round 1, stage R1): the play's clock, rule 3's words, short bursts ------

def made(play, every=17.7, start=5.0, until=900.0, axis="y", other=0.0, cross=None):
    """A made trace read every `every` ms from `start`: `play(t)` the commanded axis's reading in
    commands (OWN), the other axis `other` off its rest in every read, or `cross(t)` commands."""
    out, t = [], start
    while t <= until:
        v = round(play(t) * OWN, 4)
        o = round(cross(t) * OWN if cross else other, 4)
        out.append([round(t, 1), v if axis == "x" else o, v if axis == "y" else o])
        t += every
    return out


def square(start, period, stop):
    """+1 for the first half of each period from `start`, -1 for the second, until `stop`."""
    return lambda t: (1.0 if ((t - start) % period) < period / 2.0 else -1.0) \
        if start <= t < stop else 0.0


def sine(start, period, stop):
    return lambda t: math.sin(2 * math.pi * (t - start) / period) if start <= t < stop else 0.0


def with_hold(drive, stop, side, share=0.7, fall_ms=140.0):
    """`drive` until `stop`, then `share` of a command on `side` falling to 0 over `fall_ms`."""
    return lambda t: drive(t) if t < stop else (
        side * share * (1 - (t - stop) / fall_ms) if t < stop + fall_ms else 0.0)


def burst(tr, period, length, axis="y", name="kick", stick=None):
    return bench._play_proof(tr, {"x": 0.0, "y": 0.0}, axis, 7.5, period, length,
                             bench.BURST_FLIPS, name, "burst", stick=stick)


KICK_A = with_hold(square(47.0, 100, 147.0), 147.0, +1)      # R97 (a): last half negative
KICK_D = with_hold(square(47.0, 100, 267.0), 267.0, -1)      # (d): 120 ms past, last half positive


class OnsetClock(unittest.TestCase):
    """R97 (plan 13.20 BR1, with the lead's bound ONSET_MAX_MS): every time rule of a play counts
    from its onset, on made traces read every 17.7 ms. Break: `t_on = 0` fails (a) "went on past
    its length" and (b), (c) "shows on the other axis"."""

    def test_R97_a_square_starting_47_ms_late_with_the_springs_hold_passes(self):
        p = burst(made(KICK_A), 100, 100)
        self.assertEqual(p["failed"], [])
        self.assertEqual(p["onset_ms"], 58.1)          # recorded from the send, as before
        self.assertEqual(p["late_flips"], [])

    def test_R97_b_a_50_ms_square_from_51_ms_after_a_read_at_rest(self):
        tr = made(square(51.0, 50, 101.0), start=34.0, other=0.0003)
        self.assertEqual(tr[0][2], 0.0)                  # the read at 34 ms is at rest
        p = burst(tr, 50, 50, name="proximity major")
        self.assertEqual(p["failed"], [])
        self.assertGreaterEqual(p["reads"], 2)

    def test_R97_c_a_30_ms_sine_from_22_ms_no_read_before_33(self):
        p = burst(made(sine(22.0, 30, 52.0), start=33.0, other=0.0003), 30, 30, name="proximity")
        self.assertEqual(p["failed"], [])
        self.assertEqual(p["onset_ms"], 33.0)

    def test_R97_d_the_drive_going_on_120_ms_past_its_length_fails(self):
        p = burst(made(KICK_D), 100, 100)
        self.assertEqual(len(p["failed"]), 1)
        self.assertTrue(p["failed"][0].startswith(
            "the kick burst went on past its length (a flip at "), p["failed"])

    def test_R97_e_a_400_ms_play_from_40_ms_cut_150_short_ended_early(self):
        p = burst(made(square(40.0, 100, 290.0)), 100, 400, name="engines on")
        self.assertEqual(p["failed"], ["the engines on burst ended early (%s ms, 400 expected)"
                                       % p["end_ms"]])

    def test_R97_f_a_play_on_the_other_axis_fails(self):
        p = burst(made(lambda t: 0.0, cross=square(40.0, 100, 440.0)), 100, 400)
        self.assertEqual(p["failed"][-1], "the kick burst does not show in the torque reading")
        for start, period, length in ((22.0, 30, 30), (40.0, 100, 400)):   # 13.20.8 attack 2
            drive = square(start, period, start + length)
            p = burst(made(lambda t, d=drive: 0.4 * d(t), cross=drive), period, length)
            self.assertEqual(p["failed"], ["the kick burst shows on the other axis"],
                             (period, length))

    def test_R97_an_over_play_is_still_caught_from_the_onset(self):
        """13.20.8 attack 1: a drive going on more than 100 ms past its length fails at 20 to
        120 ms periods, for one, two and five periods, starting 0 to 52 ms after the send. (At
        exactly 100 ms on a 100 ms period its one flip falls on the line, onset + length + 50, and
        is not counted, from the onset as it was from the send: T757's finding, as V4 has it.)"""
        for over in (101.0, 120.0):
            for period in (20, 40, 60, 80, 100, 120):
                for n in (1, 2, 5):
                    for start in (0.0, 12.0, 30.0, 52.0):
                        length = n * period
                        tr = made(square(start, period, start + length + over), every=1.0)
                        p = burst(tr, period, length)
                        self.assertTrue(any("went on past its length" in w for w in p["failed"]),
                                        (over, period, n, start, p["failed"]))

    def test_R97_the_cap_keeps_an_aliased_onset_from_hiding_an_over_play(self):
        """T757 (the lead's ruling, about 9:58 PM): a 35 ms sine read every 17.7 ms first reads over
        the floor at 177 ms. With the clock started there, a drive going on 120 ms past its 500 ms
        would pass; from ONSET_MAX_MS it fails. Without the over-play the same play passes (not
        "ended early"). Break: the cap removed, or raised past the onsets seen."""
        tr = made(sine(0.0, 35, 620.0), start=0.0, until=1100.0)
        p = burst(tr, 35, 500, axis="y", name="beam scrape")
        self.assertEqual(p["onset_ms"], 177.0)
        self.assertTrue(any(w.startswith("the beam scrape burst went on past its length (a flip at")
                            for w in p["failed"]), p["failed"])
        p = burst(made(sine(0.0, 35, 500.0), start=0.0, until=1100.0), 35, 500, name="beam scrape")
        self.assertEqual((p["onset_ms"], p["failed"]), (177.0, []))

    def test_R97_the_cap_is_the_latest_onset_seen(self):
        """ONSET_MAX_MS is 52: the onsets of K3b, K6 and K6b run 12.0 to 52.9 ms (plan 13.20 Y4)."""
        self.assertEqual(bench.ONSET_MAX_MS, 52)
        self.assertEqual(bench.SHORT_BURST_MS, 60)
        self.assertEqual(bench.SHORT_TRIES, 3)
        for name, v in (("LENGTH_EARLY_MS", 60), ("LENGTH_LATE_MS", 50), ("QUIET_MS", 300),
                        ("LATE_DEAD", 0.5), ("REST_SHIFT", 0.5), ("AXIS_RATIO", 3)):
            self.assertEqual(getattr(bench, name), v, name)     # BR1 widens no rule


class RuleThreeWords(unittest.TestCase):
    """R98 (plan 13.20 BR2): rule 3's words say where the play began and how far out the stick
    went after it."""

    def test_R98_the_stick_up_to_1_8_percent(self):
        stick = [[0.4, 0.3], [100.0, 0.5], [170.0, -1.5], [250.0, 0.1], [1000.0, 0.3]]
        p = burst(made(KICK_D), 100, 100, stick=stick)
        self.assertRegex(p["failed"][0], r"^the kick burst went on past its length \(a flip at "
                         r"\d+\.\d ms, onset 58\.1 ms, 100 expected; the stick up to 1\.8 % of "
                         r"travel out after it\)$")

    def test_R98_a_still_stick_and_no_stick(self):
        p = burst(made(KICK_D), 100, 100, stick=[[0.4, 0.0], [1000.0, 0.0]])
        self.assertTrue(p["failed"][0].endswith(
            ", onset 58.1 ms, 100 expected; the stick up to 0.0 % of travel out after it)"))
        p = burst(made(KICK_D), 100, 100)
        self.assertTrue(p["failed"][0].endswith(", onset 58.1 ms, 100 expected)"), p["failed"])
        # only the places later than the clock's onset + length count: a swing inside the play
        p = burst(made(KICK_D), 100, 100, stick=[[0.4, 0.0], [120.0, 3.0], [1000.0, 0.0]])
        self.assertTrue(p["failed"][0].endswith("the stick up to 0.0 % of travel out after it)"))


class ShortBursts(Tmp):
    """R99 (plan 13.20 BR3) on the fake: FakeBenchBase's `miss_short` knob (the first n periodics
    shorter than SHORT_BURST_MS give no reading). Break: SHORT_TRIES 1."""

    def bursts(self, **attrs):
        self.record("bench-g.json", PASSED)
        b = self.bench(attrs=attrs)
        return b.run(("bursts",)), self.result()

    def test_R99_the_knob_is_off_by_default_and_every_burst_row_has_tries_1(self):
        self.assertEqual(bench.FakeBenchBase(bench.SimClock()).miss_short, 0)
        code, r = self.bursts()
        self.assertEqual(code, bench.EXIT_OK)
        self.assertEqual({row["tries"] for row in r["steps"]["bursts"]["rows"]}, {1})

    def test_R99_missed_twice_shows_on_the_third_play(self):
        code, r = self.bursts(miss_short=2)
        self.assertEqual(code, bench.EXIT_OK, r["steps"]["bursts"]["failed"])
        rows = rows_of(r, "bursts")
        first = next(n for n, row in rows.items() if row["duration_ms"] < bench.SHORT_BURST_MS)
        self.assertEqual(first, "tool mode")
        self.assertEqual((rows[first]["tries"], rows[first]["failed"]), (3, []))
        self.assertIsNotNone(rows[first]["onset_ms"])
        self.assertEqual({n: row["tries"] for n, row in rows.items() if n != first},
                         {n: 1 for n in rows if n != first})

    def test_R99_missed_three_times_fails_with_the_count_and_judge_says_the_same(self):
        code, r = self.bursts(miss_short=3)
        self.assertEqual(code, bench.EXIT_FAIL)
        words = "the tool mode burst does not show in the torque reading (3 plays)"
        self.assertEqual(r["steps"]["bursts"]["failed"], [words])
        self.assertEqual(rows_of(r, "bursts")["tool mode"]["tries"], 3)
        lines = []
        self.assertEqual(bench.judge(self.out, say=lines.append), bench.EXIT_FAIL)
        self.assertIn("bursts, tool mode: " + words, lines)
        self.assertIn("judge: FAILED, 1 plays", lines)

    def test_R99_a_burst_of_60_ms_or_more_that_does_not_show_is_played_once(self):
        code, r = self.bursts(min_play_ms=70)        # 60 and 70 ms: under it, never read
        self.assertEqual(code, bench.EXIT_FAIL)
        rows = rows_of(r, "bursts")
        for name in ("countermeasure", "missile warning"):           # 60 ms: played once
            self.assertEqual(rows[name]["tries"], 1)
            self.assertEqual(rows[name]["failed"],
                             ["the %s burst does not show in the torque reading" % name])
        for name, row in rows.items():
            if row["duration_ms"] < bench.SHORT_BURST_MS:            # under 60: three plays
                self.assertEqual(row["tries"], 3, name)
                self.assertEqual(row["failed"][-1], "the %s burst does not show in the torque "
                                                    "reading (3 plays)" % name)
        self.assertEqual(rows["engines off"]["tries"], 1)            # 70 ms: shows

    def test_R99_a_replay_whose_stick_is_not_back_ends_the_step(self):
        self.record("bench-g.json", PASSED)
        b = self.bench(attrs={"miss_short": 3})
        real, seen = bench.Bench.periodic, []

        def parks(bb, *a):
            real(bb, *a)
            if a[-1] < bench.SHORT_BURST_MS:
                seen.append(a)
                if len(seen) == 2:
                    bb.stick.bump = ("y", 0.02)       # the second play of tool mode: parked out
        with mock.patch.object(bench.Bench, "periodic", parks):
            self.assertEqual(b.run(("bursts",)), bench.EXIT_FAIL)
        r = self.result()
        step = r["steps"]["bursts"]
        self.assertIs(step["halt"], True)
        self.assertEqual((step["rows"][-1]["name"], step["rows"][-1]["tries"]), ("tool mode", 2))
        self.assertEqual(r["stopped"], "BenchStop: bursts failed")

    def test_R99_judge_reads_tries_from_a_stored_row(self):
        row = {"name": "switch", "axis": "y", "bench_size": 7.5, "period_ms": 20,
               "duration_ms": 20, "rest": {"x": 0.0, "y": 0.0}, "mean_pct": 0.0,
               "trace": [[t, 0.0, 0.0] for t in range(5, 700, 18)]}
        for tries, tail in ((3, " (3 plays)"), (2, " (2 plays)"), (1, ""), (None, "")):
            path = Path(self.tmp) / "t.json"
            rec = dict(row, **({} if tries is None else {"tries": tries}))
            path.write_text(json.dumps({"steps": {"bursts": {"rows": [rec]}}}), encoding="utf-8")
            lines = []
            self.assertEqual(bench.judge(path, say=lines.append), bench.EXIT_FAIL)
            self.assertEqual(lines[0], "bursts, switch: the switch burst does not show in the "
                                       "torque reading" + tail)


STORED = Path(__file__).resolve().parents[1] / "data" / "bench"


class StoredRuns(unittest.TestCase):
    """R97 on the base's own files (git-ignored; skipped with a printed line when absent): `bench
    --judge` gives plan 13.20 Y9's lists, each late flip's words with the onset and the stick."""

    def judged(self, name):
        path = STORED / name
        if not path.is_file():
            print("skipped: %s is not on this machine (ffb/data/ is git-ignored)" % name)
            self.skipTest("%s not here" % name)
        lines = []
        return bench.judge(path, say=lines.append), lines

    def failed(self, lines):
        return [ln.split(":")[0] for ln in lines if ln.startswith(("periodic, ", "bursts, "))
                and not ln.endswith(": ok")]

    def test_R97_k6_fails_tunnel_exit_ping_and_fuel_only(self):
        code, lines = self.judged("bench-20261213-213042.json")
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(self.failed(lines), ["bursts, tunnel exit", "bursts, ping", "bursts, fuel"])
        for ln in lines:
            if "went on past its length" in ln:
                self.assertRegex(ln, r"onset \d+\.\d ms, \d+ expected; the stick up to \d+\.\d % "
                                     r"of travel out after it\)$")

    def test_R97_k6b_fails_ping_and_fuel_only(self):
        code, lines = self.judged("bench-20261213-214007.json")
        self.assertEqual(code, bench.EXIT_FAIL)
        self.assertEqual(self.failed(lines), ["bursts, ping", "bursts, fuel"])

    def test_R97_k3b_passes(self):
        code, lines = self.judged("bench-20261213-195614.json")
        self.assertEqual(code, bench.EXIT_OK, lines)


if __name__ == "__main__":
    unittest.main()
