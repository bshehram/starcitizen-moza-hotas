"""The frame-rate reading core (T619 stage F1): `scdash/frames.py` and `scdash.py frames`.

Every frame, row, run file, CSV, settings file and log line here is invented and built in the test;
no figure comes from a real capture. Run with
`python -m unittest discover -s dashboard/tests -p "test_frames.py"`.
"""
import scdash_testlib  # noqa: F401  (the browser tripwire and the service fence)
import builtins
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import canaries  # noqa: E402
from scdash import frames, telemetry_auth, winutil  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "scdash.py"
T0 = 1765510205                      # an invented start, whole seconds, UTC
OFF = 7.3                            # a refresh interval (ms) no invented frame time below sits on: with it
                                     # a second of 5 frames or more is not locked, so its waitless frames read cpu
R60 = 1000.0 / 60                    # a 60 Hz screen's refresh interval


def frame(ms, kind):
    """One invented frame (frame_ms, cpu_busy_ms, cpu_wait_ms, gpu_busy_ms, shown) of a given reading."""
    return {"gpu": (ms, ms * 0.6, ms * 0.02, ms * 0.95, True),
            "cpu": (ms, ms * 0.98, ms * 0.02, ms * 0.5, True),
            "cap": (ms, ms * 0.5, ms * 0.5, ms * 0.4, True),
            "drop": (ms, ms * 0.5, ms * 0.1, ms * 0.5, False)}[kind]


def rows_of(seconds, ms, kind, t0=T0):
    """`seconds` rows of frames all `ms` long, all of one reading (as many as fit in a second)."""
    per = max(1, int(1000 // ms))
    return [frames.second_row(t0 + i, [frame(ms, kind)] * per, refresh_ms=OFF) for i in range(seconds)]


def write_lines(path, lines, tail=""):
    path.write_bytes(("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in lines) + tail).encode())
    return path


def head(settings=None, picture=None, v=1):
    return {"k": "head", "v": v, "start": T0, "pid": 4242, "source": "pmapi",
            "settings": settings if settings is not None else {"SysSpec": "3", "Upscaling": "2", "VSync": None},
            "picture": picture if picture is not None else {"renderer": "Vulkan", "mode": "Borderless", "scale": 0.67},
            "rules": {"gpu": 0.9, "wait": 0.1}}


def place(t, code, name, seat):
    return {"k": "place", "t": t, "code": code, "name": name, "seat": seat}


class Folder(unittest.TestCase):
    def folder(self):
        d = Path(tempfile.mkdtemp(prefix="scdash-frames-"))
        self.addCleanup(shutil.rmtree, d, True)
        return d


# ---------------------------------------------------------------------------- one frame


class Classify(unittest.TestCase):
    """The ruling of 2026-12-11 on "capped": drop, gpu, wait, lock, not known, cpu, in that order."""

    def test_one_frame_per_reading(self):
        for kind in ("gpu", "cpu", "cap", "drop"):
            ms, _busy, wait, gpu, shown = frame(16.0, kind)
            self.assertEqual(frames.classify(ms, wait, gpu, shown, False), kind)
        ms, _busy, wait, gpu, shown = frame(16.0, "cpu")
        self.assertEqual(frames.classify(ms, wait, gpu, shown, None), "unk")
        self.assertEqual(frames.classify(ms, wait, gpu, shown, True), "cap")

    def test_gpu_busy_at_exactly_0_90_is_gpu_bound_and_just_under_is_not(self):
        self.assertEqual(frames.classify(10.0, 0.0, 9.0, True, False), "gpu")
        self.assertEqual(frames.classify(10.0, 0.0, 8.999, True, False), "cpu")

    def test_cpu_wait_at_exactly_0_10_is_capped_and_just_under_is_not(self):
        self.assertEqual(frames.classify(10.0, 1.0, 5.0, True, False), "cap")
        self.assertEqual(frames.classify(10.0, 0.999, 5.0, True, False), "cpu")
        self.assertEqual(frames.classify(10.0, 1.0, 5.0, True, None), "cap")      # a wait needs no lock reading
        self.assertEqual(frames.classify(10.0, 0.999, 5.0, True, None), "unk")

    def test_the_order_of_the_steps(self):
        self.assertEqual(frames.classify(10.0, 5.0, 9.5, True, True), "gpu")      # gpu before wait and lock
        self.assertEqual(frames.classify(10.0, 0.0, 10.0, False, True), "drop")   # drop before all
        self.assertEqual(frames.classify(10.0, 0.0, 5.0, True, True), "cap")      # locked: held to the grid

    def test_a_value_that_is_not_a_finite_number_or_a_bad_lock_raises(self):
        for bad in ((math.nan, 0.0, 1.0), (10.0, math.inf, 1.0), (10.0, 0.0, -math.inf), (10.0, None, 1.0),
                    ("10", 0.0, 1.0), (True, 0.0, 1.0), (10.0, 0.0, math.nan), (0, 0.0, 1.0), (-1.0, 0.0, 1.0)):
            with self.assertRaises(ValueError, msg=repr(bad)):
                frames.classify(*bad, True, False)
        with self.assertRaises(ValueError):
            frames.classify(math.nan, 0.0, 1.0, False, None)
        for lock in (1, 0, "yes"):
            with self.assertRaises(ValueError):
                frames.classify(10.0, 0.0, 1.0, True, lock)


class LockedSecond(unittest.TestCase):
    """`frames.locked_second` and the five tests of the ruling."""

    def test_a_second_on_the_grid_with_cpu_wait_near_0_reads_cap(self):
        on = [(R60, R60 * 0.97, 0.15, R60 * 0.5, True)] * 50 + [(2 * R60, 2 * R60 * 0.99, 0.15, R60, True)] * 5
        row = frames.second_row(T0, on, refresh_ms=R60)
        self.assertEqual((row["lock"], row["cap"], row["cpu"], row["unk"]), (1, row["ms"], 0.0, 0.0))

    def test_the_same_frames_with_no_refresh_rate_read_unknown(self):
        on = [(R60, R60 * 0.97, 0.15, R60 * 0.5, True)] * 60
        row = frames.second_row(T0, on)
        self.assertEqual((row["lock"], row["unk"], row["cap"], row["cpu"]), (None, row["ms"], 0.0, 0.0))
        self.assertIsNone(frames.locked_second([R60] * 60, None))

    def test_a_second_of_4_frames_has_no_lock_reading(self):
        self.assertIsNone(frames.locked_second([R60] * 4, R60))
        self.assertTrue(frames.locked_second([R60] * 5, R60))
        row = frames.second_row(T0, [(R60, R60 * 0.97, 0.15, R60 * 0.5, True)] * 4, refresh_ms=R60)
        self.assertEqual((row["lock"], row["unk"]), (None, row["ms"]))

    def test_frames_spread_off_the_grid_read_cpu(self):
        spread = [R60 * x for x in (1.3, 1.5, 1.2, 1.7, 1.4)] * 10
        self.assertIs(frames.locked_second(spread, R60), False)
        row = frames.second_row(T0, [(t, t * 0.97, 0.15, t * 0.5, True) for t in spread], refresh_ms=R60)
        self.assertEqual((row["lock"], row["cpu"], row["cap"], row["unk"]), (0, row["ms"], 0.0, 0.0))

    def test_a_frame_at_exactly_6_percent_of_r_from_a_multiple_counts_as_on_it(self):
        # 3 frames on the grid and 2 at the edge: 5 of 5 on is locked, 3 of 5 would not be.
        for edge in (10.6, 9.4, 20.6, 19.4):
            self.assertIs(frames.locked_second([10.0] * 3 + [edge] * 2, 10.0), True, edge)
        for past in (10.61, 9.39, 20.61):
            self.assertIs(frames.locked_second([10.0] * 3 + [past] * 2, 10.0), False, past)
        self.assertIs(frames.locked_second([R60] * 3 + [R60 * 1.06] * 2, R60), True)

    def test_80_percent_on_the_grid_is_locked_and_the_multiple_is_at_least_1(self):
        self.assertIs(frames.locked_second([10.0] * 4 + [15.0], 10.0), True)
        self.assertIs(frames.locked_second([10.0] * 7 + [15.0] * 2, 10.0), False)    # 7 of 9: 78 %
        self.assertIs(frames.locked_second([10.0] * 31 + [15.0] * 9, 10.0), False)   # 31 of 40: 77.5 %
        self.assertIs(frames.locked_second([10.0] * 32 + [15.0] * 8, 10.0), True)    # 32 of 40: 80 %
        self.assertIs(frames.locked_second([0.5] * 5, 10.0), False)                 # nearest k would be 0

    def test_no_refresh_rate_that_is_not_a_number_above_0(self):
        for r in (None, 0, -16.7, math.nan, math.inf, True, "16.7"):
            self.assertIsNone(frames.locked_second([16.7] * 10, r), r)
        with self.assertRaises(ValueError):
            frames.locked_second([16.7] * 4 + [math.nan], 16.7)


class Bands(unittest.TestCase):
    def test_the_constants_are_the_designs(self):
        self.assertEqual((frames.GPU_BOUND, frames.CPU_WAIT, frames.NAMED_AT), (0.90, 0.10, 0.60))
        self.assertEqual((frames.GAIN, frames.GAIN_ONCE, frames.NOISE_FLOOR, frames.MIN_STRETCH),
                         (0.10, 0.20, 0.05, 60))
        self.assertEqual((frames.BAND_BASE, frames.BAND_RATIO, frames.BANDS), (2.0, 1.05, 114))

    def test_each_band_starts_at_its_edge(self):
        for i in range(frames.BANDS):
            start = 2.0 * 1.05 ** i
            self.assertEqual(frames.band(start), i, i)
            if i:
                self.assertEqual(frames.band(start * (1 - 1e-9)), i - 1, i)

    def test_band_0_holds_everything_shorter_and_the_last_everything_longer(self):
        self.assertEqual(frames.band(0.5), 0)
        self.assertEqual(frames.band(2.09), 0)
        self.assertEqual(frames.band(2.1), 1)
        self.assertEqual(frames.band(10_000.0), 113)
        self.assertEqual(frames.band(2.0 * 1.05 ** 113), 113)
        self.assertEqual(frames.band(2.0 * 1.05 ** 113 * 0.999), 112)

    def test_a_bands_middle_is_its_geometric_middle(self):
        self.assertAlmostEqual(frames.band_middle(0), 2.0 * 1.05 ** 0.5)
        self.assertAlmostEqual(frames.band_middle(113), 2.0 * 1.05 ** 113.5)
        for i in (0, 40, 113):
            self.assertEqual(frames.band(frames.band_middle(i)), i)

    def test_no_band_outside_0_to_113(self):
        for bad in (-1, 114, 1.0, True, None):
            with self.assertRaises(ValueError):
                frames.band_middle(bad)
        with self.assertRaises(ValueError):
            frames.band(math.inf)


# ---------------------------------------------------------------------------- one second


class SecondRow(unittest.TestCase):
    def test_the_row_of_a_second(self):
        row = frames.second_row(T0, [(10.04, 5.0, 0.0, 9.5, True), (20.0, 5.0, 5.0, 5.0, True),
                                     (16.0, 15.9, 0.5, 5.0, True), (30.0, 1.0, 1.0, 1.0, False)])
        # 4 frames: no lock reading, so the waitless frame that is not GPU-bound reads unknown
        self.assertEqual(row, {"k": "s", "t": T0, "n": 4, "ms": 76.0, "max": 30.0, "gpu": 10.0, "cpu": 0.0,
                               "cap": 20.0, "unk": 16.0, "lock": None, "drop": 1,
                               "h": {str(frames.band(10.04)): 1, str(frames.band(16.0)): 1,
                                     str(frames.band(20.0)): 1, str(frames.band(30.0)): 1}})
        self.assertEqual(list(row["h"]), sorted(row["h"], key=int))

    def test_the_histogram_counts_every_frame_and_floats_are_rounded_to_a_tenth(self):
        row = frames.second_row(T0, [(16.66, 8.0, 0.1, 16.0, True)] * 60)
        self.assertEqual(sum(row["h"].values()), row["n"])
        self.assertEqual(row["ms"], 999.6)
        self.assertEqual(row["gpu"], 999.6)
        self.assertEqual(row["max"], 16.7)

    def test_an_empty_second_is_none(self):
        self.assertIsNone(frames.second_row(T0, []))

    def test_the_fixed_signature_takes_positional_tuples_and_a_whole_float_second(self):
        row = frames.second_row(float(T0), iter([(16.0, 8.0, 0.1, 16.0, True)]))
        self.assertEqual(row["t"], T0)
        self.assertIsInstance(row["t"], int)

    def test_a_second_that_is_not_whole_or_a_bad_frame_raises(self):
        with self.assertRaises(ValueError):
            frames.second_row(T0 + 0.5, [(16.0, 8.0, 0.1, 16.0, True)])
        with self.assertRaises(ValueError):
            frames.second_row(T0, [(0.0, 8.0, 0.1, 16.0, True)])


# ---------------------------------------------------------------------------- figures


class Figures(unittest.TestCase):
    def test_a_median_and_a_1_percent_low_within_2_5_percent_for_10000_frame_times(self):
        for seed in (619, 620, 621, 622, 623):
            rng = random.Random(seed)
            times = [rng.lognormvariate(math.log(18.0), 0.35) for _ in range(10_000)]
            rows = [frames.second_row(T0 + i, [(t, t * 0.5, 0.0, t * 0.95, True) for t in times[i * 50:(i + 1) * 50]])
                    for i in range(200)]
            ranked = sorted(times)
            median = ranked[math.ceil(0.5 * len(ranked)) - 1]        # nearest rank
            low = 1000.0 / ranked[math.ceil(0.99 * len(ranked)) - 1]
            hist = frames.histogram(rows)
            got_median = frames.rank_ms(hist, 0.50)
            got_low = 1000.0 / frames.rank_ms(hist, 0.99)
            self.assertLessEqual(abs(got_median - median) / median, 0.025, (seed, got_median, median))
            self.assertLessEqual(abs(got_low - low) / low, 0.025, (seed, got_low, low))
            f = frames.figures(rows)                                 # the figures written: rounded to 0.1
            self.assertEqual((f["median_ms"], f["low1_fps"]), (round(got_median, 1), round(got_low, 1)))
            self.assertEqual((f["frames"], f["seconds"]), (10_000, 200))

    def test_shares_are_of_time_not_of_frame_count(self):
        # 10 short GPU-bound frames (50 ms) against 2 long CPU-bound ones (200 ms): by count GPU-bound
        # holds 10 of 12, by time 50 of 450.
        rows = [frames.second_row(T0, [frame(5.0, "gpu")] * 10 + [frame(200.0, "cpu")] * 2, refresh_ms=OFF)] * 3
        f = frames.figures(rows)
        self.assertEqual(f["gpu_share"], round(50 / 450, 2))
        self.assertEqual(f["cpu_share"], round(400 / 450, 2))
        self.assertEqual(f["reading"], "CPU-bound")

    def test_each_reading_is_named_at_60_percent_and_mixed_below(self):
        for kind, name in (("gpu", "GPU-bound"), ("cpu", "CPU-bound"), ("cap", "capped")):
            other = "cpu" if kind != "cpu" else "gpu"
            at = [frames.second_row(T0, [frame(6.0, kind)] * 6 + [frame(4.0, other)], refresh_ms=OFF)]  # 36 of 40
            self.assertEqual(frames.figures(at)["reading"], name)
        exactly = [frames.second_row(T0, [frame(6.0, "gpu"), frame(4.0, "cap")])]       # 0.60 exactly
        self.assertEqual(frames.figures(exactly)["reading"], "GPU-bound")
        under = [frames.second_row(T0, [frame(5.9, "gpu"), frame(4.1, "cap")])]
        self.assertEqual(frames.figures(under)["reading"], "mixed")
        unknown = [frames.second_row(T0, [frame(6.0, "cpu"), frame(4.0, "gpu")])]      # under 5 frames: no lock
        self.assertEqual(frames.figures(unknown)["reading"], "unknown")

    def test_the_locked_share_is_of_all_the_time(self):
        on = frames.second_row(T0, [(R60, R60, 0.1, R60 * 0.5, True)] * 60, refresh_ms=R60)
        off = frames.second_row(T0 + 1, [(20.0, 19.0, 0.2, 10.0, True)] * 25 + [(20.0, 19.0, 0.2, 10.0, False)] * 25,
                                refresh_ms=R60)                   # half its time in frames not shown
        f = frames.figures([on, off, off, off])
        self.assertEqual(f["locked_share"], round(on["ms"] / (on["ms"] + 3 * off["ms"]), 2))
        self.assertEqual(f["capped_share"], round(on["cap"] / (on["cap"] + 3 * off["cpu"]), 2))
        self.assertEqual(f["unknown_share"], 0.0)

    def test_dropped_frames_are_counted_not_classified(self):
        rows = [frames.second_row(T0, [frame(10.0, "gpu")] * 9 + [frame(10.0, "drop")])]
        f = frames.figures(rows)
        self.assertEqual((f["frames"], f["dropped"], f["gpu_share"]), (10, 1, 1.0))
        self.assertEqual(f["fps"], 100.0)

    def test_the_keys_and_rows_a_reader_cannot_use(self):
        good = rows_of(3, 20.0, "gpu")
        bad = [{"k": "s", "t": T0, "n": "5"}, dict(good[0], ms=-1.0), dict(good[0], h={"200": 1}),
               dict(good[0], h={}), dict(good[0], gpu=math.nan), dict(good[0], lock=2), dict(good[0], lock=True),
               {k: v for k, v in good[0].items() if k != "unk"}, {k: v for k, v in good[0].items() if k != "lock"},
               "a string"]
        f = frames.figures(good + bad)
        self.assertEqual(sorted(f), sorted(["seconds", "frames", "fps", "median_ms", "low1_fps", "gpu_share",
                                            "cpu_share", "capped_share", "unknown_share", "locked_share", "reading",
                                            "dropped"]))
        self.assertEqual(f["seconds"], 3)
        self.assertIsNone(frames.figures(bad))


# ---------------------------------------------------------------------------- run files and places


class RunFiles(Folder):
    def test_a_run_file_cut_mid_line_with_no_end_line(self):
        lines = [head(), place(T0, "Stanton2_Orison", "Orison", False)] + rows_of(61, 20.0, "cpu")
        path = write_lines(self.folder() / "run.jsonl", lines, tail='{"k":"s","t":%d,"n":5,"ms":10' % (T0 + 61))
        problems = []
        got = list(frames.read_run(path, problems))
        self.assertEqual(len(got), len(lines))
        self.assertEqual(len(problems), 1)
        self.assertIn("cut short", problems[0])
        (reading,) = frames.places(got, run=path.name)
        self.assertEqual(reading["seconds"], 61)
        self.assertEqual(reading["end"], T0 + 60)          # no end line: the latest time seen

    def test_an_unknown_kind_is_skipped_and_the_end_lines_time_is_the_end(self):
        lines = [head(), {"k": "future", "t": T0}, place(T0, "Stanton2_Orison", "Orison", False)] + \
            rows_of(60, 20.0, "cpu") + [{"k": "end", "t": T0 + 99, "why": "game gone", "seconds": 60, "frames": 3000}]
        path = write_lines(self.folder() / "run.jsonl", lines)
        problems = []
        got = list(frames.read_run(path, problems))
        self.assertEqual([x["k"] for x in got].count("future"), 0)
        self.assertIn("unknown kind", problems[0])
        self.assertEqual(frames.places(got)[0]["end"], T0 + 99)

    def test_a_head_of_another_version_is_an_error_that_names_it(self):
        for v in (2, "1", 1.0, None):
            path = write_lines(self.folder() / "run.jsonl", [head(v=v)] + rows_of(2, 20.0, "gpu"))
            with self.assertRaises(ValueError) as caught:
                list(frames.read_run(path))
            self.assertIn("version %s" % json.dumps(v), str(caught.exception))

    def test_a_place_of_59_seconds_is_left_out_and_one_of_60_kept(self):
        lines = [head(), place(T0, "Stanton2_Orison", "Orison", False)] + rows_of(59, 20.0, "cpu") + \
            [place(T0 + 59, "Stanton1_Lorville", "Lorville", False)] + rows_of(60, 25.0, "gpu", T0 + 59)
        got = frames.places(lines, run="run-x.jsonl")
        self.assertEqual([(r["code"], r["seconds"]) for r in got], [("Stanton1_Lorville", 60)])
        self.assertEqual(got[0]["run"], "run-x.jsonl")

    def test_a_places_stretches_are_added_up_and_the_seat_splits_a_place(self):
        lines = [head(), place(T0, "Stanton2_Orison", "Orison", False)] + rows_of(30, 20.0, "cpu") + \
            [place(T0 + 30, "Stanton2_Orison", "Orison", True)] + rows_of(70, 10.0, "gpu", T0 + 30) + \
            [place(T0 + 100, "Stanton2_Orison", "Orison", False)] + rows_of(30, 20.0, "cpu", T0 + 100)
        got = frames.places(lines)
        self.assertEqual([(r["seat"], r["seconds"], r["reading"]) for r in got],
                         [(False, 60, "CPU-bound"), (True, 70, "GPU-bound")])

    def test_rows_before_a_place_line_or_under_a_null_code_are_the_place_unknown(self):
        lines = [head()] + rows_of(40, 20.0, "cpu") + [place(T0 + 40, None, None, None)] + \
            rows_of(20, 20.0, "cpu", T0 + 40)
        (got,) = frames.places(lines)
        self.assertEqual((got["code"], got["name"], got["seat"], got["seconds"]), (None, "unknown", None, 60))

    def test_the_readings_line_has_the_designs_keys_and_the_heads_settings_and_picture(self):
        settings = {"SysSpec": "2", "Upscaling": None}
        picture = {"renderer": "Vulkan", "mode": "Fullscreen", "scale": 1.0}
        lines = [head(settings, picture), place(T0, "Stanton2_Orison", "Orison", False)] + \
            rows_of(30, 20.0, "cpu") + rows_of(30, 25.0, "cpu", T0 + 30)
        (got,) = frames.places(lines, run="run-x.jsonl")
        self.assertEqual(list(got), ["run", "end", "code", "name", "seat", "seconds", "frames", "fps", "median_ms",
                                     "low1_fps", "gpu_share", "cpu_share", "capped_share", "unknown_share",
                                     "locked_share", "reading", "dropped",
                                     "halves_ms", "settings", "picture"])
        self.assertEqual((got["settings"], got["picture"]), (settings, picture))
        self.assertAlmostEqual(got["halves_ms"][0], 20.0, delta=0.5)
        self.assertAlmostEqual(got["halves_ms"][1], 25.0, delta=0.7)

    def test_a_run_with_no_head_has_no_settings(self):
        (got,) = frames.places(rows_of(60, 20.0, "cpu"))
        self.assertEqual((got["settings"], got["picture"]), (None, None))


# ---------------------------------------------------------------------------- PresentMon CSV


APP = ["Application", "ProcessID", "SwapChainAddress", "PresentMode", "SyncInterval", "AllowsTearing",
       "FrameTime", "CPUBusy", "CPUWait", "GPUBusy", "GPUWait", "DisplayedTime"]
CONSOLE = ["Application", "ProcessID", "SwapChainAddress", "PresentRuntime", "SyncInterval", "PresentMode",
           "AllowsTearing", "MsCPUBusy", "MsCPUWait", "MsGPUBusy", "MsBetweenAppStart", "MsGPUWait", "DisplayedTime"]


def csv_frames():
    """Invented frames: 3 seconds' worth of each reading, one dropped, a row of another process."""
    out = []
    for kind, ms in (("gpu", 12.5), ("cpu", 20.0), ("cap", 16.0)):
        for _ in range(int(3000 // ms)):
            out.append(("StarCitizen.exe",) + frame(ms, kind))
    out.insert(10, ("StarCitizen.exe",) + frame(25.0, "drop"))
    out.insert(5, ("dwm.exe", 3.0, 1.0, 0.1, 2.9, True))
    return out


def write_csv(path, columns, rows=None, drop=()):
    columns = [c for c in columns if c not in drop]
    lines = [",".join(columns)]
    for app, ms, busy, wait, gpu, shown in (rows or csv_frames()):
        value = {"Application": app, "ProcessID": "4242", "SwapChainAddress": "0x0000000000ABC000",
                 "PresentMode": "Hardware: Independent Flip", "PresentRuntime": "Other", "SyncInterval": "0",
                 "AllowsTearing": "1", "FrameTime": ms, "MsBetweenAppStart": ms, "CPUBusy": busy, "MsCPUBusy": busy,
                 "CPUWait": wait, "MsCPUWait": wait, "GPUBusy": gpu, "MsGPUBusy": gpu,
                 "DisplayedTime": ms if shown else "NA"}
        value["GPUWait"] = value["MsGPUWait"] = (
            ms - gpu if isinstance(ms, float) and isinstance(gpu, float) else "NA")
        lines.append(",".join(str(value[c]) for c in columns))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class Csv(Folder):
    def test_either_spelling_gives_the_same_rows(self):
        d = self.folder()
        app = frames.read_csv(write_csv(d / "app.csv", APP))
        console = frames.read_csv(write_csv(d / "console.csv", CONSOLE))
        self.assertEqual(app, console)
        f = frames.figures(app)
        self.assertEqual(f["frames"], 240 + 150 + 187 + 1)          # the dwm.exe row is left out
        self.assertEqual(f["dropped"], 1)
        self.assertEqual([r["t"] for r in app], list(range(len(app))))
        self.assertEqual(f["gpu_share"], round(240 * 12.5 / (240 * 12.5 + 150 * 20 + 187 * 16), 2))

    def test_no_frame_time_column_takes_cpu_busy_plus_cpu_wait(self):
        d = self.folder()
        rows = [("StarCitizen.exe", 20.0, 19.5, 0.5, 10.0, True)] * 120
        full = frames.read_csv(write_csv(d / "a.csv", APP, rows))
        summed = frames.read_csv(write_csv(d / "b.csv", APP, rows, drop=("FrameTime",)))
        self.assertEqual(full, summed)

    def test_a_csv_with_no_gpu_busy_in_either_spelling_names_the_column(self):
        d = self.folder()
        for columns in (APP, CONSOLE):
            path = write_csv(d / "x.csv", columns, drop=("GPUBusy", "MsGPUBusy"))
            with self.assertRaises(ValueError) as caught:
                frames.read_csv(path)
            self.assertIn("GPUBusy or MsGPUBusy", str(caught.exception))

    def test_rows_that_cannot_be_read_are_counted_and_left_out(self):
        d = self.folder()
        rows = [("StarCitizen.exe", 20.0, 10.0, 0.5, 15.0, True)] * 50 + \
            [("StarCitizen.exe", "NA", 10.0, 0.5, 15.0, True), ("StarCitizen.exe", 0.0, 10.0, 0.5, 15.0, True),
             ("StarCitizen.exe", 20.0, 10.0, 0.5, "NA", True)]
        got, skipped, extras = frames.read_csv_detail(write_csv(d / "x.csv", APP, rows))
        self.assertEqual(skipped, 3)
        self.assertEqual(sum(r["n"] for r in got), 50)
        self.assertEqual((extras["present_mode"], extras["sync_interval"], extras["allows_tearing"]),
                         ("Hardware: Independent Flip", "0", "1"))
        self.assertIsNone(extras["gpu_power_avg"])

    def test_a_refresh_rate_reads_the_lock_and_without_one_the_waitless_frames_are_unknown(self):
        d = self.folder()
        path = write_csv(d / "x.csv", APP, [("StarCitizen.exe", R60, R60 * 0.97, 0.15, R60 * 0.5, True)] * 180)
        without = frames.read_csv(path)
        self.assertEqual({(r["lock"], r["unk"] == r["ms"]) for r in without}, {(None, True)})
        held = frames.read_csv(path, hz=60)
        self.assertEqual({(r["lock"], r["cap"] == r["ms"]) for r in held}, {(1, True)})
        self.assertEqual(frames.read_csv(path, hz=144.0)[0]["lock"], 0)
        for bad in (0, -60, math.nan, "60", True):
            with self.assertRaises(ValueError):
                frames.read_csv(path, hz=bad)

    def test_a_frame_not_shown_may_have_no_gpu_figures(self):
        d = self.folder()
        rows = [("StarCitizen.exe", 20.0, 10.0, 0.5, 15.0, True)] * 10 + [("StarCitizen.exe", 20.0, "NA", "NA", "NA",
                                                                           False)]
        got, skipped, _extras = frames.read_csv_detail(write_csv(d / "x.csv", APP, rows))
        self.assertEqual((skipped, got[0]["drop"], got[0]["n"]), (0, 1, 11))


# ---------------------------------------------------------------------------- the settings in force


ATTRS = """<Attributes Version="35">
 <Attr name="AudioMasterVolume" value="1"/>
 <Attr name="SysSpec" value="3"/>
 <Attr name="SysSpec_Shading" value="2"/>
 <Attr name="SysSpec_Fog" value="1"/>
 <Attr name="Upscaling" value="2"/>
 <Attr name="WindowMode" value="2"/>
 <Attr name="FOV" value="49"/>
 <Attr name="Width" value="1234"/>
 <Attr name="Height" value="567"/>
 <Attr name="Resolution" value="9"/>
</Attributes>
"""
LOG = """<2026-01-01T00:00:01.000Z> [VK] Chosen Vulkan GPU Device (Invented GPU 9000) Driver Version (1.2.3.4) Vulkan API (1.4.0)
<2026-01-01T00:00:02.000Z> Change resolution: 1234x567 (Fullscreen at 59.9Hz)
<2026-01-01T00:00:03.000Z> Reallocating render resources with scale factor 1.00 (1234x567)
<2026-01-01T00:00:04.000Z> Change resolution: 1234x567 HDR (Borderless at 143.9Hz)
<2026-01-01T00:00:05.000Z> Reallocating render resources with scale factor 0.67 (827x380)
"""


class Settings(Folder):
    def live(self, attrs=ATTRS, log=LOG):
        live = self.folder()
        if attrs is not None:
            p = live.joinpath(*telemetry_auth.PROFILE)
            p.parent.mkdir(parents=True)
            p.write_text(attrs, encoding="utf-8")
        if log is not None:
            (live / "Game.log").write_text(log, encoding="utf-8")
        return live

    def test_the_attributes_and_the_last_start_lines(self):
        got = frames.graphics_settings(self.live())
        s = got["settings"]
        self.assertEqual(list(s)[:3], ["SysSpec", "SysSpec_Fog", "SysSpec_Shading"])
        self.assertEqual((s["SysSpec"], s["SysSpec_Fog"], s["Upscaling"], s["WindowMode"]), ("3", "1", "2", "2"))
        self.assertEqual(s["FOV"], "49", "T675: the FOV is read, so a change of it shows in the settings")
        for name in ("UpscalingTechnique", "UpscalingModel", "VSync", "HDR", "MotionBlur", "FilmGrain",
                     "ChromaticAberration", "Sharpening"):
            self.assertIsNone(s[name], name)
        self.assertEqual(got["picture"], {"renderer": "Vulkan", "mode": "Borderless", "hz": 143.9, "scale": 0.67})

    def test_no_size_refresh_rate_or_device_name_goes_into_the_result(self):
        text = json.dumps(frames.graphics_settings(self.live()))
        for word in ("1234", "567", "Width", "Height", "Resolution", "59.9", "Invented GPU", "Audio"):
            self.assertNotIn(word, text)

    def test_nothing_of_the_telemetry_passphrase_is_held_past_the_call(self):
        """Review T1057 F1: the settings file is the one the passphrase is in."""
        canary = "".join(("invented-", "canary-", "frames-4c"))
        for end in ("</Attributes>", "<Attr name="):          # whole, and cut while the game writes it
            with self.subTest(end=end):
                live = self.live(attrs=ATTRS.split("</Attributes>")[0] + '<Attr name="GameTelemetryPassphrase" value="%s"/>%s'
                                 % (canary, end))
                got = frames.graphics_settings(live)
                self.assertEqual(got["settings"]["SysSpec"], "3" if end == "</Attributes>" else None)
                self.assertNotIn(canary, repr(got))
                self.assertEqual(canaries.holders(canary), [])

    def test_missing_files_give_nulls(self):
        got = frames.graphics_settings(self.live(attrs=None, log=None))
        self.assertTrue(all(v is None for v in got["settings"].values()))
        self.assertEqual(list(got["settings"]), list(frames.SETTINGS))
        self.assertEqual(got["picture"], {"renderer": None, "mode": None, "hz": None, "scale": None})

    def test_an_unreadable_settings_file_gives_nulls_and_a_d3d_line_its_renderer(self):
        log = LOG + "<2026-01-01T00:00:06.000Z> D3D11 device created on adapter 0\n"
        got = frames.graphics_settings(self.live(attrs="<Attributes><Attr name=", log=log))
        self.assertIsNone(got["settings"]["SysSpec"])
        self.assertEqual(got["picture"]["renderer"], "D3D11")

    def test_the_game_can_rename_either_file_while_it_is_read(self):
        """SV-6 (review T625, finding 1): a read of ours never stops the game renaming or replacing
        `Game.log` or `attributes.xml`. The hook is the opening: every opening of a file in the test's
        LIVE folder, through `frames.open_shared`, `winutil.open_shared` or Python's own `open` (which
        `ET.parse` uses too), is followed at once, with its handle still held, by a rename of the file and a
        rename back. On Windows a handle that does not share delete makes the rename fail with
        PermissionError (winerror 32), and Windows judges that per handle, whichever process
        renames [seen 2026-12-11: this test failed so on the code before the fix]. Off Windows a
        rename always succeeds, and the test checks only that both files were read through a hook
        and read right."""
        live = self.live()
        tried = []
        real_open, real_shared = builtins.open, winutil.open_shared

        def rename_while_held(path):
            path = Path(path)
            if Path(os.path.abspath(path)).parent not in (live, live.joinpath(*telemetry_auth.PROFILE[:-1])):
                return
            moved = path.with_name(path.name + ".moved")
            try:
                os.rename(path, moved)
                os.rename(moved, path)
                tried.append((path.name, "renamed"))
            except OSError as e:
                tried.append((path.name, "refused: %r" % e))

        def own_open(file, *args, **kwargs):
            f = real_open(file, *args, **kwargs)
            if isinstance(file, (str, bytes, os.PathLike)):
                rename_while_held(os.fsdecode(file))
            return f

        def shared(path):
            f = real_shared(path)
            rename_while_held(path)
            return f

        with mock.patch.object(frames, "open_shared", shared, create=True), \
                mock.patch.object(winutil, "open_shared", shared), \
                mock.patch.object(builtins, "open", own_open):
            got = frames.graphics_settings(live)
        self.assertEqual(sorted({name for name, _ in tried}), ["Game.log", "attributes.xml"], tried)
        self.assertEqual([t for t in tried if t[1] != "renamed"], [], "a held read stopped a rename")
        self.assertEqual(got["settings"]["SysSpec"], "3")
        self.assertEqual(got["picture"], {"renderer": "Vulkan", "mode": "Borderless", "hz": 143.9, "scale": 0.67})
        self.assertTrue((live / "Game.log").is_file() and live.joinpath(*telemetry_auth.PROFILE).is_file())


# ---------------------------------------------------------------------------- the gain rule


def reading(run, end, median, low, settings, code="Stanton2_Orison", seat=False, halves=None):
    return {"run": run, "end": end, "code": code, "name": "Orison", "seat": seat, "seconds": 600, "frames": 30000,
            "fps": round(1000 / median, 1), "median_ms": median, "low1_fps": low, "gpu_share": 0.2,
            "cpu_share": 0.7, "capped_share": 0.1, "unknown_share": 0.0, "locked_share": 0.0,
            "reading": "CPU-bound", "dropped": 0,
            "halves_ms": halves or [median, median], "settings": settings, "picture": None}


OLD = {"SysSpec": "3", "Upscaling": "1", "VSync": None}
NEW = {"SysSpec": "3", "Upscaling": "2", "VSync": None}


class Compare(unittest.TestCase):
    def test_a_real_gain_seen_in_two_runs(self):
        rs = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 20.4, 30.0, OLD),
              reading("r3", 300, 17.6, 31.0, NEW), reading("r4", 400, 17.8, 30.5, NEW)]
        c = frames.compare(rs, "Stanton2_Orison", False)
        self.assertEqual(c["verdict"], "real gain")
        self.assertEqual(c["change"], {"setting": "Upscaling", "from": "1", "to": "2"})
        self.assertEqual(c["noise"], 0.05)          # 0.4 / 20.4 is under the floor
        self.assertEqual((c["before"]["captures"], c["after"]["captures"]), (2, 2))

    def test_one_run_that_falls_10_percent_is_not_enough_and_a_second_makes_it_a_gain(self):
        rs = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 20.0, 30.0, OLD),
              reading("r3", 300, 17.6, 31.0, NEW)]
        self.assertEqual(frames.compare(rs, "Stanton2_Orison", False)["verdict"], "not enough captures")
        rs.append(reading("r4", 400, 17.5, 31.0, NEW))
        self.assertEqual(frames.compare(rs, "Stanton2_Orison", False)["verdict"], "real gain")

    def test_a_fall_of_20_percent_and_twice_the_noise_counts_after_one_run(self):
        rs = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 20.0, 30.0, OLD),
              reading("r3", 300, 15.9, 31.0, NEW)]
        self.assertEqual(frames.compare(rs, "Stanton2_Orison", False)["verdict"], "real gain")
        noisy = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 17.6, 30.0, OLD),   # noise 12 %
                 reading("r3", 300, 15.0, 31.0, NEW)]       # falls 20.4 % of 18.8, under twice the noise
        self.assertEqual(frames.compare(noisy, "Stanton2_Orison", False)["verdict"], "not enough captures")

    def test_no_gain_shown(self):
        small = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 300, 18.5, 31.0, NEW),
                 reading("r3", 400, 18.4, 31.0, NEW)]
        self.assertEqual(frames.compare(small, "Stanton2_Orison", False)["verdict"], "no gain shown")
        worse_low = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 300, 15.0, 25.0, NEW)]
        self.assertEqual(frames.compare(worse_low, "Stanton2_Orison", False)["verdict"], "no gain shown")

    def test_the_noise_of_one_reading_is_its_halves_and_never_under_the_floor(self):
        one = [reading("r1", 100, 20.0, 30.0, OLD, halves=[18.0, 22.0])]
        self.assertAlmostEqual(frames.noise_of(one), 4.0 / 22.0)
        self.assertEqual(frames.noise_of([reading("r1", 100, 20.0, 30.0, OLD)]), 0.05)
        self.assertEqual(frames.noise_of([reading("r1", 100, 20.0, 30.0, OLD, halves=[20.0, None])]), 0.05)
        rs = one + [reading("r2", 300, 17.0, 31.0, NEW)]       # 15 % fall, under the halves' 18 % noise
        c = frames.compare(rs, "Stanton2_Orison", False)
        self.assertEqual((c["verdict"], c["noise"]), ("no gain shown", round(4.0 / 22.0, 3)))

    def test_not_enough_captures_with_one_settings_group(self):
        rs = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 15.0, 30.0, OLD)]
        c = frames.compare(rs, "Stanton2_Orison", False)
        self.assertEqual((c["verdict"], c["before"], c["after"]["captures"]), ("not enough captures", None, 2))
        self.assertEqual(frames.compare(rs, "Stanton2_Orison", True)["verdict"], "not enough captures")
        self.assertIsNone(frames.compare(rs, "Stanton2_Orison", True)["after"])

    def test_two_settings_that_differ_in_more_than_one_attribute_are_never_judged(self):
        both = dict(NEW, SysSpec="2")
        rs = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 10.0, 60.0, both),
              reading("r3", 300, 10.0, 60.0, both)]
        c = frames.compare(rs, "Stanton2_Orison", False)
        self.assertEqual((c["verdict"], c["changes"], c["change"]), ("more than one change", ["SysSpec", "Upscaling"],
                                                                   None))

    def test_only_the_same_place_and_seat_are_compared(self):
        rs = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 10.0, 60.0, NEW, seat=True),
              reading("r3", 300, 10.0, 60.0, NEW, code="Stanton1_Lorville")]
        self.assertEqual(frames.compare(rs, "Stanton2_Orison", False)["verdict"], "not enough captures")


# ---------------------------------------------------------------------------- the command line


class Cli(Folder):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), "frames"] + list(args), capture_output=True, text=True,
                              encoding="utf-8", timeout=60)

    def test_an_empty_data_folder_has_no_captures_yet(self):
        empty = self.folder()
        for what in ("last", "compare"):
            r = self.run_cli(what, "--data", str(empty))
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "no captures yet\n", ""), what)

    def test_read_a_run_file_by_its_name_in_the_data_folder(self):
        data = self.folder()
        (data / "frames").mkdir()
        lines = [head(), place(T0, "Stanton2_Orison", "Orison", False)] + rows_of(60, 20.0, "cpu") + \
            [place(T0 + 60, "Stanton1_Lorville", "Lorville", True)] + rows_of(5, 20.0, "gpu", T0 + 60)
        write_lines(data / "frames" / "run-x.jsonl", lines, tail='{"k":"s"')
        r = self.run_cli("read", "run-x.jsonl", "--data", str(data))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("run-x.jsonl: 1 place read", r.stdout)
        self.assertIn("Orison, on foot (Stanton2_Orison)", r.stdout)
        self.assertIn("60 s, 3000 frames, 50.0 fps", r.stdout)
        self.assertIn("CPU-bound 100 %", r.stdout)
        self.assertIn("left out (under 60 s): Lorville, in a seat (Stanton1_Lorville), 5 s", r.stdout)
        self.assertIn("1 line skipped", r.stdout)

    def test_read_a_csv_and_a_csv_with_a_column_missing(self):
        d = self.folder()
        r = self.run_cli("read", str(write_csv(d / "c.csv", CONSOLE)))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("one capture, the frames of StarCitizen.exe", r.stdout)
        self.assertIn("present mode Hardware: Independent Flip", r.stdout)
        r = self.run_cli("read", str(write_csv(d / "bad.csv", CONSOLE, drop=("MsGPUBusy",))))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr.strip().count("\n"), 0)
        self.assertIn("GPUBusy or MsGPUBusy", r.stderr)

    def test_read_a_csv_with_and_without_hz(self):
        d = self.folder()
        path = write_csv(d / "on.csv", CONSOLE, [("StarCitizen.exe", R60, R60 * 0.97, 0.15, R60 * 0.5, True)] * 180)
        r = self.run_cli("read", str(path))
        self.assertIn("unknown 100 %", r.stdout)
        self.assertIn("no refresh rate given (--hz)", r.stdout)
        r = self.run_cli("read", str(path), "--hz", "60")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("capped 100 %, unknown 0 %: capped", r.stdout)
        self.assertIn("locked to the refresh 100 %", r.stdout)
        self.assertNotIn("--hz", r.stdout)
        self.assertEqual(self.run_cli("read", str(path), "--hz", "0").returncode, 2)

    def test_a_run_file_of_another_version_and_a_missing_file_are_one_line_errors(self):
        d = self.folder()
        path = write_lines(d / "run-v2.jsonl", [head(v=2)] + rows_of(2, 20.0, "gpu"))
        r = self.run_cli("read", str(path), "--data", str(d))
        self.assertEqual(r.returncode, 1)
        self.assertIn("version 2", r.stderr)
        r = self.run_cli("read", "no-such-run.jsonl", "--data", str(d))
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "frames: no such file: no-such-run.jsonl"))

    def test_last_and_compare_read_the_readings_file(self):
        data = self.folder()
        (data / "frames").mkdir()
        rs = [reading("r1", 100, 20.0, 30.0, OLD), reading("r2", 200, 20.0, 30.0, OLD),
              reading("r3", 300, 15.9, 31.0, NEW), reading("r3", 300, 12.0, 50.0, NEW, code="Stanton1_Lorville")]
        write_lines(data / "frames" / frames.READINGS, rs, tail='{"run":"r4"')
        r = self.run_cli("last", "--data", str(data))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("r3, ended "), r.stdout)
        self.assertEqual(len(r.stdout.splitlines()), 4)
        self.assertIn("Stanton1_Lorville", r.stdout)
        r = self.run_cli("compare", "--data", str(data))
        self.assertEqual(r.stdout, "no captures yet\n")                # the grouped table reads run files only
        r = self.run_cli("compare", "places", "--data", str(data))
        self.assertIn("Orison, on foot (Stanton2_Orison): real gain", r.stdout)
        self.assertIn("change: Upscaling 1 -> 2", r.stdout)
        self.assertIn("Orison, on foot (Stanton1_Lorville): not enough captures", r.stdout)
        r = self.run_cli("compare", "Stanton1_Lorville", "--data", str(data))
        self.assertNotIn("Stanton2_Orison", r.stdout)
        r = self.run_cli("compare", "Nowhere", "--data", str(data))
        self.assertEqual((r.returncode, r.stdout), (0, "no captures of Nowhere yet\n"))


    def test_compare_prints_the_grouped_table_from_the_run_files(self):
        data, live = self.folder(), self.folder()
        (data / "frames").mkdir()
        for name, start, settings, ms in (("run-1.jsonl", T0, BASE, 20.0), ("run-2.jsonl", T0 + 5000, DLSS, 15.0)):
            write_lines(data / "frames" / name, run_of(name, start, settings, [("RR_MIC_LEO", False, 100, ms, "cpu")]))
        env = dict(os.environ, SCDASH_LIVE=str(live))
        r = subprocess.run([sys.executable, str(SCRIPT), "frames", "compare", "--data", str(data)], capture_output=True,
                           text=True, encoding="utf-8", timeout=60, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("groups pooled over every run of a settings state"), r.stdout)
        self.assertIn("ships read from the session logs for 0 of 2 runs", r.stdout)
        self.assertIn("\nStanton stations\n", r.stdout)                 # the real table names RR_MIC_LEO's system
        self.assertIn("\n    channel not known ", r.stdout)


# ---------------------------------------------------------------------------- groups (T659)

from scdash.names import LocationNames  # noqa: E402
from scdash.records import parse_ts  # noqa: E402

SAMPLES = Path(__file__).resolve().parent / "samples"
TABLE = LocationNames({
    "RR_MIC_LEO": {"name": "Port Tressler", "kind": "station", "system": "Stanton"},
    "RR_MIC_L5": {"name": "MIC-L5", "kind": "station", "system": "Stanton"},
    "RR_JP_NyxPyro": {"name": "Pyro Gateway", "kind": "gateway", "system": "Nyx"},
    "Stanton4_NewBabbage": {"name": "New Babbage", "kind": "landing zone", "system": "Stanton"},
    "pyro5c": {"name": "Adir", "kind": "moon", "system": "Pyro"},
    "Base_1": {"name": "A base", "kind": "asteroid base", "system": "Nyx"},
    "Odd_1": {"name": "Odd", "kind": "none", "system": "Stanton"},
    "NoSystem_1": {"name": "Somewhere", "kind": "station"}})
BASE = {"SysSpec": "2", "UpscalingTechnique": None}
DLSS = {"SysSpec": "2", "UpscalingTechnique": "2"}


def run_of(name, start, settings, stretches):
    """A run (as `grouped`'s runs) from stretches (code, seat, seconds, ms, kind), one after another."""
    h = head(settings)
    h["start"] = start
    lines, t = [h], start
    for code, seat, seconds, ms, kind in stretches:
        lines.append(place(t, code, None, seat))
        lines.extend(rows_of(seconds, ms, kind, t))
        t += seconds
    lines.append({"k": "end", "t": t})
    return lines


def runs_of(specs, ships=None):
    """`group_compare`'s runs from (name, start, settings, stretches), each with its ships' marks."""
    out = []
    for name, start, settings, stretches in specs:
        _h, _e, parts = frames.run_parts(run_of(name, start, settings, stretches), TABLE, (ships or {}).get(name))
        out.append({"run": name, "start": start, "settings": settings, "parts": parts})
    return out


def row_of(result, system, kind, seat, ship=None, activity=None):
    found = [r for r in result["rows"]
             if (r["system"], r["kind"], r["seat"], r["ship"], r.get("activity")) == (system, kind, seat, ship, activity)]
    return found[0] if found else None


class WhereOf(unittest.TestCase):
    def test_system_and_kind_from_the_table_and_never_a_guess(self):
        w = frames.where_of
        self.assertEqual(w("RR_MIC_LEO", TABLE), ("Stanton", "stations"))
        self.assertEqual(w("RR_JP_NyxPyro", TABLE), ("Nyx", "stations"))         # a gateway is a station
        self.assertEqual(w("Stanton4_NewBabbage", TABLE), ("Stanton", "cities"))
        self.assertEqual(w("pyro5c", TABLE), ("Pyro", "planets and moons"))
        self.assertEqual(w("Base_1", TABLE), ("Nyx", "outposts"))
        self.assertEqual(w("Odd_1", TABLE), ("Stanton", "other places"))
        self.assertEqual(w("NoSystem_1", TABLE), (frames.NO_SYSTEM, "stations"))
        self.assertEqual(w(None, TABLE), (frames.NO_SYSTEM, "no place"))
        self.assertEqual(w("MISSION_QT_Quantum_Beacon_ShortRange_1", TABLE), (frames.NO_SYSTEM, "mission sites"))
        self.assertEqual(w("Stanton_Somewhere_Station", TABLE), (frames.NO_SYSTEM, "places not in the table"))
        self.assertEqual(w("RR_MIC_LEO", None), (frames.NO_SYSTEM, "places not in the table"))
        self.assertEqual(frames.group_title("Nyx", "stations"), "Nyx stations")
        self.assertEqual(frames.group_title(frames.NO_SYSTEM, "no place"), "no place (system not known)")


class Ships(unittest.TestCase):
    def test_the_words_for_a_seat_and_for_foot(self):
        w = frames.ship_word
        self.assertEqual(w(True, ("Origin M80", True)), "Origin M80")
        self.assertEqual(w(True, ("Origin M80", False)), "unknown ship")   # the channel left: not shown
        self.assertEqual(w(True, None), "unknown ship")                    # no log for the run
        self.assertEqual(w(False, ("Anvil Liberator", True)), "Anvil Liberator's channel open")
        self.assertEqual(w(False, ("Anvil Liberator", False)), "no ship channel open")
        self.assertEqual(w(False, None), "channel not known")
        self.assertIsNone(w(None, ("Origin M80", True)))

    def test_ship_at_takes_the_last_mark_at_or_before_the_second(self):
        marks = [(100.0, "Origin M80", True), (200.0, "Origin M80", False)]
        self.assertEqual(frames.ship_at(marks, 99), (None, False))
        self.assertEqual(frames.ship_at(marks, 100), ("Origin M80", True))
        self.assertEqual(frames.ship_at(marks, 250), ("Origin M80", False))
        self.assertIsNone(frames.ship_at(None, 150))
        self.assertIsNone(frames.ship_at(marks, None))

    def test_the_ship_timeline_of_a_log_is_the_dashboards_own_reading(self):
        marks = frames.ship_timeline(SAMPLES / "carried_ship.log", LocationNames())
        at = lambda ts: frames.ship_at(marks, parse_ts(ts))  # noqa: E731
        self.assertEqual(at("2026-12-01T23:12:00.000"), (None, False))
        self.assertEqual(at("2026-12-01T23:14:00.000"), ("Anvil C8R Pisces Rescue", True))
        self.assertEqual(at("2026-12-01T23:16:00.000"), ("Anvil C8R Pisces Rescue", False))   # its channel left
        # the Liberator joined while the Pisces's channel was still open: the last one joined is the ship
        self.assertEqual(at("2026-12-01T23:28:30.000"), ("Anvil Liberator", True))
        self.assertEqual(at("2026-12-01T23:29:30.000"), ("Anvil Liberator", True))


class GroupCompare(unittest.TestCase):
    def test_two_stations_pool_into_one_group_with_no_minimum_per_place(self):
        runs = runs_of([("r1", T0, BASE, [("RR_MIC_LEO", True, 40, 20.0, "gpu"), ("RR_MIC_L5", True, 40, 20.0, "gpu"),
                                          ("RR_JP_NyxPyro", True, 70, 20.0, "gpu")])])
        res = frames.group_compare(runs)
        stanton = row_of(res, "Stanton", "stations", True)
        self.assertEqual((stanton["after"]["seconds"], stanton["after"]["runs"]), (80, 1))
        self.assertEqual(row_of(res, "Nyx", "stations", True)["after"]["seconds"], 70)
        self.assertEqual(stanton["verdict"], "not enough samples")       # one settings state: nothing to compare
        self.assertIsNone(res["before"])

    def test_a_seat_and_foot_are_rows_and_each_ship_a_row_under_its_situation(self):
        t1 = T0 + 1000
        ships = {"r1": [(T0, "Origin M80", True), (T0 + 100, "Origin M80", False)],
                 "r2": [(t1, "Drake Golem", True)]}
        runs = runs_of([("r1", T0, BASE, [("RR_MIC_LEO", True, 100, 20.0, "gpu"), ("RR_MIC_LEO", False, 90, 20.0, "cpu")]),
                        ("r2", t1, BASE, [("RR_MIC_L5", True, 60, 20.0, "gpu"), ("RR_MIC_L5", None, 30, 20.0, "gpu")])],
                       ships)
        res = frames.group_compare(runs)
        self.assertEqual(row_of(res, "Stanton", "stations", True)["after"]["seconds"], 160)
        self.assertEqual(row_of(res, "Stanton", "stations", True, "Origin M80")["after"]["seconds"], 100)
        self.assertEqual(row_of(res, "Stanton", "stations", True, "Drake Golem")["after"]["seconds"], 60)
        self.assertEqual(row_of(res, "Stanton", "stations", False, "no ship channel open")["after"]["seconds"], 90)
        self.assertEqual(row_of(res, "Stanton", "stations", None)["after"]["seconds"], 30)
        self.assertEqual([r["ship"] for r in res["rows"] if r["seat"] is None and r["activity"] is None],
                         [None])                                                       # no ship row without a seat
        order = [(r["seat"], r["ship"]) for r in res["rows"] if r["activity"] is None]
        self.assertEqual(order, [(True, None), (True, "Drake Golem"), (True, "Origin M80"),
                                 (False, None), (False, "no ship channel open"), (None, None)])

    def pair(self, before_ms, after_ms, after_runs, before_runs=2, seconds=100):
        specs = [("b%d" % i, T0 + i * 1000, BASE, [("RR_MIC_LEO", True, seconds, before_ms, "gpu")])
                 for i in range(before_runs)]
        specs += [("a%d" % i, T0 + (10 + i) * 1000, DLSS, [("RR_MIC_L5", True, seconds, after_ms, "gpu")])
                  for i in range(after_runs)]
        return frames.group_compare(runs_of(specs))

    def test_a_real_gain_on_pooled_seconds_in_two_runs_and_one_run_not_enough(self):
        res = self.pair(20.0, 17.0, 2)
        row = row_of(res, "Stanton", "stations", True)
        self.assertEqual(res["change"], {"setting": "UpscalingTechnique", "from": None, "to": "2"})
        self.assertEqual((row["before"]["runs"], row["after"]["runs"]), (2, 2))
        self.assertLess(row["change"], -0.10)
        self.assertEqual(row["verdict"], "real gain")
        self.assertEqual(row_of(self.pair(20.0, 17.0, 1), "Stanton", "stations", True)["verdict"], "not enough samples")
        self.assertEqual(row_of(self.pair(20.0, 15.0, 1), "Stanton", "stations", True)["verdict"], "real gain")
        self.assertEqual(row_of(self.pair(20.0, 19.5, 2), "Stanton", "stations", True)["verdict"], "no gain shown")

    def test_a_loss_is_the_same_rule_the_other_way(self):
        self.assertEqual(row_of(self.pair(15.0, 20.0, 1), "Stanton", "stations", True)["verdict"], "loss shown")
        self.assertEqual(row_of(self.pair(17.5, 20.0, 1), "Stanton", "stations", True)["verdict"], "not enough samples")
        self.assertEqual(row_of(self.pair(17.5, 20.0, 2), "Stanton", "stations", True)["verdict"], "loss shown")

    def test_a_side_under_a_minute_pooled_or_with_no_run_of_a_minute_is_not_enough(self):
        self.assertEqual(row_of(self.pair(20.0, 15.0, 1, seconds=59), "Stanton", "stations", True)["verdict"],
                         "not enough samples")
        res = self.pair(20.0, 15.0, 2, seconds=40)                # 80 s pooled after, but no run of 60 s
        self.assertEqual(row_of(res, "Stanton", "stations", True)["after"]["seconds"], 80)
        self.assertEqual(row_of(res, "Stanton", "stations", True)["verdict"], "not enough samples")

    def test_the_noise_is_the_spread_of_the_runs_before_or_one_runs_halves_never_under_the_floor(self):
        self.assertAlmostEqual(frames.side_noise({"run_medians": [20.0, 18.0], "halves_ms": None}), 0.10)
        self.assertAlmostEqual(frames.side_noise({"run_medians": [20.0], "halves_ms": [20.0, 17.0]}), 0.15)
        self.assertEqual(frames.side_noise({"run_medians": [20.0, 19.9], "halves_ms": None}), frames.NOISE_FLOOR)
        # a wide spread before stops a fall a quiet one would count
        specs = [("b0", T0, BASE, [("RR_MIC_LEO", True, 100, 20.0, "gpu")]),
                 ("b1", T0 + 1000, BASE, [("RR_MIC_LEO", True, 100, 15.0, "gpu")]),
                 ("a0", T0 + 9000, DLSS, [("RR_MIC_L5", True, 100, 13.5, "gpu")]),
                 ("a1", T0 + 9900, DLSS, [("RR_MIC_L5", True, 100, 13.5, "gpu")])]
        row = row_of(frames.group_compare(runs_of(specs)), "Stanton", "stations", True)
        self.assertGreater(row["noise"], 0.2)
        self.assertEqual(row["verdict"], "no gain shown")

    def test_more_than_one_change_is_never_judged_and_null_is_the_same_as_absent(self):
        other = dict(DLSS, SysSpec="3")
        specs = [("b0", T0, BASE, [("RR_MIC_LEO", True, 100, 20.0, "gpu")]),
                 ("a0", T0 + 5000, other, [("RR_MIC_LEO", True, 100, 10.0, "gpu")])]
        res = frames.group_compare(runs_of(specs))
        self.assertEqual(res["changes"], ["SysSpec", "UpscalingTechnique"])
        self.assertEqual({r["verdict"] for r in res["rows"]}, {"more than one change"})
        self.assertEqual(frames.state_key({"A": "1", "B": None}), frames.state_key({"A": "1"}))


class Grouped(Folder):
    def write_run(self, folder, name, start, settings, stretches):
        return write_lines(folder / name, run_of(name, start, settings, stretches))

    def test_only_the_two_newest_states_are_read_and_a_bad_head_is_noted(self):
        d = self.folder()
        self.write_run(d, "run-1.jsonl", T0, {"SysSpec": "1"}, [("RR_MIC_LEO", True, 100, 30.0, "gpu")])
        self.write_run(d, "run-2.jsonl", T0 + 1000, BASE, [("RR_MIC_LEO", True, 100, 20.0, "gpu")])
        self.write_run(d, "run-3.jsonl", T0 + 2000, DLSS, [("RR_MIC_LEO", True, 100, 15.0, "gpu")])
        write_lines(d / "run-4.jsonl", [head(v=2)] + rows_of(2, 20.0, "gpu"))
        res, notes = frames.grouped(d, TABLE, ships={"run-2.jsonl": [], "run-3.jsonl": []})
        self.assertEqual((res["before"], res["after"]), (["run-2.jsonl"], ["run-3.jsonl"]))
        self.assertIn("run-4.jsonl left out: no head this reader reads", notes)
        self.assertIn("ships read from the session logs for 2 of 2 runs", notes)
        self.assertEqual(row_of(res, "Stanton", "stations", True, "unknown ship")["before"]["seconds"], 100)
        text = frames.render_groups(res, notes)
        self.assertIn("change: UpscalingTechnique - -> 2", text)
        self.assertIn("\nStanton stations\n", text)
        self.assertRegex(text, r"\n  in a seat +100 s 1 run +100 s 1 run +20\.\d > 15\.\d .* real gain\n")
        self.assertIn("\n    unknown ship ", text)

    def test_the_ship_of_a_run_comes_from_the_session_log_that_overlaps_it(self):
        d, live = self.folder(), self.folder()
        (live / "logbackups").mkdir()
        shutil.copy(SAMPLES / "carried_ship.log", live / "logbackups" / "Game Build(1) 01 Dec 26 (14 57 44).log")
        start = int(parse_ts("2026-12-01T23:13:00.000"))
        self.write_run(d, "run-1.jsonl", start, BASE, [("RR_MIC_LEO", True, 60, 20.0, "gpu")])
        res, notes = frames.grouped(d, TABLE, live=live)
        self.assertIn("ships read from the session logs for 1 of 1 runs", notes)
        self.assertEqual(row_of(res, "Stanton", "stations", True, "Anvil C8R Pisces Rescue")["after"]["seconds"], 60)
        res, notes = frames.grouped(d, TABLE, live=self.folder())          # no log: no ship named
        self.assertIn("ships read from the session logs for 0 of 1 runs", notes)
        self.assertIsNotNone(row_of(res, "Stanton", "stations", True, "unknown ship"))

def rec_of(start, end, rig=True, loco=(), op=(), presses=(), moving=()):
    """A recording as `read_recording` returns it, from (time, word) marks, ((device, button), t) presses
    and (start, end) axis spans."""
    pr = {}
    for key, t in presses:
        pr.setdefault(key, []).append(t)
    return {"start": start, "end": end, "rig": rig, "loco": list(loco), "op": list(op),
            "presses": {k: sorted(v) for k, v in pr.items()}, "moving": sorted(moving)}


FD = ("MTQ", 9)
TRIGGER = ("AB6", 1)
STRAFE = ("AB6", 25)


class Activity(Folder):
    def at(self, t, seat, kind, rec=None, jobs=None, where=()):
        return frames.activity_at(t, seat, kind, frames.activity_source(rec, jobs, where, TABLE))

    def test_read_recording_takes_the_recorders_lines(self):
        d = self.folder()
        ms = T0 * 1000
        lines = [{"t": ms, "m": 0, "k": "head", "v": 1, "rig": "on"},
                 {"t": ms + 1000, "k": "tel", "r": {"locomotion": "SEATED", "speed_mps": 3}},
                 {"t": ms + 1500, "k": "tel", "r": {"speed_mps": 4}},
                 {"t": ms + 2000, "k": "page", "op": "MINING"},
                 {"t": ms + 2500, "k": "page", "view": "x"},
                 {"t": ms + 3000, "k": "btn", "d": "AB6", "b": 1, "v": 1},
                 {"t": ms + 3100, "k": "btn", "d": "AB6", "b": 1, "v": 0},
                 {"t": ms + 4000, "k": "axis", "d": "AB6", "a": "X", "s": 1},
                 {"t": ms + 6000, "k": "axis", "d": "AB6", "a": "X", "s": 0, "pos": 0.5},
                 {"t": ms + 7000, "k": "axis", "d": "MTQ", "a": "X", "s": 1},          # the camera stick: not flying
                 {"t": ms + 8000, "k": "axis", "d": "MTQ", "a": "RY", "s": 1},         # still moving at the end
                 {"t": ms + 9000, "k": "tel", "r": {"locomotion": None}},
                 {"t": ms + 10000, "k": "end"}]
        path = d / "run-r.jsonl"
        write_lines(path, lines, tail='{"t": 1, "k": "bt')                          # a line cut short
        rec = frames.read_recording(path)
        self.assertEqual((rec["start"], rec["end"], rec["rig"]), (T0, T0 + 10, True))
        self.assertEqual(rec["loco"], [(T0 + 1, "SEATED"), (T0 + 9, None)])
        self.assertEqual(rec["op"], [(T0 + 2, "MINING")])
        self.assertEqual(rec["presses"], {("AB6", 1): [T0 + 3]})
        self.assertEqual(rec["moving"], [(T0 + 4, T0 + 6), (T0 + 8, T0 + 10)])
        lines[0]["rig"] = "off"
        write_lines(path, lines[:-1])                                                  # no end line: the last line's time
        rec = frames.read_recording(path)
        self.assertEqual((rec["rig"], rec["end"]), (False, T0 + 9))

    def test_in_a_seat_the_mode_then_fire_then_the_rig_decide(self):
        rec = rec_of(T0, T0 + 1000, op=[(T0, "MINING"), (T0 + 100, "SCN"), (T0 + 200, "GUN"), (T0 + 400, "?"),
                                        (T0 + 900, "SALV")],
                     presses=[(TRIGGER, T0 + 300), (STRAFE, T0 + 500)], moving=[(T0 + 600, T0 + 620)])
        cases = {50: "mining", 150: "scanning", 250: "ship combat", 360: "ship combat", 361: "seated, rig idle",
                 505: "flying", 510: "flying", 511: "seated, rig idle", 590: "flying", 589: "seated, rig idle",
                 630: "flying", 631: "seated, rig idle", 950: "salvage", 1001: "activity unknown"}
        for dt, word in cases.items():
            self.assertEqual(self.at(T0 + dt, True, "outposts", rec), word, dt)
        rec["rig"] = False                                     # the rig not recorded: flying or idle not shown
        self.assertEqual(self.at(T0 + 505, True, "outposts", rec), "activity unknown")
        self.assertEqual(self.at(T0 + 50, True, "outposts", rec), "mining")
        self.assertEqual(self.at(T0 + 50, True, "outposts", None), "activity unknown")
        self.assertEqual(self.at(T0 + 50, None, "outposts", rec), "activity unknown")

    def test_on_foot_the_job_and_the_telemetry_decide_and_not_at_a_station_or_city(self):
        rec = rec_of(T0, T0 + 1000, loco=[(T0, "ON_FOOT"), (T0 + 100, "EVA"), (T0 + 200, "ON_FOOT")])
        jobs = [(T0 + 150, T0 + 250, "search"), (T0 + 300, T0 + 400, "combat"), (T0 + 120, T0 + 180, "combat")]
        cases = {(50, "outposts"): "on foot, other", (110, "mission sites"): "EVA",
                 (130, "mission sites"): "on-foot combat job", (190, "mission sites"): "EVA",
                 (220, "mission sites"): "on foot, search job", (220, "stations"): "on foot, other",
                 (350, "outposts"): "on-foot combat job", (350, "cities"): "on foot, other",
                 (350, "no place"): "on-foot combat job", (1001, "outposts"): "activity unknown"}
        for (dt, kind), word in cases.items():
            self.assertEqual(self.at(T0 + dt, False, kind, rec, jobs), word, (dt, kind))
        self.assertEqual(self.at(T0 + 50, False, "outposts", rec_of(T0, T0 + 1000)), "activity unknown")
        self.assertEqual(self.at(T0 + 350, False, "outposts", None, jobs), "on-foot combat job")   # the log alone

    def test_the_jobs_are_the_owners_lists_and_an_open_one_runs_to_the_logs_end(self):
        k = frames.job_kind
        for title in ("Ship In Distress", "Idea for Isaac", "Disable Outlaw Stronghold", "Moraine Data Retrieval"):
            self.assertEqual(k(title), "combat", title)
        for title in ("Missing Mining Team", "Crew Hasn't Checked In", "Missing Persons"):
            self.assertEqual(k(title), "search", title)
        self.assertIsNone(k("Ore Needs Gathering"))
        self.assertIsNone(k(None))
        contracts = [{"title": "Missing Mining Team", "accepted": 10.0, "ended": 20.0},
                     {"title": "Idea for Isaac", "accepted": 30.0, "ended": None},
                     {"title": "Ore Needs Gathering", "accepted": 1.0, "ended": 2.0},
                     {"title": "Missing Persons", "accepted": None}]
        self.assertEqual(frames.jobs_of(contracts, 50.0), [(10.0, 20.0, "search"), (30.0, 50.0, "combat")])
        self.assertEqual(frames.jobs_of(contracts, None), [(10.0, 20.0, "search")])

    def test_a_transit_runs_from_the_fd_press_to_a_place_in_another_system(self):
        where = [(T0, "RR_JP_NyxPyro"), (T0 + 100, None), (T0 + 150, "pyro5c")]
        self.assertEqual(frames.transits_of([T0 + 50], where, TABLE), [(T0 + 50, T0 + 150)])
        self.assertEqual(frames.transits_of([T0 - 10], where, TABLE), [])                # no place at the press
        late = [(T0, "RR_JP_NyxPyro"), (T0 + 50 + frames.JUMP_MAX + 1, "pyro5c")]
        self.assertEqual(frames.transits_of([T0 + 50], late, TABLE), [])
        same = [(T0, "RR_MIC_LEO"), (T0 + 50, "RR_MIC_L5")]
        self.assertEqual(frames.transits_of([T0 + 10], same, TABLE), [])
        rec = rec_of(T0, T0 + 1000, presses=[(FD, T0 + 50)])
        for seat in (True, False, None):
            self.assertEqual(self.at(T0 + 120, seat, "no place", rec, None, where), "jump-point transit")
        self.assertEqual(self.at(T0 + 150, True, "planets and moons", rec, None, where), "seated, rig idle")

    def run_with(self, name, start, settings, stretches, rec, jobs=None):
        _h, _e, parts = frames.run_parts(run_of(name, start, settings, stretches), TABLE, None, rec, jobs)
        return {"run": name, "start": start, "settings": settings, "parts": parts}

    def test_activity_rows_split_each_situation_and_transits_are_a_group_of_their_own(self):
        runs = []
        for i, (name, settings, ms) in enumerate((("b0", BASE, 20.0), ("b1", BASE, 20.0), ("a0", DLSS, 15.0),
                                                   ("a1", DLSS, 15.0))):
            s = T0 + i * 10000
            rec = rec_of(s, s + 400, op=[(s, "?"), (s + 100, "MINING"), (s + 200, "?")],
                         presses=[(FD, s + 280)], moving=[(s, s + 100)])
            runs.append(self.run_with(name, s, settings, [("pyro5c", True, 200, ms, "gpu"),
                                                          ("RR_JP_NyxPyro", True, 100, ms, "gpu"),
                                                          ("RR_MIC_LEO", True, 100, ms, "gpu")], rec))
        res = frames.group_compare(runs)
        sides = {(r["system"], r["kind"], r["ship"], r["activity"]): (r["before"]["seconds"], r["after"]["seconds"])
                 for r in res["rows"] if r["before"] and r["after"]}
        self.assertEqual(sides[("Pyro", "planets and moons", None, None)], (400, 400))
        self.assertEqual(sides[("Pyro", "planets and moons", None, "flying")], (200, 200))       # 0-99 s, 2 runs
        self.assertEqual(sides[("Pyro", "planets and moons", None, "mining")], (200, 200))       # 100-199 s: the mode wins
        self.assertEqual(sides[("Nyx", "stations", None, "seated, rig idle")], (160, 160))
        self.assertEqual(sides[(frames.NO_SYSTEM, frames.TRANSITS, None, "jump-point transit")], (40, 40))
        self.assertEqual(sides[("Stanton", "stations", None, None)], (200, 200))                 # 300-400 s: the arrival
        mining = row_of(res, "Pyro", "planets and moons", True, activity="mining")
        self.assertEqual(mining["verdict"], "real gain")
        order = [(r["ship"], r["activity"]) for r in res["rows"] if r["kind"] == "planets and moons"]
        self.assertEqual(order, [(None, None), ("unknown ship", None), (None, "mining"), (None, "flying")])
        text = frames.render_groups(res)
        self.assertIn("\njump-point transits (between systems)\n", text)
        self.assertIn("\n    activity: mining ", text)

    def test_grouped_reads_the_recording_that_overlaps_the_run_most(self):
        d = self.folder()
        (d / "frames").mkdir()
        (d / "record").mkdir()
        write_lines(d / "frames" / "run-1.jsonl", run_of("run-1", T0, BASE, [("pyro5c", True, 100, 20.0, "gpu")]))
        head_line = {"k": "head", "v": 1, "rig": "on"}
        write_lines(d / "record" / "run-old.jsonl", [dict(head_line, t=(T0 - 500) * 1000),
                                                     {"t": (T0 - 400) * 1000, "k": "end"}])
        write_lines(d / "record" / "run-new.jsonl", [dict(head_line, t=(T0 - 5) * 1000),
                                                     {"t": (T0 - 4) * 1000, "k": "page", "op": "MINING"},
                                                     {"t": (T0 + 200) * 1000, "k": "end"}])
        res, notes = frames.grouped(d / "frames", TABLE, ships={"run-1.jsonl": []})
        self.assertIn("activity: recordings found for 1 of 1 runs (PERFORMANCE.md, *Reading a capture*)", notes)
        self.assertEqual(row_of(res, "Pyro", "planets and moons", True, activity="mining")["after"]["seconds"], 100)
        (d / "record" / "run-new.jsonl").unlink()
        res, notes = frames.grouped(d / "frames", TABLE, ships={"run-1.jsonl": []})
        self.assertIn("activity: recordings found for 0 of 1 runs (PERFORMANCE.md, *Reading a capture*)", notes)
        self.assertEqual(row_of(res, "Pyro", "planets and moons", True, activity="activity unknown")["after"]["seconds"],
                         100)


class FilmEffects(unittest.TestCase):
    EFFECTS = dict(DLSS, MotionBlur="0", FilmGrain="0", ChromaticAberration="0")

    def test_the_three_film_effects_are_one_change_and_with_another_more_than_one(self):
        specs = [("b0", T0, DLSS, [("RR_MIC_LEO", True, 100, 20.0, "gpu")]),
                 ("b1", T0 + 1000, DLSS, [("RR_MIC_LEO", True, 100, 20.0, "gpu")]),
                 ("a0", T0 + 5000, self.EFFECTS, [("RR_MIC_LEO", True, 100, 15.0, "gpu")])]
        res = frames.group_compare(runs_of(specs))
        self.assertEqual(res["change"], {"setting": "film effects (MotionBlur, FilmGrain, ChromaticAberration)",
                                         "from": "-/-/-", "to": "0/0/0"})
        self.assertEqual(row_of(res, "Stanton", "stations", True)["verdict"], "real gain")
        self.assertIn("change: film effects (MotionBlur, FilmGrain, ChromaticAberration) -/-/- -> 0/0/0",
                      frames.render_groups(res))
        two = dict(DLSS, MotionBlur="0", FilmGrain="0")
        self.assertEqual(frames.settings_change(DLSS, two)[1]["to"], "0/0/-")
        self.assertIsNone(frames.settings_change(BASE, self.EFFECTS)[1])               # with DLSS too: not judged
        self.assertEqual(frames.settings_change(BASE, DLSS)[1], {"setting": "UpscalingTechnique", "from": None, "to": "2"})
        self.assertEqual(frames.settings_change(DLSS, DLSS), ([], None))

    def test_the_place_by_place_compare_counts_them_as_one_change_too(self):
        readings = [reading("r1", T0, 20.0, 40.0, DLSS, halves=[20.0, 20.0]),
                    reading("r2", T0 + 100, 15.0, 50.0, self.EFFECTS)]
        c = frames.compare(readings, "Stanton2_Orison", False)
        self.assertEqual(c["change"]["setting"], "film effects (MotionBlur, FilmGrain, ChromaticAberration)")
        self.assertNotEqual(c["verdict"], "more than one change")


class FilmEffectsAndFov(unittest.TestCase):
    """T675: the FOV was made 55 to 49 on 2026-12-12 before change 5's verdict, so the next session's
    settings differ from the DLSS-only runs in the film effects and the FOV: one change, "film effects +
    FOV", in both compares. The DLSS-only runs were recorded before FOV was read, so they carry no FOV."""
    EFFECTS = dict(DLSS, MotionBlur="0", FilmGrain="0", ChromaticAberration="0")
    BOTH = dict(EFFECTS, FOV="49")
    NAME = "film effects + FOV (MotionBlur, FilmGrain, ChromaticAberration, FOV)"

    def test_the_film_effects_and_the_fov_are_one_change_in_the_group_compare(self):
        specs = [("b0", T0, DLSS, [("RR_MIC_LEO", True, 100, 20.0, "gpu")]),
                 ("b1", T0 + 1000, DLSS, [("RR_MIC_LEO", True, 100, 20.0, "gpu")]),
                 ("a0", T0 + 5000, self.BOTH, [("RR_MIC_LEO", True, 100, 15.0, "gpu")])]
        res = frames.group_compare(runs_of(specs))
        self.assertEqual(res["changes"], ["ChromaticAberration", "FOV", "FilmGrain", "MotionBlur"])
        self.assertEqual(res["change"], {"setting": self.NAME, "from": "-/-/-/-", "to": "0/0/0/49"})
        self.assertEqual(row_of(res, "Stanton", "stations", True)["verdict"], "real gain")
        text = frames.render_groups(res)
        self.assertIn("change: %s -/-/-/- -> 0/0/0/49" % self.NAME, text)
        self.assertNotIn("more than one change", text)

    def test_the_place_by_place_compare_counts_them_as_one_change_too(self):
        readings = [reading("r1", T0, 20.0, 40.0, DLSS, halves=[20.0, 20.0]),
                    reading("r2", T0 + 100, 15.0, 50.0, self.BOTH)]
        c = frames.compare(readings, "Stanton2_Orison", False)
        self.assertEqual(c["change"], {"setting": self.NAME, "from": "-/-/-/-", "to": "0/0/0/49"})
        self.assertEqual(c["verdict"], "real gain")
        self.assertIn("change: %s -/-/-/- -> 0/0/0/49" % self.NAME, frames.render_compare(readings))

    def test_each_part_alone_keeps_its_own_name_and_anything_more_is_not_judged(self):
        self.assertEqual(frames.settings_change(DLSS, self.EFFECTS)[1]["setting"],
                         "film effects (MotionBlur, FilmGrain, ChromaticAberration)", "the film effects alone")
        self.assertEqual(frames.settings_change(dict(DLSS, FOV="55"), dict(DLSS, FOV="49"))[1],
                         {"setting": "FOV", "from": "55", "to": "49"}, "the FOV alone: one attribute")
        self.assertEqual(frames.settings_change(dict(DLSS, FOV="55"), dict(DLSS, FOV="49", MotionBlur="0"))[1],
                         {"setting": self.NAME, "from": "-/-/-/55", "to": "0/-/-/49"}, "one effect and the FOV")
        self.assertIsNone(frames.settings_change(BASE, self.BOTH)[1], "with DLSS too: not judged")
        self.assertIsNone(frames.settings_change(DLSS, dict(DLSS, FOV="49", Sharpening="1"))[1], "with another")

    def test_a_reading_without_the_fov_and_one_with_it_null_are_one_state_in_both_compares(self):
        readings = [reading("r1", T0, 20.0, 40.0, DLSS, halves=[20.0, 20.0]),
                    reading("r2", T0 + 100, 15.0, 50.0, dict(DLSS, FOV=None))]
        c = frames.compare(readings, "Stanton2_Orison", False)
        self.assertIsNone(c["before"], "one settings state: the game's file without FOV is the old state")
        self.assertEqual(c["after"]["captures"], 2)
        specs = [("b0", T0, DLSS, [("RR_MIC_LEO", True, 100, 20.0, "gpu")]),
                 ("a0", T0 + 5000, dict(DLSS, FOV=None), [("RR_MIC_LEO", True, 100, 15.0, "gpu")])]
        res = frames.group_compare(runs_of(specs))
        self.assertIsNone(res["before"])
        self.assertEqual(res["after"], ["b0", "a0"])


# ---------------------------------------------------------------------------- GPU memory (T684)


def vram(t, used, total=10240):
    return {"k": "vram", "t": t, "used": used, "total": total}


class GpuMemory(Folder):
    def test_a_row_takes_its_seconds_sample_and_a_stall_the_seconds_its_frame_ran_into(self):
        stall = frames.second_row(T0 + 5, [frame(2500.0, "cpu")], refresh_ms=OFF)     # one frame of 2.5 s
        rows = rows_of(5, 20.0, "cpu") + [stall] + rows_of(2, 20.0, "cpu", T0 + 9)
        mem = [vram(T0 + i, 8000 + i) for i in range(11)]
        mem[7] = vram(T0 + 7, 9900)                    # the 2.5 s frame still running: joined to its row
        mem[8] = vram(T0 + 8, 9950)                    # after its last whole second: joined to nothing
        lines = [head(), place(T0, "X", "x", False)] + rows + mem
        _h, _e, groups = frames.gather(lines)
        got = groups[("X", False)]["rows"]
        self.assertEqual([(r["t"] - T0, r.get("_vram")) for r in got],
                         [(0, 8000), (1, 8001), (2, 8002), (3, 8003), (4, 8004), (5, 9900), (9, 8009), (10, 8010)])
        self.assertEqual([r["t"] - T0 for r in got if r.get("_worst")], [5])
        want = {"seconds": 8, "total_mib": 10240, "peak_mib": 9900, "median_mib": 8003, "near_seconds": 1,
                "worst": 1, "worst_near": 1}
        self.assertEqual(frames.vram_figures(got), want)
        frames.gather(lines)                           # joined again in place: the same
        self.assertEqual(frames.vram_figures(got), want)

    def test_two_samples_of_one_second_give_the_higher(self):
        lines = [head()] + rows_of(1, 20.0, "cpu") + [vram(T0, 9000), vram(T0, 9500), vram(T0, 8000)]
        _h, _e, groups = frames.gather(lines)
        self.assertEqual(groups[(None, None)]["rows"][0]["_vram"], 9500)

    def test_a_runs_worst_seconds_are_one_percent_of_its_sampled_seconds_the_longest_frames_first(self):
        rows = rows_of(250, 20.0, "cpu")
        rows[100]["max"] = 90.0
        lines = [head()] + rows + [vram(T0 + i, 8000) for i in range(250)]
        _h, _e, groups = frames.gather(lines)
        self.assertEqual([r["t"] - T0 for r in groups[(None, None)]["rows"] if r.get("_worst")], [0, 1, 100])

    def test_vram_lines_that_cannot_be_used_are_skipped_and_a_run_without_them_has_no_figures(self):
        bad = [vram(T0, -1), vram(T0, 5, 0), {"k": "vram", "t": True, "used": 1, "total": 2}, vram(T0 + 1, 1.5),
               {"k": "vram", "t": T0 + 2}]
        path = write_lines(self.folder() / "run.jsonl", [head()] + rows_of(3, 20.0, "cpu") + bad)
        problems = []
        _h, _e, groups = frames.gather(frames.read_run(path, problems))
        self.assertEqual(problems, [])                 # a kind the reader knows
        self.assertIn("vram", frames.KINDS)
        self.assertIsNone(frames.vram_figures(groups[(None, None)]["rows"]))
        self.assertFalse(any("_vram" in r for r in groups[(None, None)]["rows"]))

    def test_frames_compare_prints_a_block_per_settings_state_that_has_samples(self):
        runs = []
        for name, start, settings, used in (("a", T0, BASE, 7000), ("b", T0 + 1000, DLSS, 9800)):
            lines = run_of(name, start, settings, [("RR_MIC_LEO", True, 60, 20.0, "gpu")])
            lines = lines[:-1] + [vram(start + i, used) for i in range(60)] + lines[-1:]
            _h, _e, parts = frames.run_parts(lines, TABLE, [])
            runs.append({"run": name, "start": start, "settings": settings, "parts": parts})
        text = frames.render_groups(frames.group_compare(runs))
        self.assertIn("\nGPU memory, before: one sample a second; the card's total 10.00 GB, near full at 95 % "
                      "of it (9.50 GB) or more; worst = each run's worst 1 % of seconds by longest frame\n", text)
        self.assertRegex(text, r"\n  in a seat +60 s +6\.84 +6\.84 +0 s \(0 %\) +0 of 1\n")
        self.assertRegex(text, r"\n  in a seat +60 s +9\.57 +9\.57 +60 s \(100 %\) +1 of 1\n")
        self.assertLess(text.index("GPU memory, before"), text.index("GPU memory, after"))
        for r in runs:
            for part in r["parts"].values():
                for row in part:
                    row.pop("_vram", None)
        self.assertIn("\nGPU memory: no samples in these runs", frames.render_groups(frames.group_compare(runs)))

    def test_frames_read_gives_a_place_its_gpu_memory_line_and_says_when_a_run_has_none(self):
        d = self.folder()
        lines = run_of("r", T0, BASE, [("RR_MIC_LEO", True, 61, 20.0, "gpu")])
        with_mem = lines[:-1] + [vram(T0 + i, 9800 if i == 30 else 8000) for i in range(61)] + lines[-1:]
        text = frames.render_read(write_lines(d / "run-1.jsonl", with_mem))
        self.assertIn("\n  GPU memory: peak 9.57 GB, median 7.81 GB of 10.00 GB; near full (95 % or more) 1 of 61 s "
                      "sampled; the run's worst seconds here 1, 0 of them near full\n", text)
        text = frames.render_read(write_lines(d / "run-2.jsonl", lines))
        self.assertIn("\nGPU memory: no samples in this run\n", text)
        self.assertNotIn("GPU memory: peak", text)


if __name__ == "__main__":
    unittest.main()
