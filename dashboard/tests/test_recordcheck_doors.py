"""Stage EM of plan T1049 (its section 8): the binding check of MTQ toggle A, in 5.0's own words.

`recordcheck.BINDINGS` has had the two rules since 4.10, whose stream never sent a door state; 5.0 sends
both in every frame with a ship [seen 2026-12-19]. The verdict rests on the doors alone: the lock state
stands still whatever the locks do [seen the same day, a throw each way in the M80]. Every recording here
is invented: js2 button 25 (toggle A up: unlock and open) or 26 (down: close and lock) pressed, and what
the two readings do after it."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import scdash_testlib  # noqa: E402,F401  (the tests' fence)
from scdash import recordcheck, recorder  # noqa: E402
from test_recordread import PRESS, Build, Case  # noqa: E402

UP, DOWN = 25, 26
SHUT = {"doors_open": "CLOSED", "doors_locked": "LOCKED"}
OPENED = {"doors_open": "OPENED", "doors_locked": "UNLOCKED"}


def rule(button):
    return next(r for r in recordcheck.BINDINGS if r["control"] == "js2_button%d" % button)


class ToggleA(Case):
    def judged(self, before, button, moves, at=PRESS):
        """The context of a recording that starts with the doors `before` and, when `button` is given, a
        press of it at `at`; `moves`: (ms after `at`, readings) lines."""
        b = Build(tel=before)
        if button:
            b.press("MTQ", button, at)
        for ms, readings in moves:
            b.tel(at + ms, **readings)
        return self.ctx(b)

    def verdict(self, before, button, moves):
        ctx = self.judged(before, button, moves)
        press = next(p for p in ctx.rec.presses if p["b"] == button)
        return recordcheck.evaluate(ctx, rule(button), press)

    def test_the_rules_words_are_ones_the_recorder_keeps(self):
        for button in (UP, DOWN):
            for name, before, after in rule(button)["alts"]:
                self.assertLessEqual(set(before) | set(after), set(recorder.TEL_ENUMS[name]), name)

    def test_up_unlocks_then_opens_agreed(self):
        got = self.verdict(SHUT, UP, [(800, {"doors_locked": "UNLOCKED"}), (1500, {"doors_open": "OPENED"})])
        self.assertEqual((got["verdict"], got["why"]), ("agreed", None))
        self.assertIn("js2_button25: doors_open from CLOSED to OPENED", got["evidence"][0])

    def test_up_with_the_doors_unlocked_already_opens_agreed(self):
        got = self.verdict({"doors_open": "CLOSED", "doors_locked": "UNLOCKED"}, UP, [(1500, {"doors_open": "OPENED"})])
        self.assertEqual((got["verdict"], got["why"]), ("agreed", None))

    def test_down_closes_then_locks_agreed(self):
        got = self.verdict(OPENED, DOWN, [(900, {"doors_open": "CLOSED"}), (1400, {"doors_locked": "LOCKED"})])
        self.assertEqual((got["verdict"], got["why"]), ("agreed", None))

    def test_the_lock_state_decides_nothing(self):
        got = self.verdict({"doors_open": "CLOSED", "doors_locked": "UNLOCKED"}, DOWN, [(800, {"doors_locked": "LOCKED"})])
        self.assertEqual(got["verdict"], "seen")                       # shut already: nothing to see
        self.assertEqual({a[0] for b in (UP, DOWN) for a in rule(b)["alts"]}, {"doors_open"})

    def test_nothing_moves_differed(self):
        quiet = [(2000, {"speed_mps": 0.0}), (4000, {"decoys": 10}), (6000, {"noise": 5}), (8000, {"noise": 5})]
        for before, button in ((SHUT, UP), (OPENED, DOWN)):
            got = self.verdict(before, button, quiet)
            self.assertEqual((got["verdict"], got["why"]), ("differed", None), button)

    def test_a_change_after_the_window_is_not_agreed(self):
        got = self.verdict(SHUT, UP, [(recordcheck.WINDOW_MS + 200, {"doors_open": "OPENED"})])
        self.assertEqual((got["verdict"], got["why"] is None), ("seen", False))

    def test_a_throw_to_the_state_they_are_in_is_seen(self):
        got = self.verdict(OPENED, UP, [])
        self.assertEqual(got["verdict"], "seen")
        self.assertIn("already in its after-state", got["why"])

    def test_a_door_that_moves_with_no_press_is_not_ours(self):
        ctx = self.judged(SHUT, None, [(0, {"doors_open": "OPENED"})])
        got = recordcheck.not_ours(ctx, rule(UP))
        self.assertEqual([(g["verdict"], g["control"]) for g in got], [("not ours", "js2_button25")])
        self.assertEqual(recordcheck.not_ours(ctx, rule(DOWN)), [])
        ctx = self.judged(OPENED, None, [(0, {"doors_open": "CLOSED"})])
        self.assertEqual([g["control"] for g in recordcheck.not_ours(ctx, rule(DOWN))], ["js2_button26"])

    def test_a_door_the_switch_moved_is_ours(self):
        ctx = self.judged(SHUT, UP, [(800, {"doors_locked": "UNLOCKED"}), (1500, {"doors_open": "OPENED"})])
        self.assertEqual(recordcheck.not_ours(ctx, rule(UP)), [])


if __name__ == "__main__":
    unittest.main()
