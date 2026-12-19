"""Plan T1009 stage B6a: the game's own numbers in the stats event and the limits that judge them (the plan's
key K7; dashboard/STATE.md, "The stats event").

With Star Citizen 5.0's stream read through CIG's SDK and the game's Debug Info option on, the stream's
model has a `debug` block: the event gains `server` (the server's frame rate, the ping, the packet loss) and
`gpu.vram` the game's own figures, and `service.stats.limits` three rows. Without it everything is as
before, byte for byte: the hashes here were taken from the tree before the stage's first edit. Every model is
written out or comes from `test_readouts_fields`' stand-in; no test reaches NVML, the performance counters or
the game. All data is invented.

    python -m unittest discover -s dashboard/tests -p "test_sysstats_server.py"
"""
import copy
import hashlib
import json
import time
import types
import unittest
from pathlib import Path

import scdash_testlib as lib
import test_readouts_fields as trf
import test_service_helpers as h
from scdash import config, readouts as ro, service, sysstats
from scdash.service import Service
from test_service import Clock, Probe, settings
from test_stats_service import StCase, until
from test_sysstats import NOW, fakes, row, sampler

OK = {"level": "ok", "word": None}
NONE = {"level": None, "word": None}


def model(state="in_game", stale=False, **debug):
    """A stream's model with the parts the stats read (plan T1009 5.4), and a text the stats never read."""
    d = {"fps": 58.0, "frame_ms": 17.2, "main_ms": 11.5, "render_ms": 8.2, "gpu_ms": 9.1, "vram_used_mb": 8397,
         "vram_budget_mb": 10240, "ping_ms": 64.0, "loss_pct": 0.4, "server_fps": 28.0}
    d.update(debug)
    return {"seat": "pilot", "stale": stale, "game": {"state": state, "menu": False}, "debug": d,
            "texts": {"place": "CanaryPlaceWalnut"}}


def build(stream=None, readings=None, limits=None, prev=None):
    """(event, levels) with the card's figures of `fakes()` unless `readings` says others."""
    if readings is None:
        readings = {name: f.values for name, f in fakes().items()}
    return sysstats.build(NOW, readings, fakes()["gpu"].static, {"state": "off"}, None, limits, prev, stream=stream)


def sha(text):
    return hashlib.sha256(text.encode("ascii")).hexdigest()


# ---------------------------------------------------------------------------- nothing sent: today's event

def today_scenes():
    """Three calls of `build` as it was: every value read; nothing read; every level lit, with limits and a
    memory of its own."""
    readings = {name: f.values for name, f in fakes().items()}
    static = fakes()["gpu"].static
    attrs = {"Width": "3840", "Height": "2160", "Upscaling": "4", "UpscalingTechnique": "2", "SysSpec": "2"}
    game = {"state": "capturing", "rows": [row(1797103430 + i) for i in range(10)],
            "head": {"picture": {"renderer": "Vulkan", "hz": 119.96}}}
    hot = {"cpu": {"load": 96.2}, "mem": {"used_gb": 62.0, "total_gb": 63.9}, "cpu_power": {"power_w": 141.0},
           "gpu": {"load": 100, "temp": 92, "power_w": 321.0, "mem_used_gb": 9.8, "mem_total_gb": 10.0}}
    limits = {"gpu_temp": {"warn": 60, "bad": 70}, "cpu_load": {"warn": 70, "bad": 99}}
    prev = {"cpu_load": "bad", "vram": "warn", "mem": "ok", "gpu_temp": None}
    return {"full": (NOW, readings, static, game, attrs, None, None),
            "nothing": (NOW, {}, {"power_limit_w": 320.0}, {"state": "off"}, None, None, None),
            "hot": (NOW, hot, static, {"state": "capture_off"}, attrs, limits, prev)}


class TodayUnchanged(unittest.TestCase):
    """The event and the levels' memory with no server numbers. PINNED: SHA-256 of `dumps(build(...)[0])` on
    main bc14aea, before this stage's first edit."""
    PINNED = {"full": "bde9e8bf67b682627b0de3dbf6124b52e65c0a3e6a3607e4e5fbe356e4eb0b77",
              "nothing": "d6ef9b6dac5a857793d60956adf68922ca2969a4127cd3f4be8f4097b0960aa4",
              "hot": "f6bb9ed68fe6a3ff903e2b1bb18e57c7c0831f42bd9a60a4e68c737a0f408902"}

    def streams(self):
        own = trf.sampled(trf.SdkStandIn(), source="own")
        self.assertIsInstance(own, dict)
        self.assertNotIn("debug", own, "an own model has none of stage B's keys")
        off = model()
        off["debug"] = None
        return {"no argument": {}, "None": {"stream": None}, "own": {"stream": own}, "debug null": {"stream": off},
                "only debug": {"stream": {"debug": None}}, "empty": {"stream": {}},
                "stale, no debug": {"stream": {"stale": True, "game": {"state": "front_end"}}},
                "not a model": {"stream": "words"}, "debug not a block": {"stream": {"debug": [28.0]}}}

    def test_the_event_is_todays_byte_for_byte(self):
        for scene, args in today_scenes().items():
            for name, kw in self.streams().items():
                with self.subTest(scene=scene, stream=name):
                    ev, levels = sysstats.build(*args, **kw)
                    self.assertEqual(sha(sysstats.dumps(ev)), self.PINNED[scene])
                    self.assertNotIn("server", ev)
                    self.assertNotIn("from", ev["gpu"]["vram"])
                    self.assertEqual(set(levels), {"fps", "gpu_temp", "gpu_power", "vram", "cpu_load", "mem"})

    def test_the_pins_can_fail(self):
        for scene, args in today_scenes().items():
            ev, _ = sysstats.build(*args, stream=model())
            self.assertNotEqual(sha(sysstats.dumps(ev)), self.PINNED[scene], scene)


# ---------------------------------------------------------------------------- the event's `server`

class TheServer(unittest.TestCase):
    """The brief's states, each with the whole object written out (the design's captures stats-<state>-A)."""

    def server(self, stream, **kw):
        ev, levels = build(stream, **kw)
        self.assertEqual(list(ev)[-1], "server", "the new key goes last")
        self.assertEqual(list(ev["server"]), ["state", "fps", "ping", "loss"])
        text = sysstats.dumps(ev)
        text.encode("ascii")                                            # one line of ASCII JSON, as it was
        self.assertEqual(json.loads(text), ev)
        return ev["server"], levels

    def test_main(self):
        got, levels = self.server(model())
        self.assertEqual(got, {"state": "ok", "fps": {"text": "28", **OK}, "ping": {"text": "64", **OK},
                               "loss": {"text": "0.4", **OK}})
        self.assertEqual([levels[k] for k in ("server_fps", "ping", "loss")], ["ok"] * 3)

    def test_busy(self):
        got, levels = self.server(model(server_fps=4.0, ping_ms=1240.0, loss_pct=100.0))
        self.assertEqual(got, {"state": "ok", "fps": {"text": "4", "level": "bad", "word": "VERY LOW"},
                               "ping": {"text": "1,240", "level": "bad", "word": "VERY HIGH"},
                               "loss": {"text": "100", "level": "bad", "word": "VERY HIGH"}})
        self.assertEqual([levels[k] for k in ("server_fps", "ping", "loss")], ["bad"] * 3)

    def test_amber(self):
        got, _ = self.server(model(server_fps=9.0, ping_ms=150.0, loss_pct=2.0))
        self.assertEqual(got, {"state": "ok", "fps": {"text": "9", "level": "warn", "word": "LOW"},
                               "ping": {"text": "150", "level": "warn", "word": "HIGH"},
                               "loss": {"text": "2.0", "level": "warn", "word": "HIGH"}})

    def test_an_ordinary_server_is_not_marked(self):
        """T1048: 5.0's servers ran at about 13 [seen, Dec 19], so the recommended pair is 10 / 5: amber is a slow one."""
        for fps, level in ((30.0, "ok"), (13.0, "ok"), (11.0, "ok"), (10.0, "ok"), (9.0, "warn"), (5.0, "warn"), (4.0, "bad")):
            self.assertEqual(self.server(model(server_fps=fps))[0]["fps"]["level"], level, fps)

    def test_one_not_sent(self):
        got, levels = self.server(model(server_fps=None, ping_ms=200.0))
        self.assertEqual(got, {"state": "ok", "fps": {"text": "?", **NONE},
                               "ping": {"text": "200", "level": "warn", "word": "HIGH"}, "loss": {"text": "0.4", **OK}})
        self.assertIsNone(levels["server_fps"])
        unknown = {"text": "?", **NONE}
        got, _ = self.server({"debug": {}})                             # a block with no number in it
        self.assertEqual(got, {"state": "ok", "fps": unknown, "ping": unknown, "loss": unknown})

    def test_the_menu_and_the_loading_screen(self):
        dash = {"text": "\u2013", **NONE}
        for state in ("front_end", "loading"):
            got, levels = self.server(model(state, server_fps=6.0, loss_pct=None))
            self.assertEqual(got, {"state": "none", "fps": dash, "ping": dash, "loss": dash}, state)
            self.assertEqual([levels[k] for k in ("server_fps", "ping", "loss")], [None] * 3)
        for game in (None, {"state": None}, {"state": "in_game"}):      # not told: the numbers stand
            m = model()
            m["game"] = game
            self.assertEqual(self.server(m)[0]["state"], "ok", game)

    def test_stale(self):
        unknown = {"text": "?", **NONE}
        for state in ("in_game", "front_end"):                          # stale leads: nothing is known now
            m = model(state, stale=True, server_fps=6.0)
            got, levels = self.server(m)
            self.assertEqual(got, {"state": "stale", "fps": unknown, "ping": unknown, "loss": unknown}, state)
            self.assertEqual([levels[k] for k in ("server_fps", "ping", "loss")], [None] * 3)
            self.assertEqual(build(m)[0]["gpu"]["vram"], TheGamesVram.CARD, "the card's, no `from`")

    def test_the_texts_forms(self):
        for key, name, cases in (
                ("fps", "server_fps", ((0.0, "0"), (27.5, "28"), (29.4, "29"), (60.0, "60"), (1000.0, "1000"))),
                ("ping", "ping_ms", ((0.0, "0"), (9.5, "10"), (999.4, "999"), (999.5, "1,000"), (12345.0, "12,345"))),
                ("loss", "loss_pct", ((0.0, "0"), (0.04, "0"), (0.05, "0.1"), (1.0, "1.0"), (9.94, "9.9"), (9.96, "10"),
                                      (10.0, "10"), (12.46, "12"), (12.5, "13"), (99.6, "100"), (100.0, "100")))):
            for value, text in cases:
                self.assertEqual(self.server(model(**{name: value}))[0][key]["text"], text, (name, value))

    def test_each_is_judged_on_the_number_shown(self):
        got, _ = self.server(model(server_fps=10.5, ping_ms=149.5, loss_pct=9.96))
        self.assertEqual([(got[k]["text"], got[k]["level"]) for k in ("fps", "ping", "loss")],
                         [("11", "ok"), ("150", "warn"), ("10", "bad")])

    def test_numbers_that_are_not_finite_are_not_sent(self):
        got, _ = self.server(model(server_fps=float("nan"), ping_ms=True, loss_pct="0.4"))
        self.assertEqual([got[k]["text"] for k in ("fps", "ping", "loss")], ["?"] * 3)

    def test_the_margin_holds_a_level_through_prev(self):
        def run(name, key, values):
            prev, out = None, []
            for v in values:
                ev, prev = build(model(**{name: v}), prev=prev)
                out.append(ev["server"][key]["level"])
            return out
        self.assertEqual(run("ping_ms", "ping", (150.0, 149.0, 148.0)), ["warn", "warn", "ok"])
        self.assertEqual(run("server_fps", "fps", (4.0, 6.0, 7.0, 11.0, 12.0)), ["bad", "bad", "warn", "warn", "ok"])
        # packet loss has small numbers and a margin of its own, 0.5 (the lead's ruling, Dec 18); 0 always clears
        self.assertEqual(run("loss_pct", "loss", (10.0, 9.6, 9.5, 2.0, 1.6, 1.5)),
                         ["bad", "bad", "warn", "warn", "warn", "ok"])
        self.assertEqual(sysstats.level(0.2, 0.3, 1, "warn", 0.5), "warn")
        self.assertEqual(sysstats.level(0.0, 0.3, 1, "warn", 0.5), "ok")
        _, prev = build(model(ping_ms=150.0))
        _, prev = build(model(ping_ms=150.0, stale=True), prev=prev)    # a gap drops the memory, as every row's
        self.assertEqual(build(model(ping_ms=149.0), prev=prev)[0]["server"]["ping"]["level"], "ok")

    def test_the_limits_given_judge_it(self):
        limits = config.stats_setting("object", {"stats": {"limits": {
            "ping": {"warn": 40, "bad": 60}, "server_fps": {"warn": 50, "bad": 30}, "loss": {"warn": 1}}}})["limits"]
        got, _ = self.server(model(loss_pct=1.0), limits=limits)
        self.assertEqual([got[k]["word"] for k in ("fps", "ping", "loss")], ["VERY LOW", "VERY HIGH", "HIGH"])
        got, _ = self.server(model(), limits={"ping": {"warn": "x", "bad": 300}})
        self.assertEqual([got[k]["level"] for k in ("fps", "ping", "loss")], ["ok"] * 3, "the recommended ones")

    def test_the_model_is_read_and_never_changed_and_no_text_of_it_comes_out(self):
        m = model()
        before = copy.deepcopy(m)
        ev, _ = build(m)
        self.assertEqual(m, before)
        self.assertNotIn("Canary", sysstats.dumps(ev))
        m["game"]["state"] = "CanaryState"
        self.assertNotIn("Canary", sysstats.dumps(build(m)[0]))


# ---------------------------------------------------------------------------- the game's video memory

class TheGamesVram(unittest.TestCase):
    CARD = {"text": "7.9", "of": "10.0", "fill": 0.79, "level": "ok", "word": None}

    def vram(self, stream, **kw):
        return build(stream, **kw)[0]["gpu"]["vram"]

    def test_the_games_figures_take_the_row(self):
        got = self.vram(model())
        self.assertEqual(got, {"text": "8.2", "of": "10.0", "fill": 0.82, "level": "ok", "word": None, "from": "game"})
        self.assertEqual(list(got)[-1], "from")
        self.assertEqual(self.vram(model(vram_used_mb=24576, vram_budget_mb=24576)),
                         {"text": "24.0", "of": "24.0", "fill": 1.0, "level": "bad", "word": "FULL", "from": "game"})
        self.assertEqual(self.vram(model(vram_used_mb=9318)),
                         {"text": "9.1", "of": "10.0", "fill": 0.91, "level": "warn", "word": "NEAR FULL", "from": "game"})
        self.assertEqual(self.vram(model(vram_used_mb=10800))["fill"], 1.0, "past its budget: the bar is full")
        self.assertEqual(self.vram(model(vram_used_mb=0))["text"], "0.0", "a zero is a number")

    def test_the_games_figures_with_no_card_read_and_in_the_menu(self):
        self.assertEqual(self.vram(model(), readings={})["text"], "8.2")
        self.assertEqual(self.vram(model("front_end"))["from"], "game", "the menu draws on the card too")

    def test_else_the_cards_with_no_from_key(self):
        for name, stream in (("a budget of 0", model(vram_budget_mb=0)), ("no budget", model(vram_budget_mb=None)),
                             ("no use", model(vram_used_mb=None)), ("stale", model(stale=True)),
                             ("no debug block", {"stale": False}), ("not a number", model(vram_used_mb=True))):
            self.assertEqual(self.vram(stream), self.CARD, name)

    def test_the_row_keeps_its_level_when_the_source_changes(self):
        _, prev = build(model(vram_used_mb=9318))
        self.assertEqual(prev["vram"], "warn")
        got = build(None, readings={"gpu": {"mem_used_gb": 8.9, "mem_total_gb": 10.0}}, prev=prev)[0]["gpu"]["vram"]
        self.assertEqual(got["level"], "warn", "one row, one memory: 89 % is inside the margin")


# ---------------------------------------------------------------------------- the settings

class TheSetting(unittest.TestCase):
    def test_the_recommended_pairs_and_the_rows(self):
        lim = config.DEFAULTS["stats"]["limits"]
        self.assertEqual({k: lim[k] for k in ("server_fps", "ping", "loss")},
                         {"server_fps": {"warn": 10, "bad": 5}, "ping": {"warn": 150, "bad": 300},
                          "loss": {"warn": 2, "bad": 10}})
        self.assertEqual(list(lim)[-3:], ["server_fps", "ping", "loss"])
        self.assertEqual(config.STATS_SERVER_ROWS, (("server_fps", "Server frame rate", "fps", 1, 1000),
                                                    ("ping", "Ping", "ms", 1, 9999), ("loss", "Packet loss", "%", 1, 100)))
        self.assertEqual(len(config.STATS_LIMIT_ROWS), 6, "today's six")
        keys = [key for key, _low, _words in sysstats.LEVELS.values()]
        self.assertEqual(sorted(keys), sorted(r[0] for r in config.STATS_LIMIT_ROWS + config.STATS_SERVER_ROWS))
        for key, low, _words in sysstats.LEVELS.values():
            self.assertIs(low, key in config.STATS_LOW_IS_BAD, key)
        example = json.loads(config.EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(example["stats"], config.DEFAULTS["stats"])

    def test_the_pair_check(self):
        fault = config.stats_pair_fault
        for name, warn, bad in (("server_fps", 20, 10), ("ping", 150, 300), ("loss", 2, 10), ("ping", 9998, 9999),
                                ("server_fps", 1000, 1), ("loss", 1, 100)):
            self.assertIsNone(fault(name, warn, bad), name)
        for name, warn, bad, words in (
                ("server_fps", 10, 20, "Server frame rate: amber must be above red"),
                ("server_fps", 20, 20, "Server frame rate: amber must be above red"),
                ("server_fps", 1001, 10, "Server frame rate: whole numbers from 1 to 1000"),
                ("ping", 300, 150, "Ping: amber must be below red"),
                ("ping", 150, 10000, "Ping: whole numbers from 1 to 9999"),
                ("loss", 10, 2, "Packet loss: amber must be below red"),
                ("loss", 0, 10, "Packet loss: whole numbers from 1 to 100"),
                ("loss", 0.5, 10, "Packet loss: whole numbers from 1 to 100")):
            self.assertEqual(fault(name, warn, bad), words)

    def test_the_file(self):
        limits, problems = config.stats_limits({"ping": {"warn": 100}, "server_fps": {"warn": 10, "bad": 20},
                                                "loss": {"warn": 5, "bad": 101}})
        self.assertEqual(limits["ping"], {"warn": 100, "bad": 300})
        self.assertEqual(limits["server_fps"], {"warn": 10, "bad": 5}, "the wrong way round: the recommended pair")
        self.assertEqual(limits["loss"], {"warn": 2, "bad": 10})
        self.assertEqual(len(problems), 2)

    def test_a_pair_the_user_set_stays(self):
        """T1048 moved the recommended pair from 20 / 10: a file that holds 20 / 10 keeps it."""
        for mine in ({"warn": 20, "bad": 10}, {"warn": 25, "bad": 12}):
            self.assertEqual(config.stats_limits({"server_fps": mine}), (dict(config.DEFAULTS["stats"]["limits"], server_fps=mine), []))


# ---------------------------------------------------------------------------- the sampler's argument

class TheSamplersStream(unittest.TestCase):
    def made(self, stream, pages=lambda: 1):
        published = []
        return sysstats.Sampler(fakes(), published.append, pages, lambda: {"state": "off"}, lambda: None, None,
                                clock=lambda: NOW, settings=lambda live: None, stream=stream), published

    def test_asked_once_a_sample_and_not_with_no_page(self):
        asked, pages = [], [1]
        s, published = self.made(lambda: asked.append(1) or model(), pages=lambda: pages[0])
        s.sample()
        s.sample()
        self.assertEqual(len(asked), 2)
        self.assertEqual(json.loads(published[-1])["server"]["fps"]["text"], "28")
        pages[0] = 0
        s.sample()
        self.assertEqual((len(asked), len(published)), (2, 2))

    def test_the_memory_runs_through_the_samples(self):
        m = [None]
        s, published = self.made(lambda: m[0])
        for ping in (150.0, 149.0, 148.0):
            m[0] = model(ping_ms=ping)
            s.sample()
        self.assertEqual([json.loads(t)["server"]["ping"]["level"] for t in published], ["warn", "warn", "ok"])

    def test_one_that_raises_costs_the_key_for_that_sample_only(self):
        bad = [False]

        def stream():
            if bad[0]:
                raise RuntimeError("invented")
            return model()
        s, published = self.made(stream)
        for bad[0] in (False, True, False):
            s.sample()
        self.assertEqual(["server" in json.loads(t) for t in published], [True, False, True])
        plain, plain_out = sampler(fakes())                             # no `stream` given at all
        plain.sample()
        self.assertEqual(published[1], plain_out[0], "that sample is today's event")


# ---------------------------------------------------------------------------- the service

class ServerCase(StCase):
    """A service with fake stats sources and a Readouts on the stand-in for CIG's SDK reader."""

    def made(self, source, limits=None, mode="live", **debug):
        stats = {"enabled": True}
        if limits is not None:
            stats["limits"] = limits
        path = Path(self.inst.data) / config.CONFIG_NAME                # in the file too: a write's look reads it
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"stats": stats}), encoding="utf-8")
        s = settings()
        s["stats"] = config.stats_setting("object", {"stats": stats})
        self.inst.write_log(h.RUN_A.read_bytes())
        exe = Path(self.inst.log).parent / "Bin64" / Path(s["game_process"]).name   # the gate's one stat
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"")
        reader = trf.SdkStandIn(r=trf.readings(**debug))
        live = ro.Readouts(None, None, reader=reader, clock=trf.Clock(), source=source)
        live.allow = lambda on, port=None, bridge=None: ro.Readouts.allow(live, True, 50051)
        svc = Service(self.inst.data, self.inst.log, s, mode=mode, probe=Probe(True), names=lib.NAMES,
                      clock=Clock(time.time()), stats_sources=self.sources, readouts=live)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        for _ in range(3):
            live._clock.t += 1.5
            svc._next_probe = 0.0
            svc.tick()
        return svc

    def event(self, svc, newer_than=None):
        """The newest stats event: any, or one at least two after the side event's number `newer_than`."""
        def got():
            side = svc.hub._side.get("stats")
            return side if side is not None and (newer_than is None or side[0] >= newer_than + 2) else None
        side = until(got, timeout=5.0, svc=svc)
        self.assertIsNotNone(side, "no stats event")
        return json.loads(side[1])

    def limits_post(self, svc, value):
        return svc._api_settings(types.SimpleNamespace(json={"key": "stats.limits", "value": value}))


class TheEventFromTheService(ServerCase):
    def test_sdk_publishes_the_server_and_the_games_vram(self):
        svc = self.made("sdk")
        self.assertEqual(svc._ro_model["debug"]["server_fps"], 28.0)
        self.assertIs(svc._st_stream(), svc._ro_model, "one reference, the loop's own")
        self.pages(svc, 1)
        ev = self.event(svc)
        self.assertEqual(ev["server"], {"state": "ok", "fps": {"text": "28", **OK}, "ping": {"text": "64", **OK},
                                        "loss": {"text": "0.4", **OK}})
        self.assertEqual(ev["gpu"]["vram"], {"text": "8.2", "of": "10.0", "fill": 0.82, "level": "ok", "word": None,
                                             "from": "game"})
        text = json.dumps(ev)
        for v in trf.EXPECTED["texts"].values():
            self.assertIn(v, svc._ro_model["texts"].values(), "the model carries the texts")
            self.assertNotIn(v, text)

    def test_no_server_key_on_own_and_both_and_with_debug_info_off(self):
        off = {name: trf.DROP for _, name, _, _ in ro.DEBUG}
        for source, debug in (("own", {}), ("both", {}), ("sdk", off)):
            svc = self.made(source, **debug)
            self.assertIsInstance(svc._ro_model, dict, "the stream is read")
            svc.hub._side.pop("stats", None)
            self.pages(svc, 1)
            ev = self.event(svc)
            self.assertNotIn("server", ev, source)
            self.assertEqual(ev["gpu"]["vram"], TheGamesVram.CARD, source)
            svc.close()


class TheLimitRows(ServerCase):
    """`service.stats`. PINNED: SHA-256 of the JSON of `[_st_block(), settings["stats.limits"]]` on main bc14aea,
    before this stage's first edit, the same for every source."""
    PINNED = {"plain": "7f2e242a363da0c0f765b66e65dad4a61831c002fca1567963c25f0d538f15b4",
              "custom": "943634099df4aff4bff6001e69e82e893efd9c6a7aa58c87bf04fe2ae865e605"}
    SIX = ["fps", "gpu_temp", "gpu_power_pct", "vram_pct", "cpu_load", "mem_pct"]
    THREE = [{"key": "server_fps", "label": "Server frame rate", "unit": "fps", "low": True, "warn": 10, "bad": 5,
              "rec": {"warn": 10, "bad": 5}, "min": 1, "max": 1000},
             {"key": "ping", "label": "Ping", "unit": "ms", "low": False, "warn": 150, "bad": 300,
              "rec": {"warn": 150, "bad": 300}, "min": 1, "max": 9999},
             {"key": "loss", "label": "Packet loss", "unit": "%", "low": False, "warn": 2, "bad": 10,
              "rec": {"warn": 2, "bad": 10}, "min": 1, "max": 100}]

    def pin(self, svc):
        return sha(json.dumps([svc._st_block(), svc._settings_in_force()["stats.limits"]], ensure_ascii=True))

    def test_own_has_todays_rows(self):
        for source in ("own", "both"):
            for name, limits in (("plain", None), ("custom", {"fps": {"warn": 50, "bad": 35}})):
                svc = self.made(source, limits)
                self.assertEqual(svc._ro_source, source)
                self.assertEqual(self.pin(svc), self.PINNED[name], (source, name))
                self.assertEqual(self.message(svc)["stats"], svc._st_block())
                svc.close()

    def test_a_pair_of_the_three_in_the_file_shows_nowhere_on_own(self):
        svc = self.made("own", {"ping": {"warn": 90, "bad": 200}})
        self.assertEqual(self.pin(svc), self.PINNED["plain"])
        status, answer = self.limits_post(svc, {"ping": {"warn": 100, "bad": 250}})
        self.assertEqual((status, answer["error"]), (400, service.STATS_LIMITS_NAMES), "not a row in force")
        self.assertEqual(service.STATS_LIMITS_NAMES, "a pair's name must be one of: " + ", ".join(self.SIX))

    def test_no_server_rows_in_a_replay_whatever_the_source(self):
        svc = self.made("sdk", mode="replay")
        self.assertEqual(svc._ro_source, "sdk")
        self.assertEqual([r["key"] for r in svc._st_block()["limits"]], self.SIX)

    def test_sdk_has_three_more_after_todays_six(self):
        svc = self.made("sdk")
        block = self.message(svc)["stats"]
        self.assertEqual([r["key"] for r in block["limits"]], self.SIX + ["server_fps", "ping", "loss"])
        self.assertEqual(block["limits"][6:], self.THREE)
        self.assertEqual(list(block["limits"][6]), list(block["limits"][0]), "the same keys in the same order")
        self.assertIs(block["custom"], False)
        six = dict(block, limits=block["limits"][:6])
        force = {k: v for k, v in svc._settings_in_force()["stats.limits"].items() if k in self.SIX}
        self.assertEqual(sha(json.dumps([six, force], ensure_ascii=True)), self.PINNED["plain"], "the six are today's")

    def test_custom_when_one_of_the_three_differs(self):
        for limits, want in (({"loss": {"warn": 3, "bad": 10}}, True), ({"loss": {"warn": 2, "bad": 10}}, False),
                             ({"server_fps": {"warn": 25, "bad": 10}}, True), ({"ping": {"warn": 150, "bad": 301}}, True)):
            svc = self.made("sdk", limits)
            self.assertIs(svc._st_block()["custom"], want, limits)
            svc.close()

    def test_a_posted_limit_is_taken_and_in_force_at_the_next_sample(self):
        svc = self.made("sdk")
        self.pages(svc, 1)
        self.assertEqual(self.event(svc)["server"]["ping"]["level"], "ok")
        status, answer = self.limits_post(svc, {"ping": {"warn": 50, "bad": 60}})
        self.assertEqual((status, answer["changed"], answer["applied"]), (200, True, True), answer)
        self.assertEqual(answer["settings"]["stats.limits"]["ping"], {"warn": 50, "bad": 60})
        held = json.loads((Path(self.inst.data) / config.CONFIG_NAME).read_text(encoding="utf-8"))
        self.assertEqual(held["stats"]["limits"], {"ping": {"warn": 50, "bad": 60}})
        block = svc._st_block()
        self.assertIs(block["custom"], True)
        self.assertEqual((block["limits"][7]["warn"], block["limits"][7]["bad"]), (50, 60))
        ev = self.event(svc, newer_than=svc.hub._side["stats"][0])
        self.assertEqual(ev["server"]["ping"], {"text": "64", "level": "bad", "word": "VERY HIGH"})
        status, answer = self.limits_post(svc, "recommended")
        self.assertEqual((status, answer["applied"]), (200, True))
        self.assertIs(svc._st_block()["custom"], False)

    def test_the_endpoints_words_name_the_rows_in_force(self):
        svc = self.made("sdk")
        nine = ", ".join(self.SIX + ["server_fps", "ping", "loss"])
        for value, words in (({"Ping": {"warn": 1, "bad": 2}}, "a pair's name must be one of: " + nine),
                             ({}, 'limits must be "recommended" or an object of one to 9 pairs, like '
                                  '{"fps": {"warn": 45, "bad": 30}}'),
                             ({"server_fps": {"warn": 10, "bad": 20}}, "Server frame rate: amber must be above red"),
                             ({"loss": {"warn": 2}}, "Packet loss: give warn and bad, and nothing else")):
            status, answer = self.limits_post(svc, value)
            self.assertEqual((status, answer["error"]), (400, words))
        every = {r[0]: ({"warn": r[4], "bad": r[3]} if r[0] in config.STATS_LOW_IS_BAD else {"warn": r[3], "bad": r[4]})
                 for r in config.STATS_LIMIT_ROWS + config.STATS_SERVER_ROWS}
        status, answer = self.limits_post(svc, every)
        self.assertEqual((status, answer["applied"]), (200, True), "all nine at once")


if __name__ == "__main__":
    unittest.main()
