"""Section 13.10: the mining and salvage stand-ins and the six firing beliefs (R65 to R69, part A),
and the radar ping. Invented ticks only: `Tool` drives `effects.wanted` and `effects.rig_wanted`
by hand every TICK_S, the governor's way, on Inputs and a RigNow made by `fixtures`; the classes at
the end go through the real governor (`fixtures.drive`). "Never" cases first in each class."""
import math
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import effects, governor, limits

SIZE = tl.SIZE                  # the plan's one size (13.4), the tests' own copy of it

TICK = limits.TICK_S
MINE, SALV = 4, 5
KNOBS = (1, 2, 3, 4, 5, None)


class Tool:
    """A State ticked by hand: each `tick` is one TICK_S later, with a new snapshot of a seated
    pilot standing still (speed 0) unless `values` say otherwise. Starts past the settle window."""

    def __init__(self, knob=MINE, t=99.0):
        self.state, self.t, self.seq, self.prev, self.knob = effects.State(), t, 0, None, knob
        self.log = []                  # (t, belief, on, why) of every change of value
        for _ in range(int(limits.SETTLE_S / TICK) + 2):
            self.tick()

    def tick(self, held=(), pressed=(), mtq_held=(), mtq_pressed=(), knob="same", live=True,
             now=True, ab6=True, mtq=True, flaps=1.0, settings=None, ab6_changes=None,
             mtq_changes=None, ab6_ages=None, mtq_ages=None, **values):
        self.seq += 1
        values.setdefault("speed_mps", 0.0)
        i = fx.seated(self.seq, self.t, **values)
        effects.wanted(i, self.prev, self.state)
        self.prev = i
        if knob != "same":
            self.knob = knob
        before = dict(self.state.tools["beliefs"])
        r = fx.rig(held, pressed, mtq_held, ab6, mtq_pressed, mtq, flaps, ab6_changes, mtq_changes,
                   ab6_ages, mtq_ages)
        out = effects.rig_wanted(r,
                                 self.knob, i, self.state, settings,
                                 now=self.t if now else None, live=live)
        for name, on in self.state.tools["beliefs"].items():
            if on != before[name]:
                self.log.append((self.t, name, on, self.state.tools["why"][name]))
        self.t = round(self.t + TICK, 9)
        return out

    def ticks(self, n, **kw):
        out = []
        for _ in range(n):
            out += self.tick(**kw)
        return out

    def tap(self, button=1, device="ab6", **kw):
        """A press and its release inside one read."""
        return self.tick(**self._press(device, button, held=False), **kw)

    def hold(self, ticks, button=1, device="ab6", **kw):
        """A press held for `ticks` reads (the press read included), then the read it is gone."""
        out = self.tick(**self._press(device, button, held=True), **kw)
        out += self.ticks(ticks - 1, **self._held(device, button), **kw)
        return out + self.tick(**kw)

    @staticmethod
    def _press(device, button, held):
        key = "held" if device == "ab6" else "mtq_held"
        pkey = "pressed" if device == "ab6" else "mtq_pressed"
        return {pkey: (button,), key: {button} if held else ()}

    @staticmethod
    def _held(device, button):
        return {"held" if device == "ab6" else "mtq_held": {button}}

    def on(self, name="laser"):
        return self.state.tools["beliefs"][name]

    def why(self, name="laser"):
        return self.state.tools["why"][name]


def whys(cmds):
    return [c.why for c in cmds]


class Shapes(unittest.TestCase):
    """R66, R67, R69 (part A): the table of 13.10.4, the slots, the constants, the State."""

    def test_R69_twenty_one_effects_and_slots_18_to_24(self):
        self.assertEqual(effects.EFFECTS[14:21], ("laser", "module", "tool_mode", "jettison",
                                                   "beam", "tractor", "ping"))
        self.assertEqual(len(effects.EFFECTS), 33)          # 13.16's twelve follow (E7b)
        self.assertEqual({n: effects.SLOT[n] for n in effects.EFFECTS[14:21]},
                         {"laser": 18, "beam": 19, "module": 20, "tool_mode": 21, "jettison": 22,
                          "tractor": 23, "ping": 24})
        for slot in range(18, 25):
            self.assertIn(slot, limits.SLOTS)
        self.assertEqual(len(set(effects.SLOT.values())), len(effects.SLOT))

    def test_13_10_6_constants(self):
        self.assertEqual(effects.TOOL_KNOB, {"mining": 4, "salvage": 5})
        self.assertEqual((effects.SMART_HOLD_S, effects.TOOL_SPEED_MAX, effects.TOOL_SPEED_S,
                          effects.JETTISON_HOLD_S), (0.30, 30.0, 2.0, 0.25))
        self.assertEqual((effects.SMART_HOLD_EXACT_S, effects.BREAK_FALL), (0.25, 0.003))
        self.assertEqual((effects.LASER_PERIOD_MS, effects.LASER_PERIOD_UNKNOWN_MS,
                          effects.BEAM_PERIOD_MS), ((60, 25), 40, {"scrape": 35, "field": 90}))
        self.assertIs(effects.FLAPS_FULL_AT_ONE, False)     # raw 1.0 is the lever at rest (Dec 19)
        self.assertEqual((effects.LASER_TYPE, effects.MODULES, effects.SALVAGE_MODIFIER,
                          effects.JETTISON, effects.TRACTOR_THROW, effects.PING),
                         (24, (12, 13, 14), 11, 1, 2, 20))
        self.assertEqual(effects.SALVAGE_TOGGLES,
                         {"focused": ("ab6", 1), "left": ("mtq", 2), "right": ("mtq", 3),
                          "disintegrate": ("ab6", 10), "fracture": ("ab6", 8)})
        for name in ("LASER_PCT", "BEAM_PCT", "MODULE_PCT", "TOOL_MODE_PCT", "JETTISON_PCT",
                     "TRACTOR_PCT", "PING_PCT"):
            self.assertEqual(getattr(effects, name), SIZE, name)

    def test_13_10_10_a_hold_is_told_from_a_tap_with_a_tick_to_spare(self):
        self.assertGreaterEqual(effects.SMART_HOLD_S, 0.25 + limits.TICK_S - 1e-9)

    def test_R69_a_fresh_state_holds_the_tools_shape(self):
        tools = effects.State().tools
        self.assertEqual(tools, {"beliefs": dict.fromkeys(effects.BELIEFS, False),
                                 "why": dict.fromkeys(effects.BELIEFS), "power": None,
                                 "newest": None})
        self.assertEqual(effects.BELIEFS, ("laser", "focused", "left", "right", "disintegrate",
                                           "fracture"))

    def test_A3_every_one_shot_is_a_whole_number_of_periods(self):
        """Every one-shot length of 13.4 and 13.10 (engines on: 40 ms x 10, the lead, Dec 13)."""
        pairs = {"kick": (effects.KICK_PERIOD_MS, effects.KICK_MS),
                 "launch": (effects.LAUNCH_PERIOD_MS, effects.LAUNCH_MS),
                 "hit": (effects.HIT_PERIOD_MS, effects.HIT_MS),
                 "warn": (effects.WARN_PERIOD_MS, effects.WARN_MS),
                 "thunk": (effects.THUNK_PERIOD_MS, effects.THUNK_MS),
                 "td": (effects.TD_PERIOD_MS, effects.TD_MS),
                 "cm": (effects.CM_PERIOD_MS, effects.CM_MS),
                 "exit": (effects.EXIT_PERIOD_MS, effects.EXIT_MS),
                 "engines on": (effects.ENGINES_ON_PERIOD_MS, effects.ENGINES_ON_MS),
                 "engines off": (effects.ENGINES_OFF_PERIOD_MS, effects.ENGINES_OFF_MS),
                 "module": (effects.MODULE_PERIOD_MS, effects.MODULE_MS),
                 "tool mode": (effects.TOOL_MODE_PERIOD_MS, effects.TOOL_MODE_MS),
                 "jettison": (effects.JETTISON_PERIOD_MS, effects.JETTISON_MS),
                 "tractor": (effects.TRACTOR_PERIOD_MS, effects.TRACTOR_MS),
                 "ping": (effects.PING_PERIOD_MS, effects.PING_MS)}
        for name, (period, length) in pairs.items():
            self.assertEqual(length % period, 0, name)
        self.assertEqual((effects.ENGINES_ON_PERIOD_MS, effects.ENGINES_ON_MS), (40, 400))
        lo, hi = limits.PERIOD_MS
        for name, (period, _length) in pairs.items():
            self.assertTrue(lo <= period <= hi, name)

    def test_R66_R67_the_table_row_by_row(self):
        """(slot, axis, wave, period, length or None for a bed, rank, gap) as 13.10.4, and the
        ping as tuning round 1 set it (plan 13.20 SH3, R96: was the lead's 200 x 400)."""
        rows = {"laser": (18, "x", "sine", 60, None, 2, None),
                "beam scrape": (19, "x", "sine", 35, None, 2, None),
                "beam field": (19, "x", "sine", 90, None, 2, None),
                "module": (20, "x", "square", 30, 90, 0, 300),
                "tool mode": (21, "y", "square", 40, 40, 0, 150),
                "jettison": (22, "y", "square", 100, 200, 0, 1000),
                "tractor throw": (23, "x", "square", 80, 160, 0, 400),
                "ping": (24, "x", "sine", 100, 100, 0, None)}   # a cue since E7b: its gap
                                                                # is its rule's (13.16.5 rule 5)
        seen = {}
        m = Tool(MINE)
        for c in m.tap() + m.tap(12) + m.tap(24) + m.hold(8, 1, "mtq") + m.tap(20):
            seen.setdefault(c.why, c)
        s = Tool(SALV)
        for c in s.tap(2, settings=tl.cfg(tractor=(True, 100))) + s.tap() + s.tap(8):
            seen.setdefault(c.why, c)
        self.assertEqual(set(rows) - set(seen), set())
        for why, (slot, axis, wave, period, length, rank, gap) in rows.items():
            c = seen[why]
            self.assertEqual((c.slot, c.axis, c.wave, c.period_ms, c.rank, c.min_gap_ms),
                             (slot, axis, wave, period, rank, gap), why)
            self.assertEqual(c.magnitude, SIZE, why)
            self.assertEqual(c.continuous, length is None, why)
            self.assertEqual(c.duration_ms, limits.MAX_LIFE_MS if length is None else length, why)
            self.assertEqual(effects.SLOT[c.effect], c.slot, why)


class Beliefs(unittest.TestCase):
    """R65: the seven rules of 13.10.5, one test each and their order."""

    def test_R65_rule_5_never_counts_a_press_outside_its_mode(self):
        for knob in (1, 2, 3, 5, None):
            t = Tool(knob)
            t.tap()
            self.assertFalse(t.on(), knob)                            # rule 1 before rule 5
        for knob in (1, 2, 3, 4, None):
            t = Tool(knob)
            t.tap(1)
            t.tap(2, "mtq")
            t.tap(8)
            self.assertEqual([n for n in effects.SALVAGE_TOGGLES if t.on(n)], [], knob)

    def test_R65_a_tap_flips(self):
        t = Tool()
        t.tick(pressed=(1,), held={1})
        t.tick()
        self.assertEqual((t.on(), t.why()), (True, "press"))
        t.ticks(20)
        self.assertTrue(t.on())                                       # a tick without presses
        t.tick(pressed=(1,), held={1})
        t.tick()
        self.assertEqual((t.on(), t.why()), (False, "press"))

    def test_R65_a_press_and_its_release_inside_one_read_is_a_tap(self):
        t = Tool()
        t.tap()
        t.ticks(10)
        self.assertEqual((t.on(), t.why()), (True, "press"))

    def test_R65_a_hold_of_6_ticks_ends_at_the_release_one_of_5_latches(self):
        t = Tool()
        t.hold(6)
        self.assertEqual((t.on(), t.why()), (False, "release"))
        t = Tool()
        t.hold(5)
        t.ticks(4)
        self.assertEqual((t.on(), t.why()), (True, "press"))

    def test_R65_a_hold_that_turned_it_off_does_nothing_at_its_release(self):
        t = Tool()
        t.tap()
        t.hold(12)
        t.ticks(4)
        self.assertEqual((t.on(), t.why()), (False, "press"))
        t.tap()
        self.assertTrue(t.on())

    def test_R65_js1_24_ends_laser_and_not_the_salvage_five(self):
        t = Tool()
        t.tap()
        t.tap(24)
        self.assertEqual((t.on(), t.why()), (False, "type"))
        t.tap(24)                                                     # off already: no change
        self.assertEqual((t.on(), t.why()), (False, "type"))
        s = Tool(SALV)
        s.tap(1)
        s.tap(8)
        s.tap(10)
        s.tap(2, "mtq")
        s.tap(3, "mtq")
        s.tap(24)
        self.assertTrue(all(s.on(n) for n in effects.SALVAGE_TOGGLES))
        self.assertFalse(s.on("laser"))

    def test_R90_a_press_of_another_modes_detent_in_one_read_ends_it(self):
        """13.19.11 V1: a round trip of the knob inside one read leaves the resolved knob at 4,
        and the press of another detent (MTQ 17 to 21 but the belief's own) ends the belief, why
        `mode`: from the ordered changes where the rig hands them on, else from the presses; live
        or not. A press of its own detent alone leaves it on."""
        trip = ((19, 1), (20, 0), (20, 1), (19, 0))
        for kw in (dict(mtq_changes=trip, mtq_held={20}), dict(mtq_pressed=(19, 20)),
                   dict(mtq_pressed=(19,), live=False), dict(mtq_pressed=(17,)),
                   dict(mtq_pressed=(21,))):
            with self.subTest(**{k: v for k, v in kw.items() if k != "mtq_held"}):
                t = Tool()
                t.tap()
                self.assertTrue(t.on())
                t.tick(**kw)
                self.assertEqual((t.on(), t.why()), (False, "mode"))
        t = Tool()
        t.tap()
        t.tick(mtq_pressed=(20,), mtq_held={20})
        t.tick(mtq_changes=((20, 0), (20, 1)), mtq_held={20})
        self.assertEqual((t.on(), t.why()), (True, "press"))
        # A salvage belief ends on a press of 20 and not of 21 (its own).
        t = Tool(knob=SALV)
        t.tap()
        t.tick(mtq_pressed=(21,))
        self.assertTrue(t.on("focused"))
        t.tick(mtq_pressed=(20,))
        self.assertEqual((t.on("focused"), t.why("focused")), (False, "mode"))
        # Another detent held with no press, or its release alone, ends nothing (presses are read,
        # not the held mask).
        t = Tool()
        t.tap()
        t.tick(mtq_held={19})
        t.tick(mtq_changes=((19, 0),))
        self.assertTrue(t.on())

    def test_R65_the_knob_to_3_and_back_to_4_starts_off(self):
        for away in (3, None, 5, 1):
            t = Tool()
            t.tap()
            t.tick(knob=away)
            self.assertEqual((t.on(), t.why()), (False, "mode"), away)
            t.tick(knob=MINE)
            t.ticks(3)
            self.assertFalse(t.on(), away)

    def test_R65_a_new_seat_ends_it_and_the_hold_across_it_does_nothing(self):
        t = Tool()
        t.tap()
        t.tick(entity_changed=True)
        self.assertEqual((t.on(), t.why()), (False, "seat"))
        t = Tool()                                                    # the trigger held across
        t.tick(pressed=(1,), held={1})
        t.ticks(4, held={1})
        t.tick(held={1}, entity_changed=True)
        t.ticks(10, held={1})
        t.tick()
        self.assertEqual((t.on(), t.why()), (False, "seat"))
        s = Tool(SALV)
        s.tap(2, "mtq")
        s.tap(10)
        s.tick(entity_changed=True)
        self.assertEqual([n for n in effects.SALVAGE_TOGGLES if s.on(n)], [])

    def test_R65_rule_2_before_rule_5_a_press_in_the_new_seat_counts(self):
        t = Tool()
        t.tap()
        t.tick(pressed=(1,), held=(), entity_changed=True)
        self.assertEqual((t.on(), t.why()), (True, "press"))

    def test_R65_ab6_lost_ends_the_ab6_beliefs_and_not_left_or_right(self):
        s = Tool(SALV)
        s.tap(1)
        s.tap(8)
        s.tap(2, "mtq")
        s.tap(3, "mtq")
        s.tick(ab6=False)
        self.assertEqual({n: s.on(n) for n in effects.SALVAGE_TOGGLES},
                         {"focused": False, "left": True, "right": True, "disintegrate": False,
                          "fracture": False})
        self.assertEqual((s.why("focused"), s.why("fracture"), s.why("left")),
                         ("lost", "lost", "press"))
        s.tick(mtq=False)
        self.assertEqual((s.on("left"), s.on("right"), s.why("right")), (False, False, "lost"))
        t = Tool()
        t.tap()
        t.tick(ab6=False)
        self.assertEqual((t.on(), t.why()), (False, "lost"))
        t = Tool()
        t.tap()
        t.tick(mtq=False)
        self.assertTrue(t.on())                                       # the laser is the AB6's

    def test_R65_live_false_keeps_the_belief_and_counts_no_press(self):
        t = Tool()
        t.tap(live=False)
        t.ticks(3, live=False)
        self.assertFalse(t.on())
        t.ticks(3)
        self.assertFalse(t.on())                                      # not counted later either
        t.tap()
        self.assertTrue(t.on())
        self.assertEqual(t.tap(live=False), [])
        t.tap(24, live=False)
        t.ticks(5)
        self.assertEqual((t.on(), t.why()), (True, "press"))
        # attack 4: live goes false in the middle of a hold: the hold is forgotten (latched)
        t = Tool()
        t.tick(pressed=(1,), held={1})
        t.ticks(3, held={1})
        t.tick(held={1}, live=False)
        t.ticks(8, held={1})
        t.tick()
        self.assertEqual((t.on(), t.why()), (True, "press"))

    def test_R65_speed_over_30_for_2_s_ends_it_1_9_s_and_not_known_do_not(self):
        t = Tool()
        t.tap()
        t.ticks(int(round(1.9 / TICK)) + 1, speed_mps=30.1)           # 1.9 s from the first
        self.assertTrue(t.on())
        t.tick(speed_mps=30.0)                                        # a break: not over
        t.ticks(int(round(1.9 / TICK)) + 1, speed_mps=30.1)
        self.assertTrue(t.on())
        t.ticks(2, speed_mps=30.1)                                    # 2.0 s without a break
        self.assertEqual((t.on(), t.why()), (False, "speed"))
        t = Tool()
        t.tap()
        t.ticks(int(round(10.0 / TICK)), speed_mps=None)
        self.assertTrue(t.on())
        t.ticks(int(round(2.0 / TICK)) + 1, speed_mps=30.1)
        self.assertEqual((t.on(), t.why()), (False, "speed"))
        s = Tool(SALV)
        s.tap(2, "mtq")
        s.ticks(int(round(2.0 / TICK)) + 1, speed_mps=200.0)
        self.assertEqual((s.on("left"), s.why("left")), (False, "speed"))

    # Rule 8 (Dec 22, 2026): the game cuts the laser as the rock breaks, and the burst reaches the shields.
    def test_rule_8_a_rock_breaking_ends_the_hum(self):
        """The recorded case (Dec 21, 1:11 PM): one tap, 157 s of firing, the shields from 1.0 to 0.969
        with no press; the hum ran on for 13 s, until the mode was changed."""
        for low in (0.969, 0.996, 0.928):                             # as recorded, and the ends of the range
            t = Tool()
            t.tap(shield_level=1.0)
            self.assertEqual(whys(t.ticks(40, shield_level=1.0)), ["laser"] * 40)
            self.assertEqual(t.tick(shield_level=low), [], low)
            self.assertEqual((t.on(), t.why()), (False, "broke"), low)
            self.assertEqual(t.ticks(20, shield_level=low), [], low)
            t.tap(shield_level=low)                                   # the next tap starts it: not turned over
            self.assertTrue(t.on(), low)
            t.ticks(20, shield_level=low)
            self.assertTrue(t.on(), low)

    def test_rule_8_never_from_a_level_that_does_not_fall_under_its_mark(self):
        t = Tool()
        t.tap(shield_level=0.90)                                      # hurt before the laser: that is the mark
        for level in (0.90, 0.898, 0.95, 1.0, 0.998, 1.0):            # charging, and a fall under BREAK_FALL
            t.ticks(3, shield_level=level)
            self.assertTrue(t.on(), level)
        t = Tool()
        t.tap()                                                       # the level not known
        t.ticks(5)
        t.ticks(5, shield_level=0.4)                                  # known at last: the mark, not a fall
        self.assertTrue(t.on())
        t = Tool()
        t.tap(shield_level=1.0, power_shields=False)                  # shields switched off run down
        for level in (0.8, 0.4, 0.0):
            t.ticks(3, shield_level=level, power_shields=False)
        self.assertTrue(t.on())

    def test_rule_8_a_fall_in_small_steps_counts_from_the_highest(self):
        t = Tool()
        t.tap(shield_level=1.0)
        t.tick(shield_level=0.999)
        t.tick(shield_level=0.998)
        self.assertTrue(t.on())
        t.tick(shield_level=0.997)
        self.assertEqual((t.on(), t.why()), (False, "broke"))

    def test_rule_8_not_in_flight_and_a_fall_in_flight_is_forgotten(self):
        t = Tool()
        t.tap(shield_level=1.0)
        t.ticks(5, shield_level=0.9, speed_mps=30.1)                  # 0.25 s: rule 7 has not ended it
        self.assertTrue(t.on())
        t.ticks(5, shield_level=0.9)
        self.assertTrue(t.on())
        t.tick(shield_level=0.89, speed_mps=30.0)
        self.assertEqual((t.on(), t.why()), (False, "broke"))
        t = Tool()                                                    # speed not known does not stop it
        t.tap(shield_level=1.0, speed_mps=None)
        t.tick(shield_level=0.97, speed_mps=None)
        self.assertEqual((t.on(), t.why()), (False, "broke"))

    def test_rule_8_a_mark_never_outlives_its_spell(self):
        t = Tool()
        t.tap(shield_level=1.0)
        t.tap(shield_level=1.0)                                       # off by a press at 1.0
        t.ticks(3, shield_level=0.95)                                 # the rock breaks with the laser off
        t.tap(shield_level=0.95)
        t.ticks(5, shield_level=0.95)
        self.assertEqual((t.on(), t.why()), (True, "press"))

    def test_rule_8_leaves_the_salvage_beams_alone(self):
        s = Tool(SALV)
        s.tap(1, shield_level=1.0)
        s.ticks(5, shield_level=0.9)
        self.assertTrue(s.on("focused"))

    # Rule 6 on the rig's own times (Dec 22, 2026): a pulse is told from a tap at the game's 0.25 s.
    def _timed(self, hold, phase, device="ab6", button=1, knob=MINE):
        """A press `phase` s before the read that sees it, held `hold` s, read every TICK."""
        t, d = Tool(knob), device
        t.tick(**{d + "_changes": ((button, 1),), d + "_ages": (phase,),
                  ("pressed" if d == "ab6" else "mtq_pressed"): (button,),
                  ("held" if d == "ab6" else "mtq_held"): {button}})
        left = hold - phase                                           # from that read to the release
        while left > TICK + 1e-9:
            t.tick(**{d + "_changes": (), d + "_ages": (), ("held" if d == "ab6" else "mtq_held"): {button}})
            left -= TICK
        t.tick(**{d + "_changes": ((button, 0),), d + "_ages": (TICK - left,)})
        t.tick(**{d + "_changes": (), d + "_ages": ()})
        return t

    def test_rule_6_a_pulse_of_250_ms_or_more_ends_at_its_release_whatever_the_ticks(self):
        for phase in (0.0, 0.01, 0.025, 0.049):
            for hold, on, why in ((0.150, True, "press"), (0.211, True, "press"), (0.245, True, "press"),
                                  (0.255, False, "release"), (0.265, False, "release"),
                                  (0.300, False, "release"), (0.349, False, "release"),
                                  (0.713, False, "release")):
                t = self._timed(hold, phase)
                self.assertEqual((t.on(), t.why()), (on, why), (hold, phase))
        s = self._timed(0.265, 0.02, "mtq", 2, SALV)
        self.assertEqual((s.on("left"), s.why("left")), (False, "release"))

    def test_rule_6_without_both_times_keeps_the_tick_clocks_limit(self):
        for first, last in ((None, (0.0,)), ((0.0,), None), (None, None), ((0.0, 0.0), (0.0,))):
            t = Tool()
            t.tick(pressed=(1,), held={1}, ab6_changes=((1, 1),), ab6_ages=first)
            t.ticks(4, held={1}, ab6_changes=())
            t.tick(ab6_changes=((1, 0),), ab6_ages=last)              # 0.25 s by the ticks
            self.assertEqual((t.on(), t.why()), (True, "press"), (first, last))

    def test_R65_the_example_of_13_10_5_press_for_press(self):
        """Tap at 100.00 (on), the rocker's power presses, a tap at 131.20 (off), the rocker
        center at 133.00 (off already; the click plays), a tap at 140.50 (on), a 0.6 s hold at
        150.00 (off at the press, nothing at the release), a 0.6 s hold at 160.00 (on at the
        press, off at the release, why release)."""
        events = {100.0: ("tap", 1), 110.0: ("tap", 22), 115.0: ("tap", 23), 120.0: ("tap", 22),
                  131.2: ("tap", 1), 133.0: ("tap", 24), 140.5: ("tap", 1),
                  150.0: ("hold", 1), 160.0: ("hold", 1)}
        t = Tool(t=99.0)
        clicks, holding, end = [], None, None
        while t.t <= 162.0:
            now = t.t
            event = events.get(round(now, 2))
            if event is not None and event[0] == "tap":
                out = t.tick(pressed=(event[1],), held=())
            elif event is not None:
                holding, end = event[1], now + 0.6
                out = t.tick(pressed=(holding,), held={holding})
            elif holding is not None and now < end - 1e-9:
                out = t.tick(held={holding})
            else:
                holding = None
                out = t.tick()
            clicks += [round(now, 2) for c in out if c.why == "tool mode"]
        laser = [(round(at, 2), on, why) for at, name, on, why in t.log if name == "laser"]
        self.assertEqual(laser, [(100.0, True, "press"), (131.2, False, "press"),
                                 (140.5, True, "press"), (150.0, False, "press"),
                                 (160.0, True, "press"), (160.6, False, "release")])
        self.assertEqual(clicks, [133.0])

    def test_R65_rule_6_reads_a_release_and_a_new_press_in_one_read_in_their_order(self):
        """With the rig's ordered changes (T730): after a hold that turned it on, a release and a
        new press inside one read are off at the release and on again at the press. From the masks
        alone (changes None, as in a replay) the same read is the press alone: off (13.10.5)."""
        for changes, expect in ((((1, 0), (1, 1)), (True, "press")), (None, (False, "press"))):
            t = Tool()
            t.tick(pressed=(1,), held={1}, ab6_changes=((1, 1),) if changes else None)
            t.ticks(7, held={1}, ab6_changes=() if changes else None)
            t.tick(pressed=(1,), held={1}, ab6_changes=changes)
            self.assertEqual((t.on(), t.why()), expect, changes)
        t = Tool()                                    # a tap with its release in the same read
        t.tick(pressed=(1,), held=(), ab6_changes=((1, 1), (1, 0)))
        t.ticks(3, ab6_changes=())
        self.assertEqual((t.on(), t.why()), (True, "press"))
        t = Tool()                                    # a hold of 6 ticks, its release in order
        t.tick(pressed=(1,), held={1}, ab6_changes=((1, 1),))
        t.ticks(5, held={1}, ab6_changes=())
        t.tick(ab6_changes=((1, 0),))
        self.assertEqual((t.on(), t.why()), (False, "release"))
        s = Tool(SALV)                                # the MTQ's changes too
        s.tick(mtq_pressed=(2,), mtq_held={2}, mtq_changes=((2, 1),))
        s.ticks(7, mtq_held={2}, mtq_changes=())
        s.tick(mtq_pressed=(2,), mtq_held={2}, mtq_changes=((2, 0), (2, 1)))
        self.assertEqual((s.on("left"), s.why("left")), (True, "press"))

    def test_R65_presses_in_one_read_count_in_their_order(self):
        t = Tool()
        t.tick(pressed=(1, 24), held={24})                            # attack 1
        t.tick()
        self.assertEqual((t.on(), t.why()), (False, "type"))
        t = Tool()
        t.tick(pressed=(24, 1), held=())
        t.ticks(3)
        self.assertEqual((t.on(), t.why()), (True, "press"))
        t = Tool()
        t.tick(pressed=(1, 1), held={1})                              # two taps: back to off
        t.tick()
        self.assertFalse(t.on())

    def test_R65_kept_whether_or_not_the_effect_is_on_in_settings(self):
        off = tl.cfg(laser=(False, 100), beam=(False, 100))
        t = Tool()
        self.assertEqual(t.tap(settings=off), [])
        self.assertTrue(t.on())
        self.assertEqual(whys(t.tick()), ["laser"])                   # on again: it plays
        s = Tool(SALV)
        s.tap(10, settings=off)
        self.assertTrue(s.on("disintegrate"))

    def test_R65_an_old_caller_without_now_reads_every_press_as_a_tap(self):
        t = Tool()
        t.tick(pressed=(1,), held={1}, now=False)
        t.ticks(20, held={1}, now=False)
        t.tick(now=False)
        self.assertEqual((t.on(), t.why()), (True, "press"))
        t.tick(pressed=(1,), held={1}, now=False)
        self.assertFalse(t.on())

    def test_R69_newest_names_the_belief_that_changed_last(self):
        s = Tool(SALV)
        self.assertIsNone(s.state.tools["newest"])
        s.tap(2, "mtq")
        s.tap(8)
        self.assertEqual(s.state.tools["newest"], "fracture")
        s.tap(2, "mtq")
        self.assertEqual(s.state.tools["newest"], "left")


class TheShipsWord(unittest.TestCase):
    """T1082: the ship's own operator mode (`op_mode`) decides which tool is live; the knob does
    where the stream has no word for it."""

    def test_T1082_the_recorded_case_the_knob_on_5_in_a_ship_that_stays_in_mining(self):
        """Dec 19, 2026, 2:39 PM, with invented numbers: the knob left 3, passed 4 and stopped on 5 in
        a ship with no Salvage mode; the ship said SCANNING, then MINING. The laser's hum, not the
        salvage beam's, and the other Mining effects, until the ship's word changes."""
        t = Tool(knob=3)
        t.tick(op_mode="SCANNING")
        out = t.tick(op_mode="SCANNING", knob=5, mtq_held={21},
                     mtq_changes=((19, 0), (20, 1), (20, 0), (21, 1)))
        ship = dict(op_mode="MINING", mtq_held={21})
        out += t.ticks(3, **ship)
        self.assertEqual(whys(out), [])
        got = t.tap(**dict(op_mode="MINING")) + t.ticks(5, **ship)
        self.assertEqual(set(whys(got)), {"laser"})
        self.assertEqual((t.on(), t.on("focused")), (True, False))
        self.assertEqual((t.state.mode, t.state.mode_from), (MINE, "stream"))
        self.assertIn("module", whys(t.tap(12, op_mode="MINING")))
        self.assertEqual(whys(t.tap(11, op_mode="MINING")), ["laser"])      # Salvage's modifier: no
        self.assertIn("tool mode", whys(t.tap(24, op_mode="MINING")))       # ends the belief too
        self.assertEqual((t.on(), t.why()), (False, "type"))
        self.assertIn("jettison", whys(t.hold(8, 1, "mtq", op_mode="MINING")))
        t.tap(op_mode="MINING")
        self.assertTrue(t.on())
        self.assertEqual(whys(t.tick(op_mode="SCANNING")), [])
        self.assertEqual((t.on(), t.why()), (False, "mode"))

    def test_T1082_every_word_against_every_knob_place(self):
        cfg = tl.cfg(tractor=(True, 100))
        for word, mode in effects.SHIP_MODE.items():
            for knob in KNOBS:
                with self.subTest(word=word, knob=knob):
                    t = Tool(knob)
                    kw = dict(op_mode=word, settings=cfg)
                    got = set(whys(t.tick(**kw) + t.tap(**kw) + t.tap(12, **kw) + t.tap(2, **kw)))
                    tools = {"laser", "beam scrape", "module", "tractor throw"}
                    want = {MINE: {"laser", "module"}, SALV: {"beam scrape", "tractor throw"}}
                    self.assertEqual(got & tools, want.get(mode, set()))
                    self.assertEqual((t.state.mode, t.state.mode_from), (mode, "stream"))

    def test_T1082_without_a_word_the_knob_decides_as_before(self):
        """None (not sent, unknown, UNSPECIFIED: the model gives None for each) and TURRET, whose
        seat can be the Golem OX's tractor view."""
        for word in (None, "TURRET"):
            for knob in KNOBS:
                with self.subTest(word=word, knob=knob):
                    t = Tool(knob)
                    t.tick(op_mode=word)
                    got = set(whys(t.tap(op_mode=word)))
                    self.assertEqual("laser" in got, knob == MINE)
                    self.assertEqual("beam scrape" in got, knob == SALV)
                    self.assertEqual((t.state.mode, t.state.mode_from), (knob, "knob"))
        self.assertEqual(whys(Tool(SALV).tap(2, op_mode="TURRET", settings=tl.cfg(tractor=(True, 100)))),
                         ["tractor throw"])

    def test_T1082_the_stream_lost_ends_the_belief_and_the_word_lost_leaves_it_to_the_knob(self):
        t = Tool(MINE)
        t.tap(op_mode="MINING")
        self.assertTrue(t.on())
        t.tick()                                        # no word, the knob on 4: still Mining
        self.assertTrue(t.on())
        t = Tool(SALV)
        t.tap(op_mode="MINING")
        t.tick()                                        # no word, the knob on 5: Salvage
        self.assertEqual((t.on(), t.why()), (False, "mode"))
        t = Tool(MINE)
        t.tap(op_mode="MINING")
        effects.rig_wanted(fx.rig(), MINE, None, t.state, now=t.t)          # no Inputs at all
        self.assertEqual((t.on(), t.why(), t.state.mode_from), (False, "mode", "knob"))

    def test_T1082_a_change_that_is_not_the_knobs_ends_the_tool(self):
        """The missile button on the stick (the ship went MINING, MISSILE, COMBAT with the knob on
        4 at 2:23 PM that day), the Stream Deck, the game itself."""
        for word in ("MISSILE", "COMBAT", "QUANTUM_NAVIGATION", "INACTIVE", "SALVAGE"):
            t = Tool(MINE)
            t.tap(op_mode="MINING")
            self.assertTrue(t.on())
            self.assertEqual(whys(t.tick(op_mode=word)), [], word)
            self.assertEqual((t.on(), t.why()), (False, "mode"), word)

    def test_T1082_the_other_tools_detent_does_not_end_it_one_of_the_first_three_does(self):
        """13.19.11 V1 under the ship's word: the ship that stays in Mining ignored the detent of
        Salvage; a round trip by guns, missiles or scan inside one read is over before the word."""
        for tool, belief, own, other in (("MINING", "laser", 20, 21), ("SALVAGE", "focused", 21, 20)):
            t = Tool(MINE)
            t.tap(op_mode=tool)
            t.tick(op_mode=tool, mtq_changes=((own, 0), (other, 1)), mtq_held={other}, knob=other - 16)
            t.tick(op_mode=tool, mtq_pressed=(other,), mtq_held={other})
            self.assertEqual((t.on(belief), t.why(belief)), (True, "press"), tool)
            for detent in (17, 18, 19):
                t = Tool(MINE)
                t.tap(op_mode=tool)
                t.tick(op_mode=tool, mtq_changes=((own, 0), (detent, 1), (detent, 0), (own, 1)))
                self.assertEqual((t.on(belief), t.why(belief)), (False, "mode"), (tool, detent))


class Hums(unittest.TestCase):
    """R66: laser and beam."""

    def test_R66_never_outside_their_mode(self):
        for knob in KNOBS:
            t = Tool(knob)
            got = t.tap() + t.tap(8) + t.tap(2, "mtq") + t.ticks(3)
            if knob != MINE:
                self.assertNotIn("laser", whys(got), knob)
            if knob != SALV:
                self.assertFalse({"beam scrape", "beam field"} & set(whys(got)), knob)

    def test_R66_laser_x_sine_70_and_the_period_from_the_lever(self):
        t = Tool()
        t.tap()
        for period in range(60, 24, -5):
            power = (60 - period) / 35.0
            c, = [c for c in t.tick(flaps=1.0 - power) if c.why == "laser"]
            self.assertEqual((c.axis, c.wave, c.magnitude, c.rank, c.continuous, c.period_ms),
                             ("x", "sine", SIZE, effects.BED, True, period), power)
            self.assertAlmostEqual(t.state.tools["power"], power)
        c, = t.tick(mtq=False)                                        # the lever not readable
        self.assertEqual(c.period_ms, 40)
        self.assertIsNone(t.state.tools["power"])
        # R92 (V3): the tie is rounded half up, so the lever's middle gives 45 (Python's round, 40).
        self.assertEqual(effects.laser_period_ms(0.5), 45)

    def test_R66_the_lever_at_rest_reads_one_and_hums_slowest(self):
        t = Tool()
        t.tap()
        self.assertEqual([c.period_ms for c in t.tick(flaps=1.0)], [60])
        self.assertAlmostEqual(t.state.tools["power"], 0.0)
        self.assertEqual([c.period_ms for c in t.tick(flaps=0.0)], [25])
        self.assertAlmostEqual(t.state.tools["power"], 1.0)
        with mock.patch.object(effects, "FLAPS_FULL_AT_ONE", True):      # the scale turned over
            self.assertEqual([c.period_ms for c in t.tick(flaps=1.0)], [25])

    def test_R66_beam_35_while_scraping_90_while_a_structural_tool(self):
        for device, button in (("ab6", 1), ("mtq", 2), ("mtq", 3)):
            s = Tool(SALV)
            s.tap(button, device)
            c, = s.tick()
            self.assertEqual((c.why, c.slot, c.axis, c.wave, c.period_ms, c.magnitude),
                             ("beam scrape", 19, "x", "sine", 35, SIZE), button)
        for button in (8, 10):
            s = Tool(SALV)
            s.tap(1)
            s.tap(button)
            self.assertEqual([(c.why, c.period_ms) for c in s.tick()], [("beam field", 90)])
            s.tap(button)
            self.assertEqual([(c.why, c.period_ms) for c in s.tick()], [("beam scrape", 35)])
        s = Tool(SALV)
        s.tap(1)
        s.tap(1)
        self.assertEqual(s.tick(), [])

    def test_R66_nothing_in_the_settle_window_or_while_not_live(self):
        t = Tool()
        t.tap()
        self.assertEqual(t.tick(live=False), [])
        got = t.tick(entity_changed=True, pressed=(1,), held=())
        self.assertEqual(got, [])                                     # on again, but settling
        self.assertEqual(t.ticks(int(limits.SETTLE_S / TICK) - 1), [])
        self.assertEqual(whys(t.ticks(1)), ["laser"])


class Presses(unittest.TestCase):
    """R67: module, tool_mode, jettison and tractor, and the ping."""

    def made(self, knob, presses, cfg=None):
        t = Tool(knob)
        got = []
        for device, button in presses:
            got += t.tap(button, device, settings=cfg)
            got += t.ticks(30, settings=cfg)
        return [c.why for c in got if c.rank == effects.EVENT]

    def test_R67_each_press_in_each_knob_place(self):
        cfg = tl.cfg(tractor=(True, 100))
        expect = {"module": {MINE}, "tool mode 24": {MINE, SALV}, "tool mode 11": {SALV},
                  "tractor throw": {SALV}}
        for knob in KNOBS:
            for button in (12, 13, 14):
                self.assertEqual(self.made(knob, [("ab6", button)], cfg),
                                 ["module"] if knob == MINE else [], (knob, button))
            self.assertEqual(self.made(knob, [("ab6", 24)], cfg),
                             ["tool mode"] if knob in expect["tool mode 24"] else [], knob)
            self.assertEqual(self.made(knob, [("ab6", 11)], cfg),
                             ["tool mode"] if knob in expect["tool mode 11"] else [], knob)
            got = self.made(knob, [("ab6", 2)], cfg)
            self.assertEqual("tractor throw" in got, knob == SALV, knob)

    def test_R67_tractor_silent_by_default_and_js1_2_in_missile_mode_stays_missile_launch(self):
        from scffb.settings import DEFAULTS
        self.assertEqual(self.made(SALV, [("ab6", 2)], DEFAULTS), [])
        self.assertEqual(self.made(SALV, [("ab6", 2)], tl.cfg(tractor=(True, 100))),
                         ["tractor throw"])
        t = Tool(2)                                                   # missiles
        got = t.tap(2, settings=tl.cfg(tractor=(True, 100)))
        self.assertEqual(whys(got), ["missile launch"])

    def test_R67_jettison_on_the_tick_the_hold_reaches_0_25_s_once(self):
        t = Tool()
        self.assertEqual(whys(t.hold(5, 1, "mtq")), [])               # 0.20 s at its last read
        t = Tool()
        got = t.tick(mtq_pressed=(1,), mtq_held={1})
        got += t.ticks(4, mtq_held={1})
        self.assertEqual(whys(got), [])
        at = t.t
        got = t.tick(mtq_held={1})                                    # 0.25 s
        self.assertEqual(whys(got), ["jettison"], at)
        self.assertEqual(whys(t.ticks(60, mtq_held={1})), [])         # once a hold
        t.tick()
        self.assertEqual(whys(t.hold(8, 1, "mtq")), ["jettison"])     # the next hold
        for knob in (1, 2, 3, 5, None):
            self.assertEqual(whys(Tool(knob).hold(10, 1, "mtq")), [], knob)

    def test_R67_jettison_never_counts_a_hold_from_before_live_or_a_stalled_clock(self):
        t = Tool()
        t.tick(mtq_pressed=(1,), mtq_held={1}, live=False)
        self.assertEqual(whys(t.ticks(20, mtq_held={1})), [])
        t = Tool()                                                    # attack 6: a stall
        t.tick(mtq_pressed=(1,), mtq_held={1})
        t.t = round(t.t + 1.0, 9)
        self.assertEqual(whys(t.tick(mtq_held={1})), ["jettison"])
        self.assertEqual(whys(t.ticks(10, mtq_held={1})), [])

    def test_R67_the_ping_at_its_release_in_every_knob_place(self):
        for knob in KNOBS:
            t = Tool(knob)
            self.assertEqual(whys(t.tick(pressed=(20,), held={20})), [], knob)
            self.assertEqual(whys(t.ticks(10, held={20})), [], knob)
            self.assertEqual(whys(t.tick()), ["ping"], knob)
            self.assertEqual(whys(t.tap(20)), [], knob)               # inside its 1.0 s gap
            t.ticks(20)                                               # 1.0 s on
            self.assertEqual(whys(t.tap(20)), ["ping"], knob)         # inside one read
            self.assertEqual(whys(t.ticks(5)), [], knob)

    def test_R67_the_ping_never_from_a_press_made_while_not_live_or_ab6_lost(self):
        t = Tool(1)
        t.tick(pressed=(20,), held={20}, live=False)
        t.ticks(5, held={20})
        self.assertEqual(whys(t.tick()), [])
        t.tick(pressed=(20,), held={20})
        t.tick(ab6=False)
        self.assertEqual(whys(t.tick()), [])
        t.tick(pressed=(20,), held={20})
        self.assertEqual(whys(t.tick(live=False)), [])
        self.assertEqual(whys(t.tick()), [])

    def test_R67_never_in_the_settle_window(self):
        cfg = tl.cfg(tractor=(True, 100))
        for knob, device, button in ((MINE, "ab6", 12), (MINE, "ab6", 24), (SALV, "ab6", 11),
                                     (SALV, "ab6", 2), (1, "ab6", 20)):
            t = Tool(knob)
            got = t.tick(entity_changed=True, settings=cfg, **Tool._press(device, button, False))
            got += t.ticks(3, settings=cfg)
            self.assertEqual(whys(got), [], (knob, button))
        t = Tool()
        t.tick(mtq_pressed=(1,), mtq_held={1}, entity_changed=True)
        self.assertEqual(whys(t.ticks(30, mtq_held={1})), [])         # reached 0.25 inside it


class ThroughTheGovernor(unittest.TestCase):
    """R65 and R68 through the real governor: `now` and `live` handed on; never a force from a
    press outside the gate; a hum cannot outlive its device; the per-axis sum holds."""

    @staticmethod
    def stream(seconds, **values):
        values.setdefault("speed_mps", 0.0)
        return fx.inputs(seconds, lambda t: dict(values))

    def test_R69_the_governor_passes_now_and_live(self):
        seen = []

        def spy(rig, knob, inputs, state, settings=None, now=None, live=True):
            seen.append((now, live))
            return []
        clock = tl.Clock(5.0)
        from scffb import base
        fake = base.FakeBase(clock)
        fake.open()
        gov = governor.Governor(fake, clock, rig_wanted=spy)
        i = fx.seated(1, 5.0)
        gov.tick(i, 0.0, tl.ON)
        clock.set(5.05)
        gov.tick(i, 0.05, tl.ON._replace(front=False))
        clock.set(5.1)
        gov.tick(i, 0.1, tl.ON, tl.cfg(enabled=False))
        clock.set(5.15)
        gov.tick(i, 1.0, tl.ON)                                       # stale
        self.assertEqual(seen, [(5.0, True), (5.05, False), (5.1, False), (5.15, False)])

    def test_R68_a_press_outside_the_gate_is_not_counted_and_makes_no_force(self):
        """R94 (V5): one tap alone, so a press counted while not live would turn the belief on
        (a tap and then a hold, as before, flipped it twice and could not fail)."""
        rig_at = fx.presses([("ab6", 1, 1.0, 1.1)])
        stream = self.stream(4.0)
        for name, kw in (("front", dict(flags=tl.ON._replace(front=False))),
                         ("enabled", dict(cfg=tl.cfg(enabled=False)))):
            run = fx.drive(stream, rig_at=rig_at, knob_at=lambda t: 20, **kw)
            self.assertEqual(tl.sends(run.base), [], name)
            self.assertFalse(run.governor.effects_state.tools["beliefs"]["laser"], name)
        for key in ("seated", "pilot"):
            values = {"locomotion": "STANDING"} if key == "seated" else {"crew_role": "GUNNER"}
            run = fx.drive(self.stream(4.0, **values), rig_at=rig_at, knob_at=lambda t: 20)
            self.assertEqual(tl.sends(run.base), [], key)
            self.assertFalse(run.governor.effects_state.tools["beliefs"]["laser"], key)
        hole = fx.inputs(4.0, lambda t: None if 0.5 < t < 3.0 else {"speed_mps": 0.0})
        run = fx.drive(hole, rig_at=rig_at, knob_at=lambda t: 20)     # stale through both
        self.assertFalse(run.governor.effects_state.tools["beliefs"]["laser"])
        self.assertEqual(fx.slot_sends(run, 18), [])

    def test_R65_the_laser_hums_through_the_governor_on_x_at_its_size(self):
        run = fx.drive(self.stream(3.0), rig_at=fx.presses([("ab6", 1, 1.0, 1.1)],
                                                            at=lambda t: {"flaps": 0.4}),
                       knob_at=lambda t: 20)
        hum = fx.slot_sends(run, 18)
        self.assertTrue(hum)
        self.assertTrue(all(c.t >= 1.0 - 1e-9 for c in hum))
        self.assertEqual({c.args[1:5] for c in hum}, {("sine", "x", SIZE, 40)})

    def test_T1082_the_ships_word_through_the_governor(self):
        """The knob on 5 throughout, the ship in MINING: slot 18 (laser) plays, slot 19 (beam) never."""
        run = fx.drive(self.stream(3.0, op_mode="MINING"), rig_at=fx.presses([("ab6", 1, 1.0, 1.1)]),
                       knob_at=lambda t: 21)
        self.assertTrue(fx.slot_sends(run, effects.SLOT["laser"]))
        self.assertEqual(fx.slot_sends(run, effects.SLOT["beam"]), [])

    def test_R68_the_ab6_lost_with_laser_on_ends_the_hum_within_max_life(self):
        lost = 2.0
        rig_at = fx.presses([("ab6", 1, 1.0, 1.1)], at=lambda t: {"ab6": t < lost})
        run = fx.drive(self.stream(3.5), rig_at=rig_at, knob_at=lambda t: 20)
        hum = fx.slot_sends(run, 18)
        self.assertTrue(hum)
        self.assertTrue(all(c.t < lost + 1e-9 for c in hum))
        self.assertNotIn(18, run.base.live(lost + limits.MAX_LIFE_MS / 1000.0))
        self.assertFalse(run.governor.effects_state.tools["beliefs"]["laser"])

    def test_13_10_4_a_zap_takes_x_first_and_the_sum_holds_with_thrust(self):
        rig_at = fx.presses([("ab6", 1, 1.0, 1.1), ("ab6", 12, 2.0, 2.1)])
        run = fx.drive(self.stream(4.0, g_force=9.0), rig_at=rig_at, knob_at=lambda t: 20)
        zaps = fx.slot_sends(run, 20)
        self.assertEqual(len(zaps), 1)
        self.assertEqual(zaps[0].args[1:], ("square", "x", SIZE, 30, 90))
        for now, _r, _i in run.results:
            self.assertLessEqual(run.base.live_sum("x", now), limits.HARD_CAP_PCT + 1e-9, now)
            self.assertLessEqual(run.base.live_sum("y", now), limits.HARD_CAP_PCT + 1e-9, now)
        self.assertTrue(fx.slot_sends(run, 18))


if __name__ == "__main__":
    unittest.main()
