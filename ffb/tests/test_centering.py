"""`centering` (task T835, Architect T832's brief): the pull by deflection, the returns to center and
the bench's center, from made files only (never a file of ffb/data/), and its import list (C1)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import scffb_testlib as tl
from scffb import centering, flight

SCRIPT = str(tl.FFB / "scffb.py")
FULL = 0.8192                      # the reading at full torque (moza.FULL_TORQUE)
TICK = 0.048


def stick(d):
    """A deflection (percent of the way to the stop) as the trace's stick value."""
    return 0.5 + d / 200.0


def torque_for(d, pull):
    """The trace's torque reading whose pull toward center is `pull` % at deflection `d`."""
    return -(1 if d > 0 else -1) * pull / 100.0 * FULL


class Trace:
    """A made trace: one snapshot line (flight.read_trace needs one), then stick lines."""

    def __init__(self):
        self.lines = [{"t": 0.0, "inputs": {"seq": 1}}]
        self.t = 1.0

    def line(self, y, ty=0.0, x=0.0, tx=0.0, dt=TICK):
        self.t += dt
        self.lines.append({"t": round(self.t, 3), "stick": [stick(x), stick(y)],
                           "torque": [tx, ty]})
        return self

    def path(self, ys, dt=TICK):
        for y in ys:
            self.line(y, dt=dt)
        return self

    def write(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            for obj in self.lines:
                fh.write(json.dumps(obj) + "\n")
        return str(path)


def pull_trace(step, slope, sign=1):
    """The stick held still at each 5 % from -60 to 60 (10 lines each, 0 left out), the torque
    giving a pull of step + slope x deflection on y from 20 % out (the fit's range) and of
    slope x deflection alone inside it; `sign` -1 flips the torque."""
    tr = Trace()
    for d in list(range(5, 65, 5)) + [-d for d in range(5, 65, 5)]:
        pull = (step if abs(d) >= 20 else 0) + slope * abs(d)
        for _ in range(10):
            tr.line(d, sign * torque_for(d, pull))
    return tr


# The brief's bench example, with a value not pushed (an empty push) and one skipped (push null).
BENCH = {"stamp": "20261214-183200", "fake": False, "steps": {"scale": {
    "passed": True, "failed_rule": None,
    "info": {"spring": 75, "damper": 40, "inertia": 10, "friction": 10, "centering_on": 1,
             "centering_hands_off": 1, "centering_all": 20, "centering_zone_all": 10},
    "first_moving_pct": {"y": 5.44, "x": 8.0},
    "values": [{"axis": "y", "pct": 12.0, "raw": 3932,
                "push": {"peak": 0.03, "end": -0.021},
                "return": {"back": True, "ms": 229, "rest": {"y": 0.0, "x": 0.0},
                           "min": -0.019, "max": 0.005,
                           "curve": [[0, -0.019], [25, -0.005], [50, 0.0], [75, 0.005]]}},
               {"axis": "y", "pct": 2.4, "push": {}, "return": None},
               {"axis": "y", "pct": 40.0, "push": None, "return": None}]}}}


def bench(**changes):
    obj = json.loads(json.dumps(BENCH))
    scale = obj["steps"]["scale"]
    for key, value in changes.items():
        if key in scale["info"]:
            scale["info"][key] = value
        elif key in ("ms", "max"):
            scale["values"][0]["return"][key] = value
        else:
            obj[key] = value
    return obj


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-centering-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def file(self, name, obj):
        path = self.tmp / name
        if isinstance(obj, Trace):
            return obj.write(path)
        path.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=1),
                        encoding="utf-8")
        return str(path)

    def run_report(self, groups, as_json=False):
        lines = []
        code = centering.report(groups, as_json=as_json, out=lines.append)
        return code, "\n".join(lines)

    def group(self, *paths):
        return centering.analyse("g", paths)


class Pull(Base):
    def test_the_pull_18_plus_059_reads_back_on_both_sides(self):
        g = self.group(self.file("a.jsonl", pull_trace(18, 0.59)))
        fit = g["pull"]["y"]["fit"]
        self.assertAlmostEqual(fit["step"], 18, delta=0.5)
        self.assertAlmostEqual(fit["slope"], 0.59, delta=0.02)
        bins = {b["deflection"]: b for b in g["pull"]["y"]["bins"]}
        self.assertAlmostEqual(bins[20]["pull"], 18 + 0.59 * 20, delta=0.1)
        self.assertEqual(bins[20]["lines"], 18)            # 9 a side: each hold's first line moved
        self.assertEqual(g["pull"]["x"], {"bins": [], "fit": None})   # x at center: no side
        code, text = self.run_report([("g", [self.tmp / "a.jsonl"])])
        self.assertEqual(code, 0)
        self.assertIn("y, a line through the bins from 20 %: step at center 18.0 % of torque, "
                      "slope 0.59 % per %", text)
        self.assertIn("x, a line through the bins from 20 %: too few bins", text)

    def test_the_torque_sign_flipped_gives_a_negative_step(self):
        fit = self.group(self.file("a.jsonl", pull_trace(18, 0.59, sign=-1)))["pull"]["y"]["fit"]
        self.assertAlmostEqual(fit["step"], -18, delta=0.5)
        self.assertAlmostEqual(fit["slope"], -0.59, delta=0.02)

    def test_a_line_pair_moving_at_40_pct_a_second_is_not_counted(self):
        def ramp(per_line):
            tr, d = Trace(), 20.0
            while d <= 60:
                tr.line(d, torque_for(d, 30))
                d += per_line
            return tr
        fast = self.file("fast.jsonl", ramp(40 * 0.05))               # 40 % a second
        slow = self.file("slow.jsonl", ramp(10 * 0.05))               # 10 % a second
        self.assertEqual(centering.pull_samples(flight.read_trace(fast)[1], "y"), [])
        self.assertEqual(len(centering.pull_samples(flight.read_trace(slow)[1], "y")), 80)
        self.assertIn("nothing usable", self.group(fast)["files"][0]["reason"])
        self.assertGreater(sum(b["lines"] for b in self.group(slow)["pull"]["y"]["bins"]), 50)

    def test_a_pair_under_0_1_s_apart_only(self):
        def held(dt):
            tr = Trace()
            for _ in range(12):
                tr.line(30, torque_for(30, 20), dt=dt)
            return flight.read_trace(self.file("a.jsonl", tr))[1]
        self.assertEqual(centering.pull_samples(held(0.11), "y"), [])
        self.assertEqual(len(centering.pull_samples(held(0.09), "y")), 11)

    def test_bins_under_8_lines_are_not_printed_and_the_fit_needs_3(self):
        tr = Trace()
        for d, n in ((20, 9), (30, 8), (40, 7)):
            for _ in range(n + 1):
                tr.line(d, torque_for(d, 20))
        y = self.group(self.file("a.jsonl", tr))["pull"]["y"]
        self.assertEqual([b["deflection"] for b in y["bins"]], [20, 30])
        self.assertIsNone(y["fit"])


class Returns(Base):
    def counts(self, trace):
        g = self.group(self.file("r.jsonl", trace))
        return {tuple(r["band"]): r for r in g["returns"]["y"]}

    def test_50_to_center_over_6_lines_reads_240_ms(self):
        rows = self.counts(Trace().path([0, 50, 50, 50, 50, 40, 30, 20, 10, 0, 0]))
        self.assertEqual((rows[(35, 60)]["count"], rows[(35, 60)]["fastest_ms"],
                          rows[(35, 60)]["tenth_ms"], rows[(35, 60)]["median_ms"]),
                         (1, 240, 240, 240))
        self.assertEqual((rows[(20, 35)]["count"], rows[(60, 100)]["count"]), (0, 0))

    def test_the_negative_side_and_a_swing_past_center(self):
        rows = self.counts(Trace().path([0, -70, -70, -60, -30, 4]))
        self.assertEqual((rows[(60, 100)]["count"], rows[(60, 100)]["median_ms"]), (1, 144))

    def test_a_gap_of_0_3_s_on_the_way_breaks_it(self):
        tr = Trace().path([0, 50, 50, 40, 30]).line(20, dt=0.3).path([10, 0])
        self.assertEqual(sum(r["count"] for r in self.counts(tr).values()), 0)
        tr = Trace().path([0, 50, 50, 40, 30]).line(20, dt=0.19).path([10, 0])
        self.assertEqual(self.counts(tr)[(35, 60)]["count"], 1)

    def test_a_move_back_out_by_5_pct_breaks_it_and_by_under_1_does_not(self):
        self.assertEqual(sum(r["count"] for r in self.counts(
            Trace().path([0, 50, 50, 40, 25, 10, 15, 5, 0])).values()), 0)
        rows = self.counts(Trace().path([0, 50, 50, 40, 25, 10, 10.8, 5, 0]))
        self.assertEqual((rows[(35, 60)]["count"], rows[(35, 60)]["median_ms"]), (1, 288))

    def test_a_hold_under_20_pct_is_no_return(self):
        self.assertEqual(sum(r["count"] for r in self.counts(
            Trace().path([0, 19, 19, 10, 0])).values()), 0)

    def test_the_tenth_is_at_least_one_and_the_median(self):
        found = [(25.0, ms) for ms in (100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1100,
                                       1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000)]
        row = centering.return_table(found)[0]
        self.assertEqual((row["count"], row["fastest_ms"], row["tenth_ms"], row["median_ms"]),
                         (20, 100, 200, 1050))
        row = centering.return_table([(25.0, 300), (30.0, 100)])[0]
        self.assertEqual((row["fastest_ms"], row["tenth_ms"], row["median_ms"]), (100, 100, 200))

    def test_a_start_on_a_band_edge_goes_to_the_band_above(self):
        found = [(20.0, 400), (35.0, 100), (60.0, 200), (100.0, 300)]
        self.assertEqual([row["count"] for row in centering.return_table(found)], [1, 1, 2])

    def test_the_header_says_what_it_cannot_tell(self):
        code, text = self.run_report([("g", [self.file("r.jsonl", Trace().path([0, 50, 0]))])])
        self.assertIn("hand-led and released returns are not told apart", text)
        self.assertIn("about every 48 ms", text)


class Center(Base):
    def test_the_brief_example_reads_in_percent_of_deflection(self):
        c = self.group(self.file("b.json", BENCH))["center"]
        self.assertEqual(len(c["values"]), 1)                 # the empty and the null push left out
        v = c["values"][0]
        self.assertEqual((v["push_pct"], v["held_pct"], v["let_go_pct"], v["ms"],
                          v["past_center_pct"], v["rest_pct"]),
                         (12.0, 4.2, 3.8, 229, 26, {"x": 0.0, "y": 0.0}))
        self.assertEqual(c["first_moving_pct"], {"x": 8.0, "y": 5.44})
        self.assertEqual((c["settings"]["centering_all"], c["settings"]["centering_zone_all"],
                          c["passed"]), (20, 10, True))
        code, text = self.run_report([("g", [self.tmp / "b.json"])])
        self.assertEqual(code, 0)
        self.assertIn("settings: spring 75, damper 40, inertia 10, friction 10, centering on 1, "
                      "hands-off detection 1, strength 20, range 10", text)
        self.assertRegex(text, r"\n  y\s+12\.00\s+4\.2\s+3\.8\s+229\s+26 %\s+0\.0 / 0\.0\n")

    def test_no_crossing_reads_none_and_a_failed_step_its_passed(self):
        obj = bench(max=0.0)
        obj["steps"]["scale"].update(passed=False, failed_rule="moved")
        c = self.group(self.file("b.json", obj))["center"]
        self.assertEqual(c["values"][0]["past_center_pct"], "none")
        code, text = self.run_report([("g", [self.tmp / "b.json"])])
        self.assertIn("scale step passed: no, failed rule: moved", text)

    def test_the_newest_record_of_a_group_is_used(self):
        old = self.file("b1.json", bench(stamp="20261213-170749", centering_all=99))
        new = self.file("b2.json", bench(stamp="20261214-183200"))
        g = self.group(new, old)
        self.assertEqual((g["center"]["stamp"], g["center"]["settings"]["centering_all"]),
                         ("20261214-183200", 20))
        self.assertIn("older, not used", [f for f in g["files"] if f["name"] == "b1.json"][0]
                      ["detail"])

    def test_a_record_without_scale_exits_1_alone_and_0_beside_a_good_trace(self):
        rec = self.file("grip.json", {"stamp": "20261214-141337", "steps": {"grip": {}}})
        code, text = self.run_report([("g", [rec])])
        self.assertEqual(code, 1)
        self.assertIn("grip.json: a bench record with no scale step", text)
        trace = self.file("r.jsonl", Trace().path([0, 50, 50, 40, 30, 20, 10, 0]))
        code, text = self.run_report([("g", [rec, trace])])
        self.assertEqual(code, 0)
        self.assertIn("grip.json: a bench record with no scale step", text)


class Files(Base):
    def test_kind_by_content_and_an_unreadable_file_named_with_the_rest_reported(self):
        bench_as_trace_name = self.file("trace-20261214-000000.jsonl", BENCH)
        broken = self.file("bench-x.json", '{"t": 1, "stick": [0.5, 0.5]}\nnot json\n{"t": 2}\n')
        g = self.group(bench_as_trace_name, broken)
        kinds = {f["name"]: (f["kind"], f["reason"]) for f in g["files"]}
        self.assertEqual(kinds["trace-20261214-000000.jsonl"], ("bench", None))
        self.assertIsNone(kinds["bench-x.json"][0])
        self.assertIn("not a bench record or a trace this can read: line 2 is not a JSON object",
                      kinds["bench-x.json"][1])
        self.assertEqual(g["center"]["values"][0]["ms"], 229)
        missing = self.group(self.tmp / "missing.jsonl")
        self.assertIn("cannot be read", missing["files"][0]["reason"])

    def test_a_trace_with_nothing_usable_is_named(self):
        tr = Trace()
        tr.lines.append({"t": 2.0, "stick": [None, None], "torque": [None, None]})
        g = self.group(self.file("empty.jsonl", tr))
        self.assertIn("nothing usable", g["files"][0]["reason"])
        self.assertEqual(self.run_report([("g", [self.tmp / "empty.jsonl"])])[0], 1)


class BeforeAfter(Base):
    def test_side_by_side_with_the_change(self):
        b = [self.file("b1.json", bench()), self.file("p1.jsonl", pull_trace(18, 0.59))]
        a = [self.file("b2.json", bench(stamp="20261215-090000", centering_all=40, ms=180,
                                        max=0.0)),
             self.file("p2.jsonl", pull_trace(20, 0.65))]
        code, text = self.run_report([("before", b), ("after", a)])
        self.assertEqual(code, 0)
        self.assertIn("== before ==", text)
        self.assertIn("== after ==", text)
        self.assertIn("strength 20 -> 40 (+20)", text)
        self.assertIn("y 12.00 %: held out 4.2 -> 4.2, let go at 3.8 -> 3.8, "
                      "back 229 -> 180 (-49) ms, past center 26 -> none", text)
        self.assertIn("y step at center: 18.0 -> 20.0 (+2.0); slope: 0.59 -> 0.65 (+0.06)", text)
        code, out = self.run_report([("before", b), ("after", a)], as_json=True)
        obj = json.loads(out)
        self.assertEqual(obj["change"]["center"]["values"][0]["ms"],
                         {"before": 229, "after": 180, "change": -49})
        self.assertEqual(obj["change"]["pull"]["y"]["fit"]["slope"],
                         {"before": 0.59, "after": 0.65, "change": 0.06})


class Json(Base):
    def test_json_parses_and_holds_the_same_numbers(self):
        paths = [self.file("b.json", BENCH), self.file("p.jsonl", pull_trace(18, 0.59)),
                 self.file("r.jsonl", Trace().path([0, 50, 50, 40, 30, 20, 10, 0]))]
        code_t, text = self.run_report([("g", paths)])
        code_j, out = self.run_report([("g", paths)], as_json=True)
        self.assertEqual((code_t, code_j), (0, 0))
        g = json.loads(out)["groups"][0]                   # the whole output is one object
        fit = g["pull"]["y"]["fit"]
        self.assertIn("step at center %.1f %% of torque, slope %.2f %% per %%"
                      % (fit["step"], fit["slope"]), text)
        for b in g["pull"]["y"]["bins"]:
            self.assertRegex(text, r"\n  %d %%\s+-\s+%.1f \(%d\)" % (b["deflection"], b["pull"],
                                                                      b["lines"]))
        r = [x for x in g["returns"]["y"] if x["count"]][0]
        self.assertRegex(text, r"\n  y\s+%d-%d %%\s+%d\s+%d\s+%d\s+%d\n" % (
            r["band"][0], r["band"][1], r["count"], r["fastest_ms"], r["tenth_ms"],
            r["median_ms"]))
        v = g["center"]["values"][0]
        self.assertRegex(text, r"\n  y\s+%.2f\s+%.1f\s+%.1f\s+%d\s+%d %%" % (
            v["push_pct"], v["held_pct"], v["let_go_pct"], v["ms"], v["past_center_pct"]))


ENTRY = textwrap.dedent(r"""
    import importlib.util, io, json, sys
    from contextlib import redirect_stdout
    ffb, path = sys.argv[1:3]
    spec = importlib.util.spec_from_file_location("scffb_entry", ffb + "/scffb.py")
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    out = io.StringIO()
    with redirect_stdout(out):
        code = entry.main(["centering", path])
    names = ("scffb.moza", "scffb.sources", "scffb.hold", "scffb.service", "scffb.sdkfile",
             "ctypes")
    print(json.dumps({"code": code, "loaded": sorted(m for m in names if m in sys.modules),
                      "centering": "scffb.centering" in sys.modules}))
""")


class Command(Base):
    def cli(self, *args):
        return subprocess.run([sys.executable, SCRIPT, "centering"] + list(args),
                              capture_output=True, text=True, timeout=60)

    def test_C1_imports_no_device_module(self):
        path = self.file("r.jsonl", Trace().path([0, 50, 50, 40, 30, 20, 10, 0]))
        out = subprocess.run([sys.executable, "-c", ENTRY, str(tl.FFB), path],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertEqual(json.loads(out.stdout.strip().splitlines()[-1]),
                         {"code": 0, "loaded": [], "centering": True})
        source = (tl.PACKAGE / "centering.py").read_text(encoding="utf-8")
        imports = [x.strip() for x in source.splitlines() if re.match(r"\s*(import|from)\s", x)]
        for name in ("moza", "sources", "hold", "service", "sdkfile", "ctypes", "bench"):
            self.assertFalse([x for x in imports if re.search(r"\b%s\b" % name, x)], name)

    def test_full_torque_is_mozas(self):
        text = (tl.PACKAGE / "moza.py").read_text(encoding="utf-8")
        self.assertEqual(float(re.search(r"^FULL_TORQUE = ([0-9.]+)", text, re.M).group(1)),
                         centering.FULL_TORQUE)

    def test_usage_and_the_json_flag_through_the_dispatcher(self):
        path = self.file("b.json", BENCH)
        self.assertEqual(self.cli("--before", path).returncode, 2)
        self.assertEqual(self.cli(path, "--before", path, "--after", path).returncode, 2)
        out = self.cli(path, "--json")
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertEqual(json.loads(out.stdout)["groups"][0]["center"]["values"][0]["ms"], 229)

    def test_C6_the_newest_scale_record_and_the_two_newest_traces(self):
        data = self.tmp / "data"
        (data / "bench").mkdir(parents=True)
        (data / "trace").mkdir()
        (data / "bench" / "bench-20261214-100000.json").write_text(
            json.dumps(bench(stamp="20261214-100000")), encoding="utf-8")
        (data / "bench" / "bench-20261214-110000.json").write_text(
            json.dumps({"stamp": "20261214-110000", "steps": {"grip": {}}}), encoding="utf-8")
        (data / "bench" / "bench-20261214-120000.json").write_text(
            json.dumps(bench(stamp="20261214-120000", fake=True)), encoding="utf-8")
        for name in ("trace-20261214-010000.jsonl", "trace-20261214-020000.jsonl",
                     "trace-20261214-030000.jsonl"):
            Trace().path([0, 50, 50, 40, 30, 20, 10, 0]).write(data / "trace" / name)
        out = self.cli("--data", str(data))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("bench-20261214-100000.json: bench record", out.stdout)
        for name in ("bench-20261214-110000", "bench-20261214-120000", "trace-20261214-010000"):
            self.assertNotIn(name, out.stdout)
        self.assertIn("trace-20261214-020000.jsonl: trace", out.stdout)
        self.assertIn("trace-20261214-030000.jsonl: trace", out.stdout)
        self.assertRegex(out.stdout, r"\n  y\s+35-60 %\s+2\s+240\s+240\s+240\n")   # pooled
        empty = self.cli("--data", str(self.tmp / "nothing"))
        self.assertEqual(empty.returncode, 1, empty.stdout + empty.stderr)
        self.assertIn("Not found: no bench record with a scale step", empty.stdout)
        self.assertIn("Not found: no trace in", empty.stdout)


if __name__ == "__main__":
    unittest.main()
