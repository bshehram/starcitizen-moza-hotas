"""The buttons of the base that is held, from the player's own bindings, through the whole service (plan
T1220 stage S1, part C: R-D1, R-D2, R-S1 to R-S4, R-U2): the AB9 in the rig's read, `sources.Bindings`, the
map the effects get, `status` and the `buttons` command. Invented profiles, stand-in HID backends and a
FakeBase: no device, no base and no real profile is opened, and every folder is a temporary one."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import fixtures as fx
import scffb_testlib as tl
from test_bindings import AB6, AB9, MTQ, OTHER, USERS, product, text_of
from test_service import Backend, Base, Reader, bit, harness, log_text, status, steps, trace_lines
from scffb import base, bindings, effects, limits, service, sources

W, M, MINE, SALV = "spaceship_weapons", "spaceship_missiles", "spaceship_mining", "spaceship_salvage"
GUNS1, GUNS2 = (W, "v_weapon_preset_fire_guns0"), (W, "v_weapon_preset_fire_guns1")
ATTACK = (W, "v_weapon_preset_attack")
LAUNCH, LASER = (M, "v_weapon_toggle_launch_missile"), (MINE, "v_toggle_mining_laser_fire")
PING, JETTISON = ("spaceship_radar", "v_invoke_ping"), (MINE, "v_jettison_volatile_cargo")
GUNS = 12                                          # gunfire's slot (effects.py)
ARMED = dict(operator_mode="COMBAT", warn_qdrv="OFF", power_engines=True, power_weapons=True,
             other={"weapons": {"weapons": [{"ready_to_fire": True}]}})
OWNER = ({1: product(OTHER), 2: product((0xCAFE, 0x0002)), 6: product(AB9)},      # as the first AB9 owner has it
         [(GUNS1, "js6_button3"), (GUNS2, "js6_button2"), (LAUNCH, "js6_button3"), (LASER, "js6_button3")])
NO_ID = ({**OWNER[0], 1: None}, OWNER[1])          # joystick 1 with no id: its stock buttons are another device's


class Changes(Backend):
    """A stand-in that also answers `changes(key)`, from `found` {device name: list}."""
    found_changes = {}

    def changes(self, key):
        found = self.found_changes.get(key[4:])
        return None if found is None else (found, (), 1, 0)


class Rigs(unittest.TestCase):
    def rig(self, masks, axes=None, backend=Changes):
        clock, b = tl.Clock(0.0), backend(masks, axes=axes)
        return sources.Rig(lambda: b, clock=clock), b, clock

    def test_RD1_an_ab9_with_no_ab6_fills_the_base_s_fields(self):
        rig, _b, _c = self.rig({"mtq": bit(17), "ab9": bit(2)}, {("ab9", "X"): 0.25, ("ab9", "Y"): 0.75})
        self.assertIsNone(rig.base)
        first = rig.read()                             # one look for a base a read: the AB6's
        self.assertEqual((first.now.ab6_held, first.ready), (None, True))
        now = rig.read().now
        self.assertEqual((now.ab6_held, now.ab6_pressed, now.stick, rig.base),
                         (frozenset({2}), (), (0.25, 0.75), "AB9"))

    def test_RD2_its_presses_come_as_an_ab6_s_do_and_carry_no_ages(self):
        for name, ages in (("ab9", None), ("ab6", (0.0,))):
            rig, b, clock = self.rig({name: 0})
            b.found_changes = {name: []}
            for _ in range(3):
                rig.read()
                clock.step(limits.TICK_S)
            b.masks[name], b.found_changes = bit(3), {name: [(3, 1, 0, 0)]}
            now = rig.read().now
            self.assertEqual((now.ab6_held, now.ab6_pressed, now.ab6_changes, now.ab6_ages),
                             (frozenset({3}), (3,), ((3, 1),), ages), name)
            self.assertEqual((rig.read_from[name], rig.errors), (sources.CHANGES, 0), name)

    def test_RU2_with_an_ab6_held_an_ab9_is_never_looked_for(self):
        for ab6 in (bit(1), sources._riginput().NOT_YET):       # held, and held with nothing read yet
            rig, b, clock = self.rig({"mtq": bit(17), "ab6": ab6, "ab9": bit(3)})
            for _ in range(500):
                rig.read()
                clock.step(limits.TICK_S)
            self.assertEqual((b.found, rig.base), ([("mtq",), ("ab6",)], "AB6"))

    def test_the_ab6_s_look_every_retry_s_never_costs_the_ab9_a_read(self):
        rig, b, clock = self.rig({"ab9": bit(3)})
        rig.read()
        for _ in range(int(3 * limits.RETRY_S / limits.TICK_S)):
            clock.step(limits.TICK_S)
            self.assertEqual(rig.read().now.ab6_held, frozenset({3}))
        self.assertGreaterEqual(b.found.count(("ab6",)), 3)
        self.assertEqual(b.found.count(("ab9",)), 1)

    def test_an_ab6_that_comes_takes_the_ab9_s_place_and_the_ab9_is_let_go(self):
        rig, b, clock = self.rig({"ab9": bit(3)})
        rig.read(), rig.read()
        b.masks["ab6"] = bit(7)
        clock.step(limits.RETRY_S + 0.1)
        now = rig.read().now
        self.assertEqual((now.ab6_held, now.ab6_pressed, rig.base, b.released),
                         (frozenset({7}), (), "AB6", ["key-ab9"]))
        b.masks["ab6"] = None                          # unplugged: the AB9 is found again, its buttons no press
        rig.read()
        clock.step(limits.RETRY_S + 0.1)
        rig.read()
        now = rig.read().now
        self.assertEqual((now.ab6_held, now.ab6_pressed, rig.base), (frozenset({3}), (), "AB9"))

    def test_an_ab9_unplugged_leaves_no_base(self):
        rig, b, _c = self.rig({"ab9": bit(3)})
        rig.read(), rig.read()
        b.masks["ab9"] = None
        self.assertEqual((rig.read().now.ab6_held, rig.base), (None, None))
        rig.close()
        self.assertIsNone(rig.base)

    def test_RU2_RD2_the_real_reader_is_made_with_riginput_s_own_two_and_the_ab9(self):
        ri = sources._riginput()
        with mock.patch.dict(os.environ), mock.patch.object(ri, "HidBackend") as made:
            del os.environ[sources.TEST_ENV], os.environ[ri.FENCE_ENV]
            for buttons, want in (((), (1,)), ((2, 3), (2, 3))):
                rig = sources.Rig(clock=tl.Clock(0.0), base_buttons=buttons)
                rig.read()
                kw = made.call_args.kwargs
                self.assertEqual(kw["devices"], ri.DEVICES + (("ab9", AB9),))
                self.assertEqual(set(kw["watched"]), {"mtq", "ab6", "ab9"})
                self.assertIs(kw["watched"]["ab6"], ri.WATCHED["ab6"])
                self.assertIs(kw["watched"]["mtq"], ri.WATCHED["mtq"])
                self.assertEqual(kw["watched"]["ab9"], want)
        self.assertEqual({name: ids for name, _w, ids in sources.BASES}["ab6"], dict(ri.DEVICES)["ab6"])
        self.assertEqual(sources.SLOTS, {AB6: "ab6", AB9: "ab6", MTQ: "mtq"})


class Folder(Base):
    """A saved profile in a temporary folder (never named .xml)."""

    def setUp(self):
        super().setUp()
        self.path = Path(tempfile.mkdtemp(dir=self.tmp)) / "actionmaps.xml.txt"
        self.stamp = 1_700_000_000

    def write(self, sticks, binds=()):
        self.path.write_text(text_of(sticks, binds), encoding="utf-8")
        self.stamp += 10                               # a time of its own for each write
        os.utime(self.path, (self.stamp, self.stamp))

    def write_users(self):
        self.path.write_bytes((tl.FFB.parent / "MOZA.xml").read_bytes())


class Saved(Folder):
    def test_RB2_the_user_s_own_profile_is_effects_builtin(self):
        self.write_users()
        b = sources.Bindings(self.path, tl.Clock(0.0))
        for held in (None, "AB6"):
            b.look(held)
            self.assertEqual(b.buttons, effects.BUILTIN)
            self.assertEqual(sources.in_words(b.lines), (list(bindings.ROLES), {}))
            self.assertTrue(b.named)
        self.assertEqual((effects.BUILTIN, tuple(bindings.EMPTY), b.ab9_buttons),
                         (USERS, tuple(effects.BUILTIN), ()))

    def test_RS2_one_stat_every_five_seconds_and_a_read_only_at_a_change(self):
        self.write(*NO_ID)
        clock, stats, reads, changed = tl.Clock(0.0), [], [], []
        real_stat, real_read = os.stat, bindings.read
        b = sources.Bindings(self.path, clock)
        with mock.patch.object(sources.os, "stat", lambda p: stats.append(clock()) or real_stat(p)), \
                mock.patch.object(bindings, "read", lambda *a: reads.append(clock()) or real_read(*a)):
            for i in range(400):                       # 20 s of ticks
                if i == 250:
                    self.write(NO_ID[0], [(GUNS1, "js6_button9")])
                if b.look("AB9"):
                    changed.append(round(clock()))
                clock.step(limits.TICK_S)
        self.assertEqual([round(t) for t in stats], [0, 5, 10, 15])
        self.assertEqual(([round(t) for t in reads], changed), ([0, 15], [0, 15]))
        self.assertEqual(b.buttons["guns1"], (("ab6", 9),))

    def test_RS2_another_size_or_another_time_alone_is_a_change(self):
        clock = tl.Clock(0.0)
        self.write({6: product(AB9)}, [(GUNS1, "js6_button3")])
        b = sources.Bindings(self.path, clock)
        b.look("AB9")
        for button, new_time in ((4, True), (12, False)):      # the same size at another time, then the reverse
            size = self.path.stat().st_size
            self.path.write_text(text_of({6: product(AB9)}, [(GUNS1, "js6_button%d" % button)]), encoding="utf-8")
            self.stamp += 10 if new_time else 0
            os.utime(self.path, (self.stamp, self.stamp))
            self.assertEqual(self.path.stat().st_size == size, new_time)
            clock.step(5.0)
            self.assertTrue(b.look("AB9"))
            self.assertEqual(b.buttons["guns1"], (("ab6", button),))

    def test_RS1_the_same_file_back_or_free_again_is_read_again(self):
        self.write(*OWNER)
        clock = tl.Clock(0.0)
        b = sources.Bindings(self.path, clock)
        with mock.patch.object(bindings, "read", return_value=None):       # held by somebody, say
            b.look("AB9")
        self.assertEqual((b.state, b.buttons), ("unreadable", None))
        clock.step(5.0)
        self.assertEqual((b.look("AB9"), b.state), (True, "read"))
        away = self.path.with_name("away.tmp")
        os.rename(self.path, away)
        clock.step(5.0)
        self.assertEqual((b.look("AB9"), b.state), (False, "no file"))
        os.rename(away, self.path)                     # the very same file, its size and time too
        clock.step(5.0)
        self.assertEqual((b.look("AB9"), b.state), (False, "read"))

    def test_RS1_a_file_gone_or_not_readable_keeps_the_last_good_map_and_is_tried_again(self):
        clock = tl.Clock(0.0)
        b = sources.Bindings(self.path, clock)
        self.assertEqual((b.look("AB9"), b.state, b.buttons, b.lines), (False, "no file", None, ()))
        self.write(*OWNER)
        self.assertFalse(b.look("AB9"))                # not before its time
        clock.step(5.0)
        self.assertEqual((b.look("AB9"), b.state), (True, "read"))
        good, whole = b.buttons, self.path.read_bytes()
        for data, state in ((whole[:200], "unreadable"), (None, "no file"), (b"", "unreadable")):
            self.path.unlink() if data is None else self.path.write_bytes(data)
            clock.step(5.0)
            self.assertEqual((b.look("AB9"), b.state, b.buttons), (False, state, good))
        self.path.write_bytes(whole)
        os.utime(self.path, (self.stamp, self.stamp))  # the very size and time of the last good read
        clock.step(5.0)
        self.assertEqual((b.look("AB9"), b.state, b.buttons), (False, "read", good))
        self.path.unlink()
        self.path.mkdir()                              # a folder: there, and nothing to read
        clock.step(5.0)
        self.assertEqual((b.look("AB9"), b.state, b.buttons), (False, "unreadable", good))

    def test_the_map_is_the_held_base_s_alone(self):
        """The lead's ruling 1: a profile with both bases gives each its own buttons, and both with none held."""
        self.write({1: product(AB6), 2: product(AB9), 3: product(MTQ)},
                   [(GUNS1, "js2_button3"), (PING, "js1_button20"), (JETTISON, "js3_button1")])
        b = sources.Bindings(self.path, tl.Clock(0.0))
        for held, guns, ping in (("AB6", (("ab6", 1),), (("ab6", 20),)), ("AB9", (("ab6", 3),), ()),
                                 (None, (("ab6", 1), ("ab6", 3)), (("ab6", 20),))):
            self.assertTrue(b.look(held))              # at once, whatever the five seconds say
            self.assertEqual((b.buttons["guns1"], b.buttons["ping"], b.buttons["jettison"], b.ab9_buttons),
                             (guns, ping, (("mtq", 1),), (3,)), held)
            self.assertFalse(b.look(held))
        self.assertEqual(sources.slots_for("AB6"), {AB6: "ab6", MTQ: "mtq"})

    def test_named_says_whether_the_profile_names_the_base_that_is_held(self):
        for sticks, want in (({1: product(AB6)}, (True, False, True)), ({1: product(AB9)}, (False, True, True)),
                             ({1: product(MTQ)}, (False, False, True)), ({1: product(OTHER)}, (False,) * 3),
                             ({1: None}, (False,) * 3), ({}, (False,) * 3)):
            self.write(sticks)
            b = sources.Bindings(self.path, tl.Clock(0.0))
            got = []
            for held in ("AB6", "AB9", None):
                b.look(held)
                got.append(b.named)
            self.assertEqual(tuple(got), want, sticks)

    def test_a_role_is_silent_only_when_none_of_its_lines_is_followed(self):
        self.write({1: None, 2: product(AB9), 3: None, 4: product((0xCAFE, 2))},
                   [(GUNS1, "js2_button3"), (LAUNCH, "js2_hat1_up"), (JETTISON, "js2_ "), (PING, "js3_button1")])
        b = sources.Bindings(self.path, tl.Clock(0.0))
        b.look("AB9")
        followed, silent = sources.in_words(b.lines)
        self.assertEqual(followed, ["guns1"])          # its stock line, on joystick 1, is another device's
        self.assertEqual({k: silent[k] for k in ("missile", "jettison", "ping", "laser", "guns2")},
                         {"missile": "not a button", "jettison": "not on a stick", "ping": "another device",
                          "laser": "another device", "guns2": "not on a stick"})
        self.assertEqual(set(followed) | set(silent), set(bindings.ROLES))

    @unittest.skipUnless(sys.platform == "win32", "how Windows shares an open file")
    def test_the_game_can_replace_the_file_while_it_is_being_read(self):
        """The lead's ruling 2: the reader's handle shares writing and deletion, so the old file renamed away or
        removed and a new one renamed in its place goes through while it is open, and so does a write in place.
        With Python's plain open() the first two are refused. (Windows refuses the one call that renames over an
        open file, MoveFileEx's, whatever the handle shares [seen]: what is left there is that the file is open
        only for its read, and closed before it is parsed.)"""
        new, old = self.path.with_name("new.tmp"), self.path.with_name("old.tmp")

        def renamed():
            os.rename(self.path, old)
            os.rename(new, self.path)

        def removed():
            os.remove(self.path)
            os.rename(new, self.path)

        def in_place():
            self.path.write_bytes(new.read_bytes())
        shared = sources._open_shared
        for act, plain in ((renamed, PermissionError), (removed, PermissionError), (in_place, None)):
            with self.subTest(act.__name__):
                self.write(*OWNER)
                new.write_text(text_of({1: product(AB9)}, [(GUNS1, "js1_button8")]), encoding="utf-8")
                clock, during = tl.Clock(0.0), []

                def opener(path):
                    fh = shared(path)
                    self.addCleanup(fh.close)
                    act()
                    during.append(fh)
                    return fh
                b = sources.Bindings(self.path, clock)
                with mock.patch.object(sources, "_open_shared", opener), \
                        mock.patch.object(bindings.ET, "fromstring",
                                          side_effect=lambda text, real=bindings.ET.fromstring: during.append(
                                              during[0].closed) or real(text)):
                    b.look("AB9")
                self.assertEqual((len(during), during[1], b.state), (2, True, "read"))      # closed before the parse
                clock.step(5.0)
                b.look("AB9")                          # and the new file is read at the next look
                self.assertIn(("ab6", 8), b.buttons["guns1"])
                if plain is not None:
                    self.write(*OWNER)
                    new.write_text("x", encoding="utf-8")
                    old.unlink(missing_ok=True)
                    with self.assertRaises(plain), open(self.path, "rb"):
                        act()
                old.unlink(missing_ok=True)

    def test_the_fence_and_the_game_s_folder(self):
        with mock.patch.object(sources, "_live_folder", return_value=Path(self.tmp)) as asked:
            b = sources.Bindings(clock=tl.Clock(0.0))
            self.assertEqual((b.look(), b.state, b.buttons), (False, "no file", None))
            asked.assert_not_called()                  # under the fence nothing is even looked for
            self.assertEqual(sources.profile_path(), Path(self.tmp, "user", "client", "0", "Profiles", "default",
                                                          "actionmaps.xml"))
        with mock.patch.object(sources, "_live_folder", return_value=None):
            self.assertIsNone(sources.profile_path())
        clock = tl.Clock(0.0)
        answers = [OSError("x"), None, self.path]      # the folder is asked for again until it is found
        with mock.patch.object(sources, "fenced", return_value=False), \
                mock.patch.object(sources, "profile_path", side_effect=answers) as asked:
            self.write(*OWNER)
            b = sources.Bindings(clock=clock)
            got = []
            for _ in range(4):
                b.look("AB9")
                got.append(b.state)
                clock.step(5.0)
        self.assertEqual((got, asked.call_count), (["no file", "no file", "read", "read"], 3))


class InTheService(Folder):
    def make(self, masks, profile=True, trace=False, snap=ARMED, make_rig=None):
        tmp = tempfile.mkdtemp(dir=self.tmp)
        clock = tl.Clock(1000.0)
        backend, reader = Backend(masks), Reader(fx.snapshot(**snap))
        fake = base.FakeBase(clock, info=service.DRY_INFO)
        made = []

        def rig():
            made.append(clock())
            return sources.Rig(lambda: backend, clock=clock)
        svc = service.Service(
            tmp, dry=True, trace=trace, clock=clock, wall=lambda: 1.8e9 + clock(), sleep=lambda s: None,
            cpu=lambda: 0.0, game=sources.Game(plist=lambda: [(100, "StarCitizen.exe"), (200, "MOZADeviceService.exe")]),
            make_rig=rig, make_stream=lambda port, running: sources.Stream(port, running, reader=reader),
            make_base=lambda: fake, make_bindings=lambda: sources.Bindings(self.path if profile else
                                                                           self.path.with_name("none"), clock))
        svc.start()
        self.addCleanup(svc.shutdown)
        self.snap = snap
        return SimpleNamespace(svc=svc, clock=clock, backend=backend, reader=reader, fake=fake, tmp=tmp, made=made)

    def fly(self, h, seconds):
        for _ in range(int(round(seconds / limits.TICK_S))):
            h.reader.snap = fx.snapshot(**self.snap)
            steps(h, limits.TICK_S)

    def said(self, h):
        st = status(h)
        return st["base"], st["buttons"]["from"], st["notes"]

    def fires(self, h, name, *buttons):
        """Whether gunfire plays while `buttons` of the base are held."""
        h.backend.masks[name] = bit(*buttons)
        self.fly(h, 0.3)
        playing = GUNS in h.fake.live()
        h.backend.masks[name] = 0
        self.fly(h, 1.0)
        self.assertNotIn(GUNS, h.fake.live())
        return playing

    def test_RD1_the_owner_s_guns_play_from_his_own_buttons_and_no_others(self):
        self.write(*OWNER)
        h = self.make({"ab9": 0})
        self.fly(h, 1.0)
        self.assertEqual([n for n in range(1, 12) if self.fires(h, "ab9", n)], [2, 3])
        st = status(h)
        self.assertEqual((st["base"], st["sources"]["ab6"], st["buttons"]["from"]), ("AB9", True, "bindings"))
        self.assertEqual(st["buttons"]["followed"], ["guns1", "guns2", "missile", "laser"])
        self.assertEqual(st["notes"], [service.NOTES["no mtq"], service.NOTES["silent buttons"]])

    def test_the_other_base_s_buttons_are_never_played_on_the_one_held(self):
        """The lead's ruling 1, in the service: guns on the AB9's button 3, the AB6 with buttons of its own."""
        self.write({1: product(AB6), 2: product(AB9)},
                   [(GUNS1, "js2_button3"), (ATTACK, "js1_ "), (GUNS2, "js1_button6"), (PING, "js1_button20")])
        h = self.make({"ab6": 0, "ab9": 0})
        self.fly(h, 1.0)
        self.assertEqual((self.fires(h, "ab6", 3), self.fires(h, "ab6", 6), h.svc.held_base), (False, True, "AB6"))
        h.backend.masks.pop("ab6")                     # the AB6 unplugged, the AB9 found in its place
        h.backend.buttons = lambda key, real=h.backend.buttons: None if key == "key-ab6" else real(key)
        self.fly(h, limits.RETRY_S + 1.0)
        self.assertEqual((self.fires(h, "ab9", 3), self.fires(h, "ab9", 6), h.svc.held_base), (True, False, "AB9"))

    def test_the_map_is_the_held_base_s_before_the_first_tick_that_reads_it(self):
        """The AB6 found with button 3 held down: not one tick of the AB9's guns."""
        self.write({1: product(AB6), 2: product(AB9)}, [(GUNS1, "js2_button3"), (ATTACK, "js1_ ")])
        h = self.make({"ab6": bit(3)})
        self.fly(h, 3.0)
        self.assertFalse(h.fake.made("periodic") and [c for c in h.fake.calls if c.args and c.args[0] == GUNS])

    def test_RS1_the_three_cases_and_the_ruling_on_a_profile_with_no_known_stick(self):
        stranger = ({1: None}, [(GUNS1, "js1_button9")])
        cases = (("a profile", OWNER, "ab9", "bindings"), ("no profile", None, "ab9", "none"),
                 ("no profile", None, "ab6", "built in"), ("no profile", None, None, "built in"),
                 ("no known stick", stranger, "ab9", "bindings"), ("no known stick", stranger, "ab6", "built in"),
                 ("no known stick", stranger, None, "built in"),
                 ("the other base's", OWNER, "ab6", "built in"))
        for words, profile, name, source in cases:
            with self.subTest(words, held=name):
                if profile is not None:
                    self.write(*profile)
                h = self.make({name: 0} if name else {}, profile=profile is not None)
                self.fly(h, 3.0)                       # status.json is written every 2 s
                got = h.svc.effects_state.buttons
                self.assertEqual(status(h)["buttons"]["from"], source)
                if source == "built in":
                    self.assertEqual(got, effects.BUILTIN)
                    self.assertEqual(status(h)["buttons"], {"from": "built in", "followed": list(bindings.ROLES),
                                                            "silent": {}})
                elif source == "none" or profile is stranger:
                    self.assertEqual((got, status(h)["buttons"]["followed"]), (bindings.EMPTY, []))
                    self.assertFalse(self.fires(h, name, *range(1, 12)))
                notes = [n for n in status(h)["notes"] if n != service.NOTES["no mtq"]]
                self.assertEqual(notes, {"none": [service.NOTES["no bindings"]], "built in": [],
                                         "bindings": [service.NOTES["silent buttons"]]}[source])

    def test_a_note_only_for_what_is_bound_somewhere_else(self):
        """Every silent role unbound or cleared: nothing to say."""
        stock = [(key, "js1_ ") for key, (text, _mode) in bindings.STOCK.items() if text]
        self.write({1: product(AB9)}, stock + [(GUNS1, "js1_button3")])
        h = self.make({"ab9": 0, "mtq": bit(17)})
        self.fly(h, 3.0)
        self.assertEqual((status(h)["buttons"]["followed"], status(h)["notes"]), (["guns1"], []))

    def test_a_profile_loaded_in_mid_session_is_followed_and_one_lost_changes_nothing(self):
        self.write(*NO_ID)
        h = self.make({"ab9": 0})
        self.fly(h, 1.0)
        self.write(NO_ID[0], [(GUNS1, "js6_button9")])
        self.fly(h, sources.BINDINGS_EVERY_S)
        self.assertEqual((self.fires(h, "ab9", 9), self.fires(h, "ab9", 3)), (True, False))
        self.path.unlink()
        self.fly(h, 2 * sources.BINDINGS_EVERY_S)
        self.assertEqual((self.fires(h, "ab9", 9), self.said(h)[1]), (True, "bindings"))
        log = [x.split("bindings ")[1] for x in log_text(h.tmp).splitlines() if "bindings " in x]
        self.assertEqual(log, ["read: 4 followed, 13 silent", "read: 1 followed, 16 silent"])

    def test_RD2_a_change_of_an_ab9_s_bound_buttons_makes_the_rig_again_within_a_tick(self):
        for name, held in (("ab9", AB9), ("ab6", AB6)):
            with self.subTest(name):
                self.write({1: product(held)}, [(GUNS1, "js1_button3")])
                h = self.make({name: 0, "mtq": 0})
                self.fly(h, 1.0)
                self.write({1: product(held)}, [(GUNS1, "js1_button3"), (GUNS2, "js1_button5")])
                self.fly(h, 10.0)
                self.write({1: product(held)}, [(GUNS1, "js1_button3"), (GUNS2, "js1_button5"),
                                                (LAUNCH, "js1_button3")])          # the same buttons: 1, 2, 3, 5
                self.fly(h, 10.0)
                self.assertEqual((len(h.made), h.backend.closed), (2, 1) if name == "ab9" else (1, 0))
                self.assertTrue(self.fires(h, name, 5))
                self.assertEqual(h.svc._rig_buttons, h.svc.bindings.ab9_buttons if name == "ab9" else ())

    def test_an_ab9_s_binding_that_moves_leaves_the_rig_of_the_ab6_held_alone(self):
        both = {1: product(AB6), 3: product(AB9)}
        self.write(both, [(GUNS1, "js1_button3"), (GUNS2, "js3_button5")])
        h = self.make({"ab6": 0, "mtq": 0})
        self.fly(h, 1.0)
        first = h.svc.bindings.ab9_buttons
        self.write(both, [(GUNS1, "js1_button3"), (GUNS2, "js3_button6")])
        self.fly(h, 10.0)
        self.assertNotEqual(h.svc.bindings.ab9_buttons, first)
        self.assertEqual((len(h.made), h.backend.closed), (1, 0))

    def test_a_read_that_raises_is_a_file_that_cannot_be_read(self):
        self.write({1: product(AB6)}, [(GUNS1, "js1_button3")])
        h = self.make({"ab6": 0, "mtq": 0})
        self.fly(h, 1.0)
        kept = h.svc.bindings.buttons
        self.write({1: product(AB6)}, [(GUNS1, "js1_button3"), (GUNS2, "js1_button5")])
        with mock.patch.object(bindings, "read", side_effect=MemoryError):
            self.fly(h, 10.0)
        self.assertEqual((h.svc.bindings.state, h.svc.bindings.buttons), (sources.UNREADABLE, kept))
        self.fly(h, 10.0)                        # read again as soon as it can be
        self.assertEqual(h.svc.bindings.state, sources.READ)
        self.assertNotEqual(h.svc.bindings.buttons, kept)

    def test_RD2_the_rig_of_the_service_watches_the_owner_s_buttons(self):
        self.write(*OWNER)
        svc = service.Service(tempfile.mkdtemp(dir=self.tmp), dry=True, clock=tl.Clock(0.0),
                              make_bindings=lambda: sources.Bindings(self.path, tl.Clock(0.0)),
                              make_stream=lambda port, running: None)
        svc.start()
        with mock.patch.object(sources, "Rig") as made:
            svc._ensure_sources(0.0)
        self.assertEqual(made.call_args.kwargs["base_buttons"], (2, 3))

    def test_an_ab6_and_no_ab9_ever_has_todays_map_with_the_user_s_profile_and_with_none(self):
        self.write_users()
        for profile, source in ((True, "bindings"), (False, "built in")):
            h = self.make({"ab6": 0, "mtq": bit(17)}, profile=profile)
            self.fly(h, 3.0)
            self.assertEqual(self.said(h), ("AB6", source, []))
            self.assertEqual((h.svc.effects_state.buttons, status(h)["buttons"]["followed"]),
                             (effects.BUILTIN, list(bindings.ROLES)))
            self.assertEqual(len([x for x in log_text(h.tmp).splitlines() if "bindings" in x]), 1)
            self.assertEqual(h.made, [1000.0])

    def test_RS3_words_and_role_names_only_in_every_file(self):
        """`base` and `buttons` hold words of the code's own lists, and no file the service writes holds an id,
        a path, a device's name or a button number that it did not hold before."""
        self.write({1: "Secret Stick  {%04X%04X-0000-0000-0000-504944564944}" % (OTHER[1], OTHER[0]),
                    97: product(AB9)}, [(GUNS1, "js97_button83"), (PING, "js1_button84"), (LASER, "js97_hat1_up")])
        h = self.make({"ab9": 0}, trace=True)
        self.fly(h, 2.0)
        self.assertTrue(self.fires(h, "ab9", 83))
        self.fly(h, 3.0)
        st = status(h)
        self.assertIn(st["base"], [word for _n, word, _i in sources.BASES])
        self.assertEqual(set(st["buttons"]), {"from", "followed", "silent"})
        self.assertIn(st["buttons"]["from"], ("bindings", "built in", "none"))
        self.assertEqual(st["buttons"]["followed"], ["guns1"])
        self.assertLessEqual(set(st["buttons"]["silent"]), set(bindings.ROLES))
        self.assertLessEqual(set(st["buttons"]["silent"].values()),
                             set(bindings.OUTCOMES) | {service.NOT_READ, service.NO_BUTTON})
        self.assertFalse([c for c in json.dumps([st["base"], st["buttons"]]) if c.isdigit() and c not in "1269"])
        files = {p.name: p.read_text(encoding="utf-8") for p in Path(h.tmp).rglob("*") if p.is_file()}
        self.assertGreaterEqual(len(files), 3)
        for name, text in files.items():
            for word in ("346E", "346e", "CAFE", "cafe", "Secret", "5049", "actionmaps", str(self.path.parent),
                         json.dumps(str(self.path.parent))[1:-1], "js97", "button8", "84"):
                if word == "84" and name.startswith(("trace", "effects")):
                    continue                           # times and readings
                self.assertNotIn(word, text, name)
        held = [x["rig"] for x in trace_lines(h.tmp) if x.get("rig")]
        self.assertIn([83], [r["ab6_held"] for r in held])       # the trace's held buttons, as it always had them
        self.assertEqual({k for r in held for k in r}, {"ab6_held", "ab6_pressed", "mtq_held", "mtq_pressed", "flaps",
                                                        "speedbrake"})

    def test_idle_the_file_is_looked_at_and_no_base_is_named(self):
        self.write(*NO_ID)
        h = self.make({"ab9": 0})
        h.svc.game._plist = lambda: []
        for _ in range(12):
            h.svc.step()
            h.clock.step(service.IDLE_WAKE_S)
        self.assertEqual((h.svc.state, self.said(h)), ("idle", (None, "bindings", [])))
        self.write(NO_ID[0], [(GUNS1, "js6_button9")])
        for _ in range(6):
            h.svc.step()
            h.clock.step(service.IDLE_WAKE_S)
        self.assertEqual(h.svc.effects_state.buttons["guns1"], (("ab6", 9),))

    def test_under_the_fence_the_service_reads_no_file(self):
        with mock.patch.object(sources, "_live_folder", side_effect=AssertionError("looked for")), \
                mock.patch.object(bindings, "read", side_effect=AssertionError("read")):
            h = harness(tempfile.mkdtemp(dir=self.tmp), masks={"mtq": bit(17), "ab6": 0})
            steps(h, 12.0)
        self.assertEqual((h.svc.bindings.state, h.svc.buttons_from), ("no file", "built in"))


class Hid(Backend):
    """What the `buttons` command asks of a HID backend besides: its refusals and what it records."""

    def __init__(self, masks, refused=None, record=("all buttons", 8, None)):
        super().__init__(masks)
        self.refused, self.refusals, self.record = refused or {}, {}, record

    def find(self, names):
        for word in self.refused.get(names[0], ()):
            self.refusals[word] = self.refusals.get(word, 0) + 1
        return super().find(names)

    def recorded(self, key):
        return self.record


class Printed(Folder):
    def report(self, backend, profile=True):
        saved = sources.Bindings(self.path if profile else self.path.with_name("none"), tl.Clock(0.0))
        saved.look()
        return service.button_report(saved, backend)

    def test_RS4_the_owner_s(self):
        self.write(OWNER[0], OWNER[1] + [(PING, "js6_hat1_up"), (JETTISON, "js1_button14")])
        lines = self.report(Hid({"ab9": 0, "x1": 0}))
        self.assertEqual(lines[:4], [
            "Base: MOZA AB9 (346E:1000), found, every button read",
            "Joystick 1 (CAFE:0001): found, every button read", "Saved bindings: found, read",
            "Joysticks in your bindings: 1: CAFE:0001   2: CAFE:0002   6: 346E:1000 (the base)"])
        at = lines[4].index("your binding")            # the table's third column
        rows = [(x[:22].strip(), x[22:at].strip(), x[at:at + 13].strip(), x[at + 13:].strip()) for x in lines[4:]]
        self.assertEqual(rows, [
            ("guns, group 1", "button 1 on joystick 1 and button 3 on joystick 6", "your binding", "followed"),
            ("guns, group 2", "button 2 on joystick 6", "your binding", "followed"),
            ("missile launch", "button 3 on joystick 6", "your binding", "followed"),
            ("missile mode", "-", "-", "not on a stick"),
            ("mining laser", "button 3 on joystick 6", "your binding", "followed"),
            ("mining laser type", "button 2 on joystick 1", "stock", "followed"),
            ("mining modules", "-", "-", "not on a stick"),
            ("jettison cargo", "button 14 on joystick 1", "your binding", "followed"),
            ("salvage beam, focused", "button 1 on joystick 1", "stock", "followed"),
            ("salvage beam, left", "-", "-", "not on a stick"), ("salvage beam, right", "-", "-", "not on a stick"),
            ("salvage, disintegrate", "-", "-", "not on a stick"), ("salvage, fracture", "-", "-", "not on a stick"),
            ("salvage field type", "-", "-", "not on a stick"), ("salvage modifier", "-", "-", "not on a stick"),
            ("tractor beam throw", "-", "-", "not on a stick"),
            ("radar ping", "on joystick 6", "your binding", "not a button")])
        self.assertEqual([r[0] for r in rows], [service.ROLE_WORDS[r] for r in bindings.ROLES])

    def test_RS4_the_user_s_seventeen(self):
        self.write_users()
        lines = self.report(Hid({"ab6": 0, "ab9": 0}))
        self.assertEqual(lines[0], "Base: MOZA AB6 (346E:1002), found, every button read")
        rows = [[p.strip() for p in line.split("  ") if p.strip()] for line in lines[3:]]
        self.assertEqual((len(rows), {r[3] for r in rows}), (17, {"followed"}))
        for role, row in zip(bindings.ROLES, rows):
            buttons = ", ".join(str(b) for _s, b in USERS[role])
            self.assertEqual(row[:2], [service.ROLE_WORDS[role], "button%s %s on joystick %d" % (
                "s" if "," in buttons else "", buttons, 1 if USERS[role][0][0] == "ab6" else 2)])

    def test_what_it_says_when_something_is_missing(self):
        lines = self.report(Hid({}), profile=False)
        self.assertEqual(lines[:2], ["Base: none found (looked for: MOZA AB6, 346E:1002, MOZA AB9, 346E:1000)",
                                     "Saved bindings: not found"])
        refused = Hid({}, {"ab9": ("the watched buttons are not in one report", "not a joystick collection")})
        lines = self.report(refused, profile=False)
        self.assertEqual(lines[0], "Base: MOZA AB9 (346E:1000), seen and not read: not a joystick collection; "
                                   "the watched buttons are not in one report")
        lines = self.report(Hid({"ab9": 0}, record=("no buttons", 2, "the buttons 1 to 128 are not all in report "
                                                    "id 1")), profile=False)
        self.assertEqual(lines[0], "Base: MOZA AB9 (346E:1000), found, the buttons bound on it read (the buttons 1 to "
                                   "128 are not all in report id 1)")
        self.assertIn("Quit the game once", lines[2])
        self.assertEqual({line.split()[-3:][0] for line in lines[3:]}, {"no"})
        self.path.write_text("<half", encoding="utf-8")
        lines = self.report(Hid({"ab6": 0}))
        self.assertEqual((lines[1], len(lines)), ("Saved bindings: found, not readable", 2 + 17))
        self.assertRegex(lines[2], r"^guns, group 1 +button 1 on the base +built in +followed$")
        self.assertRegex(lines[9], r"^jettison cargo +button 1 on the throttle +built in +followed$")
        self.write({1: None, 2: product(OTHER)}, [(GUNS1, "js1_button9")])
        for held, stand in (("ab6", True), ("ab9", False)):
            lines = self.report(Hid({held: 0}))
            self.assertEqual(lines[2], "Joysticks in your bindings: 1: no id   2: CAFE:0001")
            self.assertEqual((lines[3].startswith("This base is not among them"), "built-in" in lines[3]), (True, stand))
            self.assertRegex(lines[4], "built in +followed$" if stand else "your binding +another device$")
        hid = Hid({"ab6": 0})
        hid.find_raises = RuntimeError
        self.assertEqual(self.report(hid)[0], "Base: Windows' game controllers could not be read")

    def test_never_a_path_a_serial_or_a_device_s_name(self):
        self.write({1: "Secret Stick  {1000346E-0000-0000-0000-504944564944}", 2: "Another Secret"},
                   [(GUNS1, "js1_button3")])
        text = "\n".join(self.report(Hid({"ab9": 0})))
        for word in ("Secret", "5049", "key-", "actionmaps", str(self.path.parent)):
            self.assertNotIn(word, text)

    def test_the_command_under_the_fence_closes_what_it_opened_and_loads_no_sdk(self):
        code = ("import sys; sys.argv=['scffb.py','buttons']; import runpy\n"
                "try: runpy.run_path(%r, run_name='__main__')\n"
                "except SystemExit as e: print('exit', e.code)\n"
                "print(sorted(m for m in sys.modules if m.startswith('scffb.') and m.split('.')[1] in "
                "('moza', 'sdkfile', 'bench', 'probe')))" % str(tl.FFB / "scffb.py"))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        lines = out.stdout.splitlines()
        self.assertEqual((lines[0], lines[1], lines[-2:]), (
            "Base: Windows' game controllers could not be read", "Saved bindings: not found", ["exit 0", "[]"]), out.stderr)
        hid, said = Hid({"ab9": 0}), io.StringIO()
        self.write(*OWNER)
        real = sources.Bindings
        with mock.patch.object(sources, "Bindings", lambda: real(self.path, tl.Clock(0.0))), \
                mock.patch.object(sources, "default_backend", return_value=hid) as made, contextlib.redirect_stdout(said):
            self.assertEqual(service.cmd_buttons(SimpleNamespace(data=self.tmp)), 0)
        made.assert_called_once_with((2, 3), {"x1": (OTHER, (1, 2))})  # the reader is made as the service makes it
        self.assertEqual((hid.closed, hid.recording), (1, 1))
        self.assertIn("346E:1000 (the base)", said.getvalue())


if __name__ == "__main__":
    unittest.main()
