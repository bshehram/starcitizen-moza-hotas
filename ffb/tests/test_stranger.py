"""A rig that is not the author's (task T1155): the AB6 with no MTQ throttle, and the repo cloned
outside the game folder. The rig is ready without the MTQ while no detent mutes and there is no rig
switch; the game's folder is found as the dashboard finds it, dashboard/data/config.json's `live`
included; and `status` says in plain words what is not there and what to do. Stand-ins only: no HID
device, no reader and no base is real, and every folder is a temporary one."""
import contextlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import fixtures as fx
import scffb_testlib as tl
from test_service import Backend, Base, bit, harness, log_text, status, steps

DASHBOARD = tl.FFB.parent / "dashboard"
if str(DASHBOARD) not in sys.path:
    sys.path.insert(0, str(DASHBOARD))

from scdash import config  # noqa: E402
from scffb import base, governor, limits, service, sources  # noqa: E402

BEAM, LASER, GUNS = 19, 18, 12                     # slots (effects.py)
GONE = [("no MTQ", None), ("not read yet", "NOT_YET"), ("lost", 0), ("raises", RuntimeError)]


def gone(masks, how):
    """`masks` with the MTQ not readable in one of GONE's ways."""
    word = dict(GONE)[how]
    if word is None:
        masks.pop("mtq", None)
    else:
        masks["mtq"] = {"NOT_YET": sources._riginput().NOT_YET, 0: None}.get(word, word)
    return masks


class NoThrottle(Base):
    def make(self, masks, **snap):
        tmp = tempfile.mkdtemp(dir=self.tmp)
        self.snap = snap
        return harness(tmp, masks=masks, snap=fx.snapshot(**snap))

    def fly(self, h, seconds):
        """`steps` with a new snapshot each tick, so that the effects' own time (the settle window) runs."""
        for _ in range(int(round(seconds / limits.TICK_S))):
            h.reader.snap = fx.snapshot(**self.snap)
            steps(h, limits.TICK_S)

    def test_the_rig_is_ready_and_the_effects_play_whatever_way_the_mtq_is_missing(self):
        for how, _ in GONE:
            for ab6 in ({"ab6": 0}, {}):
                with self.subTest(how=how, ab6=bool(ab6)):
                    h = self.make(gone(dict(ab6), how), boost_engaged=True)
                    steps(h, 3.0)
                    self.assertEqual((h.svc.state, h.svc.why), ("active", ""))
                    self.assertIn(1, h.fake.live())                     # boost's slot
                    st = status(h)
                    self.assertEqual((st["sources"]["rig"], st["sources"]["mtq"], st["sources"]["ab6"], st["knob"]),
                                     (True, False, bool(ab6), None))

    def test_no_backend_at_all_is_still_waiting_for_the_rig(self):
        rig = sources.Rig(mock.Mock(side_effect=OSError("x")), clock=tl.Clock(0.0))
        self.assertFalse(rig.read().ready)

    def test_a_muting_detent_or_a_rig_switch_brings_the_old_rule_back(self):
        """Fail closed: with either, a knob that cannot be read keeps the rig not ready."""
        for name, value in (("MUTED_DETENTS", (19,)), ("SWITCH", ("MTQ", 25)), ("SWITCH", ("AB6", 57)),
                            ("SWITCH", ("no such device", 1))):
            for how, _ in GONE:
                with self.subTest(limit=name, value=value, how=how), mock.patch.object(limits, name, value):
                    rig = sources.Rig(lambda: Backend(gone({"ab6": bit(57)}, how)), clock=tl.Clock(0.0))
                    self.assertFalse(rig.read().ready)
                    h = self.make(gone({"ab6": bit(57)}, how), boost_engaged=True)
                    steps(h, 1.0)
                    self.assertEqual((h.svc.state, h.svc.why), ("waiting", "rig"))
                    self.assertSilent(h)

    def test_with_the_mtq_there_readiness_is_what_the_old_rule_gave(self):
        """The rule until T1155, written out: the knob readable, and the switch's device found."""
        rnd = random.Random(1155)
        for _ in range(2000):
            masks = {"mtq": rnd.getrandbits(65), "ab6": rnd.choice((None, RuntimeError, rnd.getrandbits(62)))}
            state = sources.Rig(lambda: Backend(masks), clock=tl.Clock(0.0)).read()
            self.assertIs(state.ready, state.knob is not None)
            self.assertIs(state.ready, True)

    def test_what_the_ab6_s_buttons_play_plays_without_the_mtq(self):
        """The ship's own word gives the mode, so the trigger is the guns, then the mining laser."""
        armed = dict(operator_mode="COMBAT", warn_qdrv="OFF", power_engines=True, power_weapons=True,
                     other={"weapons": {"weapons": [{"ready_to_fire": True}]}})
        for snap, slot in ((armed, GUNS), (dict(operator_mode="MINING"), LASER)):
            with self.subTest(mode=snap["operator_mode"]):
                h = self.make({"ab6": 0}, **snap)
                self.fly(h, 1.0)
                self.assertNotIn(slot, h.fake.live())
                h.backend.masks["ab6"] = bit(1)
                self.fly(h, 0.2)
                self.assertIn(slot, h.fake.live(), sorted(h.fake.live()))
                self.assertEqual(h.svc.state, "active")

    def test_the_mtq_unplugged_in_flight_and_back_again(self):
        """The left salvage beam's hum follows the MTQ's A2: it stops when the MTQ goes, boost plays
        on, and the MTQ plugged in again is read within RETRY_S, its held buttons no press."""
        h = self.make({"mtq": bit(21), "ab6": 0}, operator_mode="SALVAGE", boost_engaged=True)
        self.fly(h, 1.0)
        h.backend.masks["mtq"] = bit(21, 2)
        self.fly(h, 0.1)
        h.backend.masks["mtq"] = bit(21)
        self.fly(h, 0.5)
        self.assertIn(BEAM, h.fake.live())
        lost = h.clock()
        h.backend.masks["mtq"] = None                       # the read fails: the device is lost
        self.fly(h, limits.TICK_S * 2)
        self.assertNotIn(BEAM, h.fake.live())
        self.assertIn(1, h.fake.live())
        self.fly(h, limits.RETRY_S * 1.5)
        self.assertEqual((h.svc.state, status(h)["sources"]["mtq"]), ("active", False))
        self.assertNotIn(BEAM, h.fake.live())
        h.backend.masks["mtq"] = bit(21, 2)                 # back, A2 held down
        self.fly(h, limits.RETRY_S + 2.5)
        self.assertEqual((h.seen[-1].knob, status(h)["sources"]["mtq"]), (frozenset({21}), True))
        self.assertNotIn(BEAM, h.fake.live())
        h.backend.masks["mtq"] = bit(21)
        self.fly(h, 0.2)
        h.backend.masks["mtq"] = bit(21, 2)
        self.fly(h, 0.1)
        self.assertIn(BEAM, h.fake.live())
        self.assertNotIn(" waiting ", "".join(x for x in log_text(h.tmp).splitlines(True) if "state" in x
                                               and float(x.split("mono=")[1]) >= lost))

    def test_a_jettison_hold_cut_off_by_the_unplugging_never_thumps(self):
        h = self.make({"mtq": bit(20), "ab6": 0}, operator_mode="MINING")
        self.fly(h, 1.0)
        h.backend.masks["mtq"] = bit(20, 1)
        self.fly(h, 0.15)
        h.backend.masks["mtq"] = None
        self.fly(h, limits.RETRY_S)
        h.backend.masks["mtq"] = bit(20, 1)
        self.fly(h, limits.RETRY_S)
        self.assertFalse([c for c in h.fake.calls if c.method == "periodic" and c.args[0] == 22])

    def test_status_says_so_in_plain_words_and_only_then(self):
        h = self.make({"ab6": 0})
        steps(h, 3.0)
        note, = status(h)["notes"]
        for part in ("MTQ", "jettison", "salvage", "mining"):
            self.assertIn(part, note)
        for word in ("waiting", "error", "fault", "fail", "wrong"):
            self.assertNotIn(word, note.lower())
        h = self.make({"mtq": bit(17), "ab6": 0})
        steps(h, 3.0)
        self.assertEqual(status(h)["notes"], [])


# ------------------------------------------------------------------------------- the game's folder

class GameFolder(Base):
    """The LIVE folder as the dashboard finds it: config.json's `live`, SCDASH_LIVE, the repo's place."""

    def setUp(self):
        super().setUp()
        root = Path(self.tmp)
        self.data, self.repo = root / "data", root / "somewhere" / "else" / "a" / "b" / "c" / "clone"
        self.data.mkdir()
        self.repo.mkdir(parents=True)
        for patch in (mock.patch.object(config, "DATA_DIR", self.data), mock.patch.object(config, "REPO_ROOT", self.repo),
                      mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop(config.LIVE_ENV, None)

    def live(self, name, mark="Game.log"):
        folder = Path(self.tmp) / name
        folder.mkdir(parents=True)
        (folder / mark).write_text("", encoding="utf-8")
        return folder

    def set_live(self, value):
        (self.data / "config.json").write_text(json.dumps({"live": value}), encoding="utf-8")

    def test_none_outside_the_game_with_nothing_set(self):
        self.assertIsNone(sources._live_folder())

    def test_config_json_first_then_the_variable_then_the_repo_s_place(self):
        mine, env, place = self.live("mine"), self.live("env"), self.repo.parents[4]
        (place / "Game.log").write_text("", encoding="utf-8")
        self.assertEqual(sources._live_folder(), place)
        os.environ[config.LIVE_ENV] = str(env)
        self.assertEqual(sources._live_folder(), env)
        self.set_live(str(mine))
        self.assertEqual(sources._live_folder(), mine)
        self.set_live("")                                   # an empty one is unset, as in the dashboard
        self.assertEqual(sources._live_folder(), env)

    def test_it_is_the_dashboard_s_one_function_with_config_json_s_settings(self):
        folder, asked = self.live("x"), []
        self.set_live("C:/from/config.json")
        with mock.patch.object(config, "live_folder", lambda s=None: asked.append(s) or folder):
            self.assertEqual(sources._live_folder(), folder)
        self.assertEqual([s["live"] for s in asked], ["C:/from/config.json"])

    def test_a_folder_that_is_not_there_or_not_the_game_s_is_not_found(self):
        self.live("StarCitizen/LIVE")
        for value in ("StarCitizen/LIVE2", "StarCitizen"):          # a typo; one folder too high
            self.set_live(str(Path(self.tmp) / value))
            self.assertIsNone(sources._live_folder(), value)
        for i, mark in enumerate(sources.LIVE_MARKS):
            folder = self.live("m%d" % i, mark)
            self.set_live(str(folder))
            self.assertEqual(sources._live_folder(), folder)

    def test_a_config_json_that_cannot_be_read_leaves_the_next_place(self):
        env = self.live("env")
        os.environ[config.LIVE_ENV] = str(env)
        (self.data / "config.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(sources._live_folder(), env)

    # --- the service outside the fence, over a stand-in reader -------------------------------------
    def outside(self):
        class SdkReader:
            made = []

            def __init__(self, live, **kw):
                self.live = live
                SdkReader.made.append(self)

            def start(self):
                pass

            stop = start

            def set_port(self, port):
                pass

            def latest(self, allow_stale=False):
                return fx.snapshot(boost_engaged=True), 0.02

            def status(self):
                return {"state": "streaming"}
        program = Path(self.tmp) / "scbridge.exe"
        program.write_text("", encoding="utf-8")
        sdk = SimpleNamespace(SdkReader=SdkReader, DEFAULT_PROGRAM=program)
        for patch in (mock.patch.object(sources, "fenced", lambda: False),
                      mock.patch.object(sources, "_telemetry_sdk", lambda: sdk)):
            patch.start()
            self.addCleanup(patch.stop)
        return sdk

    def service(self, table):
        clock, tmp = tl.Clock(1000.0), tempfile.mkdtemp(dir=self.tmp)
        svc = service.Service(
            tmp, dry=True, clock=clock, wall=lambda: 1.8e9 + clock(), sleep=lambda s: None, cpu=lambda: 0.0,
            game=sources.Game(plist=lambda: table), make_base=lambda: base.FakeBase(clock, info=service.DRY_INFO),
            make_rig=lambda: sources.Rig(lambda: Backend({"mtq": bit(17), "ab6": 0}), clock=clock))
        svc.start()
        self.addCleanup(svc.shutdown)
        return SimpleNamespace(svc=svc, clock=clock, tmp=tmp)

    GAME = [(100, "StarCitizen.exe"), (200, "MOZADeviceService.exe")]

    def test_a_folder_not_found_has_a_word_and_words_of_its_own_and_is_found_without_a_restart(self):
        sdk = self.outside()
        h = self.service(self.GAME)
        steps(h, 3.0)
        st = status(h)
        self.assertEqual((st["state"], st["why"], st["sources"]["stream_why"]), ("waiting", "stream", "no game folder"))
        note, = st["notes"]
        for part in ("folder", "LIVE", "dashboard/data/config.json"):
            self.assertIn(part, note)
        self.assertNotIn("bridge", note)
        self.assertEqual(sdk.SdkReader.made, [])
        live = self.live("found")
        self.set_live(str(live))
        steps(h, limits.RETRY_S + 2.5)
        reader, = sdk.SdkReader.made
        self.assertEqual(reader.live, live)
        st = status(h)
        self.assertEqual((st["state"], st["notes"]), ("active", []))
        steps(h, 60.0)
        self.assertEqual(len(sdk.SdkReader.made), 1)

    def test_said_before_the_game_runs_too(self):
        sdk = self.outside()
        sdk.DEFAULT_PROGRAM.unlink()
        h = self.service([])
        steps(h, 1.0)
        st = status(h)
        self.assertEqual((st["state"], len(st["notes"])), ("idle", 2))
        self.assertIn("folder", st["notes"][0])
        self.assertIn("python tools/scsdk.py build", st["notes"][1])
        self.set_live(str(self.live("found")))
        steps(h, limits.RETRY_S + 2.5)
        self.assertEqual(status(h)["notes"], st["notes"][1:])
        sdk.DEFAULT_PROGRAM.write_text("", encoding="utf-8")
        steps(h, limits.RETRY_S + 2.5)
        self.assertEqual(status(h)["notes"], [])

    def test_a_folder_gone_between_the_start_and_the_game_is_looked_for_again(self):
        sdk = self.outside()
        live, table = self.live("drive"), []
        self.set_live(str(live))
        h = self.service(table)
        steps(h, 5.0)
        self.assertEqual(status(h)["notes"], [])
        away = live.rename(live.with_name("away"))
        table.extend(self.GAME)
        steps(h, limits.IDLE_S + 3.0)
        self.assertEqual(status(h)["sources"]["stream_why"], "no game folder")
        away.rename(live)
        steps(h, limits.RETRY_S + 2.5)
        self.assertEqual((status(h)["state"], len(sdk.SdkReader.made)), ("active", 1))

    def test_with_both_there_it_is_looked_at_once(self):
        self.outside()
        self.set_live(str(self.live("mine")))
        looks = []
        real = sources.setup_missing
        with mock.patch.object(sources, "setup_missing", lambda: looks.append(1) or real()):
            h = self.service([])
            steps(h, 120.0)
        self.assertEqual((looks, status(h)["notes"]), ([1], []))

    def test_status_with_no_service_running_says_it_too(self):
        self.outside()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(service, "task_word", lambda: "not installed"):
            code = service.cmd_status(SimpleNamespace(data=self.tmp))
        lines = out.getvalue().splitlines()
        self.assertEqual((code, lines[:2], len(lines)),
                         (0, ["scffb: no service is running", "scffb: the logon task is not installed"], 3))
        self.assertIn("dashboard/data/config.json", lines[2])


class Notes(Base):
    """Every reason to wait has a sentence that says what to do."""

    def test_a_sentence_for_each_word(self):
        words = set(governor.WAITING_WHYS) | set(sources.WHY_WORDS) | {"no mtq", "no bindings", "silent buttons"}
        self.assertEqual(set(service.NOTES), words)
        self.assertEqual(sources.WHY_WORDS, ("refused", "off in game", "no bridge", "no game folder"))
        for word, note in service.NOTES.items():
            self.assertTrue(note.endswith(".") and len(note) < 400, word)

    def test_the_note_of_what_is_waited_for(self):
        for table, info, want in (([(100, "StarCitizen.exe")], None, "cockpit"),
                                  (None, dict(service.DRY_INFO, mode_value=1), "base mode")):
            h = harness(tempfile.mkdtemp(dir=self.tmp), table=table, info=info)
            steps(h, 3.0)
            self.assertEqual((h.svc.why, status(h)["notes"]), (want, [service.NOTES[want]]))


class PlainWords(Base):
    """What `run` and `status` print to a person (T1158): that it runs, then the state in a sentence and
    what is missing; the status file whole only with --json."""

    WALL = 1.8e9

    def obj(self, state, why, **more):
        return dict({"schema": 1, "written": service._iso(self.WALL), "state": state, "why": why, "dry": False,
                     "settings": "ok", "sources": {"stream_why": None}, "notes": []}, **more)

    def ask(self, obj, json_too=False, raw=None):
        """(exit code, output) of the command with a service running on a stand-in status file."""
        with open(os.path.join(self.tmp, service.STATUS), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(obj, separators=(",", ":")) if raw is None else raw)
        lock, out = service.take_lock(os.path.join(self.tmp, service.LOCK)), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), mock.patch.object(service.time, "time", lambda: self.WALL + 1.0):
                code = service.cmd_status(SimpleNamespace(data=self.tmp, json=json_too))
        finally:
            service.release_lock(lock)
        return code, out.getvalue()

    def test_every_state_the_dashboard_has_words_for_has_a_sentence_here(self):
        from scdash import ffb
        self.assertEqual(set(ffb.ROWS) | {("active", ""), ("off", "settings")}, set(service.SAYS))
        for (state, why), say in service.SAYS.items():
            code, text = self.ask(self.obj(state, why))
            words = ", ".join(w for w in (state, why) if w)
            self.assertEqual((code, text.splitlines()),
                             (0, ["scffb: the service is running. %s (%s)" % (say, words),
                                  "scffb: every reading: python ffb/scffb.py status --json"]))
            self.assertTrue(say.endswith("."), say)

    def test_what_is_missing_follows_the_sentence(self):
        notes = [service.NOTES[sources.NO_BRIDGE], service.NOTES["no mtq"]]
        _code, text = self.ask(self.obj("waiting", "stream", sources={"stream_why": "no bridge"}, notes=notes))
        lines = text.splitlines()
        self.assertTrue(lines[0].endswith("telemetry. (waiting, stream, no bridge)"), lines[0])
        self.assertEqual(lines[1:3], ["scffb: " + n for n in notes])
        self.assertEqual(len(lines), 4)

    def test_dry_a_damaged_settings_file_and_an_old_status_are_said(self):
        self.assertIn("running dry (nothing is sent to the base). Effects would play now. (active)",
                      self.ask(self.obj("active", "", dry=True))[1])
        self.assertIn("deleting it gives the defaults", self.ask(self.obj("off", "settings", settings="invalid"))[1])
        self.assertIn("set enabled true", self.ask(self.obj("off", "settings"))[1])
        self.assertNotIn("last word", self.ask(self.obj("active", "", written=service._iso(self.WALL - 8)))[1])
        old = self.ask(self.obj("active", "", written=service._iso(self.WALL - 299)))[1].splitlines()
        self.assertIn("last word, of 300 seconds ago", old[1])

    def test_switched_off_is_said_in_a_state_that_stands_before_it(self):
        """`idle` and `waiting` come before `off`, so the state alone would promise effects."""
        path = os.path.join(self.tmp, service.SETTINGS)
        for enabled in (True, False):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"enabled": enabled}, fh)
            for state, why, too in (("idle", "", True), ("waiting", "cockpit", True), ("off", "settings", False)):
                lines = self.ask(self.obj(state, why))[1].splitlines()
                self.assertEqual("scffb: " + service.OFF_TOO in lines, too and not enabled, (enabled, state))

    def test_a_status_it_does_not_know_is_given_as_its_words(self):
        for obj in ({}, self.obj("napping", "tea time"), self.obj(7, None, sources=3, notes="x", written=9)):
            code, text = self.ask(obj)
            self.assertEqual(code, 0)
            self.assertIn("not one this command knows", text)
        self.assertIn("(napping, tea time)", self.ask(self.obj("napping", "tea time"))[1])

    def test_json_is_the_whole_file_as_it_was_printed_until_then(self):
        obj = self.obj("idle", "", effects={"boost": {"on": True}})
        self.assertEqual(self.ask(obj, json_too=True), (0, json.dumps(obj, indent=1) + "\n"))
        self.assertEqual(self.ask(obj, raw="{half")[0], service.EXIT_FAILED)

    def test_the_real_status_file_reads_so_too(self):
        h = harness(tempfile.mkdtemp(dir=self.tmp), masks={"ab6": 0}, snap=fx.snapshot(boost_engaged=True))
        steps(h, 3.0)
        lines = service.spoken(status(h), h.svc.wall())
        self.assertEqual(lines[0], "the service is running dry (nothing is sent to the base). Effects would play "
                                   "now. (active)")
        self.assertEqual(lines[1:], [service.NOTES["no mtq"]])

    def test_run_speaks_before_the_console_goes_quiet_and_never_in_the_background(self):
        for dry in (False, True):
            for background in (False, True):
                out, seen = io.StringIO(), []

                def made(data, dry=False, trace=False):
                    seen.append(out.getvalue())              # what stood there when a live console goes null
                    return SimpleNamespace(run=lambda: None)
                with contextlib.redirect_stdout(out), mock.patch.object(service, "make_service", made):
                    service.cmd_run(SimpleNamespace(data=self.tmp, dry=dry, trace=False, background=background))
                self.assertEqual(seen, [out.getvalue()])
                lines = out.getvalue().splitlines()
                if background:
                    self.assertEqual(lines, [])
                    continue
                self.assertEqual(len(lines), 2)
                self.assertEqual("nothing is sent to the base" in lines[0], dry)
                for part, line in (("running", 0), ("Ctrl+C", 0), ("scffb.py stop", 0), ("scffb.py status", 1)):
                    self.assertIn(part, lines[line])

    def test_a_live_run_s_two_lines_come_out_whole_and_nothing_after_them(self):
        """Through the real console_to_null, in a process of its own over a FakeBase: no SDK, no device."""
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from types import SimpleNamespace as N\n"
                "from scffb import base, service\n"
                "service.live_base = lambda: base.FakeBase(service.time.monotonic)\n"
                "service.Service.run = lambda self: print('NOT TO BE SEEN', flush=True)\n"
                "service.cmd_run(N(data=%r, dry=False, trace=False, background=False))\n" % (str(tl.FFB), self.tmp))
        done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout.splitlines(), [service.RUN_LINES[0] % "", service.RUN_LINES[1]])


if __name__ == "__main__":
    unittest.main()
