"""Stage R3: the session recorder in the service (dashboard/CLAUDE.md, "The session recorder in the
service"; T220's DESIGN.md §4.2, §4.5 to §4.8, §5, §6). The writer alone is test_recorder.py, the rig
reader's part test_riginput_record.py.

The service makes a `Recorder` only while `record.enabled` is true, hands its own rig reader the sink,
`classify` and the log's `warning`, and emits the rule's steps, the readings, the page's projection, the
page streams and the life-cycle marks; it opens a recording when the game appears and closes it
RECORD_TAIL_SECONDS after the game is gone (patched short here), when switched off and at the stop.

**No test here reaches the real stick or throttle**: the service's reader is a real `RigReader` over
test_riginput's `Live` backend (`ri.RigReader` patched while the service makes it); the stream is a
stand-in that hands out readings dicts. Canaries (DESIGN §5) are planted in every text input that is not
the board's own words, and none may reach the recording, `status`, the service's log or state.json."""
import json
import os
import re
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_readouts as rd
from scdash import board as boardlib, config, readouts as readoutslib, recorder as recorderlib, riginput as ri
from scdash import service, window as windowlib, winutil
from scdash.service import Service
from test_readouts_service import FIRST, RUN_A, RoCase, Scripted
from test_riginput import GAME, OTHER, Live, m, until
from test_service import Clock, Probe, run_in_thread, settings
from test_terminal_service import FakeSession

MTQ, AB6 = ri.MTQ, ri.AB6
REAL_READER = ri.RigReader
REST_MTQ = m(17, 22, 26, 28, 30)                   # the knob on detent 1 (Guns)

# Canaries: one distinct string per text input that must never reach the recording (DESIGN §5).
C = {k: "CANARY%s%d" % (k.upper(), i) for i, k in enumerate(
    ("vname", "seat", "manuf", "weapon", "other", "strip", "atitle", "atext", "aid", "term", "handle", "shard",
     "wintitle", "entity"))}
BALANCE_FIGURE = 98765431
PYTHON = str(Path(sys.executable).with_name("python.exe")) if winutil.IS_WINDOWS else sys.executable
BROWSER = 424242                                   # the window's browser, as an owned launch reports it
REC = {"pid": BROWSER, "created": 50.0, "name": "msedge.exe", "opened": 0.0, "label": "Edge"}
BAND_POWER = [1, 1, 1, 0]                          # rd.model("pilot")'s lamps: main, weapons, thrusters on; shields off


def readings(**over):
    """A snapshot's readings dict, its text fields and other tree carrying canaries."""
    r = {"locomotion": "SEATED", "crew_role": "PILOT", "in_vehicle": True, "vehicle_class": "DRAK_Golem",
         "gear": "DEPLOYED", "lights_on": True, "speed_mps": 12.0, "decoys": 48, "noise": 5,
         "vehicle_name": C["vname"], "seat": C["seat"], "vehicle_manufacturer": C["manuf"],
         "weapon_preset": C["weapon"], "vehicle_entity": C["entity"], "balance_auec": BALANCE_FIGURE,
         "other": {"note": C["other"]}}
    r.update(over)
    return r


class Stream(Scripted):
    """The stream's stand-in with the recorder's call: the real `Readouts.readings()` over a snapshot made
    of `r` (its readings: a new dict is a new snapshot) and `withheld`, while `r` is set."""
    readings = readoutslib.Readouts.readings            # the code under test, over this stand-in's latest()
    _on = True

    def __init__(self):
        super().__init__()
        self.r = None
        self.withheld = {}
        self.other = None                          # T539: the snapshot's `other` tree
        self._reader = self

    def latest(self):
        return ({"readings": self.r, "withheld": self.withheld, "other": self.other}
                if self.r is not None else None), 0.0


def with_canaries(real):
    """board.build wrapped: the strip's own fields, the alerts' titles, texts and ids, and the balance
    figure carry canaries the projection must leave out."""
    def build(*a, **kw):
        out = real(*a, **kw)
        if isinstance(out, dict):
            out = dict(out)
            strip = dict(out.get("strip") or {}, session=C["strip"], tone=C["strip"])
            out["strip"] = strip
            out["alerts"] = [{"id": C["aid"], "level": "warn", "kind": "preflight", "title": C["atitle"],
                              "text": C["atext"], "do": None}]
            if isinstance(out.get("readouts"), dict):
                out["readouts"] = dict(out["readouts"], balance="{:,}".format(BALANCE_FIGURE))
        return out
    return build


def iso_first(svc):
    """The follower's current session's first line, as the `log` line writes it."""
    return service.iso_ms(svc.reader.state.session.get("start"))


def lines_of(folder):
    """{file name: [line objects]} of every recording in `folder`."""
    out = {}
    for p in sorted(Path(folder).glob("run-*.jsonl")):
        out[p.name] = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    return out


class RecCase(RoCase):
    def setUp(self):
        super().setUp()
        self.be = Live()
        self.be.masks[MTQ] = REST_MTQ
        be = self.be
        self.readers = []

        def factory(**kw):
            r = REAL_READER(backend_factory=lambda: be, settle_seconds=0.05, **kw)
            self.readers.append(r)
            return r
        p = mock.patch.object(ri, "RigReader", factory)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        for svc in self.services:
            svc._rec_stop()
            svc._rec_join(); getattr(svc.recorder, "join", lambda *a: True)(3.0)
        for r in self.readers:
            r.stop()
            r.join(2.0)
        super().tearDown()

    def svc(self, record=True, running=True, rig=True, stream=None, log=None, **kw):
        """A live service in this process: its own rig reader (over `Live`), the stream's stand-in, the
        game `running` with the process ids (GAME,). `log`: the log's bytes (RUN_A by default)."""
        s = settings(**kw)
        if record is not None:
            s["record"] = {"enabled": True} if record is True else record
        s["rig_input"] = {"enabled": bool(rig)}
        self.inst.write_log(RUN_A if log is None else log)
        self.stream = stream or Stream()
        self.probe = Probe(running)
        self.probe.game_pids = (GAME,)
        svc = Service(self.inst.data, self.inst.log, s, mode="live", probe=self.probe, names=lib.NAMES,
                      clock=Clock(time.time()), readouts=self.stream)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        return svc

    @property
    def folder(self):
        return Path(self.inst.data) / recorderlib.FOLDER

    def written(self, svc, cond, timeout=5.0):
        """Wait until the recordings on disk satisfy `cond(lines_of(folder))`."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            got = lines_of(self.folder) if self.folder.is_dir() else {}
            if cond(got):
                return got
            self.turn(svc)
            time.sleep(0.05)
        self.fail("the recording never got there: %s" % {k: [x["k"] for x in v][-12:] for k, v in got.items()})

    def settle_reader(self, svc):
        self.turn(svc)
        self.assertTrue(until(lambda: svc.riginput.running() and svc.riginput.status()["found"][MTQ]), "reader")
        time.sleep(0.2)                                # past the settle window
        self.turn(svc)

    def press(self, svc, *buttons, fg=GAME):
        self.be.fg = fg
        for b in buttons:
            self.be.masks[MTQ] = REST_MTQ | m(b)
            time.sleep(0.12)
            self.be.masks[MTQ] = REST_MTQ
            time.sleep(0.12)
        self.assertTrue(until(svc.riginput.pending, 2.0) or True)
        self.turn(svc)


# ---------------------------------------------------------------------------- the switch (done-when 4)

class TheSwitch(RecCase):
    def test_the_code_s_default_makes_nothing(self):
        svc = self.svc(record=None)
        self.settle_reader(svc)
        self.press(svc, 18)
        self.stream.r = readings()
        self.turn(svc, 3)
        svc.probe.on = False
        self.turn(svc, 3)
        self.assertIsNone(svc.recorder)
        self.assertFalse(self.folder.exists(), "no data/record folder with the code's default")
        self.assertIsNone(svc.riginput._sink, "no sink")
        self.assertIsNone(svc.riginput._classify, "no classify")
        self.assertIsNone(svc.riginput._say, "no say: the reader is made exactly as without the recorder")
        st = svc.status()["record"]
        self.assertEqual((st["enabled"], st["why_off"], st["open"], st["file"]),
                         (False, service.REC_OFF_WORDS, False, None))

    def test_off_reads_and_writes_no_closing_state(self):
        # T539 K1-R16: with the switch off, last.json is neither read nor written, whatever is on disk.
        self.folder.mkdir(parents=True)
        last = self.folder / "last.json"
        last.write_text('{"v": 1, "items": {}}', encoding="utf-8")
        before = last.stat().st_mtime_ns
        reads = []
        with mock.patch.object(recorderlib.Recorder, "_read_last", lambda s: reads.append(1) or ({}, None, None)):
            svc = self.svc(record={"enabled": False})
            self.stream.r = readings()
            self.turn(svc, 3)
        self.assertIsNone(svc.recorder)
        self.assertEqual(reads, [])
        self.assertEqual(sorted(os.listdir(self.folder)), ["last.json"])
        self.assertEqual(last.stat().st_mtime_ns, before)
        self.assertIsNone(svc.status()["record"]["closing_written"])

    def test_a_refused_block_is_off_with_its_words(self):
        words = "record.enabled in config.json is not true or false; a wrong value means off"
        svc = self.svc(record={"enabled": False, "refused": words})
        self.turn(svc, 3)
        self.assertIsNone(svc.recorder)
        self.assertFalse(self.folder.exists())
        self.assertEqual(svc.status()["record"]["why_off"], words)
        self.assertIn("recorder: off (%s)" % words, svc.paths.log.read_text(encoding="utf-8"))

    def test_off_in_the_live_config_closes_within_2_s_and_on_opens_one(self):
        svc = self.svc()
        self.settle_reader(svc)
        self.assertTrue(svc.status()["record"]["open"] or until(lambda: svc.status()["record"]["open"]))
        self.assertIs(svc.riginput._sink.__func__, Service._rec_sink)
        cfg = Path(self.inst.data) / config.CONFIG_NAME
        cfg.write_text(json.dumps({"record": {"enabled": False}}), encoding="utf-8")
        t0 = time.monotonic()
        while svc.status()["record"]["open"] and time.monotonic() - t0 < 2.0:
            svc.tick()
            time.sleep(min(0.2, svc._next_wait()))
        self.assertFalse(svc.status()["record"]["open"], "closed within 2 s")
        got = lines_of(self.folder)
        self.assertEqual(len(got), 1)
        self.assertEqual(list(got.values())[0][-1]["why"], "switched off")
        self.assertIsNone(svc.riginput._sink, "the reader made again without the sink")
        self.assertIsNone(svc.riginput._say, "... and without say")
        self.assertIn("record.enabled is false", svc.status()["record"]["why_off"])
        self.assertNotIn("a restart is needed", svc.paths.log.read_text(encoding="utf-8"))
        time.sleep(0.02)                               # a new signature for the file
        cfg.write_text(json.dumps({"record": {"enabled": True}}), encoding="utf-8")
        t0 = time.monotonic()
        while not svc.status()["record"]["open"] and time.monotonic() - t0 < 2.0:
            svc.tick()
            time.sleep(0.2)
        self.assertTrue(svc.status()["record"]["open"], "opened while the game runs")
        self.assertIsNotNone(svc.riginput._sink)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        names = sorted(lines_of(self.folder))
        self.assertEqual(len(names), 2)
        self.assertEqual(lines_of(self.folder)[names[1]][0]["why"], "switched on")


# ---------------------------------------------------------------------------- one run, then the next (2)

class Runs(RecCase):
    def test_a_run_its_tail_and_the_next_with_every_service_kind(self):
        with mock.patch.object(recorderlib, "RECORD_TAIL_SECONDS", 0.3), \
                mock.patch.object(recorderlib, "RECORD_SYNC_SECONDS", 0.2), \
                mock.patch.object(recorderlib, "RECORD_WRITE_SECONDS", 0.1):
            svc = self.svc()
            self.stream.model = rd.model("pilot")
            self.stream.r = readings()
            self.settle_reader(svc)
            self.press(svc, 19, 18)                    # Scan, then Missile
            self.stream.r = readings(gear="RETRACTING", speed_mps=40.0)
            self.stream.model = rd.model("pilot", master="NAV")
            self.turn(svc, 2)
            self.stream.model = rd.model("pilot", cls="ANVL_Liberator")     # a ship change: a reset
            self.turn(svc, 2)
            svc.term_on = True                         # the route's own gate (the terminal itself is idle)
            svc._terminal_in(types.SimpleNamespace(json={"seq": 0, "d": "ab" + C["term"] + "é\U0001F600"}))
            svc._rec_keys_due = svc.mono() - 1
            self.turn(svc)
            svc.probe.on = False
            self.stream.r = readings(gear="DEPLOYED")      # a snapshot after the game: not for the tail
            got = self.written(svc, lambda g: len(g) == 1 and g[next(iter(g))][-1]["k"] == "end")
            first = list(got.values())[0]
            self.assertEqual(first[-1]["why"], "tail over")
            svc.probe.on = True
            self.turn(svc, 2)
            svc._rec_stop()
            self.assertTrue(svc.recorder.join(3.0))
        got = lines_of(self.folder)
        self.assertEqual(len(got), 2, "the next run opens another file")
        a, b = (got[k] for k in sorted(got))
        kinds = {x["k"] for x in a}
        for k in ("head", "end", "svc", "log", "sync", "found", "held", "btn", "rule", "master", "reset", "tel", "page"):
            self.assertIn(k, kinds, k)
        self.assertEqual(a[0]["why"], "service started")
        self.assertEqual((a[0]["rig"], a[0]["tel"]), ("on", "on"))
        self.assertEqual(b[0]["why"], "game appeared")
        self.assertEqual(b[-1]["why"], "service stopped")
        svcw = [x["what"] for x in a if x["k"] == "svc"]
        for w in ("service started", "game gone", "rig", "stream", "keys"):
            self.assertIn(w, svcw, w)
        self.assertEqual(svcw[0], "service started", "the service started with the game running")
        self.assertEqual([x["what"] for x in b if x["k"] == "svc"][0], "game appeared")
        self.assertEqual([x["fg"] for x in a if x["k"] == "svc" and x["what"] == "service started"], ["none"])
        keys = [x for x in a if x["k"] == "svc" and x["what"] == "keys"]
        self.assertEqual([(x["n"], x["non_ascii"], x["astral"]) for x in keys], [(4 + len(C["term"]), 2, 1)])
        seqs = {x["seq"] for x in a if x["k"] == "btn"}
        rules = [x for x in a if x["k"] == "rule"]
        self.assertEqual(len(rules), 2)
        for x in rules:
            self.assertIn(x["seq"], seqs, "each rule line's seq is a btn line's")
            self.assertEqual(x["take"], "in")
        self.assertEqual([x["op"] for x in rules], [[None, "SCN"], ["SCN", "MSL"]])
        self.assertEqual([x["master"] for x in a if x["k"] == "master"][:1], ["SCM"])
        self.assertIn("seat", [x["why"] for x in a if x["k"] == "reset"])
        self.assertEqual([x["why"] for x in a if x["k"] == "reset"].count("game gone"), 1,
                         "the game gone resets the tracker once: not a reset line each turn through the tail")
        self.assertTrue(any(x["k"] == "tel" and x.get("r", {}).get("gear") == "RETRACTING" for x in a))
        page = [x for x in a if x["k"] == "page"]
        self.assertTrue(page[0].get("full"))
        self.assertTrue(any("clients" in x for x in page))
        bands = [x["band"] for x in page if isinstance(x.get("band"), dict)]
        self.assertTrue(bands, "the band drawn, recorded")
        self.assertEqual(set(bands[0]), recorderlib.BAND_KEYS, "the band whole, every cell")
        self.assertEqual(bands[0]["power"], BAND_POWER)
        tail = a[[i for i, x in enumerate(a) if x["k"] == "svc" and x["what"] == "game gone"][0]:]
        self.assertFalse({x["k"] for x in tail} & {"tel", "rule", "btn"}, "only life-cycle and page lines in the tail")
        st = svc.status()["record"]
        self.assertEqual((st["errors"], st["refused"], st["dropped"]), (0, 0, 0),
                         "nothing the service emits is refused by the writer's rules")

    def test_a_run_s_log_line_names_its_own_session_never_the_last_run_s(self):
        """T278, fault A [seen, the recordings of 2026-12-04]: at "game appeared" the log still holds the last
        run's session until the game empties it; a `log` line of that session in this run's recording made
        the reader merge the wrong log. Only a session the follower starts after the game appeared is
        this run's."""
        old_first = FIRST[1:25].decode()                            # RUN_A's first line: the last run's session
        new_log = RUN_A.replace(FIRST, FIRST.replace(b"2026-11-26T23:11:20.067Z", b"2026-11-27T01:02:03.456Z"), 1)
        svc = self.svc(running=False)                               # the service started between two runs
        self.assertEqual(iso_first(svc), old_first, "the follower holds the last run's session")
        svc.probe.on = True
        self.turn(svc, 3)                                           # the game appeared; its log not yet emptied
        self.inst.write_log(new_log)                                # the game starts its own log
        self.turn(svc, 3)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        got = lines_of(self.folder)
        self.assertEqual(len(got), 1)
        rec = list(got.values())[0]
        self.assertEqual(rec[0]["why"], "game appeared")
        self.assertEqual([x["first"] for x in rec if x["k"] == "log"], ["2026-11-27T01:02:03.456Z"])

    def test_a_switch_on_later_in_the_run_passes_over_the_last_run_s_session_too(self):
        """T299 (review T289, A1b): the base is taken at "game appeared" whether or not the switch is on, so
        a recording a switch-on opens later in the same run, before the game empties its log, still passes
        over the last run's session."""
        new_log = RUN_A.replace(FIRST, FIRST.replace(b"2026-11-26T23:11:20.067Z", b"2026-11-27T01:02:03.456Z"), 1)
        svc = self.svc(record={"enabled": False}, running=False)
        svc.probe.on = True
        self.turn(svc, 3)                                           # the game appeared with the switch off
        self.assertFalse(lines_of(self.folder), "nothing recorded while off")
        svc._rec_take_switch({"record": {"enabled": True}})          # on, the game's log not yet emptied
        self.turn(svc, 3)
        self.inst.write_log(new_log)                                # the game starts its own log
        self.turn(svc, 3)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        got = lines_of(self.folder)
        self.assertEqual(len(got), 1)
        rec = list(got.values())[0]
        self.assertEqual(rec[0]["why"], "switched on")
        self.assertEqual([x["first"] for x in rec if x["k"] == "log"], ["2026-11-27T01:02:03.456Z"])

    def test_a_service_started_with_the_game_running_logs_the_session_it_reads(self):
        """T278: with no appearance seen (the service started mid-run), the log read from the top is this
        run's, as before."""
        svc = self.svc()
        self.turn(svc, 2)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        rec = list(lines_of(self.folder).values())[0]
        self.assertEqual(rec[0]["why"], "service started")
        self.assertEqual([x["first"] for x in rec if x["k"] == "log"], [FIRST[1:25].decode()])

    def test_a_press_with_another_window_in_front_is_out(self):
        svc = self.svc()
        self.settle_reader(svc)
        self.press(svc, 19, fg=OTHER)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        a = list(lines_of(self.folder).values())[0]
        self.assertEqual([x["take"] for x in a if x["k"] == "rule"], ["out"])
        self.assertEqual({x["fg"] for x in a if x["k"] == "btn"}, {"other"})


# ---------------------------------------------------------------------------- privacy (3) and status (5)

class Privacy(RecCase):
    def test_no_canary_balance_pid_title_or_alert_id_anywhere(self):
        with mock.patch.object(boardlib, "build", with_canaries(boardlib.build)):
            svc = self.svc()
            self.stream.model = rd.model("pilot")
            self.stream.r = readings()
            # T539: the `other` tree, a canary in each text shape: a text, an upper-case word, a text in
            # a list of messages, a text as a key; its numbers and flags are kept.
            self.stream.other = {"actor": {"note": C["other"], "word": C["handle"].upper(), "heart_rate": 71.5},
                                 "comms": {"messages": [{"text": C["shard"], "n": 2}]},
                                 "map": {C["vname"]: {"x": 1}}}
            self.settle_reader(svc)
            self.press(svc, 19)
            svc._rec_keys_in(C["term"])
            svc._rec_event("window opened", {"title": C["wintitle"], "why": "game"})   # a title is never written
            svc._rec_keys_due = svc.mono() - 1
            svc._dirty = True
            self.turn(svc, 2)
            st = json.dumps(svc.status())
            svc._rec_stop()
            self.assertTrue(svc.recorder.join(3.0))
        text = "".join(p.read_text(encoding="utf-8") for p in self.folder.glob("*"))
        text_all = text + st + svc.paths.log.read_text(encoding="utf-8")
        state = Path(self.inst.data) / "state.json"
        if state.exists():
            text_all += state.read_text(encoding="utf-8")
        for k, v in C.items():
            self.assertNotIn(v, text_all, k)
        # T539 (K1-R5's exception): the figure is in the recording and in last.json now, as a value,
        # and still never in `status`, the service's log or state.json.
        not_recorded = text_all[len(text):]
        for v in (str(BALANCE_FIGURE), "{:,}".format(BALANCE_FIGURE)):
            self.assertNotIn(v, not_recorded)
        tel0 = next(x for x in list(lines_of(self.folder).values())[0] if x["k"] == "tel")
        self.assertEqual(tel0["r"]["balance_auec"], BALANCE_FIGURE)
        self.assertEqual((tel0["r"]["o.actor.heart_rate"], tel0["r"]["o.comms.messages[0].n"]), (71.5, 2))
        self.assertEqual(json.loads((self.folder / "last.json").read_text(encoding="utf-8"))
                         ["items"]["balance_auec"]["v"], BALANCE_FIGURE)
        self.assertIsNone(re.search(r"(?<![0-9])(%d|%d)(?![0-9])" % (GAME, OTHER), text), "no process id")
        a = list(lines_of(self.folder).values())[0]
        pages = [x for x in a if x["k"] == "page"]
        self.assertIn(["preflight:warn"], [x.get("alerts") for x in pages])
        self.assertIn(True, [x.get("balance") for x in pages], "the balance as a bool")
        opened = [x for x in a if x["k"] == "svc" and x["what"] == "window opened"]
        self.assertEqual(opened[0].get("why"), "game", "a mark's own word is kept")
        st = svc.status()["record"]
        self.assertEqual((st["refused"], st["errors"]), (1, 0),
                         "the title refused and counted as refused (a filter working), not as an error")

    def test_status_record_has_the_design_s_keys(self):
        svc = self.svc()
        self.turn(svc)
        st = svc.status()["record"]
        self.assertEqual(set(st), {"enabled", "why_off", "open", "file", "lines", "bytes", "dropped", "errors",
                                   "refused", "wakeups", "closing_written"})
        self.assertTrue(st["enabled"])
        self.assertTrue(st["open"])
        self.assertNotIn(os.path.expanduser("~"), json.dumps(st))
        self.settle_reader(svc)
        rig = svc.status()["rig_input"]["record"]          # the reader's own words (T239 item 3), shown with the sink
        self.assertEqual(set(rig), {MTQ, AB6, "errors"})
        self.assertNotIn("record", self.svc_off_rig_status())

    def svc_off_rig_status(self):
        svc = self.svc(record=None)
        self.settle_reader(svc)
        return svc.status()["rig_input"]


# ---------------------------------------------------------------------------- a stalled disk (6)

class AStalledWriter(RecCase):
    def test_the_loop_turns_and_the_stop_is_bounded(self):
        gate = threading.Event()
        real_open = recorderlib._os_open

        def stalled(path, *a, **kw):
            if "run-" in str(path):
                gate.wait(30)
            return real_open(path, *a, **kw)
        self.addCleanup(gate.set)
        with mock.patch.object(recorderlib, "_os_open", stalled):
            svc = self.svc()
            t, out = run_in_thread(svc)
            self.assertTrue(until(lambda: svc.server is not None and svc.publishes > 0, 10))
            p0 = svc.publishes
            for i in range(4):
                svc.stream_r = None
                self.stream.r = readings(speed_mps=float(10 + i * 5))
                self.stream.model = rd.model("pilot", speed=100 + i)
                time.sleep(0.6)
            self.assertGreater(svc.publishes, p0, "the page's messages keep coming")
            self.assertTrue(svc.loop_age() < 2.0)
            t0 = time.monotonic()
            svc.request_stop()
            t.join(recorderlib.RECORD_JOIN_SECONDS + 5)
            took = time.monotonic() - t0
        self.assertFalse(t.is_alive())
        self.assertLess(took, recorderlib.RECORD_JOIN_SECONDS + 1.0)
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertEqual(log.count("the recorder's writer did not end within"), 1, log[-3000:])


# ---------------------------------------------------------------------------- the marks (7)

class Marks(RecCase):
    def test_each_mark_comes_from_the_code_path_that_makes_it(self):
        """Done-when 7 through the real paths (review T259, m01 to m07): the window's owned launch, a close
        held by the terminal, then asked, then seen done; the launcher watch's post; the terminal switched,
        its program started and ended (a made-up Session's run, through the session's own callbacks); and,
        with the window this service opened in front, a press's foreground word "dash"."""
        svc = self.svc()
        self.turn(svc)
        self.assertIs(svc.gamewin._on_event.__func__, Service._rec_event)
        self.assertIs(svc.after_quit._on_event.__func__, Service._rec_event)
        self.assertIs(svc.terminal._on_event.__func__, Service._rec_event)
        gw = svc.gamewin
        gw.monitors = lambda: []
        owned = {"outcome": "opened", "owned": True, "pid": BROWSER, "created": 50.0, "name": "msedge.exe",
                 "pages": 0, "text": "", "ticket": False}
        with mock.patch.object(windowlib, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(windowlib, "profile_dir", return_value=Path("C:/b/no-such-profile")), \
                mock.patch.object(windowlib, "open_window", return_value=owned):
            gw._open_for_game_inner(False)              # the opener: "window opened"
        self.assertEqual(gw._own["pid"], BROWSER)
        self.settle_reader(svc)                        # the turn takes the window's process id for classify
        self.assertEqual(svc._rec_classify(BROWSER), "dash")
        self.press(svc, 19, fg=BROWSER)
        table = [(BROWSER, "msedge.exe", 50.0)]
        with gw._lk:
            gw._game = False
            gw._close_due = gw.mono() - 1
        gw.hold = lambda: True                         # the terminal in use: the due close waits
        with mock.patch.object(winutil, "process_table", side_effect=lambda: list(table)), \
                mock.patch.object(winutil, "close_windows", return_value=1) as close:
            gw.tick()                                  # "window close held"
            self.assertEqual(close.call_count, 0)
            gw.hold = lambda: False
            with gw._lk:
                gw._close_due = gw.mono() - 1
            gw.tick()                                  # "window close asked"
            self.assertEqual(close.call_count, 1)
            table.clear()                              # the browser has gone
            with gw._lk:
                gw._check_due = gw.mono() - 1
            gw.tick()                                  # the look after the close: "window closed"
        self.assertIsNone(gw._own)
        lw = svc.after_quit
        lw.post = True
        lw.look = lambda launcher, game: {"game_pids": [], "launcher_pids": [5], "foreground": True,
                                          "windows": [{"foreground": True, "minimized": False, "hwnd": 7}]}
        with mock.patch.object(lw, "GAME_GONE_SECONDS", 0.0), \
                mock.patch.object(winutil, "close_launcher_window", return_value=(True, "posted")) as post:
            lw._watch_loop(1, lw.wall(), 0.0, threading.Event())   # the watch's own loop: "launcher post"
        self.assertEqual(post.call_count, 1)
        with gw._lk:
            gw._launcher_exited()                      # the launcher's exit, as its look takes it: "launcher gone"
        # The terminal: switched on, its program started through its own launch and ended through the
        # session's on_exit, the job empty by the session's last figures.
        t = svc.terminal
        FakeSession.how, FakeSession.made = "early", []
        t.session_class = FakeSession
        t.settings.update(program=PYTHON, brief=None)
        t.begin()
        self.addCleanup(t.close)
        if not t.enabled:
            t.switch(True)
        t.switch(False)                                # "terminal off"
        t.switch(True)                                 # "terminal on"
        t.start(False)
        self.assertTrue(until(lambda: FakeSession.made and t.status_object()["state"] == "running", 5.0), "started")
        run = FakeSession.made[-1]
        run.stats = lambda: {"processes": 0}
        run.on_exit(0, 3.0)
        self.assertTrue(until(lambda: t.status_object()["state"] != "running", 5.0), "ended")
        svc.term_on = True
        svc._terminal_in(types.SimpleNamespace(json={"seq": 1, "d": "xyz"}))   # typed, then the close at once
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        a = list(lines_of(self.folder).values())[0]
        svcs = {}
        for x in a:
            if x["k"] == "svc":
                svcs.setdefault(x["what"], x)
        for w in ("window opened", "window close held", "window close asked", "window closed", "launcher post",
                  "launcher gone", "terminal off", "terminal on", "terminal started", "terminal ended", "service stopped"):
            self.assertIn(w, svcs, w)
        self.assertEqual({k: svcs["window close asked"][k] for k in ("why", "windows")}, {"why": "game", "windows": 1})
        self.assertIsInstance(svcs["window closed"]["after_s"], float)
        self.assertEqual(svcs["terminal started"]["resume"], False)
        self.assertEqual((svcs["terminal ended"]["code"], svcs["terminal ended"]["job_empty"]), (0, True))
        self.assertEqual([x["fg"] for x in a if x["k"] == "btn"][-2:], ["dash", "dash"],
                         "a press with the service's own window in front")
        keys = [(x["n"], x["non_ascii"], x["astral"]) for x in a if x["k"] == "svc" and x["what"] == "keys"]
        self.assertEqual(keys, [(3, 0, 0)], "keys typed before the close are counted at the close")
        self.assertEqual(svc.status()["record"]["errors"], 0)

    def test_an_on_event_that_raises_changes_nothing(self):
        def boom(what, fields):
            raise RuntimeError("x")
        w = windowlib.GameWindow(settings(), live=False, port=lambda: 0, pages=lambda: 0, log=mock.Mock(),
                                 on_event=boom)
        w._event("window opened")
        with w._lk:
            w._launcher_exited()
        self.assertEqual(w.event_errors, 2)
        lw = windowlib.LauncherWatch(settings(), live=False, log=mock.Mock(), launcher="a.exe", game="b.exe",
                                     on_event=boom)
        lw._event("launcher post")
        self.assertEqual(lw.event_errors, 1)
        svc = self.svc(record=None)
        t = svc.terminal
        t._on_event = boom
        before = t.status_object()
        t._exited(mock.Mock(), 0, 1.0)                  # not the current run: nothing changes
        self.assertEqual(t.event_errors, 1)
        self.assertEqual(t.status_object(), before)


# ---------------------------------------------------------------------------- the readings: vtol (T262's L1)

class Readings(RecCase):
    def test_the_tel_line_carries_the_snapshot_s_withheld_vtol(self):
        """The decoder files `vtol` under the snapshot's `withheld` part (the page never shows it): the
        `tel` line carries it beside the readings, and a snapshot without one gives a line without it.
        The stream reader's own dicts are never changed."""
        svc = self.svc()
        r0 = self.stream.r = readings()                # no VTOL reading withheld
        self.turn(svc)
        r1 = self.stream.r = readings(gear="RETRACTED")
        self.stream.withheld = {"vtol": "RETRACTED"}
        self.turn(svc)
        r2 = self.stream.r = readings(gear="RETRACTED")
        self.stream.withheld = {"vtol": "DEPLOYED"}
        self.turn(svc)
        self.stream.r = readings(gear="RETRACTED")     # the reading gone again
        self.stream.withheld = {}
        self.turn(svc)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        tels = [x["r"] for x in list(lines_of(self.folder).values())[0] if x["k"] == "tel"]
        self.assertNotIn("vtol", tels[0], "a snapshot without a withheld vtol: a line without it")
        self.assertEqual(tels[1].get("vtol"), "RETRACTED")
        self.assertEqual(tels[2], {"vtol": "DEPLOYED"})
        self.assertEqual(tels[3], {"vtol": None}, "the reading gone: the writer's own word for a removed key")
        for r in (r0, r1, r2):
            self.assertNotIn("vtol", r, "the reader's readings dict is never changed")

    def test_readings_gives_none_with_the_gate_shut_or_no_snapshot(self):
        s = Stream()
        self.assertEqual(s.readings(), (None, None, None), "no snapshot")
        s.r, s.withheld = readings(), {"vtol": "DEPLOYED"}
        self.assertEqual(s.readings(), (s.r, "DEPLOYED", None))
        self.assertIs(s.readings()[0], s.r, "the reader's own dict, so a new snapshot is told by identity")
        s.other = {"a": {"b": 1}}
        self.assertIs(s.readings()[2], s.other, "the snapshot's own `other`, handed over read only")
        s.other = "x"
        self.assertIsNone(s.readings()[2], "an `other` that is not a dict is none")
        s._on = False
        self.assertEqual(s.readings(), (None, None, None), "the gate shut")


# ---------------------------------------------------------------------------- the other rules (review T259)

class OtherRules(RecCase):
    def test_a_setting_changed_through_the_pop_up_is_a_mark(self):
        Path(self.inst.data).mkdir(parents=True, exist_ok=True)
        (Path(self.inst.data) / config.CONFIG_NAME).write_text(json.dumps({"record": {"enabled": True}}),
                                                                encoding="utf-8")
        svc = self.svc()
        self.turn(svc)
        code, body = svc._api_settings(types.SimpleNamespace(json={"key": "page.orientation", "value": "portrait"}))
        self.assertEqual(code, 200, body)
        self.turn(svc)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        a = list(lines_of(self.folder).values())[0]
        self.assertEqual([(x["key"], x["value"]) for x in a if x["k"] == "svc" and x["what"] == "setting"],
                         [("page.orientation", "portrait")])

    def test_the_actions_list_s_start_up_time_is_one_mark(self):
        svc = self.svc()
        self.turn(svc)
        real = svc._actions
        svc._actions = types.SimpleNamespace(outcome={"took_ms": 12})   # the step's outcome, once it has one
        try:
            self.turn(svc, 3)
        finally:
            svc._actions = real
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        a = list(lines_of(self.folder).values())[0]
        self.assertEqual([x["took_ms"] for x in a if x["k"] == "svc" and x["what"] == "actions"], [12])

    def test_a_recording_asked_for_turns_the_loop_at_least_once_a_second(self):
        svc = self.svc()
        self.turn(svc)
        svc.probe.on = False                           # the game gone: the recording in its tail
        self.turn(svc, 2)
        self.assertIs(svc.game_running, False)
        self.assertTrue(svc._rec_asked)
        svc.settings["process_check_seconds"] = 30.0   # without the recorder, the loop would sleep until the next look
        svc._next_probe = svc.mono() + 30.0
        with mock.patch.object(svc, "_rec_asked", False):
            idle = svc._next_wait()
        self.assertGreater(idle, service.REC_LOOK_SECONDS, "the test's own premise")
        self.assertLessEqual(svc._next_wait(), service.REC_LOOK_SECONDS)

    def test_a_mark_that_fails_is_an_error_never_raised(self):
        class Fields(dict):
            def items(self):
                raise RuntimeError("x")
        svc = self.svc()
        self.turn(svc)
        svc._rec_event("window opened", Fields(n=1))  # from another thread: never reaches its caller
        st = svc.status()["record"]
        self.assertEqual((st["errors"], st["refused"]), (1, 0))

    def test_a_replay_never_takes_the_switch(self):
        self.inst.write_log(RUN_A)
        svc = Service(self.inst.data, self.inst.log, settings(record={"enabled": True}), mode="replay",
                      probe=Probe(False), names=lib.NAMES)
        self.services.append(svc)
        self.assertEqual(svc._rec_status()["why_off"], "a replay")
        svc._rec_take_switch({"record": {"enabled": True}})   # the replay's config.json, read live
        self.assertFalse(svc._rec_on)
        self.assertIsNone(svc.recorder)
        self.assertEqual(svc._rec_status()["why_off"], "a replay")

    def test_the_start_sweeps_the_record_folder(self):
        self.folder.mkdir(parents=True)
        stale = self.folder / ".scdash-tmp-999999999-0badf00d-run.jsonl.tmp"   # a dead writer's half file
        stale.write_text("half", encoding="utf-8")
        kept = self.folder / "keep.txt"
        kept.write_text("x", encoding="utf-8")
        svc = self.svc(record=None)
        t, out = run_in_thread(svc)
        try:
            self.assertTrue(until(lambda: service.read_json(svc.paths.run), 10))
            self.assertFalse(stale.exists(), "a dead writer's temporary file is swept")
            self.assertTrue(kept.exists())
        finally:
            svc.request_stop()
            t.join(15)


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------- stage RC1: the projection's new keys

from scdash import events as eventslib, pickgroups, pipeline, timeline  # noqa: E402
from scdash.state import State  # noqa: E402
import test_wiring as tw  # noqa: E402

NAMES_RC1 = timeline.load_names()


def boards_of(sample, stop, views, user=None, tally=None, extra=()):
    """{view: board.build's board} over an invented state: `sample`'s events up to the first `stop`
    kind (all of them with None), `extra` events after, `tally` set by hand, each view picked."""
    r = pipeline.read_whole(lib.sample_path(sample), NAMES_RC1)
    st = State(NAMES_RC1)
    t = None
    for ev in r.events:
        st.apply(ev)
        t = ev.t
        if ev.kind == stop:
            break
    for ev in extra:
        st.apply(ev(st, t))
    if tally:
        st.tally.update(tally)
    out = {}
    for v in views:
        u = dict(user or {}, view=boardlib.pick(st, None, v, now=t))
        b = boardlib.build(st, None, u, t)
        assert b["view"]["name"] == v, (v, b["view"])
        out[v] = b
    return out, st


def keys(b):
    return {k: v for k, v in service.page_projection(b).items() if k in RC1_KEYS}


RC1_KEYS = ("held", "pinned", "obj", "ended", "tally", "brief", "site", "manifest", "trades", "bought", "cards")
NULLS = dict.fromkeys(RC1_KEYS)


class ProjectionKeys(unittest.TestCase):
    """Each key of the projection (stage RC1, ruling U126): a board `board.build` made from an invented state gives
    the value worked out by hand, and a board without the key's source gives null. `site` and `cards`
    over hand-made models: no on-foot brief row is in the test tables, and the Crafting view (stage
    AC2a) is not built on this tree."""

    def test_eleven_keys_more_than_the_sixteen(self):
        # and part R's `run` (whether a plan run is current, for check K6: test_recordcheck_k.RunKey) and plan T1127's
        # `guild` (test_guildjobs)
        self.assertEqual(set(RC1_KEYS) | {"run", "guild"}, recorderlib.PAGE_KEYS - {
            "view", "auto", "rule", "picked", "state", "where", "ship", "mode", "master", "op", "stale",
            "verified", "balance", "band", "alerts", "clients", "scan"})
        from scdash import views
        self.assertEqual(set(recorderlib.ENDED_WORDS), set(views.END_WORDS.values()))

    def test_a_courier_held_on_now_cargo_and_the_tracker(self):
        # courier.log: one courier contract, two objectives (a pickup, a drop-off); at the pickup's
        # completion one is done of two, the contract is held, nothing pinned, nothing bought
        bs, _ = boards_of("courier.log", "objective_complete", ("now", "cargo", "contracts", "combat"))
        self.assertEqual(keys(bs["now"]), dict(NULLS, held=1, pinned=False, obj=[1, 2]))
        self.assertEqual(keys(bs["contracts"]), dict(NULLS, held=1, pinned=False, obj=[1, 2]))
        # Cargo: its brief is drawn; the manifest has 1 contract, 2 stops, 1 done, 0 without stops; no
        # trades, so no open buy
        self.assertEqual(keys(bs["cargo"]), dict(NULLS, held=1, pinned=False, obj=[1, 2], brief=True,
                                                 manifest=[1, 2, 1, 0], bought=False))
        # Combat shows no hauling contract: no block, its brief key null (false), its tally null on foot
        self.assertEqual(keys(bs["combat"]), dict(NULLS, brief=False))

    def test_pinned_on_the_tracker_and_on_cargo(self):
        r = pipeline.read_whole(lib.sample_path("courier.log"), NAMES_RC1)
        st = State(NAMES_RC1)
        for ev in r.events:
            st.apply(ev)
            if ev.kind == "objective_complete":
                break
        mid = next(c["mission_id"] for c in st.contracts.values() if c["status"] == "active")
        for v in ("contracts", "cargo"):
            u = {"picks": {"pin": pickgroups.pin_record(st, mid, ev.t)}, "view": boardlib.pick(st, None, v, now=ev.t)}
            self.assertIs(keys(boardlib.build(st, None, u, ev.t))["pinned"], True, v)

    def test_ended_on_the_tracker_alone(self):
        bs, _ = boards_of("courier.log", None, ("contracts", "now"))
        self.assertEqual(keys(bs["contracts"]), dict(NULLS, held=0, ended="Complete"))
        self.assertEqual(keys(bs["now"]), NULLS)

    def test_combat_s_tally_in_a_pilot_seat(self):
        bs, _ = boards_of("run_a.log", "quantum_arrived", ("combat", "now"),
                          tally={"destroyed": 2, "crippled": 1, "lost": 3})
        self.assertEqual(keys(bs["combat"]), dict(NULLS, tally=[2, 1, 3], brief=False))
        self.assertEqual(keys(bs["now"])["tally"], None)

    def test_trades_and_an_open_buy_on_cargo(self):
        buy = lambda st, t: eventslib.CommodityBuy(st.session["id"], 10 ** 9, t + 1, "SCShop_Test",
                                                   "00000000-1111-2222-3333-444444444444", 1200.0, "3200.000000 cSCU")
        bs, _ = boards_of("courier.log", None, ("cargo", "now"), extra=(buy,))
        self.assertEqual(keys(bs["cargo"]), dict(NULLS, brief=False, trades=1, bought=True))
        self.assertEqual((keys(bs["now"])["trades"], keys(bs["now"])["bought"]), (None, None))

    def test_site_and_cards_over_hand_made_models(self):
        site = {"where": "Indoors", "own": "No people of the site's own", "candidates": "3 sites", "where_tone": "warn"}
        combat = {"view": "combat", "tally": None, "contract": None, "brief": {"site": site}}
        self.assertEqual(service.contract_projection(combat)["site"], ["Indoors", "No people of the site's own", "3 sites"])
        block = {"of": 2, "pinned": True, "progress": {"done": 0, "open": 3, "failed": 1}, "brief": {"site": dict(site, own=None)}}
        self.assertEqual(service.contract_projection({"view": "mission", "contract": block}),
                         dict(NULLS, held=2, pinned=True, obj=[0, 4], site=["Indoors", "3 sites"]))
        tracker = {"view": "contracts", "held": [block, dict(block, pinned=False)], "more_held": 3, "ended": {"rows": [{"end": "SECRET"}]}}
        self.assertEqual(service.contract_projection(tracker),
                         dict(NULLS, held=5, pinned=True, obj=[0, 4], site=["Indoors", "3 sites"]))
        crafting = {"view": "crafting", "cards": [{"name": "Example Drive"}, {"name": "Example Gun"}], "more": 3}
        self.assertEqual(service.contract_projection(crafting), dict(NULLS, cards=5))
        self.assertEqual(service.contract_projection({"view": "crafting", "cards": []}), dict(NULLS, cards=0))
        self.assertEqual(service.contract_projection({"view": "now", "cards": [1], "more": 1}), NULLS)

    def test_no_model_and_bad_shapes_give_null(self):
        self.assertEqual(service.contract_projection(None), NULLS)
        self.assertEqual(keys({"model": {"view": "now", "unavailable": True}}), NULLS)
        bad = {"view": "cargo", "contract": {"of": "2", "pinned": "yes", "progress": {"done": True, "open": 1, "failed": 0}},
               "tally": {"destroyed": 1.5, "crippled": 0, "lost": 0}, "brief": "drawn",
               "manifest": {"contracts": 1, "places": "x", "no_stops": 0}, "trades": {"rows": None, "more": 1}}
        self.assertEqual(service.contract_projection(bad), dict(NULLS, bought=False))


# ---------------------------------------------------------------------------- stage RC1: the pin's mark, nothing private

MID_RC1 = "e0000099-0000-4000-8000-000000000099"
PRIVATE_RC1 = {"title": "CANARYTITLE HAUL RUN", "mission id": MID_RC1, "amount": "73915", "place": "Canaryplace Depot",
               "handle": "CanaryHandle_Z9", "player id": "987654321012"}


def _notice(stamp, text, n, objective=""):
    return ('<2026-11-27T00:%s.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "%s: " [%d] to queue. '
            'New queue size: 1, MissionId: [%s], ObjectiveId: [%s] [Team_CoreGameplayFeatures][Missions][Comms]\n'
            % (stamp, text, n, MID_RC1, objective)).encode()


def rc1_log():
    """RUN_A to just before its disconnect, then an invented contract: accepted, an objective naming
    a place (the first part); its award and its <EndMission> line with a handle and a player id (the
    second)."""
    lines = RUN_A.splitlines(keepends=True)
    head = b"".join(lines[:-4])
    first = (_notice("35:00", "Contract Accepted:  %s" % PRIVATE_RC1["title"], 90)
             + _notice("35:01", "New Objective: Deliver Cargo To %s" % PRIVATE_RC1["place"], 91, "dropoff_%s_0" % MID_RC1))
    second = (_notice("36:00", "Awarded %s aUEC" % PRIVATE_RC1["amount"], 92)
              + ("<2026-11-27T00:36:01.000Z> [Notice] <EndMission> Ending mission for player. MissionId[%s] Player[%s] "
                 "PlayerId[%s] CompletionType[Complete] Reason[Mission Ended] [Team_MissionFeatures][Missions]\n"
                 % (MID_RC1, PRIVATE_RC1["handle"], PRIVATE_RC1["player id"])).encode())
    return head + first, second


class PinMarkAndPrivacy(RecCase):
    """Ruling U127: setting and clearing a pin writes the `svc` words "pin set" and "pin cleared", each
    with no field; the projection takes only counts, bools and the board's own words: over a recording made
    from a log holding a contract's title, its mission id,
    an amount, a place and an <EndMission> line's handle and player id, none of those texts is in the
    recording (its bytes searched), while the new keys are written (held, pinned)."""

    def test_the_pin_marks_and_nothing_private(self):
        first, second = rc1_log()
        svc = self.svc(log=first)
        self.turn(svc, 2)
        self.assertEqual(svc._api_picks_pin(tw.Req({"mission": MID_RC1}))[0], 200)
        self.turn(svc, 2)
        self.assertEqual(svc._api_picks_pin(tw.Req({"mission": None}))[0], 200)
        self.turn(svc, 2)
        self.inst.write_log(second, mode="ab")
        self.drain(svc)
        self.turn(svc, 2)
        svc._rec_stop()
        self.assertTrue(svc.recorder.join(3.0))
        raw = b"".join(p.read_bytes() for p in self.folder.glob("*"))
        for what, text in PRIVATE_RC1.items():
            self.assertNotIn(text.encode(), raw, what)
        a = list(lines_of(self.folder).values())[0]
        marks = [x for x in a if x["k"] == "svc" and x["what"] in ("pin set", "pin cleared")]
        self.assertEqual([x["what"] for x in marks], ["pin set", "pin cleared"])
        for x in marks:
            self.assertEqual(set(x), {"t", "m", "k", "what"}, "no field: never the mission id")
        pages = [x for x in a if x["k"] == "page"]
        self.assertIn(1, [x.get("held") for x in pages], "the contract held")
        held_at = [x["m"] for x in pages if x.get("pinned") is True]
        self.assertTrue(held_at and marks[0]["m"] <= held_at[0] <= marks[1]["m"], "pinned between the two marks")
        self.assertEqual(svc.status()["record"]["refused"], 0, "nothing of the projection refused")