"""The name of a quantum target 5.0 logs as a number: from a sure arrival, from the game's stream, and kept from session to
session in data/places.json (T1109).

The log lines, numbers and names are invented, in the real lines' shape [seen, the logs of Dec 18 to 23, 2026]. Run:
    python -m unittest discover -s dashboard/tests -p "test_known_places.py"
"""
import copy
import io
import json
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import scdash_testlib as lib  # noqa: E402,F401  (the browser tripwire)
import test_place_numbers as tp  # noqa: E402
import test_service_helpers  # noqa: E402,F401  (it switches the actions step off)
from scdash import board, config, service, views  # noqa: E402
from scdash.names import KEPT_FRESH_S, KeptPlaces  # noqa: E402

NUMBER, OTHER = "900000000142", "900000000143"
STATION = "RR_ARC_L1"
STATION_NAME = tp.NAMES.name(STATION)
GATEWAY, GATEWAY_NUMBER = "RR_JP_NyxPyro", "3978634644"
STREAM = "Invented Relay"


class Log(tp.Log):
    """test_place_numbers' log, with a table of kept places of its own, and the lines of a route."""

    def __init__(self, kept=None, **kw):
        names = copy.copy(tp.NAMES)
        names.kept = kept if kept is not None else KeptPlaces()
        super().__init__(names=names, **kw)

    @property
    def kept(self):
        return self.state.names.kept

    def stops(self, t, number, n=1):
        return self.line(t, "[Notice] <Calculate Route!> %sCalculateRoute|Adding surface location %s to end of route. New final "
                            "index %d [Team_X]" % (tp.CALL, number, n))

    def around(self, t):
        return self.line(t, "[Notice] <Found Obstruction while Routing - Routing Around> %sProcessNextNodeForRouteRecursive|Found "
                            "obsruction while routing from A to B Routing around Obstructing Entity 5 [Team_X]" % tp.CALL)

    def start(self, t, number, place):
        return self.line(t, "[Notice] <Calculate Route> %sCalculateRoute|Projected Start Location is %s for route to destination "
                            "%s [Team_X]" % (tp.CALL, place, number))

    def said(self, t, name, state="traveling", eta=60.0):
        """One sample of the stream, `t` on the log's clock."""
        self.now = self.t0 + t
        return [x["text"] for x in self.state.stream_destination(self.now, state, name, eta)]

    @property
    def t0(self):
        return self.state.session["start"]

    def where(self, t):
        return board.build(self.state, None, None, self.t0 + t, True, None)["strip"]["where"]["text"]


class TheArrival(unittest.TestCase):
    def test_the_place_entered_after_the_drive_ended(self):
        log = Log()
        self.assertEqual(log.target(50, NUMBER), ["Quantum target: an unnamed place"])
        self.assertEqual(log.arrive(90), ["Arrived at an unnamed place"])
        self.assertEqual(log.move(120, tp.ARC_L1), ["Quantum target: %s" % STATION_NAME, "Arrived at %s" % STATION_NAME,
                                                    "At %s" % STATION_NAME])
        self.assertEqual((log.state.quantum["target"], log.kept.get(NUMBER)), (STATION, (STATION, None)))
        self.assertEqual([p["code"] for p in log.state.places], [STATION])
        log.move(300, "0", tp.SPACE)
        self.assertEqual(log.target(400, NUMBER), ["Quantum target: %s" % STATION_NAME])            # at once, the next time

    def test_the_zones_line_first(self):
        log = Log()
        log.target(50, NUMBER)
        log.move(88, tp.ARC_L1)
        self.assertEqual(log.arrive(90), ["Quantum target: %s" % STATION_NAME, "Arrived at %s" % STATION_NAME])
        self.assertEqual(log.at, (STATION_NAME, True))

    def test_what_is_no_sure_arrival(self):
        def late(log):
            log.arrive(90)
            log.move(151, tp.ARC_L1)

        def never_arrived(log):
            log.move(120, tp.ARC_L1)

        def where_it_started(log):
            log.start(51, NUMBER, STATION_NAME)
            log.arrive(60)
            log.move(70, tp.ARC_L1)

        def second_place(log):
            log.arrive(90)
            log.move(95, tp.REGION)
            log.target(96, OTHER)
            log.move(100, tp.ARC_L1)

        def downed(log):
            log.arrive(90)
            log.line(95, '[Notice] <SHUDEvent_OnNotification> Added notification "Incapacitated: While incapacitated, ask '
                         'others in your party to revive you." [18] to queue. New queue size: 1, MissionId: [0], ObjectiveId: [] [Team_X]')
            log.move(110, tp.ARC_L1)

        for case in (late, never_arrived, where_it_started, second_place, downed):
            with self.subTest(case.__name__):
                log = Log()
                log.target(50, NUMBER)
                case(log)
                self.assertEqual(log.kept.rows, {})
                self.assertEqual(log.state.place_word(NUMBER), "an unnamed place")

    def test_a_gateway_logs_no_arrival(self):
        for start, told in (("Levski", True), ("Nyx - Pyro Jump Point", False), ("Nyx", False), (None, False)):
            log = Log()
            log.target(50, NUMBER)
            if start:
                log.start(50, NUMBER, start)
            log.move(300, GATEWAY_NUMBER)
            self.assertEqual(log.kept.get(NUMBER), (GATEWAY, None) if told else (None, None), start)

    def test_a_gateway_after_another_place_is_not_the_target(self):
        log = Log()
        log.target(50, NUMBER)
        log.start(50, NUMBER, "Levski")
        log.move(200, tp.ARC_L1)
        log.move(300, "0", tp.SPACE)
        log.move(400, GATEWAY_NUMBER)
        self.assertEqual(log.kept.rows, {})


class TheStream(unittest.TestCase):
    def test_the_place_line_the_feed_and_the_next_time(self):
        log = Log()
        log.target(50, NUMBER)
        self.assertEqual(log.where(51), "To an unnamed place")
        self.assertEqual(log.said(60, STREAM, "aligning", None), [])
        self.assertEqual(log.where(60), "To %s" % STREAM)                             # shown at the first sample
        self.assertEqual(log.said(62, STREAM), ["Quantum target: %s" % STREAM])       # remembered once it has stood
        self.assertEqual(log.kept.get(NUMBER), (None, STREAM))
        log.said(70, None, "cooldown", None)
        self.assertEqual(log.where(70), "To %s" % STREAM)
        self.assertEqual(log.arrive(71), ["Arrived at %s" % STREAM])
        again = Log(kept=log.kept)
        self.assertEqual(again.target(50, NUMBER), ["Quantum target: %s" % STREAM])
        self.assertEqual(again.where(51), "To %s" % STREAM)

    def test_only_while_it_aligns_or_travels(self):
        log = Log()
        log.target(50, NUMBER)
        for k, state in enumerate(("idle", "cooldown", "off", None)):
            log.said(60 + 5 * k, STREAM, state)
            log.said(63 + 5 * k, STREAM, state)
            self.assertEqual((log.where(64 + 5 * k), log.kept.rows), ("To an unnamed place", {}), state)

    def test_the_last_targets_name_does_not_stick(self):
        log = Log()
        log.target(50, NUMBER)
        log.said(60, STREAM)
        log.said(63, STREAM)
        log.target(65, OTHER)                                                         # changed on the way
        for t in (66, 70, 80):
            self.assertEqual((log.said(t, STREAM), log.where(t)), ([], "To an unnamed place"))
        self.assertEqual(log.kept.get(OTHER), (None, None))
        log.said(81, "Invented Depot")
        self.assertEqual(log.where(81), "To Invented Depot")
        self.assertEqual(log.said(84, "Invented Depot"), ["Quantum target: Invented Depot"])
        self.assertEqual((log.kept.get(NUMBER), log.kept.get(OTHER)), ((None, STREAM), (None, "Invented Depot")))

    def test_with_a_stop_on_the_way_the_name_waits_for_the_end(self):
        """The planet first, then the place on its ground: the name on the way may be the stop's."""
        for route in (lambda log: log.stops(50, NUMBER), lambda log: log.around(50)):
            log = Log()
            log.target(50, NUMBER)
            route(log)
            for t in (60, 63, 90):
                self.assertEqual((log.said(t, "Invented Planet"), log.where(t)), ([], "To Invented Planet"))
            self.assertEqual(log.kept.rows, {})
            log.said(100, None, "cooldown", None)
            self.assertEqual(log.where(100), "To an unnamed place")
            self.assertEqual(log.said(130, STREAM, eta=1.0), [])
            log.said(131, None, "cooldown", None)
            self.assertEqual(log.arrive(132), ["Quantum target: %s" % STREAM, "Arrived at %s" % STREAM])
            self.assertEqual(log.kept.get(NUMBER), (None, STREAM))

    def test_a_target_on_the_ground_of_nyx_is_a_site_on_nyx_i(self):
        log = Log()
        log.target(50, NUMBER)
        log.start(50, NUMBER, "Levski")
        self.assertEqual(log.where(51), "To an unnamed place", "the route has not said where it is")
        log.stops(51, NUMBER)
        self.assertEqual(log.where(52), "To a site on Nyx I")
        q = log.state.quantum
        self.assertEqual(views._capital(q["target"], log.state.jump_word(q)), "A site on Nyx I", "as a heading")
        log.said(60, "Nyx I")
        self.assertEqual(log.where(60), "To a site on Nyx I", "the planet on the way says less")
        log.said(90, STREAM)
        self.assertEqual(log.where(90), "To " + STREAM)
        for start in ("New Babbage", "Somewhere Else", None):                    # Stanton: which planet is not known
            log = Log()
            log.target(50, NUMBER)
            if start:
                log.start(50, NUMBER, start)
            log.stops(50, NUMBER)
            self.assertEqual(log.where(51), "To an unnamed place", start)

    def test_a_false_arrival_on_the_way_names_nothing(self):
        for t, eta in ((131, 40.0), (145, 1.0), (131, None)):                         # far from the end, long after, no time
            log = Log()
            log.target(50, NUMBER)
            log.stops(50, NUMBER)
            log.said(130, "Invented Planet", eta=eta)
            self.assertEqual((log.arrive(t), log.kept.rows), (["Arrived at an unnamed place"], {}), (t, eta))

    def test_the_newer_word_wins_and_one_place_by_two_names_is_one(self):
        kept = KeptPlaces()
        kept.learn(NUMBER, 1000.0, code=STATION)
        log = Log(kept=kept)
        self.assertEqual(log.target(50, NUMBER), ["Quantum target: %s" % STATION_NAME])
        self.assertEqual((log.said(60, STATION_NAME), log.said(63, STATION_NAME)), ([], []))
        self.assertEqual(log.kept.get(NUMBER)[0], STATION)
        log.said(70, STREAM)
        self.assertEqual(log.said(73, STREAM), ["Quantum target: %s" % STREAM])       # the stream says otherwise
        self.assertEqual((log.where(74), log.kept.get(NUMBER)), ("To %s" % STREAM, (None, STREAM)))
        log.arrive(80)
        log.move(100, tp.ARC_L1)                                                      # and the arrival after it
        self.assertEqual(log.kept.get(NUMBER), (STATION, STREAM))
        log.move(200, "0", tp.SPACE)
        log.target(300, NUMBER)
        log.said(310, STREAM)
        self.assertEqual((log.said(313, STREAM), log.where(314)), ([], "To %s" % tp.NAMES.short(STATION)))

    def test_never_over_the_logs_own_pair(self):
        log = Log()
        log.host(10, tp.HUB, NUMBER)
        log.target(50, NUMBER)
        log.said(60, STREAM)
        self.assertEqual((log.said(63, STREAM), log.where(64)), ([], "To Burchard's Main Site"))

    def test_a_target_with_a_code_is_left_alone(self):
        log = Log()
        log.target(50, "LOC_RR_S3_L1")
        log.said(60, STREAM)
        self.assertEqual((log.said(63, STREAM), log.kept.rows), ([], {}))
        self.assertNotIn(STREAM, log.where(64))


class TheTable(unittest.TestCase):
    def test_the_logs_pairs_are_kept_and_two_names_name_neither(self):
        log = Log()
        log.host(10, tp.HUB, NUMBER)
        self.assertEqual(log.kept.get(NUMBER), (tp.HUB, None))
        self.assertEqual(Log(kept=log.kept).target(50, NUMBER), ["Quantum target: Burchard's Main Site"])
        log.host(12, "levski_all-001", NUMBER)
        self.assertEqual(log.kept.get(NUMBER), (None, None))
        self.assertEqual(Log(kept=log.kept).target(50, NUMBER), ["Quantum target: an unnamed place"])

    def test_a_kept_name_the_log_contradicts_changes_everywhere(self):
        kept = KeptPlaces()
        kept.learn(NUMBER, 1000.0, code=STATION)
        log = Log(kept=kept)
        log.target(50, NUMBER)
        log.arrive(90)
        self.assertEqual(log.host(95, tp.HUB, NUMBER), ["Quantum target: Burchard's Main Site", "Arrived at Burchard's Main Site"])
        self.assertEqual((log.at[0], log.kept.get(NUMBER)), ("Burchard's Main Site", (tp.HUB, None)))

    def test_older_words_are_passed_over_and_a_repeat_is_no_change(self):
        k = KeptPlaces()
        k.learn(NUMBER, 5000.0, code="B")
        k.learn(NUMBER, 4000.0, code="A")
        self.assertEqual(k.get(NUMBER), ("B", None))
        k.changed = False
        k.learn(NUMBER, 5000.0 + KEPT_FRESH_S - 1, code="B")
        self.assertFalse(k.changed)
        k.learn(NUMBER, 5000.0 + KEPT_FRESH_S, code="B")
        self.assertTrue(k.changed)

    def test_bounded_the_oldest_go(self):
        k = KeptPlaces()
        with mock.patch("scdash.names.MAX_KEPT", 5), mock.patch("scdash.names.KEPT_SLACK", 2):
            for n in range(6):
                k.learn(str(900000000200 + n), 2e9 - n, code="A")                     # the first told is the newest
        self.assertEqual(sorted(k.rows), ["900000000200", "900000000201", "900000000202"])

    def test_the_file_there_and_back(self):
        k, back = KeptPlaces(), KeptPlaces()
        k.learn(NUMBER, 1.8e9, code=STATION)
        k.learn(OTHER, 1.8e9, name=STREAM)
        self.assertEqual(back.take(json.loads(json.dumps(k.out()))), 0)
        self.assertEqual((back.rows, back.changed), (k.rows, False))
        t = "2026-12-22T10:00:00Z"
        bad = {"x": {"code": "A", "t": t}, "0": {"code": "A", "t": t}, "1": None, "2": {"code": 5, "t": t}, "3": {"code": "A"},
               "4": {"name": "a\u202eb", "t": t}, "5": {"name": "n" * 100, "t": t}, "6": {"code": "", "t": t}}
        self.assertEqual(back.take({"places": bad}), len(bad))
        for raw in (None, [], {"places": []}, {}):
            self.assertEqual(back.take(raw), 0)
        self.assertEqual(back.rows, k.rows)

    def test_a_code_the_table_lost_names_nothing(self):
        kept = KeptPlaces()
        kept.learn(NUMBER, 1000.0, code="NoSuchPlace_001")
        self.assertEqual(Log(kept=kept).target(50, NUMBER), ["Quantum target: an unnamed place"])


class TheService(unittest.TestCase):
    """The file, and the stream's reading handed on."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="scdash-places-")
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.path = self.data / config.PLACES_NAME

    def service(self):
        settings, notes = config.load_settings(self.data, {})
        svc = service.Service(self.data, None, settings, notes=notes, names=tp.NAMES)
        self.addCleanup(lambda: [h.close() for h in list(svc.log.handlers)])
        return svc

    def test_saved_read_again_and_merged(self):
        svc = self.service()
        self.assertIsNone(tp.NAMES.kept, "the table handed in stays as it was")
        svc.names.kept.learn(NUMBER, 1.8e9, code=STATION)
        seeded = KeptPlaces()
        seeded.learn(OTHER, 1.8e9, name=STREAM)
        service.write_json(self.path, seeded.out())                                   # `scdash.py places`, meanwhile
        svc._places_turn(False, 1.8e9, 100.0)
        again = self.service().names.kept
        self.assertEqual((again.get(NUMBER), again.get(OTHER)), ((STATION, None), (None, STREAM)))
        svc.names.kept.learn("900000000144", 1.8e9, code=STATION)
        svc._places_turn(False, 1.8e9, 100.0 + config.PLACES_SAVE_SECONDS - 1)
        self.assertTrue(svc.names.kept.changed, "not saved again yet")
        svc._places_turn(False, 1.8e9, 100.0 + config.PLACES_SAVE_SECONDS)
        self.assertFalse(svc.names.kept.changed)

    def test_a_damaged_file_is_moved_aside(self):
        self.path.write_text("not json", encoding="utf-8")
        svc = self.service()
        svc.names.kept.learn(NUMBER, 1.8e9, code=STATION)
        self.assertTrue(svc._save_places())
        self.assertEqual((self.data / "places.damaged.json").read_text(encoding="utf-8"), "not json")
        self.assertIn(NUMBER, json.loads(self.path.read_text(encoding="utf-8"))["places"])

    def test_the_streams_word_reaches_the_state(self):
        svc = self.service()
        got = []
        svc.reader = types.SimpleNamespace(state=types.SimpleNamespace(stream_destination=lambda *a: got.append(a) or ["x"]))
        svc.game_running, svc._dirty = True, False
        svc._ro_model = {"stale": False, "qt": {"state": "traveling", "eta_s": 9.0}, "texts": {"destination": STREAM}}
        svc._places_turn(False, 5.0, 1.0)
        self.assertEqual((got, svc._dirty), ([(5.0, "traveling", STREAM, 9.0)], True))
        svc._places_turn(True, 6.0, 2.0)                                              # still reading the log: not handed on
        self.assertEqual(len(got), 1)
        for model in (None, dict(svc._ro_model, stale=True), {"qt": None}):
            svc._ro_model = model
            svc._places_turn(False, 7.0, 3.0)
            self.assertEqual(got[-1], (7.0, None, None, None))


class TheCommand(unittest.TestCase):
    def test_every_log_once(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("scdash_cli_places", str(HERE.parent / "scdash.py"))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        one = Log()
        lines = []
        with mock.patch.object(one.parser, "lines", side_effect=lambda raw, at: lines.extend(raw)):
            one.line(0, 'BackupNameAttachment=" Build(1) 19 Dec 26 (02 00 00)"  -- used by backup system')
            one.target(50, NUMBER)
            one.host(80, tp.HUB, NUMBER)
            one.target(200, OTHER)
        with tempfile.TemporaryDirectory(prefix="scdash-places-") as tmp:
            live, data = Path(tmp) / "LIVE", Path(tmp) / "data"
            (live / "logbackups").mkdir(parents=True)
            data.mkdir()
            (live / "logbackups" / "Game Build(1) 19 Dec 26 (02 00 00).log").write_bytes(b"\r\n".join(lines) + b"\r\n")
            out = io.StringIO()
            with redirect_stdout(out), mock.patch.object(cli, "_live_for_logs", return_value=live):
                self.assertEqual(cli.main(["places", "--data", str(data)]), 0)
            self.assertIn("1 logs read: 2 places were quantum targets logged as a number, 1 of them are named now and 1 are not.",
                          out.getvalue())
            kept = KeptPlaces()
            kept.take(json.loads((data / config.PLACES_NAME).read_text(encoding="utf-8")))
            self.assertEqual(kept.get(NUMBER), (tp.HUB, None))


if __name__ == "__main__":
    unittest.main()
