"""T658 stage S5: the stats panel's limits in the service (plan section 9; dashboard/STATE.md, "The stats
event" and the settings endpoint's table).

`service.stats.limits` and `custom` in the message (R24), `stats.limits` in `POST /api/settings` with each
refusal before the lock and nothing written (R25), the file merged pair by pair through the settings' own
write path (R26), the sampler following a write and a hand edit with the levels' memory dropped (R27), and
`gpu_temp`'s recommended pair following the card (R28). Every service is given S1's fake sources
(`test_sysstats.fakes`): no test here reaches NVML or the performance counters. All data is invented."""
import scdash_testlib  # noqa: F401  (the browser tripwire and the service fence)
import json
import time
import types
import unittest
from pathlib import Path

from scdash import config, service
from test_stats_service import StCase, until
from test_sysstats import Fake

SIX = ["fps", "gpu_temp", "gpu_power_pct", "vram_pct", "cpu_load", "mem_pct"]
ORDER = SIX + ["server_fps", "ping", "loss"]          # a live service's rows; a replay has the six
ROWS = config.STATS_LIMIT_ROWS + config.STATS_SERVER_ROWS
ENTRY_KEYS = ["key", "label", "unit", "low", "warn", "bad", "rec", "min", "max"]
SHAPE = service.stats_limits_shape(ROWS)
NAMES = service.stats_limits_names(ROWS)


class Card(Fake):
    """S1's fake GPU source with its static values given at `open`, as the real source's are."""

    def __init__(self, card):
        super().__init__({"load": 92, "temp": 71, "power_w": 298.4, "mem_used_gb": 7.9, "mem_total_gb": 10.0})
        self.card = card

    def open(self):
        super().open()
        self.static = dict(self.card)


class LimitsCase(StCase):
    def svc_on(self, extra=None, mode="live"):
        """A service with the switch on in the file too (a write's look must not turn it off)."""
        self.put({"stats": dict({"enabled": True}, **(extra or {}))})
        return self.svc(mode=mode)

    def path(self):
        return Path(self.inst.data) / config.CONFIG_NAME

    def put(self, obj):
        self.path().parent.mkdir(parents=True, exist_ok=True)
        self.path().write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")

    def raw(self):
        return self.path().read_bytes() if self.path().is_file() else None

    def limits_post(self, svc, value):
        return svc._api_settings(types.SimpleNamespace(json={"key": "stats.limits", "value": value}))

    def block(self, svc):
        return self.message(svc)["stats"]

    def rows(self, svc):
        return {row["key"]: row for row in self.block(svc)["limits"]}

    def look(self, svc):
        """The loop's live look on the file as it is now (a hand edit), due now and whatever its signature."""
        svc._next_theme_check = 0
        svc._theme_sig = None
        svc.tick()

    def side(self, svc):
        got = svc.hub._side.get("stats")
        return (got[0], json.loads(got[1])) if got else (None, None)

    def events_after(self, svc, seq, n=2):
        """The newest stats event once `n` newer than `seq` were published (the sampler's own thread)."""
        def newer():
            s, ev = self.side(svc)
            return ev if s is not None and seq is not None and s >= seq + n or (seq is None and s is not None) \
                else None
        return until(newer, timeout=5.0, svc=svc)


# ---------------------------------------------------------------------------- R24: the message's block

class R24TheBlock(LimitsCase):
    def test_r24_nine_entries_in_order_with_their_keys_live(self):
        svc = self.svc_on()
        block = self.block(svc)
        self.assertEqual(list(block), ["on", "custom", "limits"])
        self.assertIs(block["on"], True)
        self.assertIs(block["custom"], False)
        self.assertEqual([row["key"] for row in block["limits"]], ORDER)
        for row in block["limits"]:
            self.assertEqual(list(row), ENTRY_KEYS, row["key"])
            for k in ("warn", "bad", "min", "max"):
                self.assertIs(type(row[k]), int, (row["key"], k))
            self.assertEqual(row["rec"], {"warn": row["warn"], "bad": row["bad"]}, row["key"])
        rows = self.rows(svc)
        self.assertEqual((rows["fps"]["label"], rows["fps"]["unit"], rows["fps"]["low"], rows["fps"]["min"],
                          rows["fps"]["max"]), ("Frame rate", "fps", True, 1, 1000))
        self.assertEqual((rows["gpu_temp"]["label"], rows["gpu_temp"]["unit"], rows["gpu_temp"]["min"],
                          rows["gpu_temp"]["max"]), ("GPU temperature", "°C", 30, 120))
        self.assertEqual((rows["gpu_power_pct"]["label"], rows["gpu_power_pct"]["unit"], rows["gpu_power_pct"]["min"],
                          rows["gpu_power_pct"]["max"]), ("GPU power", "% of limit", 10, 110))
        self.assertEqual([(rows[k]["label"], rows[k]["unit"], rows[k]["low"], rows[k]["min"], rows[k]["max"])
                          for k in ("vram_pct", "cpu_load", "mem_pct")],
                         [("GPU memory", "%", False, 1, 100), ("CPU load", "%", False, 1, 100),
                          ("Memory", "%", False, 1, 100)])
        for name, pair in config.DEFAULTS["stats"]["limits"].items():   # the recommended numbers' one home
            if pair is not None:
                self.assertEqual(rows[name]["rec"], pair, name)
        self.assertEqual(rows["gpu_temp"]["rec"], {"warn": 83, "bad": 93}, "no card read yet")

    def test_r24_the_same_block_in_a_replay_with_on_false(self):
        self.put({"stats": {"enabled": True, "limits": {"cpu_load": {"warn": 70, "bad": 90}}}})
        svc = self.svc(mode="replay", stats_block=config.stats_setting("object", json.loads(self.raw())))
        block = self.block(svc)
        self.assertIs(block["on"], False)
        self.assertEqual([row["key"] for row in block["limits"]], SIX, "a replay has no server")
        self.assertEqual({k: (r["warn"], r["bad"]) for k, r in self.rows(svc).items()}["cpu_load"], (70, 90))
        self.assertIs(block["custom"], True)

    def test_r24_custom_exactly_when_a_pair_in_force_differs(self):
        svc = self.svc_on({"limits": {"fps": {"warn": 45, "bad": 30}, "mem_pct": {"warn": "x"}}})
        self.assertIs(self.block(svc)["custom"], False, "a pair equal to its recommended one, an unusable one")
        self.put({"stats": {"enabled": True, "limits": {"mem_pct": {"warn": 80, "bad": 95}}}})
        self.look(svc)
        self.assertIs(self.block(svc)["custom"], True)
        self.assertEqual((self.rows(svc)["mem_pct"]["warn"], self.rows(svc)["mem_pct"]["rec"]),
                         (80, {"warn": 85, "bad": 95}))
        self.put({"stats": {"enabled": True, "limits": {"mem_pct": {"warn": 80.5, "bad": 95}}}})
        self.look(svc)
        self.assertIs(self.block(svc)["custom"], False, "a hand edit's fraction is not in force")
        self.assertEqual(self.rows(svc)["mem_pct"]["warn"], 85)

    def test_r24_a_change_of_limits_sends_the_message_again(self):
        svc = self.svc_on()
        before = svc.hub.latest
        status, _ = self.limits_post(svc, {"vram_pct": {"warn": 80, "bad": 95}})
        self.assertEqual(status, 200)
        svc.tick()
        self.assertNotEqual(svc.hub.latest, before)
        self.assertEqual((self.rows(svc)["vram_pct"]["warn"], self.rows(svc)["vram_pct"]["bad"]), (80, 95))


# ---------------------------------------------------------------------------- R25: the key's refusals

class R25Refusals(LimitsCase):
    def cases(self):
        many = {"p%d" % i: {"warn": 1, "bad": 2} for i in range(10000)}
        one_over = {name: {"warn": 1, "bad": 2} for name in ORDER + ["extra"]}
        whole_fps = "Frame rate: whole numbers from 1 to 1000"
        pair_fps = "Frame rate: give warn and bad, and nothing else"
        out = [(v, SHAPE) for v in ("Recommended", "RECOMMENDED", " recommended", "recommended ", "default",
                                    "", 5, True, None, [], ["fps"], {}, many, one_over)]
        out += [({k: {"warn": 45, "bad": 30}}, NAMES) for k in ("FPS", "fps ", "gpu", "nonsense")]
        out += [({"fps": v}, pair_fps) for v in (45, "45/30", [45, 30], None, {"warn": 45},
                                               {"warn": 45, "bad": 30, "x": 1}, {"Warn": 45, "bad": 30}, {})]
        out += [({"fps": {"warn": w, "bad": 30}}, whole_fps)
                for w in (True, False, "45", 45.5, 45.0, 1e3, 1001, 0, -5, 10 ** 100, None, {"a": 1}, [45],
                          float("inf"))]
        out += [({"fps": {"warn": 30, "bad": 45}}, "Frame rate: amber must be above red"),
                ({"fps": {"warn": 45, "bad": 45}}, "Frame rate: amber must be above red"),
                ({"vram_pct": {"warn": 97, "bad": 90}}, "GPU memory: amber must be below red"),
                ({"vram_pct": {"warn": 90, "bad": 101}}, "GPU memory: whole numbers from 1 to 100"),
                ({"gpu_temp": {"warn": 93, "bad": 83}}, "GPU temperature: amber must be below red"),
                ({"gpu_temp": {"warn": 20, "bad": 93}}, "GPU temperature: whole numbers from 30 to 120"),
                ({"gpu_power_pct": {"warn": 95, "bad": 111}}, "GPU power: whole numbers from 10 to 110"),
                ({"cpu_load": {"warn": 95, "bad": 95}}, "CPU load: amber must be below red"),
                ({"mem_pct": {"warn": 0, "bad": 95}}, "Memory: whole numbers from 1 to 100"),
                ({"cpu_load": {"warn": 70, "bad": 90}, "mem_pct": {"warn": 96, "bad": 95}},
                 "Memory: amber must be below red")]                # one good pair beside a bad one: nothing
        return out

    def test_r25_each_refusal_is_a_400_naming_the_pair_and_the_file_is_unchanged(self):
        svc = self.svc_on({"limits": {"cpu_load": {"warn": 70, "bad": 90}}, "_why": "invented"})
        before = self.raw()
        in_force = svc._settings_in_force()
        for value, words in self.cases():
            shown = repr(value)[:80]
            status, answer = self.limits_post(svc, value)
            self.assertEqual((status, answer.get("error")), (400, words), shown)
            self.assertEqual(self.raw(), before, "byte for byte: %s" % shown)
        self.assertEqual(svc._settings_in_force(), in_force, "nothing applied")

    def test_r25_judged_before_the_lock(self):
        for value, words in self.cases():
            with self.assertRaises(service.BadRequest) as cm:
                service.setting_value("stats.limits", value, ROWS)
            self.assertEqual(str(cm.exception), words, repr(value)[:80])
        self.assertEqual(service.setting_value("stats.limits", "recommended"), "recommended")
        got = service.setting_value("stats.limits", {"mem_pct": {"bad": 99, "warn": 90}, "fps": {"warn": 50, "bad": 35}})
        self.assertEqual(got, {"fps": {"warn": 50, "bad": 35}, "mem_pct": {"warn": 90, "bad": 99}}, "the rows' order")
        self.assertEqual(list(got), ["fps", "mem_pct"])

    def test_r25_the_whole_range_ends_are_taken(self):
        for name, label, unit, lo, hi in config.STATS_LIMIT_ROWS:
            pair = {"warn": hi, "bad": lo} if name in config.STATS_LOW_IS_BAD else {"warn": lo, "bad": hi}
            self.assertEqual(service.setting_value("stats.limits", {name: pair}), {name: pair}, name)
            self.assertIsNone(config.stats_pair_fault(name, pair["warn"], pair["bad"]))

    def test_r25_409_in_a_replay_and_nothing_written(self):
        self.put({"stats": {"enabled": True}})
        svc = self.svc(mode="replay")
        before = self.raw()
        for value in ("recommended", {"fps": {"warn": 50, "bad": 35}}):
            status, answer = self.limits_post(svc, value)
            self.assertEqual((status, answer["error"]), (409, "a replay samples no stats"))
        self.assertEqual(self.raw(), before)
        status, answer = self.limits_post(svc, {"fps": 1})
        self.assertEqual(status, 400, "the value is judged before the replay's 409, as every setting's")


# ---------------------------------------------------------------------------- R26: the file

class R26TheFile(LimitsCase):
    def start(self):
        self.put({"theme": {"appearance": "dark", "_c": "invented"}, "_top": "a comment",
                  "stats": {"_note": "kept", "enabled": True}, "window": {"with_game": "off"}})
        return self.svc(stats_block=config.stats_setting("object", json.loads(self.raw())))

    def held(self):
        return json.loads(self.raw().decode("utf-8"))

    def without_limits(self, obj):
        obj = json.loads(json.dumps(obj))
        obj.get("stats", {}).pop("limits", None)
        return obj

    def test_r26_one_pair_then_a_second_merged_then_one_back_to_recommended_then_the_reset(self):
        svc = self.start()
        first = self.held()
        status, answer = self.limits_post(svc, {"fps": {"warn": 50, "bad": 35}})
        self.assertEqual((status, answer["changed"], answer["applied"]), (200, True, True), answer)
        self.assertEqual(answer["value"], {"fps": {"warn": 50, "bad": 35}})
        self.assertEqual(self.held()["stats"]["limits"], {"fps": {"warn": 50, "bad": 35}})
        self.assertEqual(answer["settings"]["stats.limits"]["fps"], {"warn": 50, "bad": 35})
        self.assertEqual(list(answer["settings"]["stats.limits"]), ORDER, "the nine in force")
        self.assertEqual(self.without_limits(self.held()), first, "no other key touched")
        self.assertEqual(list(self.held()), list(first), "in the same order")
        self.assertEqual(list(self.held()["stats"]), ["_note", "enabled", "limits"], "the new key goes last")

        status, answer = self.limits_post(svc, {"cpu_load": {"warn": 70, "bad": 90}})
        self.assertEqual((status, answer["changed"]), (200, True))
        self.assertEqual(self.held()["stats"]["limits"],
                         {"fps": {"warn": 50, "bad": 35}, "cpu_load": {"warn": 70, "bad": 90}})
        self.assertEqual(list(self.held()["stats"]["limits"]), ["fps", "cpu_load"], "merged, the new pair last")

        status, answer = self.limits_post(svc, {"fps": {"warn": 45, "bad": 30}})
        self.assertEqual((status, answer["changed"], answer["applied"]), (200, True, True))
        self.assertEqual(self.held()["stats"]["limits"], {"cpu_load": {"warn": 70, "bad": 90}},
                         "a pair equal to its recommended value is taken out")
        self.assertIs(self.block(svc)["custom"], True)

        status, answer = self.limits_post(svc, "recommended")
        self.assertEqual((status, answer["changed"], answer["applied"], answer["value"]),
                         (200, True, True, "recommended"))
        self.assertNotIn("limits", self.held()["stats"], "the key taken out whole")
        self.assertEqual(self.held(), first, "stats.enabled and every other key as they were")
        self.assertIs(self.block(svc)["custom"], False)
        self.assertIs(self.block(svc)["on"], True)

    def test_r26_nothing_written_when_the_file_holds_it_already(self):
        svc = self.start()
        before = self.raw()
        for value in ("recommended", {"fps": {"warn": 45, "bad": 30}}):
            status, answer = self.limits_post(svc, value)
            self.assertEqual((status, answer["changed"]), (200, False), value)
            self.assertEqual(self.raw(), before)
        self.limits_post(svc, {"mem_pct": {"warn": 80, "bad": 90}})
        before = self.raw()
        status, answer = self.limits_post(svc, {"mem_pct": {"warn": 80, "bad": 90}})
        self.assertEqual((status, answer["changed"]), (200, False))
        self.assertEqual(self.raw(), before)

    def test_r26_last_pair_back_to_recommended_takes_the_key_out(self):
        svc = self.start()
        self.limits_post(svc, {"vram_pct": {"warn": 80, "bad": 95}})
        status, _ = self.limits_post(svc, {"vram_pct": {"warn": 90, "bad": 97}})
        self.assertEqual(status, 200)
        self.assertNotIn("limits", self.held()["stats"])

    def test_r26_a_hand_edit_s_entries_the_pop_up_does_not_write_are_kept(self):
        self.put({"stats": {"enabled": True, "limits": {"_why": "invented", "mem_pct": {"warn": "x"},
                                                         "cpu_load": {"warn": 85, "bad": 95}}}})
        svc = self.svc()
        status, _ = self.limits_post(svc, {"fps": {"warn": 50, "bad": 35}})
        self.assertEqual(status, 200)
        self.assertEqual(self.held()["stats"]["limits"],
                         {"_why": "invented", "mem_pct": {"warn": "x"}, "fps": {"warn": 50, "bad": 35}},
                         "the comment and the unusable pair stay; a usable pair equal to its recommended one goes")

    def test_r26_the_settings_write_path_s_refusals(self):
        self.put({"stats": {"enabled": True, "limits": "loud"}})
        svc = self.svc()
        before = self.raw()
        status, answer = self.limits_post(svc, {"fps": {"warn": 50, "bad": 35}})
        self.assertEqual(status, 409)
        self.assertIn('"stats.limits" is there and is not an object', answer["error"])
        self.assertEqual(self.raw(), before)
        status, answer = self.limits_post(svc, "recommended")
        self.assertEqual((status, answer["changed"]), (200, True), "the reset takes it out whatever it holds")
        self.assertEqual(self.held(), {"stats": {"enabled": True}})

        self.path().write_text('{"stats": {"enabled": true}, "stats": {"enabled": true}}', encoding="utf-8")
        before = self.raw()
        status, answer = self.limits_post(svc, {"fps": {"warn": 50, "bad": 35}})
        self.assertEqual(status, 409)
        self.assertIn("twice", answer["error"])
        self.assertEqual(self.raw(), before)
        self.path().write_text('{"stats": 5}', encoding="utf-8")
        before = self.raw()
        status, answer = self.limits_post(svc, "recommended")
        self.assertEqual(status, 409)
        self.assertEqual(self.raw(), before)

    def test_r26_no_file_one_is_made_holding_only_the_group(self):
        svc = self.svc()
        self.assertIsNone(self.raw())
        status, answer = self.limits_post(svc, "recommended")
        self.assertEqual((status, answer["changed"]), (200, False))
        self.assertIsNone(self.raw(), "a reset makes no file")
        status, answer = self.limits_post(svc, {"fps": {"warn": 50, "bad": 35}})
        self.assertEqual((status, answer["changed"]), (200, True))
        self.assertEqual(self.held(), {"stats": {"limits": {"fps": {"warn": 50, "bad": 35}}}})


# ---------------------------------------------------------------------------- R27: in force at once

class R27InForceAtOnce(LimitsCase):
    def started(self):
        self.sources["cpu"].values = {"load": 86}
        svc = self.svc_on()
        self.pages(svc, 1)
        self.assertTrue(until(lambda: svc._st_started, svc=svc))
        ev = self.events_after(svc, None)
        self.assertIsNotNone(ev, "a first event")
        seq, ev = self.side(svc)
        ev = self.events_after(svc, seq)
        self.assertEqual(ev["cpu"]["load"]["level"], "warn", "86 at or over the recommended 85")
        return svc

    def test_r27_the_next_event_after_a_write_uses_the_new_numbers_with_the_memory_dropped(self):
        svc = self.started()
        status, _ = self.limits_post(svc, {"cpu_load": {"warn": 87, "bad": 95}})
        self.assertEqual(status, 200)
        self.assertEqual(svc._st_limits_now()["cpu_load"], {"warn": 87, "bad": 95}, "the sampler's limits")
        seq, _ = self.side(svc)
        ev = self.events_after(svc, seq)
        self.assertEqual(ev["cpu"]["load"]["level"], "ok",
                         "86 under the new 87: not held by the old level's margin")

    def test_r27_a_hand_edit_is_followed_the_same_way(self):
        svc = self.started()
        time.sleep(0.05)
        self.put({"stats": {"enabled": True, "limits": {"cpu_load": {"warn": 87, "bad": 95}}}})
        self.look(svc)
        self.assertEqual(svc._st_limits_now()["cpu_load"], {"warn": 87, "bad": 95})
        seq, _ = self.side(svc)
        ev = self.events_after(svc, seq)
        self.assertEqual(ev["cpu"]["load"]["level"], "ok")
        self.assertEqual(self.rows(svc)["cpu_load"]["warn"], 87, "and the message's block")


# ---------------------------------------------------------------------------- R28: the card's threshold

class R28TheCard(LimitsCase):
    def test_r28_gpu_temp_s_rec_follows_the_card_once_read_and_the_message_is_sent_again(self):
        self.sources["gpu"] = Card({"name": "Invented GPU", "temp_max": 90.0, "power_limit_w": 320.0})
        svc = self.svc_on()
        self.assertEqual(self.rows(svc)["gpu_temp"]["rec"], {"warn": 83, "bad": 93}, "before the card is read")
        self.pages(svc, 1)
        self.assertTrue(until(lambda: self.rows(svc)["gpu_temp"]["rec"] == {"warn": 80, "bad": 90}, svc=svc),
                        "the card's threshold, 10 under it and it")
        row = self.rows(svc)["gpu_temp"]
        self.assertEqual((row["warn"], row["bad"]), (80, 90), "in force with no pair in the file")
        self.assertIs(self.block(svc)["custom"], False)
        svc._dirty = False
        svc._st_turn()
        self.assertFalse(svc._dirty, "no new message while it stays")
        svc._st_gpu.static = {"name": "Invented GPU", "temp_max": 95.0}
        svc._st_turn()
        self.assertTrue(svc._dirty, "the message again when it moves")
        svc.tick()
        self.assertEqual(self.rows(svc)["gpu_temp"]["rec"], {"warn": 85, "bad": 95})

    def test_r28_83_and_93_without_a_threshold_and_a_write_equal_to_the_card_s_pair_is_taken_out(self):
        self.sources["gpu"] = Card({"name": "Invented GPU", "temp_max": None, "power_limit_w": 320.0})
        svc = self.svc_on()
        self.pages(svc, 1)
        self.assertTrue(until(lambda: svc._st_gpu is not None and svc._st_sampler.status()["samples"] > 0, svc=svc))
        self.assertEqual(self.rows(svc)["gpu_temp"]["rec"], {"warn": 83, "bad": 93})
        svc._st_gpu.static = {"name": "Invented GPU", "temp_max": 88.0}
        svc.tick()
        self.assertEqual(self.rows(svc)["gpu_temp"]["rec"], {"warn": 78, "bad": 88})
        status, _ = self.limits_post(svc, {"gpu_temp": {"warn": 80, "bad": 90}})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(self.raw())["stats"]["limits"], {"gpu_temp": {"warn": 80, "bad": 90}})
        self.assertIs(self.block(svc)["custom"], True)
        status, answer = self.limits_post(svc, {"gpu_temp": {"warn": 78, "bad": 88}})
        self.assertEqual((status, answer["applied"]), (200, True))
        self.assertNotIn("limits", json.loads(self.raw())["stats"], "equal to the card's pair: taken out")
        self.assertIs(self.block(svc)["custom"], False)


if __name__ == "__main__":
    unittest.main()
