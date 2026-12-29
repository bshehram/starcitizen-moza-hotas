"""The other joysticks through the whole service (plan T1220 stage S2: R-D8, R-D9, R-U2, and the rig made
again for a changed plan): their effects, `status`, the notes, the trace and the `buttons` command.
Invented profiles, stand-in backends and rigs, a FakeBase: no device and no real profile is opened."""
import json
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import fixtures as fx
import scffb_testlib as tl
import test_buttons as tb
from test_bindings import AB6, AB9, FIXTURES, MTQ, PING, product
from test_bindings_extras import CLEARS, STICK, THROTTLE
from test_buttons import GUNS, GUNS1, GUNS2, Hid
from test_service import bit, log_text, status, trace_lines
from scffb import bindings, effects, limits, service, sources

SILENT = service.NOTES["silent buttons"]


class StandIn:
    """A rig with a base held and what it holds and lacks of the others, nothing read."""

    def __init__(self, base="AB9", **kw):
        self.base, self.closed = base, 0
        self.__dict__.update(kw)

    def read(self):
        return sources.RigState(frozenset(), None, True, fx.rig())

    def foreground(self):
        return 100

    def close(self):
        self.closed += 1


class Case(tb.Folder):
    fly = tb.InTheService.fly

    def make(self, masks, **kw):
        """test_buttons's service, its rigs made with the service's plan as the default one is."""
        h = tb.InTheService.make(self, masks, **kw)

        def rig():
            h.made.append(h.clock())
            return sources.Rig(lambda: h.backend, clock=h.clock, more=h.svc._rig_more)
        h.svc._make_rig = rig
        return h

    def take(self, name):
        shutil.copy(FIXTURES / name, self.path)

    def flown(self, rig, seconds=1.0):
        """The service after a second over a stand-in rig, and its status."""
        h = self.make({})
        h.svc._make_rig = lambda: rig
        self.fly(h, seconds)
        h.svc._write_status()
        return h, status(h)


class InTheService(Case):
    def test_a_button_on_a_throttle_plays_and_the_log_says_when_it_is_there(self):
        self.write({1: product(STICK), 2: product(THROTTLE), 6: product(AB9)},
                   CLEARS + [(GUNS1, "js2_button5"), (GUNS2, "js6_button2")])
        h = self.make({"ab9": 0, "mtq": 0, "x1": 0})
        self.fly(h, 1.0)
        self.assertEqual((status(h)["buttons"]["followed"], status(h)["notes"]), (["guns1", "guns2"], []))
        h.backend.masks["x1"] = bit(5)
        self.fly(h, 0.3)
        self.assertIn(GUNS, h.fake.live())
        h.backend.masks["x1"] = None                     # unplugged
        self.fly(h, 1.0)
        self.assertNotIn(GUNS, h.fake.live())
        h.svc._write_status()
        self.assertEqual((status(h)["buttons"]["silent"]["guns1"], status(h)["notes"]), ("device not read", [SILENT]))
        log = [x.split("bindings ")[1] for x in log_text(h.tmp).splitlines() if "bindings " in x]
        self.assertEqual(log[-2:], ["read: 2 followed, 15 silent", "read: 1 followed, 16 silent"])
        self.assertEqual((len(h.made), h.backend.closed), (1, 0))     # the plan was known before the first rig

    def test_RD8_a_role_with_no_button_read_is_silent_and_says_why(self):
        self.take("ping_on_a_throttle.xml.txt")
        for kw, word in (({"held": frozenset(), "left": {"ab6": ()}}, "device not read"),
                         ({"held": {"x1"}, "left": {"ab6": (), "x1": (14,)}}, "no such button"),
                         ({"held": {"x1"}, "left": {"ab6": (), "x1": ()}}, None),
                         ({"held": {"x1"}, "left": {"ab6": (14,), "x1": (15,)}}, None), ({}, None)):
            with self.subTest(kw):
                _h, st = self.flown(StandIn(**kw))
                self.assertEqual((st["buttons"]["silent"].get("ping"), "ping" in st["buttons"]["followed"]),
                                 (word, word is None))
                self.assertEqual(st["notes"], [SILENT] if word else [])
                self.assertEqual(sorted(st["buttons"]["followed"] + list(st["buttons"]["silent"])),
                                 sorted(bindings.ROLES))
                self.assertEqual(st["buttons"]["followed"][0], "guns1")

    def test_RD8_the_base_s_own_button_that_it_does_not_have(self):
        self.take("ping_on_a_throttle.xml.txt")
        _h, st = self.flown(StandIn(held={"x1"}, left={"ab6": (3,), "x1": ()}))
        self.assertEqual((st["buttons"]["followed"], st["buttons"]["silent"]["guns1"]), (["ping"], "no such button"))

    def test_RD8_one_button_read_is_followed_and_a_device_away_is_told_first(self):
        words = service.unread
        buttons = dict(bindings.EMPTY, guns1=(("ab6", 3), ("x1", 1)), ping=(("x1", 14),), module=(("x1", 7), ("x2", 8)))
        for held, left, want in ((frozenset(), {"ab6": ()}, {"ping": "device not read", "module": "device not read"}),
                                 (frozenset(), {"ab6": (3,)}, {"guns1": "device not read", "ping": "device not read",
                                                               "module": "device not read"}),
                                 ({"x1"}, {"ab6": (), "x1": (1, 7)}, {"module": "device not read"}),
                                 ({"x1", "x2"}, {"x1": (7, 14), "x2": (8,)}, {"ping": "no such button",
                                                                             "module": "no such button"}),
                                 (None, None, {})):
            self.assertEqual(words(buttons, held, left), want, (held, left))

    def test_with_no_base_held_and_with_no_rig_the_bindings_own_words_stand(self):
        self.take("ping_on_a_throttle.xml.txt")
        h, st = self.flown(StandIn(base=None, held=frozenset(), left={}))
        self.assertIn("ping", st["buttons"]["followed"])
        h.svc.held_base, h.svc.rig = "AB9", None
        self.assertIn("ping", h.svc._button_words()[0])

    def test_RD9_the_trace_has_the_slot_s_buttons_and_gives_them_back(self):
        more = {"x1": (frozenset({3, 1}), (3, 1), ((3, 1), (1, 1)), None), "x2": (None,) * 4}
        rig = fx.rig({1}, (1,))._replace(more=more)
        obj = json.loads(json.dumps(service.trace_rig(rig)))
        self.assertEqual(obj["more"], {"x1": {"held": [1, 3], "pressed": [3, 1]}, "x2": {"held": None, "pressed": None}})
        back = service.rig_from_trace({"rig": obj})
        self.assertEqual(back.more, {"x1": (frozenset({1, 3}), (3, 1), None, None), "x2": (None,) * 4})
        plain = service.trace_rig(fx.rig({1}, (1,)))
        self.assertEqual(list(plain), ["ab6_held", "ab6_pressed", "mtq_held", "mtq_pressed", "flaps", "speedbrake"])
        self.assertIsNone(service.rig_from_trace({"rig": plain}).more)
        for odd in ("x", [], {"x1": 3}, {"x9": {"held": [1]}}, {"x1": {"held": "a"}}):
            got = service.rig_from_trace({"rig": dict(plain, more=odd)}).more
            self.assertIn(got, (None, {}, {"x1": (None,) * 4}), odd)

    def test_RD9_a_press_between_two_snapshots_is_in_the_trace(self):
        self.take("ping_on_a_throttle.xml.txt")
        h = self.make({"ab9": 0, "x1": 0}, trace=True)
        self.fly(h, 1.0)
        for mask in ((bit(14), 0), 0, (bit(14), bit(14, 2)), 0):       # ticks with no new snapshot
            h.backend.masks["x1"] = mask
            h.svc.step()
            h.clock.step(limits.TICK_S)
        self.fly(h, 0.2)
        h.svc.shutdown()
        rows = [x["rig"]["more"]["x1"]["pressed"] for x in trace_lines(h.tmp) if x.get("rig")]
        self.assertEqual([r for r in rows if r], [[14, 14, 2]])

    def test_RS3_no_id_of_a_joystick_in_any_file(self):
        self.take("ping_on_a_throttle.xml.txt")
        h = self.make({"ab9": 0, "x1": 0}, trace=True)
        self.fly(h, 2.0)
        for path in sorted(p for p in tb.Path(h.tmp).rglob("*") if p.is_file()):
            text = path.read_text(encoding="utf-8")
            for word in ("CAFE", "cafe", "51966", "Example", "5049"):
                self.assertNotIn(word, text, path.name)


class TheRigAgain(Case):
    """The rig is made for the plan (`Service._rig_plan`), and made again when the plan changes."""

    def test_RU2_with_the_user_s_profile_and_an_AB6_the_rig_is_never_closed(self):
        self.write_users()
        h = self.make({"ab6": 0, "mtq": bit(17)})
        self.fly(h, 1.0)
        for _ in range(100):
            h.svc._look_buttons()
            h.clock.step(1.0)
        self.assertEqual((h.svc._rig_plan()[1], len(h.made), h.backend.closed), ({}, 1, 0))
        self.assertEqual({n for names in h.backend.found for n in names}, {"mtq", "ab6"})

    def test_a_binding_moved_to_another_joystick_makes_the_rig_again_on_any_base(self):
        for name, base in (("ab6", AB6), ("ab9", AB9)):
            with self.subTest(name):
                sticks = {1: product(base), 2: product(THROTTLE)}
                self.write(sticks, [(GUNS1, "js1_button3")])
                h = self.make({name: 0, "mtq": 0, "x1": 0})
                self.fly(h, 1.0)
                self.assertEqual((len(h.made), h.svc._rig_plan()[1]), (1, {}))
                self.write(sticks, [(GUNS1, "js1_button3"), (PING, "js2_button14")])
                self.fly(h, 10.0)
                self.assertEqual((len(h.made), h.backend.closed), (2, 1))
                self.assertEqual(h.svc._rig_plan()[1], {"x1": (THROTTLE, (14,))})
                self.write(sticks, [(GUNS1, "js1_button3"), (GUNS2, "js2_button14")])      # the same button
                self.fly(h, 10.0)
                self.assertEqual((len(h.made), h.backend.closed), (2, 1))

    def test_with_the_built_in_buttons_no_other_joystick_is_in_the_plan(self):
        """An AB6 the profile does not name keeps today's numbers, and nothing more is opened."""
        self.write({1: product(STICK), 3: product(AB9)}, [(PING, "js1_button14")])
        h = self.make({"ab6": 0, "mtq": 0, "x1": 0})
        self.fly(h, 30.0)
        self.assertEqual((h.svc.buttons_from, h.svc._rig_plan()[1]), ("built in", {}))
        self.assertLessEqual(h.backend.closed, 1)
        self.assertEqual(h.svc.rig.more, {})

    def test_a_plan_that_changes_at_every_look_closes_a_rig_once_in_retry_s(self):
        self.take("ping_on_a_throttle.xml.txt")
        h = self.make({})
        rigs, plans = [], iter(range(10 ** 6))

        def rig():
            rigs.append(StandIn(held=frozenset(), left={}))
            return rigs[-1]
        h.svc._make_rig = rig
        with mock.patch.object(h.svc, "_rig_plan", lambda: ((), {"x1": (THROTTLE, (next(plans) + 1,))})):
            self.fly(h, limits.RETRY_S - 1.0)
            self.assertEqual(([r.closed for r in rigs]), [1, 0])
            self.fly(h, limits.RETRY_S)
            self.assertEqual(([r.closed for r in rigs]), [1, 1, 0])

    def test_the_default_rig_is_made_with_both_halves_of_the_plan(self):
        self.take("ab9_and_three_others.xml.txt")
        clock = tl.Clock(0.0)
        svc = service.Service(tempfile.mkdtemp(dir=self.tmp), dry=True, clock=clock,
                              make_bindings=lambda: sources.Bindings(self.path, clock),
                              make_stream=lambda port, running: None)
        svc.start()
        with mock.patch.object(sources, "Rig") as made:
            svc._ensure_sources(0.0)
        self.assertEqual((made.call_args.kwargs["base_buttons"], made.call_args.kwargs["more"]),
                         ((2, 3), {"x1": (STICK, (1, 2)), "x2": (THROTTLE, (14, 40, 41))}))


class More(Hid):
    """What the `buttons` command asks: each device's own refusals, record and buttons left out."""

    def __init__(self, masks, refused=None, records=None, lacks=None):
        super().__init__(masks, refused)
        self.records, self.lacks = records or {}, lacks or {}

    def recorded(self, key):
        return self.records.get(key[4:], self.record)

    def unwatched(self, key):
        return self.lacks.get(key[4:], ())


class Printed(Case):
    def report(self, backend):
        saved = sources.Bindings(self.path, tl.Clock(0.0))
        saved.look()
        return service.button_report(saved, backend)

    def rows(self, lines):
        """The table's rows, its four columns cut where the last two begin in every row alike."""
        at = lines[0].index("your binding")
        return {(x[:22].strip(), x[22:at].strip(), x[at:at + 13].strip(), x[at + 13:].strip()) for x in lines}

    def test_a_line_for_each_other_joystick_and_its_buttons_left_out(self):
        self.take("ab9_and_three_others.xml.txt")
        few = {"x2": ("no buttons", 3, "the buttons 1 to 128 are not all in report id 1")}
        lines = self.report(More({"ab9": 0, "x1": 0, "x2": 0}, records=few, lacks={"x2": (40, 41)}))
        self.assertEqual(lines[:6], [
            "Base: MOZA AB9 (346E:1000), found, every button read",
            "Joystick 1 (CAFE:0001): found, every button read",
            "Joystick 2 (CAFE:0002): found, the buttons bound on it read",
            "  not on this device: buttons 40, 41",
            "Saved bindings: found, read",
            "Joysticks in your bindings: 1: CAFE:0001   2: CAFE:0002   3: CAFE:0003   4: no id   5: no id   "
            "6: 346E:1000 (the base)"])
        self.assertLessEqual({
            ("guns, group 1", "button 1 on joystick 1 and button 3 on joystick 6", "your binding", "followed"),
            ("mining laser", "button 1 on joystick 1", "stock", "followed"),
            ("mining modules", "button 40 on joystick 2", "your binding", "no such button"),
            ("and", "button 5 on joystick 3", "your binding", "another device"),
            ("jettison cargo", "button 41 on joystick 2", "your binding", "no such button"),
            ("radar ping", "button 14 on joystick 2", "your binding", "followed")}, self.rows(lines[6:]))

    def test_one_that_is_not_there_and_one_the_reader_refuses(self):
        self.take("ab9_and_three_others.xml.txt")
        lines = self.report(More({"ab9": 0}, {"x2": ("not a joystick collection",)}, lacks={"ab9": (3,)}))
        self.assertEqual(lines[:4], ["Base: MOZA AB9 (346E:1000), found, every button read",
                                     "  not on this device: button 3",
                                     "Joystick 1 (CAFE:0001): not found",
                                     "Joystick 2 (CAFE:0002): seen and not read: not a joystick collection"])
        rows = self.rows(lines[6:])
        self.assertLessEqual({("radar ping", "button 14 on joystick 2", "your binding", "device not read"),
                              ("missile launch", "button 3 on joystick 6", "your binding", "no such button"),
                              ("guns, group 2", "button 2 on joystick 6", "your binding", "followed")}, rows)

    def test_nothing_of_the_others_with_the_user_s_profile_or_the_built_in_buttons(self):
        self.write_users()
        hid = More({"ab6": 0, "x1": 0})
        lines = self.report(hid)
        self.assertTrue(lines[1].startswith("Saved bindings"))
        self.write({1: product(STICK), 3: product(AB9)}, [(PING, "js1_button14")])
        other = More({"ab6": 0, "x1": 0})
        self.assertFalse([line for line in self.report(other) if line.startswith("Joystick 1")])
        self.assertEqual((hid.found, other.found), ([("ab6",)], [("ab6",)]))

    def test_the_command_makes_the_reader_with_the_plan(self):
        self.take("ab9_and_three_others.xml.txt")
        real, hid = sources.Bindings, More({"ab9": 0})
        with mock.patch.object(sources, "Bindings", lambda: real(self.path, tl.Clock(0.0))), \
                mock.patch.object(sources, "default_backend", return_value=hid) as made, mock.patch("builtins.print"):
            self.assertEqual(service.cmd_buttons(SimpleNamespace(data=self.tmp)), 0)
        made.assert_called_once_with((2, 3), {"x1": (STICK, (1, 2)), "x2": (THROTTLE, (14, 40, 41))})
        self.assertEqual(hid.closed, 1)


if __name__ == "__main__":
    unittest.main()
