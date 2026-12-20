"""Tests for tools/validate_actionmaps.py (T493, review T488 finding N1). Every profile and export here
is invented and written to a temporary folder; no test reads MOZA.xml or the game's saved profile.

    python tools/test_validate_actionmaps.py     (or: python -m unittest discover -s tools -p "test_validate_actionmaps.py")

Each case runs the validator as the dashboard's item 28 runs it (`dashboard/scdash/recordread.py`,
`run_validator`): a child process, its exit code and its output, the counts read by `parse_validator`.
The rule of 2026-12-08 (root CLAUDE.md §2.5 and §10.3, reference/ISSUES.md item 35) is what the
classes hold: a clear the game holds counts as the clear whatever activationMode or multiTap it keeps
(listed apart, as information), while a clear the game did not take, and a binding whose mode differs,
stay INPUT-DIFF. The tests of the new rule (`ClearHeldWithALeftoverMode`, the mixed counts) fail on
the validator of 72beb83, from before the rule. The rule of 2026-12-15 (T851, `ClearHeldAsAnEmptySlot`): a
slot the profile only clears and the export holds empty, the action listed for another slot, counts as
the clear and is listed apart; four of its seven tests fail on the validator of bd07f02, and the other
three hold what it must not cover. Set VALIDATE_TOOL to test another copy of the script:

    git show 72beb83:tools/validate_actionmaps.py > <scratch>/old_validate.py
    VALIDATE_TOOL=<scratch>/old_validate.py python tools/test_validate_actionmaps.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
VALIDATOR = Path(os.environ.get("VALIDATE_TOOL") or HERE / "validate_actionmaps.py").resolve()
sys.path.insert(0, str(HERE.parent / "dashboard"))

from scdash import recordread  # noqa: E402  (the reader of the counts line, item 28)

PROFILE = ('<ActionMaps version="1" optionsVersion="2" rebindVersion="2" profileName="TEST">\n'
           ' <modifiers />\n{}</ActionMaps>\n')
EXPORT = ('<ActionMaps>\n <ActionProfiles version="1" optionsVersion="2" rebindVersion="2" profileName="default">\n'
          '  <modifiers />\n{}</ActionProfiles>\n</ActionMaps>\n')

CARGO = ("spaceship_movement", "v_atc_loading_area_request")   # cleared 2026-12-08, held with its old mode
NAV = ("spaceship_movement", "v_master_mode_cycle")             # a binding with activationMode="press"
JUMP = ("spaceship_movement", "v_toggle_jump_request")
AUTOLAND = ("spaceship_movement", "v_autoland")
LIGHTS = ("lights_controller", "v_lights_on")
PIN = ("spaceship_targeting", "v_target_pin_selected")
CLEAR = "js1_ "
LISTED = "CLEARS HELD WITH A LEFTOVER MODE"
ZERO = dict.fromkeys(recordread.VALIDATOR_COUNTS, 0)


def rb(inp, mode=None, taps=None):
    """One `<rebind>`, its attributes in the order the game writes them."""
    attrs = 'input="%s"' % inp
    if mode:
        attrs += ' activationMode="%s"' % mode
    if taps:
        attrs += ' multiTap="%s"' % taps
    return "<rebind %s/>" % attrs


def actionmaps(entries):
    """{(actionmap, action): [rebind, ...]} as `<actionmap>` blocks, one per map, in the order given."""
    maps = {}
    for (amap, action), rebinds in entries.items():
        maps.setdefault(amap, []).append('   <action name="%s">%s</action>\n' % (action, "".join(rebinds)))
    return "".join('  <actionmap name="%s">\n%s  </actionmap>\n' % (m, "".join(a)) for m, a in maps.items())


def counts(**kw):
    """The five counts, zero but those named (`INPUT_DIFF` for INPUT-DIFF, `NIE` for NOT-IN-EXPORT)."""
    names = {"INPUT_DIFF": "INPUT-DIFF", "NIE": "NOT-IN-EXPORT"}
    return dict(ZERO, **{names.get(k, k): v for k, v in kw.items()})


class Case(unittest.TestCase):
    def run_validator(self, profile, export, profile_newer=False):
        """Writes the two files to a temporary folder and runs the validator on them as a child
        process; returns (exit code, output, parse_validator's result). The export is the newer file
        unless `profile_newer`: the validator's NOTE line says the profile was edited after the
        game last wrote its export."""
        d = Path(tempfile.mkdtemp(prefix="t493-validate-"))
        self.addCleanup(shutil.rmtree, d, True)
        mapping, saved = d / "MOZA.xml", d / "actionmaps.xml"
        mapping.write_text(PROFILE.format(actionmaps(profile)), encoding="utf-8")
        saved.write_text(EXPORT.format(actionmaps(export)), encoding="utf-8")
        now = time.time()
        older, newer = now - 120, now - 60
        os.utime(mapping, (newer, newer) if profile_newer else (older, older))
        os.utime(saved, (older, older) if profile_newer else (newer, newer))
        done = subprocess.run([sys.executable, str(VALIDATOR), "--mapping", str(mapping), "--profile", str(saved)],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = done.stdout.decode("utf-8", "replace")
        return done.returncode, out, recordread.parse_validator(done.returncode, out)

    def section(self, out, title):
        """The entries of one `=== title ... ===` section of the output (its lines indented by two
        spaces), [] when it is not printed."""
        lines, inside = [], False
        for line in out.splitlines():
            if line.startswith("==="):
                inside = title in line
            elif inside and line.startswith("  "):
                lines.append(line.strip())
            elif line.strip():
                inside = False
        return lines


class ClearHeldWithALeftoverMode(Case):
    """(A) The load of 2026-12-08 put a clear over a binding that had `delayed_press`, and the game
    then held `<rebind input="js1_ " activationMode="delayed_press"/>`: the clear, counted OK, and
    listed apart. New on 2026-12-08: the validator of 72beb83 called it INPUT-DIFF."""

    def test_a_clear_held_with_the_old_mode_is_ok_and_listed_apart(self):
        code, out, parsed = self.run_validator({CARGO: [rb(CLEAR)]}, {CARGO: [rb(CLEAR, "delayed_press")]})
        self.assertEqual((code, parsed["exit"], parsed["counts"]), (0, 0, counts(OK=1)), out)
        self.assertEqual(self.section(out, LISTED),
                         ["spaceship_movement / v_atc_loading_area_request: GAME=[clear (js1_) delayed_press]"], out)
        self.assertEqual(self.section(out, "INPUT-DIFF"), [], out)
        self.assertIn("The game holds exactly what MOZA.xml declares.", out)

    def test_a_clear_held_with_a_multitap_is_ok_and_listed_apart(self):
        code, out, parsed = self.run_validator({CARGO: [rb(CLEAR)]}, {CARGO: [rb(CLEAR, taps="2")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertEqual(self.section(out, LISTED),
                         ["spaceship_movement / v_atc_loading_area_request: GAME=[clear (js1_) x2]"], out)

    def test_a_plain_clear_held_is_ok_and_not_listed(self):
        code, out, parsed = self.run_validator({CARGO: [rb(CLEAR)]}, {CARGO: [rb(CLEAR)]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertNotIn(LISTED, out)


class ClearNotTaken(Case):
    """(B) A clear the game did not take: it still holds the old input, with or without a mode. That
    is a lost clear, INPUT-DIFF, and never listed as a clear held with a mode."""

    def check_input_diff(self, held, shown):
        code, out, parsed = self.run_validator({CARGO: [rb(CLEAR)]}, {CARGO: held})
        self.assertEqual((code, parsed["exit"], parsed["counts"]), (1, 1, counts(INPUT_DIFF=1)), out)
        self.assertEqual(self.section(out, "INPUT-DIFF"),
                         ["spaceship_movement / v_atc_loading_area_request: MOZA=[clear (js1_)]  GAME=[%s]" % shown], out)
        self.assertNotIn(LISTED, out)

    def test_the_old_input_held_with_its_mode(self):
        self.check_input_diff([rb("js2_button8", "delayed_press")], "js2_button8 delayed_press")

    def test_the_old_input_held_without_a_mode(self):
        self.check_input_diff([rb("js2_button8")], "js2_button8")

    def test_the_old_input_held_beside_a_clear(self):
        # A clear among what the game holds is not enough: the old input beside it still fires.
        self.check_input_diff([rb(CLEAR, "delayed_press"), rb("js2_button8")],
                              "clear (js1_) delayed_press, js2_button8")


class ModeOfABinding(Case):
    """(C) An ordinary binding whose mode or taps differ is INPUT-DIFF both ways: the leftover-mode
    rule is for clears only (the NAV key's `press` of item 34 is such a binding)."""

    def check_input_diff(self, wanted, held, shown_wanted, shown_held):
        code, out, parsed = self.run_validator({NAV: [wanted]}, {NAV: [held]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)
        self.assertEqual(self.section(out, "INPUT-DIFF"),
                         ["spaceship_movement / v_master_mode_cycle: MOZA=[%s]  GAME=[%s]" % (shown_wanted, shown_held)], out)
        self.assertNotIn(LISTED, out)

    def test_the_profile_has_a_mode_the_game_does_not_hold(self):
        self.check_input_diff(rb("js2_button5", "press"), rb("js2_button5"), "js2_button5 press", "js2_button5")

    def test_the_game_holds_a_mode_the_profile_does_not_have(self):
        self.check_input_diff(rb("js2_button5"), rb("js2_button5", "press"), "js2_button5", "js2_button5 press")

    def test_a_multitap_differs(self):
        self.check_input_diff(rb("js2_button5", "press"), rb("js2_button5", "press", "2"),
                              "js2_button5 press", "js2_button5 press x2")

    def test_a_binding_the_game_holds_as_a_clear_with_its_mode(self):
        # The 2026-11-26 case: a clear loaded after a rebind wiped it. Held with the binding's own mode,
        # it is still a lost binding.
        self.check_input_diff(rb("js2_button5", "press"), rb(CLEAR, "press"), "js2_button5 press", "clear (js1_) press")

    def test_the_same_mode_is_ok_and_not_listed(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press")]}, {NAV: [rb("js2_button5", "press")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertNotIn(LISTED, out)


class CountsLine(Case):
    """(D) The counts line is what the dashboard reads (`recordread.parse_validator`); the new
    section's header must not be read as it, and every count must come through."""

    def test_one_counts_line_with_a_clear_listed_apart(self):
        code, out, parsed = self.run_validator({CARGO: [rb(CLEAR)]}, {CARGO: [rb(CLEAR, "delayed_press")]})
        self.assertEqual(len(recordread.COUNTS_RE.findall(out)), 1, out)
        self.assertEqual(parsed, {"exit": 0, "counts": counts(OK=1), "note": False}, out)

    def test_every_count_at_once(self):
        # Five different counts, so a field read into the wrong count would show.
        profile = {
            CARGO: [rb(CLEAR)],                           # OK: the clear, held with the old mode (listed apart)
            NAV: [rb("js2_button5", "press")],            # OK
            JUMP: [rb("js2_button9", "press")],           # OK
            AUTOLAND: [rb("js2_button10", "press")],      # INPUT-DIFF: the game holds it with no mode
            LIGHTS: [rb("js2_button27")],                 # MISMATCH: the game files it under another map
            PIN: [rb("js2_button57")],                    # NOT-IN-EXPORT: equal to stock, or dropped
        }
        export = {
            CARGO: [rb(CLEAR, "delayed_press")],
            NAV: [rb("js2_button5", "press")],
            JUMP: [rb("js2_button9", "press")],
            AUTOLAND: [rb("js2_button10")],
            # LEFTOVER twice: the mismatched action's own entry (a joystick binding under a map MOZA.xml
            # does not declare it in) and an old binding MOZA.xml no longer has.
            ("spaceship_general", "v_lights_on"): [rb("js2_button27")],
            ("spaceship_movement", "v_ifcs_vector_decoupling_toggle"): [rb("js2_button57")],
        }
        for i in range(1, 4):                             # three more INPUT-DIFF: four in all
            profile[("spaceship_view", "v_test_input_diff_%d" % i)] = [rb("js2_button%d" % (60 + i))]
            export[("spaceship_view", "v_test_input_diff_%d" % i)] = [rb("js2_button%d" % (50 + i))]
        for i in range(1, 5):                             # four more NOT-IN-EXPORT: five in all
            profile[("spaceship_view", "v_test_not_in_export_%d" % i)] = [rb("js2_button%d" % (10 + i))]
        code, out, parsed = self.run_validator(profile, export)
        self.assertEqual(len(recordread.COUNTS_RE.findall(out)), 1, out)
        self.assertEqual(parsed, {"exit": 1, "counts": counts(OK=3, MISMATCH=1, INPUT_DIFF=4, LEFTOVER=2, NIE=5),
                                  "note": False}, out)
        self.assertEqual(len(self.section(out, LISTED)), 1, out)
        self.assertIn("7 problem(s) - see above.", out)

    def test_the_note_when_the_profile_is_newer(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press")]}, {NAV: [rb("js2_button5", "press")]},
                                               profile_newer=True)
        self.assertEqual(parsed, {"exit": 0, "counts": counts(OK=1), "note": True}, out)



TB = ("tractor_beam", "tractor_beam_increase_distance")      # a joystick clear and a gamepad rebind (plan T790 §5.1)
ROT_Y = ("tractor_beam", "tractor_beam_rotate_y")            # a gamepad rebind alone


class GamepadSlot(Case):
    """Plan T790 XT-12, XT-13, XT-15 (stage B1): the joystick and the gamepad slot compared per action,
    one result per action, the order of the devices not counting; a gamepad rebind the profile does
    not declare is a LEFTOVER, a keyboard one is not; the unread-prefix line."""

    def test_xt12_both_slots_equal_in_the_other_order(self):
        code, out, parsed = self.run_validator({TB: [rb(CLEAR), rb("gp1_y", "press")]},
                                               {TB: [rb("gp1_y", "press"), rb(CLEAR)]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertEqual(self.section(out, LISTED), [])

    def test_xt12_the_gamepad_rebind_missing(self):
        code, out, parsed = self.run_validator({TB: [rb(CLEAR), rb("gp1_y", "press")]}, {TB: [rb(CLEAR)]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)
        self.assertEqual(self.section(out, "INPUT-DIFF"),
                         ["tractor_beam / tractor_beam_increase_distance: MOZA=[clear (js1_), gp1_y press]  GAME=[clear (js1_)]"])

    def test_xt12_another_gamepad_input(self):
        code, out, parsed = self.run_validator({TB: [rb(CLEAR), rb("gp1_y", "press")]}, {TB: [rb(CLEAR), rb("gp1_b", "press")]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)
        code, out, parsed = self.run_validator({TB: [rb(CLEAR), rb("gp1_y", "press")]}, {TB: [rb("js1_button3"), rb("gp1_y", "press")]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)

    def test_a_gamepad_clear_held_with_a_mode_is_the_clear(self):
        # Review T802 mutant V3: the rule of 2026-12-08 (a clear the game holds counts as the clear, whatever
        # mode it keeps) holds for the gamepad's clear as for the joystick's.
        code, out, parsed = self.run_validator({TB: [rb(CLEAR), rb("gp1_ ")]}, {TB: [rb(CLEAR), rb("gp1_ ", "press")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertEqual(self.section(out, LISTED),
                         ["tractor_beam / tractor_beam_increase_distance: GAME=[clear (js1_), clear (gp1_) press]"], out)
        self.assertEqual(self.section(out, "INPUT-DIFF"), [], out)

    def test_xt12_a_gamepad_only_action_not_in_the_export(self):
        code, out, parsed = self.run_validator({ROT_Y: [rb("gp1_shoulderl+thumbry")], TB: [rb(CLEAR), rb("gp1_y", "press")],
                                                NAV: [rb("js2_button5", "press")]}, {})
        self.assertEqual((code, parsed["counts"]), (0, counts(NIE=3)), out)
        self.assertEqual(self.section(out, "NOT-IN-EXPORT"), ["tractor_beam_rotate_y: MOZA=[tractor_beam] gamepad",
                                                              "tractor_beam_increase_distance: MOZA=[tractor_beam] joystick, gamepad",
                                                              "v_master_mode_cycle: MOZA=[spaceship_movement]"])

    def test_xt13_an_undeclared_gamepad_rebind_is_a_leftover_and_a_keyboard_one_is_not(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press")]},
                                               {NAV: [rb("js2_button5", "press")], LIGHTS: [rb("gp1_a")]})
        self.assertEqual((code, parsed["counts"]), (1, counts(OK=1, LEFTOVER=1)), out)
        self.assertEqual(self.section(out, "LEFTOVER"), ["lights_controller / v_lights_on: GAME=[gp1_a]"])
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press")]},
                                               {NAV: [rb("js2_button5", "press")], LIGHTS: [rb("kb1_l")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)

    def test_xt15_the_unread_prefix_line(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press")]},
                                               {NAV: [rb("js2_button5", "press")], LIGHTS: [rb("xi1_y"), rb("kb1_l")],
                                                PIN: [rb("xi1_a"), rb("GP1_b")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertIn("Rebinds in the export with a prefix this tool does not read: 3 (GP1_: 1, xi1_: 2)", out)
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press")]}, {NAV: [rb("js2_button5", "press")]})
        self.assertNotIn("prefix this tool does not read", out)


RESET = ("tractor_beam", "tractor_beam_reset_rotation")     # a joystick rebind and a gamepad clear (item 39, Dec 15)
ROT = ("tractor_beam", "tractor_beam_rotate")                # a gamepad clear alone
DEC = ("tractor_beam", "tractor_beam_decrease_distance")
EMPTIED = "CLEARS HELD AS AN EMPTY SLOT"


class KeyboardSlot(Case):
    """2026-12-19 (reference/ISSUES.md item 42): the keyboard's slot is compared on an action the profile has a
    keyboard line for, and on no other."""

    KEY = rb("kb1_ralt+l", "delayed_press")

    def test_the_keyboard_line_held(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press"), self.KEY]},
                                               {NAV: [self.KEY, rb("js2_button5", "press")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)

    def test_the_keyboard_line_not_loaded(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press"), self.KEY]}, {NAV: [rb("js2_button5", "press")]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)
        self.assertIn("kb1_ralt+l delayed_press", self.section(out, "INPUT-DIFF")[0])

    def test_the_keyboard_line_held_with_another_mode(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press"), self.KEY]},
                                               {NAV: [rb("js2_button5", "press"), rb("kb1_ralt+l")]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)

    def test_a_key_the_user_changed_is_no_difference_and_no_leftover(self):
        code, out, parsed = self.run_validator({NAV: [rb("js2_button5", "press")]},
                                               {NAV: [rb("js2_button5", "press"), rb("kb1_b")], TB: [rb("kb1_p")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)


class ClearHeldAsAnEmptySlot(Case):
    """T851 (fact 5 of the script): the load of 2026-12-15 put a gamepad clear on
    tractor_beam_reset_rotation, and the game's saved profile then listed the action with its
    joystick input alone, its gamepad slot empty. A slot the profile only clears and the export holds
    empty, the action listed for another slot, counts as the clear (OK), for the joystick slot as for
    the gamepad's, and is listed apart. Before T851 the validator called it INPUT-DIFF."""

    def test_the_gamepad_slot_emptied_beside_the_joystick_input(self):
        code, out, parsed = self.run_validator({RESET: [rb("js2_button57"), rb("gp1_ ")]}, {RESET: [rb("js2_button57")]})
        self.assertEqual((code, parsed["exit"], parsed["counts"]), (0, 0, counts(OK=1)), out)
        self.assertEqual(self.section(out, EMPTIED),
                         ["tractor_beam / tractor_beam_reset_rotation: gamepad slot empty  "
                          "MOZA=[js2_button57, clear (gp1_)]  GAME=[js2_button57]"], out)
        self.assertIn("tools/gamedata.py check knows which actions have one", out)
        self.assertEqual(self.section(out, "INPUT-DIFF"), [], out)
        self.assertNotIn(LISTED, out)
        self.assertIn("The game holds exactly what MOZA.xml declares.", out)

    def test_the_joystick_slot_emptied_beside_the_gamepad_input(self):
        code, out, parsed = self.run_validator({DEC: [rb(CLEAR), rb("gp1_shoulderl", "all")]},
                                               {DEC: [rb("gp1_shoulderl", "all")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertEqual(self.section(out, EMPTIED),
                         ["tractor_beam / tractor_beam_decrease_distance: joystick slot empty  "
                          "MOZA=[clear (js1_), gp1_shoulderl all]  GAME=[gp1_shoulderl all]"], out)

    def test_both_slots_emptied_the_action_listed_for_its_keyboard_slot(self):
        code, out, parsed = self.run_validator({ROT: [rb(CLEAR), rb("gp1_ ")]}, {ROT: [rb("kb1_r")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertEqual(self.section(out, EMPTIED),
                         ["tractor_beam / tractor_beam_rotate: joystick and gamepad slots empty  "
                          "MOZA=[clear (js1_), clear (gp1_)]  GAME=[nothing]"], out)

    def test_an_emptied_slot_beside_a_clear_held_with_a_mode_is_listed_in_both(self):
        code, out, parsed = self.run_validator({TB: [rb(CLEAR), rb("gp1_ ")]}, {TB: [rb(CLEAR, "delayed_press")]})
        self.assertEqual((code, parsed["counts"]), (0, counts(OK=1)), out)
        self.assertEqual(self.section(out, LISTED),
                         ["tractor_beam / tractor_beam_increase_distance: GAME=[clear (js1_) delayed_press]"], out)
        self.assertEqual(self.section(out, EMPTIED),
                         ["tractor_beam / tractor_beam_increase_distance: gamepad slot empty  "
                          "MOZA=[clear (js1_), clear (gp1_)]  GAME=[clear (js1_) delayed_press]"], out)

    def test_an_emptied_slot_does_not_hide_a_difference_on_the_other_slot(self):
        code, out, parsed = self.run_validator({RESET: [rb("js2_button57"), rb("gp1_ ")]}, {RESET: [rb("js2_button58")]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)
        self.assertEqual(self.section(out, "INPUT-DIFF"),
                         ["tractor_beam / tractor_beam_reset_rotation: MOZA=[js2_button57, clear (gp1_)]  GAME=[js2_button58]"], out)
        self.assertNotIn(EMPTIED, out)

    def test_a_binding_held_as_an_empty_slot_is_still_input_diff(self):
        # The rule is for clears only: a gamepad rebind the export does not hold was not taken.
        code, out, parsed = self.run_validator({RESET: [rb("js2_button57"), rb("gp1_shoulderl+a")]},
                                               {RESET: [rb("js2_button57")]})
        self.assertEqual((code, parsed["counts"]), (1, counts(INPUT_DIFF=1)), out)
        self.assertNotIn(EMPTIED, out)

    def test_a_cleared_action_the_export_does_not_list_stays_not_in_export(self):
        code, out, parsed = self.run_validator({ROT: [rb("gp1_ ")]}, {})
        self.assertEqual((code, parsed["counts"]), (0, counts(NIE=1)), out)
        self.assertEqual(self.section(out, "NOT-IN-EXPORT"), ["tractor_beam_rotate: MOZA=[tractor_beam] gamepad"], out)
        self.assertNotIn(EMPTIED, out)


if __name__ == "__main__":
    unittest.main()
