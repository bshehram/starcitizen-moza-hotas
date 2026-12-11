"""T619 stage F3: the frame capture in the service (dashboard/CLAUDE.md, "The frame capture").

The switch `frames.enabled` (off in the code), the worker that starts a `FrameCapture` when the game
appears, stamps the place, ends the run when the game is gone, when switched off and at the stop, and
then appends the per-place readings to data/frames/readings.jsonl; the reading at the start of runs left
unread; POST /api/settings for the switch. The capture alone is test_framecap.py, the reading core
test_frames.py.

**No test here reaches PresentMon**: every service is given a fake frame source (`Source`), whose frames
follow a clock that runs FAST times faster than the wall (the capture is made with it), so a run of 70
seconds is written in about two. All data is invented."""
import functools
import json
import os
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, framecap, frames, service
from scdash.service import Service
from test_service import Case, Clock, Probe, settings

GAME = 4242                                        # the game's process id, as the probe's look gives it
FAST = 40.0
RES_LINE = b"<2026-11-26T23:11:30.000Z> [Notice] <Change resolution> Change resolution: 1920x1080 (Borderless at 120 Hz)\r\n"
ATTRS = ('<Attributes Version="1"><Attr name="SysSpec" value="3"/><Attr name="VSync" value="0"/>'
         '<Attr name="Upscaling" value="2"/></Attributes>')
PLACE_A, PLACE_B = "Example_Place_A", "Example_Place_B"
RES_60 = RES_LINE.replace(b"120 Hz", b"60 Hz")      # the last run's display line, told apart by its rate


def this_run(*lines):
    """Game.log as the game leaves it at its launch (T624): emptied in place, then a first line of its own
    (another session's time and backup name, as test_readouts_service's `first_line`) and `lines`."""
    return (b'<2026-11-27T10:00:00.000Z> BackupNameAttachment=" Build(13220821) 26 Nov 26 (10 00 00)"  '
            b"-- used by backup system\r\n" + b"".join(lines))


class FastClock:
    def __init__(self):
        self.t0, self.m0 = time.time(), time.monotonic()

    def __call__(self):
        return self.t0 + (time.monotonic() - self.m0) * FAST


class Source:
    """A frame source: 30 frames in every whole second of the fast clock since it was opened."""
    name = "fake"

    def __init__(self, clock, opened, limit=None):
        self.clock, self.opened, self.next, self.limit, self.first = clock, opened, None, limit, None

    def open(self, pid):
        self.opened.append(pid)
        self.next = self.first = int(self.clock())

    def frames(self):
        out = []
        now = int(self.clock())
        while self.next < now and (self.limit is None or self.next < self.first + self.limit):
            out.extend((self.next + i / 30.0, 16.6, 12.0, 0.4, 16.0, True) for i in range(30))
            self.next += 1
        return out

    def close(self):
        pass


def lines(path):
    out = []
    for raw in Path(path).read_bytes().splitlines():
        try:
            out.append(json.loads(raw))
        except ValueError:
            pass
    return out


def until(cond, timeout=10.0, svc=None):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        got = cond()
        if got:
            return got
        if svc is not None:
            svc._next_probe = 0.0
            svc.tick()
        time.sleep(0.05)
    return None


class FrCase(Case):
    def setUp(self):
        super().setUp()
        self.fast = FastClock()
        self.opened = []
        made = functools.partial(framecap.FrameCapture, clock=self.fast)
        p = mock.patch.object(service.framecaplib, "FrameCapture", made)
        p.start()
        self.addCleanup(p.stop)
        attrs = Path(self.inst.dir).joinpath("user", "client", "0", "Profiles", "default", "attributes.xml")
        attrs.parent.mkdir(parents=True, exist_ok=True)
        attrs.write_text(ATTRS, encoding="utf-8")

    def tearDown(self):
        for svc in self.services:
            svc._fr_stop()
            svc._fr_join()
        super().tearDown()

    def factory(self, limit=None):
        def make():
            return Source(self.fast, self.opened, limit)
        make.name = "fake"
        return make

    def svc(self, frames_block=True, running=True, mode="live", res=RES_LINE, source=True, pids=(GAME,), limit=None):
        s = settings()
        if frames_block is not None:
            s["frames"] = {"enabled": True} if frames_block is True else frames_block
        self.inst.write_log(h.RUN_A.read_bytes() + (res or b""))
        probe = Probe(running)
        probe.game_pids = pids
        svc = Service(self.inst.data, self.inst.log, s, mode=mode, probe=probe, names=lib.NAMES,
                      clock=Clock(time.time()), frame_source=self.factory(limit) if source else None)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        return svc

    @property
    def folder(self):
        return Path(self.inst.data) / frames.FOLDER

    def runs(self):
        return sorted(self.folder.glob("run-*.jsonl")) if self.folder.is_dir() else []

    def run_lines(self):
        r = self.runs()
        return lines(r[-1]) if r else []

    def rows(self, n, svc):
        return until(lambda: sum(1 for x in self.run_lines() if x["k"] == "s") >= n, svc=svc)

    def readings(self):
        return frames.read_readings(self.folder / frames.READINGS)


# ---------------------------------------------------------------------------- the switch

class TheSwitch(FrCase):
    def test_off_by_default_creates_nothing(self):
        svc = self.svc(frames_block=None)
        for _ in range(5):
            svc._next_probe = 0.0
            svc.tick()
        svc.probe.on = False
        svc._next_probe = 0.0
        svc.tick()
        self.assertFalse(self.folder.exists(), "nothing under data/frames with the code's default")
        self.assertIsNone(svc._fr_thread, "no worker thread while off")
        self.assertEqual(self.opened, [])
        st = svc.status()["frames"]
        self.assertEqual((st["enabled"], st["state"], st["why_off"]), (False, "off", service.FRAMES_OFF_WORDS))
        self.assertEqual(json.loads(svc.hub.latest)["service"]["frames"], {"on": False, "state": "off", "text": None})

    def test_a_replay_with_the_switch_on_creates_nothing(self):
        svc = self.svc(mode="replay")
        for _ in range(5):
            svc._next_probe = 0.0
            svc.tick()
        self.assertFalse(self.folder.exists())
        self.assertIsNone(svc._fr_thread)
        self.assertEqual(svc.status()["frames"]["why_off"], "a replay")

    def test_a_string_true_is_refused_and_off(self):
        out = config.frames_setting("object", {"frames": {"enabled": "true"}})
        self.assertIs(out["enabled"], False)
        self.assertIn("not true or false", out["refused"])
        for bad, words in (([], "not an object"), ({"enabled": True, "x": 1}, "key other than enabled")):
            out = config.frames_setting("object", {"frames": bad})
            self.assertEqual((out["enabled"], words in out["refused"]), (False, True), bad)
        self.assertEqual(config.frames_setting("object", {"frames": {"enabled": True, "_c": "a comment"}}),
                         {"enabled": True})
        self.assertEqual(config.frames_setting("missing", None), {"enabled": False})
        self.assertIs(config.frames_setting("damaged", "not JSON")["enabled"], False)
        Path(self.inst.data).mkdir(parents=True, exist_ok=True)
        (Path(self.inst.data) / config.CONFIG_NAME).write_text('{"frames": {"enabled": "true"}}', encoding="utf-8")
        s, _ = config.load_settings(self.inst.data)
        self.assertIs(s["frames"]["enabled"], False)
        svc = self.svc(frames_block=s["frames"])
        self.assertEqual(svc.status()["frames"]["state"], "off")
        self.assertIn("not true or false", svc.status()["frames"]["why_off"])
        self.assertFalse(self.folder.exists())

    def test_post_on_writes_true_and_the_next_message_shows_it(self):
        svc = self.svc(frames_block=None, running=False)
        req = types.SimpleNamespace(json={"key": "frames.enabled", "value": "on"})
        status, answer = svc._api_settings(req)
        self.assertEqual(status, 200, answer)
        self.assertEqual((answer["value"], answer["applied"], answer["settings"]["frames.enabled"]), ("on", True, "on"))
        held = json.loads((Path(self.inst.data) / config.CONFIG_NAME).read_text(encoding="utf-8"))
        self.assertIs(held["frames"]["enabled"], True)
        msg = json.loads(svc.hub.latest)["service"]["frames"]
        self.assertEqual(msg, {"on": True, "state": "waiting", "text": "Waiting for the game"})
        status, answer = svc._api_settings(types.SimpleNamespace(json={"key": "frames.enabled", "value": "yes"}))
        self.assertEqual(status, 400)
        self.assertIn("on, off", answer["error"])
        status, answer = svc._api_settings(types.SimpleNamespace(json={"key": "frames.enabled", "value": "off"}))
        self.assertEqual(status, 200)
        held = json.loads((Path(self.inst.data) / config.CONFIG_NAME).read_text(encoding="utf-8"))
        self.assertIs(held["frames"]["enabled"], False)
        self.assertEqual(json.loads(svc.hub.latest)["service"]["frames"]["on"], False)

    def test_post_in_a_replay_is_refused(self):
        svc = self.svc(mode="replay", running=False)
        status, answer = svc._api_settings(types.SimpleNamespace(json={"key": "frames.enabled", "value": "on"}))
        self.assertEqual((status, answer["error"]), (409, "a replay captures no frames"))


# ---------------------------------------------------------------------------- a run of the game

class ARun(FrCase):
    def test_the_game_appears_a_run_opens_with_the_graphics_head(self):
        svc = self.svc(running=False)
        self.assertFalse(self.runs())
        self.inst.write_log(this_run(RES_LINE))      # the game has emptied its log when the probe sees it
        svc.probe.on = True
        svc._next_probe = 0.0
        svc.tick()
        got = until(lambda: self.run_lines(), svc=svc)
        self.assertTrue(got, "a run file")
        head = got[0]
        want = frames.graphics_settings(self.inst.dir)
        self.assertEqual((head["k"], head["pid"], head["source"]), ("head", GAME, "fake"))
        self.assertEqual(head["settings"], want["settings"])
        self.assertEqual(head["settings"]["SysSpec"], "3")
        self.assertEqual(head["picture"], want["picture"])
        self.assertEqual(head["picture"]["hz"], 120.0)
        self.assertEqual(head["rules"], frames.RULES)
        self.assertEqual(self.opened, [GAME])
        mk = svc.framecap._make_row
        self.assertIsInstance(mk, functools.partial, "the refresh rate known: a partial")
        self.assertIs(mk.func, frames.second_row)
        self.assertEqual(mk.keywords, {"refresh_ms": 1000.0 / 120.0})
        self.assertTrue(self.rows(3, svc))
        self.assertEqual(svc.status()["frames"]["state"], "capturing")
        self.assertTrue(until(lambda: (json.loads(svc.hub.latest)["service"]["frames"]["text"] or "")
                              .startswith("Capturing since "), svc=svc))

    def test_no_refresh_rate_plain_second_row(self):
        svc = self.svc(res=b"<2026-11-26T23:11:30.000Z> [Notice] <Change resolution> Change resolution: 1920x1080 (Borderless)\r\n")
        self.assertTrue(until(lambda: self.run_lines(), svc=svc))
        self.assertIs(svc.framecap._make_row, frames.second_row)
        self.assertIsNone(self.run_lines()[0]["picture"]["hz"])

    def test_the_run_waits_for_the_display_line_then_starts(self):
        with mock.patch.object(service, "FRAMES_HEAD_POLL_SECONDS", 0.05):
            svc = self.svc(res=None)
            self.assertTrue(until(lambda: svc._fr_phase == "starting", svc=svc))
            self.assertEqual(svc.status()["frames"]["state"], "starting")
            time.sleep(0.3)
            self.assertFalse(self.runs(), "no run before Game.log names the display")
            with open(self.inst.log, "ab") as f:
                f.write(RES_LINE)
            self.assertTrue(until(lambda: self.run_lines(), svc=svc))
        self.assertEqual(self.run_lines()[0]["picture"]["hz"], 120.0)

    def appear(self, svc):
        svc.probe.on = True
        svc._next_probe = 0.0
        svc.tick()

    def test_the_last_runs_display_line_is_not_read(self):
        """T624, done-when 4: the old run's display line (60 Hz) is in Game.log when the game appears; the
        run waits, and takes this run's line (120 Hz) once the game has emptied the log and written it."""
        with mock.patch.object(service, "FRAMES_HEAD_POLL_SECONDS", 0.05):
            svc = self.svc(running=False, res=RES_60)
            self.appear(svc)
            self.assertTrue(until(lambda: svc._fr_phase == "starting", svc=svc))
            for _ in range(6):
                svc.tick()
                time.sleep(0.05)
            self.assertFalse(self.runs(), "the last run's line is not this run's")
            self.assertEqual(svc.status()["frames"]["state"], "starting")
            self.inst.write_log(this_run(RES_LINE))
            self.assertTrue(until(lambda: self.run_lines(), svc=svc))
        self.assertEqual(self.run_lines()[0]["picture"]["hz"], 120.0)
        self.assertEqual(svc.framecap._make_row.keywords, {"refresh_ms": 1000.0 / 120.0})

    def test_the_last_runs_display_line_is_not_read_after_the_wait_either(self):
        """T624: this run's log never began within the wait: the run starts with no picture at all (the old
        line's 60 Hz, renderer and scale are not taken) and the plain row maker."""
        with mock.patch.object(service, "FRAMES_HEAD_POLL_SECONDS", 0.05), \
                mock.patch.object(service, "FRAMES_HEAD_WAIT_SECONDS", 0.2):
            svc = self.svc(running=False, res=RES_60)
            self.appear(svc)
            self.assertTrue(until(lambda: self.run_lines(), svc=svc))
        self.assertEqual(self.run_lines()[0]["picture"], {"renderer": None, "mode": None, "hz": None, "scale": None})
        self.assertIs(svc.framecap._make_row, frames.second_row)
        self.assertEqual(self.run_lines()[0]["settings"]["SysSpec"], "3", "attributes.xml is still read")

    def test_this_runs_log_already_begun_at_the_appearance_is_read(self):
        """T624: the game emptied its log before the probe saw it; the follower starts that session after the
        base was taken, so its line counts at once."""
        svc = self.svc(running=False, res=RES_60)
        self.inst.write_log(this_run(RES_LINE))
        self.appear(svc)
        self.assertTrue(until(lambda: self.run_lines(), svc=svc))
        self.assertEqual(self.run_lines()[0]["picture"]["hz"], 120.0)

    def test_no_display_line_at_all_starts_without_the_rate_after_the_wait(self):
        with mock.patch.object(service, "FRAMES_HEAD_POLL_SECONDS", 0.05), \
                mock.patch.object(service, "FRAMES_HEAD_WAIT_SECONDS", 0.2):
            svc = self.svc(res=None)
            self.assertTrue(until(lambda: self.run_lines(), svc=svc))
        self.assertIs(svc.framecap._make_row, frames.second_row)

    def test_a_place_change_writes_a_place_line(self):
        svc = self.svc()
        self.assertTrue(self.rows(2, svc))
        st = svc.reader.state
        st.location = {"code": PLACE_A, "how": "test", "t": time.time(), "docked": False, "id": None, "left": None}
        svc._next_probe = 0.0
        svc.tick()
        got = until(lambda: [x for x in self.run_lines() if x["k"] == "place" and x["code"] == PLACE_A], svc=svc)
        self.assertTrue(got, "a place line for the new code")
        self.assertEqual(got[0]["name"], st.place_word(PLACE_A))
        st.location = dict(st.location, left=time.time())       # left: no place (in transit)
        svc._next_probe = 0.0
        svc.tick()
        self.assertTrue(until(lambda: self.run_lines()[-1]["k"] == "s" and
                              [x for x in self.run_lines() if x["k"] == "place"][-1]["code"] is None, svc=svc))

    def test_the_seat(self):
        svc = self.svc(running=False)
        st = svc.reader.state
        st.session["game"] = "in_game"
        svc._ro_model = {"seat": "pilot"}
        self.assertIs(svc._fr_seat(), True)
        svc._ro_model = {"seat": "foot"}
        self.assertIs(svc._fr_seat(), False)
        svc._ro_model = None
        st.ship = {"name": "x", "seated": None, "aboard": True}
        self.assertIsNone(svc._fr_seat(), "aboard is not seated: not known")
        st.ship["seated"] = False
        self.assertIs(svc._fr_seat(), False)
        st.session["game"] = "menu"
        self.assertIsNone(svc._fr_seat())

    def test_the_game_gone_writes_the_end_then_the_readings(self):
        svc = self.svc()
        st = svc.reader.state
        st.location = {"code": PLACE_B, "how": "test", "t": time.time(), "docked": False, "id": None, "left": None}
        self.assertTrue(self.rows(frames.MIN_STRETCH + 10, svc))
        name = self.runs()[-1].name
        svc.probe.on = False
        svc._next_probe = 0.0
        svc.tick()
        got = until(lambda: self.readings(), svc=svc)
        self.assertTrue(got, "the readings lines")
        end = [x for x in self.run_lines() if x["k"] == "end"]
        self.assertEqual(end[0]["why"], "game gone")
        self.assertEqual(self.run_lines()[-1]["k"], "end")
        self.assertTrue(all(r["run"] == name for r in got))
        self.assertIn(PLACE_B, [r["code"] for r in got])
        self.assertEqual(got[0]["settings"]["SysSpec"], "3")
        listed = (self.folder / service.FRAMES_READ_LIST).read_text(encoding="utf-8").split()
        self.assertEqual(listed, [name])
        self.assertTrue(until(lambda: svc.status()["frames"]["state"] == "waiting", svc=svc))

    def test_switched_off_mid_run_ends_it_switched_off(self):
        svc = self.svc(frames_block=None)
        status, _ = svc._api_settings(types.SimpleNamespace(json={"key": "frames.enabled", "value": "on"}))
        self.assertEqual(status, 200)
        self.assertTrue(self.rows(frames.MIN_STRETCH + 5, svc))
        status, _ = svc._api_settings(types.SimpleNamespace(json={"key": "frames.enabled", "value": "off"}))
        self.assertEqual(status, 200)
        self.assertTrue(until(lambda: [x for x in self.run_lines() if x["k"] == "end"], svc=svc))
        self.assertEqual([x for x in self.run_lines() if x["k"] == "end"][0]["why"], "switched off")
        self.assertTrue(until(lambda: self.readings(), svc=svc), "read at the switch-off too")
        self.assertEqual(svc.status()["frames"]["state"], "off")

    def test_the_service_stop_ends_and_reads(self):
        svc = self.svc()
        self.assertTrue(self.rows(frames.MIN_STRETCH + 5, svc))
        svc._fr_stop()
        svc._fr_join()
        self.assertFalse(svc._fr_thread.is_alive())
        self.assertEqual([x for x in self.run_lines() if x["k"] == "end"][0]["why"], "service stop")
        self.assertTrue(self.readings())

    def test_a_short_run_makes_no_reading_line_and_is_not_read_again(self):
        svc = self.svc(limit=5)                    # frames in its first 5 seconds only: no place reaches MIN_STRETCH
        self.assertTrue(self.rows(2, svc))
        svc.probe.on = False
        svc._next_probe = 0.0
        svc.tick()
        self.assertTrue(until(lambda: (self.folder / service.FRAMES_READ_LIST).exists(), svc=svc))
        self.assertEqual(self.readings(), [])
        self.assertFalse((self.folder / frames.READINGS).exists(), "no reading line, no readings file")
        svc2 = self.svc(running=False)
        self.assertTrue(until(lambda: svc2._fr_thread is not None and svc2._fr_jobs.empty(), svc=svc2))
        time.sleep(0.2)
        self.assertFalse((self.folder / frames.READINGS).exists())

    def test_no_process_id_starts_nothing_and_says_so(self):
        svc = self.svc(pids=())
        for _ in range(3):
            svc._next_probe = 0.0
            svc.tick()
        self.assertFalse(self.runs())
        self.assertEqual(svc.status()["frames"]["state"], "failed")
        svc.probe.game_pids = (GAME,)
        self.assertTrue(until(lambda: self.run_lines(), svc=svc), "started once the id is known")

    def test_the_tests_fence_never_reaches_presentmon(self):
        self.assertTrue(os.environ.get(service.GAME_FENCE_ENV))
        svc = self.svc(source=False)
        self.assertIs(svc._fr_factory(), service.FencedFrameSource)
        got = until(lambda: [x for x in self.run_lines() if x["k"] == "end"], svc=svc)
        self.assertTrue(got)
        self.assertTrue(got[0]["why"].startswith("source failed: "))
        self.assertTrue(until(lambda: svc.status()["frames"]["state"] == "unavailable", svc=svc))
        self.assertIn("tests' fence", svc.status()["frames"]["text"])

    def test_a_run_still_being_written_holds_the_next_start_then_both_are_kept(self):
        """T626 (review T625, finding 3): the last run's stop timed out (a write stuck on the disk) when the
        game appears again. The start waits for that run to end, the pop-up saying so rather than the last
        run's "Capturing since"; then the last run is read and this run of the game is captured. On the code
        before the fix the start returned at once and this run of the game was never captured."""
        stuck, free = threading.Event(), threading.Event()
        real_write = framecap._os_write

        def write(fd, data):                       # a disk that stops answering while `stuck` is set
            if stuck.is_set():
                free.wait(30)
            return real_write(fd, data)

        with mock.patch.object(framecap, "_os_write", write), \
                mock.patch.object(service, "FRAMES_HEAD_POLL_SECONDS", 0.05):
            try:                                   # a failure still frees the stuck write, or the folder stays held
                svc = self.svc()
                self.assertTrue(self.rows(2, svc))
                last = self.runs()[-1].name
                stuck.set()
                svc.probe.on = False                   # the game exits; the stop gives up after STOP_LIMIT_S
                svc._next_probe = 0.0
                svc.tick()
                self.assertTrue(until(lambda: svc._fr_run is None, svc=svc), "the stop gave the run up")
                self.assertEqual(svc.framecap.status()["state"], "capturing", "the last run is still being written")
                self.inst.write_log(this_run(RES_LINE))
                self.appear(svc)                       # the game again, while the last run is still being written
                self.assertTrue(until(lambda: svc._fr_jobs.empty(), svc=svc), "the worker took the start")
                time.sleep(0.3)
                for _ in range(2):
                    svc._next_probe = 0.0
                    svc.tick()
                during = svc.status()["frames"]        # the words while the last run is still being written
                shown = json.loads(svc.hub.latest)["service"]["frames"]["text"]
                self.assertEqual(self.opened, [GAME], "nothing new opened while the last run is written")
                free.set()                             # the disk answers: the last run ends, then this one starts
                self.assertTrue(until(lambda: len(self.runs()) == 2 and self.run_lines()
                                      and self.run_lines()[0]["k"] == "head", svc=svc), "this run of the game is captured")
                self.assertTrue(self.rows(2, svc))
            finally:
                free.set()
        self.assertEqual(self.opened, [GAME, GAME])
        self.assertEqual((during["state"], during["text"]), ("starting", "Starting: the last run is still being written"))
        self.assertEqual(shown, during["text"], "the pop-up said so, not the last run's \"Capturing since\"")
        self.assertEqual(self.runs()[0].name, last)
        self.assertEqual([x["why"] for x in lines(self.runs()[0]) if x["k"] == "end"], ["game gone"])
        self.assertEqual(self.run_lines()[0]["picture"]["hz"], 120.0)
        self.assertEqual(svc.status()["frames"]["state"], "capturing")
        listed = (self.folder / service.FRAMES_READ_LIST).read_text(encoding="utf-8").split()
        self.assertEqual(listed, [last], "the last run is read once it has ended")


# ---------------------------------------------------------------------------- runs left unread

class LeftUnread(FrCase):
    def write_run(self, name, rows=70, end=False, cut=True):
        self.folder.mkdir(parents=True, exist_ok=True)
        t0 = 1765510000
        out = [{"k": "head", "v": 1, "start": t0, "pid": 7, "source": "fake", "settings": {"SysSpec": "2"},
                "picture": None, "rules": frames.RULES},
               {"k": "place", "t": t0, "code": PLACE_A, "name": "Place A", "seat": True}]
        for i in range(rows):
            out.append(frames.second_row(t0 + 1 + i, [(16.6, 12.0, 0.4, 16.0, True)] * 30))
        if end:
            out.append({"k": "end", "t": t0 + rows + 1, "why": "game gone", "seconds": rows, "frames": rows * 30})
        data = "".join(json.dumps(x) + "\n" for x in out)
        if cut:
            data += '{"k":"s","t":17655'
        (self.folder / name).write_text(data, encoding="utf-8")

    def test_a_run_cut_by_a_power_loss_is_read_at_the_next_start(self):
        name = "run-2026-12-12T03-30-05Z.jsonl"
        self.write_run(name)
        svc = self.svc(running=False)
        got = until(lambda: self.readings(), svc=svc)
        self.assertTrue(got)
        self.assertEqual([(r["run"], r["code"], r["seat"]) for r in got], [(name, PLACE_A, True)])
        self.assertEqual(got[0]["end"], 1765510000 + 70)
        svc._fr_stop()
        svc._fr_join()
        svc2 = self.svc(running=False)
        self.assertTrue(until(lambda: svc2._fr_thread is not None and svc2._fr_jobs.empty(), svc=svc2))
        time.sleep(0.2)
        self.assertEqual(len(self.readings()), 1, "never read twice")

    def test_a_run_already_in_the_readings_is_left(self):
        name = "run-2026-12-12T03-30-05Z.jsonl"
        self.write_run(name, end=True, cut=False)
        self.folder.joinpath(frames.READINGS).write_text(json.dumps({"run": name, "code": "x"}) + "\n", encoding="utf-8")
        svc = self.svc(running=False)
        self.assertTrue(until(lambda: svc._fr_thread is not None and svc._fr_jobs.empty(), svc=svc))
        time.sleep(0.2)
        self.assertEqual(len(self.readings()), 1)

    def test_a_cut_last_line_of_the_readings_is_ended_first(self):
        self.write_run("run-2026-12-12T03-30-05Z.jsonl", end=True, cut=False)
        self.folder.joinpath(frames.READINGS).write_bytes(b'{"run":"run-2026-12-11T01-00-00Z.jsonl","code":"y"}\n{"run":"cut sh')
        svc = self.svc(running=False)
        got = until(lambda: len(self.readings()) == 2 and self.readings(), svc=svc)
        self.assertTrue(got, self.folder.joinpath(frames.READINGS).read_bytes())
        self.assertEqual(got[1]["code"], PLACE_A)

    def test_a_run_that_cannot_be_read_is_left_as_it_is(self):
        name = "run-2026-12-12T03-30-05Z.jsonl"
        self.folder.mkdir(parents=True, exist_ok=True)
        bad = json.dumps({"k": "head", "v": 99}) + "\n"
        (self.folder / name).write_text(bad, encoding="utf-8")
        svc = self.svc(running=False)
        self.assertTrue(until(lambda: svc._fr_thread is not None and svc._fr_jobs.empty(), svc=svc))
        time.sleep(0.2)
        self.assertEqual((self.folder / name).read_text(encoding="utf-8"), bad)
        self.assertFalse((self.folder / service.FRAMES_READ_LIST).exists())
        text = svc.paths.log.read_text(encoding="utf-8")
        self.assertIn("could not be read", text)


if __name__ == "__main__":
    unittest.main()
