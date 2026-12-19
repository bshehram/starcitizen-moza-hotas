"""Tests of the stats panel's service side (T658 stage S1: `scdash/sysstats.py` and `config.stats_setting`).

No test calls NVML, PDH or the system's own figures: every source here is a fake, or a real source class
over a fake library. Names and numbers are invented. The real sources are run by hand:
`python -m scdash.sysstats` from `dashboard/`, with the game closed.

    python -m unittest discover -s dashboard/tests -p "test_sysstats.py"
"""
import scdash_testlib  # noqa: F401  (the browser tripwire and the service fence)
import ast
import json
import logging
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import canaries  # noqa: E402
from scdash import config, frames, sysstats, telemetry_auth  # noqa: E402

NOW = 1797103445.4


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


class Fake:
    """A source driven by the test: `values` its reading, `open_error` / `read_error` raised, `block` an
    event every read waits on. Counts every call."""

    def __init__(self, values, static=None):
        self.values = values
        self.static = static
        self.open_error = self.read_error = None
        self.block = None
        self.calls = {"open": 0, "read": 0, "close": 0}

    def open(self):
        self.calls["open"] += 1
        if self.open_error is not None:
            raise self.open_error

    def read(self):
        self.calls["read"] += 1
        if self.block is not None:
            self.block.wait(30)
        if self.read_error is not None:
            raise self.read_error
        return dict(self.values)

    def close(self):
        self.calls["close"] += 1


def fakes():
    return {"cpu": Fake({"load": 31.2}), "mem": Fake({"used_gb": 26.3, "total_gb": 63.9}),
            "gpu": Fake({"load": 92, "temp": 71, "power_w": 298.4, "mem_used_gb": 7.9, "mem_total_gb": 10.0},
                        static={"name": "Invented GPU", "temp_max": 93.0, "power_limit_w": 320.0}),
            "cpu_power": Fake({"power_w": 112.3})}


def row(t, n=57, ms=1000.0, gpu=None):
    """An `s` row of `n` frames in `ms`, all GPU-bound unless `gpu` says how many ms are."""
    g = ms if gpu is None else gpu
    return {"k": "s", "t": t, "n": n, "ms": ms, "max": 30.0, "gpu": g, "cpu": ms - g, "cap": 0.0, "unk": 0.0,
            "lock": 0, "drop": 0, "h": {str(frames.band(ms / n)): n}}


class Logs(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def logger():
    log = logging.getLogger("test_sysstats.%d" % id(object()))
    log.propagate = False
    handler = Logs()
    log.addHandler(handler)
    return log, handler


def sampler(sources, pages=1, game=None, live=None, log=None, mono=None):
    published = []
    s = sysstats.Sampler(sources, published.append, lambda: pages, lambda: game or {"state": "off"},
                         lambda: None, live, log=log, mono=mono or Clock(), clock=lambda: NOW,
                         settings=lambda live: None)
    return s, published


# ================================================================================ R1

class R1NoProcessNoChild(unittest.TestCase):
    def test_r1_the_module_opens_no_process_starts_none_and_imports_only_the_standard_library(self):
        src = Path(sysstats.__file__).read_text(encoding="utf-8")
        for word in ("OpenProcess", "psutil", "subprocess", "Popen", "os.system"):
            self.assertNotIn(word, src, word)
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name.split(".")[0], sys.stdlib_module_names, alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0:
                    self.assertIn(node.module.split(".")[0], sys.stdlib_module_names, node.module)
                else:
                    self.assertTrue({a.name for a in node.names} <= {"frames", "telemetry_auth", "config"}, node.module)


# ================================================================================ R2

class R2EachSourceAlone(unittest.TestCase):
    def test_r2_a_source_raising_at_open_is_null_the_rest_right_and_tried_again_after_60_s(self):
        src = fakes()
        src["gpu"].open_error = sysstats.SourceGone("no card here")
        log, logs = logger()
        mono = Clock()
        s, out = sampler(src, log=log, mono=mono)
        ev = json.loads(s.sample())
        self.assertEqual(ev["gpu"]["temp"], {"text": None, "level": None, "word": None})
        self.assertEqual(ev["gpu"]["power"]["text"], None)
        self.assertEqual((ev["cpu"]["load"]["text"], ev["mem"]["text"], ev["cpu"]["power"]["text"]), ("31", "26.3", "112"))
        self.assertEqual(s.status()["sources"]["gpu"], "unavailable: no card here")
        self.assertEqual((src["gpu"].calls["open"], src["gpu"].calls["close"]), (1, 1))
        self.assertEqual(len(logs.lines), 1)
        for t in (1.0, 30.0, 59.9):
            mono.now = 1000.0 + t
            s.sample()
        self.assertEqual(src["gpu"].calls["open"], 1)
        self.assertEqual(len(logs.lines), 1)
        mono.now = 1060.0
        src["gpu"].open_error = None
        ev = json.loads(s.sample())
        self.assertEqual(src["gpu"].calls["open"], 2)
        self.assertEqual(ev["gpu"]["temp"]["text"], "71")
        self.assertEqual(s.status()["sources"]["gpu"], "ok")
        self.assertEqual(len(logs.lines), 2)

    def test_r2_a_source_failing_after_good_reads_gives_nulls_never_its_old_numbers(self):
        src = fakes()
        log, logs = logger()
        mono = Clock()
        s, out = sampler(src, log=log, mono=mono)
        self.assertEqual(json.loads(s.sample())["mem"]["text"], "26.3")
        self.assertEqual(logs.lines, [])                      # a first "ok" is not news
        src["mem"].read_error = RuntimeError("driver gone")
        ev = json.loads(s.sample())
        self.assertEqual(ev["mem"], {"text": None, "of": None, "fill": None, "level": None, "word": None})
        self.assertEqual(ev["gpu"]["temp"]["text"], "71")
        self.assertEqual(src["mem"].calls["close"], 1)
        self.assertTrue(s.status()["sources"]["mem"].startswith("unavailable: RuntimeError: driver gone"))
        mono.now += 61
        ev = json.loads(s.sample())                           # opened again, fails again: no new line
        self.assertEqual(src["mem"].calls["open"], 2)
        self.assertIsNone(ev["mem"]["text"])
        self.assertEqual(len(logs.lines), 1)


# ================================================================================ R3

class R3NoPageNoCall(unittest.TestCase):
    def test_r3_with_no_page_no_source_is_called_and_nothing_is_published(self):
        src = fakes()
        s, out = sampler(src, pages=0)
        for _ in range(3):
            self.assertIsNone(s.sample())
        self.assertEqual(out, [])
        self.assertTrue(all(sum(f.calls.values()) == 0 for f in src.values()))
        self.assertEqual(s.status()["samples"], 0)

    def test_r3_the_thread_reads_only_while_a_page_is_open(self):
        src = fakes()
        pages = [0]
        out = []
        s = sysstats.Sampler(src, out.append, lambda: pages[0], lambda: {"state": "off"}, lambda: None, None,
                             every=0.01)
        s.start()
        try:
            time.sleep(0.15)
            self.assertEqual(sum(sum(f.calls.values()) for f in src.values()), 0)
            pages[0] = 1
            deadline = time.monotonic() + 5
            while not out and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(out)
            self.assertTrue(s.status()["sampling"])
        finally:
            s.stop()
        self.assertFalse(s.status()["sampling"])
        self.assertEqual([f.calls["close"] for f in src.values()], [1, 1, 1, 1])


# ================================================================================ R4

class R4StopWithAHungSource(unittest.TestCase):
    def test_r4_stop_returns_within_2_s_while_a_read_never_returns(self):
        src = fakes()
        src["gpu"].block = threading.Event()
        out = []
        s = sysstats.Sampler(src, out.append, lambda: 1, lambda: {"state": "off"}, lambda: None, None, every=0.01)
        self.assertTrue(s.start())
        deadline = time.monotonic() + 5
        while src["gpu"].calls["read"] == 0 and time.monotonic() < deadline:
            time.sleep(0.005)
        t0 = time.monotonic()
        s.stop()
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertFalse(s.start())                          # the stuck thread holds the sources
        src["gpu"].block.set()
        deadline = time.monotonic() + 5
        while src["gpu"].calls["close"] == 0 and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertEqual(src["gpu"].calls["close"], 1)
        self.assertEqual(out, [])                            # nothing published after the stop
        time.sleep(0.05)
        self.assertTrue(s.start())
        s.stop()


# ================================================================================ R5

SHAPE = {"v": 1, "t": 0, "game": {"state": 0, "word": 0},
         "fps": {"text": 0, "level": 0, "word": 0, "low": 0, "ms": 0, "limit": 0},
         "graph": 0,
         "gpu": {"load": {"text": 0, "fill": 0}, "temp": {"text": 0, "level": 0, "word": 0},
                 "power": {"text": 0, "of": 0, "fill": 0, "level": 0, "word": 0},
                 "vram": {"text": 0, "of": 0, "fill": 0, "level": 0, "word": 0}},
         "cpu": {"load": {"text": 0, "fill": 0, "level": 0, "word": 0}, "power": {"text": 0}, "temp": 0},
         "mem": {"text": 0, "of": 0, "fill": 0, "level": 0, "word": 0},
         "settings": {"text": 0, "parts": 0}}


def keys_of(d):
    return {k: keys_of(v) if isinstance(v, dict) and k not in ("graph",) else None for k, v in d.items()}


class R5TheEventsShape(unittest.TestCase):
    def full(self):
        rows = [row(1797103430 + i) for i in range(10)]
        attrs = {"Width": "3840", "Height": "2160", "Upscaling": "4", "UpscalingTechnique": "2", "SysSpec": "2"}
        head = {"picture": {"renderer": "Vulkan", "hz": 119.96}}
        readings = {name: f.values for name, f in fakes().items()}
        return sysstats.build(NOW, readings, fakes()["gpu"].static,
                              {"state": "capturing", "rows": rows, "head": head}, attrs, None, None)[0]

    def test_r5_every_key_of_data_shapes_and_no_other_in_one_ascii_line(self):
        ev = self.full()
        self.assertEqual(keys_of(ev), keys_of(SHAPE))
        self.assertEqual(ev["v"], 1)
        self.assertEqual(ev["t"], 1797103445)
        self.assertEqual(set(ev["graph"]), {"step_s", "top", "fps"})
        text = sysstats.dumps(ev)
        self.assertNotIn("\n", text)
        text.encode("ascii")
        self.assertEqual(json.loads(text), ev)
        self.assertEqual(ev["settings"]["text"],
                         "Vulkan · 3840x2160 · DLSS Performance · Medium · VSync on · 120 Hz")
        self.assertEqual(ev["fps"], {"text": "57", "level": "ok", "word": None, "low": "57", "ms": "17.5",
                                     "limit": "GPU-bound"})
        self.assertEqual(ev["gpu"]["power"], {"text": "298", "of": "320", "fill": 0.93, "level": "ok", "word": None})

    def test_r5_nothing_read_is_null_with_its_fill_level_and_word_and_of_kept_when_known(self):
        ev, levels = sysstats.build(NOW, {}, {"power_limit_w": 320.0}, {"state": "off"}, None, None, None)
        self.assertEqual(keys_of(ev), keys_of(SHAPE))
        self.assertEqual(ev["gpu"]["power"], {"text": None, "of": "320", "fill": None, "level": None, "word": None})
        self.assertEqual(ev["gpu"]["load"], {"text": None, "fill": None})
        self.assertEqual(ev["cpu"], {"load": {"text": None, "fill": None, "level": None, "word": None},
                                     "power": {"text": None}, "temp": None})
        self.assertEqual(ev["settings"], {"text": None, "parts": []})
        self.assertEqual((ev["game"], ev["graph"]), ({"state": "off", "word": "Game not running"}, None))
        self.assertTrue(all(v is None for v in ev["fps"].values()))
        self.assertTrue(all(v is None for v in levels.values()))

    def test_r5_numbers_that_are_not_finite_are_null(self):
        readings = {"cpu": {"load": float("nan")}, "gpu": {"temp": float("inf"), "load": True}}
        ev = sysstats.build(NOW, readings, None, {"state": "off"}, None, None, None)[0]
        self.assertIsNone(ev["cpu"]["load"]["text"])
        self.assertIsNone(ev["gpu"]["temp"]["text"])
        self.assertIsNone(ev["gpu"]["load"]["text"])
        sysstats.dumps(ev)

    def test_the_states_words(self):
        for state, word in (("capture_off", "Capture off"), ("starting", "Starting"),
                            ("unavailable", "Capture unavailable"), ("failed", "Capture failed"),
                            ("no_frames", "Capture failed"), ("bogus", "Capture failed")):
            ev = sysstats.build(NOW, {}, None, {"state": state}, None, None, None)[0]
            self.assertEqual(ev["game"]["word"], word, state)


# ================================================================================ R6

class R6Levels(unittest.TestCase):
    def test_r6_high_is_bad_entered_at_the_number_and_left_past_it_by_the_margin(self):
        lv = sysstats.level
        self.assertEqual([lv(v, 85, 95) for v in (84.9, 85, 94.9, 95)], ["ok", "warn", "warn", "bad"])
        self.assertEqual(lv(94, 85, 95, prev="bad", margin=2), "bad")
        self.assertEqual(lv(93, 85, 95, prev="bad", margin=2), "warn")
        self.assertEqual(lv(84, 85, 95, prev="warn", margin=2), "warn")
        self.assertEqual(lv(83, 85, 95, prev="warn", margin=2), "ok")
        self.assertEqual(lv(50, 85, 95, prev="bad", margin=2), "ok")
        self.assertEqual(lv(84, 85, 95, prev="bad", margin=2), "warn")
        self.assertEqual(lv(96, 85, 95, prev="warn", margin=2), "bad")
        self.assertIsNone(lv(None, 85, 95, prev="bad", margin=2))

    def test_r6_the_frame_rate_is_low_is_bad(self):
        lv = sysstats.level
        self.assertEqual([lv(v, 45, 30, low=True) for v in (45, 44, 30, 29)], ["ok", "warn", "warn", "bad"])
        self.assertEqual(lv(31, 45, 30, prev="bad", margin=2, low=True), "bad")
        self.assertEqual(lv(32, 45, 30, prev="bad", margin=2, low=True), "warn")
        self.assertEqual(lv(46, 45, 30, prev="warn", margin=2, low=True), "warn")
        self.assertEqual(lv(47, 45, 30, prev="warn", margin=2, low=True), "ok")

    def test_r6_build_holds_a_level_through_the_margin_and_drops_it_with_a_null(self):
        def cpu(load, prev):
            ev, levels = sysstats.build(NOW, {"cpu": {"load": load}}, None, {"state": "off"}, None, None, prev)
            return ev["cpu"]["load"], levels
        got, prev = cpu(96, None)
        self.assertEqual((got["level"], got["word"]), ("bad", "MAXED"))
        got, prev = cpu(94, prev)
        self.assertEqual((got["level"], got["word"]), ("bad", "MAXED"))
        got, prev = cpu(None, prev)
        self.assertEqual((got["level"], prev["cpu_load"]), (None, None))
        got, prev = cpu(94, prev)                             # no level kept through the null
        self.assertEqual((got["level"], got["word"]), ("warn", "HIGH"))

    def test_r6_gpu_temp_from_the_card_from_83_93_without_one_and_from_the_limits_when_given(self):
        def temp(t, static, limits=None):
            ev = sysstats.build(NOW, {"gpu": {"temp": t}}, static, {"state": "off"}, None, limits, None)[0]
            return ev["gpu"]["temp"]["level"], ev["gpu"]["temp"]["word"]
        self.assertEqual(temp(79, {"temp_max": 90.0}), ("ok", None))
        self.assertEqual(temp(80, {"temp_max": 90.0}), ("warn", "WARM"))
        self.assertEqual(temp(90, {"temp_max": 90.0}), ("bad", "HOT"))
        self.assertEqual(temp(82, {}), ("ok", None))
        self.assertEqual(temp(83, {}), ("warn", "WARM"))
        self.assertEqual(temp(93, None), ("bad", "HOT"))
        limits = config.stats_setting("object", {"stats": {"limits": {"gpu_temp": {"warn": 60, "bad": 70}}}})["limits"]
        self.assertEqual(temp(65, {"temp_max": 90.0}, limits), ("warn", "WARM"))

    def test_r6_each_level_row_with_its_words_and_its_limit(self):
        limits = config.stats_limits(None)[0]
        readings = {"gpu": {"power_w": 305.0, "mem_used_gb": 9.8, "mem_total_gb": 10.0},
                    "mem": {"used_gb": 55.0, "total_gb": 63.9}}
        ev = sysstats.build(NOW, readings, {"power_limit_w": 320.0}, {"state": "off"}, None, limits, None)[0]
        self.assertEqual((ev["gpu"]["power"]["level"], ev["gpu"]["power"]["word"]), ("warn", "NEAR LIMIT"))
        self.assertEqual((ev["gpu"]["vram"]["level"], ev["gpu"]["vram"]["word"]), ("bad", "FULL"))
        self.assertEqual((ev["mem"]["level"], ev["mem"]["word"]), ("warn", "NEAR FULL"))
        rows = [row(1797103436 + i, n=25) for i in range(5)]
        ev = sysstats.build(NOW, {}, None, {"state": "capturing", "rows": rows}, None, limits, None)[0]
        self.assertEqual((ev["fps"]["text"], ev["fps"]["level"], ev["fps"]["word"]), ("25", "bad", "VERY LOW"))
        ev = sysstats.build(NOW, {"gpu": {"load": 100}}, None, {"state": "off"}, None, limits, None)[0]
        self.assertEqual(ev["gpu"]["load"], {"text": "100", "fill": 1.0})   # no level for GPU load

    def test_r6_limits_from_the_file_and_a_wrong_pair_takes_its_default(self):
        got = config.stats_setting("object", {"stats": {"enabled": True, "limits": {
            "cpu_load": {"warn": 50, "bad": 60}, "mem_pct": {"warn": 95, "bad": 85},
            "fps": {"warn": 20, "bad": 40}, "vram_pct": {"warn": "90"}, "gpu_power_pct": {"bad": 99},
            "gpu_temp": {"warn": 70}, "nonsense": 1}}})
        self.assertIs(got["enabled"], True)
        lim = got["limits"]
        self.assertEqual(lim["cpu_load"], {"warn": 50, "bad": 60})
        self.assertEqual(lim["mem_pct"], {"warn": 85, "bad": 95})
        self.assertEqual(lim["fps"], {"warn": 45, "bad": 30})
        self.assertEqual(lim["vram_pct"], {"warn": 90, "bad": 97})
        self.assertEqual(lim["gpu_power_pct"], {"warn": 95, "bad": 99})
        self.assertIsNone(lim["gpu_temp"])
        self.assertEqual(len(got["problems"]), 5)
        self.assertFalse(any("nonsense" in p for p in got["problems"]))
        ev = sysstats.build(NOW, {"cpu": {"load": 55}}, None, {"state": "off"}, None, lim, None)[0]
        self.assertEqual(ev["cpu"]["load"]["level"], "warn")


class R27NewLimitsDropTheLevelsMemory(unittest.TestCase):
    """T658 stage S5 (R27): the sampler's first sample with other limits judges every value afresh; with
    the same limits the memory stays (the margin of section 3)."""

    def test_r27_a_change_of_limits_drops_the_memory_and_the_same_limits_keep_it(self):
        src = {"cpu": Fake({"load": 86})}
        limits = [{"cpu_load": {"warn": 85, "bad": 95}}]
        out = []
        s = sysstats.Sampler(src, out.append, lambda: 1, lambda: {"state": "off"}, lambda: limits[0], None,
                             mono=Clock(), clock=lambda: NOW, settings=lambda live: None)

        def level():
            s.sample()
            return json.loads(out[-1])["cpu"]["load"]["level"]
        self.assertEqual(level(), "warn", "86 is at or over 85")
        src["cpu"].values = {"load": 84}
        self.assertEqual(level(), "warn", "84 is held: not 2 under 85")
        limits[0] = {"cpu_load": {"warn": 85, "bad": 95}}           # the same numbers in a new object
        self.assertEqual(level(), "warn", "the same limits keep the memory")
        src["cpu"].values = {"load": 86}
        self.assertEqual(level(), "warn")
        limits[0] = {"cpu_load": {"warn": 87, "bad": 95}}
        self.assertEqual(level(), "ok", "86 under the new 87, judged afresh (held by the margin with memory)")
        src["cpu"].values = {"load": 88}
        self.assertEqual(level(), "warn")
        src["cpu"].values = {"load": 86}
        self.assertEqual(level(), "warn", "the memory is kept again under the new limits")

    def test_limit_pair_is_the_recommended_pair_with_no_limits(self):
        self.assertEqual(sysstats.limit_pair("gpu_temp", {}, {"temp_max": 90.0}), (80.0, 90.0))
        self.assertEqual(sysstats.limit_pair("gpu_temp", {}, None), sysstats.GPU_TEMP_FALLBACK)
        self.assertEqual(sysstats.limit_pair("vram", {}, None), (90.0, 97.0))


# ================================================================================ R7

class R7FrameRateFromTheCaptureOnly(unittest.TestCase):
    def build(self, state, rows, now=NOW):
        return sysstats.build(now, {}, None, {"state": state, "rows": rows, "head": None}, None, None, None)[0]

    def test_r7_null_unless_capturing_and_the_newest_row_ended_at_most_10_s_ago(self):
        rows = [row(1797103430 + i) for i in range(5)]       # the newest ended at ...435
        self.assertEqual(self.build("capturing", rows, now=1797103445.0)["fps"]["text"], "57")
        late = self.build("capturing", rows, now=1797103445.5)
        self.assertEqual(late["game"], {"state": "no_frames", "word": "No frames"})
        self.assertTrue(all(v is None for v in late["fps"].values()))
        self.assertIsNone(late["graph"])
        for state in ("off", "capture_off", "starting", "unavailable", "failed"):
            ev = self.build(state, rows, now=1797103440.0)
            self.assertTrue(all(v is None for v in ev["fps"].values()), state)
            self.assertIsNone(ev["graph"], state)
        self.assertEqual(self.build("capturing", [], now=1797103440.0)["game"]["state"], "no_frames")

    def test_r7_last_3_rows_for_the_rate_60_for_the_low_10_for_the_limit(self):
        rows = [row(1797103370 + i, n=60, ms=1000.0, gpu=0.0) for i in range(62)]
        rows[-5:] = [row(1797103427 + i, n=40, ms=1000.0) for i in range(5)]
        ev = self.build("capturing", rows, now=1797103440.0)
        self.assertEqual(ev["fps"]["text"], "40")
        self.assertEqual(ev["fps"]["ms"], "25.0")
        self.assertEqual(ev["fps"]["limit"], "Mixed")
        self.assertIsNotNone(ev["fps"]["low"])
        self.assertIsNone(self.build("capturing", rows[-9:], now=1797103440.0)["fps"]["low"])

    def test_r7_the_sampler_asks_the_capture_s_recent_only_while_capturing(self):
        asked = []

        def recent():
            asked.append(1)
            return [row(int(NOW) - 3)]
        snap = {"state": "capture_off", "recent": recent, "head": None}
        s, out = sampler(fakes(), game=snap)
        self.assertIsNone(json.loads(s.sample())["fps"]["text"])
        self.assertEqual(asked, [])
        snap["state"] = "capturing"
        self.assertEqual(json.loads(s.sample())["fps"]["text"], "57")
        self.assertEqual(asked, [1])

    def test_the_graph_60_buckets_of_5_s_gaps_null_and_the_top(self):
        now = 1797103445.0                                  # newest bucket: [...435, ...440)
        rows = [row(1797103435, n=90), row(1797103436, n=70), row(1797103425, n=30), row(1797103440, n=10),
                row(1797103130, n=50), row(1797103140, n=50)]
        g = self.build("capturing", rows, now=now)["graph"]
        self.assertEqual(len(g["fps"]), 60)
        self.assertEqual(g["fps"][-1], 80)                  # 160 frames over 2 s; ...440 not yet in a bucket
        self.assertEqual(g["fps"][-3], 30)
        self.assertIsNone(g["fps"][-2])
        self.assertEqual(g["fps"][0], 50)                   # ...140 is the oldest bucket; ...130 is out
        self.assertEqual((g["step_s"], g["top"]), (5, 80))
        self.assertEqual(self.build("capturing", [row(1797103436, n=40)], now=now)["graph"]["top"], 60)


# ================================================================================ R12

class R12NothingWrittenNothingLogged(unittest.TestCase):
    def test_r12_a_hundred_samples_write_no_file_and_no_log_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = Path(tmp) / "LIVE"
            attrs = live.joinpath(*telemetry_auth.PROFILE)
            attrs.parent.mkdir(parents=True)
            attrs.write_text('<Attributes><Attr name="SysSpec" value="3"/><Attr name="VSync" value="0"/></Attributes>',
                             encoding="utf-8")
            data = Path(tmp) / "data"
            data.mkdir()
            before = sorted(str(p) for p in Path(tmp).rglob("*"))
            log, logs = logger()
            mono = Clock()
            out = []
            s = sysstats.Sampler(fakes(), out.append, lambda: 1, lambda: {"state": "off"}, lambda: None, live,
                                 log=log, mono=mono)
            for i in range(100):
                mono.now += 1
                s.sample()
            self.assertEqual(sorted(str(p) for p in Path(tmp).rglob("*")), before)
            self.assertEqual(logs.lines, [])
            self.assertEqual(len(out), 100)
            self.assertEqual(json.loads(out[-1])["settings"]["parts"], ["TSR", "High", "VSync off"])
            st = s.status()
            self.assertEqual(st["samples"], 100)
            self.assertIsInstance(st["last_ms"], float)


# ================================================================================ the settings line

class TheSettingsLine(unittest.TestCase):
    def test_parts_in_order_with_the_head_and_without_it(self):
        attrs = {"Width": "2560", "Height": "1440", "UpscalingTechnique": "1", "Upscaling": "2", "SysSpec": "3",
                 "SysSpec_Shadows": "3", "VSync": "1"}
        head = {"picture": {"renderer": "Vulkan", "hz": 143.9}}
        self.assertEqual(sysstats.settings_parts(attrs, head),
                         ["Vulkan", "2560x1440", "FSR Quality", "High", "VSync on", "144 Hz"])
        self.assertEqual(sysstats.settings_parts(attrs, None), ["2560x1440", "FSR Quality", "High", "VSync on"])
        self.assertEqual(sysstats.settings_parts(None, head), [])

    def test_defaults_custom_and_numbers_the_tables_do_not_know(self):
        self.assertEqual(sysstats.settings_parts({}, None), ["TSR", "VSync on"])
        attrs = {"UpscalingTechnique": "7", "Upscaling": "9", "SysSpec": "4", "SysSpec_Water": "2", "VSync": "2"}
        self.assertEqual(sysstats.settings_parts(attrs, None),
                         ["UpscalingTechnique 7 Upscaling 9", "Custom (Very High)", "VSync 2"])
        self.assertEqual(sysstats.settings_parts({"SysSpec": "5"}, None), ["TSR", "SysSpec 5", "VSync on"])

    def test_read_settings_reads_the_file_and_gives_none_for_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(sysstats.read_settings(tmp))
            path = Path(tmp).joinpath(*telemetry_auth.PROFILE)
            path.parent.mkdir(parents=True)
            path.write_text('<Attributes><Attr name="Width" value="1920"/><Attr value="x"/></Attributes>',
                            encoding="utf-8")
            self.assertEqual(sysstats.read_settings(tmp), {"Width": "1920"})
            path.write_text('<Attributes><Attr name="SysSpec_Water" value="2"/><Attr name="FOV" value="49"/></Attributes>',
                            encoding="utf-8")
            self.assertEqual(sysstats.read_settings(tmp), {"SysSpec_Water": "2"}, "only what the line words")
            path.write_text("<Attributes", encoding="utf-8")
            self.assertIsNone(sysstats.read_settings(tmp))
        self.assertIsNone(sysstats.read_settings(None))

    def test_the_names_read_are_the_names_the_line_words(self):
        """`read_settings` drops what `settings_parts` does not ask for, so a part that asks for a new
        attribute without naming it here would be silently empty."""
        asked = set()

        class Attrs(dict):
            def get(self, key, default=None):
                asked.add(key)
                return dict.get(self, key, default)

            def __getitem__(self, key):
                asked.add(key)
                return dict.__getitem__(self, key)
        sysstats.settings_parts(Attrs({n: "1" for n in sysstats.SETTINGS_NAMES}), None)
        self.assertEqual(asked, set(sysstats.SETTINGS_NAMES))

    def test_the_sampler_holds_nothing_of_the_telemetry_passphrase(self):
        """Review T1057 F1: the settings file is the one the passphrase is in, and the sampler kept
        the whole of it for as long as the stats panel ran."""
        canary = "".join(("invented-", "canary-", "sysstats-9d"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).joinpath(*telemetry_auth.PROFILE)
            path.parent.mkdir(parents=True)
            for end, parts in (("</Attributes>", ["TSR", "High", "VSync on"]), ("<Attr name=", None)):
                with self.subTest(end=end):
                    path.write_text('<Attributes><Attr name="SysSpec" value="3"/><Attr name="GameTelemetryPassphrase" '
                                    'value="%s"/>%s' % (canary, end), encoding="utf-8")
                    out = []
                    log, logs = logger()
                    s = sysstats.Sampler(fakes(), out.append, lambda: 1, lambda: {"state": "off"}, lambda: None,
                                         Path(tmp), log=log, mono=Clock())
                    s.sample()
                    self.assertEqual((json.loads(out[-1])["settings"] or {}).get("parts") or None, parts)
                    self.assertNotIn(canary, repr((vars(s), out, logs.lines)))
                    self.assertEqual(canaries.holders(canary), [])

    def test_the_settings_are_read_at_the_start_on_a_move_to_or_from_off_and_each_minute(self):
        reads = []
        game = {"state": "off"}
        mono = Clock()
        s = sysstats.Sampler(fakes(), lambda t: None, lambda: 1, lambda: game, lambda: None, "LIVE", mono=mono,
                             settings=lambda live: reads.append(mono.now) or {"SysSpec": "2"})
        for _ in range(3):
            mono.now += 1
            s.sample()
        self.assertEqual(reads, [1001.0])
        game["state"] = "capture_off"
        mono.now += 1
        s.sample()
        game["state"] = "capturing"
        mono.now += 1
        s.sample()
        self.assertEqual(reads, [1001.0, 1004.0])
        mono.now = 1064.0
        s.sample()
        self.assertEqual(reads, [1001.0, 1004.0, 1064.0])


# ================================================================================ the sources' own rules

class Lib:
    """A fake of `_Nvml` or `_Pdh`."""

    def __init__(self, **values):
        self.__dict__.update(values)
        self.closed = 0

    def shutdown(self):
        self.closed += 1

    close = shutdown


class TheSources(unittest.TestCase):
    def test_cpu_load_from_the_system_times_none_first_and_after_a_gap(self):
        times = [(100, 300, 100), (160, 400, 200), (200, 500, 300), (230, 600, 400)]
        mono = Clock(0.0)
        src = sysstats.CpuSource(times=lambda: times.pop(0), mono=mono)
        src.open()
        self.assertEqual(src.read(), {"load": None})
        mono.now = 1.0
        self.assertEqual(src.read(), {"load": 70.0})        # 200 of time, 60 idle
        mono.now = 4.5
        self.assertEqual(src.read(), {"load": None})        # 3.5 s later: a new start
        mono.now = 5.5
        self.assertEqual(src.read(), {"load": 85.0})

    def test_memory_in_gib_and_nonsense_raises(self):
        src = sysstats.MemSource(status=lambda: (64 * 2 ** 30, 40 * 2 ** 30))
        src.open()
        self.assertEqual(src.read(), {"used_gb": 24.0, "total_gb": 64.0})
        src = sysstats.MemSource(status=lambda: (0, 0))
        src.open()
        self.assertRaises(sysstats.SourceGone, src.read)

    def test_gpu_static_values_watts_and_gib_and_none_answered_raises(self):
        lib = Lib(name=lambda: "Invented GPU", threshold=lambda kind: 93 if kind == 3 else None,
                  power_limit_mw=lambda: 320000, utilization=lambda: 92, temperature=lambda: 71,
                  power_mw=lambda: 298400, memory=lambda: (8 * 2 ** 30, 10 * 2 ** 30))
        src = sysstats.GpuSource(lib=lambda: lib)
        src.open()
        self.assertEqual(src.static, {"name": "Invented GPU", "temp_max": 93.0, "power_limit_w": 320.0})
        self.assertEqual(src.read(), {"load": 92.0, "temp": 71.0, "power_w": 298.4, "mem_used_gb": 8.0,
                                      "mem_total_gb": 10.0})
        lib.temperature = lambda: None
        self.assertIsNone(src.read()["temp"])
        for name in ("utilization", "power_mw", "memory"):
            setattr(lib, name, lambda: None)
        self.assertRaises(sysstats.SourceGone, src.read)
        src.close()
        src.close()
        self.assertEqual(lib.closed, 1)

    def test_cpu_power_milliwatts_first_collect_gap_and_the_0_9_s_rule(self):
        collects = []
        lib = Lib(collect=lambda: collects.append(1), value=lambda: 112300.0)
        mono = Clock(0.0)
        src = sysstats.CpuPowerSource(lib=lambda path: lib, mono=mono)
        src.open()
        self.assertEqual(src.read(), {"power_w": None})     # the first collect of a query
        mono.now = 0.5
        self.assertEqual(src.read(), {"power_w": None})     # under 0.9 s: the last value, no collect
        self.assertEqual(len(collects), 1)
        mono.now = 1.0
        self.assertEqual(src.read(), {"power_w": 112.3})
        mono.now = 1.8
        self.assertEqual(src.read(), {"power_w": 112.3})
        self.assertEqual(len(collects), 2)
        mono.now = 5.0
        self.assertEqual(src.read(), {"power_w": None})     # more than 3 s after the last collect
        lib.value = lambda: None
        mono.now = 6.0
        self.assertEqual(src.read(), {"power_w": None})

    @unittest.skipIf(os.name == "nt", "off Windows only")
    def test_off_windows_every_real_source_raises_at_open(self):
        for src in sysstats.real_sources().values():
            self.assertRaises(sysstats.SourceGone, src.open)


# ================================================================================ the setting

class TheSetting(unittest.TestCase):
    def test_off_in_the_code_and_in_the_example_with_the_recommended_limits(self):
        self.assertIs(config.DEFAULTS["stats"]["enabled"], False)
        ex = json.loads(config.EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(ex["stats"], config.DEFAULTS["stats"])
        self.assertIn("_stats", ex)
        self.assertEqual(config.stats_setting("missing", None), config.DEFAULTS["stats"])
        self.assertEqual(config.DEFAULTS["stats"]["limits"],
                         {"fps": {"warn": 45, "bad": 30}, "gpu_temp": None, "gpu_power_pct": {"warn": 95, "bad": 100},
                          "vram_pct": {"warn": 90, "bad": 97}, "cpu_load": {"warn": 85, "bad": 95},
                          "mem_pct": {"warn": 85, "bad": 95}, "server_fps": {"warn": 10, "bad": 5},
                          "ping": {"warn": 150, "bad": 300}, "loss": {"warn": 2, "bad": 10}})

    def test_the_switch_fails_closed_and_limits_never_turn_it_off(self):
        cases = {"not an object": {"stats": "on"}, "a key other than enabled and limits": {"stats": {"Enabled": True}},
                 "not true or false": {"stats": {"enabled": "true"}}}
        for words, raw in cases.items():
            got = config.stats_setting("object", raw)
            self.assertIs(got["enabled"], False, words)
            self.assertIn(words, got["refused"])
            self.assertEqual(got["limits"], config.DEFAULTS["stats"]["limits"])
        self.assertIs(config.stats_setting("damaged", "not JSON")["enabled"], False)
        got = config.stats_setting("object", {"stats": {"enabled": True, "limits": "loud", "_why": "a comment"}})
        self.assertEqual((got["enabled"], len(got["problems"])), (True, 1))
        self.assertEqual(config.stats_setting("object", {"stats": {"enabled": True, "limits": {}}}),
                         {"enabled": True, "limits": config.DEFAULTS["stats"]["limits"]})

    def test_load_settings_judges_the_block_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config.json").write_text(json.dumps({"stats": {"enabled": True, "limits": {
                "cpu_load": {"warn": 70}}}}), encoding="utf-8")
            s, notes = config.load_settings(tmp)
        self.assertEqual(notes, [])
        self.assertEqual((s["stats"]["enabled"], s["stats"]["limits"]["cpu_load"]), (True, {"warn": 70, "bad": 95}))
        self.assertEqual(config.DEFAULTS["stats"]["limits"]["cpu_load"], {"warn": 85, "bad": 95})


if __name__ == "__main__":
    unittest.main()
