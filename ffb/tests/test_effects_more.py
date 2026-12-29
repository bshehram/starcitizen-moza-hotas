"""A button on another joystick (`x1`, `x2` of `RigNow.more`) in every rule that follows a button (plan T1220
section 5.4, R-E5). Invented ticks only, driven by `test_effects_tools.Tool`; no device is read."""
import unittest
from unittest import mock

import fixtures as fx
from test_effects_buttons import EMPTY, GUNS, MISSILES, USER, tool
from test_effects_tools import MINE, TICK, whys
from scffb import effects

NOT_READABLE = (None,) * 4


def slot(held=(), pressed=(), changes=None, ages=None):
    """One joystick's part of `RigNow.more`."""
    return frozenset(held), tuple(pressed), changes, ages


class More(unittest.TestCase):
    def tick(self, t, more="none", **kw):
        """One tick of `t` whose rig has `more`, or the default when it is not given."""
        real = fx.rig

        def rig(*a):
            now = real(*a)
            return now if more == "none" else now._replace(more=more)
        with mock.patch.object(fx, "rig", rig):
            return t.tick(**kw)

    def test_RE5_a_part_of_a_device(self):
        now = fx.rig({1}, (1,), {2}, True, (2,))._replace(more={"x1": slot({5}, (5,), ((5, 1),))})
        self.assertEqual(effects.DEVICES, ("ab6", "mtq", "x1", "x2"))
        for device, part, want in (("ab6", "held", {1}), ("mtq", "pressed", (2,)), ("x1", "held", {5}),
                                   ("x1", "pressed", (5,)), ("x1", "changes", ((5, 1),)), ("x1", "ages", None),
                                   ("x2", "held", None), ("x2", "pressed", None)):
            self.assertEqual(effects._device(now, device, part), want, (device, part))
        for more in (None, {}, {"x1": NOT_READABLE}, [("x1", slot({5}))]):
            for part in effects.MORE_PARTS:
                self.assertIsNone(effects._device(now._replace(more=more), "x1", part), (more, part))
        self.assertIsNone(effects._device(None, "x1", "held"))

    def test_RE5_gunfire_while_a_button_of_x1_is_held(self):
        t = tool(GUNS, dict(EMPTY, guns1=(("x1", 5),)))
        self.assertIn("gunfire", [c.effect for c in self.tick(t, {"x1": slot({5})})])
        for more in ({"x1": slot({6})}, None, {}, {"x2": slot({5})}, {"x1": NOT_READABLE}, "none"):
            self.assertEqual(whys(self.tick(t, more)), [], more)

    def test_RE5_a_missile_on_a_press_of_x2(self):
        t = tool(MISSILES, dict(EMPTY, missile=(("x2", 7),)))
        self.assertEqual(whys(self.tick(t, {"x1": slot({7}, (7,)), "x2": slot()})), [])
        self.assertEqual([c.effect for c in self.tick(t, {"x1": slot(), "x2": slot({7}, (7,))})], ["missile_launch"])
        self.assertEqual(whys(self.tick(t, {"x2": slot({7})})), [])

    def test_RE5_a_belief_on_x1_turns_on_at_its_press_and_ends_at_a_long_hold_s_release(self):
        """The release read from the changes where the slot has them, and else from the masks."""
        for changes in (False, True):
            t = tool(MINE, dict(EMPTY, laser=(("x1", 5),)))
            self.assertEqual(whys(self.tick(t, {"x1": slot({5}, (5,), ((5, 1),) if changes else None)})), ["laser"])
            for _ in range(int(0.6 / TICK)):
                self.assertEqual(whys(self.tick(t, {"x1": slot({5}, (), () if changes else None)})), ["laser"])
            self.assertEqual(whys(self.tick(t, {"x1": slot((), (), ((5, 0),) if changes else None)})), [], changes)
            self.assertEqual((t.on(), t.why()), (False, "release"), changes)

    def test_RE5_a_belief_on_a_slot_that_stops_being_readable_ends_as_lost(self):
        for gone in ({"x1": NOT_READABLE}, {}, None):
            t = tool(MINE, dict(EMPTY, laser=(("x1", 5),)))
            self.tick(t, {"x1": slot((), (5,))})
            self.assertEqual(whys(self.tick(t, {"x1": slot()})), ["laser"])
            self.assertEqual(whys(self.tick(t, gone)), [])
            self.assertEqual((t.on(), t.why()), (False, "lost"), gone)

    def test_RE5_the_presses_are_taken_in_the_devices_order(self):
        """Two flips in one read, on the MTQ and on `x1`; and the laser type's press after the laser's own
        ends the hum only when its device comes after the laser's."""
        flips = dict(EMPTY, mode_toggle=(("mtq", 9), ("x1", 5)), guns1=(("ab6", 1),))
        t = tool(GUNS, flips)
        seen = []
        real = effects._device

        def device(rig, name, part):
            got = real(rig, name, part)
            if part == "pressed" and got:
                seen.append((name, t.state.fire_mode))
            return got
        with mock.patch.object(effects, "_device", device), \
                mock.patch.object(effects, "seat_mode", lambda knob, inputs: (knob, effects.FROM_KNOB)):
            self.tick(t, {"x1": slot({5}, (5,))}, mtq_held={9}, mtq_pressed=(9,), knob=GUNS)
        self.assertEqual((seen[:2], t.state.fire_mode), ([("mtq", "guns"), ("x1", "missiles")], "guns"))
        for laser, kind, on in (("mtq", "x1", False), ("x1", "mtq", True), ("x1", "x2", False), ("x2", "x1", True)):
            t = tool(MINE, dict(EMPTY, laser=((laser, 5),), laser_type=((kind, 6),)))
            press = {laser: 5, kind: 6}
            more = {name: slot({press[name]}, (press[name],)) if name in press else slot() for name in ("x1", "x2")}
            self.tick(t, more, **({"mtq_held": {press["mtq"]}, "mtq_pressed": (press["mtq"],)} if "mtq" in press else {}))
            self.assertEqual(t.on(), on, (laser, kind))

    def test_with_the_user_s_map_a_slot_s_presses_mean_nothing(self):
        for knob in (GUNS, MISSILES, MINE):
            t = tool(knob, dict(USER))
            every = slot(range(1, 129), range(1, 129), tuple((b, 1) for b in range(1, 129)))
            self.assertEqual(whys(self.tick(t, {"x1": every, "x2": every})), [])


if __name__ == "__main__":
    unittest.main()
