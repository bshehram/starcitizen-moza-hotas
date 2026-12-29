#!/usr/bin/env python3
"""Video 5's drawings against the force feedback program: `python videos/ffb/test_ffb.py`. Nothing is filmed, and no base is touched."""
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "kit"), str(HERE)]
import drawn  # noqa: E402
import stick  # noqa: E402
import story  # noqa: E402
from scffb import effects, limits  # noqa: E402

README = (HERE.parents[1] / "ffb" / "README.md").read_text(encoding="utf-8")


class Shapes(unittest.TestCase):
    def test_the_gear_thunks_twice(self):
        force = stick.Force(1.0, lambda t: {"gear": "DEPLOYED" if t < 0.1 else "RETRACTING" if t < 0.6 else "RETRACTED"})
        self.assertEqual([slot for _, slot in force.starts], [effects.SLOT["gear"]] * 2)
        self.assertEqual(max(force.force["y"]), limits.SIZE_PCT)

    def test_nothing_drawn_is_over_the_ceiling(self):
        force = stick.Force(1.2, lambda t: {"boost_engaged": t > 0.1, "warn_hit": "MAJOR_ON" if t > 0.3 else "NOMINAL", "g_force": 1 + 6 * t}, presses=[(1, 0.2, 1.0)])
        for axis in "xy":
            self.assertGreater(max(force.force[axis]), 0)
            self.assertLessEqual(max(map(abs, force.force[axis])), limits.HARD_CAP_PCT + 1e-6)

    def test_a_stopped_program_is_quiet_within_half_a_second(self):
        force = stick.Force(1.4, lambda t: {"boost_engaged": t >= 0.02}, ends=0.5)
        last = max(n for n, value in enumerate(force.force["y"]) if value) * stick.FINE
        self.assertGreater(last, 0.5)
        self.assertLessEqual(last, 0.5 + limits.MAX_LIFE_MS / 1000)

    def test_the_program_that_reaches_a_base_is_not_loaded(self):
        stick.Force(0.5)
        self.assertNotIn("scffb.moza", sys.modules)


class Words(unittest.TestCase):
    def test_the_nine_that_follow_a_button_are_the_readmes(self):
        marked = re.findall(r"^\| `(\w+)` \|.*\| Button \|$", README, re.M)
        self.assertEqual(sorted(drawn.BUTTONS), sorted(marked))
        self.assertEqual(len(marked), 9)
        self.assertEqual(len(effects.EFFECTS), 33)

    def test_the_storyboard_reads_and_each_drawing_is_there(self):
        steps = story.load("ffb")["steps"]
        self.assertTrue(all(hasattr(drawn, "draw_" + s["draw"].replace("-", "_")) for s in steps if "draw" in s))


if __name__ == "__main__":
    unittest.main()
