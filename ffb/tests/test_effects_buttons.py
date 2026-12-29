"""Plan T1220, stage S1, part B: the button map (`effects.BUILTIN`, `effects.set_buttons`,
`State.buttons`; R-E1 to R-E4). The nine effects that follow presses, and the fire mode, ask the map in
force which button of which device does each job. Invented ticks only, driven by
`test_effects_tools.Tool`. The AB9 owner's map is the one of plan section 5.2, from his answers."""
import copy
import unittest

import scffb_testlib as tl
import fixtures as fx
from test_effects_tools import MINE, SALV, Tool, whys
from scffb import effects, limits

# Plan section 5.2, written out: a changed number of the code's own map fails a test here.
USER = {"guns1": (("ab6", 1),), "guns2": (("ab6", 6),), "missile": (("ab6", 2),),
        "mode_toggle": (("ab6", 4),), "laser": (("ab6", 1),), "laser_type": (("ab6", 24),),
        "module": (("ab6", 12), ("ab6", 13), ("ab6", 14)), "jettison": (("mtq", 1),),
        "focused": (("ab6", 1),), "left": (("mtq", 2),), "right": (("mtq", 3),),
        "disintegrate": (("ab6", 10),), "fracture": (("ab6", 8),), "structural": (("ab6", 24),),
        "salvage_modifier": (("ab6", 11),), "tractor": (("ab6", 2),), "ping": (("ab6", 20),)}
EMPTY = {role: () for role in USER}
AB9 = dict(EMPTY, guns1=(("ab6", 3),), guns2=(("ab6", 2),), missile=(("ab6", 3),), laser=(("ab6", 3),))
GUNS, MISSILES = 1, 2                           # the knob's places


def tool(knob, mapping=None):
    t = Tool(knob)
    if mapping is not None and not effects.set_buttons(t.state, mapping):
        raise AssertionError("the map was refused")
    return t


class TheMap(unittest.TestCase):
    """R-E1, R-E2, and what a change of the map forgets."""

    def test_R_E1_the_built_in_map_is_the_users_rig_and_a_state_starts_with_it(self):
        self.assertEqual(effects.BUILTIN, USER)
        self.assertEqual(effects.State().buttons, effects.BUILTIN)

    def test_R_E2_a_map_of_another_shape_is_refused_and_the_map_in_force_stays(self):
        def with_(role, value):
            return dict(USER, **{role: value})
        missing = {r: p for r, p in USER.items() if r != "ping"}
        bad = {"None": None, "a list": list(USER.items()), "empty": {}, "a role missing": missing,
               "a role more": with_("horn", ()), "a role by another name": dict(missing, radar=()),
               "pairs None": with_("ping", None), "pairs a list": with_("ping", [("ab6", 20)]),
               "a bare pair": with_("ping", ("ab6", 20)), "a pair a list": with_("ping", (["ab6", 20],)),
               "one word": with_("ping", (("ab6",),)), "three words": with_("ping", (("ab6", 20, 1),)),
               "slot None": with_("ping", ((None, 20),)), "slot a number": with_("ping", ((1, 20),)),
               "button 0": with_("ping", (("ab6", 0),)), "button 129": with_("ping", (("ab6", 129),)),
               "button -1": with_("ping", (("ab6", -1),)), "button True": with_("ping", (("ab6", True),)),
               "button 20.0": with_("ping", (("ab6", 20.0),)), "button '20'": with_("ping", (("ab6", "20"),)),
               "button None": with_("ping", (("ab6", None),)),
               "not sorted": with_("module", (("ab6", 13), ("ab6", 12))),
               "a pair twice": with_("module", (("ab6", 12), ("ab6", 12)))}
        for role in ("laser", "focused", "left", "right", "disintegrate", "fracture", "jettison", "ping"):
            bad["two buttons for " + role] = with_(role, (("ab6", 5), ("ab6", 7)))
        for name, mapping in bad.items():
            state = effects.State()
            self.assertIs(effects.set_buttons(state, mapping), False, name)
            self.assertEqual(state.buttons, USER, name)
            self.assertIs(effects.set_buttons(state, AB9), True)
            self.assertIs(effects.set_buttons(state, mapping), False, name)
            self.assertEqual(state.buttons, AB9, name)

    def test_R_E2_a_map_of_the_shape_is_taken_whatever_slots_it_names(self):
        edges = dict(EMPTY, guns1=(("ab6", 1), ("ab6", 128), ("mtq", 1), ("x1", 3)), ping=(("x2", 128),))
        for mapping in (USER, AB9, EMPTY, edges):
            state = effects.State()
            self.assertIs(effects.set_buttons(state, mapping), True)
            self.assertEqual(state.buttons, mapping)

    def test_a_taken_map_is_a_copy_and_the_built_in_one_never_changes(self):
        state, mine = effects.State(), dict(AB9)
        effects.set_buttons(state, mine)
        mine["ping"] = (("ab6", 9),)
        self.assertEqual(state.buttons, AB9)
        self.assertEqual(effects.State().buttons, USER)
        self.assertEqual(effects.BUILTIN, USER)

    def test_the_same_map_again_changes_nothing_under_way(self):
        """A belief on, its hold running, a ping pressed, a jettison's hold: all of it stays."""
        t = tool(MINE)
        t.tick(held={1, 20}, pressed=(1, 20), mtq_held={1}, mtq_pressed=(1,))
        before = copy.deepcopy({k: v for k, v in vars(t.state).items() if k != "buttons"})
        self.assertTrue(t.on() and before["tool_hold"] and before["ping_armed"]
                        and before["jettison_since"] is not None)
        self.assertIs(effects.set_buttons(t.state, dict(USER)), True)
        self.assertEqual({k: v for k, v in vars(t.state).items() if k != "buttons"}, before)

    def test_a_map_that_moves_a_role_forgets_only_what_was_under_way_on_it(self):
        """The laser hums, then its button moves or goes: the hum ends (`lost`), since no press could
        end it any more. With another role moved it hums on."""
        for change in (dict(USER, laser=()), dict(USER, laser=(("ab6", 5),))):
            t = tool(MINE)
            self.assertEqual(whys(t.tap(1)), ["laser"])
            self.assertTrue(effects.set_buttons(t.state, change))
            self.assertEqual((t.on(), t.why()), (False, "lost"))
            self.assertEqual(whys(t.ticks(3)), [])
        t = tool(MINE)
        t.tap(1)
        effects.set_buttons(t.state, dict(USER, ping=(), jettison=(), left=()))
        self.assertEqual((t.on(), t.why()), (True, "press"))
        self.assertEqual(whys(t.tick()), ["laser"])

    def test_a_ping_or_a_jettison_under_way_on_a_moved_button_never_plays(self):
        t = tool(MINE)
        t.tick(held={20}, pressed=(20,), mtq_held={1}, mtq_pressed=(1,))
        effects.set_buttons(t.state, dict(USER, ping=(("ab6", 9),), jettison=(("mtq", 9),)))
        got = t.ticks(8, held={9}, mtq_held={9})            # both new buttons held, neither pressed
        self.assertEqual(whys(got + t.tick()), [])


class Gunfire(unittest.TestCase):
    """R-E3, and gunfire at both cadences on the AB9 owner's buttons (3 group 1, 2 group 2)."""

    def shots(self, mapping, knob=GUNS, **kw):
        return [(c.why, c.period_ms) for c in tool(knob, mapping).tick(**kw) if c.effect == "gunfire"]

    def test_R_E3_group_2_alone_plays_at_its_cadence(self):
        for mapping, button in ((AB9, 2), (USER, 6)):
            self.assertEqual(self.shots(mapping, held={button}), [("gunfire 2", 60)], button)

    def test_group_1_alone_plays_the_first_cadence_both_the_second(self):
        for mapping, one, two in ((AB9, 3, 2), (USER, 1, 6)):
            self.assertEqual(self.shots(mapping, held={one}), [("gunfire", 100)])
            self.assertEqual(self.shots(mapping, held={one, two}), [("gunfire 2", 60)])
            self.assertEqual(self.shots(mapping, held=()), [])

    def test_R_E3_under_gunfires_other_conditions(self):
        for held in ({2}, {3}):
            for bad in (dict(master="NAV"), dict(master=None), dict(power_weapons=False),
                        dict(power_weapons=None), dict(weapons_ready=False), dict(weapons_ready=None),
                        dict(settings=tl.cfg(gunfire=(False, 100))), dict(ab6=False)):
                self.assertEqual(self.shots(AB9, held=held, **bad), [], (held, bad))
            for knob in (MISSILES, 3, MINE, SALV, None):
                self.assertEqual(self.shots(AB9, knob, held=held), [], (held, knob))

    def test_the_built_in_numbers_fire_nothing_under_another_map(self):
        self.assertEqual(self.shots(AB9, held={1, 6}), [])
        self.assertEqual(self.shots(AB9, mtq_held={2, 3}), [])      # the MTQ's 2 and 3 are not the base's

    def test_any_button_of_a_group_on_any_device_fires_it(self):
        mapping = dict(EMPTY, guns1=(("ab6", 5), ("ab6", 9), ("mtq", 7)), guns2=(("mtq", 8),))
        for kw in (dict(held={5}), dict(held={9}), dict(mtq_held={7}), dict(mtq_held={7}, ab6=False)):
            self.assertEqual(self.shots(mapping, **kw), [("gunfire", 100)], kw)
        for kw in (dict(mtq_held={8}), dict(held={5}, mtq_held={8})):
            self.assertEqual(self.shots(mapping, **kw), [("gunfire 2", 60)], kw)
        self.assertEqual(self.shots(mapping, held={7, 8}, mtq_held={5, 9}), [])

    def test_R_E3_through_the_governor_group_2_alone_at_the_effects_size(self):
        state = effects.State()
        effects.set_buttons(state, AB9)
        run = fx.drive(fx.inputs(2.0, lambda t: {}), rig_at=lambda t: fx.rig(held={2}), state=state)
        gun = fx.slot_sends(run, effects.SLOT["gunfire"])
        self.assertTrue(gun)
        self.assertEqual({c.args[1:] for c in gun}, {("square", "y", tl.SIZE, 60, limits.MAX_LIFE_MS)})


class LaunchAndFireMode(unittest.TestCase):
    def test_the_ab9_owners_launch_button_thumps_in_missiles_mode_only(self):
        t = tool(MISSILES, AB9)
        self.assertEqual(whys(t.tap(3)), ["missile launch"])
        self.assertEqual(whys(t.tick(held={3})), [])                # held on: one thump a press
        self.assertEqual(whys(t.tap(2)), [])                        # the built-in number
        self.assertEqual(whys(t.tap(3, "mtq")), [])                 # that number on the other device
        self.assertEqual(whys(t.tap(3, entity_changed=True)), [])   # the settle window
        for word, want in (("MISSILE", ["missile launch"]), ("COMBAT", []), ("MINING", ["laser"])):
            self.assertEqual(whys(tool(None, AB9).tap(3, op_mode=word)), want, word)

    def test_two_launch_buttons_one_thump_a_read(self):
        mapping = dict(EMPTY, missile=(("ab6", 3), ("mtq", 9)))
        for kw in (dict(pressed=(3,)), dict(mtq_pressed=(9,)), dict(pressed=(3,), mtq_pressed=(9,)),
                   dict(mtq_pressed=(9,), ab6=False)):
            self.assertEqual(whys(tool(MISSILES, mapping).tick(**kw)), ["missile launch"], kw)

    def test_each_press_of_a_mode_toggle_button_flips_the_fire_mode(self):
        t = tool(GUNS, dict(EMPTY, mode_toggle=(("mtq", 9),)))
        t.tap(4)                                                    # the built-in number
        t.tap(9)                                                    # that number on the other device
        self.assertEqual(t.state.fire_mode, "guns")
        t.tap(9, "mtq")
        self.assertEqual(t.state.fire_mode, "missiles")
        t.tick(mtq_pressed=(9, 9))
        self.assertEqual(t.state.fire_mode, "missiles")
        t = tool(GUNS, dict(EMPTY, mode_toggle=(("ab6", 9), ("mtq", 9))))
        t.tick(pressed=(9,), mtq_pressed=(9,))                      # one on each: there and back
        self.assertEqual(t.state.fire_mode, "guns")


class Tools(unittest.TestCase):
    """The mining and salvage stand-ins and the ping, on buttons that are not the user's."""

    def test_the_ab9_owners_laser_a_tap_latches_a_hold_ends_at_its_release(self):
        t = tool(MINE, AB9)
        self.assertEqual(whys(t.tap(1)), [])                        # the built-in number
        self.assertEqual(whys(t.tap(3, "mtq")), [])                 # that number on the other device
        self.assertEqual(whys(t.tap(3)), ["laser"])
        self.assertEqual(whys(t.ticks(5)), ["laser"] * 5)
        self.assertEqual(whys(t.tap(3)), [])
        self.assertEqual((t.on(), t.why()), (False, "press"))
        t.hold(10, 3)
        self.assertEqual((t.on(), t.why()), (False, "release"))
        self.assertEqual(whys(tool(SALV, AB9).tap(3)), [])          # Mining only

    def test_the_ab9_owners_laser_by_the_ordered_changes(self):
        t = tool(MINE, AB9)
        t.tick(held={3}, pressed=(3,), ab6_changes=((3, 1),))
        t.ticks(8, held={3}, ab6_changes=())
        self.assertTrue(t.on())
        # Let go after the hold and pressed again, inside one read: off at the release, on at the press.
        t.tick(held={3}, pressed=(3,), ab6_changes=((3, 0), (3, 1)))
        self.assertEqual((t.on(), t.why()), (True, "press"))
        t.tick(ab6_changes=((3, 0),))                               # a short hold: latched
        self.assertTrue(t.on())

    def test_rule_3_asks_about_the_beliefs_own_device(self):
        """Left on the base and focused on the MTQ, the user's the other way round: each is lost with
        its own device and no other."""
        mapping = dict(EMPTY, left=(("ab6", 5),), focused=(("mtq", 6),))
        for lost, stays, gone in (("ab6", "focused", "left"), ("mtq", "left", "focused")):
            t = tool(SALV, mapping)
            t.tick(pressed=(5,), mtq_pressed=(6,))
            self.assertTrue(t.on("left") and t.on("focused"))
            t.tick(**{lost: False})
            self.assertEqual((t.on(stays), t.on(gone), t.why(gone)), (True, False, "lost"), lost)

    def test_rule_5_and_tool_mode_take_the_laser_type_in_mining_and_the_other_two_in_salvage(self):
        mapping = dict(EMPTY, laser=(("ab6", 3),), laser_type=(("mtq", 30),), structural=(("ab6", 31),),
                       salvage_modifier=(("ab6", 32), ("mtq", 33)))
        t = tool(MINE, mapping)
        t.tap(3)
        self.assertEqual(whys(t.tap(24)), ["laser"])                # the built-in number
        self.assertEqual(whys(t.tick(pressed=(31, 32), mtq_pressed=(33,))), ["laser"])    # Salvage's
        self.assertEqual(whys(t.tap(30, "mtq")), ["tool mode"])
        self.assertEqual((t.on(), t.why()), (False, "type"))
        for button, device, want in ((31, "ab6", ["tool mode"]), (32, "ab6", ["tool mode"]),
                                     (33, "mtq", ["tool mode"]), (30, "mtq", []), (24, "ab6", []),
                                     (11, "ab6", [])):
            self.assertEqual(whys(tool(SALV, mapping).tap(button, device)), want, (device, button))

    def test_module_tractor_ping_jettison_and_the_beams_on_other_buttons(self):
        mapping = dict(EMPTY, module=(("ab6", 40), ("mtq", 41)), tractor=(("mtq", 42),), ping=(("mtq", 43),),
                       jettison=(("ab6", 44),), focused=(("mtq", 45),), fracture=(("mtq", 46),))
        for knob, device, button, want in (
                (MINE, "ab6", 40, ["module"]), (MINE, "mtq", 41, ["module"]), (SALV, "ab6", 40, []),
                (MINE, "mtq", 40, []), (SALV, "mtq", 42, ["tractor throw"]), (MINE, "mtq", 42, []),
                (SALV, "ab6", 42, []), (GUNS, "mtq", 43, ["ping"]), (GUNS, "ab6", 43, []),
                (SALV, "mtq", 45, ["beam scrape"]), (SALV, "mtq", 46, ["beam field"]),
                (MINE, "mtq", 45, []), (SALV, "ab6", 45, [])):
            self.assertEqual(whys(tool(knob, mapping).tap(button, device)), want, (knob, device, button))
        self.assertEqual(whys(tool(MINE, mapping).hold(8, 44)), ["jettison"])
        self.assertEqual(whys(tool(MINE, mapping).hold(3, 44)), [])           # under 0.25 s
        self.assertEqual(whys(tool(SALV, mapping).hold(8, 44)), [])
        for knob in (GUNS, MINE, SALV):                                       # none of the user's own
            t = tool(knob, mapping)
            for role, pairs in USER.items():
                for device, button in pairs:
                    self.assertEqual(whys(t.hold(8, button, device)), [], (knob, role))

    def test_a_ping_held_and_let_go_on_the_mtq_and_lost_with_it(self):
        mapping = dict(EMPTY, ping=(("mtq", 43),))
        t = tool(GUNS, mapping)
        self.assertEqual(whys(t.hold(5, 43, "mtq")), ["ping"])
        t.ticks(25)
        t.tick(mtq_held={43}, mtq_pressed=(43,))
        self.assertEqual(whys(t.tick(mtq=False) + t.tick()), [])
        t.tick(mtq_held={43}, mtq_pressed=(43,))
        self.assertEqual(whys(t.tick(ab6=False)), ["ping"])                   # the base is not asked


# What each role does on the user's own buttons, as the older tests have it: (the knob's place, the
# press, what plays). `mode_toggle` moves the fire mode, not the base.
STEPS = {"guns1": (GUNS, lambda t: t.tick(held={1}), ["gunfire"]),
         "guns2": (GUNS, lambda t: t.tick(held={6}), ["gunfire 2"]),
         "missile": (MISSILES, lambda t: t.tap(2), ["missile launch"]),
         "mode_toggle": (GUNS, lambda t: t.tap(4), []),
         "laser": (MINE, lambda t: t.tap(1), ["laser"]),
         "laser_type": (MINE, lambda t: t.tap(24), ["tool mode"]),
         "module": (MINE, lambda t: t.tap(12) + t.tap(13) + t.tap(14), ["module"] * 3),
         "jettison": (MINE, lambda t: t.hold(8, 1, "mtq"), ["jettison"]),
         "focused": (SALV, lambda t: t.tap(1), ["beam scrape"]),
         "left": (SALV, lambda t: t.tap(2, "mtq"), ["beam scrape"]),
         "right": (SALV, lambda t: t.tap(3, "mtq"), ["beam scrape"]),
         "disintegrate": (SALV, lambda t: t.tap(10), ["beam field"]),
         "fracture": (SALV, lambda t: t.tap(8), ["beam field"]),
         "structural": (SALV, lambda t: t.tap(24), ["tool mode"]),
         "salvage_modifier": (SALV, lambda t: t.tap(11), ["tool mode"]),
         "tractor": (SALV, lambda t: t.tap(2), ["tractor throw"]),
         "ping": (GUNS, lambda t: t.tap(20), ["ping"])}
NINE = {"gunfire", "missile_launch", "ping", "laser", "module", "tool_mode", "jettison", "beam", "tractor"}


def step(role, mapping=None):
    """(what plays, whether the fire mode flipped, the Tool) at the user's own press for the role."""
    knob, press, _want = STEPS[role]
    t = tool(knob, mapping)
    before = t.state.fire_mode
    return press(t), t.state.fire_mode != before, t


class Roles(unittest.TestCase):
    """R-E1 (BUILTIN plays each of the nine) and R-E4 (a role with no pair)."""

    def test_R_E1_the_built_in_map_plays_every_role_as_before(self):
        self.assertEqual(set(STEPS), set(USER))
        played = set()
        for role, (_knob, _press, want) in STEPS.items():
            got, flipped, _t = step(role)
            self.assertEqual((whys(got), flipped), (want, role == "mode_toggle"), role)
            played |= {c.effect for c in got}
        self.assertEqual(played, NINE)

    def test_R_E4_a_role_with_no_pair_plays_nothing_and_every_other_role_as_before(self):
        for gone in USER:
            mapping = dict(USER, **{gone: ()})
            for role, (_knob, _press, want) in STEPS.items():
                got, flipped, t = step(role, mapping)
                wanted = (want, role == "mode_toggle") if role != gone else ([], False)
                self.assertEqual((whys(got), flipped), wanted, (gone, role))
                if role == gone and role in effects.BELIEFS:       # never on, and never "lost"
                    t.ticks(3)
                    t.tick(ab6=False, mtq=False)
                    self.assertEqual(t.state.tools, dict(effects.State().tools,
                                                         power=t.state.tools["power"]), gone)

    def test_R_E4_no_laser_type_button_nothing_but_its_own_press_ends_the_laser(self):
        t = tool(MINE, dict(USER, laser_type=()))
        t.tap(1)
        self.assertEqual(whys(t.tap(24)), ["laser"])
        self.assertTrue(t.on())

    def test_R_E4_every_role_empty_nothing_plays_with_a_base_and_with_none(self):
        """The map of an AB9 with no saved bindings: every button of both devices pressed, held and let
        go, in every mode, through the rig's masks and its changes; and no device, one, or no rig."""
        every = tuple(range(1, 129))
        down, up = tuple((b, 1) for b in every), tuple((b, 0) for b in every)
        for knob in (1, 2, 3, 4, 5, None):
            for absent in ({}, {"ab6": False}, {"mtq": False}, {"ab6": False, "mtq": False}):
                t = tool(knob, EMPTY)
                got = t.tick(held=every, pressed=every, mtq_held=every, mtq_pressed=every, **absent)
                got += t.ticks(8, held=every, mtq_held=every, **absent) + t.tick(**absent)
                got += t.tick(held=every, pressed=every, mtq_held=every, mtq_pressed=every,
                              ab6_changes=down, mtq_changes=down, **absent)
                got += t.tick(ab6_changes=up, mtq_changes=up, **absent)
                self.assertEqual(got, [], (knob, absent))
                self.assertEqual(set(t.state.tools["why"].values()), {None}, (knob, absent))
            t = tool(knob, EMPTY)
            i = fx.seated(999, t.t)
            self.assertEqual(effects.rig_wanted(None, knob, i, t.state, None, now=t.t), [], knob)
            self.assertEqual(effects.rig_wanted(fx.rig(), knob, None, t.state, None, now=t.t), [], knob)

    def test_R_E4_a_slot_this_read_does_not_have_is_a_device_not_readable(self):
        """A map may name a device the rig's read has no fields for (a later stage's `x1`): silent, and
        nothing raised, while the roles on the base play."""
        mapping = dict({role: (("x1", 3),) for role in USER}, missile=(("ab6", 3), ("x1", 3)))
        for knob, want in ((GUNS, []), (MISSILES, ["missile launch"]), (MINE, []), (SALV, []), (None, [])):
            t = tool(knob, mapping)
            self.assertEqual(whys(t.tap(3) + t.hold(8, 3, "mtq") + t.tick()), want, knob)


if __name__ == "__main__":
    unittest.main()
