"""Plan T1220, stage S3, part B: with no master strength set, an AB9 plays at 50, however the program was
installed (R-M1 to R-M7). The whole service with a stand-in rig and a FakeBase, and `settings`' own
functions, in temporary folders: no device, no base, no registry and no real settings file is touched."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from test_service import GAME_TABLE, Reader, log_text, status
from scffb import base, flight, limits, service, settings, sources

AB9_IDS = (0x346E, 0x1000)
START_LINE = "master 50: the AB9's start (none is set)"
# A file as `set` wrote it before this stage, whole: every byte of one that names a master stays so.
OLD_FILE = json.dumps({"schema": 1, "enabled": True, "master": 100, "stream_port": None,
                       "effects": {n: {"on": n != "tractor", "strength": 100} for n in settings.NAMES}},
                      indent=1) + "\n"


class Rig:
    """A stand-in rig: `base` as `sources.Rig.base` gives it, and nothing held."""
    def __init__(self, word):
        self.base, self.read_from, self.errors = word, {}, 0

    def read(self):
        return sources.RigState(None, None, True)

    def foreground(self):
        return None

    def close(self):
        pass


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="scffb-start-")
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.path = self.dir / "settings.json"
        self.stamp = 1_700_000_000

    def write(self, obj):
        self.path.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
        self.stamp += 10
        os.utime(self.path, (self.stamp, self.stamp))


class InTheService(Folder):
    def make(self, word=None, seen=False, dry=True, table=GAME_TABLE):
        """A started service: `h.rig.base` is the base the reader holds, `h.seen` what Windows answers."""
        clock = tl.Clock(1000.0)
        reader, rig = Reader(fx.snapshot(boost_engaged=True)), Rig(word)
        h = SimpleNamespace(clock=clock, rig=rig, seen=seen, asked=[], ticks=[], tmp=str(self.dir))

        def look():
            h.asked.append(clock())
            return h.seen
        h.svc = service.Service(
            self.dir, dry=dry, clock=clock, wall=lambda: 1.8e9 + clock(), sleep=lambda s: None, cpu=lambda: 0.0,
            game=sources.Game(plist=lambda: list(table)), make_rig=lambda: h.rig,
            make_stream=lambda port, running: sources.Stream(port, running, reader=reader),
            make_base=lambda: base.FakeBase(clock, info=service.DRY_INFO),
            make_bindings=lambda: sources.Bindings(self.dir / "none", clock), usb_seen=look)
        real = h.svc.governor.tick

        def tick(inputs, age, flags=None, cfg=None):
            h.ticks.append(cfg)
            return real(inputs, age, flags, cfg)
        h.svc.governor.tick = tick
        h.svc.start()
        self.addCleanup(h.svc.shutdown)
        return h

    def fly(self, h, seconds):
        """The masters of the ticks of that time, each once, in their order."""
        first = len(h.ticks)
        for _ in range(int(round(seconds / limits.TICK_S))):
            h.svc.step()
            h.clock.step(limits.TICK_S)
        out = []
        for cfg in h.ticks[first:]:
            if not out or out[-1] != cfg.master:
                out.append(cfg.master)
        return out

    def masters(self, h, seconds=3.0):
        got = self.fly(h, seconds)
        self.assertEqual(status(h)["master"], got[-1])
        return got

    def test_R_M1_an_ab9_and_no_file_every_tick_and_the_status_at_50(self):
        h = self.make("AB9")
        h.svc.step()
        self.assertEqual([c.master for c in h.ticks], [50.0])         # the first tick already
        self.assertEqual(self.masters(h), [50.0])
        self.assertEqual((h.ticks[0].enabled, status(h)["settings"]), (True, "default"))
        self.assertEqual(log_text(h.tmp).count(START_LINE), 1)

    def test_R_M1_a_file_that_names_none_the_same(self):
        for given in ({}, {"master": None}, {"master": "100"}, {"master": True}, {"effects": {"boost": {"on": False}}}):
            self.write(given)
            h = self.make("AB9")
            self.assertEqual(self.masters(h), [50.0], given)
            self.assertEqual(status(h)["settings"], "ok")

    def test_R_M2_an_ab6_or_no_base_and_no_ab9_ever_listed_at_100(self):
        for word in ("AB6", None):
            for given in (None, {}, {"master": None}):
                if given is not None:
                    self.write(given)
                h = self.make(word)
                self.assertEqual(self.masters(h), [100.0], (word, given))
                self.assertNotIn("master ", log_text(h.tmp))
                self.path.unlink(missing_ok=True)

    def test_an_ab6_held_on_a_pc_that_ever_had_an_ab9_starts_at_50_too(self):
        h = self.make("AB6", seen=True)
        self.assertEqual(self.masters(h), [50.0])

    def test_R_M3_a_named_master_is_obeyed_on_every_base(self):
        for word in ("AB9", "AB6", None):
            for master in (100, 70, 0, 12.5):
                self.write({"master": master})
                h = self.make(word, seen=True)
                self.assertEqual(self.masters(h), [float(master)], (word, master))
                self.assertNotIn("the AB9's start", log_text(h.tmp).rpartition(" start version")[2])

    def test_R_M3_an_invalid_file_is_off_as_today(self):
        self.write("{broken")
        h = self.make("AB9")
        self.masters(h)
        self.assertEqual((h.ticks[0].enabled, h.ticks[-1].enabled, status(h)["settings"]), (False, False, "invalid"))
        self.path.unlink()                                       # and one that breaks in mid flight stays at 50
        h = self.make("AB9")
        self.fly(h, 3.0)
        self.write("{broken")
        self.assertEqual(self.masters(h), [50.0])
        self.assertIs(h.ticks[-1].enabled, False)
        self.assertNotIn("start ends", log_text(h.tmp))

    def test_R_M4_no_base_held_an_ab9_ever_listed_gives_50_from_the_first_tick(self):
        h = self.make(None, seen=True)
        self.assertEqual(self.masters(h), [50.0])

    def test_R_M4_a_base_once_held_stays_the_base_until_another_is(self):
        h = self.make("AB9")
        self.assertEqual(self.masters(h), [50.0])
        h.rig.base = None                                        # the reader lost it: the SDK plays on
        self.assertEqual(self.masters(h), [50.0])
        h.rig.base = "AB6"
        self.assertEqual(self.masters(h), [100.0])
        h.rig.base = None                                        # an AB6 lost is still the base
        self.assertEqual(self.masters(h), [100.0])

    def test_an_ab9_that_windows_lists_starts_at_50_beside_an_ab6_too(self):
        for base in ("AB6", None):                               # held, or last held (T1236, finding 1)
            with self.subTest(base):
                h = self.make("AB6")
                self.assertEqual(self.masters(h), [100.0])
                h.seen, h.rig.base = True, base
                self.assertEqual(self.fly(h, service.SETTINGS_S + 0.2)[-1], 50.0)

    def test_R_M4_an_ab9_plugged_in_for_the_first_time_is_seen_at_the_next_look(self):
        h = self.make(None)
        self.assertEqual(self.masters(h), [100.0])
        h.seen = True
        self.assertEqual(self.fly(h, service.SETTINGS_S + 0.2)[-1], 50.0)
        h.seen = False                                           # a look that fails later moves nothing
        self.assertEqual(self.masters(h, 5.0), [50.0])

    def test_R_M7_windows_is_asked_at_the_start_and_once_in_settings_s_at_most(self):
        h = self.make("AB6")
        self.assertEqual(h.asked, [1000.0])
        self.fly(h, 20.0)
        self.assertGreaterEqual(min(b - a for a, b in zip(h.asked[1:], h.asked[2:])), service.SETTINGS_S - 1e-6)
        self.assertLessEqual(len(h.asked), 12)

    def test_the_file_is_followed_in_mid_flight_and_the_log_says_each_change_once(self):
        h = self.make("AB9")
        self.assertEqual(self.masters(h), [50.0])
        self.write({"master": 70})
        self.assertEqual(self.masters(h)[-1], 70.0)
        self.write({"master": None})
        self.assertEqual(self.masters(h)[-1], 50.0)
        self.path.unlink()
        self.assertEqual(self.masters(h), [50.0])
        said = [line.split(" ", 1)[1] for line in log_text(h.tmp).splitlines() if " master " in line]
        self.assertEqual(said, [START_LINE, "master 70: the AB9's start ends", START_LINE], log_text(h.tmp))

    def test_the_service_s_settings_are_the_ones_in_force_after_every_look_at_the_file(self):
        h = self.make("AB9")
        self.fly(h, 1.0)
        for given, want in (({"master": 70}, 70.0), ({"master": None, "enabled": False}, 50.0), ({"master": 100}, 100.0),
                            ({}, 50.0)):
            self.write(given)
            h.svc._look_settings()                               # the look alone, no tick after it
            self.assertEqual((h.svc.settings.master, h.svc.settings.enabled), (want, given.get("enabled", True)))

    def test_R_M1_idle_the_status_says_it_too(self):
        h = self.make(None, seen=True, table=())
        self.fly(h, 5.0)
        self.assertEqual((h.ticks, status(h)["state"], status(h)["master"]), ([], "idle", 50))

    def test_R_M5_the_service_writes_no_settings_file(self):
        h = self.make("AB9")
        self.fly(h, 5.0)
        h.svc.shutdown()
        self.assertFalse(self.path.exists())
        self.assertEqual([p.name for p in self.dir.rglob("*settings*")], [])

    def test_R_M7_the_default_look_is_the_ab9_s_id_and_silent_under_the_fence(self):
        with mock.patch.object(sources, "usb_seen", return_value=True) as look:
            svc = service.Service(self.dir, dry=True, make_bindings=lambda: sources.Bindings(self.dir / "none"))
            svc.start()
            self.addCleanup(svc.shutdown)
        self.assertEqual((look.call_args_list, svc.settings.master), ([mock.call(AB9_IDS)], 50.0))


class TheRegistry(unittest.TestCase):
    """R-M7: `sources.usb_seen`, with a stand-in `winreg`; the real one is never opened by a test."""

    def stand_in(self, there=(), raises=None):
        opened = []

        class Key:
            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                opened.append("closed")

        def open_key(root, name, reserved=0, access=0):
            opened.append((root, name, access))
            if raises is not None:
                raise raises
            if name not in there:
                raise FileNotFoundError(name)
            return Key()
        reg = SimpleNamespace(HKEY_LOCAL_MACHINE="HKLM", KEY_READ=0x20019, KEY_WOW64_64KEY=0x100, OpenKeyEx=open_key)
        return reg, opened

    def ask(self, reg, fenced=False, ids=AB9_IDS):
        env = dict(os.environ)
        if not fenced:
            env.pop(sources.TEST_ENV)
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.dict(sys.modules, winreg=reg):
            return sources.usb_seen(ids)

    KEY = "SYSTEM\\CurrentControlSet\\Enum\\USB\\VID_346E&PID_1000"

    def test_one_key_opened_read_only_and_closed(self):
        reg, opened = self.stand_in({self.KEY})
        self.assertIs(self.ask(reg), True)
        self.assertEqual(opened, [("HKLM", self.KEY, 0x20119), "closed"])
        self.assertIs(self.ask(reg, ids=(0x346E, 0x1002)), False)
        self.assertEqual(opened[2:], [("HKLM", self.KEY[:-4] + "1002", 0x20119)])

    def test_any_failure_or_another_system_is_not_seen(self):
        for raises in (FileNotFoundError(), PermissionError(), OSError(), ValueError()):
            self.assertIs(self.ask(self.stand_in(raises=raises)[0]), False, raises)
        self.assertIs(self.ask(None), False)                      # sys.modules None: the import fails

    def test_R_M7_under_the_fence_no_registry_call(self):
        reg, opened = self.stand_in({self.KEY})
        self.assertIs(self.ask(reg, fenced=True), False)
        self.assertEqual(opened, [])

    def test_the_start_is_named_for_a_base_there_is(self):
        self.assertEqual(settings.BASE_START, {"AB9": 50.0})
        self.assertEqual(sources.BASE_IDS, {"AB6": (0x346E, 0x1002), "AB9": AB9_IDS})


class TheSettings(Folder):
    def test_names_master(self):
        for value, named in ((100, True), (0, True), (12.5, True), (150, True), (None, False), (True, False),
                             ("100", False), (float("nan"), False), ([50], False)):
            self.assertIs(settings.names_master({"master": value}), named, value)
        for obj in ({}, None, [], "master", 100):
            self.assertIs(settings.names_master(obj), False, obj)

    def test_R_M6_load_gives_two_as_before_and_load_named_says_the_third(self):
        for given, word, named in ((None, "default", False), ({}, "ok", False), ({"master": 40}, "ok", True),
                                   ({"master": None}, "ok", False), ("{broken", "invalid", True),
                                   ({"schema": 2, "master": 40}, "invalid", True)):
            self.path.unlink(missing_ok=True)
            if given is not None:
                self.write(given)
            got = settings.load_named(self.path)
            self.assertEqual((got[1:], got[:2]), ((word, named), settings.load(self.path)), given)
        previous = settings.DEFAULTS._replace(master=30.0)
        self.write("{broken")
        self.assertEqual(settings.load_named(self.path, previous), (previous._replace(enabled=False), "invalid", True))

    def test_the_file_s_null_reads_as_the_default(self):
        self.write({"schema": 1, "enabled": True, "master": None, "stream_port": None, "effects": {}})
        self.assertEqual(settings.load_named(self.path), (settings.DEFAULTS, "ok", False))

    def test_start_base_and_in_force(self):
        for held, last, seen, want in (("AB6", "AB6", True, "AB9"), ("AB9", "AB6", False, "AB9"),
                                       (None, "AB6", True, "AB9"), (None, "AB9", False, "AB9"),
                                       ("AB6", "AB6", False, "AB6"), (None, "AB6", False, "AB6"),
                                       (None, None, True, "AB9"), (None, None, False, None)):
            self.assertEqual(settings.start_base(held, last, seen), want)
        d, mine = settings.DEFAULTS, settings.DEFAULTS._replace(master=70.0, enabled=False)
        self.assertEqual(settings.in_force(d, False, "AB9"), d._replace(master=50.0))
        self.assertIs(settings.in_force(d, False, "AB6"), d)
        self.assertIs(settings.in_force(d, False, None), d)
        self.assertIs(settings.in_force(mine, True, "AB9"), mine)
        at_50 = settings.in_force(mine._replace(master=100.0), False, "AB9")
        self.assertEqual((at_50.master, at_50.enabled), (50.0, False))
        self.assertEqual(settings.in_force(at_50, False, "AB6").master, 100.0)

    def test_R_M6_to_obj_and_save_with_their_defaults_write_what_they_wrote(self):
        self.assertEqual(json.dumps(settings.to_obj(settings.DEFAULTS), indent=1) + "\n", OLD_FILE)
        settings.save(self.path, settings.DEFAULTS)
        self.assertEqual(self.path.read_bytes(), OLD_FILE.encode())
        settings.save(self.path, settings.DEFAULTS, False)
        self.assertEqual(self.path.read_bytes(), OLD_FILE.replace('"master": 100', '"master": null').encode())

    # --- the `set` command (R-M5) -------------------------------------------------------------
    def set(self, key, value):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = service.cmd_set(SimpleNamespace(data=str(self.dir), key=key, value=value))
        self.assertEqual(code, service.EXIT_OK, out.getvalue())
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_R_M5_set_of_another_key_keeps_a_master_not_named(self):
        obj = self.set("gunfire.on", "false")
        self.assertEqual((obj["master"], obj["effects"]["gunfire"]["on"]), (None, False))
        self.assertIsNone(self.set("enabled", "false")["master"])
        self.assertEqual(self.set("master", "70")["master"], 70)
        self.assertEqual(self.set("boost.strength", "40")["master"], 70)

    def test_R_M5_a_file_that_names_one_is_written_byte_for_byte_as_before(self):
        self.write(OLD_FILE)
        self.set("enabled", "true")
        self.assertEqual(self.path.read_bytes(), OLD_FILE.encode())
        self.set("gear.on", "false")
        obj = json.loads(OLD_FILE)
        obj["effects"]["gear"]["on"] = False
        self.assertEqual(self.path.read_bytes(), (json.dumps(obj, indent=1) + "\n").encode())

    # --- the flight reader --------------------------------------------------------------------
    def test_the_flight_reader_takes_the_same_master(self):
        for given, seen, want in ((None, True, 50.0), (None, False, 100.0), ({"master": None}, True, 50.0),
                                  ({"master": 100}, True, 100.0), ({"master": 30}, False, 30.0)):
            self.path.unlink(missing_ok=True)
            if given is not None:
                self.write(given)
            with mock.patch.object(sources, "usb_seen", return_value=seen) as look:
                off, scales = flight._settings_now(self.dir)
            self.assertEqual((off, scales["master"]), ({"tractor"}, want), (given, seen))
            self.assertIn(look.call_args_list, ([mock.call(AB9_IDS)], []))


if __name__ == "__main__":
    unittest.main()
