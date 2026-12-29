"""A button the player names himself, through the service (plan T1220 stage S5: R-P3 to R-P7): `set
buttons.<role>`, the map in force, the reader's plan, `status`, the notes and the `buttons` command. Invented
profiles, stand-in backends and rigs, a FakeBase, and settings files in temporary folders alone."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import scffb_testlib as tl
import test_buttons as tb
from test_bindings import AB6, AB9, MTQ, PING, product
from test_bindings_extras import BOX, CLEARS, MODULE, STICK, THROTTLE
from test_buttons import GUNS1, GUNS2, OWNER, Hid
from test_service import bit, log_text, status, trace_lines
from test_service_more import SILENT, Case, More, StandIn
from scffb import bindings, effects, service, settings, sources

OFF, LOST = "off by your setting", "setting not followed"
NO_BINDINGS, NO_MTQ = service.NOTES["no bindings"], service.NOTES["no mtq"]
STICKS = {1: product(STICK), 2: product(THROTTLE), 6: product(AB9)}


def named(**roles):
    """A `Settings.buttons` of the texts a file would hold."""
    found = settings.from_obj({"buttons": roles})
    assert not found.unknown, roles
    return found.buttons


class Own(Case):
    fires = tb.InTheService.fires

    def run_set(self, folder, key, value):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = service.cmd_set(SimpleNamespace(key=key, value=value, data=str(folder)))
        return code, said.getvalue().strip()

    def name(self, h, seconds=3.0, **roles):
        """`set buttons.<role>` for each, and the service flown on until it has read them."""
        for role, text in roles.items():
            self.assertEqual(self.run_set(h.tmp, "buttons." + role, text)[0], service.EXIT_OK, role)
        self.fly(h, seconds)

    def saved(self, base=None, chosen=(), path=None):
        b = sources.Bindings(path or self.path, tl.Clock(0.0))
        b.look(base, service.joysticks_named(chosen))
        return b

    def map_of(self, base, **roles):
        """(the map with those roles named and `base` held, why a role has no button) over the profile."""
        chosen = named(**roles)
        saved = self.saved(base, chosen)
        return service.with_own(saved.buttons, chosen, saved)

    def silent(self, h):
        h.svc._write_status()
        return status(h)["buttons"]["silent"]


class Set(Own):
    """R-P3."""

    def setUp(self):
        super().setUp()
        self.folder = Path(tempfile.mkdtemp(dir=self.tmp))
        self.file = self.folder / "settings.json"

    def test_RP3_it_writes_the_one_entry_and_a_master_not_named_stays_so(self):
        self.assertEqual(self.run_set(self.folder, "buttons.guns1", " Base:3 "),
                         (0, 'scffb: buttons.guns1 set to "base:3"'))
        obj = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual((obj["buttons"], obj["master"]), ({"guns1": "base:3"}, None))
        self.run_set(self.folder, "buttons.module", "JS2:15,js2:14")
        self.run_set(self.folder, "buttons.ping", "none")
        self.run_set(self.folder, "buttons.guns1", "mtq:4")
        obj = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual((obj["buttons"], obj["master"]),
                         ({"guns1": "mtq:4", "module": "js2:15,js2:14", "ping": "none"}, None))

    def test_RP3_every_other_key_is_kept_both_ways_and_auto_gives_the_bytes_back(self):
        for key, value in (("master", "35"), ("gunfire.strength", "60"), ("ping.on", "false")):
            self.run_set(self.folder, key, value)
        before = self.file.read_bytes()
        self.run_set(self.folder, "buttons.guns1", "base:3")
        self.run_set(self.folder, "buttons.ping", "js2:14")
        obj = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual({k: v for k, v in obj.items() if k != "buttons"}, json.loads(before))
        self.assertEqual(self.run_set(self.folder, "buttons.guns1", "Auto"),
                         (0, "scffb: buttons.guns1 follows the game's bindings again"))
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8"))["buttons"], {"ping": "js2:14"})
        self.run_set(self.folder, "buttons.ping", "auto")
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(self.run_set(self.folder, "buttons.ping", "auto")[0], 0)      # with nothing to take out
        self.assertEqual(self.file.read_bytes(), before)

    def test_RP3_a_wrong_role_or_value_prints_the_usage_and_writes_nothing(self):
        for key, value in (("buttons.zzz", "base:1"), ("buttons.zzz", "auto"), ("buttons.ping", "base:1,base:2"),
                           ("buttons.guns1", "x1:3"), ("buttons.guns1", ""), ("buttons.guns1", "base:129"),
                           ("buttons.guns1", "3"), ("buttons", "base:1"), ("buttons.guns1.on", "true")):
            code, said = self.run_set(self.folder, key, value)
            self.assertEqual((code, list(self.folder.iterdir())), (service.EXIT_USAGE, []), (key, value))
            self.assertIn("or buttons.<role> base:N | mtq:N | js<K>:N | none | auto", said)
            for role in bindings.ROLES:                # the names a player needs, which nothing else prints
                self.assertIn(role, said)

    def test_a_file_that_does_not_read_is_left_alone(self):
        self.file.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_set(self.folder, "buttons.guns1", "base:3")[0], service.EXIT_FAILED)
        self.assertEqual(self.file.read_text(encoding="utf-8"), "{")


class TheMap(Own):
    """R-P4 and R-P5: `with_own`, and what `sources.Bindings` says of a joystick."""

    def test_RP4_only_the_named_roles_change_on_every_map(self):
        self.write(*OWNER)
        chosen = named(guns1="base:9,mtq:5,base:2", ping="mtq:7", laser="none")
        saved = self.saved("AB9", chosen)
        for buttons in (saved.buttons, effects.BUILTIN, bindings.EMPTY):
            before = dict(buttons)
            got, why = service.with_own(buttons, chosen, saved)
            self.assertEqual(got, {**before, "guns1": (("ab6", 2), ("ab6", 9), ("mtq", 5)), "ping": (("mtq", 7),),
                                   "laser": ()})
            self.assertEqual((why, buttons), ({"laser": OFF}, before))
            state = effects.State()
            self.assertTrue(effects.set_buttons(state, got))
            self.assertEqual(state.buttons, got)
            self.assertEqual(service.with_own(buttons, (), saved), (before, {}))

    def test_RP4_two_names_of_one_button_are_one(self):
        self.write(STICKS, CLEARS)
        got, why = self.map_of("AB9", module="base:3,js6:3")
        self.assertEqual((got["module"], why), ((("ab6", 3),), {}))
        self.assertTrue(effects.set_buttons(effects.State(), got))

    def test_RP5_the_base_s_joystick_number_is_the_base_only_while_it_is_held(self):
        self.write({1: product(AB6), 2: product(MTQ), 6: product(AB9)}, CLEARS)
        for base, number, want in (("AB9", 6, "ab6"), ("AB9", 1, None), ("AB6", 6, None), ("AB6", 1, "ab6"),
                                   (None, 6, "ab6"), (None, 1, "ab6"), ("AB9", 2, "mtq"), ("AB6", 2, "mtq")):
            with self.subTest(base=base, number=number):
                got, why = self.map_of(base, guns1="js%d:3" % number, guns2="base:4")
                self.assertEqual(got["guns1"], ((want, 3),) if want else ())
                self.assertEqual(why, {} if want else {"guns1": LOST})
                self.assertEqual(got["guns2"], (("ab6", 4),))

    def test_RP5_a_setting_brings_a_joystick_in_that_has_no_role_s_button(self):
        self.write(STICKS, CLEARS)
        self.assertEqual(self.saved("AB9").extra_ids, {})
        got, why = self.map_of("AB9", ping="js2:14")
        self.assertEqual((got["ping"], why), ((("x1", 14),), {}))

    def test_RP5_the_two_slots_stay_two_the_lowest_numbers_first(self):
        self.write({1: product(STICK), 2: product(THROTTLE), 3: product(BOX), 6: product(AB9)},
                   CLEARS + [(PING, "js3_button9"), (MODULE, "js2_button5")])
        got, why = self.map_of("AB9", guns1="js1:1", guns2="js3:2,js2:7")
        self.assertEqual((got["guns1"], got["module"], got["guns2"], why),
                         ((("x1", 1),), (("x2", 5),), (("x2", 7),), {}))      # joystick 3 is a third one now
        self.assertEqual(got["ping"], ())
        self.assertEqual(self.map_of("AB9", guns2="js3:2")[0]["guns2"], (("x2", 2),))

    def test_RP5_a_joystick_that_comes_to_nothing_is_dropped(self):
        self.write({1: product(STICK), 2: product(STICK), 3: None, 4: product(AB9), 5: product(AB9)}, CLEARS)
        for number in (1, 2, 3, 4, 5, 9):              # two of one id, no id, two of a base's id, no such one
            got, why = self.map_of("AB9", guns1="js%d:3" % number)
            self.assertEqual((got["guns1"], why), ((), {"guns1": LOST}), number)
        got, why = self.map_of("AB9", guns1="js9:3,mtq:2")
        self.assertEqual((got["guns1"], why), ((("mtq", 2),), {}))         # one of them is enough
        saved = self.saved("AB9", path=self.path.with_name("none"))
        self.assertEqual((saved.id_of(1), saved.slot_of(1)), (None, None))
        self.assertEqual(service.with_own(bindings.EMPTY, named(guns1="js1:3"), saved)[1], {"guns1": LOST})

    def test_the_map_is_made_again_when_the_joysticks_named_change_and_only_then(self):
        self.write(STICKS, CLEARS)
        b = self.saved("AB9")
        with mock.patch.object(bindings, "derive", wraps=bindings.derive) as made:
            for also, ids, again in (((), {}, False), ((2,), {"x1": THROTTLE}, True), ((2,), {"x1": THROTTLE}, False),
                                     ((1, 2), {"x1": STICK, "x2": THROTTLE}, True), ((), {}, True)):
                made.reset_mock()
                b.look("AB9", also)
                self.assertEqual((b.extra_ids, made.called), (ids, again), also)
        self.assertEqual((b.more, b.slot_of(2)), ({}, None))


class Flown(Own):
    """R-P4 to R-P6 in the service: what plays, and what the rig is made with."""

    def test_RP5_a_button_of_the_base_plays_with_no_saved_bindings_at_all(self):
        h = self.make({"ab9": 0}, profile=False)
        self.fly(h, 1.0)
        self.assertEqual((h.svc.buttons_from, self.fires(h, "ab9", 3)), ("none", False))
        self.name(h, guns1="base:3")
        self.assertEqual([n for n in range(1, 8) if self.fires(h, "ab9", n)], [3])
        h.svc._write_status()
        self.assertEqual(status(h)["buttons"], {"from": "none", "followed": ["guns1"], "silent": {}})
        self.assertEqual(status(h)["notes"], [NO_MTQ, NO_BINDINGS])
        self.name(h, guns1="auto")
        self.assertEqual((self.fires(h, "ab9", 3), h.svc.effects_state.buttons), (False, bindings.EMPTY))

    def test_RP4_it_goes_over_the_built_in_buttons_and_over_the_bindings(self):
        self.write_users()
        for profile, source in ((False, "built in"), (True, "bindings")):
            with self.subTest(source):
                h = self.make({"ab6": 0, "mtq": 0}, profile=profile)
                self.fly(h, 1.0)
                self.assertEqual((h.svc.buttons_from, self.fires(h, "ab6", 1)), (source, True))
                self.name(h, guns1="base:9", module="none")
                self.assertEqual((h.svc.buttons_from, h.svc.effects_state.buttons),
                                 (source, {**effects.BUILTIN, "guns1": (("ab6", 9),), "module": ()}))
                self.assertEqual((self.fires(h, "ab6", 1), self.fires(h, "ab6", 9)), (False, True))
                self.assertEqual((self.silent(h), status(h)["notes"]), ({"module": OFF}, []))
                self.assertEqual(status(h)["buttons"]["followed"], [r for r in bindings.ROLES if r != "module"])

    def test_the_mode_of_a_press_stays_the_action_s(self):
        self.write_users()
        h = self.make({"ab6": 0, "mtq": 0})
        self.fly(h, 1.0)
        before = dict(h.svc.effects_state.modes)
        self.name(h, left="base:9", jettison="mtq:7", laser="none")
        self.assertEqual(h.svc.effects_state.modes, before)

    def test_RP6_a_button_named_on_an_ab9_is_watched_and_the_rig_made_again_once(self):
        for text in ("base:9", "js6:9"):
            with self.subTest(text):
                self.write(STICKS, CLEARS + [(GUNS2, "js6_button2")])
                h = self.make({"ab9": 0})
                self.fly(h, 1.0)
                self.assertEqual((len(h.made), h.svc._rig_plan()), (1, ((2,), {})))
                self.name(h, 30.0, guns1=text)
                self.assertEqual((len(h.made), h.backend.closed, h.svc._rig_buttons), (2, 1, (2, 9)))
                self.assertTrue(self.fires(h, "ab9", 9))

    def test_RP6_the_plan_has_what_is_named_on_an_ab9_and_on_no_other_base(self):
        self.write({1: product(AB6), 2: product(MTQ), 6: product(AB9)}, CLEARS)
        chosen = named(guns1="base:9,js6:8,js1:7,mtq:6,js2:5", ping="base:9", guns2="js9:4")
        for base in ("AB9", None):
            saved = self.saved(base, chosen)
            self.assertEqual(service.rig_plan(saved, chosen, service.with_own(saved.buttons, chosen, saved)[0]),
                             ((8, 9), {}))

    def test_RP6_with_an_ab6_the_rig_is_never_closed_for_a_button_of_the_base(self):
        self.write_users()
        h = self.make({"ab6": 0, "mtq": bit(17)})
        self.fly(h, 1.0)
        self.name(h, guns1="base:3", ping="mtq:9", guns2="js1:5")
        for _ in range(100):
            h.svc._look_buttons()
            h.clock.step(1.0)
        self.assertEqual((h.svc._rig_plan()[1], len(h.made), h.backend.closed), ({}, 1, 0))
        self.assertEqual({n for names in h.backend.found for n in names}, {"mtq", "ab6"})
        self.assertEqual(h.svc.effects_state.buttons["guns2"], (("ab6", 5),))

    def test_RP6_another_joystick_named_is_read_whatever_the_map_comes_from(self):
        """The second case: an AB6 the profile does not name keeps the built-in numbers, and joystick 2 is read."""
        for name, sticks, source in (("ab9", STICKS, "bindings"), ("ab6", STICKS, "built in")):
            with self.subTest(source):
                self.write(sticks, CLEARS)
                h = self.make({name: 0, "mtq": 0, "x1": 0})
                self.fly(h, 1.0)
                made = len(h.made)
                self.assertEqual(h.svc._rig_plan()[1], {})
                self.name(h, 12.0, guns1="js2:14")
                self.assertEqual((h.svc.buttons_from, len(h.made), h.svc._rig_more),
                                 (source, made + 1, {"x1": (THROTTLE, (14,))}))
                self.assertTrue(self.fires(h, "x1", 14))
                self.name(h, 12.0, guns1="auto")
                self.assertEqual((h.svc._rig_more, h.svc.rig.more), ({}, {}))

    def test_RP6_a_role_moved_off_a_joystick_leaves_it_out_of_the_plan(self):
        self.write(STICKS, CLEARS + [(PING, "js2_button14"), (GUNS1, "js2_button3")])
        h = self.make({"ab9": 0, "x1": 0})
        self.fly(h, 1.0)
        self.assertEqual(h.svc._rig_plan(), ((), {"x1": (THROTTLE, (3, 14))}))
        self.name(h, 12.0, ping="base:5")
        self.assertEqual(h.svc._rig_plan(), ((5,), {"x1": (THROTTLE, (3,))}))
        self.name(h, 12.0, guns1="none")
        self.assertEqual((h.svc._rig_plan(), h.svc.rig.more), (((5,), {}), {}))


class Words(Own):
    """R-P7: `status`, the notes and the log."""

    def words(self, rig, profile=True, **roles):
        """The status over a stand-in rig, with those roles named from the start."""
        h = self.make({}, profile=profile)
        h.svc._make_rig = lambda: rig
        self.name(h, **roles)
        h.svc._write_status()
        return status(h)

    def test_RP7_a_role_given_none_is_off_by_your_setting_and_no_note_is_about_it(self):
        self.write(STICKS, CLEARS + [(GUNS1, "js6_button3"), (GUNS2, "js6_button2")])
        st = self.words(StandIn(held=frozenset(), left={"ab6": ()}), guns1="none")
        self.assertEqual((st["buttons"]["followed"], st["buttons"]["silent"]["guns1"], st["notes"]), (["guns2"], OFF, []))

    def test_RP7_a_setting_that_comes_to_nothing_is_said_with_the_note(self):
        self.write(STICKS, CLEARS + [(GUNS1, "js6_button3")])
        st = self.words(StandIn(held=frozenset(), left={"ab6": ()}), guns1="js9:3")
        self.assertEqual((st["buttons"]["followed"], st["buttons"]["silent"]["guns1"], st["notes"]), ([], LOST, [SILENT]))
        st = self.words(StandIn(left={"ab6": ()}), profile=False, guns1="js2:3", guns2="base:4")
        self.assertEqual((st["buttons"], st["notes"]), ({"from": "none", "followed": ["guns2"], "silent": {"guns1": LOST}},
                                                        [NO_BINDINGS, SILENT]))

    def test_RP7_a_named_role_leaves_what_the_bindings_said_of_it(self):
        self.write(STICKS, CLEARS + [(PING, "js6_hat1_up")])
        self.assertEqual(self.words(StandIn())["buttons"]["silent"]["ping"], "not a button")
        for text, word in (("base:4", None), ("none", OFF)):
            st = self.words(StandIn(left={"ab6": ()}), ping=text)
            self.assertEqual((st["buttons"]["silent"].get("ping"), "ping" in st["buttons"]["followed"], st["notes"]),
                             (word, word is None, []))

    def test_RP7_a_named_button_the_reader_does_not_read_says_so_with_every_map(self):
        self.write(STICKS, CLEARS)
        for base, profile, source in (("AB9", True, "bindings"), ("AB9", False, "none"), ("AB6", True, "built in")):
            for kw, text, word in (({"held": frozenset(), "left": {"ab6": (9,)}}, "base:9", "no such button"),
                                   ({"held": frozenset(), "left": {"ab6": ()}}, "base:9", None),
                                   ({"held": frozenset(), "left": {"ab6": ()}}, "js2:14", "device not read"),
                                   ({"held": {"x1"}, "left": {"ab6": (), "x1": (14,)}}, "js2:14", "no such button")):
                if text.startswith("js") and not profile:
                    continue                           # nothing says what joystick 2 is
                with self.subTest(source=source, text=text, kw=kw):
                    st = self.words(StandIn(base, **kw), profile, guns1=text)
                    self.assertEqual((st["buttons"]["from"], st["buttons"]["silent"].get("guns1")), (source, word))
                    self.assertEqual("guns1" in st["buttons"]["followed"], word is None)
                    self.assertEqual(SILENT in st["notes"], word is not None)

    def test_RP7_RS3_status_gains_no_key_and_no_number_and_the_log_says_how_many(self):
        self.write(STICKS, CLEARS + [(GUNS1, "js6_button3")])
        h = self.make({"ab9": 0, "x1": 0}, trace=True)
        self.fly(h, 1.0)
        h.svc._write_status()
        before = status(h)
        self.name(h, 12.0, guns1="base:83", ping="js2:84", module="none", tractor="js9:85")
        h.svc._write_status()
        st = status(h)
        self.assertEqual((set(st), set(st["buttons"])), (set(before), {"from", "followed", "silent"}))
        self.assertEqual({k: v for k, v in st["buttons"]["silent"].items() if v != "not on a stick"},
                         {"module": OFF, "tractor": LOST})
        for text in (json.dumps(st["buttons"]), log_text(h.tmp)):
            for word in ("83", "84", "85", "js2", "js9", "CAFE", "cafe", "346E", "346e"):
                self.assertNotIn(word, text)
        log = [x.split("bindings ")[1] for x in log_text(h.tmp).splitlines() if "bindings " in x]
        self.assertEqual(log[-1], "read: 2 followed, 15 silent, 4 by your settings")
        self.assertNotIn("settings", log[0])
        self.assertEqual({k for x in trace_lines(h.tmp) if x.get("rig") for k in x["rig"]},
                         {"ab6_held", "ab6_pressed", "mtq_held", "mtq_pressed", "flaps", "speedbrake", "more"})


class Printed(Own):
    def report(self, backend, profile=True, **roles):
        chosen = named(**roles)
        saved = self.saved(chosen=chosen, path=None if profile else self.path.with_name("none"))
        return service.button_report(saved, backend, chosen)

    def row(self, lines, label):
        """(where, source, outcome) of the one line of a role; and it is one."""
        at = [n for n, x in enumerate(lines) if x.startswith(label + "  ")]
        self.assertEqual(len(at), 1, label)
        self.assertFalse(lines[at[0] + 1:at[0] + 2] and lines[at[0] + 1].startswith("  and"), label)
        where, by, rest = lines[at[0]][22:].partition("your setting")
        return where.strip(), by, rest.strip()

    def test_RP7_one_line_a_named_role_with_your_setting_as_its_source(self):
        self.write({**STICKS, 3: product(BOX)}, CLEARS + [(MODULE, "js2_button5"), (GUNS1, "js6_button1")])
        lines = self.report(More({"ab9": 0, "x1": 0}, lacks={"ab9": (40,), "x1": (15,)}), guns1="base:3",
                            module="js2:15,js2:14", guns2="js9:3", missile="none", ping="js2:15", laser="base:40",
                            tractor="mtq:4,js9:1,base:7")
        for label, want in (("guns, group 1", ("button 3 on the base", "your setting", "followed")),
                            ("mining modules", ("buttons 14, 15 on joystick 2", "your setting", "followed")),
                            ("guns, group 2", ("button 3 on joystick 9", "your setting", LOST)),
                            ("missile launch", ("-", "your setting", OFF)),
                            ("radar ping", ("button 15 on joystick 2", "your setting", "no such button")),
                            ("mining laser", ("button 40 on the base", "your setting", "no such button")),
                            ("tractor beam throw", ("button 4 on the throttle and button 7 on the base", "your setting",
                                                    "followed"))):
            self.assertEqual(self.row(lines, label), want, label)
        self.assertIn("Joystick 2 (CAFE:0002): found, every button read", lines)
        self.assertEqual(sum("your setting" in x for x in lines), 7)

    def test_RP7_another_joystick_that_is_not_there(self):
        self.write(STICKS, CLEARS)
        lines = self.report(More({"ab9": 0}), guns1="js2:3")
        self.assertIn("Joystick 2 (CAFE:0002): not found", lines)
        self.assertEqual(self.row(lines, "guns, group 1"), ("button 3 on joystick 2", "your setting", "device not read"))

    def test_RP7_what_is_not_read_is_said_with_every_map(self):
        lines = self.report(More({"ab9": 0}, lacks={"ab9": (40,)}), profile=False, guns1="base:40")
        self.assertEqual(self.row(lines, "guns, group 1"), ("button 40 on the base", "your setting", "no such button"))
        self.write(STICKS, CLEARS)                     # an AB6 it does not name: the built-in buttons
        lines = self.report(More({"ab6": 0}), guns1="js2:3")
        self.assertIn("Joystick 2 (CAFE:0002): not found", lines)
        self.assertEqual(self.row(lines, "guns, group 1"), ("button 3 on joystick 2", "your setting", "device not read"))

    def test_with_no_bindings_the_lines_say_what_is_followed(self):
        lines = self.report(Hid({"ab9": 0}), profile=False, guns1="base:3", guns2="js2:3")
        self.assertEqual(self.row(lines, "guns, group 1"), ("button 3 on the base", "your setting", "followed"))
        self.assertEqual(self.row(lines, "guns, group 2"), ("button 3 on joystick 2", "your setting", LOST))
        self.assertIn("Without them only the buttons you named are followed on this base. Quit the game once, so that it "
                      "writes them.", lines)
        self.assertIn("Without them no button is followed on this base. Quit the game once, so that it writes them.",
                      self.report(Hid({"ab9": 0}), profile=False))

    def test_with_the_built_in_buttons_the_other_roles_print_as_before(self):
        before = self.report(Hid({"ab6": 0}), profile=False)
        after = self.report(Hid({"ab6": 0}), profile=False, guns1="base:3")
        changed = [(a, b) for a, b in zip(before, after) if a != b]
        self.assertEqual((len(before), len(changed)), (len(after), 1))
        self.assertEqual(self.row(after, "guns, group 1"), ("button 3 on the base", "your setting", "followed"))

    def test_the_command_reads_the_settings_of_its_data_folder_and_the_reader_knows_them(self):
        self.write(STICKS, CLEARS + [(GUNS2, "js6_button2")])
        folder = Path(tempfile.mkdtemp(dir=self.tmp))
        for role, text in (("guns1", "base:9"), ("ping", "js2:14")):
            self.run_set(folder, "buttons." + role, text)
        real, hid, said = sources.Bindings, More({"ab9": 0, "x1": 0}), io.StringIO()
        with mock.patch.object(sources, "Bindings", lambda: real(self.path, tl.Clock(0.0))), \
                mock.patch.object(sources, "default_backend", return_value=hid) as made, contextlib.redirect_stdout(said):
            self.assertEqual(service.cmd_buttons(SimpleNamespace(data=str(folder))), 0)
        made.assert_called_once_with((2, 9), {"x1": (THROTTLE, (14,))})
        self.assertEqual(self.row(said.getvalue().splitlines(), "radar ping"),
                         ("button 14 on joystick 2", "your setting", "followed"))

    def test_the_command_line_takes_the_data_folder(self):
        import argparse
        parser = argparse.ArgumentParser()
        service.register(parser.add_subparsers())
        self.assertEqual(parser.parse_args(["buttons", "--data", "x"]).data, "x")


if __name__ == "__main__":
    unittest.main()
