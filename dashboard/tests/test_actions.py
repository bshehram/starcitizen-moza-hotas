"""Tests of tools/gamedata.py's actions list: the reader of how an action is fired, the builder, its
command and its loader.

- Test 24 (the reader) and tests 1 to 10 and 25 to 30 (the builder without the game) always run, on
  elements, an invented game part (samples/actions_game.json) and small archives the tests build
  themselves.
- Tests 11 to 14 open the installed game's Data.p4k (read-only, with full sharing) and are skipped
  with a printed line when it is not there. Its folder is SCDASH_LIVE when that is set (a git worktree
  is not inside the game's folder), else the one gamedata.py finds from its own place.

The game's own file writes the activation mode as `activationMode` on most actions, `ActivationMode`
on 21 and `activationmode` on one (build 4.10.201.48085).
"""
import contextlib
import copy
import datetime
import inspect
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import browser_gate  # noqa: F401  (the browser tripwire, T347)

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import gamedata  # noqa: E402

SAMPLE = Path(__file__).resolve().parent / "samples" / "actions_game.json"
GAMEDATA = TOOLS / "gamedata.py"
TODAY = datetime.date(2035, 1, 2)


def installed_p4k():
    live = os.environ.get("SCDASH_LIVE")
    base = Path(live) if live else gamedata.LIVE
    p = base / "Data.p4k" if base else None
    return p if p is not None and p.is_file() else None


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


# --------------------------------------------------------------------------- the builder's fixtures
MODES = ["combat", "missile", "scan", "mining", "salvage"]


def load_sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def sample_tree(sample):
    """The sample as the element tree defaultProfile.xml parses to."""
    root = ET.Element("profile")
    modes = ET.SubElement(root, "ActivationModes")
    for m in sample["activation_modes"]:
        ET.SubElement(modes, "ActivationMode", m)
    for am in sample["actionmaps"]:
        e = ET.SubElement(root, "actionmap", {k: v for k, v in am.items() if k != "actions"})
        for a in am["actions"]:
            ae = ET.SubElement(e, "action", {k: v for k, v in a.items() if k != "children"})
            for ch in a.get("children", []):
                ce = ET.SubElement(ae, ch["tag"], {k: v for k, v in ch.items() if k not in ("tag", "children")})
                for sub in ch.get("children", []):
                    ET.SubElement(ce, sub["tag"], {k: v for k, v in sub.items() if k != "tag"})
    return root


def sample_ini(sample):
    return "\n".join("%s=%s" % kv for kv in sample["labels"].items()).encode("utf-8")


def sample_game(sample=None):
    sample = sample or load_sample()
    return gamedata.game_part(sample_tree(sample), gamedata.parse_labels(sample_ini(sample)), sample["manifest"])


PROFILE = """<ActionMaps version="1" optionsVersion="2" rebindVersion="2" profileName="T">
 <actionmap name="spaceship_movement">
  <action name="v_pitch"><rebind input="js1_y"/></action>
  <action name="v_strafe_forward"><rebind input="js2_roty"/></action>
  <action name="v_ifcs_vector_decoupling_toggle"><rebind input="js1_ "/></action>
  <action name="v_toggle_landing_system"><rebind input="js1_ "/></action>
  <action name="v_autoland"><rebind input="js2_button10" activationMode="delayed_press"/></action>
  <action name="v_strafe_up"><rebind input="js1_button25"/><rebind input="js1_button26"/></action>
  <action name="v_hidden_bound"><rebind input="js1_button30"/></action>
  <action name="v_strafe_longitudinal"/>
  <action name="v_ifcs_toggle_esp"><rebind input="kb1_e"/></action>
 </actionmap>
 <actionmap name="spaceship_salvage"><action name="v_salvage_reset_gimbal"><rebind input="js1_button16"/></action></actionmap>
 <actionmap name="spaceship_weapons"><action name="v_weapon_preset_fire_guns0"><rebind input="js1_button1"/></action></actionmap>
 <actionmap name="spaceship_mining">
  <action name="v_jettison_volatile_cargo"><rebind input="js2_button1" activationMode="delayed_press"/></action>
  <action name="v_mining_use_consumable1"><rebind input="js1_button12"/></action>
 </actionmap>
 <actionmap name="spaceship_defensive"><action name="v_decoy"/></actionmap>
 <actionmap name="vehicle_driver"><action name="v_brake"><rebind input="js1_ "/></action></actionmap>
 <actionmap name="spaceship_view">
  <action name="v_no_such_action"><rebind input="js1_button3"/></action>
  <action name="v_pitch_mouse"><rebind input="js1_button4"/></action>
 </actionmap>
</ActionMaps>
"""


def profile_of(text=PROFILE):
    return gamedata.profile_bindings(ET.fromstring(text))


def row(rid, inputs, buttons, unbound=False, default="none", **cells):
    r = {"id": rid, "inputs": inputs, "buttons": buttons, "modes": {m: cells.get(m, default) for m in MODES}}
    if unbound:
        r["unbound"] = True
    return r


def built_rig():
    every = {"live": list(MODES), "dead": [], "unknown": []}

    def only(*live, unknown=()):
        return {"live": list(live), "unknown": list(unknown),
                "dead": [m for m in MODES if m not in live and m not in unknown]}

    return {
        "_meta": {"schema": 2},
        "modes": [{"id": m} for m in MODES],
        "maps": {"spaceship_movement": every, "spaceship_defensive": every, "spaceship_mining": only("mining"),
                 "spaceship_salvage": only("salvage"), "spaceship_weapons": only("combat"),
                 "spaceship_targeting": only("combat", unknown=("missile", "scan"))},
        "rows": [
            row("js1-1", ["js1_button1"], [1], combat="primary", mining="variant", salvage="variant"),
            row("js1-y", ["js1_y"], [], default="primary"),
            row("js2-ry", ["js2_roty"], [], default="primary"),
            row("js1-16", ["js1_button16"], [16], combat="primary", salvage="variant"),
            row("js1-26", ["js1_button26"], [26], default="primary"),
            row("js2-10", ["js2_button10"], [10], default="primary"),
            row("js2-1", ["js2_button1"], [1], mining="primary"),
            row("js1-12", ["js1_button12"], [12], combat="primary", mining="variant", salvage="variant"),
            row("js1-5", ["js1_button5"], [5], salvage="primary"),
            row("js2-7", ["js2_button7"], [7], default="unknown"),
            row("js1-21", ["js1_button21"], [21], mining="primary", scan="unknown"),
            row("js1-22", ["js1_button22"], [22], mining="primary"),
            row("js1-57-59", ["js1_button57", "js1_button58", "js1_button59"], [57, 58, 59], unbound=True),
            row("js2-rx", ["js2_rotx"], [], unbound=True),
        ],
    }


def build(game=None, profile=None, rig=None, previous=None, today=TODAY):
    return gamedata.build_actions(sample_game() if game is None else game, profile_of() if profile is None else profile,
                                  built_rig() if rig is None else rig, previous, today=today, code="c0de")


def group(doc, gid):
    return next(g for g in doc["groups"] if g["id"] == gid)


def entry(doc, gid, aid):
    return next((a for a in group(doc, gid)["actions"] if a["id"] == aid), None)


def problems(doc):
    return {(p["kind"], p["map"], p["action"]) for p in doc["_meta"]["problems"]}


def reparse(doc):
    return json.loads(gamedata.dump(doc))


class States(unittest.TestCase):
    """1. Each state, and the edges of "bound"."""

    @classmethod
    def setUpClass(cls):
        cls.doc = build()

    def test_bound_with_the_profiles_input_and_mode(self):
        e = entry(self.doc, "spaceship_movement", "v_autoland")
        self.assertEqual((e["state"], e["input"], e["mode"], e["row"]), ("bound", "js2_button10", "delayed_press", "js2-10"))
        e = entry(self.doc, "spaceship_movement", "v_pitch")
        self.assertEqual((e["state"], e["input"], e["row"]), ("bound", "js1_y", "js1-y"))
        self.assertNotIn("mode", e)

    def test_a_cleared_game_default(self):
        e = entry(self.doc, "spaceship_movement", "v_toggle_landing_system")
        self.assertEqual(e["state"], "cleared")
        self.assertEqual(e["cleared"], {"input": "js1_button12", "row": "js1-12"})
        e = entry(self.doc, "vehicle_driver", "v_brake")
        self.assertEqual((e["state"], e["cleared"]), ("cleared", {"input": "js1_button7"}))

    def test_a_clear_without_a_game_default_is_unbound(self):
        e = entry(self.doc, "spaceship_movement", "v_ifcs_vector_decoupling_toggle")
        self.assertEqual(e["state"], "unbound")
        self.assertIs(e["slot_cleared"], True)
        self.assertNotIn("cleared", e)

    def test_an_unnamed_action_with_a_default_is_stock(self):
        e = entry(self.doc, "default", "respawn")
        self.assertEqual((e["state"], e["stock"]["input"], e["hidden"]), ("stock", "js1_button1", True))

    def test_stock_names_the_row_and_what_else_is_bound_there(self):
        e = entry(self.doc, "spaceship_weapons", "v_weapon_preset_attack")
        self.assertEqual(e["stock"], {"input": "js1_button1", "row": "js1-1",
                                      "with": ["spaceship_weapons/v_weapon_preset_fire_guns0"]})

    def test_the_rest_unbound(self):
        for gid, aid in (("spaceship_movement", "v_strafe_longitudinal"), ("player", "moveforward"),
                         ("spaceship_hud", "v_hud_thing")):
            e = entry(self.doc, gid, aid)
            self.assertEqual(e["state"], "unbound")
            self.assertNotIn("slot_cleared", e)

    def test_a_second_rebind_is_a_multi_bind_and_the_last_wins(self):
        self.assertEqual(entry(self.doc, "spaceship_movement", "v_strafe_up")["input"], "js1_button26")
        self.assertIn(("multi-bind", "spaceship_movement", "v_strafe_up"), problems(self.doc))

    def test_an_action_with_no_rebind_is_as_the_game_has_it(self):
        # <action name="v_decoy"/>: the game's default on button 5 stays live (check counted it as
        # overridden before the builder came).
        e = entry(self.doc, "spaceship_defensive", "v_decoy")
        self.assertEqual((e["state"], e["stock"]["input"], e["stock"]["row"]), ("stock", "js1_button5", "js1-5"))

    def test_a_rebind_to_another_device_leaves_the_joystick_slot(self):
        e = entry(self.doc, "spaceship_movement", "v_ifcs_toggle_esp")
        self.assertEqual(e["state"], "unbound")
        self.assertIn(("other-device", "spaceship_movement", "v_ifcs_toggle_esp"), problems(self.doc))

    def test_more_than_one_default_takes_the_first_plain_one(self):
        e = entry(self.doc, "spaceship_targeting", "v_two_defaults")              # lctrl+button9, then button8
        self.assertEqual((e["state"], e["stock"]["input"]), ("stock", "js1_button8"))
        self.assertIn(("extra-default", "spaceship_targeting", "v_two_defaults"), problems(self.doc))

    def test_unknown_and_wrong_map(self):
        self.assertIn(("unknown", "spaceship_view", "v_no_such_action"), problems(self.doc))
        wrong = [p for p in self.doc["_meta"]["problems"] if p["kind"] == "wrong-map"]
        self.assertEqual(wrong, [{"kind": "wrong-map", "map": "spaceship_view", "action": "v_pitch_mouse",
                                  "inputs": ["js1_button4"], "defined_in": ["spaceship_movement"]}])

    def test_the_state_function_is_the_one_check_uses(self):
        src = inspect.getsource(gamedata.cmd_check)
        self.assertIn("slot_state(", src)
        self.assertIn("bound_inputs(", src)

    def test_check_says_what_the_list_says(self):
        # `check` on a built archive and the built profile: its GHOST lines are exactly the list's
        # stock actions, and a collision names what the list's `with` names.
        with tempfile.TemporaryDirectory() as tmp:
            p4k = write_game(Path(tmp) / "LIVE")
            mapping, _rig = write_inputs(tmp)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                gamedata.main(["check", "--p4k", str(p4k), "--mapping", str(mapping)])
        ghosts = {tuple(ln.split()[1:4:2]) for ln in out.getvalue().splitlines() if ln.startswith("  js1_")}
        doc = build()
        stock = {(g["id"], a["id"]) for g in doc["groups"] for a in g["actions"] if a["state"] == "stock"}
        self.assertEqual(ghosts, stock)
        self.assertIn(("spaceship_defensive", "v_decoy"), ghosts)          # named in the profile, no rebind
        line = next(ln for ln in out.getvalue().splitlines() if "v_weapon_preset_attack" in ln)
        self.assertTrue(line.endswith("<->  spaceship_weapons/v_weapon_preset_fire_guns0"), line)


class Listed(unittest.TestCase):
    """2. Every named action of every scope is listed; an unnamed one only when it touches the stick."""

    def test_every_named_action(self):
        doc = build()
        sample = load_sample()
        labels = gamedata.parse_labels(sample_ini(sample))
        for am in sample["actionmaps"]:
            ids = {a["id"] for a in group(doc, am["name"])["actions"]}
            for a in am["actions"]:
                named = bool(labels.get(a.get("UILabel", "@")[1:].lower()))
                if named:
                    self.assertIn(a["name"], ids, a["name"])
        self.assertIsNotNone(entry(doc, "player", "prone_rollleft"))        # off scope too

    def test_unnamed_only_when_not_unbound(self):
        doc = build()
        self.assertIsNone(entry(doc, "default", "ui_quiet"))
        self.assertIsNone(entry(doc, "spaceship_movement", "v_hidden_plain"))   # a blank name is no name
        self.assertTrue(entry(doc, "spaceship_movement", "v_hidden_bound")["hidden"])
        self.assertTrue(entry(doc, "default", "respawn")["hidden"])
        self.assertEqual(group(doc, "default")["counts"]["hidden"], 1)


class Counts(unittest.TestCase):
    """3. Counts add up per group, per scope and in total."""

    def check(self, doc):
        meta = doc["_meta"]["counts"]
        sums = {s["id"]: dict.fromkeys(gamedata.COUNT_KEYS, 0) for s in doc["scopes"]}
        for g in doc["groups"]:
            c = g["counts"]
            states = [a["state"] for a in g["actions"]]
            self.assertEqual(c["listed"], len(g["actions"]), g["id"])
            self.assertEqual(c["listed"], c["bound"] + c["unbound"] + c["stock"] + c["cleared"], g["id"])
            for s in ("bound", "unbound", "stock", "cleared"):
                self.assertEqual(c[s], states.count(s), (g["id"], s))
            listed_unnamed = sum(1 for a in g["actions"] if a.get("hidden"))
            self.assertEqual(c["named"] + c["hidden"] + listed_unnamed, c["actions"], g["id"])
            for k in gamedata.COUNT_KEYS:
                sums[g["scope"]][k] += c[k]
        for sid, s in sums.items():
            got = dict(meta["scopes"][sid])
            self.assertEqual(got.pop("groups"), sum(1 for g in doc["groups"] if g["scope"] == sid))
            self.assertEqual(got, s, sid)
        total = dict(meta["total"])
        self.assertEqual(total.pop("groups"), len(doc["groups"]))
        self.assertEqual(total, {k: sum(s[k] for s in sums.values()) for k in gamedata.COUNT_KEYS})

    def test_counts(self):
        doc = build()
        self.check(doc)
        movement = group(doc, "spaceship_movement")["counts"]
        self.assertEqual(movement, {"actions": 11, "named": 9, "listed": 10, "bound": 5, "unbound": 4, "stock": 0,
                                    "cleared": 1, "hidden": 1, "new": 0})

    def test_counts_without_the_game(self):
        self.check(build_actions_no_game())


def build_actions_no_game(profile_text=PROFILE):
    return gamedata.build_actions(None, profile_of(profile_text), built_rig(), reparse(build()), today=TODAY, code="c0de")


class Room(unittest.TestCase):
    """4. The room rule, one case per rule."""

    @classmethod
    def setUpClass(cls):
        cls.doc = build()

    def room(self, gid):
        return group(self.doc, gid)["room"]

    def test_an_unbound_row_is_free(self):
        r = self.room("spaceship_movement")
        self.assertEqual(r["buttons"]["free"], ["js1-57-59"])
        self.assertEqual(r["axes"]["free"], ["js2-rx"])

    def test_a_row_live_in_the_groups_mode_is_busy(self):
        r = self.room("spaceship_mining")
        listed = r["buttons"]["free"] + [m["row"] for m in r["buttons"]["maybe"]]
        self.assertNotIn("js2-1", listed)
        self.assertNotIn("js1-1", listed)                 # a variant counts as a job

    def test_unknown_everywhere_against_an_always_live_group_is_busy(self):
        r = self.room("spaceship_movement")
        self.assertEqual(r["buttons"]["maybe"], [])
        self.assertNotIn("js2-7", r["buttons"]["free"])

    def test_unknown_everywhere_against_a_one_mode_group_is_maybe(self):
        self.assertEqual(self.room("spaceship_mining")["buttons"]["maybe"], [{"row": "js2-7", "modes": ["mining"]}])

    def test_a_row_idle_in_the_groups_modes_is_free(self):
        self.assertEqual(self.room("spaceship_mining")["buttons"]["free"], ["js1-16", "js1-57-59"])
        r = self.room("spaceship_targeting")
        self.assertIn("js1-22", r["buttons"]["free"])
        self.assertIn("js2-1", r["buttons"]["free"])
        self.assertIn({"row": "js1-21", "modes": ["scan"]}, r["buttons"]["maybe"])     # unknown where the group may be live
        self.assertIn({"row": "js2-7", "modes": ["combat", "missile", "scan"]}, r["buttons"]["maybe"])

    def test_a_group_with_no_known_mode(self):
        for gid in ("spaceship_hud", "turret_movement", "brand_new_map"):
            g = group(self.doc, gid)
            self.assertIsNone(g["modes"], gid)
            self.assertEqual(g["room"], {"known": False, "buttons": {"free": ["js1-57-59"], "maybe": []},
                                         "axes": {"free": ["js2-rx"], "maybe": []}}, gid)

    def test_no_room_on_an_off_group(self):
        for gid in ("player", "default", "vehicle_driver"):
            g = group(self.doc, gid)
            self.assertNotIn("room", g)
            self.assertNotIn("modes", g)

    def test_a_row_carrying_a_live_default_of_a_ship_group_is_busy_where_it_is_live(self):
        # js1-5 is primary only in salvage: idle in mining, but spaceship_defensive (live everywhere)
        # keeps the game's v_decoy default live on it.
        self.assertNotIn("js1-5", self.room("spaceship_mining")["buttons"]["free"])
        moved = PROFILE.replace('<action name="v_decoy"/>', '<action name="v_decoy"><rebind input="js1_button40"/></action>')
        doc = build(profile=profile_of(moved))
        self.assertIn("js1-5", group(doc, "spaceship_mining")["room"]["buttons"]["free"])

    def test_a_default_of_an_off_group_does_not_count(self):
        # The same live default on js1_button16 (idle in mining): from an on-foot group the row stays
        # free in mining; from a ship group live everywhere it is busy.
        for gid, free in (("player", True), ("spaceship_defensive", False)):
            with self.subTest(group=gid):
                sample = load_sample()
                am = next(m for m in sample["actionmaps"] if m["name"] == gid)
                am["actions"].append({"name": "v_extra_live", "activationMode": "press", "joystick": "button16",
                                      "UILabel": "@ui_brake"})
                doc = build(game=sample_game(sample))
                self.assertEqual(entry(doc, gid, "v_extra_live")["stock"]["row"], "js1-16")
                self.assertEqual("js1-16" in group(doc, "spaceship_mining")["room"]["buttons"]["free"], free)


class Rows(unittest.TestCase):
    """5. `row` is the rig row that lists the input; a bound input no row lists is a no-row problem."""

    def test_row_and_no_row(self):
        doc = build()
        self.assertEqual(entry(doc, "spaceship_mining", "v_mining_use_consumable1")["row"], "js1-12")
        e = entry(doc, "spaceship_movement", "v_hidden_bound")
        self.assertEqual((e["state"], e["input"]), ("bound", "js1_button30"))
        self.assertNotIn("row", e)
        self.assertIn({"kind": "no-row", "map": "spaceship_movement", "action": "v_hidden_bound",
                       "inputs": ["js1_button30"]}, doc["_meta"]["problems"])


class NewActionmap(unittest.TestCase):
    """6. An actionmap not in SCOPE is `new` and in _meta.unsorted."""

    def test_new(self):
        doc = build()
        self.assertEqual(group(doc, "brand_new_map")["scope"], "new")
        self.assertEqual(doc["_meta"]["unsorted"], ["brand_new_map"])
        self.assertEqual(doc["_meta"]["counts"]["scopes"]["new"]["groups"], 1)
        self.assertEqual([s["id"] for s in doc["scopes"]], ["ship", "seat", "new", "off"])
        self.assertEqual(group(doc, "stopwatch")["name"], "stopwatch")
        self.assertIs(group(doc, "stopwatch")["unnamed"], True)


def sample_b():
    """The sample as build B: another version, one named action added, one removed."""
    b = load_sample()
    b["manifest"]["Version"] = "9.9.2.200"
    b["labels"]["ui_mnew"] = "Mining Something New"
    mining = next(m for m in b["actionmaps"] if m["name"] == "spaceship_mining")
    mining["actions"].append({"name": "v_mining_new", "activationMode": "press", "UILabel": "@ui_mnew"})
    # unnamed, but listed (its default is live): a new unnamed action gets no `new` flag
    mining["actions"].append({"name": "v_mining_unnamed_new", "activationMode": "press", "joystick": "button33"})
    salvage = next(m for m in b["actionmaps"] if m["name"] == "spaceship_salvage")
    salvage["actions"] = [a for a in salvage["actions"] if a["name"] != "v_salvage_nudge_up__left"]
    return b


class PatchPath(unittest.TestCase):
    """7. A new build: `previous`, `new` and `removed`, kept by a second run on the same build."""

    def test_patch(self):
        doc_a = reparse(build())
        self.assertIsNone(doc_a["_meta"]["previous"])
        game_b = sample_game(sample_b())
        doc_b = build(game=game_b, previous=doc_a)
        meta = doc_b["_meta"]
        self.assertEqual(meta["previous"], {"version": "9.9.1.100"})
        self.assertEqual(meta["build"]["version"], "9.9.2.200")
        flagged = [(g["id"], a["id"]) for g in doc_b["groups"] for a in g["actions"] if a.get("new")]
        self.assertEqual(flagged, [("spaceship_mining", "v_mining_new")])
        self.assertTrue(entry(doc_b, "spaceship_mining", "v_mining_unnamed_new")["hidden"])    # listed, not flagged
        self.assertEqual(meta["counts"]["total"]["new"], 1)
        self.assertEqual(meta["removed"], [{"group": "spaceship_salvage", "id": "v_salvage_nudge_up__left",
                                            "label": "Nudge left salvage tool up", "state": "unbound"}])
        again = build(game=game_b, previous=reparse(doc_b), today=TODAY + datetime.timedelta(days=3))
        self.assertEqual(again["_meta"]["previous"], meta["previous"])
        self.assertEqual(again["_meta"]["removed"], meta["removed"])
        self.assertEqual([(g["id"], a["id"]) for g in again["groups"] for a in g["actions"] if a.get("new")], flagged)
        self.assertEqual(gamedata.dump(again), gamedata.dump(doc_b))

    def test_no_previous_or_another_schema(self):
        old = reparse(build())
        old["_meta"]["schema"] = 2
        doc = build(game=sample_game(sample_b()), previous=old)
        self.assertIsNone(doc["_meta"]["previous"])
        self.assertEqual(doc["_meta"]["removed"], [])
        self.assertFalse(any(a.get("new") for g in doc["groups"] for a in g["actions"]))


GAME_FIELDS = ("id", "label", "desc", "act", "press", "analog", "keys", "hidden")


class NoGame(unittest.TestCase):
    """8. Without the game's files: the game part of the existing list, the new profile's states."""

    def test_kept(self):
        listed = reparse(build())
        changed = PROFILE.replace('<action name="v_pitch"><rebind input="js1_y"/></action>',
                                  '<action name="v_pitch"><rebind input="js2_x"/></action>'
                                  '<action name="v_hidden_plain"><rebind input="js1_button31"/></action>')
        doc = gamedata.build_actions(None, profile_of(changed), built_rig(), listed, today=TODAY, code="c0de")
        meta = doc["_meta"]
        self.assertIs(meta["game_read"], False)
        for k in ("build", "activation"):
            self.assertEqual(meta[k], listed["_meta"][k])
        self.assertEqual(meta["hash"]["game"], listed["_meta"]["hash"]["game"])
        self.assertEqual([(g["id"], g["name"]) for g in doc["groups"]], [(g["id"], g["name"]) for g in listed["groups"]])
        before = {(g["id"], a["id"]): a for g in listed["groups"] for a in g["actions"]}
        for g in doc["groups"]:
            for a in g["actions"]:
                old = before[(g["id"], a["id"])]
                self.assertEqual({k: a.get(k) for k in GAME_FIELDS}, {k: old.get(k) for k in GAME_FIELDS})
        self.assertEqual(entry(doc, "spaceship_movement", "v_pitch")["input"], "js2_x")
        kinds = problems(doc)
        self.assertIn(("unchecked", "spaceship_movement", "v_hidden_plain"), kinds)
        self.assertIn(("unchecked", "spaceship_view", "v_no_such_action"), kinds)     # not "unknown": not judged
        self.assertNotIn(("unknown", "spaceship_view", "v_no_such_action"), kinds)

    def test_no_game_and_no_list(self):
        with self.assertRaises(gamedata.GameDataError) as cm:
            gamedata.build_actions(None, profile_of(), built_rig(), None, today=TODAY, code="c0de")
        self.assertEqual(cm.exception.exit_code, gamedata.EXIT_NO_GAME)


class Deterministic(unittest.TestCase):
    """9. The same inputs give the same bytes; a build over its own output rewrites nothing."""

    def test_same_bytes(self):
        self.assertEqual(gamedata.dump(build()), gamedata.dump(build()))

    def test_over_its_own_output(self):
        first = gamedata.dump(build())
        later = build(previous=json.loads(first), today=TODAY + datetime.timedelta(days=40))
        self.assertEqual(gamedata.dump(later), first)

    def test_a_moved_hash_moves_the_date(self):
        first = json.loads(gamedata.dump(build()))
        later = build(profile=profile_of(PROFILE.replace("js1_y", "js1_x")), previous=first,
                      today=TODAY + datetime.timedelta(days=40))
        self.assertEqual(later["_meta"]["generated"], (TODAY + datetime.timedelta(days=40)).isoformat())

    def test_the_text_is_lf_utf8_one_action_a_line(self):
        doc = build()
        text = gamedata.dump(doc)
        self.assertNotIn("\r", text)
        self.assertEqual(json.loads(text), json.loads(json.dumps(doc)))
        listed = sum(len(g["actions"]) for g in doc["groups"])
        self.assertEqual(sum(1 for ln in text.split("\n") if ln.startswith('    {"id": ')), listed)


class RealProfileOnSample(unittest.TestCase):
    """10. The checkout's own MOZA.xml and rig.json with the sample game part."""

    def test_every_profile_action_the_sample_knows(self):
        profile = gamedata.read_profile(ROOT / "MOZA.xml")
        rig = gamedata.read_rig(ROOT / "dashboard" / "web" / "rig" / "rig.json")
        game = sample_game()
        doc = gamedata.build_actions(game, profile, rig, None, today=TODAY, code="c0de")
        known = {(g["id"], a["id"]) for g in game["groups"] for a in g["actions"]}
        seen = 0
        for (m, aid), rebinds in profile.items():
            if (m, aid) not in known or not rebinds:
                continue
            seen += 1
            e = entry(doc, m, aid)
            self.assertIsNotNone(e, (m, aid))
            last = [i.strip() for i, _mode in rebinds if i.strip().startswith("js")][-1]
            if gamedata.CLEAR.fullmatch(last):
                self.assertTrue(e["state"] == "cleared" or e.get("slot_cleared"), (m, aid, e))
            else:
                self.assertEqual((e["state"], e["input"]), ("bound", last), (m, aid))
                self.assertIn("row", e, (m, aid))
        self.assertGreaterEqual(seen, 8)


class PressAnalogKeys(unittest.TestCase):
    """25. press, analog and keys on the sample, as game_part() reads it."""

    @classmethod
    def setUpClass(cls):
        cls.game = sample_game()
        cls.by = {(g["id"], a["id"]): a for g in cls.game["groups"] for a in g["actions"]}

    def a(self, gid, aid):
        return self.by[(gid, aid)]

    def test_a_mode_in_each_spelling_is_press(self):
        for gid, aid, act in (("spaceship_movement", "v_autoland", "delayed_press"),
                              ("spaceship_salvage", "v_salvage_reset_gimbal", "press"),
                              ("stopwatch", "stopwatch_trigger", "tap"),
                              ("player", "pl_hud_open_scoreboard", "all")):
            a = self.a(gid, aid)
            self.assertEqual((a["act"], a["press"]), (act, True), aid)

    def test_option_group_is_analog_and_both_is_both(self):
        pitch = self.a("spaceship_movement", "v_pitch")
        self.assertEqual((pitch["press"], pitch["analog"]), (False, True))
        fwd = self.a("spaceship_movement", "v_strafe_forward")
        self.assertEqual((fwd["act"], fwd["press"], fwd["analog"]), ("press+release", True, True))
        roll = self.a("player", "prone_rollleft")
        self.assertEqual((roll["act"], roll["press"], roll["analog"]), ("", False, False))

    def test_mouse_inputs_under_mouse(self):
        self.assertEqual(self.a("spaceship_weapons", "v_weapon_preset_attack")["keys"],
                         {"mouse": ["mouse1"], "pad": ["triggerr_btn"], "js": ["button1"]})
        self.assertEqual(self.a("spaceship_salvage", "v_salvage_toggle_beam_spacing_axis")["keys"], {"mouse": ["lalt+mouse2"]})
        pm = self.a("spaceship_movement", "v_pitch_mouse")
        self.assertEqual((pm["keys"], pm["analog"]), ({"mouse": ["maxis_y"]}, True))
        self.assertEqual(self.a("spaceship_movement", "v_strafe_forward")["keys"], {"kb": ["w"]})

    def test_names_and_descriptions(self):
        pitch = self.a("spaceship_movement", "v_pitch")
        self.assertEqual((pitch["label"], pitch["desc"]), ("Pitch", "Pitch the ship up or down"))
        doc = build()
        self.assertNotIn("desc", entry(doc, "spaceship_movement", "v_autoland"))     # the label again
        self.assertEqual(self.game["activation"]["delayed_press"]["words"], "held for 0.25 s, then it fires once")
        self.assertEqual(self.game["activation"]["smart_toggle"]["words"], "")


# --------------------------------------------------------------------------- archives the tests build
def zip64(entries, extra_len=24, declare=None, cd_off=None, cd_size=None):
    """A small ZIP64 archive with stored entries, as bytes, and its directory's (offset, size).
    declare: {name: (packed, unpacked)} given through the ZIP64 extra field instead of the real sizes."""
    body, records = bytearray(), []
    for e in entries:                                     # (name, data) stored, or (name, data, zstd frame)
        name, data = e[0], e[1]
        packed = e[2] if len(e) > 2 else data
        method = 100 if len(e) > 2 else 0
        raw = name.encode("utf-8")
        lho = len(body)
        body += b"PK\x03\x04" + struct.pack("<HHHHHIIIHH", 20, 0, method, 0, 0, 0, len(packed), len(data), len(raw), 0) \
            + raw + packed
        extra, c32, u32 = b"", len(packed), len(data)
        if declare and name in declare:
            packed, unpacked = declare[name]
            extra, c32, u32 = struct.pack("<HHQQ", 1, 16, unpacked, packed), 0xFFFFFFFF, 0xFFFFFFFF
        pad = extra_len - len(extra)
        if pad >= 4:
            extra += struct.pack("<HH", 0x7777, pad - 4) + b"\x00" * (pad - 4)
        records.append(b"PK\x01\x02" + struct.pack("<HHHHHHIIIHHHHHII", 20, 20, 0, method, 0, 0, 0, c32, u32, len(raw),
                                                   len(extra), 0, 0, 0, 0, lho) + raw + extra)
    cd = b"".join(records)
    off = len(body)
    body += cd
    rec_off = len(body)
    body += b"PK\x06\x06" + struct.pack("<QHHIIQQQQ", 44, 45, 45, 0, 0, len(entries), len(entries),
                                        len(cd) if cd_size is None else cd_size, off if cd_off is None else cd_off)
    body += b"PK\x06\x07" + struct.pack("<IQI", 0, rec_off, 1)
    body += b"PK\x05\x06" + struct.pack("<HHHHIIH", 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0)
    return bytes(body), off, len(cd)


def game_entries(sample=None):
    sample = sample or load_sample()
    return [(gamedata.PROFILE_ENTRY, ET.tostring(sample_tree(sample))), (gamedata.LABELS_ENTRY, sample_ini(sample))]


class Recorder:
    """A file object over bytes that records every read as (position, size asked)."""

    def __init__(self, data):
        self.b = io.BytesIO(data)
        self.reads = []

    def read(self, n=-1):
        self.reads.append((self.b.tell(), n))
        return self.b.read(n)

    def seek(self, off, whence=0):
        return self.b.seek(off, whence)

    def tell(self):
        return self.b.tell()

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


CHUNK, OVERLAP = 160, 112      # a directory record here is 46 + 35 or 36 + 24 = 105 or 106 bytes


class Loader(unittest.TestCase):
    """26. The directory read in pieces, with a piece ending inside the wanted entry's header, its name
    and its extra field."""

    def layout(self, filler_len):
        filler = "f" * filler_len
        data, off, size = zip64([(filler, b"x")] + game_entries())
        start = 46 + filler_len + 24                     # where the profile entry's record starts
        return data, off, size, start

    def test_three_layouts(self):
        name_len = len(gamedata.PROFILE_ENTRY)
        for where, filler_len in (("header", 70), ("name", 30), ("extra field", 5)):
            with self.subTest(where=where):
                data, off, size, start = self.layout(filler_len)
                header, name, extra = (start, start + 46), (start + 46, start + 46 + name_len), \
                    (start + 46 + name_len, start + 46 + name_len + 24)
                span = {"header": header, "name": name, "extra field": extra}[where]
                self.assertTrue(span[0] < CHUNK < span[1], (where, span))         # the first piece ends there
                f = Recorder(data)
                found = gamedata.find_entries(f, [gamedata.PROFILE_ENTRY, gamedata.LABELS_ENTRY], chunk=CHUNK, overlap=OVERLAP)
                for n, content in game_entries():
                    self.assertEqual(gamedata.read_entry(f, found[n], n, limit=1 << 20), content)
                in_cd = [(p, n) for p, n in f.reads if off <= p < off + size]
                self.assertTrue(in_cd)
                self.assertLessEqual(max(n for _p, n in in_cd), CHUNK)
                old = gamedata.read_central_directory(Recorder(data))
                for n, _content in game_entries():
                    self.assertEqual(gamedata.read_entry(Recorder(data), old, n), gamedata.read_entry(f, found[n], n))

    def test_the_module_bounds_are_used(self):
        data, off, size, _start = self.layout(70)
        f = Recorder(data)
        with mock.patch.object(gamedata, "CD_CHUNK", CHUNK), mock.patch.object(gamedata, "CD_OVERLAP", OVERLAP):
            profile_raw, labels_raw = gamedata.read_game_entries(f)
        self.assertEqual([profile_raw, labels_raw], [c for _n, c in game_entries()])
        self.assertLessEqual(max(n for p, n in f.reads if off <= p < off + size), CHUNK)

    def test_without_the_overlap_a_split_record_is_missed(self):
        # The proof that the overlap does the work: with none, the header split is not found.
        data, _off, _size, _start = self.layout(70)
        with self.assertRaises(gamedata.GameDataError):
            gamedata.find_entries(Recorder(data), [gamedata.PROFILE_ENTRY], chunk=CHUNK, overlap=0)


class Limits(unittest.TestCase):
    """27. Damaged or lying archives are the builder's error, and nothing over a limit is read."""

    BAD = {
        "8 GB packed": lambda: zip64(game_entries(), declare={gamedata.PROFILE_ENTRY: (8 << 30, 100)})[0],
        "8 GB unpacked": lambda: zip64(game_entries(), declare={gamedata.PROFILE_ENTRY: (100, 8 << 30)})[0],
        "directory outside the file": lambda: zip64(game_entries(), cd_off=10 ** 12)[0],
        # inside the file, but over the ZIP64 records after it: an archive that lies about its directory
        "directory running over its end record": lambda: zip64(
            game_entries(), cd_size=zip64(game_entries())[2] + 30)[0],
        "a 10-byte file": lambda: b"0123456789",
        "a file of zeros": lambda: b"\x00" * 5000,
    }

    def read_bad(self, data, entry_max=4096):
        """read_game() on these bytes as Data.p4k: (the error, every read as (position, size))."""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Data.p4k"
            p.write_bytes(data)
            rec = []

            def opener(path):
                r = Recorder(Path(path).read_bytes())
                rec.append(r)
                return r

            with mock.patch.object(gamedata, "open_archive", opener), \
                    mock.patch.object(gamedata, "CD_CHUNK", CHUNK), mock.patch.object(gamedata, "CD_OVERLAP", OVERLAP), \
                    mock.patch.object(gamedata, "ENTRY_MAX", entry_max):
                with self.assertRaises(gamedata.GameDataError) as cm:
                    gamedata.read_game(p)
        return cm.exception, [read for r in rec for read in r.reads]

    def test_each(self):
        for what, make in self.BAD.items():
            with self.subTest(what=what):
                data = make()
                err, reads = self.read_bad(data)
                self.assertEqual(err.exit_code, gamedata.EXIT_FAILED, err.message)
                self.assertTrue(reads)
                tail = min(len(data), gamedata.EOCD_TAIL)
                # the end-of-file search is the one read larger than a directory piece
                self.assertEqual([n for _p, n in reads if n > CHUNK and n != tail], [], what)

    def test_an_entry_over_the_limit_inside_the_file(self):
        big = b"y" * 5000
        data, _off, _size = zip64([(gamedata.PROFILE_ENTRY, big), (gamedata.LABELS_ENTRY, b"a=b")])
        err, reads = self.read_bad(data, entry_max=4096)
        self.assertEqual(err.exit_code, gamedata.EXIT_FAILED)
        self.assertIn("the limit is 4096", err.message)
        self.assertEqual([n for _p, n in reads if n >= 4096 and n != min(len(data), gamedata.EOCD_TAIL)], [])

    def test_zstd_limit(self):
        try:
            import zstandard
        except ImportError:
            self.skipTest("no zstandard")
        data = b"abc" * 10000
        frame = zstandard.ZstdCompressor().compress(data)
        self.assertEqual(gamedata.zstd_decompress(frame), data)                 # as build_reference.py calls it
        self.assertEqual(gamedata.zstd_decompress(frame, limit=len(data)), data)
        with self.assertRaises(gamedata.GameDataError) as cm:
            gamedata.zstd_decompress(frame, limit=len(data) - 1)
        self.assertEqual(cm.exception.exit_code, gamedata.EXIT_FAILED)
        with self.assertRaises(gamedata.GameDataError):
            gamedata.zstd_decompress(b"\x28\xb5\x2f\xfd" + b"\xff" * 40, limit=1000)


def write_game(folder, sample=None, version=None):
    """A game folder with a small Data.p4k (stored entries) and a build_manifest.id."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    sample = sample or load_sample()
    manifest = dict(sample["manifest"])
    if version:
        manifest["Version"] = version
    (folder / "Data.p4k").write_bytes(zip64(game_entries(sample))[0])
    (folder / "build_manifest.id").write_text(json.dumps({"Data": manifest}), encoding="utf-8")
    return folder / "Data.p4k"


def write_inputs(folder, profile_text=PROFILE):
    folder = Path(folder)
    (folder / "profile.xml.txt").write_text(profile_text, encoding="utf-8")
    (folder / "rig.json").write_text(json.dumps(built_rig()), encoding="utf-8")
    return folder / "profile.xml.txt", folder / "rig.json"


def run_actions(p4k, mapping, rig, out, *extra, timeout=60, code=None):
    args = ["actions", "--p4k", str(p4k), "--mapping", str(mapping), "--rig", str(rig), "--out", str(out), *extra]
    if "--saved" not in extra:       # never the real saved profile (the default, from the main checkout)
        args += ["--saved", str(Path(out).parent / "no-saved-profile.xml.txt")]
    cmd = [sys.executable, str(GAMEDATA), *args] if code is None else [sys.executable, "-c", code, *args]
    return subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=str(ROOT))


class ChangedUnderTheRead(unittest.TestCase):
    """28. The archive changes under the read: nothing is written, code 15."""

    def test_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p4k = write_game(Path(tmp) / "LIVE")
            mapping, rig = write_inputs(tmp)
            out = Path(tmp) / "rig" / "actions.json"
            args = ["actions", "--p4k", str(p4k), "--mapping", str(mapping), "--rig", str(rig), "--out", str(out)]
            real = gamedata.stat_of
            looks = []

            def moving(path):
                s = real(path)
                if Path(path) == p4k:
                    looks.append(1)
                    if len(looks) > 1 and s:
                        s = [s[0] + 1, s[1]]                # the second look sees another size
                return s

            with mock.patch.object(gamedata, "stat_of", moving), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(gamedata.main(args), gamedata.EXIT_CHANGED)
            self.assertIn("changed while it was read", err.getvalue())
            self.assertFalse(out.exists())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gamedata.main(args), 0)         # unchanged, it is written
            self.assertTrue(out.exists())

    def test_the_build_file_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            p4k = write_game(Path(tmp) / "LIVE")
            real = gamedata.stat_of
            seen = []

            def moving(path):
                s = real(path)
                if Path(path).name == "build_manifest.id":
                    seen.append(1)
                    if len(seen) > 1:
                        s = None                                 # gone at the second look
                return s

            with mock.patch.object(gamedata, "stat_of", moving):
                with self.assertRaises(gamedata.GameDataError) as cm:
                    gamedata.read_game(p4k)
            self.assertEqual(cm.exception.exit_code, gamedata.EXIT_CHANGED)


class ExitCodes(unittest.TestCase):
    """29. The command as a process on broken inputs."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="scdash-actions-")
        cls.p4k = write_game(Path(cls.tmp) / "LIVE")
        cls.mapping, cls.rig = write_inputs(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def out(self, name):
        return Path(self.tmp) / name / "actions.json"

    def test_0_and_the_last_line(self):
        r = run_actions(self.p4k, self.mapping, self.rig, self.out("ok"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout.strip().splitlines()[-1], r"^done in \d+\.\d\d s, peak (\d+ MB|not known)$")
        doc = json.loads(self.out("ok").read_text(encoding="utf-8"))
        self.assertIs(doc["_meta"]["game_read"], True)
        self.assertEqual(doc["_meta"]["build"]["version"], "9.9.1.100")
        r = run_actions(self.p4k, self.mapping, self.rig, self.out("ok"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("is current", r.stdout)

    def test_11_no_archive_and_no_list(self):
        r = run_actions(Path(self.tmp) / "nowhere" / "Data.p4k", self.mapping, self.rig, self.out("e11"))
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertFalse(self.out("e11").exists())

    def test_0_with_game_read_false_when_a_list_exists(self):
        out = self.out("kept")
        self.assertEqual(run_actions(self.p4k, self.mapping, self.rig, out).returncode, 0)
        r = run_actions(Path(self.tmp) / "nowhere" / "Data.p4k", self.mapping, self.rig, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("game part of the existing list is kept", r.stdout)
        self.assertIs(json.loads(out.read_text(encoding="utf-8"))["_meta"]["game_read"], False)

    def test_13_no_rig_or_another_schema(self):
        r = run_actions(self.p4k, self.mapping, Path(self.tmp) / "none.json", self.out("e13"))
        self.assertEqual(r.returncode, 13)
        # a failure ends with its cost on stdout too, and says in words what failed on stderr
        self.assertRegex(r.stdout.strip().splitlines()[-1], r"^done in \d+\.\d\d s, peak ")
        self.assertIn("rig.json cannot be used", r.stderr.strip().splitlines()[-1])
        one = Path(self.tmp) / "rig1.json"
        rig = built_rig()
        rig["_meta"]["schema"] = 1
        one.write_text(json.dumps(rig), encoding="utf-8")
        self.assertEqual(run_actions(self.p4k, self.mapping, one, self.out("e13")).returncode, 13)
        self.assertFalse(self.out("e13").exists())

    def test_14_a_profile_that_is_not_xml(self):
        bad = Path(self.tmp) / "bad.xml.txt"
        bad.write_text("this is not <xml", encoding="utf-8")
        self.assertEqual(run_actions(self.p4k, bad, self.rig, self.out("e14")).returncode, 14)

    def test_16_damaged_archives(self):
        for what, make in Limits.BAD.items():
            with self.subTest(what=what):
                folder = Path(self.tmp) / ("bad-" + what.replace(" ", "_"))
                folder.mkdir()
                (folder / "Data.p4k").write_bytes(make())
                r = run_actions(folder / "Data.p4k", self.mapping, self.rig, self.out("e16"))
                self.assertEqual(r.returncode, 16, (what, r.stdout, r.stderr))
                self.assertFalse(self.out("e16").exists())

    def test_17_own_time_limit(self):
        code = ("import sys, time; sys.path.insert(0, %r); import gamedata; "
                "gamedata.load_game_data = lambda p: time.sleep(60); "
                "sys.exit(gamedata.main(sys.argv[1:]))" % str(TOOLS))
        t0 = time.monotonic()
        r = run_actions(self.p4k, self.mapping, self.rig, self.out("e17"), "--time-limit", "1", code=code)
        self.assertEqual(r.returncode, 17, r.stderr)
        self.assertLess(time.monotonic() - t0, 30)
        self.assertIn("time limit", r.stderr)
        self.assertFalse(self.out("e17").exists())

    def test_10_check_after_a_binding_change(self):
        out = self.out("check")
        self.assertEqual(run_actions(self.p4k, self.mapping, self.rig, out).returncode, 0)
        before = out.read_bytes()
        self.assertEqual(run_actions(self.p4k, self.mapping, self.rig, out, "--check").returncode, 0)
        changed = Path(self.tmp) / "changed.xml.txt"
        changed.write_text(PROFILE.replace("js2_button10", "js2_button9"), encoding="utf-8")
        r = run_actions(self.p4k, changed, self.rig, out, "--check")
        self.assertEqual(r.returncode, 10, r.stderr)
        self.assertIn("would change", r.stdout)
        self.assertEqual(out.read_bytes(), before)                       # --check writes nothing

    def test_a_killed_runs_temporary_file_is_swept(self):
        # F8: only a leftover a minute old goes; another run's file in flight (fresh) stays.
        out = self.out("sweep")
        out.parent.mkdir(parents=True)
        stale = out.parent / (".actions.json.abc123" + gamedata.PART)
        stale.write_bytes(b"half")
        old = time.time() - 2 * gamedata.SWEEP_AGE
        os.utime(stale, (old, old))
        fresh = out.parent / (".actions.json.def456" + gamedata.PART)
        fresh.write_bytes(b"another run's, in flight")
        other = out.parent / "keep.part"
        other.write_bytes(b"not ours")
        self.assertEqual(run_actions(self.p4k, self.mapping, self.rig, out).returncode, 0)
        self.assertFalse(stale.exists())
        self.assertTrue(fresh.exists())
        self.assertTrue(other.exists())

    def test_f6_no_build_file_is_an_error(self):
        for what in ("missing", "not json", "no version"):
            with self.subTest(what=what):
                folder = Path(self.tmp) / ("nomanifest-" + what.replace(" ", "_"))
                p4k = write_game(folder)
                m = folder / "build_manifest.id"
                if what == "missing":
                    m.unlink()
                else:
                    m.write_text("{" if what == "not json" else '{"Data": {"Branch": "x"}}', encoding="utf-8")
                r = run_actions(p4k, self.mapping, self.rig, self.out("f6"))
                self.assertEqual(r.returncode, 16, r.stderr)
                self.assertIn("build_manifest.id", r.stderr)
                self.assertFalse(self.out("f6").exists())

    def test_f7_a_path_outside_the_code_page_with_piped_output(self):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        out = Path(self.tmp) / "Hyūn 中" / "actions.json"
        args = ["actions", "--p4k", str(self.p4k), "--mapping", str(self.mapping), "--rig", str(self.rig), "--out", str(out)]
        r = subprocess.run([sys.executable, str(GAMEDATA), *args], capture_output=True, timeout=60, cwd=str(ROOT), env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(out.exists())
        self.assertNotIn(b"Traceback", r.stderr)
        bad_rig = out.parent / "none.json"
        r = subprocess.run([sys.executable, str(GAMEDATA), *args[:6], str(bad_rig), "--out", str(out)],
                           capture_output=True, timeout=60, cwd=str(ROOT), env=env)
        self.assertEqual(r.returncode, 13)
        self.assertNotIn(b"Traceback", r.stderr)

    def test_time_limit_values(self):
        for bad in ("inf", "nan", "-1"):
            self.assertEqual(run_actions(self.p4k, self.mapping, self.rig, self.out("tl"), "--time-limit", bad).returncode, 2)


def zstd_or_skip(test):
    try:
        import zstandard
    except ImportError:
        test.skipTest("no zstandard")
    return zstandard


class FixRound(unittest.TestCase):
    """The review of 2026-11-28 (T038): F1 to F3, and the tests its surviving mutations asked for."""

    def run_main(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = gamedata.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def zstd_game(self, folder, cut=None, unpacked=None):
        """A game folder whose two entries are zstd frames; `cut` = (entry, frame bytes kept)."""
        z = zstd_or_skip(self)
        entries = []
        for n, d in game_entries():
            frame = z.ZstdCompressor().compress(d)
            if cut and n == cut[0]:
                frame = frame[:cut[1](len(frame))]
            entries.append((n, d, frame))
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        data = zip64(entries, declare={n: (len(f), unpacked) for n, _d, f in entries} if unpacked else None)[0]
        (folder / "Data.p4k").write_bytes(data)
        (folder / "build_manifest.id").write_text(json.dumps({"Data": load_sample()["manifest"]}), encoding="utf-8")
        return folder / "Data.p4k"

    def test_f1_whole_frames_read_and_a_cut_frame_is_error_16(self):
        with tempfile.TemporaryDirectory() as tmp:
            mapping, rig = write_inputs(tmp)
            ok = self.zstd_game(Path(tmp) / "ok")
            out = Path(tmp) / "ok.json"
            code, _o, err = self.run_main("actions", "--p4k", str(ok), "--mapping", str(mapping), "--rig", str(rig), "--out", str(out))
            self.assertEqual(code, 0, err)
            self.assertGreater(json.loads(out.read_text(encoding="utf-8"))["_meta"]["counts"]["total"]["named"], 20)
            for entry_, keep in ((gamedata.LABELS_ENTRY, lambda n: n * 6 // 10), (gamedata.LABELS_ENTRY, lambda n: n - 5),
                                 (gamedata.PROFILE_ENTRY, lambda n: n * 6 // 10)):
                with self.subTest(entry=entry_):
                    p = self.zstd_game(Path(tmp) / "cut", cut=(entry_, keep))
                    out2 = Path(tmp) / "cut.json"
                    code, _o, err = self.run_main("actions", "--p4k", str(p), "--mapping", str(mapping), "--rig", str(rig),
                                                  "--out", str(out2))
                    self.assertEqual(code, 16, err)
                    self.assertFalse(out2.exists())

    def test_f1_a_frame_longer_than_the_directory_says(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.zstd_game(Path(tmp) / "long", unpacked=10)
            with self.assertRaises(gamedata.GameDataError) as cm:
                gamedata.read_game(p)
            self.assertEqual(cm.exception.exit_code, 16)
            self.assertIn("the directory says 10", cm.exception.message)

    def test_f2_a_damaged_list_is_no_list(self):
        def damage(doc, how):
            if how == "an action that is not an object":
                doc["groups"][0]["actions"][0] = 5
            elif how == "build a string":
                doc["_meta"]["build"] = "4.10"
            elif how == "removed a number":
                doc["_meta"]["removed"] = 3
            elif how == "named a string":
                doc["groups"][0]["counts"]["named"] = "9"
            elif how == "keys a list":
                doc["groups"][0]["actions"][0]["keys"] = ["w"]
            elif how == "hash a list":
                doc["_meta"]["hash"] = []
            return doc
        hows = ("an action that is not an object", "build a string", "removed a number", "named a string",
                "keys a list", "hash a list")
        with tempfile.TemporaryDirectory() as tmp:
            p4k = write_game(Path(tmp) / "LIVE")
            mapping, rig = write_inputs(tmp)
            good = gamedata.dump(build())
            for how in hows:
                with self.subTest(how=how):
                    doc = damage(json.loads(good), how)
                    self.assertFalse(gamedata.usable_list(doc))
                    out = Path(tmp) / "list.json"
                    text = json.dumps(doc)
                    out.write_text(text, encoding="utf-8")
                    code, o, err = self.run_main("actions", "--p4k", str(Path(tmp) / "none" / "Data.p4k"), "--mapping",
                                                 str(mapping), "--rig", str(rig), "--out", str(out))
                    self.assertEqual(code, 11, err)                                   # no game: no list to keep
                    self.assertEqual(out.read_text(encoding="utf-8"), text)
                    code, o, err = self.run_main("actions", "--p4k", str(p4k), "--mapping", str(mapping), "--rig", str(rig),
                                                 "--out", str(out))
                    self.assertEqual(code, 0, err)                                    # with the game: rebuilt
                    self.assertIn("damaged", o)
                    self.assertTrue(gamedata.usable_list(json.loads(out.read_text(encoding="utf-8"))))

    def test_f3_the_directory_size_is_capped(self):
        data, off, size = zip64(game_entries())
        f = Recorder(data)
        with mock.patch.object(gamedata, "CD_MAX", size - 1):
            with self.assertRaises(gamedata.GameDataError) as cm:
                gamedata.find_entries(f, [gamedata.PROFILE_ENTRY])
        self.assertIn("the limit is", cm.exception.message)
        self.assertEqual([r for r in f.reads if off <= r[0] < off + size], [])          # not one piece read
        self.assertEqual(gamedata.CD_MAX, 2 * 1024 ** 3)

    def test_x1_x2_the_archive_can_be_renamed_and_deleted_while_held(self):
        if sys.platform != "win32":
            self.skipTest("the sharing mode is Windows' own")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Data.p4k"
            p.write_bytes(b"x" * 100)
            code = "import os, sys; os.replace(sys.argv[1], sys.argv[2]); os.remove(sys.argv[2])"
            with gamedata.open_archive(p) as f:
                f.read(10)
                r = subprocess.run([sys.executable, "-c", code, str(p), str(p) + ".moved"], capture_output=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(p.exists())

    def test_x2_x30_both_game_files_are_opened_shared(self):
        with tempfile.TemporaryDirectory() as tmp:
            p4k = write_game(Path(tmp) / "LIVE")
            seen = []
            real = gamedata.open_shared

            def spy(path):
                seen.append(Path(path).name)
                return real(path)

            with mock.patch.object(gamedata, "open_shared", spy):
                gamedata.read_game(p4k)
        self.assertEqual(sorted(set(seen)), ["Data.p4k", "build_manifest.id"])

    def test_x3_the_archive_is_closed_after_the_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            p4k = write_game(Path(tmp) / "LIVE")
            held = []
            real = gamedata.open_archive

            def keep(path):
                held.append(real(path))
                return held[-1]

            with mock.patch.object(gamedata, "open_archive", keep):
                gamedata.load_game_data(p4k)
            self.assertEqual(len(held), 1)
            self.assertTrue(held[0].closed)

    def test_x5_an_entry_running_past_the_end_is_not_read(self):
        data, _off, _size = zip64(game_entries(), declare={gamedata.PROFILE_ENTRY: (10 ** 6, 100)})
        f = Recorder(data)
        found = gamedata.find_entries(f, [gamedata.PROFILE_ENTRY])
        with self.assertRaises(gamedata.GameDataError):
            gamedata.read_entry(f, found[gamedata.PROFILE_ENTRY], gamedata.PROFILE_ENTRY, limit=1 << 22)
        start = 30 + len(gamedata.PROFILE_ENTRY)                     # the first entry's data
        self.assertEqual([r for r in f.reads if r[0] == start], [])

    def test_x6_a_js2_clear(self):
        doc = build(profile=profile_of(PROFILE.replace(
            '<action name="v_toggle_landing_system"><rebind input="js1_ "/>',
            '<action name="v_toggle_landing_system"><rebind input="js2_ "/>')))
        self.assertEqual(entry(doc, "spaceship_movement", "v_toggle_landing_system")["state"], "cleared")

    def test_x8_a_game_part_with_no_action_is_an_error(self):
        for xml in ("<profile/>", '<profile><actionmap name="spaceship_hud"/></profile>'):
            with self.assertRaises(gamedata.GameDataError) as cm:
                gamedata.game_part(ET.fromstring(xml), {}, load_sample()["manifest"])
            self.assertEqual(cm.exception.exit_code, 16)

    def test_x10_x11_the_archive_really_changed_during_the_read(self):
        for what in ("time only", "size only"):
            with self.subTest(what=what), tempfile.TemporaryDirectory() as tmp:
                p4k = write_game(Path(tmp) / "LIVE")
                mapping, rig = write_inputs(tmp)
                out = Path(tmp) / "out.json"
                real = gamedata.load_game_data

                def changing(p):
                    got = real(p)
                    st = os.stat(p4k)
                    if what == "time only":
                        os.utime(p4k, ns=(st.st_atime_ns, st.st_mtime_ns + 5 * 10 ** 9))
                    else:
                        with open(p4k, "ab") as f:
                            f.write(b"\0")
                        os.utime(p4k, ns=(st.st_atime_ns, st.st_mtime_ns))
                    return got

                with mock.patch.object(gamedata, "load_game_data", changing):
                    code, _o, err = self.run_main("actions", "--p4k", str(p4k), "--mapping", str(mapping), "--rig",
                                                  str(rig), "--out", str(out))
                self.assertEqual(code, 15, err)
                self.assertFalse(out.exists())

    def test_x14_hash_game_moves_with_a_label_or_a_description(self):
        base = build()["_meta"]["hash"]["game"]
        for key in ("ui_esp", "ui_dec_desc"):
            s = load_sample()
            s["labels"][key] += " (new)"
            self.assertNotEqual(build(game=sample_game(s))["_meta"]["hash"]["game"], base, key)

    def test_x18_a_multi_binds_lost_input_binds_nothing(self):
        s = load_sample()
        next(m for m in s["actionmaps"] if m["name"] == "spaceship_defensive")["actions"].append(
            {"name": "v_on_25", "activationMode": "press", "joystick": "button25", "UILabel": "@ui_decoy"})
        e = entry(build(game=sample_game(s)), "spaceship_defensive", "v_on_25")
        self.assertEqual(e["stock"]["input"], "js1_button25")
        self.assertNotIn("with", e["stock"])           # v_strafe_up's first rebind (js1_button25) is lost

    def test_x19_x20_the_old_calls_have_no_limit(self):
        self.assertIsNone(inspect.signature(gamedata.zstd_decompress).parameters["limit"].default)
        self.assertIsNone(inspect.signature(gamedata.read_entry).parameters["limit"].default)

    def test_x21_check_and_catalog_exit_1_on_a_loader_error(self):
        missing = os.path.join(tempfile.gettempdir(), "no-such-folder-t002", "Data.p4k")
        for command in ("check", "catalog"):
            code, _o, err = self.run_main(command, "--p4k", missing)
            self.assertEqual(code, 1, command)
            self.assertIn("Data.p4k not found", err)

    def test_x22_an_unbound_row_carrying_a_live_default_is_not_free(self):
        s = load_sample()
        next(m for m in s["actionmaps"] if m["name"] == "spaceship_defensive")["actions"].append(
            {"name": "v_on_lever", "activationMode": "press", "joystick": "button57", "UILabel": "@ui_decoy"})
        doc = build(game=sample_game(s))
        self.assertEqual(entry(doc, "spaceship_defensive", "v_on_lever")["stock"]["row"], "js1-57-59")
        self.assertNotIn("js1-57-59", group(doc, "spaceship_mining")["room"]["buttons"]["free"])

    def test_x26_hash_profile_moves_with_an_activation_mode(self):
        a = build()["_meta"]["hash"]["profile"]
        b = build(profile=profile_of(PROFILE.replace('activationMode="delayed_press"/></action>\n  <action name="v_strafe_up"',
                                                     'activationMode="tap"/></action>\n  <action name="v_strafe_up"')))
        self.assertNotEqual(b["_meta"]["hash"]["profile"], a)

    def test_x27_an_action_named_twice_in_one_map_is_listed_once(self):
        s = load_sample()
        hud = next(m for m in s["actionmaps"] if m["name"] == "spaceship_hud")
        hud["actions"].append({"name": "v_hud_thing", "activationMode": "tap", "UILabel": "@ui_brake"})
        g = group(build(game=sample_game(s)), "spaceship_hud")
        self.assertEqual([(a["id"], a["label"]) for a in g["actions"]], [("v_hud_thing", "Cycle HUD Thing")])

    def test_x29_no_zstd_decoder_is_12(self):
        with mock.patch.dict(sys.modules, {"zstandard": None, "compression": None, "compression.zstd": None}):
            with self.assertRaises(gamedata.GameDataError) as cm:
                gamedata.zstd_decompress(b"\x28\xb5\x2f\xfd" + b"\0" * 8, limit=100)
        self.assertEqual(cm.exception.exit_code, 12)

    def test_x31_the_list_is_written_through_a_temporary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p4k = write_game(Path(tmp) / "LIVE")
            mapping, rig = write_inputs(tmp)
            out = Path(tmp) / "out.json"
            with mock.patch.object(gamedata.os, "replace", wraps=os.replace) as rep:
                code, _o, err = self.run_main("actions", "--p4k", str(p4k), "--mapping", str(mapping), "--rig", str(rig),
                                              "--out", str(out))
            self.assertEqual(code, 0, err)
            (src, dst), _kw = rep.call_args
            self.assertEqual(Path(dst), out)
            self.assertTrue(Path(src).name.startswith("." + out.name + ".") and str(src).endswith(gamedata.PART))

    def test_x32_text_is_written_as_itself(self):
        s = load_sample()
        s["labels"]["ui_hudx"] = "Hyūn HUD"
        text = gamedata.dump(build(game=sample_game(s)))
        self.assertIn("Hyūn HUD", text)
        self.assertNotIn("\\u016b", text)

    def test_x4_an_entry_declaring_too_much_unpacked_is_not_decoded(self):
        z = zstd_or_skip(self)
        d = b"abc" * 100
        frame = z.ZstdCompressor().compress(d)
        data = zip64([(gamedata.PROFILE_ENTRY, d, frame)], declare={gamedata.PROFILE_ENTRY: (len(frame), 8 << 30)})[0]
        f = Recorder(data)
        found = gamedata.find_entries(f, [gamedata.PROFILE_ENTRY])
        with mock.patch.object(gamedata, "zstd_decompress", side_effect=AssertionError("decoded")) as dec:
            with self.assertRaises(gamedata.GameDataError):
                gamedata.read_entry(f, found[gamedata.PROFILE_ENTRY], gamedata.PROFILE_ENTRY, limit=1 << 20)
        dec.assert_not_called()

    def test_x15_a_kept_new_flag_on_an_unnamed_action_is_dropped(self):
        listed = reparse(build())
        next(a for a in group(listed, "default")["actions"] if a["id"] == "respawn")["new"] = True
        self.assertNotIn("new", entry(build(previous=listed), "default", "respawn"))

    def test_x35_a_longer_name_that_starts_with_the_wanted_one(self):
        decoy = (gamedata.PROFILE_ENTRY + ".bak", b"<decoy/>")
        data, _off, _size = zip64([decoy] + game_entries())
        f = Recorder(data)
        found = gamedata.find_entries(f, [gamedata.PROFILE_ENTRY], chunk=CHUNK, overlap=OVERLAP)
        rec = found[gamedata.PROFILE_ENTRY]
        self.assertEqual(rec[46:46 + len(gamedata.PROFILE_ENTRY) + 1], gamedata.PROFILE_ENTRY.encode() + b"\x77")
        self.assertEqual(gamedata.read_entry(f, rec, gamedata.PROFILE_ENTRY, limit=1 << 20), game_entries()[0][1])


class KeptInterfaces(unittest.TestCase):
    """30. What dashboard/reference/build_reference.py imports stays, with its signatures."""

    def test_signatures(self):
        params = lambda fn: list(inspect.signature(fn).parameters)       # noqa: E731
        self.assertEqual(params(gamedata.read_central_directory), ["f"])
        self.assertEqual(params(gamedata.read_entry)[:3], ["f", "cd", "name"])
        self.assertEqual(params(gamedata.zstd_decompress)[:1], ["data"])
        self.assertEqual(params(gamedata.cryxml_to_tree), ["buf"])
        self.assertEqual(params(gamedata.build_info), ["p4k"])
        for fn, n in ((gamedata.read_entry, 3), (gamedata.zstd_decompress, 1)):
            extra = list(inspect.signature(fn).parameters.values())[n:]
            self.assertTrue(all(p.default is not inspect.Parameter.empty for p in extra), fn)
        self.assertEqual(gamedata.PROFILE_ENTRY, "Data\\Libs\\Config\\defaultProfile.xml")
        self.assertEqual(gamedata.LABELS_ENTRY, "Data\\Localization\\english\\global.ini")
        self.assertTrue(hasattr(gamedata, "LIVE"))

    def test_the_loaders_errors_end_a_program_as_sys_exit_did(self):
        self.assertTrue(issubclass(gamedata.GameDataError, SystemExit))
        code = "import io, sys; sys.path.insert(0, %r); import gamedata; gamedata.read_central_directory(io.BytesIO(b'0' * 10))" % str(TOOLS)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr.strip(), "Not a ZIP64 archive (no end-of-central-directory locator found).")

    def test_the_old_directory_read_on_a_built_archive(self):
        data, off, size = zip64(game_entries())
        self.assertEqual(gamedata.read_central_directory(io.BytesIO(data)), data[off:off + size])


# --------------------------------------------------------------------------- inputs (plan T781, stage K1a)
def inputs_sample():
    """The sample with a map of the forms the inputs read: a device child element with its own mode, an
    <inputdata> list, head tracking, an action with a key on all three devices, an unknown token."""
    s = load_sample()
    s["labels"].update({"ui_g_view": "View", "ui_ads": "Precision", "ui_all3": "All three", "ui_hmd": "Head",
                        "ui_same": "Same mode", "ui_odd": "Odd key", "ui_mixed": "Mixed"})
    s["actionmaps"].append({"name": "spaceship_view", "UILabel": "@ui_g_view", "actions": [
        {"name": "v_ads_toggle", "activationMode": "tap", "keyboard": "mouse2", "UILabel": "@ui_ads",
         "children": [{"tag": "gamepad", "activationMode": "hold", "input": "triggerl_btn"}]},
        {"name": "v_all3", "activationMode": "press", "keyboard": "c", "mouse": "mwheel_up", "gamepad": "dpad_up",
         "UILabel": "@ui_all3"},
        {"name": "v_hmd", "keyboard": "HMD_Yaw", "gamepad": "thumbrx", "UILabel": "@ui_hmd"},
        {"name": "v_same", "activationMode": "tap", "UILabel": "@ui_same",
         "children": [{"tag": "gamepad", "activationMode": "tap", "input": "a"},
                      {"tag": "keyboard", "children": [{"tag": "inputdata", "input": "enter"},
                                                       {"tag": "inputdata", "input": "np_enter"},
                                                       {"tag": "inputdata", "input": "enter"}]}]},
        {"name": "v_odd", "activationMode": "press", "keyboard": "lalt+zzkey", "gamepad": "a", "UILabel": "@ui_odd"},
        {"name": "v_odd_unlisted", "keyboard": "zzkey"},
        {"name": "v_mixed", "activationMode": "press", "keyboard": "mouse3", "UILabel": "@ui_mixed",
         "children": [{"tag": "keyboard", "input": "x"}]},
    ]})
    return s


def saved_doc(rebinds, *, maps=None):
    """A saved profile as the game writes it: <ActionMaps><ActionProfiles><actionmap>..., one <action> per
    (map, action, [(input, mode)]) entry."""
    out = ['<ActionMaps><ActionProfiles version="1" profileName="default">']
    for m, a, rbs in rebinds:
        out.append('<actionmap name="%s"><action name="%s">%s</action></actionmap>' % (m, a, "".join(
            '<rebind input="%s"%s/>' % (i, ' activationMode="%s"' % md if md else "") for i, md in rbs)))
    out.append("</ActionProfiles></ActionMaps>")
    return "".join(out)


class SavedFile:
    """A saved profile written into a temporary folder as .xml.txt (no .xml copy under the repo)."""

    def __init__(self, text=None, raw=None):
        self.dir = tempfile.mkdtemp(prefix="scdash-saved-")
        self.path = Path(self.dir) / "actionmaps.xml.txt"
        if raw is not None:
            self.path.write_bytes(raw)
        elif text is not None:
            self.path.write_text(text, encoding="utf-8")

    def read(self):
        try:
            return gamedata.read_saved(self.path)
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)


def ibuild(saved=None, previous=None, today=TODAY, sample=None, profile=None):
    return gamedata.build_actions(sample_game(sample or inputs_sample()), profile_of() if profile is None else profile,
                                  built_rig(), previous, today=today, code="c0de", saved=saved)


def saved_of(rebinds):
    return SavedFile(saved_doc(rebinds)).read()


def ins(doc, gid, aid):
    return entry(doc, gid, aid).get("inputs")


def by_dev(doc, gid, aid, dev):
    return [i for i in ins(doc, gid, aid) if i["dev"] == dev]


class Inputs(unittest.TestCase):
    """KY-D1 to KY-D3, KY-W5: the stock inputs of each listed action."""

    @classmethod
    def setUpClass(cls):
        cls.doc = reparse(ibuild())

    def test_d1_each_stock_input_once_in_order(self):
        n = 0
        for g in self.doc["groups"]:
            for a in g["actions"]:
                keys = a.get("keys", {})
                want = [(d, r) for d in ("kb", "mouse", "pad") for r in dict.fromkeys(keys.get(d, []))
                        if not r.lower().startswith("hmd_")]
                got = [(i["dev"], i["raw"]) for i in a.get("inputs", [])]
                self.assertEqual(got, want, (g["id"], a["id"]))
                self.assertEqual("inputs" in a, bool(want), (g["id"], a["id"]))
                n += bool(want)
        self.assertGreater(n, 10)
        self.assertNotIn("inputs", entry(self.doc, "spaceship_defensive", "v_decoy"))      # joystick only
        self.assertEqual([(i["dev"], i["raw"]) for i in ins(self.doc, "spaceship_view", "v_same")],
                         [("kb", "enter"), ("kb", "np_enter"), ("pad", "a")])           # an <inputdata> once

    def test_d1_order_kb_mouse_pad(self):
        self.assertEqual([i["dev"] for i in ins(self.doc, "spaceship_view", "v_all3")], ["kb", "mouse", "pad"])
        self.assertEqual([(i["dev"], i["raw"]) for i in ins(self.doc, "spaceship_view", "v_mixed")],
                         [("kb", "x"), ("mouse", "mouse3")])                # written mouse first, in one slot

    def test_d2_a_device_elements_own_mode_only_where_it_differs(self):
        mouse, pad = ins(self.doc, "spaceship_view", "v_ads_toggle")
        self.assertEqual((mouse["dev"], mouse["raw"], mouse["parts"]), ("mouse", "mouse2", ["Right mouse button"]))
        self.assertNotIn("mode", mouse)
        self.assertEqual((pad["dev"], pad["parts"], pad["mode"]), ("pad", ["LT"], "hold"))
        self.assertTrue(all("mode" not in i for i in ins(self.doc, "spaceship_view", "v_same")))   # tap on tap
        self.assertTrue(all(i["src"] == "stock" for g in self.doc["groups"] for a in g["actions"]
                            for i in a.get("inputs", [])))

    def test_d3_a_mouse_input_in_the_keyboard_attribute_is_mouse(self):
        self.assertEqual(ins(self.doc, "spaceship_salvage", "v_salvage_toggle_beam_spacing_axis"),
                         [{"dev": "mouse", "raw": "lalt+mouse2", "parts": ["Left Alt", "Right mouse button"],
                           "src": "stock"}])
        self.assertEqual(ins(self.doc, "spaceship_movement", "v_pitch_mouse")[0]["axis"], True)
        self.assertEqual(ins(self.doc, "spaceship_movement", "v_pitch")[0]["axis"], True)          # thumbry
        self.assertNotIn("axis", ins(self.doc, "spaceship_view", "v_all3")[1])                     # mwheel_up

    def test_w5_head_tracking_is_in_no_inputs(self):
        self.assertEqual([(i["dev"], i["raw"]) for i in ins(self.doc, "spaceship_view", "v_hmd")], [("pad", "thumbrx")])
        text = gamedata.dump(self.doc).lower()
        self.assertNotIn('"raw": "hmd_', text)

    def test_the_game_part_keeps_each_binding_with_its_slot_and_mode(self):
        g = sample_game(inputs_sample())
        a = next(a for gr in g["groups"] if gr["id"] == "spaceship_view" for a in gr["actions"] if a["id"] == "v_ads_toggle")
        self.assertEqual(a["binds"], [["keyboard", "mouse2", None], ["gamepad", "triggerl_btn", "hold"]])
        self.assertEqual(a["keys"], {"mouse": ["mouse2"], "pad": ["triggerl_btn"]})       # keys as before


class Words(unittest.TestCase):
    """KY-W1, KY-W3, KY-W4."""

    def test_w1(self):
        kp = gamedata.key_parts
        self.assertEqual(kp("kb", "f5+lalt"), ["Left Alt", "F5"])
        self.assertEqual(kp("kb", "ralt+K"), ["Right Alt", "K"])
        self.assertEqual(kp("pad", "shoulderl+back"), ["LB", "View"])
        self.assertEqual(kp("pad", "shoulderl"), ["LB"])
        self.assertEqual(kp("mouse", "lalt+maxis_z"), ["Left Alt", "Mouse wheel"])
        self.assertEqual(kp("kb", "u+lshift"), ["Left Shift", "U"])
        self.assertEqual(kp("kb", "np_7"), ["Num 7"])
        self.assertEqual(kp("pad", "shoulderr+shoulderl"), ["RB", "LB"])          # shoulderl last: not a modifier

    def test_w3_an_unknown_token(self):
        missing = []
        self.assertEqual(gamedata.key_parts("kb", "zzkey", missing), ["ZZKEY"])
        self.assertEqual(gamedata.key_parts("kb", "lalt+zz-k<y>", missing), ["Left Alt", "ZZKY"])
        self.assertEqual(missing, [("kb", "zzkey"), ("kb", "zz-k<y>")])
        doc = ibuild()
        self.assertEqual(ins(doc, "spaceship_view", "v_odd")[0]["parts"], ["Left Alt", "ZZKEY"])
        found = [p for p in doc["_meta"]["problems"] if p["kind"] == "unworded-key"]
        self.assertEqual(found, [{"kind": "unworded-key", "token": "zzkey", "dev": "kb"}])   # twice in the build, once

    def test_w4_tags(self):
        tags = {k: v["tag"] for k, v in sample_game()["activation"].items()}
        self.assertEqual(tags, {"press": "", "tap": "tap", "delayed_press": "hold", "hold": "hold",
                                "double_tap": "double tap", "smart_toggle": "", "all": ""})
        modes = [{"name": "delayed_press_medium", "onPress": "1", "pressTriggerThreshold": "0.5"},
                 {"name": "delayed_hold_long", "onPress": "1", "onRelease": "1", "pressTriggerThreshold": "1.5"},
                 {"name": "hold_toggle", "onPress": "1", "onRelease": "1"},
                 {"name": "press_quicker", "onPress": "1", "onRelease": "1", "releaseTriggerThreshold": "0.15"},
                 {"name": "tap_quicker", "onRelease": "1", "releaseTriggerThreshold": "0.15"}]
        root = ET.Element("profile")
        am = ET.SubElement(root, "ActivationModes")
        for m in modes:
            ET.SubElement(am, "ActivationMode", m)
        self.assertEqual({k: v["tag"] for k, v in gamedata.activation_table(root).items()},
                         {"delayed_press_medium": "hold 0.5 s", "delayed_hold_long": "hold 1.5 s", "hold_toggle": "",
                          "press_quicker": "", "tap_quicker": "tap"})


class SavedProfile(unittest.TestCase):
    """KY-D4 to KY-D9, KY-D11: the user's changes from the game's saved profile (invented files)."""

    def test_d4_a_changed_key(self):
        doc = ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_rctrl+c", None)])]))
        kb, mouse, pad = ins(doc, "spaceship_view", "v_all3")
        self.assertEqual(kb, {"dev": "kb", "raw": "rctrl+c", "parts": ["Right Ctrl", "C"], "src": "user",
                              "was": [{"raw": "c", "parts": ["C"]}]})
        self.assertEqual((mouse["raw"], mouse["src"], pad["raw"], pad["src"]), ("mwheel_up", "stock", "dpad_up", "stock"))
        self.assertEqual(doc["_meta"]["saved"], {"read": True, "why": None, "rebinds": {"kb": 1, "mouse": 0, "pad": 0},
                                                 "cleared": 0})

    def test_d4_a_user_mode_only_where_it_differs(self):
        doc = ibuild(saved_of([("spaceship_view", "v_all3", [("gp1_y", "delayed_press")]),
                               ("spaceship_view", "v_ads_toggle", [("mo1_mouse3", "tap")])]))
        self.assertEqual(by_dev(doc, "spaceship_view", "v_all3", "pad")[0]["mode"], "delayed_press")
        self.assertEqual(by_dev(doc, "spaceship_view", "v_all3", "pad")[0]["was"], [{"raw": "dpad_up", "parts": ["D-pad up"]}])
        added = [i for i in ins(doc, "spaceship_view", "v_ads_toggle") if i["src"] == "user"]
        self.assertEqual(added, [{"dev": "mouse", "raw": "mouse3", "parts": ["Middle mouse button"], "src": "user", "was": []}])
        stock_mouse = by_dev(doc, "spaceship_view", "v_ads_toggle", "mouse")[0]
        self.assertEqual((stock_mouse["raw"], stock_mouse["src"]), ("mouse2", "stock"))   # keyboard slot: untouched

    def test_d5_a_clear_per_device(self):
        for prefix, dev, was in (("kb1_", "kb", [{"raw": "c", "parts": ["C"]}]),
                                 ("mo1_", "mouse", [{"raw": "mwheel_up", "parts": ["Mouse wheel up"]}]),
                                 ("gp1_", "pad", [{"raw": "dpad_up", "parts": ["D-pad up"]}])):
            for text in (prefix + " ", prefix):
                doc = ibuild(saved_of([("spaceship_view", "v_all3", [(text, None)])]))
                mine = by_dev(doc, "spaceship_view", "v_all3", dev)
                self.assertEqual(mine, [{"dev": dev, "src": "user", "cleared": True, "was": was}], text)
                self.assertEqual(len(ins(doc, "spaceship_view", "v_all3")), 3)
                self.assertEqual(doc["_meta"]["saved"]["cleared"], 1)

    def test_d5_the_slot_rule_a_keyboard_clear_takes_a_mouse_input_written_under_keyboard(self):
        doc = ibuild(saved_of([("spaceship_weapons", "v_weapon_preset_attack", [("kb1_ ", None)])]))
        self.assertEqual(ins(doc, "spaceship_weapons", "v_weapon_preset_attack"),
                         [{"dev": "kb", "src": "user", "cleared": True, "was": [{"raw": "mouse1", "parts": ["Left mouse button"]}]},
                          {"dev": "pad", "raw": "triggerr_btn", "parts": ["RT"], "src": "stock"}])

    def test_d6_two_rebinds_of_one_slot_the_last(self):
        doc = ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_x", None), ("kb1_lalt+y", None)])]))
        self.assertEqual(by_dev(doc, "spaceship_view", "v_all3", "kb")[0]["raw"], "lalt+y")
        doc = ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_x", None)]),
                               ("spaceship_view", "v_all3", [("kb1_ ", None)])]))        # named twice in one map
        self.assertTrue(by_dev(doc, "spaceship_view", "v_all3", "kb")[0]["cleared"])

    def test_d7_unread_and_unknown(self):
        doc = ibuild(saved_of([("spaceship_view", "v_all3", [("zz1_x", None), ("KB1_x", None), ("kb_x", None)]),
                               ("spaceship_view", "v_no_such", [("kb1_x", None), ("js1_button3", None)]),
                               ("spaceship_movement", "v_all3", [("gp1_a", None)]),
                               ("spaceship_view", "v_gone", [("js1_button4", None)])]))
        self.assertTrue(all(i["src"] == "stock" for i in ins(doc, "spaceship_view", "v_all3")))
        found = [p for p in doc["_meta"]["problems"] if p["kind"].startswith("saved-")]
        self.assertEqual(found, [
            {"kind": "saved-unread", "map": "spaceship_view", "action": "v_all3", "inputs": ["zz1_x", "KB1_x", "kb_x"]},
            {"kind": "saved-unknown", "map": "spaceship_view", "action": "v_no_such", "inputs": ["kb1_x"]},
            {"kind": "saved-unknown", "map": "spaceship_movement", "action": "v_all3", "inputs": ["gp1_a"]}])

    def test_d8_a_file_not_read(self):
        cases = {"missing": None, "empty": b"", "cut mid-tag": saved_doc([("spaceship_view", "v_all3", [("kb1_x", None)])]).encode()[:60],
                 "not xml": b"\x00\xff not xml at all", "another root": b"<profile><actionmap/></profile>",
                 "a folder": "folder"}
        for name, raw in cases.items():
            f = SavedFile()
            if raw == "folder":
                f.path.mkdir()
            elif raw is not None:
                f.path.write_bytes(raw)
            s = f.read()
            self.assertEqual((s["read"], s["why"]), (False, "missing" if name == "missing" else "unreadable"), name)
            doc = ibuild(s)
            self.assertTrue(all(i["src"] == "stock" for g in doc["groups"] for a in g["actions"] for i in a.get("inputs", [])))
            self.assertEqual(doc["_meta"]["saved"]["read"], False)
        self.assertEqual(gamedata.read_saved(None)["why"], "missing")
        self.assertEqual(ibuild()["_meta"]["saved"], {"read": False, "why": "missing", "rebinds": {"kb": 0, "mouse": 0, "pad": 0}, "cleared": 0})

    def test_d8_over_the_size_limit(self):
        doc = saved_doc([("spaceship_view", "v_all3", [("kb1_x", None)])]).encode()
        f = SavedFile(raw=doc + b" " * 100)                  # cut at the limit it would still parse
        with mock.patch.object(gamedata, "SAVED_MAX", len(doc) + 10):
            self.assertEqual(f.read()["why"], "unreadable")
        with mock.patch.object(gamedata, "SAVED_MAX", len(doc) + 100):
            self.assertEqual(SavedFile(raw=doc + b" " * 100).read()["why"], None)

    def test_d8_the_command_exit_0_and_never_the_path(self):
        with tempfile.TemporaryDirectory(prefix="scdash-saved-cli-") as d:
            p4k = write_game(Path(d) / "game")
            mapping, rig = write_inputs(d)
            folder = Path(d) / "Zq7SecretFolder"
            folder.mkdir()
            out = Path(d) / "rig" / "actions.json"
            for raw in (b"<ActionMaps><actionmap name=", saved_doc([("spaceship_movement", "v_ifcs_vector_decoupling_toggle",
                                                                     [("kb1_rctrl+c", None)])]).encode()):
                (folder / "actionmaps.xml.txt").write_bytes(raw)
                r = run_actions(p4k, mapping, rig, out, "--saved", str(folder / "actionmaps.xml.txt"))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn("Zq7SecretFolder", r.stdout + r.stderr)
                self.assertNotIn("Zq7SecretFolder", out.read_text(encoding="utf-8"))
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["_meta"]["saved"]["rebinds"]["kb"], 1)
            self.assertEqual(by_dev(doc, "spaceship_movement", "v_ifcs_vector_decoupling_toggle", "kb")[0]["raw"], "rctrl+c")

    def test_d9_joystick_rebinds_change_nothing(self):
        plain = reparse(ibuild())
        js = reparse(ibuild(saved_of([("spaceship_movement", "v_pitch", [("js1_x", None)]),
                                      ("spaceship_movement", "v_toggle_landing_system", [("js2_button5", None)]),
                                      ("spaceship_view", "v_gone", [("js1_ ", None)])])))
        self.assertEqual(js["groups"], plain["groups"])
        self.assertEqual(js["_meta"]["problems"], plain["_meta"]["problems"])
        self.assertEqual(js["_meta"]["saved"]["rebinds"], {"kb": 0, "mouse": 0, "pad": 0})

    def test_d11_the_saved_hash_and_the_date(self):
        a = [("spaceship_view", "v_all3", [("kb1_x", None), ("js1_button3", None)])]
        first = reparse(ibuild(saved_of(a)))
        later = datetime.date(2035, 3, 4)
        same = ibuild(saved_of(a), previous=first, today=later)
        self.assertEqual(gamedata.dump(same), gamedata.dump(first))                       # nothing moved, nothing new
        js_only = ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_x", None), ("js1_button9", None)])]),
                         previous=first, today=later)
        self.assertEqual(js_only["_meta"]["hash"]["saved"], first["_meta"]["hash"]["saved"])
        kb = ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_z", None)])]), previous=first, today=later)
        self.assertNotEqual(kb["_meta"]["hash"]["saved"], first["_meta"]["hash"]["saved"])
        self.assertEqual(kb["_meta"]["generated"], later.isoformat())
        mode = ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_x", "tap")])]), previous=first, today=later)
        self.assertNotEqual(mode["_meta"]["hash"]["saved"], first["_meta"]["hash"]["saved"])
        unread = ibuild(None, previous=first, today=later)
        self.assertNotEqual(unread["_meta"]["hash"]["saved"], first["_meta"]["hash"]["saved"])


class KeptInputs(unittest.TestCase):
    """KY-D10: without the game's files the kept list keeps each action's inputs."""

    def test_d10(self):
        listed = reparse(ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_rctrl+c", None)])])))
        doc = gamedata.build_actions(None, profile_of(), built_rig(), listed, today=TODAY, code="c0de",
                                     saved=saved_of([("spaceship_view", "v_all3", [("kb1_q", None)])]))
        before = {(g["id"], a["id"]): a.get("inputs") for g in listed["groups"] for a in g["actions"]}
        after = {(g["id"], a["id"]): a.get("inputs") for g in doc["groups"] for a in g["actions"]}
        self.assertEqual(after, before)
        self.assertEqual(doc["_meta"]["saved"], {"read": False, "why": "kept", "rebinds": {"kb": 0, "mouse": 0, "pad": 0}, "cleared": 0})
        self.assertEqual(doc["_meta"]["hash"]["saved"], listed["_meta"]["hash"]["saved"])
        self.assertIn({"kind": "unworded-key", "token": "zzkey", "dev": "kb"}, doc["_meta"]["problems"])

    def test_a_list_from_before_the_inputs_is_usable_and_a_damaged_one_is_not(self):
        listed = reparse(ibuild())
        old = copy.deepcopy(listed)
        for g in old["groups"]:
            for a in g["actions"]:
                a.pop("inputs", None)
        old["_meta"]["hash"].pop("saved")
        self.assertTrue(gamedata.usable_list(old))
        doc = gamedata.build_actions(None, profile_of(), built_rig(), old, today=TODAY, code="c0de")
        self.assertFalse(any("inputs" in a for g in doc["groups"] for a in g["actions"]))
        for bad in ("x", [1], [{"dev": "joystick"}], [{"dev": "kb", "raw": 5}], [{"dev": "kb", "parts": "A"}]):
            damaged = copy.deepcopy(listed)
            group(damaged, "spaceship_view")["actions"][0]["inputs"] = bad
            self.assertFalse(gamedata.usable_list(damaged), bad)
        damaged = copy.deepcopy(listed)
        damaged["_meta"]["hash"]["saved"] = 5
        self.assertFalse(gamedata.usable_list(damaged))


class ReviewT792(unittest.TestCase):
    """Review T792's findings on stage K1a (`.claude/scbot/notes/T792/NOTES.md`), each with a test that
    fails without its fix."""

    def test_f1_an_unknown_encoding_in_the_declaration_is_unreadable(self):
        good = saved_doc([("spaceship_view", "v_all3", [("kb1_x", None)])]).encode()
        s = SavedFile(raw=b'<?xml version="1.0" encoding="x-no-such-codec"?>' + good).read()
        self.assertEqual((s["read"], s["why"], s["bindings"]), (False, "unreadable", {}))

    def test_f1_the_command_exits_0(self):
        with tempfile.TemporaryDirectory(prefix="scdash-saved-enc-") as d:
            p4k = write_game(Path(d) / "game")
            mapping, rig = write_inputs(d)
            saved = Path(d) / "actionmaps.xml.txt"
            saved.write_bytes(b'<?xml version="1.0" encoding="x-no-such-codec"?><ActionMaps/>')
            out = Path(d) / "rig" / "actions.json"
            r = run_actions(p4k, mapping, rig, out, "--saved", str(saved))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["_meta"]["saved"]["why"], "unreadable")

    def test_f3_kept_inputs_of_another_shape_are_a_damaged_list(self):
        listed = reparse(ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_rctrl+c", None), ("gp1_ ", None)])])))
        self.assertTrue(gamedata.usable_list(listed))
        kb, mouse, pad = (0, 1, 2)          # v_all3: the user's key, the stock mouse input, the user's clear
        self.assertEqual([i["dev"] for i in ins(listed, "spaceship_view", "v_all3")], ["kb", "mouse", "pad"])
        self.assertTrue(ins(listed, "spaceship_view", "v_all3")[pad]["cleared"])
        drop = object()
        bad = [(kb, {"was": 5}), (kb, {"was": True}), (kb, {"was": "abc"}), (kb, {"was": [5]}), (kb, {"was": [{"raw": 1}]}),
               (kb, {"was": [{"raw": "c"}]}), (kb, {"was": [{"raw": "c", "parts": "C"}]}), (kb, {"was": drop}),
               (kb, {"src": 5}), (kb, {"src": "other"}), (kb, {"src": drop}), (kb, {"mode": [1]}), (kb, {"axis": "x"}),
               (kb, {"axis": False}), (kb, {"cleared": True}), (kb, {"zz": 1}), (kb, {"raw": drop}), (kb, {"dev": ["kb"]}),
               (mouse, {"was": []}), (mouse, {"src": "user"}), (pad, {"raw": "x"}), (pad, {"parts": []}),
               (pad, {"cleared": False}), (pad, {"cleared": 1}), (pad, {"src": "stock"}), (pad, {"was": drop})]
        for i, patch in bad:
            damaged = copy.deepcopy(listed)
            entry_ = ins(damaged, "spaceship_view", "v_all3")[i]
            for k, v in patch.items():
                if v is drop:
                    entry_.pop(k, None)
                else:
                    entry_[k] = v
            self.assertFalse(gamedata.usable_list(damaged), (i, patch))
            with self.assertRaises(gamedata.GameDataError) as e:           # no list to keep: never a TypeError
                gamedata.build_actions(None, profile_of(), built_rig(), damaged, today=TODAY, code="c0de")
            self.assertEqual(e.exception.exit_code, gamedata.EXIT_NO_GAME, (i, patch))
        good = copy.deepcopy(listed)
        ins(good, "spaceship_view", "v_all3")[kb].update(mode="tap", axis=True)
        self.assertTrue(gamedata.usable_list(good))

    def test_f4_the_default_saved_profile_is_the_one_beside_the_controls_folder(self):
        # A copy of the builder in a folder laid out as the game's (<client>\0\controls\mappings\tools), with
        # the saved profile where the game writes it; this temporary folder is outside the repo, and the
        # saved profile is the game's own file, not a control profile.
        with tempfile.TemporaryDirectory(prefix="scdash-default-saved-") as d:
            client = Path(d) / "user" / "client" / "0"
            tools = client / "controls" / "mappings" / "tools"
            tools.mkdir(parents=True)
            shutil.copy2(GAMEDATA, tools / "gamedata.py")
            saved = client / "Profiles" / "default" / "actionmaps.xml"
            saved.parent.mkdir(parents=True)
            saved.write_text(saved_doc([("spaceship_movement", "v_ifcs_vector_decoupling_toggle", [("kb1_rctrl+c", None)])]),
                             encoding="utf-8")
            p4k = write_game(Path(d) / "game")
            mapping, rig = write_inputs(d)
            out = Path(d) / "rig" / "actions.json"
            r = subprocess.run([sys.executable, str(tools / "gamedata.py"), "actions", "--p4k", str(p4k), "--mapping",
                                str(mapping), "--rig", str(rig), "--out", str(out)],          # no --saved: the default
                               capture_output=True, encoding="utf-8", errors="replace", timeout=60, cwd=d,
                               env={k: v for k, v in os.environ.items() if k != "SCDASH_LIVE"})   # it names another game (T1158)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["_meta"]["saved"]["read"], True)
            self.assertEqual(doc["_meta"]["saved"]["rebinds"]["kb"], 1)
            self.assertEqual(by_dev(doc, "spaceship_movement", "v_ifcs_vector_decoupling_toggle", "kb")[0]["raw"], "rctrl+c")

    def test_f2_an_input_over_the_limit_is_not_applied_and_is_shown_cut(self):
        long = "kb1_" + "+".join("zq%d" % i for i in range(400))
        doc = ibuild(saved_of([("spaceship_view", "v_all3", [(long, None)])]))
        self.assertTrue(all(i["src"] == "stock" for i in ins(doc, "spaceship_view", "v_all3")))
        found = [p for p in doc["_meta"]["problems"] if p["kind"] == "saved-unread"]
        self.assertEqual(found, [{"kind": "saved-unread", "map": "spaceship_view", "action": "v_all3",
                                  "inputs": [long[:gamedata.SAVED_TEXT_MAX] + "…"]}])
        at = "kb1_" + "x" * (gamedata.SAVED_TEXT_MAX - 4)                   # exactly at the limit: applied
        doc = ibuild(saved_of([("spaceship_view", "v_all3", [(at, None)])]))
        self.assertEqual(by_dev(doc, "spaceship_view", "v_all3", "kb")[0]["raw"], at[4:])

    def test_f2_problems_of_a_kind_are_capped_with_a_count(self):
        name = "m" * 5000
        doc = ibuild(saved_of([(name, "v_a%d" % i, [("kb1_x", None)]) for i in range(150)]))
        unknown = [p for p in doc["_meta"]["problems"] if p["kind"] == "saved-unknown"]
        self.assertEqual(len(unknown), gamedata.PROBLEMS_MAX)
        self.assertEqual(unknown[0], {"kind": "saved-unknown", "map": "m" * gamedata.SAVED_TEXT_MAX + "…",
                                      "action": "v_a0", "inputs": ["kb1_x"]})
        self.assertIn({"kind": "more", "of": "saved-unknown", "count": 50}, doc["_meta"]["problems"])
        mixed = [{"kind": "a", "n": i} for i in range(103)] + [{"kind": "b"}] + [{"kind": "a", "n": 103}]
        self.assertEqual(gamedata.capped(mixed), mixed[:100] + [{"kind": "b"}, {"kind": "more", "of": "a", "count": 4}])
        self.assertEqual(gamedata.capped(mixed[:100]), mixed[:100])

    def test_f2_the_kept_lists_unworded_keys_are_capped_too(self):
        # Review T802 mutant M22: without the game's files the kept list's inputs are worded again, and the
        # unworded keys that finds are capped like the saved profile's (T792 F2, the kept path).
        def kept(tokens):
            listed = reparse(ibuild(saved_of([("spaceship_view", "v_all3", [("kb1_rctrl+c", None)])])))
            kb = ins(listed, "spaceship_view", "v_all3")[0]
            self.assertEqual((kb["dev"], kb["src"]), ("kb", "user"))
            if tokens:
                kb.update(raw="+".join(tokens), parts=[t.upper() for t in tokens])
            self.assertTrue(gamedata.usable_list(listed))
            doc = gamedata.build_actions(None, profile_of(), built_rig(), listed, today=TODAY, code="c0de")
            self.assertEqual(doc["_meta"]["saved"]["why"], "kept")
            return doc["_meta"]["problems"]
        base = len([p for p in kept([]) if p["kind"] == "unworded-key"])
        self.assertLess(base, 10)
        found = kept(["zq%d" % i for i in range(150)])
        self.assertEqual(len([p for p in found if p["kind"] == "unworded-key"]), gamedata.PROBLEMS_MAX)
        self.assertIn({"kind": "more", "of": "unworded-key", "count": base + 150 - gamedata.PROBLEMS_MAX}, found)

    def test_f2_a_pathological_saved_file_adds_little_to_the_list(self):
        # The review's case (one rebind of 400,000 unworded tokens made a list of 32 MB), with many unread
        # rebinds under a long map name beside it, the file just under SAVED_MAX
        tokens = "kb1_" + "+".join("zq%d" % i for i in range(200000))
        rebinds = [("spaceship_view", "v_all3", [(tokens, None)])] + [("x" * 150, "v_b%d" % i, [("zz1_x", None)])
                                                                        for i in range(10000)]
        text = saved_doc(rebinds)
        self.assertGreater(len(text), 3 * 1024 * 1024)
        self.assertLess(len(text), gamedata.SAVED_MAX)
        s = SavedFile(text).read()
        self.assertTrue(s["read"])
        base = len(gamedata.dump(ibuild()).encode("utf-8"))
        size = len(gamedata.dump(ibuild(s)).encode("utf-8"))
        self.assertLess(size - base, 100000, size)

    def test_f5_an_inputdata_of_its_own_mode(self):
        el = ET.fromstring('<action name="a" activationMode="press"><keyboard activationMode="tap">'
                           '<inputdata input="x" activationMode="hold"/><inputdata input="y"/></keyboard>'
                           '<gamepad><inputdata input="a" ActivationMode="double_tap"/></gamepad></action>')
        self.assertEqual(gamedata.stock_binds(el), [["keyboard", "x", "hold"], ["keyboard", "y", "tap"],
                                                    ["gamepad", "a", "double_tap"]])
        s = inputs_sample()
        v_same = next(a for m in s["actionmaps"] if m["name"] == "spaceship_view" for a in m["actions"] if a["name"] == "v_same")
        kb = next(c for c in v_same["children"] if c["tag"] == "keyboard")
        kb["children"][1]["activationMode"] = "double_tap"                   # np_enter
        doc = ibuild(sample=s)
        got = {i["raw"]: i.get("mode") for i in by_dev(doc, "spaceship_view", "v_same", "kb")}
        self.assertEqual(got, {"enter": None, "np_enter": "double_tap"})


class CodeHashCoversInputs(unittest.TestCase):
    """The service rebuilds when builder_code_hash() moves: the new code must be inside it."""

    def test_a_word_and_the_overlay_move_the_hash(self):
        text = GAMEDATA.read_text(encoding="utf-8")
        code = "import runpy, sys; g = runpy.run_path(sys.argv[1]); print(g['builder_code_hash']())"
        with tempfile.TemporaryDirectory(prefix="scdash-codehash-") as d:
            hashes = []
            for old, new in ((None, None), ("'space': 'Space'", "'space': 'Spacebar'"),
                             ("elif slot != 'joystick':", "elif slot not in ('joystick',):"),
                             ("out.append([slot, v.strip(), None])", "out.append([slot, v.strip(), ''])"),
                             ("return unread('unreadable')\n    try:", "return unread('missing')\n    try:")):
                f = Path(d) / "gamedata.py"
                src = text if old is None else text.replace(old, new, 1)
                self.assertTrue(old is None or src != text, old)
                f.write_text(src, encoding="utf-8")
                r = subprocess.run([sys.executable, "-c", code, str(f)], capture_output=True, encoding="utf-8", timeout=60)
                hashes.append(r.stdout.strip())
            self.assertNotIn("unknown", hashes)
            self.assertEqual(len(set(hashes)), len(hashes), hashes)


# --------------------------------------------------------------------------- lists (plan T781, stage K1b)
HAND_T = {
    "_doc": "invented",
    "activities": {
        "travel": {"maps": ["spaceship_movement"], "first": ["spaceship_movement/v_toggle_landing_system"]},
        "combat": {"maps": ["spaceship_weapons", "spaceship_movement"]},
    },
    "contexts": {
        "tool.tractor": {"title": "Tractor beam", "maps": ["tractor_beam"], "also": ["player/attack1"], "complete": True,
                         "first": ["player/attack1"]},
        "foot": {"title": "On foot", "maps": ["player"], "also": [], "first": ["player/prone_rollleft"]},
    },
    "tools": [{"class": "grin_tractor_01", "family": "tractor"},
              {"class": "grin_multitool_01", "family": "other", "heads": [
                  {"class": "grin_multitool_01_tractorbeam", "family": "tractor"},
                  {"class": "grin_multitool_01_salvage_repair", "family": "salvage_repair",
                   "name_key": "item_Namegrin_multitool_01_salvage"}]}],
    "skip": {"spaceship_movement/v_pitch_mouse": "the stick", "tractor_beam/tractor_beam_rotate_x": "said by rotate"},
    "words": {"tractor_beam/tractor_beam_rotate": "Rotate the held object", "tractor_beam/tractor_beam_detach": "Let go"},
}
HAND_FILE = ROOT / "dashboard" / "reference" / "keys.hand.json"


def lists_sample():
    """The sample with what the lists read: a stock default on an input no rig row carries (v_stock_norow),
    a tractor_beam map of unnamed actions, on-foot actions named and not, and the tools' names (one key
    in another letter case)."""
    s = load_sample()
    s["labels"].update({"ui_norow": "Stock, no row", "ui_attack": "Firearm - Attack", "ui_g_tb": "Tractor",
                        "ui_tbi": "Tractor Beam - Increase Distance",
                        "item_Namegrin_tractor_01": "MaxLift Tractor Beam", "item_Namegrin_multitool_01": "Pyro RYT Multi-Tool",
                        "item_NameGRIN_multitool_01_tractorbeam": "TruHold Tractor Beam Attachment",
                        "item_Namegrin_multitool_01_salvage": "Cambio-Lite SRT Attachment"})
    for am in s["actionmaps"]:
        if am["name"] == "spaceship_weapons":
            am["actions"].append({"name": "v_stock_norow", "activationMode": "press", "keyboard": "k", "joystick": "button40",
                                  "UILabel": "@ui_norow"})
        if am["name"] == "player":
            am["actions"] += [{"name": "attack1", "activationMode": "all", "keyboard": "mouse1", "gamepad": "triggerr_btn",
                               "UILabel": "@ui_attack"},
                              {"name": "pl_unnamed", "activationMode": "press", "keyboard": "j"}]
    s["actionmaps"].append({"name": "tractor_beam", "UILabel": "@ui_g_tb", "actions": [
        {"name": "tractor_beam_increase_distance", "activationMode": "press", "mouse": "mwheel_up", "UILabel": "@ui_tbi",
         "children": [{"tag": "gamepad", "input": "shoulderr"}]},
        {"name": "tractor_beam_rotate", "activationMode": "hold", "keyboard": "r"},
        {"name": "tractor_beam_rotate_x", "keyboard": "maxis_x"},
        {"name": "tractor_beam_detach", "activationMode": "press", "keyboard": "b"},
        {"name": "tractor_beam_unused", "activationMode": "press"}]})
    return s


def hand_of(table=None):
    return {"read": True, "why": None, "table": gamedata.hand_table(copy.deepcopy(HAND_T if table is None else table))}


def lbuild(table=None, sample=None, profile=None, saved=None, previous=None, hand=None):
    return gamedata.build_actions(sample_game(sample or lists_sample()), profile_of() if profile is None else profile,
                                  built_rig(), previous, today=TODAY, code="c0de", saved=saved,
                                  hand=hand_of(table) if hand is None else hand)


def lkeys(doc, part, name):
    return ["%s/%s" % (i["map"], i["id"]) for i in doc["lists"][part][name]["items"]]


def litem(doc, part, name, key):
    return next((i for i in doc["lists"][part][name]["items"] if "%s/%s" % (i["map"], i["id"]) == key), None)


def lproblems(doc):
    return [p for p in doc["_meta"]["problems"] if p["kind"] in gamedata.LIST_KINDS]


class Lists(unittest.TestCase):
    """KY-L1, KY-L2, KY-L10 and the order: the two rules on the invented game part."""

    def test_l1_an_activity_holds_what_rule_1_gives_in_its_order(self):
        doc = lbuild()
        # v_toggle_landing_system: cleared (first); v_ifcs_vector_decoupling_toggle: a cleared empty slot
        # (unbound); v_pitch_mouse: skipped; v_strafe_forward, v_autoland, v_strafe_up: bound; v_strafe_longitudinal:
        # a gamepad input only; v_ifcs_toggle_esp: no key (MOZA.xml's kb1_e is not the game's); v_hidden_bound: no name.
        self.assertEqual(lkeys(doc, "activities", "travel"),
                         ["spaceship_movement/v_toggle_landing_system", "spaceship_movement/v_ifcs_vector_decoupling_toggle"])
        # combat: the maps in the table's order; the stock default on a rig row (v_weapon_preset_attack on js1-1)
        # is the rig's, the one on an input no row carries is not; an action is in two activities' lists.
        self.assertEqual(lkeys(doc, "activities", "combat"),
                         ["spaceship_weapons/v_stock_norow", "spaceship_movement/v_ifcs_vector_decoupling_toggle",
                          "spaceship_movement/v_toggle_landing_system"])
        self.assertEqual(entry(doc, "spaceship_weapons", "v_weapon_preset_attack")["state"], "stock")
        self.assertEqual(entry(doc, "spaceship_weapons", "v_stock_norow")["state"], "stock")
        listed = [i for b in doc["lists"]["activities"].values() for i in b["items"]]
        self.assertFalse([i for i in listed if entry(doc, i["map"], i["id"])["state"] == "bound"])
        first = litem(doc, "activities", "travel", "spaceship_movement/v_toggle_landing_system")
        self.assertEqual(first, {"map": "spaceship_movement", "id": "v_toggle_landing_system", "label": "Landing System (Toggle)",
                                 "act": "tap", "first": True, "inputs": entry(doc, "spaceship_movement", "v_toggle_landing_system")["inputs"]})
        self.assertNotIn("first", litem(doc, "activities", "combat", "spaceship_movement/v_toggle_landing_system"))
        for part in ("activities", "contexts"):
            for b in doc["lists"][part].values():
                self.assertEqual(b["total"], len(b["items"]))

    def test_l1_a_new_action_enters_its_list_with_no_table_change(self):
        s = lists_sample()
        s["labels"]["ui_brand_new"] = "Brand new"
        mv = next(am for am in s["actionmaps"] if am["name"] == "spaceship_movement")
        mv["actions"].insert(0, {"name": "v_brand_new", "activationMode": "press", "keyboard": "lalt+o", "UILabel": "@ui_brand_new"})
        self.assertEqual(lkeys(lbuild(sample=s), "activities", "travel"),
                         ["spaceship_movement/v_toggle_landing_system", "spaceship_movement/v_brand_new",
                          "spaceship_movement/v_ifcs_vector_decoupling_toggle"])

    def test_l2_a_context_holds_what_rule_2_gives_also_picks_included(self):
        doc = lbuild()
        self.assertEqual(lkeys(doc, "contexts", "tool.tractor"),
                         ["player/attack1", "tractor_beam/tractor_beam_increase_distance", "tractor_beam/tractor_beam_rotate",
                          "tractor_beam/tractor_beam_detach"])
        block = doc["lists"]["contexts"]["tool.tractor"]
        self.assertEqual((block["title"], block["total"]), ("Tractor beam", 4))
        rot = litem(doc, "contexts", "tool.tractor", "tractor_beam/tractor_beam_rotate")
        self.assertEqual(rot, {"map": "tractor_beam", "id": "tractor_beam_rotate", "label": "Rotate the held object", "worded": True,
                               "act": "hold", "inputs": [{"dev": "kb", "raw": "r", "parts": ["R"], "src": "stock"}]})
        dist = litem(doc, "contexts", "tool.tractor", "tractor_beam/tractor_beam_increase_distance")
        self.assertEqual([b["dev"] for b in dist["inputs"]], ["mouse", "pad"])          # every device in force
        self.assertNotIn("worded", dist)
        # On foot: the first, then the game's order; the unnamed pl_unnamed is left out (foot is not complete).
        self.assertEqual(lkeys(doc, "contexts", "foot"),
                         ["player/prone_rollleft", "player/moveforward", "player/pl_hud_open_scoreboard", "player/attack1"])
        self.assertEqual(lproblems(doc), [])

    def test_l2_a_context_takes_a_gamepad_only_action_an_activity_does_not(self):
        table = copy.deepcopy(HAND_T)
        table["contexts"]["ctx"] = {"title": "Ctx", "maps": ["spaceship_movement"], "also": []}
        doc = lbuild(table)
        self.assertIn("spaceship_movement/v_strafe_longitudinal", lkeys(doc, "contexts", "ctx"))
        self.assertIn("spaceship_movement/v_autoland", lkeys(doc, "contexts", "ctx"))          # no test of the rig
        self.assertNotIn("spaceship_movement/v_strafe_longitudinal", lkeys(doc, "activities", "travel"))

    def test_l10_an_action_bound_in_the_profile_leaves_its_list(self):
        self.assertIn("spaceship_movement/v_ifcs_vector_decoupling_toggle", lkeys(lbuild(), "activities", "travel"))
        text = PROFILE.replace('<action name="v_ifcs_vector_decoupling_toggle"><rebind input="js1_ "/></action>',
                               '<action name="v_ifcs_vector_decoupling_toggle"><rebind input="js1_button21"/></action>')
        self.assertNotEqual(text, PROFILE)
        doc = lbuild(profile=profile_of(text))
        self.assertNotIn("spaceship_movement/v_ifcs_vector_decoupling_toggle", lkeys(doc, "activities", "travel"))
        self.assertEqual(entry(doc, "spaceship_movement", "v_ifcs_vector_decoupling_toggle")["state"], "bound")

    def test_inputs_are_those_in_force(self):
        saved = saved_of([("spaceship_movement", "v_toggle_landing_system", [("kb1_ ", None)]),
                          ("player", "moveforward", [("kb1_ralt+w", None)]),
                          ("player", "prone_rollleft", [("kb1_ ", None)])])
        doc = lbuild(saved=saved)
        # the keyboard slot cleared: no keyboard or mouse binding left, so it leaves the activity's list
        self.assertNotIn("spaceship_movement/v_toggle_landing_system", lkeys(doc, "activities", "travel"))
        fwd = litem(doc, "contexts", "foot", "player/moveforward")
        self.assertEqual(fwd["inputs"], [{"dev": "kb", "raw": "ralt+w", "parts": ["Right Alt", "W"], "src": "user",
                                          "was": [{"raw": "w", "parts": ["W"]}]}])
        roll = litem(doc, "contexts", "foot", "player/prone_rollleft")
        self.assertEqual([b["dev"] for b in roll["inputs"]], ["pad"])                  # the cleared slot is not shown
        self.assertTrue(any(b.get("cleared") for b in entry(doc, "player", "prone_rollleft")["inputs"]))

    def test_new_marks_an_action_new_in_this_build(self):
        listed = reparse(lbuild())
        listed["_meta"]["build"]["version"] = "4.9.0"
        for g in listed["groups"]:
            g["actions"] = [a for a in g["actions"] if a["id"] != "v_toggle_landing_system"]
        doc = lbuild(previous=listed)
        self.assertIs(litem(doc, "activities", "travel", "spaceship_movement/v_toggle_landing_system").get("new"), True)
        self.assertNotIn("new", litem(doc, "activities", "travel", "spaceship_movement/v_ifcs_vector_decoupling_toggle"))


class ListProblems(unittest.TestCase):
    """KY-L6, KY-L7, KY-L8, KY-L9."""

    def test_l6_entries_the_build_lacks_are_dropped_and_listed(self):
        table = copy.deepcopy(HAND_T)
        table["activities"]["travel"]["first"].insert(0, "spaceship_movement/v_gone")
        table["activities"]["travel"]["maps"].append("no_such_map")
        table["contexts"]["tool.tractor"]["also"].append("player/gone_too")
        table["contexts"]["foot"]["first"].append("not-a-key")
        table["skip"]["tractor_beam/gone_skip"] = "x"
        table["words"]["spaceship_salvage/gone_words"] = "y"
        table["words"]["player/moveforward"] = "Not the game's label"      # a named action keeps its own label
        doc = lbuild(table)
        self.assertEqual(lproblems(doc), [
            {"kind": "list-unknown", "map": "no_such_map", "action": "", "where": "activities.travel.maps"},
            {"kind": "list-unknown", "map": "spaceship_movement", "action": "v_gone", "where": "activities.travel.first"},
            {"kind": "list-unknown", "map": "player", "action": "gone_too", "where": "contexts.tool.tractor.also"},
            {"kind": "list-unknown", "map": "not-a-key", "action": "", "where": "contexts.foot.first"},
            {"kind": "list-unknown", "map": "tractor_beam", "action": "gone_skip", "where": "skip"},
            {"kind": "list-unknown", "map": "spaceship_salvage", "action": "gone_words", "where": "words"}])
        self.assertEqual(lkeys(doc, "activities", "travel"), lkeys(lbuild(), "activities", "travel"))
        self.assertEqual(litem(doc, "contexts", "foot", "player/moveforward")["label"], "Move Forward")

    def test_l7_an_unworded_action_of_a_complete_context_is_a_problem(self):
        table = copy.deepcopy(HAND_T)
        del table["words"]["tractor_beam/tractor_beam_detach"]
        doc = lbuild(table)
        self.assertNotIn("tractor_beam/tractor_beam_detach", lkeys(doc, "contexts", "tool.tractor"))
        self.assertEqual(lproblems(doc), [{"kind": "list-unworded", "map": "tractor_beam", "action": "tractor_beam_detach",
                                           "where": "contexts.tool.tractor"}])
        table["contexts"]["tool.tractor"]["complete"] = False                 # not complete: left out, no problem
        doc = lbuild(table)
        self.assertNotIn("tractor_beam/tractor_beam_detach", lkeys(doc, "contexts", "tool.tractor"))
        self.assertEqual(lproblems(doc), [])
        # an unnamed action with no input (tractor_beam_unused), or a skipped one, is never a problem
        self.assertEqual(lproblems(lbuild()), [])

    def test_l8_a_missing_or_damaged_table(self):
        tmp = tempfile.mkdtemp(prefix="scdash-hand-")
        self.addCleanup(shutil.rmtree, tmp, True)
        good = Path(tmp) / "good.json"
        good.write_text(json.dumps(HAND_T), encoding="utf-8")
        self.assertEqual(gamedata.read_hand(good)["read"], True)
        cases = {"missing": Path(tmp) / "none.json", "damaged": Path(tmp) / "bad.json", "shape": Path(tmp) / "shape.json",
                 "big": Path(tmp) / "big.json"}
        cases["damaged"].write_text('{"activities": ', encoding="utf-8")
        cases["shape"].write_text(json.dumps(dict(HAND_T, skip=["x"])), encoding="utf-8")
        cases["big"].write_bytes(b" " * (gamedata.HAND_MAX + 1) + b"{}")
        whys = {k: gamedata.read_hand(p)["why"] for k, p in cases.items()}
        self.assertEqual(whys, {"missing": "missing", "damaged": "damaged", "shape": "damaged", "big": "unreadable"})
        self.assertEqual(gamedata.read_hand(Path(tmp))["why"], "unreadable")              # a folder
        with_table = lbuild()
        for k, p in cases.items():
            doc = lbuild(hand=gamedata.read_hand(p))
            self.assertIsNone(doc["lists"], k)
            self.assertEqual(lproblems(doc), [{"kind": "lists-unread", "why": whys[k]}], k)
            self.assertIsNone(doc["_meta"]["hash"]["lists"])
            self.assertEqual(doc["groups"], with_table["groups"], k)               # every action's inputs as with it

    def test_l8_the_command_with_a_missing_or_damaged_table(self):
        with tempfile.TemporaryDirectory(prefix="scdash-hand-run-") as d:
            p4k = write_game(Path(d) / "game", lists_sample())
            mapping, rig = write_inputs(d)
            (Path(d) / "hand.json").write_text(json.dumps(HAND_T), encoding="utf-8")
            (Path(d) / "bad.json").write_text("not json", encoding="utf-8")
            docs = {}
            for name in ("hand.json", "bad.json", "none.json"):
                out = Path(d) / name.replace(".json", "") / "actions.json"
                r = run_actions(p4k, mapping, rig, out, "--lists", str(Path(d) / name))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                docs[name] = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(lkeys(docs["hand.json"], "activities", "travel"), lkeys(lbuild(), "activities", "travel"))
            self.assertEqual(lproblems(docs["hand.json"]), [])
            for name, why in (("bad.json", "damaged"), ("none.json", "missing")):
                self.assertIsNone(docs[name]["lists"])
                self.assertEqual(lproblems(docs[name]), [{"kind": "lists-unread", "why": why}])
                self.assertEqual(docs[name]["groups"], docs["hand.json"]["groups"])
            r = run_actions(p4k, mapping, rig, Path(d) / "hand" / "actions.json", "--check", "--lists", str(Path(d) / "hand.json"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            (Path(d) / "hand.json").write_text(json.dumps(dict(HAND_T, skip={})), encoding="utf-8")     # a changed table
            r = run_actions(p4k, mapping, rig, Path(d) / "hand" / "actions.json", "--check", "--lists", str(Path(d) / "hand.json"))
            self.assertEqual(r.returncode, 10, r.stdout + r.stderr)

    def test_l9_the_tools_with_the_games_names(self):
        doc = lbuild()
        self.assertEqual(doc["lists"]["tools"], [
            {"class": "grin_tractor_01", "family": "tractor", "name": "MaxLift Tractor Beam"},
            {"class": "grin_multitool_01", "family": "other", "name": "Pyro RYT Multi-Tool", "heads": [
                {"class": "grin_multitool_01_tractorbeam", "family": "tractor", "name": "TruHold Tractor Beam Attachment"},
                {"class": "grin_multitool_01_salvage_repair", "family": "salvage_repair", "name": "Cambio-Lite SRT Attachment"}]}])
        table = copy.deepcopy(HAND_T)
        table["tools"].insert(0, {"class": "grin_nameless_01", "family": "other"})
        table["tools"][2]["heads"].append({"class": "grin_multitool_01_x", "family": "other", "name_key": "item_Name_none"})
        doc = lbuild(table)
        self.assertEqual([t["class"] for t in doc["lists"]["tools"]], ["grin_tractor_01", "grin_multitool_01"])
        self.assertEqual(len(doc["lists"]["tools"][1]["heads"]), 2)
        self.assertEqual(lproblems(doc), [
            {"kind": "list-unknown", "map": "", "action": "", "where": "tools", "tool": "grin_nameless_01",
             "key": "item_Namegrin_nameless_01"},
            {"kind": "list-unknown", "map": "", "action": "", "where": "tools", "tool": "grin_multitool_01_x", "key": "item_Name_none"}])

    def test_the_shape_of_a_table(self):
        self.assertIsNotNone(gamedata.hand_table(HAND_T))
        bad = []
        for path, value in ((("activities", "travel", "maps"), "spaceship_movement"), (("contexts", "foot", "title"), None),
                            (("contexts", "foot", "complete"), "yes"), (("tools",), {}), (("words",), {"a/b": 5}),
                            (("activities", "travel", "first"), [5])):
            t = copy.deepcopy(HAND_T)
            node = t
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] = value
            bad.append(gamedata.hand_table(t))
        t = copy.deepcopy(HAND_T)
        t["tools"][1]["heads"][0]["heads"] = []                                  # a head has no heads
        bad.append(gamedata.hand_table(t))
        t = copy.deepcopy(HAND_T)
        t["tools"][0]["family"] = ""
        bad.append(gamedata.hand_table(t))
        self.assertEqual(bad, [None] * len(bad))


class ListsKeptAndHashed(unittest.TestCase):
    """The kept-list path, the hash, the file's form, and the code hash."""

    def test_the_kept_path_keeps_the_lists_their_hash_and_problems(self):
        table = copy.deepcopy(HAND_T)
        table["skip"]["tractor_beam/gone"] = "x"
        listed = reparse(lbuild(table))
        doc = gamedata.build_actions(None, profile_of(), built_rig(), listed, today=TODAY, code="c0de",
                                     hand=hand_of({"activities": {}, "contexts": {}, "tools": [], "skip": {}, "words": {}}))
        self.assertEqual(doc["lists"], listed["lists"])
        self.assertEqual(doc["_meta"]["hash"]["lists"], listed["_meta"]["hash"]["lists"])
        self.assertEqual(lproblems(doc), lproblems(listed))
        self.assertTrue(lproblems(doc))
        for bad in ("x", {"activities": {}, "contexts": {}, "tools": {}},
                    {"activities": {"t": {"total": "1", "items": []}}, "contexts": {}, "tools": []}):
            damaged = copy.deepcopy(listed)
            damaged["lists"] = bad
            self.assertFalse(gamedata.usable_list(damaged), bad)
        old = copy.deepcopy(listed)
        old.pop("lists")
        old["_meta"]["hash"].pop("lists")
        self.assertTrue(gamedata.usable_list(old))                                # a list from before the lists

    def test_the_hash_follows_the_table_and_the_file_reparses(self):
        a, b = lbuild(), lbuild(dict(HAND_T, skip={}))
        self.assertNotEqual(a["_meta"]["hash"]["lists"], b["_meta"]["hash"]["lists"])
        self.assertEqual(a["_meta"]["hash"]["lists"], lbuild()["_meta"]["hash"]["lists"])
        self.assertIsNone(build()["_meta"]["hash"]["lists"])                       # no table given
        self.assertIsNone(build()["lists"])
        self.assertEqual(problems(build()), problems(build()))
        for doc in (a, build()):
            self.assertEqual(reparse(doc), json.loads(json.dumps(doc)))
        text = gamedata.dump(a)
        n = sum(len(x["items"]) for p in ("activities", "contexts") for x in a["lists"][p].values())
        self.assertEqual(sum(1 for ln in text.split("\n") if ln.startswith('    {"map": ')), n)  # one item per line

    def test_the_lists_code_moves_the_code_hash(self):
        text = GAMEDATA.read_text(encoding="utf-8")
        code = "import runpy, sys; g = runpy.run_path(sys.argv[1]); print(g['builder_code_hash']())"
        with tempfile.TemporaryDirectory(prefix="scdash-codehash-") as d:
            hashes = []
            for old, new in ((None, None), ("b['dev'] in ('kb', 'mouse')", "b['dev'] in ('kb',)"),
                             ("unworded.append(k)", "pass")):
                f = Path(d) / "gamedata.py"
                src = text if old is None else text.replace(old, new, 1)
                self.assertTrue(old is None or src != text, old)
                f.write_text(src, encoding="utf-8")
                r = subprocess.run([sys.executable, "-c", code, str(f)], capture_output=True, encoding="utf-8", timeout=60)
                hashes.append(r.stdout.strip())
            self.assertNotIn("unknown", hashes)
            self.assertEqual(len(set(hashes)), len(hashes), hashes)


class TheHandTable(unittest.TestCase):
    """The tracked table: readable, its contexts as the plan sets them, and every class the user's logs
    draw a tool under (stage K3's notes, 2026-12-14) has a class of the table it starts with."""

    def test_the_tracked_table(self):
        hand = gamedata.read_hand(HAND_FILE)
        self.assertEqual((hand["read"], hand["why"]), (True, None))
        t = hand["table"]
        self.assertEqual(list(t["activities"]), ["travel", "mining", "salvage", "combat", "cargo"])
        self.assertEqual({k for k, c in t["contexts"].items() if c["complete"]}, {"ground", "tool.tractor", "tool.mining"})
        foot = t["contexts"]["foot"]
        self.assertEqual((foot["title"], foot["maps"], foot["also"], len(foot["first"]), foot["first"][0]),
                         ("On foot", ["player", "player_choice"], [], 19, "player/gp_movey"))
        classes = [x["class"] for tool in t["tools"] for x in [tool] + tool.get("heads", [])]
        for seen in ("grin_tractor_01", "grin_multitool_01", "grin_multitool_01_default_salvage_repair",
                     "grin_multitool_01_default_tractorbeam", "grin_tractor_01_iasi"):
            self.assertTrue(any(seen.startswith(c) for c in classes), seen)
        for text in list(t["words"].values()):
            self.assertNotRegex(text.lower(), r"mouse|key|button|wheel|stick|\bpad\b")   # the job, never a device


# --------------------------------------------------------------------------- with the game
P4K = installed_p4k()

# --------------------------------------------------------------------------- the gamepad slot (plan T790, stage B1)
PAD_REBIND = re.compile(r'[ \t]*<rebind input="gp\d+_[^"]*"[^>]*/>[^\n]*\n?')     # a gamepad rebind line, its comment too

# Plan T790 §5.1, layout 1: seven gamepad rebinds, four new <action> elements, the header's two lines.
LAYOUT1_BESIDE = {"tractor_beam_reset_rotation": '<rebind input="gp1_shoulderl+a"/>',
                  "tractor_beam_increase_distance": '<rebind input="gp1_y" activationMode="press"/>',
                  "tractor_beam_decrease_distance": '<rebind input="gp1_x" activationMode="press"/>'}
LAYOUT1_NEW = ('<action name="tractor_beam_rotate"><rebind input="gp1_shoulderl"/></action>'
               '<action name="tractor_beam_rotate_x"><rebind input="gp1_shoulderl+thumbrx"/></action>'
               '<action name="tractor_beam_rotate_y"><rebind input="gp1_shoulderl+thumbry"/></action>'
               '<action name="tractor_beam_rotate_z_up"><rebind input="gp1_shoulderl+shoulderr"/></action>')


def with_layout1(text, beside=None, new=LAYOUT1_NEW):
    """A profile's text with layout 1's controller block put in its tractor_beam actionmap, a gamepad
    rebind after the joystick one in three actions and four new actions, and the gamepad in the header.
    The result is a string: written to a file it is named .xml.txt, outside the repo."""
    beside = LAYOUT1_BESIDE if beside is None else beside
    for name, rebind in beside.items():
        text, n = re.subn(r'(<action name="%s">.*?)(\s*</action>)' % name, lambda m: m.group(1) + rebind + m.group(2),
                          text, count=1, flags=re.S)
        assert n == 1, name
    text, n = re.subn(r'(<actionmap name="tractor_beam">.*?)(\s*</actionmap>)', lambda m: m.group(1) + new + m.group(2),
                      text, count=1, flags=re.S)
    assert n == 1
    text = text.replace('<joystick instance="2"/>', '<joystick instance="2"/><gamepad instance="1"/>', 1)
    text = text.replace('<modifiers', '<options type="gamepad" instance="1" Product="Controller (Gamepad)"/><modifiers', 1)
    return text


class GamepadSlot(unittest.TestCase):
    """Plan T790 XT-1, XT-2, XT-4: one slot per device type, without the game."""

    def test_xt1_device_of(self):
        for inp, dev in (("js1_button2", "js"), ("js12_x", "js"), ("gp1_y", "gp"), ("gp1_shoulderl+thumbrx", "gp"),
                         ("kb1_lalt+k", "kb"), ("mo1_mouse2", "mo"), (" js1_ ", "js"), ("", None), ("JS2_button1", None),
                         ("button3", None), ("gp_y", None), (None, None)):
            self.assertEqual(gamedata.device_of(inp), dev, inp)

    def test_xt2_a_multi_bind_is_two_rebinds_of_one_device(self):
        st = gamedata.slot_state
        for defaults, state in (([], "unbound"), (["button3"], "cleared")):
            s = st(defaults, [("js1_ ", None), ("gp1_y", "press")])
            self.assertEqual((s["state"], s["kinds"]), (state, []))
        self.assertIn("multi-bind", st([], [("js1_button2", None), ("js1_button3", None)])["kinds"])
        self.assertEqual(st([], [("gp1_y", None), ("gp1_x", None)])["kinds"], ["multi-bind"])
        s = st([], [("js1_button2", None), ("kb1_e", None)])
        self.assertEqual((s["state"], s["input"], s["kinds"]), ("bound", "js1_button2", ["other-device"]))
        self.assertEqual(st([], [("zz1_x", None), ("button3", None)])["kinds"], ["multi-bind", "other-device"])
        self.assertEqual(st([], [("gp1_y", None), ("js2_button5", "press")])["input"], "js2_button5")

    def test_xt4_pad_slot(self):
        ps = gamedata.pad_slot
        self.assertIsNone(ps(None))
        self.assertIsNone(ps([("js1_button2", None), ("kb1_e", None)]))
        self.assertEqual(ps([("js1_ ", None), ("gp1_y", "press")]), {"input": "gp1_y", "mode": "press"})
        self.assertEqual(ps([("gp1_shoulderl+a", None)]), {"input": "gp1_shoulderl+a", "mode": None})
        self.assertEqual(ps([("gp1_y", None), ("gp1_x", " tap ")]), {"input": "gp1_x", "mode": "tap"})
        for clear in ("gp1_ ", "gp1_", " gp2_  "):
            self.assertEqual(ps([("gp1_y", None), (clear, None)]), {"cleared": True}, clear)

    def test_xt11_the_list_holds_no_problem_for_a_gamepad_rebind(self):
        text = PROFILE.replace('activationMode="delayed_press"/></action>\n  <action name="v_strafe_up"',
                               'activationMode="delayed_press"/><rebind input="gp1_y" activationMode="press"/></action>\n'
                               '  <action name="v_strafe_up"', 1)
        text = text.replace('<action name="v_toggle_landing_system"><rebind input="js1_ "/></action>',
                            '<action name="v_toggle_landing_system"><rebind input="js1_ "/><rebind input="gp1_x"/></action>', 1)
        self.assertEqual(text.count("gp1_"), 2)
        plain, doc = build(), build(profile=gamedata.profile_bindings(ET.fromstring(text)))
        self.assertIn(("other-device", "spaceship_movement", "v_ifcs_toggle_esp"), problems(doc))       # the keyboard's
        self.assertEqual(problems(doc), problems(plain))
        for aid in ("v_autoland", "v_toggle_landing_system"):
            self.assertEqual(entry(doc, "spaceship_movement", aid), entry(plain, "spaceship_movement", aid), aid)


# The invented profile without its deliberate faults (the unknown and wrong-map actions, the multi-bind):
# `check` on the built archive exits 0 on it.
CLEAN = (PROFILE.replace('<rebind input="js1_button25"/><rebind input="js1_button26"/>', '<rebind input="js1_button25"/>', 1)
         .replace('  <action name="v_no_such_action"><rebind input="js1_button3"/></action>\n', '', 1)
         .replace('  <action name="v_pitch_mouse"><rebind input="js1_button4"/></action>\n', '', 1))
FORWARD = '<action name="v_strafe_forward"><rebind input="js2_roty"/></action>'


class BadPrefix(unittest.TestCase):
    """Review T802 C1, the lead's ruling of T806: `check` reports each `<rebind>` whose input has no
    known device prefix (js<N>_, gp<N>_, kb<N>_, mo<N>_, in lower case) as a BAD-PREFIX line naming the
    actionmap, the action and the input as written, and exits 1. On the built archive (no game needed).
    Also review T802's mutant M5: a gamepad clear is never a PAD-INPUT."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="scdash-actions-prefix-")
        cls.p4k = write_game(Path(cls.tmp) / "LIVE")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def check(self, text):
        path = Path(self.tmp) / "fixture.xml.txt"
        path.write_text(text, encoding="utf-8")
        with mock.patch.object(gamedata, "stray_profiles", lambda m: []):     # the repo's MOZA.xml is not this test's
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = gamedata.cmd_check(mock.Mock(p4k=self.p4k, mapping=path))
        return code, out.getvalue()

    def bad_lines(self, out):
        return [ln for ln in out.splitlines() if "BAD-PREFIX" in ln]

    def test_the_clean_profile_passes(self):
        code, out = self.check(CLEAN)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.bad_lines(out), [])

    def test_each_bad_form_is_one_line_and_exit_1(self):
        for rebind, shown in (('<rebind input="GP1_y"/>', "'GP1_y'"), ('<rebind input="gp_y"/>', "'gp_y'"),
                              ('<rebind input="jsl_x"/>', "'jsl_x'"), ('<rebind input="JS1_button5"/>', "'JS1_button5'"),
                              ('<rebind input=""/>', "''"), ('<rebind/>', "no input attribute"),
                              ('<rebind input="js1x"/>', "'js1x'"), ('<rebind input="xi1_a"/>', "'xi1_a'")):
            with self.subTest(rebind=rebind):
                code, out = self.check(CLEAN.replace(FORWARD, '<action name="v_strafe_forward">%s</action>' % rebind, 1))
                self.assertEqual(code, 1, out)
                self.assertEqual(self.bad_lines(out), [
                    "  BAD-PREFIX spaceship_movement / v_strafe_forward  - %s: no known device prefix "
                    "(js<N>_, gp<N>_, kb<N>_ or mo<N>_, in lower case)" % shown])
                self.assertIn("MULTI-BIND: 0", out)

    def test_one_line_per_bad_rebind_in_the_profiles_order(self):
        text = (CLEAN.replace(FORWARD, '<action name="v_strafe_forward"><rebind input="GP1_y"/></action>', 1)
                .replace('<rebind input="js1_button16"/>', '<rebind input="gp_y"/>', 1)
                .replace('<rebind input="js1_button12"/>', '<rebind input="JS1_button12"/>', 1))
        code, out = self.check(text)
        self.assertEqual(code, 1, out)
        self.assertEqual([ln.split(" - ")[0].split()[1:] for ln in self.bad_lines(out)],
                         [["spaceship_movement", "/", "v_strafe_forward"], ["spaceship_salvage", "/", "v_salvage_reset_gimbal"],
                          ["spaceship_mining", "/", "v_mining_use_consumable1"]])

    def test_an_upper_case_rebind_beside_a_joystick_one(self):
        # Review T802's probe nopad_js_upper: before B1 a MULTI-BIND (exit 1), after B1 silent (exit 0).
        code, out = self.check(CLEAN.replace(FORWARD, '<action name="v_strafe_forward"><rebind input="js2_roty"/>'
                                                      '<rebind input="JS1_button3"/></action>', 1))
        self.assertEqual(code, 1, out)
        self.assertIn("MULTI-BIND: 0", out)
        self.assertEqual(len(self.bad_lines(out)), 1, out)
        self.assertIn("v_strafe_forward  - 'JS1_button3'", out)

    def test_known_prefixes_and_clears_are_no_bad_prefix(self):
        for rebind in ('<rebind input="js1_ "/>', '<rebind input="js1_"/>', '<rebind input="js12_x"/>',
                       '<rebind input=" js2_roty "/>', '<rebind input="kb1_e"/>', '<rebind input="mo1_mouse2"/>',
                       '<rebind input="gp1_ "/>'):
            with self.subTest(rebind=rebind):
                code, out = self.check(CLEAN.replace(FORWARD, '<action name="v_strafe_forward">%s</action>' % rebind, 1))
                self.assertEqual(self.bad_lines(out), [], out)
                self.assertEqual(code, 0, out)

    def test_m5_a_gamepad_clear_is_no_pad_input(self):
        code, out = self.check(CLEAN.replace(FORWARD, '<action name="v_strafe_forward"><rebind input="js2_roty"/>'
                                                      '<rebind input="gp1_ "/></action>', 1))
        self.assertEqual(code, 0, out)
        self.assertNotIn("PAD-INPUT", out)
        self.assertIn("Gamepad rebinds in this profile: 1", out)
        self.assertIn("  gp1_ (clear)             spaceship_movement / v_strafe_forward", out)


@unittest.skipIf(P4K is None, "Data.p4k not found")
class GamepadWithTheGame(unittest.TestCase):
    """Plan T790 XT-6 to XT-10 and XT-11 on the installed game (read-only), with the real profile."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="scdash-actions-pad-")
        cls.real = PAD_REBIND.sub("", (ROOT / "MOZA.xml").read_text(encoding="utf-8"))
        cls.game = gamedata.load_game_data(P4K)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def check(self, text, name="fixture"):
        path = Path(self.tmp) / (name + ".xml.txt")
        path.write_text(text, encoding="utf-8")
        # stray_profiles() off: with --mapping outside the repo, the repo's own MOZA.xml is a STRAY-PROFILE
        with mock.patch.object(gamedata, "load_game_data", lambda p: self.game), \
                mock.patch.object(gamedata, "stray_profiles", lambda m: []):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = gamedata.cmd_check(mock.Mock(p4k=P4K, mapping=path))
        return code, out.getvalue()

    def test_xt6_xt8_a_joystick_and_a_gamepad_rebind_on_one_action(self):
        code, out = self.check(with_layout1(self.real))
        self.assertEqual(code, 0, out)
        self.assertIn("MULTI-BIND: 0", out)
        self.assertNotIn("MULTI-BIND ", out)
        self.assertNotIn("PAD-INPUT", out)
        section = out[out.index("Gamepad rebinds in this profile: 7"):]
        at = 0
        for want in ("  gp1_y                    tractor_beam / tractor_beam_increase_distance (press)  replaces stock: shoulderr",
                     "  gp1_x                    tractor_beam / tractor_beam_decrease_distance (press)  replaces stock: shoulderl",
                     "      shares on foot: player / reload (tap); player / holster (delayed_press_medium)",
                     "  gp1_shoulderl            tractor_beam / tractor_beam_rotate (hold)  replaces stock: nothing",
                     "  gp1_shoulderl+thumbry    tractor_beam / tractor_beam_rotate_y (-)  replaces stock: nothing "
                     "(the game's file gives this action no gamepad slot)",
                     "      shares on foot: zero_gravity_eva / eva_strafe_vertical (-)"):
            i = section.find(want, at)
            self.assertGreaterEqual(i, 0, want + "\n" + section)
            at = i + len(want)
        lines = section.splitlines()[1:]
        self.assertEqual(len([ln for ln in lines if ln.startswith("  gp1_")]), 7)
        self.assertTrue(lines[0].startswith("  gp1_shoulderl+a "), lines[0])          # the profile's order
        self.assertIn("tractor_beam_reset_rotation", lines[0])

    def test_xt5_no_gamepad_rebind_no_section(self):
        code, out = self.check(self.real, "real")
        self.assertNotIn("Gamepad rebinds", out)
        self.assertNotIn("BAD-PREFIX", out)
        self.assertEqual(code, 0, out)

    def test_the_real_profile_has_no_bad_prefix(self):
        code, out = self.check((ROOT / "MOZA.xml").read_text(encoding="utf-8"), "moza")
        self.assertNotIn("BAD-PREFIX", out)
        self.assertEqual(code, 0, out)

    def test_bad_prefixes_in_the_block_one_line_each(self):
        # Review T802 C1: a typing mistake in a prefix passed `check` silently and only shrank the section.
        text = with_layout1(self.real)
        for old, new in (('"gp1_shoulderl+a"', '"GP1_shoulderl+a"'), ('"gp1_y"', '"gp_y"'), ('"gp1_x"', '"jsl_x"'),
                         ('input="gp1_shoulderl"', 'input="JS1_button5"'), ('"gp1_shoulderl+thumbrx"', '""'),
                         ('input="gp1_shoulderl+thumbry"', '')):
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        code, out = self.check(text, "bad_prefixes")
        self.assertEqual(code, 1, out)
        lines = [ln for ln in out.splitlines() if "BAD-PREFIX" in ln]
        self.assertEqual([ln.split("  - ")[1].split(": no known")[0] for ln in lines],
                         ["'GP1_shoulderl+a'", "'gp_y'", "'jsl_x'", "'JS1_button5'", "''", "no input attribute"], out)
        self.assertTrue(all(ln.startswith("  BAD-PREFIX tractor_beam / tractor_beam_") for ln in lines), lines)
        self.assertIn("MULTI-BIND: 0", out)
        self.assertIn("Gamepad rebinds in this profile: 1", out)

    def test_m11_an_on_foot_slot_the_profile_clears_is_not_shared(self):
        # Review T802 mutant M11: player / reload's gamepad slot cleared, so plain X is not reload's.
        text = with_layout1(self.real).replace(
            "</ActionMaps>", '<actionmap name="player"><action name="reload"><rebind input="gp1_ "/></action></actionmap>\n'
                             "</ActionMaps>", 1)
        code, out = self.check(text, "reload_cleared")
        self.assertEqual(code, 0, out)
        lines = out[out.index("Gamepad rebinds in this profile: 8"):].splitlines()
        i = next(n for n, ln in enumerate(lines) if ln.startswith("  gp1_x "))
        self.assertIn("shares on foot: player / holster", lines[i + 1])
        self.assertNotIn("player / reload", lines[i + 1])
        self.assertTrue(any(ln.startswith("  gp1_ (clear)             player / reload") for ln in lines), out)

    def test_xt9_shares_use_the_bindings_in_force(self):
        _code, out = self.check(with_layout1(self.real))
        lines = out[out.index("Gamepad rebinds in this profile"):].splitlines()
        after = {lines[i].split()[0]: lines[i + 1] if i + 1 < len(lines) and "shares on foot" in lines[i + 1] else ""
                 for i in range(1, len(lines)) if lines[i].startswith("  gp1_")}
        self.assertIn("player / reload", after["gp1_x"])
        self.assertIn("player / holster", after["gp1_x"])
        self.assertEqual(after["gp1_shoulderl"], "")                       # stock pull (LB) is moved to X
        self.assertIn("zero_gravity_eva / eva_strafe_vertical", after["gp1_shoulderl+thumbry"])
        # without the rebind of pull, plain LB is stock pull's again, and the exit code stays 0
        beside = dict(LAYOUT1_BESIDE)
        del beside["tractor_beam_decrease_distance"]
        code, out = self.check(with_layout1(self.real, beside=beside), "no_pull")
        lines = out[out.index("Gamepad rebinds in this profile: 6"):].splitlines()
        i = next(n for n, ln in enumerate(lines) if ln.startswith("  gp1_shoulderl "))
        self.assertIn("tractor_beam / tractor_beam_decrease_distance", lines[i + 1])
        self.assertEqual(code, 0)

    def test_xt8_the_mode_in_force_is_the_rebinds_own(self):
        new = LAYOUT1_NEW.replace('"gp1_shoulderl"/>', '"gp1_shoulderl" activationMode="double_tap"/>', 1)
        _code, out = self.check(with_layout1(self.real, new=new))
        self.assertIn("  gp1_shoulderl            tractor_beam / tractor_beam_rotate (double_tap)  replaces stock: nothing", out)

    def test_xt7_two_gamepad_rebinds_on_one_action(self):
        beside = dict(LAYOUT1_BESIDE, tractor_beam_increase_distance='<rebind input="gp1_y"/><rebind input="gp1_b"/>')
        code, out = self.check(with_layout1(self.real, beside=beside))
        self.assertEqual(code, 1)
        self.assertIn("MULTI-BIND: 1", out)
        self.assertIn("  MULTI-BIND tractor_beam / tractor_beam_increase_distance  - 2 gamepad rebinds ('gp1_y', 'gp1_b'); "
                      "the game keeps only the last", out)

    def test_xt10_a_part_no_stock_gamepad_binding_uses(self):
        for bad, part in (("gp1_sholderl", "sholderl"), ("gp1_shoulderl+thumbrz", "thumbrz")):
            new = LAYOUT1_NEW.replace('"gp1_shoulderl"/>', '"%s"/>' % bad, 1)
            code, out = self.check(with_layout1(self.real, new=new))
            self.assertEqual(code, 1, out)
            self.assertIn("  PAD-INPUT tractor_beam / tractor_beam_rotate  - %r: no stock gamepad binding of this build "
                          "uses %r" % (bad, part), out)
            self.assertEqual(out.count("PAD-INPUT"), 1)
        code, out = self.check(with_layout1(self.real))
        self.assertNotIn("PAD-INPUT", out)                                  # gp1_shoulderl+thumbrx among them

    def test_xt11_the_list_on_the_real_profile_with_the_block(self):
        mapping = Path(self.tmp) / "list.xml.txt"
        mapping.write_text(with_layout1(self.real), encoding="utf-8")
        out = Path(self.tmp) / "rig" / "actions.json"
        r = run_actions(P4K, mapping, ROOT / "dashboard" / "web" / "rig" / "rig.json", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(out.read_text(encoding="utf-8"))
        kinds = {(p["kind"], p.get("action")) for p in doc["_meta"]["problems"]}
        self.assertFalse({k for k in kinds if k[0] in ("multi-bind", "other-device")}, kinds)


def installed_saved():
    """The game's saved profile beside the installed game (read-only), or None."""
    if P4K is None:
        return None
    p = P4K.parent / "user" / "client" / "0" / "Profiles" / "default" / "actionmaps.xml"
    return p if p.is_file() else None
if P4K is None:
    print("test_actions: Data.p4k not found (set SCDASH_LIVE to the game's LIVE folder); "
          "tests 11 to 14 are skipped.", file=sys.stderr)


@unittest.skipIf(P4K is None, "Data.p4k not found")
class WithTheGame(unittest.TestCase):
    """11 to 14. The installed game, read-only. Only these open the archive."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="scdash-actions-game-")
        cls.out = Path(cls.tmp) / "rig" / "actions.json"
        cls.rig = ROOT / "dashboard" / "web" / "rig" / "rig.json"
        cls.mapping = ROOT / "MOZA.xml"
        cls.saved = installed_saved()
        cls.extra = ("--saved", str(cls.saved)) if cls.saved else ()
        cls.built = run_actions(P4K, cls.mapping, cls.rig, cls.out, *cls.extra)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_11_a_full_build(self):
        self.assertEqual(self.built.returncode, 0, self.built.stderr)
        doc = json.loads(self.out.read_text(encoding="utf-8"))
        meta = doc["_meta"]
        self.assertIs(meta["game_read"], True)
        self.assertEqual(meta["unsorted"], [])
        self.assertEqual(meta["problems"], [])
        for (m, aid), rebinds in gamedata.read_profile(self.mapping).items():
            js = [i.strip() for i, _mode in rebinds if gamedata.device_of(i) == "js"]
            if not js:
                continue        # the controller's slot only (plan T790): no joystick input to find in the list
            e = entry(doc, m, aid)
            self.assertIsNotNone(e, (m, aid))
            last = js[-1]       # the joystick slot is the last joystick rebind, whatever follows it (T797)
            if gamedata.CLEAR.fullmatch(last):
                self.assertTrue(e["state"] == "cleared" or e.get("slot_cleared"), (m, aid))
            else:
                self.assertEqual((e["state"], e["input"]), ("bound", last), (m, aid))
        leaked = [(g["id"], a["id"], a["input"]) for g in doc["groups"] for a in g["actions"]
                  if (a.get("input") or "").startswith("gp")]
        self.assertEqual(leaked, [])    # a gamepad rebind is never an action's joystick input

    def test_12_check(self):
        self.assertEqual(self.built.returncode, 0, self.built.stderr)
        r = run_actions(P4K, self.mapping, self.rig, self.out, "--check", *self.extra)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.mapping.read_text(encoding="utf-8")
        self.assertIn('input="js2_button57"', text)
        copy_ = Path(self.tmp) / "MOZA.xml.txt"                # a copy outside the repo, not named .xml
        copy_.write_text(text.replace('input="js2_button57"', 'input="js2_button44"', 1), encoding="utf-8")
        r = run_actions(P4K, copy_, self.rig, self.out, "--check", *self.extra)
        self.assertEqual(r.returncode, 10, r.stdout + r.stderr)

    def test_15_inputs_words_and_modes(self):
        """KY-W2, KY-W4, KY-D2 on the installed build; no saved-profile problem in the user's own file."""
        self.assertEqual(self.built.returncode, 0, self.built.stderr)
        doc = json.loads(self.out.read_text(encoding="utf-8"))
        meta = doc["_meta"]
        kinds = {p["kind"] for p in meta["problems"]}
        self.assertFalse(kinds & {"unworded-key", "saved-unread", "saved-unknown"}, meta["problems"])
        if self.saved:
            self.assertEqual((meta["saved"]["read"], meta["saved"]["why"]), (True, None))
        tags = {k: v["tag"] for k, v in meta["activation"].items()}
        want = {"tap": "tap", "tap_quicker": "tap", "double_tap": "double tap", "double_tap_nonblocking": "double tap",
                "delayed_press": "hold", "delayed_press_quicker": "hold", "hold": "hold", "hold_no_retrigger": "hold",
                "delayed_hold": "hold", "delayed_hold_no_retrigger": "hold", "delayed_press_medium": "hold 0.5 s",
                "delayed_press_long": "hold 1.5 s", "delayed_hold_long": "hold 1.5 s", "press": "", "all": "",
                "smart_toggle": "", "hold_toggle": "", "press_quicker": ""}
        self.assertEqual({k: tags[k] for k in want if k in tags}, {k: v for k, v in want.items() if k in tags})
        self.assertTrue(all(t in ("", "tap", "double tap", "hold") or re.fullmatch(r"hold \d+(\.\d+)? s", t)
                            for t in tags.values()), tags)
        ads = {i["dev"]: i for i in entry(doc, "spaceship_view", "v_ads_toggle")["inputs"]}
        self.assertNotIn("mode", ads["mouse"])
        self.assertEqual(ads["pad"]["mode"], "hold")
        tree, labels = gamedata.load_game_data(P4K)
        missing = []
        for _name, _am, actions in gamedata.game_maps(tree):
            for a in actions:
                for slot, raw, _mode in gamedata.stock_binds(a):
                    if not gamedata.is_hmd(raw):
                        gamedata.key_parts(gamedata.dev_of(slot, raw), raw, missing)
        self.assertEqual(missing, [])                       # every token of all the build's actions

    def test_16_the_lists(self):
        """KY-L3 to KY-L7, KY-L9, KY-L11 on the installed build with the tracked hand table."""
        self.assertEqual(self.built.returncode, 0, self.built.stderr)
        doc = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(lproblems(doc), [])
        L, act = doc["lists"], doc["_meta"]["activation"]

        def parts(item, dev):
            return [b["parts"] for b in item["inputs"] if b["dev"] == dev]

        t0 = L["activities"]["travel"]["items"][0]
        self.assertEqual(("%s/%s" % (t0["map"], t0["id"]), parts(t0, "kb")),
                         ("spaceship_movement/v_ifcs_vector_decoupling_toggle", [["C"]]))
        every = [i for p in ("activities", "contexts") for b in L[p].values() for i in b["items"]]
        self.assertFalse([i for i in every if i["id"] == "v_pitch_up"])
        for b in L["activities"].values():
            for i in b["items"]:
                e = entry(doc, i["map"], i["id"])        # absent: no menu name and it does not touch the stick
                self.assertTrue(e is None or not (e["state"] == "bound" or (e["state"] == "stock" and "row" in e["stock"])), i)
        brake = litem(doc, "contexts", "ground", "vehicle_driver/v_brake")
        self.assertEqual(parts(brake, "pad"), [["LB", "Right stick press"]])
        tags = []
        for aid in ("mobiglas", "v_starmap"):
            i = litem(doc, "contexts", "ground", "vehicle_general/" + aid)
            pad = [b for b in i["inputs"] if b["dev"] == "pad"]
            self.assertEqual([b["parts"] for b in pad], [["LB", "View"]], aid)
            tags.append(act[pad[0].get("mode") or i["act"]]["tag"])
        self.assertNotEqual(tags[0], tags[1])
        rot = litem(doc, "contexts", "tool.tractor", "tractor_beam/tractor_beam_rotate")
        self.assertEqual((rot.get("worded"), parts(rot, "kb")), (True, [["R"]]))
        names = {x["class"]: x["name"] for t in L["tools"] for x in [t] + t.get("heads", [])}
        self.assertEqual((names["grin_tractor_01"], names["grin_salvage_repair_01"]), ("MaxLift Tractor Beam", "Cambio SRT"))
        hand = gamedata.read_hand(HAND_FILE)["table"]
        self.assertEqual(sorted(names), sorted({x["class"] for t in hand["tools"] for x in [t] + t.get("heads", [])}))  # a head shared by several tools is one class
        foot = L["contexts"]["foot"]["items"]
        self.assertEqual("%s/%s" % (foot[0]["map"], foot[0]["id"]), "player/gp_movey")
        # Interaction Mode is on Y since the controller's tractor-beam layout 4 (MOZA.xml, 9b20bf9, Dec 15; stock RB)
        for key, want in (("player/gp_jump", [["A"]]), ("player_choice/pc_interaction_mode", [["Y"]]),
                          ("player/toggle_flashlight", [["LB", "D-pad down"]])):
            self.assertEqual(parts(litem(doc, "contexts", "foot", key), "pad"), want, key)
        self.assertFalse([i for i in foot if i.get("worded")])

    def test_13_check_prints_what_it_printed_before(self):
        # The real profile with its gamepad rebinds taken out, in a copy outside the repo (plan T790
        # XT-5): the old check knew no gamepad slot, and the new prints a gamepad section only for them.
        nopad = Path(self.tmp) / "moza_nopad.xml.txt"
        text = PAD_REBIND.sub("", self.mapping.read_text(encoding="utf-8"))
        # An action the file holds for the controller alone (ISSUES 44) goes with its line: left empty,
        # the old check took it for an override of the stock joystick input, and the new one does not.
        text = re.sub(r"<action name=\"[^\"]*\">(?:\s|<!--(?:(?!-->).)*-->)*</action>", "", text, flags=re.S)
        nopad.write_text(text, encoding="utf-8")
        self.assertFalse([i for rb in gamedata.profile_bindings(ET.parse(nopad).getroot()).values() for i, _m in rb
                          if gamedata.device_of(i) == "gp"])
        tree, labels = gamedata.load_game_data(P4K)
        args = mock.Mock(p4k=P4K, mapping=nopad)
        with mock.patch.object(gamedata, "load_game_data", lambda p: (tree, labels)):
            with contextlib.redirect_stdout(io.StringIO()) as new:
                new_code = gamedata.cmd_check(args)
            with contextlib.redirect_stdout(io.StringIO()) as old:
                old_code = old_cmd_check(args)
        self.assertEqual(new.getvalue().splitlines(), old.getvalue().splitlines())
        self.assertEqual(new_code, old_code)
        self.assertGreater(len(new.getvalue().splitlines()), 10)

    def test_14_the_directory_is_read_in_pieces(self):
        rec = []

        class Proxy:
            def __init__(self, f):
                self.f, self.reads = f, []

            def read(self, n=-1):
                self.reads.append((self.f.tell(), n))
                return self.f.read(n)

            def seek(self, *a):
                return self.f.seek(*a)

            def tell(self):
                return self.f.tell()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.f.close()

        real = gamedata.open_archive

        def opener(p):
            px = Proxy(real(p))
            rec.append(px)
            return px

        with mock.patch.object(gamedata, "open_archive", opener):
            tree, labels = gamedata.load_game_data(P4K)
        self.assertGreater(len(gamedata.game_maps(tree)), 10)
        self.assertGreater(len(labels), 1000)
        with gamedata.open_archive(P4K) as f:
            off, size = gamedata.directory_bounds(f)
        reads = [(p, n) for px in rec for p, n in px.reads]
        in_cd = [n for p, n in reads if off <= p < off + size]
        self.assertTrue(in_cd)
        self.assertLessEqual(max(in_cd), gamedata.CD_CHUNK)
        self.assertLessEqual(max(n for _p, n in reads), gamedata.ENTRY_MAX)


class BareLabelKeys(unittest.TestCase):
    """T487: a UILabel or UIDescription written with no '@' that is a key of global.ini is looked up
    there, in the actions list and in the catalog alike (build 4.10.201.48085 writes three descriptions
    so, e.g. Docking (Initiate)'s `ui_CIToggleLandingSystem_DockDesc`). An '@' key behaves as before,
    '' when global.ini has no such line, and a string that is no key is kept as it is."""

    def sample(self):
        s = load_sample()
        s["labels"].update({"ui_Bare_Label": "Bare Label", "UI_Bare_Desc": "Bare Description"})
        hud = next(m for m in s["actionmaps"] if m["name"] == "spaceship_hud")
        hud["actions"] += [
            {"name": "v_bare", "activationMode": "press", "UILabel": "ui_bare_LABEL", "UIDescription": "ui_Bare_Desc"},
            {"name": "v_plain", "activationMode": "press", "UILabel": "Plain Label", "UIDescription": "Not a key here"},
            {"name": "v_at_missing", "activationMode": "press", "UILabel": "@ui_bare_label",
             "UIDescription": "@ui_no_such_key"},
        ]
        return s

    def test_resolve_label(self):
        labels = gamedata.parse_labels(b"ui_Bare=Bare text\nui_at=At text\n")
        r = gamedata.resolve_label
        self.assertEqual(r(labels, "@ui_at"), "At text")
        self.assertEqual(r(labels, "@UI_AT"), "At text")
        self.assertEqual(r(labels, "@ui_missing"), "")
        self.assertEqual(r(labels, "ui_bare"), "Bare text")
        self.assertEqual(r(labels, "UI_BARE"), "Bare text")
        self.assertEqual(r(labels, "ui_missing"), "ui_missing")
        self.assertEqual(r(labels, "Plain words"), "Plain words")
        self.assertEqual(r(labels, ""), "")
        self.assertEqual(r(labels, None), "")

    def test_the_actions_lists_game_part(self):
        hud = next(g for g in sample_game(self.sample())["groups"] if g["id"] == "spaceship_hud")
        rows = {a["id"]: (a["label"], a["desc"]) for a in hud["actions"]}
        self.assertEqual(rows["v_bare"], ("Bare Label", "Bare Description"))
        self.assertEqual(rows["v_plain"], ("Plain Label", "Not a key here"))
        self.assertEqual(rows["v_at_missing"], ("Bare Label", ""))

    def test_the_catalog(self):
        s = self.sample()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "reference").mkdir()
            with mock.patch.object(gamedata, "ROOT", Path(tmp)), \
                    mock.patch.object(gamedata, "load_game_data",
                                      lambda p4k: (sample_tree(s), gamedata.parse_labels(sample_ini(s)))), \
                    mock.patch.object(gamedata, "build_info", lambda p4k: {"short": "9.9", "long": "a test build"}), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gamedata.cmd_catalog(mock.Mock(p4k=Path(tmp) / "Data.p4k")), 0)
            text = (Path(tmp) / "reference" / "SC_KEYBINDS_DATABASE_v9.9.md").read_text(encoding="utf-8")
        self.assertIn("| `v_bare` | Bare Label | Bare Description | ", text)
        self.assertIn("| `v_plain` | Plain Label | Not a key here | ", text)
        self.assertIn("| `v_at_missing` | Bare Label |  | ", text)


def old_cmd_check(args):
    """tools/gamedata.py cmd_check() as it was at 0a46c58, before the builder (kept verbatim but for the
    module prefix), for test 13."""
    g = gamedata
    profile, _labels = g.load_game_data(args.p4k)
    info = g.build_info(args.p4k)
    maps = g.game_maps(profile)
    where = {}
    in_map = {}
    for name, _am, actions in maps:
        for a in actions:
            where.setdefault(a.get('name'), []).append(name)
            in_map[(name, a.get('name'))] = a

    mroot = ET.parse(args.mapping).getroot()
    bound, used = set(), {}
    unknown, wrong, ok = [], [], 0
    rebinds = {}
    for am in mroot.iter('actionmap'):
        for a in am.findall('action'):
            key = (am.get('name'), a.get('name'))
            bound.add(key)
            rebinds.setdefault(key, []).extend(r.get('input') or '' for r in a.findall('rebind'))
            for r in a.findall('rebind'):
                inp = (r.get('input') or '').strip()
                if inp and not inp.endswith('_'):
                    used.setdefault(inp, []).append('%s/%s' % key)
            if key[1] not in where:
                unknown.append(key)
            elif key not in in_map:
                wrong.append((key, where[key[1]]))
            else:
                ok += 1

    print('Game:    Star Citizen Alpha %s (%s)' % (info['short'], info['long']))
    print('Mapping: %s' % args.mapping)
    print('')
    multi = [(key, inputs) for key, inputs in rebinds.items() if len(inputs) > 1]
    print('OK: %d   UNKNOWN: %d   WRONG-MAP: %d   MULTI-BIND: %d' % (ok, len(unknown), len(wrong), len(multi)))
    for m, a in unknown:
        print('  UNKNOWN    %s / %s  - no such action in this build' % (m, a))
    for (m, a), maps_ in wrong:
        print('  WRONG-MAP  %s / %s  - the game defines it in: %s' % (m, a, ', '.join(maps_)))
    for (m, a), inputs in multi:
        print('  MULTI-BIND %s / %s  - %d rebinds (%s); the game keeps only the last'
              % (m, a, len(inputs), ', '.join(repr(i) for i in inputs)))
    strays = g.stray_profiles(args.mapping)
    for path in strays:
        print('  STRAY-PROFILE %s  - a second control profile under the mappings folder; the game '
              'lists it in its profile menu. Move it out or give it another extension.' % path)

    colliding, quiet = [], []
    for name, _am, actions in maps:
        for a in actions:
            if (name, a.get('name')) in bound:
                continue
            for j in g.default_binds(a, 'joystick'):
                clash = used.get('js1_' + j.split('+')[-1], [])
                (colliding if clash else quiet).append((name, a.get('name'), j, g.activation(a), clash))
    print('')
    print('GHOST defaults on an input this profile also binds (both fire where both maps are active): %d' % len(colliding))
    for m, a, j, mode, clash in colliding:
        print('  js1_%-10s %s / %s (%s)  <->  %s' % (j, m, a, mode or '-', '; '.join(clash)))
    print('')
    print('Other un-overridden joystick defaults (input not otherwise used by this profile): %d' % len(quiet))
    for m, a, j, mode, _clash in quiet:
        print('  js1_%-10s %s / %s (%s)' % (j, m, a, mode or '-'))
    return 1 if (unknown or wrong or multi or strays) else 0


if __name__ == "__main__":
    unittest.main()
