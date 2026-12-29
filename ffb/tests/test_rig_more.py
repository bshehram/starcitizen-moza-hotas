"""The other joysticks in the rig's read (plan T1220 stage S2: R-D4 to R-D6, R-D10, R-U2): what
`sources.Bindings` plans for them, how the reader is made with them, and what `sources.Rig` reads of them.
Invented profiles and stand-in HID backends: no device is opened."""
import os
import unittest
from unittest import mock

import scffb_testlib as tl
from test_bindings import AB6, AB9, FIXTURES, MTQ, PING, product
from test_bindings_extras import BOX, CLEARS, MODULE, STICK, THROTTLE
from test_buttons import GUNS1, Changes, Folder
from test_service import Backend, bit
from scffb import limits, sources

NOT_READABLE = (None,) * 4
PLAN = {"x1": (STICK, (3,)), "x2": (THROTTLE, (14, 40))}


class Leaves(Backend):
    """A stand-in that opened some devices without some of their buttons: `lacks` {device name: buttons}."""
    lacks = {}

    def unwatched(self, key):
        self.asked = getattr(self, "asked", []) + [key]
        found = self.lacks.get(key[4:], ())
        if found is None:
            raise RuntimeError("stand-in")
        return found


class TheRead(unittest.TestCase):
    def rig(self, masks, more=PLAN, backend=Backend):
        clock, b = tl.Clock(0.0), backend(masks)
        return sources.Rig(lambda: b, clock=clock, more=more), b, clock

    def test_RD4_every_press_of_a_bound_button_inside_one_read_in_its_order(self):
        """From a tuple of masks, as the reader gives for a device without the 128-button run."""
        rig, b, clock = self.rig({"ab6": 0, "mtq": bit(17), "x1": 0})
        for _ in range(3):
            first = rig.read().now
            clock.step(limits.TICK_S)
        self.assertEqual(first.more, {"x1": (frozenset(), (), (), None), "x2": NOT_READABLE})
        b.masks["x1"] = (bit(14), 0, bit(3))
        now = rig.read().now
        self.assertEqual(now.more["x1"], (frozenset({3}), (14, 3), ((14, 1), (14, 0), (3, 1)), None))
        self.assertEqual((now.ab6_pressed, now.mtq_pressed, rig.read_from["x1"]), ((), (), sources.MASKS))

    def test_from_the_reader_s_changes_too_and_with_no_ages(self):
        rig, b, clock = self.rig({"ab6": 0, "x1": 0}, backend=Changes)
        b.found_changes = {"x1": [], "ab6": []}
        rig.read()
        clock.step(limits.TICK_S)
        b.masks["x1"], b.found_changes = bit(7), {"x1": [(7, 1, 2, 0), (7, 0, 1, 0), (7, 1, 0, 0)]}
        self.assertEqual(rig.read().now.more["x1"], (frozenset({7}), (7, 7), ((7, 1), (7, 0), (7, 1)), None))
        self.assertEqual((rig.read_from["x1"], rig.errors), (sources.CHANGES, 0))

    def test_the_first_read_of_a_device_counts_no_press(self):
        rig, _b, clock = self.rig({"x1": bit(3), "x2": bit(14)})
        rig.read()
        clock.step(limits.TICK_S)
        self.assertEqual(rig.read().now.more, {"x1": (frozenset({3}), (), (), None), "x2": (frozenset({14}), (), (), None)})

    def test_RD10_one_look_for_them_a_read_and_again_after_retry_s(self):
        rig, b, clock = self.rig({"ab6": 0, "mtq": 0})
        slots = []
        for _ in range(4):
            before = len(b.found)
            rig.read()
            clock.step(limits.TICK_S)
            slots.append([names[0] for names in b.found[before:] if names[0] in sources.EXTRA])
        self.assertEqual(slots, [["x1"], ["x2"], [], []])
        for _ in range(int(3 * limits.RETRY_S / limits.TICK_S)):
            before = len(b.found)
            rig.read()
            clock.step(limits.TICK_S)
            self.assertLessEqual(len(b.found) - before, 1)
        self.assertEqual((b.found.count(("x1",)), b.found.count(("x2",))), (4, 4))
        rig, b, clock = self.rig({"ab6": 0, "x1": 0, "x2": 0})         # there: each found by its own read's look
        for want in ({"x1"}, {"x1", "x2"}):
            rig.read()
            clock.step(limits.TICK_S)
            self.assertEqual(rig.held, want)

    def test_RU2_with_none_in_the_plan_the_backend_never_hears_of_one(self):
        for more in (None, {}):
            rig, b, clock = self.rig({"ab6": 0, "mtq": 0, "x1": 0, "x2": 0}, more=more)
            for _ in range(500):
                self.assertIsNone(rig.read().now.more)
                clock.step(limits.TICK_S)
            self.assertEqual((b.found, rig.held, rig.left), ([("mtq",), ("ab6",)], frozenset(), {"ab6": ()}))

    def test_a_device_lost_and_found_again(self):
        rig, b, clock = self.rig({"ab6": 0, "x1": 0})
        rig.read(), rig.read()
        self.assertEqual(rig.held, {"x1"})
        b.masks["x1"] = None
        self.assertEqual((rig.read().now.more["x1"], rig.held, b.released), (NOT_READABLE, frozenset(), ["key-x1"]))
        b.masks["x1"] = bit(3)
        rig.read()
        self.assertEqual(rig.held, frozenset())                        # not looked for before RETRY_S
        clock.step(limits.RETRY_S + 0.1)
        rig.read()                                                     # (the look may be the other slot's)
        self.assertEqual((rig.read().now.more["x1"][:2], rig.held), ((frozenset({3}), ()), {"x1"}))
        rig.close()
        self.assertEqual((rig.held, rig.left), (frozenset(), {}))

    def test_RD8_the_buttons_left_out_are_asked_once_at_the_find(self):
        rig, b, clock = self.rig({"ab9": 0, "mtq": 0, "x1": 0, "x2": 0}, backend=Leaves)
        b.lacks = {"ab9": (90,), "x1": (3,), "x2": None}               # x2's raises: none known
        self.assertEqual(rig.left, {})
        for _ in range(20):
            rig.read()
            clock.step(limits.TICK_S)
        self.assertEqual((rig.left, rig.held), ({"ab6": (90,), "x1": (3,), "x2": ()}, {"x1", "x2"}))
        self.assertEqual(sorted(k for k in b.asked if k != "key-mtq"), ["key-ab9", "key-x1", "key-x2"])
        b.masks["x1"] = b.masks["ab9"] = None
        rig.read()
        self.assertEqual((rig.left, rig.held), ({"x2": ()}, {"x2"}))
        b.masks["x1"], b.lacks = 0, {"x1": None}                       # back, and not known this time
        clock.step(limits.RETRY_S + 0.1)
        rig.read()
        self.assertEqual(rig.left, {"x1": (), "x2": ()})
        rig, b, clock = self.rig({"ab6": 0, "x1": 0})                  # a backend that has no such word
        rig.read()
        self.assertEqual((rig.left, rig.errors), ({"ab6": (), "x1": ()}, 0))

    def test_RD7_RU2_the_real_reader_is_loose_with_the_others_alone(self):
        ri = sources._riginput()
        with mock.patch.dict(os.environ), mock.patch.object(ri, "HidBackend") as made:
            del os.environ[sources.TEST_ENV], os.environ[ri.FENCE_ENV]
            sources.Rig(clock=tl.Clock(0.0), base_buttons=(2, 3), more=PLAN).read()
            kw = made.call_args.kwargs
            self.assertEqual(kw["devices"], ri.DEVICES + (("ab9", AB9), ("x1", STICK), ("x2", THROTTLE)))
            self.assertEqual(kw["watched"], {**ri.WATCHED, "ab9": (2, 3), "x1": (3,), "x2": (14, 40)})
            self.assertEqual(set(kw["loose"]), {"ab9", "x1", "x2"})
            for more in (None, {}):                                    # today's two tables
                sources.default_backend((), more)
                kw = made.call_args.kwargs
                self.assertEqual((kw["devices"], kw["watched"], tuple(kw["loose"])),
                                 (ri.DEVICES + (("ab9", AB9),), {**ri.WATCHED, "ab9": (1,)}, ("ab9",)))


class ThePlan(Folder):
    def look(self, base):
        b = sources.Bindings(self.path, tl.Clock(0.0))
        b.look(base)
        return b

    def test_RD5_two_of_three_others_with_their_bound_buttons_whatever_base_is_held(self):
        self.path = FIXTURES / "ab9_and_three_others.xml.txt"
        for base in ("AB9", None):
            b = self.look(base)
            self.assertEqual(b.more, {"x1": (STICK, (1, 2)), "x2": (THROTTLE, (14, 40, 41))})
            self.assertEqual((b.extra_ids, b.ab9_buttons), ({"x1": STICK, "x2": THROTTLE}, (2, 3)))
            self.assertEqual((b.buttons["ping"], b.buttons["module"]), ((("x2", 14),), (("x2", 40),)))

    def test_a_base_that_is_not_held_is_never_another_joystick(self):
        """A profile with both bases, each with buttons on it: the one not held is left out, as before."""
        self.write({1: product(AB6), 2: product(AB9), 3: product(MTQ), 4: product(BOX)},
                   [(GUNS1, "js2_button3"), (PING, "js1_button20"), (MODULE, "js4_button5")])
        for base in ("AB6", "AB9", None):
            b = self.look(base)
            self.assertEqual((b.extra_ids, b.more), ({"x1": BOX}, {"x1": (BOX, (5,))}), base)

    def test_RD6_two_sticks_of_one_id_are_never_opened_and_say_so(self):
        self.write({1: product(STICK), 2: product(THROTTLE), 3: product(THROTTLE), 6: product(AB6)},
                   CLEARS + [(PING, "js2_button14"), (GUNS1, "js6_button3")])
        b = self.look("AB6")
        self.assertEqual((b.extra_ids, b.more, b.buttons["ping"]), ({}, {}, ()))
        self.assertEqual(sources.in_words(b.lines)[1]["ping"], "two devices of one id")

    def test_RU2_the_user_s_profile_plans_none(self):
        self.write_users()
        for base in ("AB6", None):
            b = self.look(base)
            self.assertEqual((b.extra_ids, b.more), ({}, {}))
        b = sources.Bindings(self.path.with_name("none"), tl.Clock(0.0))
        b.look("AB6")
        self.assertEqual((b.extra_ids, b.more), ({}, {}))


if __name__ == "__main__":
    unittest.main()
