"""Tests of `scffb/bindings.py`: the player's own bindings to the buttons the effects follow (plan T1220
sections 5.1 to 5.3; R-B1 to R-B5). The profiles in `bindings_fixture/` and the ones made here are
invented; they end in `.xml.txt` because the game lists every `.xml` under its mappings folder."""
import ast
import re
import sys
import tempfile
import unittest
from pathlib import Path

import scffb_testlib as tl          # the tests' fence, and ffb/ on sys.path
from scffb import bindings

FIXTURES = tl.TESTS / "bindings_fixture"
REPO = tl.FFB.parent

AB6, AB9, MTQ, OTHER = (0x346E, 0x1002), (0x346E, 0x1000), (0x346E, 0x1101), (0xCAFE, 0x0001)
SLOTS = {AB6: "ab6", AB9: "ab6", MTQ: "mtq"}            # sources.SLOTS, written out
PING = ("spaceship_radar", "v_invoke_ping")
LASER = ("spaceship_mining", "v_toggle_mining_laser_fire")

# The plan's section 5.2: what the user's own profile gives, and what effects.BUILTIN holds.
USERS = {"guns1": (("ab6", 1),), "guns2": (("ab6", 6),), "missile": (("ab6", 2),), "mode_toggle": (("ab6", 4),),
         "laser": (("ab6", 1),), "laser_type": (("ab6", 24),), "module": (("ab6", 12), ("ab6", 13), ("ab6", 14)),
         "jettison": (("mtq", 1),), "focused": (("ab6", 1),), "left": (("mtq", 2),), "right": (("mtq", 3),),
         "disintegrate": (("ab6", 10),), "fracture": (("ab6", 8),), "structural": (("ab6", 24),),
         "salvage_modifier": (("ab6", 11),), "tractor": (("ab6", 2),), "ping": (("ab6", 20),)}


def product(device, tail="0000-0000-0000-504944564944"):
    return "A stick  {%04X%04X-%s}" % (device[1], device[0], tail)


def text_of(sticks, binds=()):
    """A profile as the game writes one: `sticks` {instance: Product or None}, `binds` a list of
    ((actionmap, action), input) or ((actionmap, action), input, activationMode)."""
    out = ["<ActionMaps>", " <ActionProfiles profileName=\"default\">"]
    for n, name in sticks.items():
        out.append('  <options type="joystick" instance="%s"%s/>' % (n, ' Product="%s"' % name if name else ""))
    for (actionmap, action), text, *mode in binds:
        out.append('  <actionmap name="%s"><action name="%s"><rebind input="%s"%s/></action></actionmap>'
                   % (actionmap, action, text, ' activationMode="%s"' % mode[0] if mode else ""))
    return "\n".join(out + [" </ActionProfiles>", "</ActionMaps>"])


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="scffb-bindings-")
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "actionmaps.xml.txt"

    def read(self, data):
        self.path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return bindings.read(self.path)

    def derive(self, sticks, binds=()):
        """(the map, {(actionmap, action): Line}) of a profile made here."""
        profile = self.read(text_of(sticks, binds))
        self.assertIsNotNone(profile)
        buttons, lines = bindings.derive(profile, SLOTS)
        return buttons, {(x.actionmap, x.action): x for x in lines}

    def ping(self, text, sticks=None):
        """(instance, button, outcome) of the ping bound to `text`, an AB9 as joystick 1."""
        line = self.derive(sticks or {1: product(AB9)}, [(PING, text)])[1][PING]
        return line.instance, line.button, line.outcome


class TheTable(unittest.TestCase):
    def test_every_role_has_its_actions_and_no_action_two_roles(self):
        self.assertEqual(tuple(bindings.ACTIONS), bindings.ROLES)
        self.assertEqual(tuple(bindings.EMPTY.items()), tuple((role, ()) for role in bindings.ROLES))
        actions = [key for role in bindings.ROLES for key in bindings.ACTIONS[role]]
        self.assertEqual(len(bindings.ROLES), 17)
        self.assertEqual(sorted(set(actions)), sorted(actions))
        self.assertEqual(set(actions), set(bindings.STOCK))

    def test_RB5_the_stock_inputs_and_modes_are_the_catalogs(self):
        catalogs = sorted((REPO / "reference").glob("SC_KEYBINDS_DATABASE_v*.md"))
        self.assertTrue(catalogs)
        for path in catalogs:
            found, actionmap = {}, None
            for row in path.read_text(encoding="utf-8").splitlines():
                if row.startswith("## "):
                    actionmap = row[3:].strip()
                cells = [c.strip() for c in row.split("|")]
                name = re.fullmatch(r"`(\w+)`", cells[1]) if len(cells) == 9 else None
                if name:                                         # action, label, text, kb, joystick, pad, mode
                    found[(actionmap, name[1])] = (cells[5] or None, cells[7] or None)
            self.assertGreater(len(found), 1000)
            self.assertEqual({key: found.get(key) for key in bindings.STOCK}, bindings.STOCK, path.name)

    def test_the_module_stands_alone(self):
        tree = ast.parse((tl.PACKAGE / "bindings.py").read_text(encoding="utf-8"))
        names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        names += ["." * n.level + (n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        self.assertTrue(names)
        for name in names:
            self.assertIn(name.split(".")[0], sys.stdlib_module_names, name)


class Read(Case):
    GOOD = text_of({1: product(AB9)}, [(PING, "js1_button20", "press")])

    def test_RB1_a_profile_as_the_game_writes_it(self):
        self.assertEqual(self.read(self.GOOD), bindings.Profile({1: AB9}, {PING: ("js1_button20", "press")}))
        self.assertEqual(self.read(b"\xef\xbb\xbf" + self.GOOD.encode()), self.read(self.GOOD))

    def test_RB1_no_file_and_no_path(self):
        for path in (self.path, self.path.parent, self.path / "x", str(self.path), None, "a\0b", ""):
            with self.subTest(path=path):
                self.assertIsNone(bindings.read(path))

    def test_RB1_a_file_that_is_no_profile(self):
        entity = '<!DOCTYPE ActionMaps [<!ENTITY a "js1_button20">]>'
        for name, data in {
                "empty": "", "blank": " \n", "text": "not xml", "zeros": bytes(4096), "binary": bytes(range(256)) * 8,
                "half written": self.GOOD[:len(self.GOOD) // 2], "no last tag": self.GOOD[:-1],
                "two roots": self.GOOD + self.GOOD, "another root": "<Attributes/>",
                "a page": "<html><ActionMaps/></html>",
                "a doctype": "<!DOCTYPE ActionMaps>" + self.GOOD, "an entity": entity + self.GOOD,
                "an entity in use": entity + self.GOOD.replace("js1_button20", "&a;"),
                "utf-16": (entity + self.GOOD).encode("utf-16"),
                "utf-16 and it says so": ('<?xml version="1.0" encoding="utf-16"?>' + self.GOOD).encode("utf-16")}.items():
            with self.subTest(name):
                self.assertIsNone(self.read(data))

    def test_RB1_a_file_the_game_is_still_writing(self):
        for n in range(0, len(self.GOOD), 5):
            self.assertIsNone(self.read(self.GOOD[:n]), n)

    def test_RB1_the_size(self):
        self.assertEqual(bindings.MAX_BYTES, 2 * 1024 * 1024)
        room = bindings.MAX_BYTES - len(self.GOOD)
        self.assertIsNotNone(self.read(self.GOOD + " " * room))
        self.assertIsNone(self.read(self.GOOD + " " * (room + 1)))
        self.assertIsNone(self.read(self.GOOD + " " * (3 * 1024 * 1024)))

    def test_RB1_odd_files_that_are_profiles(self):
        good = bindings.Profile({1: AB9}, {PING: ("js1_button20", "press")})
        for name, data in {
                "a declaration": '<?xml version="1.0" encoding="utf-8"?>' + self.GOOD,
                "another encoding named": '<?xml version="1.0" encoding="shift_jis"?>' + self.GOOD,
                "a name in another code page": self.GOOD.encode().replace(b"A stick", b"St\xe9ck"),
                "deep": self.GOOD.replace("<ActionMaps>", "<ActionMaps>" + "<a>" * 200000 + "</a>" * 200000),
                "no names": self.GOOD.replace("</ActionMaps>", "<actionmap><action><rebind/></action></actionmap></ActionMaps>")
        }.items():
            with self.subTest(name):
                self.assertEqual(self.read(data), good)

    def test_the_ids_of_the_instances(self):
        """Product id first, then vendor id, in the braces the text ends with; else no id."""
        guid = product(AB9).split("  ")[1]
        for name, want in {
                product(AB9): AB9, product(OTHER): OTHER, guid: AB9, product(OTHER).lower(): OTHER,
                None: None, "Controller": None, product(AB9).replace("{", "").replace("}", ""): None,
                product(AB9, "0000-0000-0000-504944564945"): None, product(AB9, "D5A0-11CF-BFC7-444553540000"): None,
                guid + " A stick": None, "{1000346-0000-0000-0000-504944564944}": None}.items():
            with self.subTest(name):
                self.assertEqual(self.read(text_of({4: name})).instances, {4: want})

    def test_the_instances_are_the_joysticks_from_1_up(self):
        text = text_of({n: product(OTHER) for n in ("x", "", "0", "-1", "1.0", " 2", "\u0663", "9" * 5000, "12")})
        self.assertEqual(self.read(text).instances, {12: OTHER})
        self.assertEqual(self.read(self.GOOD.replace('"joystick"', '"gamepad"')).instances, {})
        self.assertEqual(self.read(self.GOOD.replace('type="joystick"', "")).instances, {})

    def test_RB4_the_last_joystick_rebind_counts(self):
        action = '<actionmap name="m"><action name="a">%s</action></actionmap>'
        for inputs, want in {
                ("js1_button3", "js2_button4"): "js2_button4", ("js1_button3", "js1_ "): "js1_ ",
                ("js1_ ", "js1_button3"): "js1_button3", ("js1_button3", "kb1_a", "gp1_y", "mo1_wheel_up"): "js1_button3",
                ("kb1_a", "gp1_y"): None, ("",): None, ("JS1_BUTTON3",): None, ("jsl_button3",): None,
                ("kb1_lalt+js1_button3",): None}.items():
            with self.subTest(inputs):
                rebinds = "".join('<rebind input="%s"/>' % i for i in inputs)
                binds = self.read("<ActionMaps>" + action % rebinds + "</ActionMaps>").binds
                self.assertEqual(binds, {("m", "a"): (want, None)} if want else {})
        twice = action % '<rebind input="js1_button3" activationMode="press"/>' + action % '<rebind input="js1_button4"/>'
        self.assertEqual(self.read("<ActionMaps>" + twice + "</ActionMaps>").binds, {("m", "a"): ("js1_button4", None)})


class Derive(Case):
    def test_RB2_the_users_own_profile_gives_the_built_in_numbers(self):
        profile = bindings.read(REPO / "MOZA.xml")
        self.assertEqual(profile.instances, {1: AB6, 2: MTQ})
        buttons, lines = bindings.derive(profile, SLOTS)
        self.assertEqual(buttons, USERS)
        self.assertEqual(tuple(buttons), bindings.ROLES)
        self.assertEqual({x.outcome for x in lines}, {"followed", "not on a stick"})

    def test_RB3_each_outcome_by_a_case_of_its_own(self):
        """In each file only the ping is bound, and every action with a stock joystick input is cleared."""
        cases = {"followed": ("followed", 2, 20), "not_on_a_stick": ("not on a stick", None, None),
                 "not_a_button": ("not a button", 1, None), "another_device": ("another device", 1, 20),
                 "two_of_one_id": ("two devices of one id", 3, 20)}
        self.assertEqual({c[0] for c in cases.values()}, set(bindings.OUTCOMES))
        for name, (outcome, instance, button) in cases.items():
            with self.subTest(name):
                buttons, lines = bindings.derive(bindings.read(FIXTURES / (name + ".xml.txt")), SLOTS)
                self.assertEqual({(x.actionmap, x.action): x.outcome for x in lines},
                                 dict.fromkeys(bindings.STOCK, "not on a stick") | {PING: outcome})
                self.assertEqual(lines[-1], bindings.Line("ping", *PING, "bindings", instance, button, outcome, "hold"))
                self.assertEqual(buttons, bindings.EMPTY | ({"ping": (("ab6", 20),)} if name == "followed" else {}))

    def test_RB4_the_stock_input_stands_on_instance_1_where_the_profile_is_silent(self):
        stock = dict.fromkeys(("guns1", "missile", "laser", "focused"), (("ab6", 1),)) | {"laser_type": (("ab6", 2),)}
        buttons, lines = self.derive({1: product(AB9), 2: product(OTHER)})
        self.assertEqual(buttons, bindings.EMPTY | stock)
        self.assertEqual(lines[LASER], bindings.Line("laser", *LASER, "stock", 1, 1, "followed", "smart_toggle"))
        self.assertEqual(lines[PING], bindings.Line("ping", *PING, "stock", None, None, "not on a stick", "hold"))
        self.assertEqual(self.derive({1: product(OTHER), 2: product(AB9)})[0], bindings.EMPTY)
        # A rebind to a key or the pad leaves it live; a clear, another button or a hat takes its place.
        for text, want in {"kb1_l": (("ab6", 1),), "gp1_y": (("ab6", 1),), "JS1_BUTTON3": (("ab6", 1),), "": (("ab6", 1),),
                           "js1_ ": (), "js1_": (), "js2_ ": (), "js1_button3": (("ab6", 3),), "js1_hat1_up": ()}.items():
            with self.subTest(text):
                self.assertEqual(self.derive({1: product(AB9)}, [(LASER, text)])[0]["laser"], want)

    def test_an_AB9_beside_two_others(self):
        buttons, lines = bindings.derive(bindings.read(FIXTURES / "ab9_and_two_others.xml.txt"), SLOTS)
        self.assertEqual(buttons, bindings.EMPTY | {"guns1": (("ab6", 3),), "guns2": (("ab6", 2),),
                                                    "missile": (("ab6", 3),), "laser": (("ab6", 3),)})
        shown = {x.action: (x.source, x.instance, x.button, x.outcome, x.mode) for x in lines}
        self.assertEqual(shown["v_weapon_preset_fire_guns0"], ("bindings", 6, 3, "followed", "all"))
        self.assertEqual(shown["v_weapon_preset_attack"], ("stock", 1, 1, "another device", "all"))
        self.assertEqual(shown["v_toggle_mining_laser_fire"], ("bindings", 6, 3, "followed", "press"))
        self.assertEqual(shown["v_toggle_mining_laser_type"], ("stock", 1, 2, "another device", "press"))
        self.assertEqual(shown["v_jettison_volatile_cargo"], ("bindings", 2, 14, "another device", "press"))
        self.assertEqual(shown["v_invoke_ping"], ("stock", None, None, "not on a stick", "hold"))
        self.assertEqual([(x.actionmap, x.action) for x in lines],
                         [key for role in bindings.ROLES for key in bindings.ACTIONS[role]])

    def test_RB3_odd_inputs(self):
        for text, want in {
                "js1_button1": (1, 1, "followed"), "js1_button128": (1, 128, "followed"),
                "js1_button0": (1, None, "not a button"), "js1_button129": (1, None, "not a button"),
                "js1_button" + "9" * 5000: (1, None, "not a button"), "js1_button": (1, None, "not a button"),
                "js1_button3+button4": (1, None, "not a button"), "js1_button3 ": (1, None, "not a button"),
                " js1_button3 ": (1, None, "not a button"), "js1_BUTTON3": (1, None, "not a button"),
                "js1_button\u0663": (1, None, "not a button"), "js1_hat1_up": (1, None, "not a button"),
                "js1_x": (1, None, "not a button"), "js" + "9" * 5000 + "_button3": (None, None, "not a button"),
                "js0_button1": (0, 1, "another device"), "js7_button1": (7, 1, "another device"),
                "js1_": (None, None, "not on a stick"), " js1_ ": (None, None, "not on a stick")}.items():
            with self.subTest(text[:24]):
                self.assertEqual(self.ping(text), want)

    def test_RB3_which_reason_comes_first(self):
        """The plan's steps in order: an instance with no known id is another device however many share
        it, and only a second instance of the binding's own id makes it unclear which one is meant."""
        other = product(OTHER)
        for sticks, want in (({1: other, 2: other}, "another device"), ({1: None, 2: None}, "another device"),
                             ({1: product(AB9), 2: other, 3: other}, "followed"),
                             ({1: product(AB9), 2: None}, "followed"),
                             ({1: product(AB9), 5: product(AB9)}, "two devices of one id")):
            with self.subTest(sticks):
                self.assertEqual(self.ping("js1_button3", sticks)[2], want)
        self.assertEqual(self.ping("js1_x", {1: other, 2: other})[2], "not a button")

    def test_an_action_counts_in_its_own_actionmap_only(self):
        buttons, lines = self.derive({1: product(AB9)}, [(("seat_general", PING[1]), "js1_button20")])
        self.assertEqual((buttons["ping"], lines[PING].source), ((), "stock"))

    def test_a_roles_pairs_are_sorted_and_once_each(self):
        modules = [("spaceship_mining", "v_mining_use_consumable%d" % n) for n in (1, 2, 3)]
        sticks = {1: product(AB9), 2: product(MTQ)}
        for inputs, want in ((("js2_button1", "js1_button14", "js1_button2"), (("ab6", 2), ("ab6", 14), ("mtq", 1))),
                             (("js1_button9", "js1_button9", "js1_ "), (("ab6", 9),))):
            with self.subTest(inputs):
                self.assertEqual(self.derive(sticks, list(zip(modules, inputs)))[0]["module"], want)

    def test_the_slots_are_the_callers(self):
        profile = self.read(text_of({1: product(OTHER)}, [(PING, "js1_button20")]))
        self.assertEqual(bindings.derive(profile, {OTHER: "x1"})[0]["ping"], (("x1", 20),))
        self.assertEqual(bindings.derive(profile, {})[0], bindings.EMPTY)

    def test_the_mode_is_the_rebinds_else_the_stock_one(self):
        for mode, want in ((("press",), "press"), ((), "smart_toggle"), (("",), "smart_toggle")):
            with self.subTest(mode):
                line = self.derive({1: product(AB9)}, [(LASER, "js1_button3", *mode)])[1][LASER]
                self.assertEqual(line.mode, want)


if __name__ == "__main__":
    unittest.main()
