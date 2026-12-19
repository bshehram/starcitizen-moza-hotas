"""T658 stage S2: the stats panel in the service (dashboard/STATE.md, "The stats event").

The switch `stats.enabled` (off in the code; read live, as `frames.enabled`; 409 in a replay), the
sampler's life (only a live instance with the switch on has one; its thread started and stopped by the
loop to match the switch), the snapshot of the game it reads (the state words), `service.stats` in the
message, `status.stats`, and the tests' fence. The sampler alone is test_sysstats.py, the stream's side
events test_server.py's `SideEvents`.

**No test here reaches NVML or the performance counters**: every service is given fake sources (S1's
`test_sysstats.fakes`), or, for the fence's own test, none. The sampler is made with a short interval.
All data is invented."""
import functools
import json
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, service, sysstats
from scdash.service import Service
from test_service import Case, Clock, Probe, settings
from test_sysstats import fakes

EVERY = 0.05                                       # the sampler's interval in these tests


def until(cond, timeout=5.0, svc=None):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        got = cond()
        if got:
            return got
        if svc is not None:
            svc.tick()
        time.sleep(0.02)
    return None


def reads(sources):
    return sum(s.calls["read"] + s.calls["open"] for s in sources.values())


def stats_threads():
    return [t for t in threading.enumerate() if t.name == "scdash-stats" and t.is_alive()]


class StCase(Case):
    def setUp(self):
        super().setUp()
        made = functools.partial(sysstats.Sampler, every=EVERY)
        p = mock.patch.object(service.sysstatslib, "Sampler", made)
        p.start()
        self.addCleanup(p.stop)
        self.sources = fakes()

    def tearDown(self):
        for s in self.sources.values():
            if s.block is not None:
                s.block.set()
        super().tearDown()                         # Service.close stops each sampler

    def svc(self, stats_block=True, running=True, mode="live", sources=True):
        s = settings()
        if stats_block is not None:
            s["stats"] = config.stats_setting("object", {"stats": {"enabled": True}}) if stats_block is True \
                else stats_block
        self.inst.write_log(h.RUN_A.read_bytes())
        svc = Service(self.inst.data, self.inst.log, s, mode=mode, probe=Probe(running), names=lib.NAMES,
                      clock=Clock(time.time()), stats_sources=self.sources if sources else None)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        return svc

    @staticmethod
    def pages(svc, n):
        with svc.hub._cond:
            svc.hub._clients = n

    def post(self, svc, value):
        return svc._api_settings(types.SimpleNamespace(json={"key": "stats.enabled", "value": value}))

    def held(self):
        return json.loads((Path(self.inst.data) / config.CONFIG_NAME).read_text(encoding="utf-8"))

    def message(self, svc):
        return json.loads(svc.hub.latest)["service"]

    def log_text(self, svc):
        return svc.paths.log.read_text(encoding="utf-8") if svc.paths.log.is_file() else ""


# ---------------------------------------------------------------------------- the switch (R10)

class TheSwitch(StCase):
    def test_off_by_default_no_sampler_no_thread_no_call(self):
        before = len(stats_threads())
        svc = self.svc(stats_block=None)
        self.pages(svc, 1)
        for _ in range(5):
            svc.tick()
        time.sleep(0.2)
        self.assertIsNone(svc._st_sampler, "no sampler while off")
        self.assertEqual(len(stats_threads()), before, "no thread while off")
        self.assertEqual(reads(self.sources), 0)
        st = svc.status()["stats"]
        self.assertEqual((st["enabled"], st["why_off"], st["sampling"], st["samples"]),
                         (False, service.STATS_OFF_WORDS, False, 0))
        self.assertIs(self.message(svc)["stats"]["on"], False)
        self.assertEqual(svc._settings_in_force()["stats.enabled"], "off")
        self.assertEqual(config.DEFAULTS["stats"]["enabled"], False, "off in the code")
        example = json.loads((Path(service.__file__).resolve().parents[1] / "config.example.json")
                             .read_text(encoding="utf-8"))
        self.assertIs(example["stats"]["enabled"], False, "off in the example")

    def test_a_replay_with_the_switch_on_samples_nothing_and_post_is_409(self):
        svc = self.svc(mode="replay")
        self.pages(svc, 1)
        for _ in range(5):
            svc.tick()
        time.sleep(0.2)
        self.assertIsNone(svc._st_sampler)
        self.assertEqual(reads(self.sources), 0)
        self.assertEqual(svc.status()["stats"]["why_off"], "a replay")
        self.assertIs(self.message(svc)["stats"]["on"], False)
        status, answer = self.post(svc, "on")
        self.assertEqual((status, answer["error"]), (409, "a replay samples no stats"))
        self.assertFalse((Path(self.inst.data) / config.CONFIG_NAME).exists(), "nothing written")

    def test_post_on_and_off_write_the_file_and_the_message_follows(self):
        svc = self.svc(stats_block=None)
        status, answer = self.post(svc, "on")
        self.assertEqual(status, 200, answer)
        self.assertEqual((answer["value"], answer["applied"], answer["settings"]["stats.enabled"]), ("on", True, "on"))
        self.assertIs(self.held()["stats"]["enabled"], True)
        self.assertIs(self.message(svc)["stats"]["on"], True)
        svc.tick()
        self.assertIsNotNone(svc._st_sampler, "the loop's next turn starts it")
        self.assertTrue(svc._st_started)
        for bad in ("yes", True, "On", None):
            status, answer = self.post(svc, bad)
            self.assertEqual(status, 400, bad)
            self.assertIn("on, off", answer["error"])
        status, answer = self.post(svc, "off")
        self.assertEqual((status, answer["settings"]["stats.enabled"]), (200, "off"))
        self.assertIs(self.held()["stats"]["enabled"], False)
        self.assertIs(self.message(svc)["stats"]["on"], False)
        svc.tick()
        self.assertFalse(svc._st_started, "the loop's next turn stops it")
        self.assertTrue(until(lambda: not stats_threads()), "its thread ends")
        self.assertEqual(svc.status()["stats"]["why_off"], service.STATS_OFF_WORDS)

    def test_a_hand_edit_is_followed_live_switch_and_limits(self):
        svc = self.svc(stats_block=None)
        path = Path(self.inst.data) / config.CONFIG_NAME
        path.write_text('{"stats": {"enabled": true, "limits": {"fps": {"warn": 50, "bad": 40}}}}', encoding="utf-8")
        self.assertTrue(until(lambda: svc._st_started, svc=svc), "switched on by the file")
        self.assertEqual(svc._st_limits_now()["fps"], {"warn": 50, "bad": 40}, "the hand edit's limits")
        self.assertEqual(svc.board_hints["stats_limits"]["fps"], {"warn": 50, "bad": 40}, "the Game page's too (plan T1049 7.3)")
        self.assertIs(self.message(svc)["stats"]["on"], True, "the message carries the switch")
        time.sleep(0.05)
        path.write_text('{"stats": {"enabled": true, "limits": {"fps": {"warn": 2, "bad": 40}}}}', encoding="utf-8")
        self.assertTrue(until(lambda: svc._st_limits_now()["fps"] == {"warn": 45, "bad": 30}, svc=svc),
                        "a pair the wrong way round takes its recommended one")
        lines = [ln for ln in self.log_text(svc).splitlines() if "stats.limits.fps" in ln]
        self.assertEqual(len(lines), 1, "its problem logged once")
        for _ in range(5):
            svc._theme_sig = None
            svc.tick()
        lines = [ln for ln in self.log_text(svc).splitlines() if "stats.limits.fps" in ln]
        self.assertEqual(len(lines), 1, "and not again while it stays")
        time.sleep(0.05)
        path.write_text('{"stats": {"enabled": "yes"}}', encoding="utf-8")
        self.assertTrue(until(lambda: not svc._st_started, svc=svc), "a wrong value means off")
        self.assertIn("not true or false", svc.status()["stats"]["why_off"])
        self.assertIs(self.message(svc)["stats"]["on"], False)
        self.assertNotIn("a restart is needed for stats", self.log_text(svc), "stats is read live")

    def test_a_refused_block_at_the_start_is_off_and_says_why(self):
        block = config.stats_setting("object", {"stats": {"enabled": True, "x": 1}})
        svc = self.svc(stats_block=block)
        svc.tick()
        self.assertIsNone(svc._st_sampler)
        self.assertIn("key other than enabled and limits", svc.status()["stats"]["why_off"])


# ---------------------------------------------------------------------------- the sampler's life (R3, R4, R12)

class TheSampler(StCase):
    def test_no_page_then_a_page_then_none(self):
        svc = self.svc()
        svc.tick()
        self.assertTrue(svc._st_started)
        time.sleep(10 * EVERY)
        self.assertEqual(reads(self.sources), 0, "no page: no call to any source")
        self.assertNotIn("stats", svc.hub._side)
        self.pages(svc, 1)
        self.assertTrue(until(lambda: reads(self.sources) >= 8 and svc.status()["stats"]["samples"] >= 2))
        event = json.loads(svc.hub._side["stats"][1])
        self.assertEqual((event["v"], event["game"]["state"]), (1, "capture_off"), "published on the state stream")
        self.assertEqual(event["cpu"]["load"]["text"], "31")
        st = svc.status()["stats"]
        self.assertEqual((st["enabled"], st["sampling"], st["pages"]), (True, True, 1))
        self.assertEqual(st["sources"], {"cpu": "ok", "mem": "ok", "gpu": "ok", "cpu_power": "ok"})
        self.assertIsInstance(st["last_ms"], float)
        self.pages(svc, 0)
        time.sleep(3 * EVERY)
        n = reads(self.sources)
        time.sleep(10 * EVERY)
        self.assertEqual(reads(self.sources), n, "no page again: no call again")
        self.assertFalse(svc.status()["stats"]["sampling"])

    def test_a_source_that_blocks_forever_never_holds_the_loop_and_stop_is_back_within_2_s(self):
        self.sources["gpu"].block = threading.Event()
        svc = self.svc()
        self.pages(svc, 1)
        svc.tick()
        self.assertTrue(until(lambda: self.sources["gpu"].calls["read"] >= 1))
        time.sleep(0.2)
        slowest = 0.0
        for _ in range(20):                        # the loop turns at its usual rate meanwhile
            t0 = time.monotonic()
            svc.tick()
            slowest = max(slowest, time.monotonic() - t0)
        self.assertLess(slowest, 0.5, "a turn never waits on the hung sampler")
        self.assertEqual(svc.status()["stats"]["enabled"], True, "status answers")
        t0 = time.monotonic()
        self.post(svc, "off")
        svc.tick()                                 # the switch-off's stop: the one wait the loop has
        self.assertLess(time.monotonic() - t0, 2.0)
        for _ in range(3):                         # while off, no turn waits again
            t0 = time.monotonic()
            svc.tick()
            self.assertLess(time.monotonic() - t0, 0.5)
        self.post(svc, "on")
        for _ in range(5):                         # a start refused while the thread is held: no new wait
            t0 = time.monotonic()
            svc.tick()
            self.assertLess(time.monotonic() - t0, 0.5)
        self.assertFalse(svc._st_started, "not started while the old thread is held")
        self.sources["gpu"].block.set()
        self.assertTrue(until(lambda: svc._st_started, svc=svc), "started once it is let go")

    def test_the_services_stop_is_back_within_2_s_with_a_hung_source(self):
        self.sources["cpu"].block = threading.Event()
        self.inst.write_log(h.log_bytes())
        s = settings(stats=config.stats_setting("object", {"stats": {"enabled": True}}))
        svc = Service(self.inst.data, self.inst.log, s, probe=Probe(False), names=lib.NAMES,
                      clock=Clock(time.time()), stats_sources=self.sources)
        self.services.append(svc)
        t = threading.Thread(target=svc.run)
        t.start()
        try:
            self.assertTrue(until(lambda: svc._st_started))
            self.pages(svc, 1)
            self.assertTrue(until(lambda: self.sources["cpu"].calls["read"] >= 1))
            beat = svc.loop_age()
            time.sleep(0.5)
            self.assertLess(svc.loop_age(), 0.5, "the loop still turns (age was %.2f)" % beat)
            t0 = time.monotonic()
            svc.request_stop()
            t.join(15)
            self.assertFalse(t.is_alive())
            self.assertLess(time.monotonic() - t0, 2.0 + 1.5, "the stop waits on the sampler at most 2 s")
            self.assertFalse(svc._st_started)
        finally:
            self.pages(svc, 0)
            svc.request_stop()
            t.join(15)

    def test_switched_ten_times_a_second(self):
        svc = self.svc(stats_block=None)
        self.pages(svc, 1)
        for i in range(20):
            self.post(svc, "on" if i % 2 == 0 else "off")
            svc.tick()
            time.sleep(0.1)
        self.assertFalse(svc._st_started)
        self.assertTrue(until(lambda: not stats_threads()), "no thread left behind")

    def test_nothing_under_data_and_no_line_per_sample(self):
        svc = self.svc()
        svc.tick()
        files = sorted(p.relative_to(self.inst.data).as_posix() for p in Path(self.inst.data).rglob("*"))
        lines = len(self.log_text(svc).splitlines())
        self.pages(svc, 1)
        self.assertTrue(until(lambda: svc.status()["stats"]["samples"] >= 20))
        self.pages(svc, 0)
        self.assertEqual(len(self.log_text(svc).splitlines()), lines, "no log line per sample")
        after = sorted(p.relative_to(self.inst.data).as_posix() for p in Path(self.inst.data).rglob("*"))
        self.assertEqual(after, files, "nothing written under data/")


# ---------------------------------------------------------------------------- the fence (R3)

class TheFence(StCase):
    def test_no_sources_given_reaches_neither_nvml_nor_pdh(self):
        self.assertTrue(service.os.environ.get(service.GAME_FENCE_ENV), "the tests' fence is set")
        with mock.patch.object(sysstats, "real_sources", side_effect=AssertionError("real sources")), \
                mock.patch.object(sysstats, "_Nvml", side_effect=AssertionError("NVML")), \
                mock.patch.object(sysstats, "_Pdh", side_effect=AssertionError("PDH")):
            svc = self.svc(sources=False)
            self.pages(svc, 1)
            svc.tick()
            self.assertTrue(until(lambda: svc.status()["stats"]["samples"] >= 2))
            st = svc.status()["stats"]["sources"]
            self.assertEqual(st, {name: "unavailable: not in a test" for name in sysstats.SOURCE_NAMES})
            self.assertTrue(all(isinstance(s, service.FencedStatsSource) for s in svc._st_sampler._sources.values()))
            event = json.loads(svc.hub._side["stats"][1])
            self.assertIsNone(event["cpu"]["load"]["text"])


# ---------------------------------------------------------------------------- the game's state words

class TheGameStates(StCase):
    def test_each_state_word(self):
        svc = self.svc()
        svc.game_running = False
        self.assertEqual(svc._st_snapshot()["state"], "off")
        svc.game_running = True
        svc._fr_on = False
        self.assertEqual(svc._st_snapshot()["state"], "capture_off")
        svc._fr_on = True
        for fr, word in (("waiting", "starting"), ("starting", "starting"), ("unavailable", "unavailable"),
                         ("failed", "failed"), ("something new", "failed")):
            with mock.patch.object(svc, "_fr_state", return_value=(fr, "words", None)):
                snap = svc._st_snapshot()
            self.assertEqual((snap["state"], snap["recent"], snap["head"]), (word, None, None), fr)

    def test_capturing_hands_on_the_captures_rows_and_its_own_run_head(self):
        svc = self.svc()
        svc.game_running, svc._fr_on = True, True
        cap, other = mock.Mock(), mock.Mock()
        head = {"settings": None, "picture": {"renderer": "Vulkan", "mode": "Borderless", "hz": 120, "scale": None}}
        svc.framecap, svc._fr_head = cap, (cap, head)
        with mock.patch.object(svc, "_fr_state", return_value=("capturing", "words", None)):
            snap = svc._st_snapshot()
            self.assertEqual((snap["state"], snap["recent"], snap["head"]), ("capturing", cap.recent, head))
            svc._fr_head = (other, head)               # a head of another run is not this one's
            self.assertIsNone(svc._st_snapshot()["head"])
            svc.framecap = None                        # cannot happen; no rows to hand on (the sampler: no frames)
            snap = svc._st_snapshot()
            self.assertEqual((snap["state"], snap["recent"], snap["head"]), ("capturing", None, None))

    def test_the_loop_hands_the_sampler_a_new_snapshot_each_turn(self):
        svc = self.svc()
        svc.tick()
        first = svc._st_game()
        self.assertEqual(first["state"], "capture_off")
        svc.game_running = False
        svc._next_probe = float("inf")
        with svc._lock:
            svc._st_turn()
        self.assertIsNot(svc._st_game(), first, "replaced whole, never changed in place")
        self.assertEqual(first["state"], "capture_off")
        self.assertEqual(svc._st_game()["state"], "off")


if __name__ == "__main__":
    unittest.main()
