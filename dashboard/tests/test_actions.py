"""Tests of tools/gamedata.py's reading of how an action is fired (dashboard/design/actions/ACTIONS.md
§10, test 24).

The game's own file writes the activation mode as `activationMode` on most actions, `ActivationMode`
on 21 and `activationmode` on one (build 4.10.201.48085, ACTIONS.md §3). Every element here is built by
the test itself: nothing reads the game.
"""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import gamedata  # noqa: E402


def action(**attrs):
    """An <action> element with these attributes (a value of None is left out)."""
    return ET.Element("action", {k: v for k, v in attrs.items() if v is not None})


class Activation(unittest.TestCase):
    """24. activation(), has_trigger() and is_analog() on actions the test builds."""

    def test_the_mode_in_each_spelling(self):
        for spelling in ("activationMode", "ActivationMode", "activationmode"):
            with self.subTest(spelling=spelling):
                a = action(name="v_x", **{spelling: "press"})
                self.assertEqual(gamedata.activation(a), "press")
                self.assertTrue(gamedata.has_trigger(a))

    def test_the_exact_spelling_wins(self):
        a = action(name="v_x", activationMode="tap", ActivationMode="press")
        self.assertEqual(gamedata.activation(a), "tap")

    def test_flags_joined_when_there_is_no_mode(self):
        a = action(name="v_x", onPress="1", onRelease="1")
        self.assertEqual(gamedata.activation(a), "press+release")
        self.assertEqual(gamedata.activation(action(name="v_x", onHold="1")), "hold")
        self.assertEqual(gamedata.activation(action(name="v_x", onPress="0")), "")
        self.assertTrue(gamedata.has_trigger(a))

    def test_the_mode_wins_over_flags(self):
        a = action(name="v_x", ActivationMode="delayed_press", onPress="1")
        self.assertEqual(gamedata.activation(a), "delayed_press")

    def test_neither(self):
        a = action(name="v_x", keyboard="q")
        self.assertEqual(gamedata.activation(a), "")
        self.assertFalse(gamedata.has_trigger(a))
        self.assertFalse(gamedata.is_analog(a))

    def test_an_empty_mode_is_no_mode(self):
        a = action(name="v_x", ActivationMode=" ", onRelease="1")
        self.assertEqual(gamedata.activation(a), "release")

    def test_option_group_is_analog(self):
        a = action(name="v_pitch", optionGroup="flight_move_pitch")
        self.assertTrue(gamedata.is_analog(a))
        self.assertFalse(gamedata.has_trigger(a))

    def test_option_group_in_another_spelling(self):
        self.assertTrue(gamedata.is_analog(action(name="v_x", OptionGroup="g")))

    def test_axis_default_without_option_group(self):
        for attrs in ({"joystick": "rotz"}, {"joystick": "slider2"}, {"gamepad": "thumbry"},
                      {"keyboard": "maxis_z"}, {"mouse": "lalt+maxis_x"}, {"joystick": "y"}):
            with self.subTest(attrs=attrs):
                self.assertTrue(gamedata.is_analog(action(name="v_x", **attrs)))

    def test_axis_default_in_a_child_element(self):
        a = action(name="v_x")
        ET.SubElement(a, "joystick", {"input": "rotx"})
        self.assertTrue(gamedata.is_analog(a))

    def test_not_an_axis(self):
        # A key named x is a key; a stick's direction and a stick's click are buttons; a hat is buttons.
        for attrs in ({"keyboard": "x"}, {"keyboard": "z"}, {"gamepad": "shoulderl+thumbl_left"},
                      {"gamepad": "thumbl"}, {"joystick": "button12"}, {"joystick": "hat1_up"},
                      {"keyboard": "mouse1"}, {"mouse": "mwheel_up"}, {"joystick": " "}):
            with self.subTest(attrs=attrs):
                self.assertFalse(gamedata.is_analog(action(name="v_x", **attrs)))

    def test_trigger_and_option_group(self):
        # v_strafe_forward in the game's file: flags, a key and an optionGroup. It is both.
        a = action(name="v_strafe_forward", onPress="1", onRelease="1", keyboard="w",
                   optionGroup="flight_strafe_forward")
        self.assertEqual(gamedata.activation(a), "press+release")
        self.assertTrue(gamedata.has_trigger(a))
        self.assertTrue(gamedata.is_analog(a))

    def test_a_salvage_action_as_the_game_writes_it(self):
        a = action(name="v_salvage_reset_gimbal", ActivationMode="press", keyboard="lalt+g", mouse=" ",
                   gamepad=" ", joystick=" ")
        self.assertEqual(gamedata.activation(a), "press")
        self.assertTrue(gamedata.has_trigger(a))
        self.assertFalse(gamedata.is_analog(a))


if __name__ == "__main__":
    unittest.main()
