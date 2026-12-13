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
        self.assertFalse(got.effect("buffet").on)
        self.assertTrue(all(got.effect(n).on for n in tl.effects.EFFECTS if n != "buffet"))

    def test_R31_out_of_range_is_clamped_other_types_are_the_default(self):
        self.write({"schema": 1, "enabled": 1, "master": 250, "stream_port": 70000,
                    "effects": {"boost": {"on": "yes", "strength": -5},
                                "gear": {"on": False, "strength": 1e9},
                                "vtol": {"strength": "high"}, "touchdown": {"strength": True},
                                "countermeasure": {"strength": float("nan")}}})
        got, status = S.load(self.path)
        self.assertEqual(status, "ok")
        self.assertTrue(got.enabled)                    # 1 is not a bool: the default
        self.assertEqual(got.master, 100.0)             # clamped
        self.assertIsNone(got.stream_port)
        self.assertEqual(got.effect("boost"), S.EffectSetting(True, 0.0))
        self.assertEqual(got.effect("gear"), S.EffectSetting(False, 100.0))
        self.assertEqual(got.effect("vtol").strength, 100.0)
        self.assertEqual(got.effect("touchdown").strength, 100.0)
        self.assertEqual(got.effect("countermeasure").strength, 100.0)

    def test_R31_unknown_keys_are_ignored_and_counted(self):
        self.write({"enabled": False, "volume": 3, "effects": {"rumble": {}, "boost": {"x": 1}}})
        got, status = S.load(self.path)
        self.assertEqual((status, got.enabled, got.unknown), ("ok", False, 3))

    def test_R31_invalid_files_keep_the_last_good(self):
        good = S.from_obj({"master": 40})
        for content in ("{not json", "[1, 2]", "null", '"text"', '{"schema": 2}',
                        '{"schema": true}', "[" * 100000, "﻿{}"):
            self.write(content)
            self.assertEqual(S.load(self.path, previous=good), (good, "invalid"), content[:20])
            self.assertEqual(S.load(self.path), (S.DEFAULTS, "invalid"), content[:20])

    def test_R31_a_folder_or_a_big_file_is_invalid(self):
        self.path.mkdir()
        self.assertEqual(S.load(self.path)[1], "invalid")
        self.path.rmdir()
        self.write("{" + " " * (S.MAX_BYTES + 10) + "}")
        self.assertEqual(S.load(self.path)[1], "invalid")

    def test_R31_a_link_is_invalid(self):
        target = self.dir / "elsewhere.json"
        target.write_text("{}", encoding="utf-8")
        try:
            os.symlink(target, self.path)
        except (OSError, NotImplementedError):
            self.skipTest("this account cannot make a symbolic link")
        self.assertEqual(S.load(self.path)[1], "invalid")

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


if __name__ == "__main__":
    unittest.main()
