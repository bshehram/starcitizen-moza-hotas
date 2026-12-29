"""Plan T1220, stage S3, part A: the six fire toggles and the jettison follow the activation mode their
binding has in the game (`bindings.modes`, `effects.set_modes`, `State.modes`; R-A1 to R-A6). Invented
ticks through `test_effects_tools.Tool`, and invented profiles through the whole service with a stand-in
backend and a FakeBase: no device, no base and no real profile is opened."""
import copy
import unittest

import scffb_testlib as tl
import test_buttons                  # by its name: its classes imported here would run twice
from test_bindings import AB6, AB9, MTQ, product
from test_buttons import LASER, PING
from test_effects_tools import MINE, SALV, TICK, Tool, whys
from test_service import bit
from scffb import bindings, effects, sources

# Plan section 5.5, written out: a changed word of the code's own table fails a test here.
USERS_MODES = {"laser": "smart_toggle", "focused": "smart_toggle", "left": "press", "right": "press",
               "disintegrate": "smart_toggle", "fracture": "smart_toggle", "jettison": "delayed_press"}
FLIPS = ("press", "tap", "double_tap", "delayed_press")
TIMED = ("smart_toggle", None, "zzz", "", "hold_toggle", "PRESS")      # today's rule 6: none of them is another rule
# Each belief: its button on the user's rig, and the knob it needs.
BELIEFS = {"laser": ("ab6", 1, MINE), "focused": ("ab6", 1, SALV), "left": ("mtq", 2, SALV),
           "right": ("mtq", 3, SALV), "disintegrate": ("ab6", 10, SALV), "fracture": ("ab6", 8, SALV)}
LEFT = ("spaceship_salvage", "v_salvage_toggle_fire_left")


def with_modes(knob, **words):
    t = Tool(knob)
    if effects.set_modes(t.state, dict(USERS_MODES, **words)) is not True:
        raise AssertionError("the modes were refused")
    return t


def press(device, button, changes=False):
    mtq = "mtq_" if device == "mtq" else ""
    kw = {mtq + "pressed": (button,), mtq + "held": {button}}
    return dict(kw, **{device + "_changes": ((button, 1),)}) if changes else kw


def held(device, button, changes=False):
    kw = {("mtq_" if device == "mtq" else "") + "held": {button}}
    return dict(kw, **{device + "_changes": ()}) if changes else kw


def let_go(device, button, changes=False):
    return {device + "_changes": ((button, 0),)} if changes else {}


def pulse(t, reads, device, button, changes=False):
    """A press held for `reads` reads, then the read it is let go in: what each tick played."""
    out = [t.tick(**press(device, button, changes))]
    out += [t.tick(**held(device, button, changes)) for _ in range(reads - 1)]
    return out + [t.tick(**let_go(device, button, changes))]


def timed(t, hold, phase, device, button):
    """A press `phase` s before the read that sees it, held `hold` s, timed by the changes' ages."""
    ages = device + "_ages"
    t.tick(**press(device, button, True), **{ages: (phase,)})
    left = hold - phase
    while left > TICK + 1e-9:
        t.tick(**held(device, button, True), **{ages: ()})
        left -= TICK
    t.tick(**let_go(device, button, True), **{ages: (TICK - left,)})
    t.tick(**{device + "_changes": (), ages: ()})
    return t


class TheModes(unittest.TestCase):
    """R-A1 and R-A6: the built-in modes, what a profile gives, and what a change of them forgets."""

    def test_R_A1_the_built_in_modes_are_the_users_profile_s(self):
        profile = bindings.read(tl.FFB.parent / "MOZA.xml")
        lines = bindings.derive(profile, sources.slots_for("AB6"))[1]
        self.assertEqual(bindings.modes(lines), USERS_MODES)
        self.assertEqual(effects.BUILTIN_MODES, USERS_MODES)
        self.assertEqual(effects.State().modes, effects.BUILTIN_MODES)

    def test_R_A1_the_two_lists_name_the_same_roles_each_of_one_action(self):
        self.assertEqual(set(bindings.MODE_ROLES), set(effects.MODE_ROLES))
        self.assertEqual((len(bindings.MODE_ROLES), len(effects.MODE_ROLES)), (7, 7))
        self.assertEqual({role: len(bindings.ACTIONS[role]) for role in bindings.MODE_ROLES},
                         dict.fromkeys(bindings.MODE_ROLES, 1))
        self.assertEqual(effects.FLIP_MODES, FLIPS)

    def test_a_role_with_no_line_has_no_mode(self):
        self.assertEqual(bindings.modes(()), dict.fromkeys(bindings.MODE_ROLES))
        line = bindings.Line("left", *LEFT, "bindings", 2, 2, bindings.FOLLOWED, "hold")
        other = line._replace(role="ping", mode="press")
        self.assertEqual(bindings.modes((other, line)), dict(dict.fromkeys(bindings.MODE_ROLES), left="hold"))

    def test_R_A6_modes_of_another_shape_are_refused_and_the_ones_in_force_stay(self):
        missing = {r: w for r, w in USERS_MODES.items() if r != "left"}
        bad = {"None": None, "a list": list(USERS_MODES.items()), "empty": {}, "a role missing": missing,
               "a role more": dict(USERS_MODES, ping="hold"), "another name": dict(missing, links="press"),
               "a value of 3": dict(USERS_MODES, left=3), "a value True": dict(USERS_MODES, left=True),
               "bytes": dict(USERS_MODES, left=b"press"), "a tuple": dict(USERS_MODES, left=("press",))}
        for name, modes in bad.items():
            t = Tool(MINE)
            t.tap(1)
            self.assertIs(effects.set_modes(t.state, modes), False, name)
            self.assertEqual((t.state.modes, t.on()), (USERS_MODES, True), name)

    def test_modes_taken_are_a_copy(self):
        state, mine = effects.State(), dict(USERS_MODES, left=None)
        self.assertIs(effects.set_modes(state, mine), True)
        mine["left"] = "hold"
        self.assertIsNone(state.modes["left"])
        self.assertEqual((effects.State().modes, effects.BUILTIN_MODES), (USERS_MODES, USERS_MODES))

    def test_R_A6_the_same_modes_again_change_nothing_under_way(self):
        t = Tool(MINE)
        t.tick(held={1, 20}, pressed=(1, 20), mtq_held={1}, mtq_pressed=(1,))
        before = copy.deepcopy(vars(t.state))
        self.assertTrue(t.on() and before["tool_hold"] and before["jettison_since"] is not None)
        self.assertIs(effects.set_modes(t.state, dict(USERS_MODES)), True)
        self.assertEqual(vars(t.state), before)

    def test_R_A6_a_changed_word_ends_that_belief_and_no_other(self):
        for name, (device, button, _knob) in BELIEFS.items():
            if name == "laser":
                continue
            t = Tool(SALV)
            for other, (d, b, _k) in BELIEFS.items():
                if other != "laser":
                    t.tap(b, d)
            effects.set_modes(t.state, dict(USERS_MODES, **{name: "hold"}))
            self.assertEqual({n: (t.on(n), t.why(n)) for n in BELIEFS if n != "laser"},
                             {n: (False, "lost") if n == name else (True, "press") for n in BELIEFS if n != "laser"})
        t = Tool(MINE)
        t.tick(**press("ab6", 1))
        effects.set_modes(t.state, dict(USERS_MODES, laser="press"))
        self.assertEqual((t.on(), t.why(), t.state.tool_hold), (False, "lost", {}))

    def test_R_A6_a_changed_word_forgets_a_jettison_s_hold_and_only_its_own(self):
        t = Tool(MINE)
        t.tick(**press("mtq", 1))
        t.ticks(2, **held("mtq", 1))
        effects.set_modes(t.state, dict(USERS_MODES, left="tap"))       # another role's: the hold runs on
        self.assertEqual(whys(t.ticks(3, **held("mtq", 1))), ["jettison"])
        t = Tool(MINE)
        t.tick(**press("mtq", 1))
        t.ticks(2, **held("mtq", 1))
        for word in ("press", "delayed_press"):
            effects.set_modes(t.state, dict(USERS_MODES, jettison=word))
            self.assertIsNone(t.state.jettison_since)
            self.assertEqual(whys(t.ticks(8, **held("mtq", 1))), [], word)

    def test_a_state_given_only_a_map_keeps_the_built_in_modes(self):
        state = effects.State()
        effects.set_buttons(state, dict(bindings.EMPTY, laser=(("ab6", 3),)))
        self.assertEqual(state.modes, USERS_MODES)


class Flips(unittest.TestCase):
    """R-A2: under `press`, `tap`, `double_tap` and `delayed_press` a press flips, and no release ends it."""

    def test_R_A2_a_long_hold_leaves_it_on_and_the_next_press_turns_it_off(self):
        for name, (device, button, knob) in BELIEFS.items():
            for word in FLIPS:
                for changes in (False, True):
                    t = with_modes(knob, **{name: word})
                    at = (name, word, changes)
                    out = pulse(t, 10, device, button, changes)
                    self.assertEqual((t.on(name), t.why(name), t.state.tool_hold), (True, "press", {}), at)
                    self.assertEqual([len(o) for o in out], [1] * 11, at)            # it hums on every tick
                    out = pulse(t, 10, device, button, changes)
                    self.assertEqual((t.on(name), t.why(name), t.state.tool_hold), (False, "press", {}), at)
                    self.assertEqual([len(o) for o in out], [0] * 11, at)

    def test_R_A2_by_the_rig_s_own_times_too(self):
        for word in FLIPS:
            t = timed(with_modes(SALV, left=word), 0.713, 0.02, "mtq", 2)
            self.assertEqual((t.on("left"), t.why("left")), (True, "press"), word)

    def test_a_release_and_a_new_press_in_one_read_flip_once(self):
        t = with_modes(MINE, laser="press")
        t.tick(**press("ab6", 1, True))
        t.ticks(7, **held("ab6", 1, True))
        t.tick(pressed=(1,), held={1}, ab6_changes=((1, 0), (1, 1)))
        self.assertEqual((t.on(), t.why()), (False, "press"))

    def test_the_other_rules_still_end_it(self):
        t = with_modes(MINE, laser="press")
        t.tap(1)
        t.tap(24)
        self.assertEqual((t.on(), t.why()), (False, "type"))
        t.tap(1)
        t.tick(knob=2)
        self.assertEqual((t.on(), t.why()), (False, "mode"))
        s = with_modes(SALV, left="press")
        s.tap(2, "mtq")
        s.ticks(60, speed_mps=90.0)
        self.assertEqual((s.on("left"), s.why("left")), (False, "speed"))
        s.tap(2, "mtq")
        s.tick(mtq=False)
        self.assertEqual((s.on("left"), s.why("left")), (False, "lost"))


class Holds(unittest.TestCase):
    """R-A3: under `hold` it is on from its press to its button's release, whatever the length."""

    def test_R_A3_on_at_the_press_and_off_at_the_release_whatever_the_length(self):
        for name, (device, button, knob) in BELIEFS.items():
            for changes in (False, True):
                for reads in (1, 2, 10):
                    t = with_modes(knob, **{name: "hold"})
                    at = (name, changes, reads)
                    for again in range(2):                             # and the next hold the same
                        out = pulse(t, reads, device, button, changes)
                        self.assertEqual([len(o) for o in out], [1] * reads + [0], at)
                        self.assertEqual((t.on(name), t.why(name), t.state.tool_hold), (False, "release", {}), at)
                    self.assertEqual([(on, why) for _t, n, on, why in t.log if n == name],
                                     [(True, "press"), (False, "release")] * 2, at)

    def test_R_A3_by_the_rig_s_own_times_too(self):
        for length in (0.06, 0.15, 0.713):
            t = timed(with_modes(MINE, laser="hold"), length, 0.02, "ab6", 1)
            self.assertEqual((t.on(), t.why()), (False, "release"), length)

    def test_a_release_and_a_new_press_in_one_read_in_their_order(self):
        t = with_modes(MINE, laser="hold")
        t.tick(**press("ab6", 1, True))
        t.tick(pressed=(1,), held={1}, ab6_changes=((1, 0), (1, 1)))
        self.assertEqual((t.on(), t.why()), (True, "press"))
        self.assertEqual([on for _t, n, on, _w in t.log], [True])     # the read's end is what plays
        t.tick(pressed=(1,), held={1})                                # by the masks: the release was never seen
        self.assertTrue(t.on())
        t.tick()
        self.assertEqual((t.on(), t.why()), (False, "release"))

    def test_its_release_is_read_at_its_place_among_the_changes_and_it_never_has_rule_6_s_hold(self):
        for changes, why in ((((1, 0), (24, 1)), "release"), (((24, 1), (1, 0)), "type")):
            t = with_modes(MINE, laser="hold")
            t.tick(**press("ab6", 1, True))
            self.assertEqual((t.on(), t.state.tool_hold), (True, {}))
            t.tick(pressed=(24,), held={24}, ab6_changes=changes)
            self.assertEqual((t.on(), t.why()), (False, why))

    def test_a_press_and_its_release_inside_one_read_leave_it_off(self):
        for changes in (None, ((1, 1), (1, 0))):
            t = with_modes(MINE, laser="hold")
            self.assertEqual(whys(t.tick(pressed=(1,), held=(), ab6_changes=changes)), [])
            self.assertFalse(t.on())

    def test_a_release_seen_while_not_live_ends_it_at_the_first_live_tick(self):
        t = with_modes(MINE, laser="hold")
        t.tick(**press("ab6", 1))
        t.ticks(3, live=False, **held("ab6", 1))
        self.assertTrue(t.on())
        t.tick(**held("ab6", 1))
        self.assertTrue(t.on())
        t.ticks(3, live=False)
        self.assertTrue(t.on())
        self.assertEqual(whys(t.tick()), [])
        self.assertEqual((t.on(), t.why()), (False, "release"))

    def test_with_no_clock_too_and_another_button_s_release_is_not_its_own(self):
        t = with_modes(MINE, laser="hold")
        t.tick(now=False, **press("ab6", 1))
        t.tick(now=False, held={1}, ab6_changes=((9, 0),))
        self.assertTrue(t.on())
        t.tick(now=False)
        self.assertEqual((t.on(), t.why()), (False, "release"))

    def test_the_other_rules_still_end_it_and_a_hold_does_not_bring_it_back(self):
        t = with_modes(MINE, laser="hold")
        t.tick(**press("ab6", 1))
        t.tick(held={1, 24}, pressed=(24,))
        self.assertEqual((t.on(), t.why()), (False, "type"))
        t.ticks(5, **held("ab6", 1))
        self.assertFalse(t.on())


class SmartToggle(unittest.TestCase):
    """R-A4: under `smart_toggle`, no mode and any other word, rule 6 to the letter."""

    def test_R_A4_the_table_of_rule_6_on_the_laser_and_on_left(self):
        for word in TIMED:
            for name in ("laser", "left"):
                device, button, knob = BELIEFS[name]
                for phase in (0.0, 0.01, 0.025, 0.049):
                    for hold, on, why in ((0.150, True, "press"), (0.211, True, "press"), (0.245, True, "press"),
                                          (0.255, False, "release"), (0.265, False, "release"),
                                          (0.300, False, "release"), (0.349, False, "release"),
                                          (0.713, False, "release")):
                        t = timed(with_modes(knob, **{name: word}), hold, phase, device, button)
                        self.assertEqual((t.on(name), t.why(name)), (on, why), (word, name, hold, phase))

    def test_R_A4_by_the_tick_clock_a_tap_latches_and_a_hold_ends_at_its_release(self):
        for word in TIMED:
            for name, (device, button, knob) in BELIEFS.items():
                for reads, on, why in ((5, True, "press"), (6, False, "release"), (10, False, "release")):
                    t = with_modes(knob, **{name: word})
                    pulse(t, reads, device, button)
                    self.assertEqual((t.on(name), t.why(name)), (on, why), (word, name, reads))

    def test_R_A4_a_release_and_a_new_press_in_one_read_through_the_mtq(self):
        """What `test_R65_rule_6_reads_a_release_...` showed on `left` until the user's A2 followed its
        press mode (D2): the MTQ's changes, in their order."""
        for word in TIMED:
            s = with_modes(SALV, left=word)
            s.tick(**press("mtq", 2, True))
            s.ticks(7, **held("mtq", 2, True))
            s.tick(mtq_pressed=(2,), mtq_held={2}, mtq_changes=((2, 0), (2, 1)))
            self.assertEqual((s.on("left"), s.why("left")), (True, "press"), word)


class Jettison(unittest.TestCase):
    """R-A5. Under `delayed_press` today's rule, which `test_effects_tools` holds unchanged."""

    def test_R_A5_at_the_press_in_mining_once_a_press(self):
        for word in ("press", "hold", None, "tap", "smart_toggle", "zzz"):
            for changes in (False, True):
                t = with_modes(MINE, jettison=word)
                out = [whys(o) for o in pulse(t, 30, "mtq", 1, changes)]
                self.assertEqual(out, [["jettison"]] + [[]] * 30, (word, changes))
                self.assertEqual((t.state.jettison_since, t.state.jettison_done), (None, False))
                self.assertEqual(whys(t.tap(1, "mtq")), ["jettison"], word)      # inside one read, too

    def test_R_A5_never_in_another_mode_nor_from_a_hold_that_was_there(self):
        for word in ("press", "hold", None):
            for knob in (1, 2, 3, SALV, None):
                t = with_modes(knob, jettison=word)
                self.assertEqual(sum(pulse(t, 10, "mtq", 1), []), [], (word, knob))
            t = with_modes(SALV, jettison=word)
            t.tick(**press("mtq", 1))
            self.assertEqual(whys(t.ticks(10, knob=MINE, **held("mtq", 1))), [], word)
            t = with_modes(MINE, jettison=word)
            self.assertEqual(whys(t.tick(live=False, **press("mtq", 1)) + t.ticks(10, **held("mtq", 1))), [], word)

    def test_R_A5_it_needs_no_clock_and_a_button(self):
        t = with_modes(MINE, jettison="press")
        self.assertEqual(whys(t.tick(now=False, **press("mtq", 1))), ["jettison"])
        t = with_modes(MINE, jettison="press")
        effects.set_buttons(t.state, dict(effects.BUILTIN, jettison=()))
        self.assertEqual(sum(pulse(t, 10, "mtq", 1), []), [])

    def test_R_A5_a_delayed_press_is_the_hold_s_quarter_second(self):
        t = with_modes(MINE, jettison="delayed_press")
        out = [whys(o) for o in pulse(t, 8, "mtq", 1)]
        self.assertEqual(out, [[]] * 5 + [["jettison"]] + [[]] * 3)


class InService(test_buttons.Folder):
    """R-A6: the service hands the modes of the bindings with the bindings' map, else the built-in ones."""
    make, fly = test_buttons.InTheService.make, test_buttons.InTheService.fly
    MINING = dict(operator_mode="MINING", warn_qdrv="OFF", power_engines=True, power_weapons=True)
    LASER_SLOT = 18

    def hums_after(self, h, name, button, seconds):
        """Whether the laser hums a while after a hold of `seconds` of the base's `button`."""
        h.backend.masks[name] = bit(button)
        self.fly(h, seconds)
        self.assertIn(self.LASER_SLOT, h.fake.live())
        h.backend.masks[name] = 0
        self.fly(h, 0.5)
        return self.LASER_SLOT in h.fake.live()

    def test_R_A6_a_laser_on_press_hums_on_after_a_long_hold(self):
        for word, on in (("press", True), ("hold", False), ("smart_toggle", False), (None, False)):
            bind = (LASER, "js1_button3") if word is None else (LASER, "js1_button3", word)
            self.write({1: product(AB9)}, [bind])
            h = self.make({"ab9": 0}, snap=self.MINING)
            self.fly(h, 1.0)
            self.assertEqual(h.svc.effects_state.modes, dict(self.stock(), laser=word or "smart_toggle"))
            self.assertIs(self.hums_after(h, "ab9", 3, 1.0), on, word)

    @staticmethod
    def stock():
        return dict(dict.fromkeys(bindings.MODE_ROLES, "smart_toggle"), jettison="press")

    def test_R_A6_the_built_in_modes_come_with_the_built_in_map(self):
        for sticks in (None, {1: product((0xCAFE, 1))}):               # no file; a file that names no stick of ours
            if sticks is not None:
                self.write(sticks, [(LASER, "js1_button3", "press"), (LEFT, "js1_button4", "hold")])
            h = self.make({"ab6": 0}, profile=sticks is not None, snap=self.MINING)
            self.fly(h, 1.0)
            self.assertEqual((h.svc.buttons_from, h.svc.effects_state.modes), ("built in", USERS_MODES))

    def test_R_A6_no_map_no_bindings_on_an_ab9_the_built_in_modes_and_nothing_follows_them(self):
        h = self.make({"ab9": 0}, profile=False, snap=self.MINING)
        self.fly(h, 1.0)
        self.assertEqual((h.svc.buttons_from, h.svc.effects_state.modes), ("none", USERS_MODES))

    def test_a_profile_loaded_in_mid_session_changes_the_mode_and_a_hum_under_way_ends(self):
        self.write({1: product(AB6), 2: product(MTQ)}, [(LASER, "js1_button1")])
        h = self.make({"ab6": 0, "mtq": 0}, snap=self.MINING)
        self.fly(h, 1.0)
        self.assertTrue(self.hums_after(h, "ab6", 1, 0.1))
        self.write({1: product(AB6), 2: product(MTQ)}, [(LASER, "js1_button1", "press"), (PING, "js1_button20")])
        self.fly(h, sources.BINDINGS_EVERY_S + 0.5)
        self.assertEqual(h.svc.effects_state.modes["laser"], "press")
        self.assertEqual((h.svc.effects_state.tools["beliefs"]["laser"], h.svc.effects_state.tools["why"]["laser"]),
                         (False, "lost"))
        self.assertTrue(self.hums_after(h, "ab6", 1, 1.0))

    def test_the_user_s_own_profile_gives_the_built_in_modes(self):
        self.write_users()
        h = self.make({"ab6": 0, "mtq": 0}, snap=self.MINING)
        self.fly(h, 1.0)
        self.assertEqual((h.svc.buttons_from, h.svc.effects_state.modes), ("bindings", USERS_MODES))


if __name__ == "__main__":
    unittest.main()
