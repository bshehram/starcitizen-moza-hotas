"""Plan T1009 stage B2 (T1029): the force feedback model takes 5.0's own master word (`master_mode`) and
jump word (`qt_state`) when the stream sends them, the dashboard's rules when it does not, and says which
(`master_from`, `jump_from`). Only the sources change: a jump seen by `qt_state` starts and ends the same
effects the rule's jump did. Every value is invented."""
import unittest

import fixtures as fx
import scffb_testlib as tl
from scffb import effects
from scffb.model import Model

ABSENT = fx.ABSENT
NAV = dict(warn_qdrv="NOMINAL", power_engines=True, power_powerplants=True, power_shield_generators=False,
           power_shield_emitters=False, speed_limiter=True, gear="RETRACTED", landed=False, g_safe=False)
UNKNOWN = (None, "UNSPECIFIED", "traveling", "WARP", 4, True)


def read(**values):
    return Model().read(fx.snapshot(**values), 1.0)


class Sources(unittest.TestCase):
    def test_master_word_wins_and_absent_or_unknown_is_the_rule(self):
        for value, want in (("NAVIGATION", "NAV"), ("SCM", "SCM"), ("STEALTH", "STEALTH")):
            i = read(**dict(NAV, warn_qdrv="OFF", master_mode=value))
            self.assertEqual((i.master, i.master_from), (want, "stream"), value)
        for value in (ABSENT,) + UNKNOWN:
            i = read(**dict(NAV, master_mode=value))
            self.assertEqual((i.master, i.master_from), ("NAV", "rule"), value)

    def test_jump_word_wins_and_absent_or_unknown_is_the_rule(self):
        for state in ("OFF", "IDLE", "ALIGNING", "TRAVELING", "COOLDOWN"):
            i = read(**dict(NAV, esp=False, qt_state=state))                   # the rule alone: a jump
            self.assertEqual((i.jump, i.jump_from), (state == "TRAVELING", "stream"), state)
            i = read(**dict(NAV, esp=True, qt_state=state))                    # the rule alone: no jump
            self.assertEqual((i.jump, i.jump_from), (state == "TRAVELING", "stream"), state)
        for value in (ABSENT,) + UNKNOWN:
            self.assertEqual((read(**dict(NAV, esp=False, qt_state=value)).jump,
                              read(**dict(NAV, esp=True, qt_state=value)).jump), (True, False), value)
            self.assertEqual(read(**dict(NAV, qt_state=value)).jump_from, "rule", value)

    def test_no_vehicle_part_no_source(self):
        i = Model().read(fx.snapshot(vehicle=False, master_mode="SCM", qt_state="TRAVELING"), 1.0)
        self.assertEqual((i.master, i.jump, i.master_from, i.jump_from), (None, None, None, None))


def flight(stream_word):
    """One invented jump, 20 s in a 40 s flight: ESP falls with the drive and rises at the arrival. With
    `stream_word` the frames carry 5.0's `qt_state` and the rule is broken (the quantum light OFF), so only
    the word can make the jump."""
    def at(t):
        jumping = 10.0 <= t < 30.0
        values = dict(NAV, esp=not jumping, speed_mps=900.0 if jumping else 150.0)
        if stream_word:
            values.update(warn_qdrv="OFF", qt_state="TRAVELING" if jumping else ("ALIGNING" if t >= 6.0 else "IDLE"))
        return fx.snapshot(**values)
    return list(fx.stream(40.0, at))


class SamePlays(unittest.TestCase):
    def plays(self, stream_word):
        seen = []

        def recording(inputs, previous, state, settings=None):
            out = effects.wanted(inputs, previous, state, settings)
            seen.extend((round(inputs.t, 3), c.effect, c.why) for c in out)
            return out
        run = tl.run(flight(stream_word), state=effects.State(), wanted=recording)
        jumps = [round(i.t, 3) for _now, _r, i in run.results if i is not None and i.jump is True]
        return seen, [(c.method, c.outcome) for c in tl.sends(run.base)], jumps

    def test_a_jump_by_the_word_plays_what_the_rules_jump_played(self):
        by_rule, by_word = self.plays(False), self.plays(True)
        self.assertEqual(by_rule, by_word)
        effects_seen = {e for _t, e, _w in by_rule[0]}
        self.assertIn("quantum", effects_seen)                                  # the spool and the exit thump
        self.assertIn("quantum exit", {w for _t, _e, w in by_rule[0]})
        self.assertTrue(by_rule[2])

    def test_the_word_alone_makes_the_jump(self):
        self.assertFalse(self.plays(False)[2] == [] or self.plays(True)[2] == [])
        broken = [fx.snapshot(**dict(NAV, esp=False, warn_qdrv="OFF")) for _ in range(3)]
        self.assertEqual({Model().read(s, 1.0).jump for s in broken}, {False})


if __name__ == "__main__":
    unittest.main()
