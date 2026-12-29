"""The other joysticks of a profile (`bindings.extras`, `bindings.doubled`; plan T1220 section 5.4, R-B6 and
R-D6): which device gets the slot `x1`, which `x2`, and which none. Invented profiles; no device is opened."""
import unittest

from test_bindings import AB6, AB9, FIXTURES, LASER, MTQ, PING, REPO, SLOTS, Case, product, text_of
from scffb import bindings, effects

STICK, THROTTLE, BOX = (0xCAFE, 0x0001), (0xCAFE, 0x0002), (0xCAFE, 0x0003)
MODULE = ("spaceship_mining", "v_mining_use_consumable1")
NO_AB6 = {AB9: "ab6", MTQ: "mtq"}                       # sources.slots_for("AB9"), written out
# Every action of ACTIONS with a stock joystick input, cleared: joystick 1 has no button by stock then.
CLEARS = [(key, "js1_ ") for key, (stock, _mode) in bindings.STOCK.items() if stock]


class Extras(Case):
    def extras(self, sticks, binds=(), slots=SLOTS, **kw):
        return bindings.extras(self.read(text_of(sticks, binds)), slots, **kw)

    def test_RB6_the_plan_s_example_the_two_lowest_get_a_slot_and_a_third_is_another_device(self):
        profile = bindings.read(FIXTURES / "ab9_and_three_others.xml.txt")
        self.assertEqual(profile.instances, {1: STICK, 2: THROTTLE, 3: BOX, 4: None, 5: None, 6: AB9})
        more = bindings.extras(profile, NO_AB6)
        self.assertEqual(more, {STICK: "x1", THROTTLE: "x2"})
        buttons, lines = bindings.derive(profile, {**NO_AB6, **more})
        self.assertEqual(buttons, bindings.EMPTY | {
            "guns1": (("ab6", 3), ("x1", 1)), "guns2": (("ab6", 2),), "missile": (("ab6", 3),),
            "laser": (("x1", 1),), "laser_type": (("x1", 2),), "module": (("x2", 40),), "jettison": (("x2", 41),),
            "focused": (("x1", 1),), "ping": (("x2", 14),)})
        shown = {(x.actionmap, x.action): (x.instance, x.button, x.outcome) for x in lines}
        self.assertEqual(shown[MODULE], (3, 5, "another device"))
        self.assertEqual(shown[PING], (2, 14, "followed"))

    def test_RB6_only_a_joystick_with_a_role_s_button_read_as_derive_reads_it(self):
        sticks = {1: product(STICK), 2: product(THROTTLE), 6: product(AB9)}
        for binds, want in ((CLEARS, {}),                                    # nothing of ours on either
                            ([], {STICK: "x1"}),                             # the stock buttons are joystick 1's
                            (CLEARS + [(PING, "js2_button14")], {THROTTLE: "x1"}),
                            (CLEARS + [(PING, "js2_button128")], {THROTTLE: "x1"}),
                            (CLEARS + [(PING, "js2_button129")], {}),
                            (CLEARS + [(PING, "js2_button0")], {}),
                            (CLEARS + [(PING, "js2_hat1_up")], {}),
                            (CLEARS + [(PING, "js2_button3+button4")], {}),
                            (CLEARS + [(PING, "js2_ ")], {}),
                            (CLEARS + [(("seat_general", "v_horn"), "js2_button3")], {}),    # no role's
                            (CLEARS + [(("seat_general", PING[1]), "js2_button3")], {})):    # another actionmap's
            with self.subTest(binds[-1:]):
                self.assertEqual(self.extras(sticks, binds), want)

    def test_RB6_a_number_in_also_lets_a_joystick_in_without_a_button_and_no_other_condition(self):
        sticks = {1: product(STICK), 2: product(THROTTLE), 3: None, 4: product(BOX), 5: product(BOX), 6: product(AB9),
                  7: product(MTQ)}
        self.assertEqual(self.extras(sticks, CLEARS), {})
        self.assertEqual(self.extras(sticks, CLEARS, also=(2,)), {THROTTLE: "x1"})
        self.assertEqual(self.extras(sticks, CLEARS, also=(3, 4, 5, 6, 7, 9)), {})
        self.assertEqual(self.extras(sticks, CLEARS + [(PING, "js2_button3")], also=(1,)), {STICK: "x1", THROTTLE: "x2"})

    def test_RB6_the_lowest_numbers_first_and_never_a_third(self):
        binds = CLEARS + [(PING, "js12_button3"), (LASER, "js9_button4"), (MODULE, "js2_button5")]
        for order in ((2, 9, 12), (12, 9, 2)):
            ids = dict(zip((2, 9, 12), (BOX, STICK, THROTTLE)))
            with self.subTest(order):
                self.assertEqual(self.extras({n: product(ids[n]) for n in order}, binds), {BOX: "x1", STICK: "x2"})

    def test_RB6_a_base_s_or_the_MTQ_s_id_never_gets_a_slot(self):
        for held in (AB6, AB9, MTQ):
            with self.subTest(held):
                self.assertEqual(self.extras({1: product(held)}, [(PING, "js1_button3")]), {})
        self.assertEqual(self.extras({1: None}, [(PING, "js1_button3")]), {})          # nor one with no id
        self.assertEqual(self.extras({}, [(PING, "js1_button3")]), {})

    def test_RD6_two_of_one_id_get_no_slot_and_say_so(self):
        """Told apart from a joystick the service does not read, though neither is followed."""
        for sticks, twice in (({1: STICK, 2: THROTTLE, 3: THROTTLE, 6: AB9}, {THROTTLE}),
                              ({1: STICK, 2: AB9, 3: THROTTLE, 6: AB9}, set())):       # a base's: derive's own word
            with self.subTest(sticks):
                profile = self.read(text_of({n: product(ids) for n, ids in sticks.items()},
                                            CLEARS + [(PING, "js2_button14"), (LASER, "js1_button4")]))
                more, two = bindings.extras(profile, NO_AB6), bindings.doubled(profile, NO_AB6)
                self.assertEqual((more, set(two)), ({STICK: "x1"}, twice))
                buttons, lines = bindings.derive(profile, {**NO_AB6, **more, **two})
                self.assertEqual({x.role: x.outcome for x in lines}["ping"], "two devices of one id")
                self.assertEqual(buttons, bindings.EMPTY | {"laser": (("x1", 4),)})
        self.assertEqual(bindings.doubled(self.read(text_of({1: None, 2: None, 3: product(STICK)})), SLOTS), {})

    def test_RU2_the_user_s_own_profile_names_no_other_joystick(self):
        profile = bindings.read(REPO / "MOZA.xml")
        for slots in (SLOTS, {AB6: "ab6", MTQ: "mtq"}):
            self.assertEqual((bindings.extras(profile, slots), bindings.doubled(profile, slots)), ({}, {}))
        self.assertEqual(bindings.derive(profile, {**SLOTS, **bindings.extras(profile, SLOTS)})[0], effects.BUILTIN)


if __name__ == "__main__":
    unittest.main()
