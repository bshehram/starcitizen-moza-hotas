"""Stage M2: the rig's inputs inside the service (dashboard/CLAUDE.md, "The rig's inputs").
The service starts the reader's thread only while the game runs and
`rig_input.enabled` is true, takes its rising edges each turn into the operator mode
(`operatormode.Tracker`), each with the foreground window's process id: a press made while another
window is in front makes the mode unknown (stage H2, `PressesOutsideTheGame`); it resets that mode at
every seat change and when the game goes, and hands it
to `board.build` and `board.pick` and nowhere else: not to `state.json`, `status`, the service's
log or a summary. The reader alone is tests/test_riginput.py.

**No test here reaches the real stick or throttle.** A test hands the service a stand-in reader
(`StubRig`) or a real `RigReader` over a stand-in backend (test_riginput's `Live`); the service's
own reader takes the default backend, which the run's fence (SCDASH_TEST_NO_GAME) makes the fenced
one, and `ThePlainFence` shows it with `ctypes.WinDLL` replaced by a recorder that refuses."""
import json
import os
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
import test_readouts as rd
from scdash import board as boardlib, config, operatormode as om, refdata, riginput as ri, service, views
from scdash.pipeline import read_whole
from scdash.service import Service
from test_readouts_service import RUN_A, Req, RoCase, Scripted, board
from test_riginput import GAME, OTHER, REST, Live, Refuse, m, rig_threads, until
from test_service import Clock, Probe, run_in_thread, settings

MTQ, AB6 = ri.MTQ, ri.AB6
NOTHING = {"operator": None, "laser": None}
UNSET = object()


class StubRig:
    """A stand-in for `riginput.RigReader`: every call recorded; `press()` queues edges for `take()`."""

    def __init__(self, found=(True, True), looked=True):
        self.calls = []
        self.on = False
        self.queue = []
        self.found = {MTQ: found[0], AB6: found[1]}
        self.looked = looked

    def running(self):
        return self.on

    def start(self):
        self.calls.append("start")
        self.on = True

    def stop(self):
        self.calls.append("stop")
        self.on = False
        self.queue = []

    def join(self, timeout=None):
        self.calls.append(("join", timeout))
        return True

    def take(self):
        out, self.queue = self.queue, []
        return out

    def pending(self):
        return bool(self.queue)

    def status(self):
        found = dict(self.found) if self.on else {MTQ: False, AB6: False}
        return {"running": self.on, "looked": self.looked and self.on, "found": found, "fenced": False}

    def press(self, *edges):
        """Edges as `take()` gives them: (device, button, pid); a pair is a press made with the game
        in front (stage H2: the pid the test's probe gives as the game's)."""
        self.queue.extend(tuple(e) if len(e) == 3 else (e[0], e[1], GAME) for e in edges)


def seated(cls="DRAK_Golem", seat="pilot", entries=0, **ship):
    return dict(rd.model(seat, cls=cls, **ship), seat_entries=entries)


class RigCase(RoCase):
    def rig(self, rig=None, ro=None, running=True, mode="live", rig_input=None, game_pids=(GAME,), **kw):
        """A service in this process with a stand-in reader (or a real one over a stand-in backend),
        the stream's stand-in `ro` (Scripted: its `model` set by the test), the game `running`, its
        process ids `game_pids` as the probe's look gives them (stage H2; UNSET: no such field)."""
        s = settings(**kw)
        if rig_input is not None:
            s["rig_input"] = rig_input
        self.inst.write_log(RUN_A)
        self.ro = ro or Scripted()
        self.probe = Probe(running)
        if game_pids is not UNSET:
            self.probe.game_pids = game_pids
        svc = Service(self.inst.data, self.inst.log, s, mode=mode, probe=self.probe, names=lib.NAMES,
                      clock=Clock(time.time()), readouts=self.ro, riginput=rig)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        return svc

    def op(self, svc):
        return svc.operator.model["operator"]

    def tearDown(self):
        for svc in self.services:
            if isinstance(svc.riginput, ri.RigReader):
                svc.riginput.stop()
                svc.riginput.join(2.0)
        super().tearDown()


def recording_views():
    """views.readouts wrapped: each call records the context's `rig`, and the readouts block gets
    the operator as `rig_probe`, so the page's message shows what the views were given (stage M3
    draws it; until then nothing of it is in the payload)."""
    real = views.readouts
    seen = []

    def wrapper(ctx):
        rig = getattr(ctx, "rig", None)
        seen.append(rig)
        out = real(ctx)
        return dict(out or {}, rig_probe=(rig or {}).get("operator"))
    return mock.patch.object(views, "readouts", wrapper), seen


# ---------------------------------------------------------------------------- 1. the setting

class TheSetting(RigCase):
    def load(self, raw):
        with lib.TempDir() as d:
            (Path(d) / config.CONFIG_NAME).write_bytes(raw)
            return config.load_settings(d)

    def test_off_by_default_and_on_only_with_true(self):
        self.assertEqual(config.DEFAULTS["rig_input"], {"enabled": False})
        self.assertEqual(self.load(b"{}")[0]["rig_input"], {"enabled": False})
        self.assertEqual(self.load(b'{"rig_input": {}}')[0]["rig_input"], {"enabled": False})
        self.assertEqual(self.load(b'{"rig_input": {"enabled": true, "_why": "x"}}')[0]["rig_input"], {"enabled": True})
        self.assertEqual(self.load(b'{"rig_input": {"enabled": false}}')[0]["rig_input"], {"enabled": False})
        with lib.TempDir() as d:
            self.assertEqual(config.load_settings(d)[0]["rig_input"], {"enabled": False}, "no config.json")

    def test_a_value_that_cannot_be_used_is_off_with_fixed_words(self):
        cases = [(b'{"rig_input": true}', "is not an object"),
                 (b'{"rig_input": ["enabled"]}', "is not an object"),
                 (b'{"rig_input": {"Enabled": true}}', "a key other than enabled"),
                 (b'{"rig_input": {"enabled": true, "hz": 60}}', "a key other than enabled"),
                 (b'{"rig_input": {"enabled": "true"}}', "is not true or false"),
                 (b'{"rig_input": {"enabled": 1}}', "is not true or false"),
                 (b'{"rig_input": {"enabled": null}}', "is not true or false"),
                 (b'{"rig_input": {"enabled": true', "could not be read"),
                 (b"\xff\xfe{}", "could not be read"),
                 (b"[1]", "could not be read")]
        for raw, why in cases:
            s, notes = self.load(raw)
            self.assertIs(s["rig_input"]["enabled"], False, raw)
            self.assertIn(why, s["rig_input"]["refused"], raw)
            for word in ("Enabled", "hz", '"true"', "null"):
                self.assertNotIn(word, s["rig_input"]["refused"], "no value or key from the file")
            self.assertFalse(any("rig_input" in n for n in notes), "judged alone: no note of load_settings")
        with lib.TempDir() as d:
            (Path(d) / config.CONFIG_NAME).mkdir()
            s, _ = config.load_settings(d)
            self.assertEqual(s["rig_input"]["enabled"], False)
            self.assertIn("could not be read", s["rig_input"]["refused"])

    def test_no_reader_with_the_setting_off_refused_or_in_a_replay(self):
        for rig_input, mode, why in (({"enabled": False}, "live", "config"),
                                     ({"enabled": False, "refused": "words"}, "live", "config"),
                                     ({"enabled": True}, "replay", "replay")):
            with self.subTest(rig_input=rig_input, mode=mode):
                svc = self.rig(rig_input=rig_input, mode=mode)
                self.assertIsNone(svc.riginput)
                self.assertEqual(svc._rig_why_off, why)
                self.assertIsNone(svc._rig_model(), "no model for the board without a reader")
                for _ in range(5):
                    self.turn(svc)
                self.assertEqual(rig_threads(), [], "no thread")
                st = svc.status()["rig_input"]
                self.assertEqual(st["condition"], "off")
                self.assertEqual(st["detail"], "words" if rig_input.get("refused") else None)
                self.assertFalse(st["running"])

    def test_the_start_says_why_once(self):
        svc = self.rig(rig_input={"enabled": False, "refused": "rig_input in config.json is not an object"})
        svc._rig_at_start()
        text = svc.paths.log.read_text(encoding="utf-8")
        self.assertIn("WARNING rig input: not read (rig_input in config.json is not an object)", text)
        svc = self.rig(rig_input={"enabled": False})
        svc._rig_at_start()
        self.assertIn("INFO rig input: not read (rig_input.enabled is false in config.json)",
                      svc.paths.log.read_text(encoding="utf-8"))

    def test_a_live_service_with_the_setting_on_makes_its_reader(self):
        svc = self.rig(rig_input={"enabled": True}, running=False)
        self.assertIsInstance(svc.riginput, ri.RigReader)
        self.assertIs(svc.riginput._factory, ri.default_backend)
        self.assertIsNone(svc._rig_why_off)
        self.assertEqual(svc._rig_model(), NOTHING)


# ---------------------------------------------------------------------------- 2. the thread follows the game

class TheThreadFollowsTheGame(RigCase):
    def test_started_only_while_the_game_runs(self):
        stub = StubRig()
        svc = self.rig(stub, running=False)
        self.turn(svc, 3)
        self.assertEqual(stub.calls, [], "no game: never started")
        self.probe.on = True
        self.turn(svc)
        self.assertEqual(stub.calls, [], "not before this run's joystick list (`TheGate`)")
        new_game_log(self.inst)
        self.turn(svc)
        self.assertEqual(stub.calls, ["start"])
        self.turn(svc, 3)
        self.assertEqual(stub.calls, ["start"])
        self.probe.on = False
        self.turn(svc)
        self.assertEqual(stub.calls, ["start", "stop"], "stopped in the turn that saw the game gone")
        self.turn(svc, 2)
        self.assertEqual(stub.calls, ["start", "stop"])

    def test_a_service_started_with_the_game_running_starts_it_at_its_first_turn(self):
        stub = StubRig()
        self.rig(stub, running=True)
        self.assertEqual(stub.calls, ["start"])

    def test_the_real_thread_ends_within_a_second_of_the_game_going(self):
        reader = ri.RigReader(backend_factory=Live, settle_seconds=0.05)
        svc = self.rig(reader, running=True)
        self.assertTrue(until(lambda: len(rig_threads()) == 1))
        self.probe.on = False
        self.turn(svc)
        t0 = time.monotonic()
        self.assertTrue(until(lambda: rig_threads() == [], 1.0))
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertFalse(svc.status()["rig_input"]["running"])

    def test_the_stop_stops_then_joins_after_the_last_save(self):
        stub = StubRig()
        svc = self.rig(stub, running=True)
        order = []
        real_save = svc._last_save_at_stop
        with mock.patch.object(svc, "_last_save_at_stop", lambda: (order.append("save"), real_save())[1]):
            stub_stop, stub_join = stub.stop, stub.join
            stub.stop = lambda: (order.append("stop"), stub_stop())[1]
            stub.join = lambda timeout=None: (order.append(("join", timeout)), stub_join(timeout))[1]
            t, out = run_in_thread(svc)
            self.assertTrue(h.wait_until(lambda: svc.server is not None and svc.publishes > 0, 10))
            svc.request_stop()
            t.join(30)
        self.assertFalse(t.is_alive())
        self.assertEqual(order[0], "stop")
        self.assertLess(order.index("stop"), order.index("save"))
        self.assertLess(order.index("save"), order.index(("join", service.RIG_JOIN_SECONDS)))
        self.assertEqual(service.RIG_JOIN_SECONDS, 1.0)


# ---------------------------------------------------------------------------- 3. the operator mode and its resets

class TheResets(RigCase):
    def started(self, model=None, **kw):
        stub = StubRig()
        ro = Scripted()
        ro.model = model
        svc = self.rig(stub, ro=ro, **kw)
        self.turn(svc)
        return svc, stub, ro

    def test_presses_set_the_mode_in_order(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 20))
        self.turn(svc)
        self.assertEqual(svc.operator.model, {"operator": "MINE", "laser": None})
        stub.press((MTQ, 17), (AB6, 4), (AB6, 24))
        self.turn(svc)
        self.assertEqual(self.op(svc), "MSL")
        stub.press((AB6, 4))
        self.turn(svc)
        self.assertEqual(self.op(svc), "GUN")

    def test_a_seat_entry_from_the_stream_resets(self):
        """Review T166, finding 8: a rise of `seat_entries` (an ACTOR_ENTER_SEAT) though the seat and
        the class read the same (the user stood up and sat down again between two samples)."""
        svc, stub, ro = self.started(seated(entries=3))
        stub.press((MTQ, 19))
        self.turn(svc)
        self.assertEqual(self.op(svc), "SCN")
        ro.model = seated(entries=3, speed=99)              # another reading, the same seat: kept
        self.turn(svc)
        self.assertEqual(self.op(svc), "SCN")
        ro.model = seated(entries=4)
        self.turn(svc)
        self.assertIsNone(self.op(svc))
        stub.press((MTQ, 18))
        self.turn(svc)
        self.assertEqual(self.op(svc), "MSL")
        ro.model = seated(entries=4)
        self.turn(svc)
        self.assertEqual(self.op(svc), "MSL", "the count unchanged: no reset")

    def test_a_seat_or_ship_change_resets(self):
        changes = [("another class", seated(cls="AEGS_Avenger_Titan")),
                   ("another seat", seated(seat="seat")),
                   ("on foot", rd.model("foot")),
                   ("the model gone", None),
                   ("no ship part", dict(seated(), seat=None, ship=None))]
        for why, new in changes:
            with self.subTest(why):
                svc, stub, ro = self.started(seated())
                stub.press((MTQ, 19))
                self.turn(svc)
                self.assertEqual(self.op(svc), "SCN")
                ro.model = new
                self.turn(svc)
                self.assertIsNone(self.op(svc), why)

    def test_a_ship_appearing_resets(self):
        svc, stub, ro = self.started(rd.model("foot"))
        stub.press((MTQ, 19))                               # Scanning: in every seat record's lists but one
        self.turn(svc)                                      # (5.0's SalvageTurret, Salvage alone), so "?"
        self.assertEqual(self.op(svc), "?", "a press on foot is followed, its word not known")
        ro.model = seated()
        self.turn(svc)
        self.assertIsNone(self.op(svc), "and dropped when a ship appears")

    def test_the_game_gone_resets(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 20))
        self.turn(svc)
        self.assertEqual(self.op(svc), "MINE")
        self.probe.on = False
        self.turn(svc)
        self.assertEqual(svc.operator.model, NOTHING)

    def test_with_no_stream_only_the_game_resets(self):
        svc, stub, ro = self.started(None)
        stub.press((MTQ, 19))
        self.turn(svc, 3)
        self.assertEqual(self.op(svc), "?", "followed and not reset: a reset would leave None")

    def test_a_reset_comes_before_the_turn_s_presses(self):
        svc, stub, ro = self.started(rd.model("foot"))
        ro.model = seated()
        stub.press((MTQ, 19))                               # the seat and a press in the same turn
        self.turn(svc)
        self.assertEqual(self.op(svc), "SCN")

    def test_a_knob_resting_on_mining_at_a_seat_entry_shows_nothing_until_a_press(self):
        """The real reader over a stand-in backend: the knob rests on detent 4 (Mining) the whole
        time, the user sits down: nothing; then the knob is turned off and back: MINE."""
        be = Live()
        be.masks[MTQ] = m(20, 22, 26, 28, 30)
        reader = ri.RigReader(backend_factory=lambda: be, settle_seconds=0.05)
        ro = Scripted()
        ro.model = rd.model("foot")
        svc = self.rig(reader, ro=ro)
        self.assertTrue(until(lambda: reader.status()["found"][MTQ]))
        time.sleep(0.2)
        self.turn(svc)
        ro.model = seated(entries=1)
        for _ in range(5):
            self.turn(svc)
            time.sleep(0.05)
        self.assertEqual(svc.operator.model, NOTHING)
        be.masks[MTQ] = m(22, 26, 28, 30)
        time.sleep(0.1)
        be.masks[MTQ] = m(20, 22, 26, 28, 30)
        self.assertTrue(until(reader.pending))
        self.turn(svc)
        self.assertEqual(svc.operator.model, {"operator": "MINE", "laser": None})

    def test_the_mode_goes_to_build_and_pick_and_the_version_moves(self):
        svc, stub, ro = self.started(seated())
        patch, seen = recording_views()
        with patch:
            v0, b0 = svc._rig_version, svc.board_builds
            stub.press((MTQ, 18))
            self.turn(svc)
            self.assertEqual(svc._rig_version, v0 + 1)
            self.assertEqual(svc.board_builds, b0 + 1)
            self.assertEqual(seen[-1], {"operator": "MSL", "laser": None})
            stub.press((MTQ, 18))                           # no change: no new version, no build
            self.turn(svc)
            self.assertEqual((svc._rig_version, svc.board_builds), (v0 + 1, b0 + 1))
        picked = []
        real_pick = boardlib.pick
        with mock.patch.object(boardlib, "pick", lambda *a, **kw: (picked.append(kw.get("rig")), real_pick(*a, **kw))[1]):
            code, _ = svc._api_view(Req({"view": "mining"}))
        self.assertEqual(picked, [{"operator": "MSL", "laser": None}])


class TheMasterAndTheSeat(TheResets):
    """Task T218 (T216's DIAGNOSIS §4.3 and §4.5): the service hands the stream's master word before the
    turn's presses, and the class's seat lists (reference ships.json) only while the seat is the
    pilot's. The Golem's lists come from the committed table; test_riginput.TheSeatAwareRule has the
    rule's every cell."""

    def test_a_switch_to_nav_with_missile_held_reaches_the_board(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 18))
        self.turn(svc)
        self.assertEqual(self.op(svc), "MSL")
        version = svc._rig_version
        ro.model = seated(master="NAV")
        self.turn(svc)
        self.assertEqual(self.op(svc), "QTM", "KEEP_ON_SWITCH False (T507): NAV's default, never NAV/MSL")
        self.assertGreater(svc._rig_version, version)
        self.assertEqual(svc.operator.state["master"], "NAV")
        mode = board(svc)["readouts"]["ship"]["mode"]
        self.assertEqual(mode["text"], "NAV/QTM")

    def test_a_seat_entry_then_the_nav_key_reads_nav_qtm(self):
        # Task T507 (the user, 2026-12-09, about 8:27 AM: "please get rid of that question mark"): a seat
        # entry, SCM with no operator press, then the NAV key. KEEP_ON_SWITCH False: NAV's default, never "?".
        svc, stub, ro = self.started(seated(cls="DRAK_Golem_OX", entries=1))
        self.assertIsNone(self.op(svc))
        self.assertEqual(svc.operator.state["master"], "SCM")
        ro.model = seated(cls="DRAK_Golem_OX", entries=1, master="NAV")
        self.turn(svc)
        self.assertEqual(self.op(svc), "QTM")
        self.assertEqual(board(svc)["readouts"]["ship"]["mode"]["text"], "NAV/QTM")

    def test_a_master_gone_and_back_is_no_switch_and_no_reset(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 17))
        self.turn(svc)
        for word in (None, "SCM", None, "SCM"):
            ro.model = seated(master=word)
            self.turn(svc)
            self.assertEqual(self.op(svc), "GUN", word)

    def test_the_golem_refuses_salvage_and_the_round_trip_keeps_gun(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 17), (MTQ, 21))
        self.turn(svc)
        self.assertEqual(self.op(svc), "GUN", "the Golem's pilot seat has no Salvage [game]")
        for word, want in (("NAV", "QTM"), ("SCM", "GUN")):
            ro.model = seated(master=word)
            self.turn(svc)
            self.assertEqual(self.op(svc), want, word)

    def test_the_master_comes_before_the_turn_s_presses(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 17))
        self.turn(svc)
        ro.model = seated(master="NAV")
        stub.press((MTQ, 19))                             # the switch and a press in the same turn
        self.turn(svc)
        self.assertEqual(self.op(svc), "SCN", "the switch first, then the detent")

    def test_a_seat_whose_record_is_not_known_follows_every_record(self):
        # Fix round T252 (review T235 item 3): another seat, an unknown class, no stream: every distinct
        # record of the table (RefData.operator_records), a word only when they all give it.
        records = refdata.shared().operator_records()
        self.assertEqual(len(records), 13)                  # 12 on 4.10; 5.0 adds SalvageTurret [game]
        for model in (seated(seat="seat"), seated(cls="NOT_A_CLASS_9"), rd.model("foot"), None):
            svc, stub, ro = self.started(model)
            stub.press((MTQ, 21))
            self.turn(svc)
            self.assertEqual(self.op(svc), "?", ("Salvage is in some records' lists only", model))
            self.assertEqual(svc.operator.seat, records, model)
            stub.press((MTQ, 19))
            self.turn(svc)
            self.assertEqual(self.op(svc), "?", ("Scanning is in every record's lists but SalvageTurret's", model))
            stub.press((MTQ, 17))
            self.turn(svc)
            self.assertEqual(self.op(svc), "?", ("and no mode is in all 13", model))
        svc, stub, ro = self.started(None)
        stub.press((MTQ, 20))
        self.turn(svc)
        self.assertEqual(self.op(svc), "?", "no stream: Mining only in some records, never MINING")

    def test_with_no_table_the_fallback(self):
        svc, stub, ro = self.started(seated(seat="seat"))
        with mock.patch.object(refdata.RefData, "operator_records", lambda self: ()):
            stub.press((MTQ, 21))
            self.turn(svc)
        self.assertIsNone(svc.operator.seat)
        self.assertEqual(self.op(svc), "SALV")

    def test_the_ironclad_assault_has_its_pilot_seat_s_record(self):
        # Fix round T252 (review T235 item 2, its probe1's R-c): SalvageSeat, no Mining in any list [game].
        svc, stub, ro = self.started(seated(cls="DRAK_Ironclad_Assault", master="NAV"))
        stub.press((MTQ, 20))
        self.turn(svc)
        self.assertIsNone(self.op(svc), "the knob's Mining is refused: nothing known, never MINING")
        self.assertEqual(svc.operator.seat["record"], "OperatorModeAvailability_SalvageSeat")
        stub.press((MTQ, 21))
        self.turn(svc)
        self.assertEqual(self.op(svc), "SALV")

    def test_a_ground_vehicle_hands_no_master_word(self):
        # Review T235's R8: a class the ships table calls a ground vehicle has no master mode.
        model = seated(cls="RSI_Ursa_Medivac", master="NAV")
        svc, stub, ro = self.started(model)
        stub.press((MTQ, 19))
        self.turn(svc)
        self.assertIsNone(svc.operator.state["master"])
        self.assertEqual(svc._rig_seat(model, model["ship"])[1], None)
        ship = seated(master="NAV")
        self.assertEqual(svc._rig_seat(ship, ship["ship"])[1], "NAV", "a ship hands it")

    def test_the_pilot_seat_gets_the_class_s_lists(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 19))
        self.turn(svc)
        self.assertEqual(svc.operator.seat["record"], "OperatorModeAvailability_DRAK_Golem_MiningSeat")

    def test_a_seat_change_in_a_switch_s_turn_resets_first(self):
        svc, stub, ro = self.started(seated())
        stub.press((MTQ, 17))
        self.turn(svc)
        ro.model = seated(cls="RSI_Salvation", master="NAV")
        self.turn(svc)
        self.assertIsNone(self.op(svc), "the new ship's first master word is no switch")
        self.assertEqual(svc.operator.state["master"], "NAV")
        stub.press((MTQ, 21))
        self.turn(svc)
        self.assertEqual(self.op(svc), "SALV", "the Salvation's NAV list has Salvage")

class TheBoard(unittest.TestCase):
    def test_build_puts_rig_in_the_views_context_and_nothing_more(self):
        r = read_whole(h.RUN_A, lib.NAMES)
        now = r.state.session["last_t"] + 5
        seen = []
        real = views.readouts
        with mock.patch.object(views, "readouts", lambda ctx: (seen.append(ctx.rig), real(ctx))[1]):
            a = boardlib.build(r.state, None, {}, now, True, readouts=seated())
            b = boardlib.build(r.state, None, {}, now, True, readouts=seated(), rig={"operator": "GUN", "laser": None})
        self.assertEqual(seen, [None, {"operator": "GUN", "laser": None}])
        # Stage M3 draws it: the MODE cell's operator part, and nothing else of the payload moves
        ma, mb = a["readouts"]["ship"].pop("mode"), b["readouts"]["ship"].pop("mode")
        self.assertEqual((ma["operator"], mb["operator"]), (None, "GUN"))
        self.assertEqual(mb["text"], "GUN" if ma["master"] is None else ma["master"] + "/GUN")
        self.assertEqual(a, b, "only the MODE cell takes the operator (the key's `verified` is false either way today)")
        self.assertEqual(boardlib.pick(r.state, None, "mining", True, now, readouts=None, rig={"operator": "MINE"}),
                         boardlib.pick(r.state, None, "mining", True, now))


# ---------------------------------------------------------------------------- 4. the board rebuilds on a press

class ThePressReachesThePage(RigCase):
    """Review T166, finding 3: with the stream held still (a seated model that never changes) a
    knob press still rebuilds the board and reaches the page's message."""

    def test_in_process(self):
        stub = StubRig()
        ro = Scripted()
        ro.model = seated()
        patch, seen = recording_views()
        with patch:
            svc = self.rig(stub, ro=ro)
            self.turn(svc, 2)
            self.assertIsNone(board(svc)["readouts"]["rig_probe"])
            stub.press((MTQ, 19))
            self.turn(svc)
            self.assertEqual(board(svc)["readouts"]["rig_probe"], "SCN")

    def test_end_to_end_with_the_loop_and_a_real_reader(self):
        """The service's own loop (run() in a thread) and the service's own reader (made by
        `_setup_rig` with `on_press=self._wake.set`; only its backend is a stand-in), poll_seconds and
        process_check_seconds 5: the press wakes the loop and `_next_wait` gives a turn at once, so
        the page has it within about half a second, not at the next turn up to 5 s later (review T175
        finding 2: 0.11 s with the wake, 4.5 s without it, by its probe); then the game goes and the
        thread ends."""
        be = Live()
        ro = Scripted()
        ro.model = seated()
        patch, seen = recording_views()
        with patch:
            s = settings(poll_seconds=5.0, process_check_seconds=5.0, rig_input={"enabled": True})
            self.inst.write_log(RUN_A)
            probe = Probe(True)
            probe.game_pids = (GAME,)                     # stage H2: the stand-in backend's look gives GAME
            svc = Service(self.inst.data, self.inst.log, s, probe=probe, names=lib.NAMES, readouts=ro)
            self.services.append(svc)
            reader = svc.riginput
            self.assertIsInstance(reader, ri.RigReader)
            reader._factory = lambda: be                   # the service's reader over a stand-in backend
            reader.settle_seconds = 0.05
            t, out = run_in_thread(svc)
            try:
                self.assertTrue(h.wait_until(lambda: reader.status()["found"][MTQ], 10))
                self.assertTrue(h.wait_until(lambda: svc.board is not None and svc.board.get("readouts"), 10))
                time.sleep(0.3)
                self.assertIsNone(json.loads(svc.hub.latest)["board"]["readouts"]["rig_probe"])
                t0 = time.monotonic()
                be.masks[MTQ] = m(19, 22, 26, 28, 30)
                self.assertTrue(h.wait_until(
                    lambda: json.loads(svc.hub.latest)["board"]["readouts"].get("rig_probe") == "SCN", 6, 0.01))
                took = time.monotonic() - t0
                self.assertLess(took, 0.6, "taken at once (%.2f s), not at the next 5 s turn" % took)
                probe.on = False
                self.assertTrue(h.wait_until(lambda: svc.game_running is False, 10))
                t1 = time.monotonic()
                self.assertTrue(h.wait_until(lambda: rig_threads() == [], 1.0))
                self.assertLess(time.monotonic() - t1, 1.0)
                self.assertEqual(svc.operator.model, NOTHING)
            finally:
                svc.request_stop()
                t.join(30)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_a_waiting_press_shortens_the_wait(self):
        stub = StubRig()
        svc = self.rig(stub, poll_seconds=5.0, process_check_seconds=5.0)
        self.assertGreater(svc._next_wait(), 0.05)
        stub.press((MTQ, 17))
        self.assertLessEqual(svc._next_wait(), service.RIG_PRESS_WAIT_SECONDS)


class TheGamesOwnWord(RigCase):
    """Stage B2 of plan T1009 (R-B4; the user's answer to plan Q4, Dec 18: "the game's word first"): an
    operator word in the stream's model is the MODE cell's at once; with none the rig's rule decides, as
    it has followed the presses underneath. Every value is invented."""

    def word(self, svc):
        return board(svc)["readouts"]["ship"]["mode"]["text"]

    def said(self, word, **ship):
        return seated(master="SCM", operator={"word": word, "from": "stream" if word else None}, **ship)

    def test_the_streams_word_wins_and_the_rule_comes_back(self):
        stub, ro = StubRig(), Scripted()
        ro.model = seated(master="SCM")
        svc = self.rig(stub, ro=ro)
        self.turn(svc, 2)
        stub.press((MTQ, 19))
        self.turn(svc)
        self.assertEqual(self.word(svc), "SCM/SCN")
        for word, text in (("MINE", "MINING"), ("TUR", "SCM/TURRET"), ("GUN", "SCM/GUN")):
            ro.model = self.said(word)
            self.turn(svc)
            self.assertEqual((self.word(svc), svc.operator.source), (text, "stream"))
        stub.press((MTQ, 18))                       # a press does not move the cell off the game's word...
        self.turn(svc)
        self.assertEqual(self.word(svc), "SCM/GUN")
        ro.model = self.said(None)                  # ... and the rule has followed it when the word goes
        self.turn(svc)
        self.assertEqual((self.word(svc), svc.operator.source), ("SCM/MSL", "rule"))

    def test_no_word_after_the_game_is_gone(self):
        stub, ro = StubRig(), Scripted()
        ro.model = self.said("MINE")
        svc = self.rig(stub, ro=ro)
        self.turn(svc, 2)
        self.assertEqual(self.op(svc), "MINE")
        ro.model = None
        self.turn(svc)
        self.assertEqual(svc.operator.model, NOTHING)


# ---------------------------------------------------------------------------- 5. status and the log

STATUS_KEYS = {"enabled", "why_off", "running", "found", "condition", "detail", "outside"}


class StatusAndLog(RigCase):
    def test_status_says_only_whether_it_runs_and_what_it_found(self):
        stub = StubRig(found=(True, False))
        svc = self.rig(stub)
        self.turn(svc)
        st = svc.status()["rig_input"]
        self.assertEqual(set(st), STATUS_KEYS)
        self.assertEqual(st, {"enabled": False, "why_off": None, "running": True, "found": {MTQ: True, AB6: False},
                              "condition": "reading", "detail": None, "outside": 0})
        stub.found = {MTQ: False, AB6: False}
        self.assertEqual(svc.status()["rig_input"]["condition"], "devices not found")
        stub.looked = False
        self.assertEqual(svc.status()["rig_input"]["condition"], "starting")
        self.probe.on = False
        self.turn(svc)
        self.assertEqual(svc.status()["rig_input"]["condition"], "idle")

    def test_no_button_state_or_mode_in_status_the_log_state_json_or_a_summary(self):
        stub = StubRig()
        ro = Scripted()
        ro.model = seated()
        svc = self.rig(stub, ro=ro)
        for edge in ((MTQ, 21), (MTQ, 18), (AB6, 4), (MTQ, 19)):
            stub.press(edge)
            self.turn(svc)
        self.assertEqual(self.op(svc), "SCN")
        svc._save_state()
        self.probe.on = False
        self.turn(svc, 2)
        svc._save_state()
        texts = [json.dumps(svc.status()), svc.paths.log.read_text(encoding="utf-8"),
                 svc.paths.state.read_text(encoding="utf-8")]
        sessions = Path(svc.paths.data) / "sessions"
        texts += [p.read_text(encoding="utf-8") for p in sessions.glob("*.json")] if sessions.is_dir() else []
        for text in texts:
            for word in ('"operator"', "SALV", "MSL", "SCN", '"laser"', "button"):
                self.assertNotIn(word, text)

    def test_the_log_says_each_change_once_at_most_twenty_a_run(self):
        stub = StubRig(found=(True, True))
        svc = self.rig(stub)
        self.turn(svc)
        lines = self.log_lines(svc, r" INFO rig input: ")
        self.assertEqual([x.split("INFO ")[1] for x in lines], ["rig input: reading (MTQ found, AB6 found)"])
        for i in range(30):
            stub.found = {MTQ: True, AB6: i % 2 == 0}
            self.turn(svc)
        lines = self.log_lines(svc, r" INFO rig input: ")
        self.assertEqual(len(lines), 21)
        self.assertIn("no more changes are logged", lines[-1])
        self.probe.on = False
        self.turn(svc)
        self.probe.on = True
        self.turn(svc)
        new_game_log(self.inst)                        # this run's joystick list (the gate, `TheGate`)
        stub.found = {MTQ: False, AB6: False}
        self.turn(svc)
        lines = self.log_lines(svc, r" INFO rig input: ")
        self.assertEqual(lines[-1].split("INFO ")[1], "rig input: devices not found (MTQ not found, AB6 not found)",
                         "a new run of the game logs again")


# ---------------------------------------------------------------------------- 6. the fence

class ThePlainFence(RigCase):
    """The service's own reader under the tests: the fenced backend, no DLL loaded, and status and the
    log say so (as test_service.GameFence for the game's name)."""

    def test_the_service_s_reader_never_loads_a_dll(self):
        refuse = Refuse()
        with mock.patch.object(ri.ctypes, "WinDLL", refuse):
            svc = self.rig(rig_input={"enabled": True}, running=True)
            self.assertIsInstance(svc.riginput, ri.RigReader)
            self.assertTrue(until(lambda: svc.riginput.status()["looked"]))
            self.turn(svc)
            st = svc.status()["rig_input"]
            self.assertEqual(st, {"enabled": True, "why_off": None, "running": True,
                                  "found": {MTQ: False, AB6: False}, "condition": "devices not found",
                                  "detail": "the tests' fence: no device is read", "outside": 0})
            svc._rig_at_start()
            svc.riginput.stop()
            svc.riginput.join(1.0)
        self.assertEqual(refuse.calls, [])
        self.assertIn("SCDASH_TEST_NO_GAME is set: the rig's buttons are never read (the tests' fence)",
                      svc.paths.log.read_text(encoding="utf-8"))
        self.assertEqual(os.environ.get(service.GAME_FENCE_ENV), "1")


# ---------------------------------------------------------------------------- 7. stage H1: the gate, and no key anywhere

WAITING = "waiting for the game's joystick list"


def new_game_log(inst, stamp="2026-11-27T01:00:00.000Z", joysticks=True):
    """The game empties its log and starts this run's session: its first line, and (with `joysticks`)
    the `Connected joystick` lines RUN_A has, retimed into it."""
    from test_readouts_service import first_line
    inst.write_log(b"")
    lines = [x for x in RUN_A.split(b"\n") if b"Connected joystick" in x]
    retimed = b"".join(b"<%s.%03dZ>%s\n" % (stamp[:19].encode(), 100 + i, x.split(b">", 1)[1])
                       for i, x in enumerate(lines))
    inst.write_log(first_line(stamp) + (retimed if joysticks else b""))


class TheGate(RigCase):
    """Review T182 finding 1: the reader starts only once the log session
    that began after the game appeared has logged its joystick list."""

    def test_16_the_last_session_s_joystick_list_never_starts_the_reader(self):
        stub = StubRig()
        svc = self.rig(stub, running=False)                   # the last log read once, no game
        self.assertTrue(svc.reader.state.preflight["ok"], "the last session's joystick list is in the state")
        self.turn(svc, 2)
        self.probe.on = True                                   # the game appears; the log still holds it
        self.turn(svc, 3)
        self.assertEqual(stub.calls, [])
        self.assertEqual(svc.status()["rig_input"]["condition"], WAITING)
        self.inst.write_log(b"")                               # the game empties its log
        self.turn(svc, 2)
        self.assertEqual(stub.calls, [])
        from test_readouts_service import first_line
        self.inst.write_log(first_line("2026-11-27T01:00:00.000Z"))   # its new session: no joystick list yet
        self.turn(svc, 2)
        self.assertEqual(stub.calls, [], "a new session without its joystick list")
        self.assertEqual(svc.status()["rig_input"]["condition"], WAITING)
        new_game_log(self.inst)
        self.turn(svc)
        self.assertEqual(stub.calls, ["start"])
        self.assertEqual(svc.status()["rig_input"]["condition"], "reading")
        lines = [x.split("INFO ")[1] for x in self.log_lines(svc, r" INFO rig input: ")]
        self.assertEqual(lines, ["rig input: " + WAITING, "rig input: reading (MTQ found, AB6 found)"],
                         "the wait logged once")
        new_game_log(self.inst, "2026-11-27T02:00:00.000Z", joysticks=False)   # a session that has no list yet
        self.turn(svc)
        self.assertEqual(stub.calls, ["start", "stop"], "the gate is part of `want`, every turn")

    def test_16_a_service_started_with_the_game_running_reads_the_log_from_the_top(self):
        stub = StubRig()
        svc = self.rig(stub, running=True)
        self.assertIsNone(svc._ro_base)
        self.assertEqual(stub.calls, ["start"], "no base: the log read from the top counts")

    def test_16_a_log_with_no_joystick_list_keeps_it_waiting(self):
        stub = StubRig()
        s = settings()
        self.inst.write_log(RUN_A.split(b"Connected joystick")[0].rsplit(b"\n", 1)[0] + b"\n")
        self.probe = Probe(True)
        svc = Service(self.inst.data, self.inst.log, s, probe=self.probe, names=lib.NAMES,
                      clock=Clock(time.time()), readouts=Scripted(), riginput=stub)
        self.services.append(svc)
        svc.start_reading()
        self.drain(svc)
        self.turn(svc, 2)
        self.assertIsNone(svc.reader.state.preflight["ok"])
        self.assertEqual(stub.calls, [])
        self.assertEqual(svc.status()["rig_input"]["condition"], WAITING)


class NoKeyAnywhere(RigCase):
    """A key (a device's interface path) never reaches the service's log, `status`
    or `state.json`: a real reader over `HidBackend` on test_riginput's fakes, its paths marked."""

    def test_12_a_key_is_never_logged_or_in_status(self):
        from test_riginput import AB6_PATH, MTQ_PATH, World, ab6_dev, mtq_dev
        marker = "QX7KEYMARKER"
        mtq = mtq_dev(MTQ_PATH.replace("aa11bb2", marker))
        ab6 = ab6_dev(AB6_PATH.replace("cc33dd4", marker))
        odd = mtq_dev(MTQ_PATH.replace("aa11bb2", marker + "2"))
        odd.ids = (0x346E, 0x1002)                                  # refused: its attributes name the AB6
        mtq.queue = [mtq.report(17, 22, 26, 28, 30)] * 40
        ab6.queue = [ab6.report()] * 40
        w = World((odd, mtq, ab6), order=[odd.path, mtq.path, ab6.path])
        with mock.patch.object(ri, "_LEAKED", []):
            reader = ri.RigReader(backend_factory=w.backend, settle_seconds=0.05)
            svc = self.rig(reader, running=True)
            self.assertTrue(until(lambda: reader.status()["found"] == {MTQ: True, AB6: True}))
            self.turn(svc, 2)
            svc._save_state()
            st = json.dumps(svc.status())
            reader.stop()
            self.assertTrue(reader.join(2.0))
        texts = [st, svc.paths.log.read_text(encoding="utf-8"), svc.paths.state.read_text(encoding="utf-8")]
        self.assertIn("rig input: reading (MTQ found, AB6 found)", texts[1])
        for text in texts:
            self.assertNotIn(marker.lower(), text.lower())
            self.assertNotIn("vid_346e", text.lower())
        self.assertEqual(w.faults, [])
        self.assertEqual(w.open_handles(), [], "every handle closed at the thread's end")


class TheLeakList(RigCase):
    """Review T188 finding 3: a full leak list (reads whose cancel never completed) is said in
    `status` and logged once, with fixed words: no handle value, no path."""

    def test_a_full_leak_list_is_said_once(self):
        stub = StubRig()
        with mock.patch.object(ri, "_LEAKED", []):
            svc = self.rig(stub)
            self.turn(svc)
            self.assertIsNone(svc.status()["rig_input"]["detail"])
            ri._LEAKED.extend([object()] * ri.MAX_LEAKED)
            self.turn(svc, 3)
            self.assertEqual(svc.status()["rig_input"]["detail"], service.RIG_LEAK_WORDS)
            self.probe.on = False
            self.turn(svc)
            self.probe.on = True
            new_game_log(self.inst)
            self.turn(svc, 2)
        lines = self.log_lines(svc, r" WARNING rig input: ")
        self.assertEqual([x.split("WARNING ")[1] for x in lines], ["rig input: " + service.RIG_LEAK_WORDS],
                         "once in the service's life")
        self.assertNotIn("hid#", service.RIG_LEAK_WORDS.lower())


# ---------------------------------------------------------------------------- 8. stage H2: presses made outside the game

class PressesOutsideTheGame(RigCase):
    """Stage H2 (the user's "Show unknown"): a press made while another window
    is in front makes the operator mode unknown (as `Tracker.reset`) until the next press made with
    the game in front; no foreground window, and game ids not known, count as outside; only a count
    reaches `status`, and no process id reaches the log."""

    def started(self, **kw):
        stub = StubRig()
        ro = Scripted()
        ro.model = seated()
        svc = self.rig(stub, ro=ro, **kw)
        self.turn(svc)
        return svc, stub

    def test_a_knob_press_with_the_game_in_front_sets_the_mode(self):
        svc, stub = self.started()
        stub.press((MTQ, 20, GAME))
        self.turn(svc)
        self.assertEqual(self.op(svc), "MINE")
        self.assertEqual(svc.status()["rig_input"]["outside"], 0)

    def test_a_press_outside_makes_it_unknown_and_a_detent_in_front_sets_it_again(self):
        svc, stub = self.started()
        stub.press((MTQ, 17, GAME))
        self.turn(svc)
        self.assertEqual(self.op(svc), "GUN")
        v = svc._rig_version
        stub.press((MTQ, 20, OTHER))
        self.turn(svc)
        self.assertEqual(svc.operator.model, NOTHING, "unknown, not MINE and not GUN")
        self.assertEqual(svc._rig_version, v + 1, "a change of the mode: the board is built again")
        self.assertEqual(svc.status()["rig_input"]["outside"], 1)
        stub.press((MTQ, 18, GAME))
        self.turn(svc)
        self.assertEqual(self.op(svc), "MSL")

    def test_a_toggle_from_unknown_stays_unknown(self):
        svc, stub = self.started()
        stub.press((MTQ, 17, GAME), (AB6, 4, OTHER))
        self.turn(svc)
        self.assertIsNone(self.op(svc))
        stub.press((AB6, 4, GAME))
        self.turn(svc)
        self.assertIsNone(self.op(svc), "the missile toggle from unknown")
        stub.press((MTQ, 20, GAME), (AB6, 24, OTHER))
        self.turn(svc)
        self.assertIsNone(self.op(svc), "the rocker center outside, in Mining: unknown (rule 2, as a reset)")
        stub.press((AB6, 24, GAME))
        self.turn(svc)
        self.assertIsNone(self.op(svc))
        stub.press((MTQ, 19, GAME))
        self.turn(svc)
        self.assertEqual(self.op(svc), "SCN")

    def test_no_foreground_window_counts_as_outside(self):
        svc, stub = self.started()
        stub.press((MTQ, 21, GAME))
        self.turn(svc)
        stub.press((MTQ, 18, None))
        self.turn(svc)
        self.assertIsNone(self.op(svc))
        self.assertEqual(svc.status()["rig_input"]["outside"], 1)

    def test_game_ids_not_known_count_as_outside(self):
        for why, ids in (("no look has read them", None), ("no game process in the look", ()),
                         ("the probe has no such field", UNSET), ("not ids", ("4242",)), ("not ids", (True,))):
            with self.subTest(why):
                svc, stub = self.started(game_pids=ids)
                stub.press((MTQ, 20, GAME))
                self.turn(svc)
                self.assertIsNone(self.op(svc), why)
                self.assertEqual(svc.status()["rig_input"]["outside"], 1)
        svc, stub = self.started(game_pids=(OTHER, GAME))
        stub.press((MTQ, 20, GAME))
        self.turn(svc)
        self.assertEqual(self.op(svc), "MINE", "any of the game's ids")
        self.probe.game_pids = None                              # a look that failed: its ids not known
        stub.press((MTQ, 21, GAME))
        self.turn(svc)
        self.assertIsNone(self.op(svc))

    def test_the_presses_of_a_turn_in_order(self):
        svc, stub = self.started()
        stub.press((MTQ, 20, OTHER), (MTQ, 17, GAME))
        self.turn(svc)
        self.assertEqual(self.op(svc), "GUN", "outside, then in front")
        stub.press((MTQ, 18, GAME), (MTQ, 21, OTHER))
        self.turn(svc)
        self.assertIsNone(self.op(svc), "in front, then outside")
        self.assertEqual(svc.status()["rig_input"]["outside"], 2)

    def test_no_id_in_status_or_the_log_a_count_only(self):
        marks = (734561, 912873)                                  # ids that appear nowhere else
        svc, stub = self.started(game_pids=(marks[0],))
        stub.press((MTQ, 20, marks[0]), (MTQ, 21, marks[1]), (MTQ, 19, marks[1]), (AB6, 4, None))
        self.turn(svc)
        st = svc.status()["rig_input"]
        self.assertEqual(st["outside"], 3)
        svc._save_state()
        self.probe.on = False
        self.turn(svc)
        self.probe.on = True
        new_game_log(self.inst)
        self.turn(svc)
        stub.press((MTQ, 18, marks[1]))
        self.turn(svc)
        self.assertEqual(svc.status()["rig_input"]["outside"], 4, "counted since the service started")
        texts = [json.dumps(svc.status()), svc.paths.log.read_text(encoding="utf-8"),
                 svc.paths.state.read_text(encoding="utf-8")]
        for text in texts:
            for mark in marks:
                self.assertNotIn(str(mark), text)
        lines = [x.split("INFO ")[1] for x in self.log_lines(svc, r" INFO rig input: a press was made")]
        self.assertEqual(len(lines), 2, "the first press outside in each run of the game, no more")
        self.assertTrue(lines[0].startswith("rig input: a press was made while another window was in front"))

    def test_with_the_real_reader_and_its_look(self):
        """The real reader over a stand-in backend whose look gives another program, then the game."""
        be = Live()
        reader = ri.RigReader(backend_factory=lambda: be, settle_seconds=0.05)
        ro = Scripted()
        ro.model = seated()
        svc = self.rig(reader, ro=ro)
        self.assertTrue(until(lambda: reader.status()["found"][MTQ]))
        time.sleep(0.2)
        be.masks[MTQ] = m(17, 22, 26, 28, 30)          # REST holds 17: between detents, then back on 17
        self.turn(svc)
        be.masks[MTQ] = m(22, 26, 28, 30)
        time.sleep(0.1)
        be.masks[MTQ] = m(20, 22, 26, 28, 30)
        self.assertTrue(until(reader.pending))
        self.turn(svc)
        self.assertEqual(svc.operator.model, {"operator": "MINE", "laser": None})
        be.fg = OTHER
        be.masks[MTQ] = m(21, 22, 26, 28, 30)
        self.assertTrue(until(reader.pending))
        self.turn(svc)
        self.assertEqual(svc.operator.model, NOTHING)
        self.assertEqual(svc.status()["rig_input"]["outside"], 1)
        self.assertEqual(be.looks, 2, "one look a press")


class TheProbesGameIds(unittest.TestCase):
    """Stage H2: `ProcessProbe.game_pids`, from the same snapshot as the game check (and the
    launcher's ids), None until a look has read the list and from the start of each look."""

    def test_one_snapshot_gives_the_game_s_ids(self):
        from scdash import winutil
        table = [(10, "StarCitizen_Launcher.exe"), (11, "scdashfake-h2-game.EXE"), (12, "scdashfake-h2-game.exe"),
                 (13, "scdashfake-h2-launcher.exe"), (14, None), (15, "other scdashfake-h2-game.exe")]
        with mock.patch.object(winutil, "process_list", return_value=table) as plist:
            for launcher in (None, "scdashfake-h2-launcher.exe"):
                with self.subTest(launcher=launcher):
                    plist.reset_mock(side_effect=True)
                    plist.return_value = table
                    p = service.ProcessProbe("scdashfake-h2-game.exe", launcher=launcher)
                    self.assertIsNone(p.game_pids, "none before a look")
                    self.assertTrue(p.running())
                    self.assertEqual((p.game_pids, plist.call_count), ((11, 12), 1), "one snapshot")
                    if launcher:
                        self.assertEqual(p.launcher_pids, (13,))
                        plist.return_value = table[3:4]          # the launcher alone: no game in this look
                        p.look_for_launcher()
                        self.assertEqual(p.game_pids, (11, 12), "the launcher's own look leaves the game's ids")
                        plist.return_value = table
                    plist.return_value = table[:1]
                    self.assertFalse(p.running())
                    self.assertEqual(p.game_pids, ())
                    plist.side_effect = OSError("no list")
                    with self.assertRaises(OSError):
                        p.running()
                    self.assertIsNone(p.game_pids, "a look that failed found nothing, not \"none\"")


if __name__ == "__main__":
    unittest.main()
