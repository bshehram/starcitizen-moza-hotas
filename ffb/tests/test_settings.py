"""settings.py (plan section 5.6, R31)."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import scffb_testlib as tl
import fixtures as fx
from scffb import settings as S

# Plan section 13.4's fourteen, section 13.10.4's six (mining and salvage) and the radar ping, each
# in its table's order (R69; the ping is the user's yes of Dec 13, about 6:52 PM).
FOURTEEN = ("thrust", "boost", "gunfire", "hit", "countermeasure", "missile_launch",
            "missile_warning", "gear", "vtol", "touchdown", "buffet", "quantum", "stiffness",
            "engines")
TOOLS = ("laser", "module", "tool_mode", "jettison", "beam", "tractor")
PING = "ping"
# Plan section 13.16.4's wider set in its table's order, without its `ping` (the one above).
WIDER = ("tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode", "power",
         "air_edge", "liftoff", "boost_ready", "switch", "fuel")


class Settings(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="scffb-settings-"))
        self.path = self.dir / "settings.json"

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, obj):
        self.path.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")

    def test_R31_missing_file_is_the_defaults(self):
        got, status = S.load(self.path)
        self.assertEqual((got, status), (S.DEFAULTS, "default"))
        self.assertTrue(got.enabled)
        self.assertEqual(got.master, 100)
        # Every effect on at 100, `buffet` included since plan section 13.6 (it was off, R26), but
        # `tractor`, off at 100 since section 13.10 (N5).
        self.assertEqual(tuple(n for n, _ in got.effects), S.NAMES)
        self.assertTrue(all(got.effect(n) == S.EffectSetting(n != "tractor", 100.0)
                            for n in S.NAMES))

    def test_R31_out_of_range_is_clamped_other_types_are_the_default(self):
        self.write({"schema": 1, "enabled": 1, "master": 250, "stream_port": 70000,
                    "effects": {"boost": {"on": "yes", "strength": -5},
                                "gear": {"on": False, "strength": 1e9},
                                "vtol": {"strength": "high"}, "touchdown": {"strength": True},
                                "countermeasure": {"strength": float("nan")}}})
        got, status = S.load(self.path)
        self.assertEqual(status, "ok")
        self.assertFalse(got.enabled)                   # 1 is not a bool: off (G7)
        self.assertEqual(got.master, 100.0)             # clamped
        self.assertIsNone(got.stream_port)
        self.assertEqual(got.effect("boost"), S.EffectSetting(False, 0.0))   # "yes": off
        self.assertEqual(got.effect("gear"), S.EffectSetting(False, 100.0))
        self.assertEqual(got.effect("vtol").strength, 100.0)
        self.assertEqual(got.effect("touchdown").strength, 100.0)
        self.assertEqual(got.effect("countermeasure").strength, 100.0)

    def test_R31_unknown_keys_are_ignored_and_counted(self):
        self.write({"enabled": False, "volume": 3, "effects": {"rumble": {}, "boost": {"x": 1}}})
        got, status = S.load(self.path)
        self.assertEqual((status, got.enabled, got.unknown), ("ok", False, 3))

    def assert_off_keeping(self, good, label):
        """An invalid file: `good` with `enabled` false, every other value kept (G7)."""
        got, status = S.load(self.path, previous=good)
        self.assertEqual(status, "invalid", label)
        self.assertIs(got.enabled, False, label)
        self.assertEqual(got.master, 40.0, label)
        self.assertEqual(got._replace(enabled=True), good, label)
        self.assertEqual(S.load(self.path), (S.DEFAULTS._replace(enabled=False), "invalid"),
                         label)

    def test_R8_R31_G7_invalid_files_read_as_off_keeping_the_rest(self):
        good = S.from_obj({"master": 40, "effects": {"gear": {"strength": 30}}})
        self.assertIs(good.enabled, True)
        for content in ("{not json", "[1, 2]", "null", '"text"', '{"schema": 2}',
                        '{"schema": true}', "[" * 100000, "﻿{}"):
            self.write(content)
            self.assert_off_keeping(good, content[:20])

    def test_R8_R31_G7_a_folder_or_a_big_file_is_invalid(self):
        good = S.from_obj({"master": 40, "effects": {"gear": {"strength": 30}}})
        self.path.mkdir()
        self.assert_off_keeping(good, "folder")
        self.path.rmdir()
        self.write("{" + " " * (S.MAX_BYTES + 10) + "}")
        self.assert_off_keeping(good, "over 64 KB")

    def test_R8_R31_G7_a_link_is_invalid(self):
        target = self.dir / "elsewhere.json"
        target.write_text("{}", encoding="utf-8")
        try:
            os.symlink(target, self.path)
        except (OSError, NotImplementedError):
            self.skipTest("this account cannot make a symbolic link")
        self.assert_off_keeping(S.from_obj({"master": 40, "effects": {"gear": {"strength": 30}}}),
                                "link")

    def test_R8_R31_G7_the_switch_by_value(self):
        got, status = S.load(self.path)
        self.assertEqual((got.enabled, status), (True, "default"))        # no file: on
        for obj, want in (({}, True), ({"schema": 1}, True), ({"enabled": True}, True),
                          ({"enabled": False}, False), ({"enabled": 1}, False),
                          ({"enabled": "true"}, False), ({"enabled": None}, False),
                          ({"enabled": 0}, False), ({"enabled": []}, False)):
            self.write(obj)
            got, status = S.load(self.path)
            self.assertEqual((got.enabled, status), (want, "ok"), obj)
        for on, want in ((True, True), (False, False), (1, False), ("true", False),
                         (None, False)):
            self.write({"effects": {"gear": {"on": on}}})
            self.assertIs(S.load(self.path)[0].effect("gear").on, want, on)
        self.write({"effects": {"gear": {"strength": 50}, "buffet": {}}})
        got = S.load(self.path)[0]
        self.assertEqual((got.effect("gear").on, got.effect("buffet").on), (True, True))
        self.write({"effects": {"buffet": {"on": False}}})
        self.assertIs(S.load(self.path)[0].effect("buffet").on, False)

    def test_R8_G7_through_the_governor_an_invalid_file_stops_play(self):
        from scffb import base as B, governor as G
        from scffb.model import Inputs
        clock = tl.Clock(0.0)
        fake = B.FakeBase(clock)
        fake.open()
        boost = tl.command("boost", 1, "y", 12.0, continuous=True)
        gov = G.Governor(fake, clock, wanted=tl.stub(lambda _i: [boost]))
        seated = dict(locomotion="SEATED", crew_role="PILOT", in_vehicle=True,
                      vehicle_type="SPACESHIP")
        cfg, _ = S.load(self.path)                      # no file: the defaults, on
        states = []
        for n in range(1, 9):
            if n == 4:
                self.write("{broken")
                cfg, status = S.load(self.path, previous=cfg)
                self.assertEqual(status, "invalid")
            if n == 7:                                  # the file gone: the defaults, on
                self.path.unlink()
                cfg, status = S.load(self.path, previous=cfg)
                self.assertEqual(status, "default")
            states.append(gov.tick(Inputs(seq=n, t=clock(), **seated), 0.05, tl.ON, cfg))
            if n == 6:
                self.assertEqual(fake.live(), {})
            clock.step(0.05)
        self.assertEqual([r.state for r in states[:3]], ["active"] * 3)
        self.assertTrue(states[0].sent)
        for r in states[3:6]:
            self.assertEqual((r.state, r.why, r.sent), ("off", "settings", ()))
        self.assertEqual([r.stop_all for r in states[3:6]], [True, False, False])
        self.assertEqual(len(fake.made("stop_all")), 1)
        self.assertEqual([r.state for r in states[6:]], ["active"] * 2)
        self.assertTrue(states[6].sent)

    def test_R60_the_fourteen_effects_and_the_seven_new_keys(self):
        new = ("thrust", "gunfire", "hit", "missile_launch", "missile_warning", "quantum",
               "engines")
        self.assertEqual(S.NAMES[:14], FOURTEEN)                 # section 13.4's, first, in order
        self.assertTrue(set(new) <= set(S.NAMES))
        # effects.py names the same effects: every one of its names is a settings key
        self.assertEqual(set(tl.effects.EFFECTS) - set(S.NAMES), set())
        self.assertNotIn("buffet", S.DEFAULT_OFF)
        # a file of the seven of before reads as it did, the new keys at their defaults
        self.write({"schema": 1, "effects": {"boost": {"on": False, "strength": 40},
                                             "gear": {"on": True, "strength": 60}}})
        got, word = S.load(self.path)
        self.assertEqual((word, got.unknown), ("ok", 0))
        self.assertEqual(got.effect("boost"), S.EffectSetting(False, 40.0))
        for name in new:
            self.assertEqual(got.effect(name), S.EffectSetting(True, 100.0), name)
        # each new key is read, clamped and saved like the old ones
        self.write({"effects": {"thrust": {"on": False, "strength": 250}, "hit": {"on": 1},
                                "engines": {"strength": -3}, "wind": {}}})
        got = S.load(self.path)[0]
        self.assertEqual((got.effect("thrust"), got.effect("hit").on, got.effect("engines")),
                         (S.EffectSetting(False, 100.0), False, S.EffectSetting(True, 0.0)))
        self.assertEqual(got.unknown, 1)
        self.assertEqual(sorted(S.to_obj(got)["effects"]), sorted(S.NAMES))
        self.assertEqual(S.to_obj(S.DEFAULTS)["schema"], 1)

    def test_R69_the_six_and_the_ping_with_their_defaults(self):
        self.assertEqual(S.NAMES[:21], FOURTEEN + TOOLS + (PING,))
        self.assertEqual(S.DEFAULT_OFF, ("tractor",))
        self.assertEqual(S.SCHEMA, 1)
        for name in TOOLS + (PING,):
            want = S.EffectSetting(name != "tractor", 100.0)
            self.assertEqual(S.DEFAULTS.effect(name), want, name)
        obj = S.to_obj(S.DEFAULTS)
        self.assertEqual(obj["schema"], 1)
        self.assertEqual(obj["effects"]["tractor"], {"on": False, "strength": 100})
        self.assertEqual(obj["effects"]["laser"], {"on": True, "strength": 100})
        self.assertEqual(list(obj["effects"]), list(S.NAMES))          # the file's order
        # the written defaults read back as they were, `tractor` still off
        S.save(self.path, S.DEFAULTS)
        self.assertEqual(S.load(self.path), (S.DEFAULTS, "ok"))

    def test_R69_effects_py_names_the_same_effects_in_the_same_order(self):
        if not set(WIDER) <= set(tl.effects.EFFECTS):
            self.skipTest("effects.EFFECTS gains section 13.16's effects with stage E7b")
        self.assertEqual(tuple(tl.effects.EFFECTS), S.NAMES)

    # --- plan section 13.16.6: the thirteen of the wider set (RW8) ------------------------------

    def test_RW8_the_thirteen_follow_the_twenty_one_ping_once(self):
        self.assertEqual(S.NAMES, FOURTEEN + TOOLS + (PING,) + WIDER)
        self.assertEqual(len(S.NAMES), 33)
        self.assertEqual(len(set(S.NAMES)), 33)
        self.assertEqual(S.NAMES.count("ping"), 1)
        thirteen = ("tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode",
                    "power", "air_edge", "liftoff", "boost_ready", "ping", "switch", "fuel")
        self.assertTrue(set(thirteen) <= set(S.NAMES))           # 13.16.6's list, every one
        self.assertEqual(S.SCHEMA, 1)
        self.assertEqual(S.DEFAULT_OFF, ("tractor",))

    def test_RW8_the_thirteen_default_on_at_100(self):
        for name in WIDER + (PING,):
            self.assertEqual(S.DEFAULTS.effect(name), S.EffectSetting(True, 100.0), name)
        obj = S.to_obj(S.DEFAULTS)
        self.assertEqual(obj["schema"], 1)
        self.assertEqual(list(obj["effects"]), list(S.NAMES))
        for name in WIDER:
            self.assertEqual(obj["effects"][name], {"on": True, "strength": 100}, name)
        S.save(self.path, S.DEFAULTS)
        self.assertEqual(S.load(self.path), (S.DEFAULTS, "ok"))

    def test_RW8_a_file_without_the_thirteen_reads_with_their_defaults(self):
        # A file written with section 13.10's twenty-one (as E5 wrote it), each changed from its
        # default so a read that dropped them would show; and a file with no `tunnel` at all.
        old = FOURTEEN + TOOLS + (PING,)
        self.write({"schema": 1, "enabled": True, "master": 80,
                    "effects": {n: {"on": False, "strength": 40} for n in old}})
        got, word = S.load(self.path)
        self.assertEqual((word, got.unknown, got.master, got.enabled), ("ok", 0, 80.0, True))
        for name in old:
            self.assertEqual(got.effect(name), S.EffectSetting(False, 40.0), name)
        for name in WIDER:
            self.assertEqual(got.effect(name), S.EffectSetting(True, 100.0), name)
        self.write({"schema": 1, "effects": {"proximity": {"on": False, "strength": 20}}})
        got, word = S.load(self.path)
        self.assertEqual((word, got.enabled), ("ok", True))
        self.assertEqual(got.effect("tunnel"), S.EffectSetting(True, 100.0))
        self.assertEqual(got.effect("proximity"), S.EffectSetting(False, 20.0))

    def test_RW8_each_new_key_is_read_clamped_and_saved_like_the_old_ones(self):
        self.write({"effects": {"tunnel": {"on": True, "strength": 250},
                                "proximity": {"on": 1}, "ground_rush": {"strength": -3},
                                "autopilot": {"on": "true", "strength": "70"},
                                "shields": {"on": False, "strength": 12.5},
                                "fuel": {"strength": 55, "x": 1},
                                "switch": {"on": None}, "tunnels": {}}})
        got, word = S.load(self.path)
        self.assertEqual(word, "ok")
        self.assertEqual(got.effect("tunnel"), S.EffectSetting(True, 100.0))       # clamped
        self.assertEqual(got.effect("proximity"), S.EffectSetting(False, 100.0))   # 1 is not true
        self.assertEqual(got.effect("ground_rush"), S.EffectSetting(True, 0.0))
        self.assertEqual(got.effect("autopilot"), S.EffectSetting(False, 100.0))
        self.assertEqual(got.effect("shields"), S.EffectSetting(False, 12.5))
        self.assertEqual(got.effect("fuel"), S.EffectSetting(True, 55.0))
        self.assertEqual(got.effect("switch"), S.EffectSetting(False, 100.0))      # null is off
        self.assertEqual(got.unknown, 2)                                           # "x", "tunnels"
        S.save(self.path, got)
        again, word = S.load(self.path)
        self.assertEqual((again, word), (got._replace(unknown=0), "ok"))
        saved = json.loads(self.path.read_text(encoding="utf-8"))["effects"]
        self.assertEqual(saved["tunnel"], {"on": True, "strength": 100})
        self.assertEqual(saved["shields"], {"on": False, "strength": 12.5})

    def test_R69_a_file_without_the_new_keys_reads_with_their_defaults(self):
        # A file written with section 13.4's fourteen (as E1 and E2 wrote it), each changed from
        # its default so a read that dropped them would show.
        self.write({"schema": 1, "enabled": True, "master": 80,
                    "effects": {n: {"on": False, "strength": 40} for n in FOURTEEN}})
        got, word = S.load(self.path)
        self.assertEqual((word, got.unknown, got.master), ("ok", 0, 80.0))
        for name in FOURTEEN:
            self.assertEqual(got.effect(name), S.EffectSetting(False, 40.0), name)
        for name in TOOLS + (PING,):
            self.assertEqual(got.effect(name), S.DEFAULTS.effect(name), name)
        self.assertEqual(got.effect("tractor"), S.EffectSetting(False, 100.0))
        self.assertEqual(got.effect("laser"), S.EffectSetting(True, 100.0))
        # a `tractor` entry with no `on` keeps the default: off
        self.write({"effects": {"tractor": {"strength": 50}, "ping": {"strength": 30}}})
        got = S.load(self.path)[0]
        self.assertEqual((got.effect("tractor"), got.effect("ping")),
                         (S.EffectSetting(False, 50.0), S.EffectSetting(True, 30.0)))

    def test_R69_each_new_key_is_read_clamped_and_saved_like_the_old_ones(self):
        self.write({"effects": {"tractor": {"on": True, "strength": 250},
                                "laser": {"on": 1}, "tool_mode": {"strength": -3},
                                "beam": {"on": "true", "strength": "70"},
                                "jettison": {"on": False, "strength": 12.5},
                                "module": {"strength": 55, "x": 1},
                                "ping": {"on": None}, "tractors": {}}})
        got, word = S.load(self.path)
        self.assertEqual(word, "ok")
        self.assertEqual(got.effect("tractor"), S.EffectSetting(True, 100.0))   # on, clamped
        self.assertEqual(got.effect("laser"), S.EffectSetting(False, 100.0))    # 1 is not true
        self.assertEqual(got.effect("tool_mode"), S.EffectSetting(True, 0.0))
        self.assertEqual(got.effect("beam"), S.EffectSetting(False, 100.0))     # other types
        self.assertEqual(got.effect("jettison"), S.EffectSetting(False, 12.5))
        self.assertEqual(got.effect("module"), S.EffectSetting(True, 55.0))
        self.assertEqual(got.effect("ping"), S.EffectSetting(False, 100.0))     # null is off
        self.assertEqual(got.unknown, 2)                                         # "x", "tractors"
        S.save(self.path, got)
        again, word = S.load(self.path)
        self.assertEqual((again, word), (got._replace(unknown=0), "ok"))
        saved = json.loads(self.path.read_text(encoding="utf-8"))["effects"]
        self.assertEqual(saved["tractor"], {"on": True, "strength": 100})
        self.assertEqual(saved["jettison"], {"on": False, "strength": 12.5})

    def test_R31_save_round_trips_through_a_temporary_file(self):
        mine = S.from_obj({"enabled": False, "master": 55.5, "stream_port": 2943,
                           "effects": {"buffet": {"on": True, "strength": 30}}})
        S.save(self.path, mine)
        self.assertEqual(S.load(self.path), (mine, "ok"))
        self.assertEqual([p.name for p in self.dir.iterdir()], ["settings.json"])
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["schema"], 1)

    def test_R31_a_failed_save_leaves_no_temporary_file(self):
        self.path.mkdir()                               # the target is a folder: replace fails
        with self.assertRaises(OSError):
            S.save(self.path, S.DEFAULTS)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["settings.json"])

    def test_R31_a_change_shows_in_the_stamp(self):
        self.assertIsNone(S.stamp(self.path))
        S.save(self.path, S.DEFAULTS)
        first = S.stamp(self.path)
        S.save(self.path, S.from_obj({"master": 7}))
        self.assertNotEqual(S.stamp(self.path), first)
        self.assertEqual(S.load(self.path)[0].master, 7.0)

    def test_R31_no_setting_raises_a_magnitude_past_its_maximum(self):
        self.write({"master": 1000, "effects": {"boost": {"strength": 1000}}})
        got, _ = S.load(self.path)
        r = tl.run(fx.boost(), cfg=got)
        mags = [c.args[3] for c in tl.effect_calls(r.base, "boost", "periodic")]
        self.assertTrue(mags)
        self.assertEqual(max(mags), tl.effects.BOOST_PCT)


class HugeNumbers(unittest.TestCase):
    """The lead, Dec 13 ~7:31 PM (T725's note): a master or strength too large for a float takes
    the default instead of raising OverflowError."""

    def test_a_400_digit_master_does_not_raise(self):
        self.assertEqual(S._pct(10 ** 400, "default"), "default")
        self.assertEqual(S._pct(-(10 ** 400), "default"), "default")
        self.assertEqual(S._pct(150, "default"), 100.0)


class StreamSource(unittest.TestCase):
    """`stream_source` (plan T1009 stage S4b): one of three words, refused as a wrong `stream_port`
    is, and written only when it is not `own`."""

    MAIN_KEYS = ["schema", "enabled", "master", "stream_port", "effects"]

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="scffb-settings-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = self.dir / "settings.json"

    def write(self, obj):
        self.path.write_text(json.dumps(obj), encoding="utf-8")

    def test_the_three_words_and_the_default(self):
        self.assertEqual(S.STREAM_SOURCES, ("own", "both", "sdk"))
        self.assertEqual(S.DEFAULTS.stream_source, "own")
        self.assertIn("stream_source", S.TOP_KEYS)
        self.write({})
        self.assertEqual(S.load(self.path)[0].stream_source, "own")
        for word in S.STREAM_SOURCES:
            with self.subTest(word=word):
                self.write({"stream_source": word})
                got, status = S.load(self.path)
                self.assertEqual((got.stream_source, status, got.unknown, got.enabled), (word, "ok", 0, True))

    def test_a_wrong_value_is_the_default_as_a_wrong_stream_port_is(self):
        for value in ("SDK", "Both", " sdk", "", "none", 1, 0, True, None, ["sdk"], {"sdk": 1}, 2.5):
            with self.subTest(value=value):
                self.write({"stream_source": value, "stream_port": "x", "master": 40})
                got, status = S.load(self.path)
                self.assertEqual((got.stream_source, got.stream_port, status), ("own", None, "ok"))
                self.assertEqual((got.master, got.enabled, got.unknown), (40.0, True, 0))

    def test_own_is_not_written_and_both_and_sdk_are(self):
        self.assertEqual(list(S.to_obj(S.DEFAULTS)), self.MAIN_KEYS)     # the file of before, key for key
        S.save(self.path, S.DEFAULTS)
        self.assertNotIn("stream_source", self.path.read_text(encoding="utf-8"))
        for word in ("both", "sdk"):
            with self.subTest(word=word):
                cfg = S.DEFAULTS._replace(stream_source=word)
                self.assertEqual(S.to_obj(cfg)["stream_source"], word)
                S.save(self.path, cfg)
                self.assertEqual(S.load(self.path), (cfg, "ok"))

    def test_a_settings_made_with_the_five_fields_of_before_is_own(self):
        five = S.Settings(True, 100.0, None, S.DEFAULTS.effects, 0)
        self.assertEqual(five.stream_source, "own")
        self.assertEqual(five, S.DEFAULTS)

    def test_scffb_set_keeps_the_word_and_writes_none_for_own(self):
        """The dashboard's settings page writes through `scffb.py set` (dashboard/scdash/ffb.py,
        `Writer.set`): its rewrite keeps `both` and `sdk`, and adds nothing to a default file."""
        import argparse
        import contextlib
        import io
        from scffb import service
        for word in ("both", "sdk", None):
            with self.subTest(word=word):
                self.write({"stream_source": word} if word else {"master": 90})
                with contextlib.redirect_stdout(io.StringIO()):
                    code = service.cmd_set(argparse.Namespace(data=str(self.dir), key="master",
                                                              value="50"))
                self.assertEqual(code, service.EXIT_OK)
                obj = json.loads(self.path.read_text(encoding="utf-8"))
                self.assertEqual(obj["master"], 50)
                if word:
                    self.assertEqual(obj["stream_source"], word)
                else:
                    self.assertEqual(list(obj), self.MAIN_KEYS)


if __name__ == "__main__":
    unittest.main()
