"""Day and night on Nyx I (plan T1108, stage S; T1119): the sun's math, the sightings, `board.daylight` with each job's
site from its map marker, the service, the command.

The bodies' figures, the places and the times something was seen are the plan's (`Fixtures`, `TheUsersMorning`); the log
lines are invented, in the real lines' shape. Run:
    python -m unittest discover -s dashboard/tests -p "test_daylight.py"
"""
import io
import json
import math
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import scdash_testlib as lib  # noqa: E402,F401  (the browser tripwire)
import test_place_numbers as tp  # noqa: E402
import test_service_helpers  # noqa: E402,F401  (it switches the actions step off)
import test_recordread as trr  # noqa: E402
from scdash import board, config, daylight, events, recordread, service  # noqa: E402
from scdash.refdata import RefData  # noqa: E402
from scdash.state import MAX_PLANETS, MAX_SPOTS  # noqa: E402

PST = timezone(timedelta(hours=-8))
SITES = tp.REF.day_sites(tp.NAMES)
NYX_I = SITES.bodies["nyx-i"]
BUILD = NYX_I["checked_change"]
W9, W9_CODE = "covalex-center-w9ig05", "location_ht_a_habitation_xl_hub_001 (Covalex Center W9IG05)"
FARM, FARM_CODE = "spinebreak-farm", "location_ht_a_agriculture_s_002 (Spinebreak Farm)"
CYCLE = ["light", "sunrise", "sunset", "dark"]
NYX_NUMBER = "900000000070"                                       # the planet's entity number on the server
JOB_A, JOB_B = "b0000001-0000-4000-8000-000000000001", "b0000002-0000-4000-8000-000000000002"


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp()


def pst(text):
    return datetime.fromisoformat(text).replace(tzinfo=PST).timestamp()


def body(hours, star_lon, star_lat, start_deg):
    return {"name": "X", "system": "Y", "hours": hours, "star_lon": star_lon, "star_lat": star_lat, "start_deg": start_deg,
            "err_min": 8, "checked_change": "1"}


def spot(on, lon, lat):
    return types.SimpleNamespace(lon=lon, lat=lat, angles=daylight.angles(on, lat))


MORNING = pst("2026-12-23T07:00:00")                   # dark at W9IG05; its next change is `light`, at 7:14.7
SUNRISE = daylight.near(NYX_I, SITES.by_place[W9], "sunrise", MORNING)
SUNSET = daylight.near(NYX_I, SITES.by_place[W9], "sunset", SUNRISE + 4464)


class TheSun(unittest.TestCase):
    HURSTON = (2.48, 174.187, 12.884, 117.481)
    NYX = (2.48, 149.6073, 0.0, 117.481)
    ROWS = ((HURSTON, 0, 0, "2026-07-10T12:00:00", -105.875, -15.465),
            (HURSTON, -77.5, 30, "2026-12-23T15:15:00", 57.270, 34.607),
            ((2.48, 11.573, 8.542, 117.481), 120, -60, "2027-03-01T03:00:00", 12.157, 20.777),
            ((3.11, 128.202, 5.596, 178.718), -77.5, 30, "2026-12-23T15:15:00", 53.608, 34.065),
            ((3.11, 124.767, 0, 178.718), -77.5, 30, "2026-12-23T15:15:00", 50.173, 33.688),
            (NYX, -152.6945, -49.3619, "2026-12-23T14:09:50", -94.453, -2.899),
            (NYX, -152.6945, -49.3619, "2026-12-23T15:15:00", 107.885, -11.538),
            (NYX, -152.6945, -49.3619, "2026-12-23T15:20:00", 95.789, -3.766))

    def test_the_plans_fixtures(self):
        for on, lon, lat, t, h, alt in self.ROWS:
            b = body(*on)
            self.assertAlmostEqual(daylight.hour_angle(b, lon, utc(t)), h, delta=0.02, msg=(on, t))
            self.assertAlmostEqual(daylight.height(b, lon, lat, utc(t)), alt, delta=0.02, msg=(on, t))

    def test_the_table_and_the_place(self):
        self.assertEqual(tuple(NYX_I[k] for k in ("hours", "star_lon", "star_lat", "start_deg")), self.NYX)
        s = SITES.by_place[W9]
        self.assertAlmostEqual(s.lon, -152.6945, delta=0.001)
        self.assertAlmostEqual(s.lat, -49.3619, delta=0.001)
        self.assertEqual((s.name, s.sub, s.hall), ("Covalex Center W9IG05", "Prosperous Mission", True))

    def test_the_users_morning(self):
        first = daylight.light(NYX_I, SITES.by_place[W9], MORNING)[0]
        self.assertEqual((first["state"], first["next"]), ("dark", "light"))
        self.assertTrue(pst("2026-12-23T07:09:00") <= first["next_ms"] / 1000 <= pst("2026-12-23T07:21:00"))
        for place, t, state in ((W9, "2026-12-23T06:18:46", "dark"), (W9, "2026-12-23T06:21:50", "dark"),
                                (W9, "2026-12-22T20:43:22", "dark"), ("holcomb-territories", "2026-12-22T18:24:58", "dark"),
                                (W9, "2026-12-22T13:28:41", "dark"), (W9, "2026-12-21T19:33:18", "dark"),
                                ("nam-s-hub", "2026-12-21T10:18:33", "dawn")):
            self.assertEqual(daylight.light(NYX_I, SITES.by_place[place], pst(t))[0]["state"], state, (place, t))

    def test_all_four_changes_on_both_sides(self):
        """At the very ms of a change the state is the new one, a ms before it the old one; the sun stands at the
        change's height then; the four come in the day's order and each is the next one of its kind."""
        turned = {"light": ("dark", "dawn"), "sunrise": ("dawn", "day"), "sunset": ("day", "dusk"), "dark": ("dusk", "dark")}
        for on, lon, lat in ((NYX_I, -152.6945, -49.3619), (body(*self.HURSTON), -77.5, 30), (body(3.11, 11, 8, 178), 120, -40)):
            s, start = spot(on, lon, lat), MORNING
            for shift in (0.0, 6.5):
                for k in range(9):
                    now = start + k * on["hours"] * 400
                    got, _ = daylight.light(on, s, now, shift)
                    names = [n for n, _ in got["changes"]]
                    i = CYCLE.index(names[0])
                    self.assertEqual(names, CYCLE[i:] + CYCLE[:i])
                    self.assertEqual([ms for _, ms in got["changes"]], sorted(ms for _, ms in got["changes"]))
                    self.assertEqual([got["next"], got["next_ms"], got["then"], got["then_ms"]], got["changes"][0] + got["changes"][1])
                    for name, ms in got["changes"]:
                        self.assertTrue(now < ms / 1000 <= now + on["hours"] * 3600 + 0.001)
                        self.assertAlmostEqual(daylight.height(on, lon, lat, ms / 1000, shift), daylight.CHANGES[name][0], delta=0.01)
                        either = tuple(daylight.light(on, s, (ms + d) / 1000 + 1e-5, shift)[0]["state"] for d in (-1, 0))
                        self.assertEqual(either, turned[name], name)
                        side = [daylight.height(on, lon, lat, ms / 1000 + d, shift) for d in (-60, 60)]
                        self.assertEqual(side[1] > side[0], name in ("light", "sunrise"))

    def test_the_same_change_has_the_same_ms_whenever_it_is_asked(self):
        s = SITES.by_place[W9]
        got = {daylight.light(NYX_I, s, MORNING + i * 7.3)[0]["next_ms"] for i in range(100)}
        self.assertEqual(len(got), 1)

    def test_near_a_pole_what_does_not_happen_is_left_out(self):
        on = body(*self.NYX)
        s = spot(on, 0, 80)                                               # never 12 degrees under: no first or last light
        self.assertEqual([n for n, a in s.angles.items() if a is None], ["light", "dark"])
        states = set()
        for k in range(60):
            now = MORNING + k * 149
            got, until = daylight.light(on, s, now)
            self.assertEqual(sorted(n for n, _ in got["changes"]), ["sunrise", "sunset"])
            self.assertEqual(got["state"], "day" if daylight.height(on, 0, 80, now) >= 0 else
                             "dusk" if daylight.hour_angle(on, 0, now) < 0 else "dawn")
            states.add(got["state"])
            after = daylight.light(on, s, until / 1000 - 0.01)[0]["state"], daylight.light(on, s, until / 1000 + 0.01)[0]["state"]
            self.assertEqual(after[0], got["state"], "it holds until then")
        self.assertEqual(states, {"day", "dusk", "dawn"})
        for on, lat, state in ((body(2.48, 0, 20, 0), 90, "day"), (body(2.48, 0, 20, 0), -90, "dark"), (body(2.48, 0, 20, 0), 88, "day")):
            got, until = daylight.light(on, spot(on, 0, lat), MORNING)
            self.assertEqual((got["state"], got["next"], got["next_ms"], got["then"], got["changes"], until), (state, None, None, None, [], None))


def seen(saw, t, place=W9, change=BUILD, by="claude"):
    return {"t": int(round(t * 1000)), "place": place, "saw": saw, "by": by, "change": change}


def lamp(t, change=BUILD):
    return seen("lamp_on", t, change=change, by="lamp")


class TheSightings(unittest.TestCase):
    """R6 to R8: what moves the clock, and what it is worth."""

    def judge(self, *lines, change=BUILD, after=60):
        now = max((x["t"] / 1000 for x in lines), default=MORNING) + after
        return daylight.judge(lines, SITES, "nyx-i", change, now)

    def test_one_sunrise_six_minutes_late(self):
        got = self.judge(seen("sunrise", SUNRISE + 360))
        self.assertAlmostEqual(got["shift"], 3.66, delta=0.01)                       # beside the model's own weight
        self.assertEqual((got["err_min"], got["state"], got["saw"]), (4, "checked", "sunrise"))
        self.assertEqual(daylight.trust(got, PST)["text"], "Sunrise seen Dec 23: right to about 4 min")
        late = daylight.light(NYX_I, SITES.by_place[W9], MORNING, got["shift"])[0]
        self.assertAlmostEqual(dict(map(tuple, late["changes"]))["sunrise"] / 1000, SUNRISE + 3.66 * 60, delta=1)

    def test_three_with_a_wild_one(self):
        turn = NYX_I["hours"] * 3600
        lines = [seen("sunrise", SUNRISE + 300), seen("sunset", SUNSET + 240), seen("sunrise", SUNRISE + turn + 24 * 60)]
        got = self.judge(*lines, change=BUILD)
        self.assertAlmostEqual(got["shift"], (300 + 240) / 60 / 16 / (2 / 16 + 1 / 25), delta=0.01)
        self.assertEqual(got["err_min"], 3)
        self.assertEqual(got["saw"], "sunset", "the one that counts names the trust")
        two = self.judge(lines[0], lines[2])
        self.assertAlmostEqual(two["shift"], (5 + 24) / 16 / (2 / 16 + 1 / 25), delta=0.01, msg="of two neither is the wild one")
        apart = self.judge(seen("sunrise", SUNRISE - 300), lines[2])
        self.assertAlmostEqual(apart["shift"], (-5 + 24) / 16 / (2 / 16 + 1 / 25), delta=0.01, msg="nor with 29 minutes between them")

    def test_the_weights_the_far_ones_and_the_newest_six(self):
        got = self.judge(seen("light", daylight.near(NYX_I, SITES.by_place[W9], "light", SUNRISE) - 300))
        self.assertAlmostEqual(got["shift"], -5 / 36 / (1 / 36 + 1 / 25), delta=0.01)
        self.assertEqual((got["err_min"], got["state"]), (4, "worked_out"))
        self.assertEqual(self.judge(seen("sunrise", SUNRISE + 38 * 60)), self.judge(), "38 min off says nothing")
        self.assertEqual(self.judge(seen("sunrise", SUNRISE + 36 * 60))["state"], "checked")
        turn = NYX_I["hours"] * 3600
        lines = [seen("sunrise", SUNRISE + k * turn + (600 if k == 0 else 0)) for k in range(7)]
        self.assertAlmostEqual(self.judge(*lines)["shift"], 0, delta=0.01, msg="the seventh is too old")
        self.assertGreater(self.judge(*lines[:6])["shift"], 1)

    def test_a_new_build_is_unchecked_until_something_is_seen_on_it(self):
        old = seen("sunrise", SUNRISE + 360)
        self.assertEqual(self.judge(), {"shift": 0.0, "err_min": 8, "state": "worked_out", "saw": None, "seen_t": None})
        self.assertEqual(daylight.trust(self.judge())["text"], "Worked out, right to about 8 min")
        got = self.judge(old, change="99")
        self.assertEqual((got["state"], got["shift"], got["err_min"]), ("unchecked", 0.0, 30))
        self.assertEqual(daylight.trust(got)["text"], "Not checked since the patch")
        got = self.judge(old, seen("sunset", SUNSET - 600, change="99"), change="99")
        self.assertAlmostEqual(got["shift"], -10, delta=0.01, msg="the model has no weight on a build it was not checked on")
        self.assertEqual((got["state"], got["err_min"]), ("checked", 4))
        got = self.judge(seen("dark", SUNSET + 460, change="99"), change="99")
        self.assertEqual((got["state"], got["err_min"]), ("worked_out", 6))

    def test_lamp_twice_in_the_clocks_daylight(self):
        noon = (SUNRISE + SUNSET) / 2
        self.assertEqual(self.judge(lamp(noon), lamp(noon + 9 * 60))["state"], "worked_out")
        got = self.judge(lamp(noon), lamp(noon + 11 * 60))
        self.assertEqual((got["state"], daylight.trust(got)["text"]), ("doubtful", "LAMP went on twice in its daylight"))
        self.assertEqual(self.judge(lamp(noon), lamp(noon + 660), seen("sunset", SUNSET))["state"], "checked", "seen since: settled")
        self.assertEqual(self.judge(seen("sunrise", SUNRISE), lamp(noon), lamp(noon + 660))["state"], "doubtful")
        night = SUNSET + 2000
        self.assertEqual(self.judge(lamp(night), lamp(night + 660))["state"], "worked_out")
        self.assertEqual(self.judge(lamp(SUNSET - 60), lamp(SUNSET - 720))["state"], "worked_out", "too low a sun to tell")

    def test_lamp_counts_for_a_day(self):
        noon, day = (SUNRISE + SUNSET) / 2, 86400
        two = lamp(noon), lamp(noon + 660)
        self.assertEqual(self.judge(*two, after=day - 661)["state"], "doubtful")
        self.assertEqual(self.judge(*two, after=day - 659)["state"], "worked_out", "the first of the two is a day old")
        turns = 10 * NYX_I["hours"] * 3600                                                          # a day later, at noon
        self.assertEqual(self.judge(lamp(noon), lamp(noon + turns))["state"], "worked_out", "never twice in one day")
        self.assertEqual(self.judge(seen("sunrise", SUNRISE), after=9 * day)["state"], "checked", "what was seen stays")

    def test_lamp_in_the_clocks_night_on_a_new_build(self):
        night = SUNSET + 2000
        self.assertEqual(self.judge(lamp(night, "99"), lamp(night + 540, "99"), change="99")["state"], "unchecked")
        got = self.judge(lamp(night, "99"), lamp(night + 600, "99"), change="99")
        self.assertEqual((got["state"], got["err_min"]), ("worked_out", 8))

    def test_when_lamp_is_worth_a_line(self):
        s, noon, night = SITES.by_place[W9], (SUNRISE + SUNSET) / 2, SUNSET + 2000
        home, new = self.judge(), self.judge(change="99")
        self.assertEqual([daylight.lamp_tells(c, NYX_I, s, t) for c in (home, new) for t in (noon, night, SUNSET + 30)],
                         [True, False, False, True, True, False])

    def test_the_file(self):
        with tempfile.TemporaryDirectory(prefix="scdash-day-") as d:
            f = daylight.Sightings(Path(d) / daylight.NAME)
            self.assertTrue(f.refresh(SITES))
            self.assertEqual((f.lines, f.skipped), ([], 0))
            f.add(SUNRISE, W9, "sunrise", "claude", BUILD)
            text = f.path.read_bytes()
            self.assertEqual((text.count(b"\n"), text[-1:], json.loads(text)), (1, b"\n", seen("sunrise", SUNRISE)))
            bad = [b"not json", b"[1]", b'{"t": 5}', json.dumps(seen("sunrise", SUNRISE, place="nowhere")).encode(),
                   json.dumps(seen("moonrise", SUNRISE)).encode(), json.dumps(dict(seen("dark", SUNRISE), saw=["dark"])).encode(),
                   json.dumps(dict(seen("dark", SUNRISE), t="5")).encode(), b"\xff\xfe"]
            f.path.write_bytes(text + b"\n".join(bad) + b"\n\n" + b'{"t": 1797999999000, "pla')    # ... and one cut short
            self.assertTrue(f.refresh(SITES))
            self.assertEqual((len(f.lines), f.skipped), (1, len(bad) + 1))
            f.add(SUNSET, W9, "sunset", "page", BUILD)                                             # not lost with the cut one
            self.assertTrue(f.refresh(SITES))
            self.assertEqual([x["saw"] for x in f.lines], ["sunrise", "sunset"])
            self.assertFalse(f.refresh(SITES))
            self.assertEqual([f.had(SUNSET + d, W9, "sunset") for d in (0, 1199, -1199, 1201)], [True, True, True, False])
            self.assertFalse(f.had(SUNSET, W9, "dark") or f.had(SUNSET, FARM, "sunset"))
            with mock.patch.object(daylight, "MAX_READ", 200):
                f.path.touch()
                f._sig = None
                f.refresh(SITES)
                self.assertEqual([x["saw"] for x in f.lines], ["sunset"], "its newest part alone")


class Log(tp.Log):
    """test_place_numbers' log, with contracts, and the board built from it."""

    def notice(self, t, text, mission, objective=""):
        return self.line(t, '[Notice] <SHUDEvent_OnNotification> Added notification "%s: " [46] to queue. New queue size: 1, '
                            "MissionId: [%s], ObjectiveId: [%s] [Team_X]" % (text, mission, objective))

    def job(self, t, mission, title, *objectives):
        self.notice(t, "Contract Accepted:  " + title, mission)
        for i, text in enumerate(objectives):
            self.notice(t + 1 + i, "New Objective: " + text, mission, "o%d" % i)

    def done(self, t, mission, text, objective):
        return self.notice(t, "Objective Complete: " + text, mission, objective)

    def planet(self, t, name="nyx1", number=NYX_NUMBER):
        return self.line(t, "[Notice] <Planet Update Branch Inputs> Planet '%s' (entity %s) first update: tech type 2, server no "
                            "[Team_PlanetTech][Planet]" % (name, number))

    def marker(self, t, mission, pos, objective="o0", zone=NYX_NUMBER):
        return self.line(t, "[Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: missionId [%s], generator "
                            "name [Example_CareerBoard], contract [CB_Example_E], contractDefinitionId[%s], objectiveId [%s], "
                            "markerEntityId [6906], zoneHostId [%s], position [x: %f, y: %f, z: %f] [Team_MissionFeatures][Missions]"
                         % ((mission, JOB_B, objective, zone) + tuple(pos)))

    def camp(self, mission, pos, t=20, title="Missing: A Miner"):
        """A job as the log has one: its marker, the notice, an objective that names no place."""
        self.marker(t, mission, pos)
        self.job(t, mission, title, "Go To Campsite")

    def over(self, t, mission, how):
        return self.line(t, "[Notice] <EndMission> Ending mission for player. MissionId[%s] Player[x] PlayerId[1] "
                            "CompletionType[%s] Reason[x] [Team_X]" % (mission, how))

    def to(self, t, code, number="900000000142"):
        self.host(t, code, number)
        return self.target(t + 1, number)

    def at(self, t, code, number="900000000142"):
        self.to(t, code, number)
        return self.arrive(t + 60)

    def board(self, t, hint=None, **kw):
        self.now = self.state.session["start"] + t
        return board.build(self.state, None, None, self.now, True, PST, hints={"daylight": hint}, **kw)

    def day(self, t, hint=None):
        got = self.board(t, hint)
        assert not got["problems"], got["problems"]
        return got["daylight"]


def clocks(shift=0.0, ask=True, state="worked_out"):
    return {"ask": ask, "clocks": {"nyx-i": {"shift": shift, "err_min": 8, "state": state, "saw": None, "seen_t": None}}}


def off(place, meters, turn=330.0):
    """A spot this far from a place, along the ground, in the direction `turn` (degrees)."""
    at, up = SITES.by_place[place].at, math.hypot(*SITES.by_place[place].at)
    n = [v / up for v in at]
    flat = math.hypot(n[0], n[1])
    east = (-n[1] / flat, n[0] / flat, 0.0)
    north = (n[1] * east[2] - n[2] * east[1], n[2] * east[0] - n[0] * east[2], n[0] * east[1] - n[1] * east[0])
    a = math.radians(turn)
    return tuple(c + meters * (math.cos(a) * e + math.sin(a) * o) for c, e, o in zip(at, east, north))


def farmland():
    """A log at Levski, on a server whose sign-in has named the planets."""
    log = Log()
    log.planet(5)
    log.planet(5, "OOC_Stanton_1_Hurston", "900000000071")
    log.move(10, tp.LEVSKI)
    return log


class TheJobs(unittest.TestCase):
    """T1119: where a job is, from its map marker; the words of its objectives when there is none."""

    def rows(self, log, t=60):
        got = log.day(t)
        return [(r["place"], r["name"]) for r in got["rows"]] if got else None

    def test_the_markers_line(self):
        pos = (-576444.26624, -307806.214118, -761325.644534)
        log = farmland()
        log.camp(JOB_A, pos)
        c = log.state.contracts[JOB_A]
        self.assertEqual(log.state.marker_spot(c), {"id": "o0", "planet": "nyx1", "pos": pos, "open": True, "done": None})
        self.assertNotIn("_spots", log.state.to_dict(private=True)["contracts"][0])
        text = ("missionId [%s], generator name [G], contract [C], contractDefinitionId[%s], objectiveId [%s], markerEntityId [4470], "
                "zoneHostId [900000000007]" % (JOB_A, JOB_B, JOB_B))
        base = ("s", 0, 1.0)
        for tail, want in ((", position [x: 1, y: -2.5, z: 0] [Team_X]", (JOB_B, "900000000007", (1.0, -2.5, 0.0))),
                           (", [Team_X]", (None, None, None)), (", position [x: nan, y: 1, z: 2] [Team_X]", (None, None, None))):
            ev = events._h_marker(types.SimpleNamespace(text="Creating objective marker: " + text + tail), base)
            self.assertEqual((ev.mission_id, ev.contract, ev.objective_id, ev.zone, ev.pos), (JOB_A, "C") + want, tail)
            self.assertEqual(events.event_from_dict(json.loads(json.dumps(ev.to_dict()))), ev)

    def test_a_marker_at_a_place_is_that_places_row(self):
        log = farmland()
        log.camp(JOB_A, SITES.by_place[FARM].at)
        self.assertEqual([(r["place"], r["name"], r["why"], r["job"], r["contract"], r["contracts"]) for r in log.day(60)["rows"]],
                         [(FARM, "Spinebreak Farm", "job", "Missing: A Miner", JOB_A, [JOB_A])])
        for m, want in ((299, (FARM, "Spinebreak Farm")), (301, (None, "Near Spinebreak Farm"))):
            log = farmland()
            log.camp(JOB_A, off(FARM, m))
            self.assertEqual(self.rows(log), [want], m)

    def test_a_site_goes_before_the_town_it_is_in(self):
        town = next(s for s in SITES.by_place.values() if s.kind == "settlement" and s.at and
                    any(x.kind == "outpost" and x.at and 100 < math.dist(x.at, s.at) < 200 for x in SITES.by_place.values()))
        self.assertEqual(SITES.spot("nyx-i", town.at).kind, "outpost")

    def test_a_camp_has_the_light_of_its_own_spot(self):
        log, pos = farmland(), off(FARM, 2380)
        log.camp(JOB_A, pos)
        r = log.day(60)["rows"][0]
        self.assertEqual({k: r[k] for k in ("place", "name", "sub", "why", "job", "contract", "contracts")},
                         {"place": None, "name": "Near Spinebreak Farm", "sub": "2.4 km, Keern Region · Forest", "why": "job",
                          "job": "Missing: A Miner", "contract": JOB_A, "contracts": [JOB_A]})
        lon, lat = daylight.lonlat(pos)
        want = daylight.light(NYX_I, spot(NYX_I, lon, lat), log.now)[0]
        self.assertEqual({k: r[k] for k in want}, want)
        self.assertNotEqual(want["next_ms"], daylight.light(NYX_I, SITES.by_place[FARM], log.now)[0]["next_ms"])
        self.assertEqual(SITES.spot("nyx-i", off(FARM, 644)).sub, "640 m, Keern Region")
        before = log.board(r["next_ms"] / 1000 - 1 - log.state.session["start"])
        self.assertLessEqual(before["next_change_ms"], r["next_ms"], "the board is built again at its change")

    def test_only_a_planets_own_frame_is_a_spot(self):
        """The number of the marker's zone has to be the planet's by the log's own word: a town's frame is not, nor is
        another planet's, whose ground can be as far from its center; and it stands on the ground."""
        at = SITES.by_place[FARM].at
        for zone, pos in (("900000000072", (9227.5, 5550.3, 575.3)), ("900000000072", at), ("900000000071", at),
                          (NYX_NUMBER, tuple(v * 1.05 for v in at)), (NYX_NUMBER, (9227.5, 5550.3, 575.3))):
            log = farmland()
            log.marker(20, JOB_A, pos, zone=zone)
            log.job(20, JOB_A, "Missing: A Miner", "Go To Campsite")
            self.assertIsNone(log.day(60), (zone, pos))
        log = farmland()
        log.camp(JOB_A, at)
        log.marker(40, JOB_A, (9227.5, 5550.3, 575.3), "o9", zone="900000000072")          # near the town: its own frame
        self.assertEqual(self.rows(log), [(FARM, "Spinebreak Farm")], "the planet's stays")

    def test_words_alone_the_longest_name_and_never_a_towns(self):
        log = farmland()
        log.job(20, JOB_A, "Clear Them Out", "Go to Raven's Lab", "Report in at Spinebreak Farm")
        self.assertEqual(self.rows(log), [(FARM, "Spinebreak Farm")])
        log = farmland()
        log.job(20, JOB_A, "Clear Them Out", "Go to Prosperous Mission")
        self.assertIsNone(log.day(100), "a town is not a site")

    def test_a_marker_written_again_after_a_relog_is_one_spot(self):
        log = farmland()
        log.camp(JOB_A, off(FARM, 2400.0))
        log.marker(40, JOB_A, off(FARM, 2400.0), "p0")
        self.assertEqual([s["id"] for s in log.state.contracts[JOB_A]["_spots"]], ["p0"])

    def test_the_row_follows_the_newest_marker_of_what_is_left_to_do(self):
        log = farmland()
        farm, lab = (SITES.by_place[p].at for p in (FARM, "raven-s-lab"))
        log.marker(20, JOB_A, farm, "o0")
        log.job(20, JOB_A, "Track Down a Man", "Go There", "Find the Intel")
        log.done(30, JOB_A, "Go There", "o0")
        self.assertEqual(self.rows(log), [(FARM, "Spinebreak Farm")], "it goes on where the marker was")
        log.marker(40, JOB_A, farm, "p0")                                                  # after a relog, new numbers
        log.notice(40, "New Objective: Go There", JOB_A, "p0")
        log.done(45, JOB_A, "Go There", "p0")
        log.marker(50, JOB_A, lab, "p1")
        log.notice(50, "New Objective: Go to Him", JOB_A, "p1")
        self.assertEqual(self.rows(log), [("raven-s-lab", "Raven's Lab")])
        log.done(55, JOB_A, "Go to Him", "p1")
        self.assertEqual(self.rows(log), [("raven-s-lab", "Raven's Lab")], "never back to a marker written before the relog")
        log = farmland()
        log.marker(20, JOB_A, farm, "o0")
        log.marker(20, JOB_A, lab, "o1")
        log.job(20, JOB_A, "Two Places", "Go to One", "Go to the Other")
        self.assertEqual(self.rows(log), [("raven-s-lab", "Raven's Lab")])
        log.done(30, JOB_A, "Go to the Other", "o1")
        self.assertEqual(self.rows(log), [(FARM, "Spinebreak Farm")], "the one still to do")

    def test_a_completed_push_closes_its_marker_too(self):
        log = farmland()
        for i, p in enumerate((FARM, "raven-s-lab")):
            log.marker(20, JOB_A, SITES.by_place[p].at, "o%d" % i)
        log.job(20, JOB_A, "Two Places", "Go to One", "Go to the Other")
        log.line(30, "[Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id %s - objective_id o1 - state "
                     "MISSION_OBJECTIVE_STATE_COMPLETED - created 1 - flags=A| [Team_X]" % JOB_A)
        self.assertEqual(self.rows(log), [(FARM, "Spinebreak Farm")])

    def test_the_words_where_no_marker_tells(self):
        log = farmland()
        log.job(20, JOB_A, "Clear the Farm", "Go to Spinebreak Farm")
        self.assertEqual(self.rows(log), [(FARM, "Spinebreak Farm")], "no marker at all")
        log.marker(30, JOB_A, SITES.by_place["raven-s-lab"].at, "o9")
        self.assertEqual(self.rows(log), [("raven-s-lab", "Raven's Lab")], "an open marker goes first")
        log.done(40, JOB_A, "Go to the Lab", "o9")
        self.assertEqual(self.rows(log), [(FARM, "Spinebreak Farm")], "the words of what is still to do")
        log.done(50, JOB_A, "Go to Spinebreak Farm", "o0")
        self.assertEqual(self.rows(log), [("raven-s-lab", "Raven's Lab")], "with all done, the last marker")

    def test_two_jobs_at_one_spot_share_a_row(self):
        log = farmland()
        log.camp(JOB_A, off(FARM, 2380), 20, "Missing: One")
        log.camp(JOB_B, off(FARM, 2380 + 250), 30, "Missing: Two")
        rows = log.day(60)["rows"]
        self.assertEqual([(r["name"], r["job"], sorted(r["contracts"])) for r in rows],
                         [("Near Spinebreak Farm", "Missing: Two", sorted([JOB_A, JOB_B]))])
        log = farmland()
        log.camp(JOB_A, off(FARM, 2380), 20, "Missing: One")
        log.camp(JOB_B, off(FARM, 2380 + 350), 30, "Missing: Two")
        self.assertEqual([r["contracts"] for r in log.day(60)["rows"]], [[JOB_B], [JOB_A]])

    def test_a_job_that_is_over_leaves_with_its_spot(self):
        log = farmland()
        log.camp(JOB_A, off(FARM, 2380))
        self.assertEqual(len(log.day(60)["rows"]), 1)
        log.over(70, JOB_A, "Complete")
        self.assertIsNone(log.day(80))

    def test_at_most_eight_rows(self):
        log, names = farmland(), sorted(s.place for s in SITES.by_place.values() if s.hall)[:10]
        for i, p in enumerate(names):
            log.camp("b00000%02d-0000-4000-8000-000000000001" % (i + 10), SITES.by_place[p].at, 20 + i)
        got = [r["place"] for r in log.day(60)["rows"]]
        self.assertEqual((daylight.MAX_ROWS, got), (8, names[:1:-1]), "the jobs touched last")

    def test_what_is_kept_is_bounded(self):
        log = farmland()
        log.job(20, JOB_A, "A Long Job", "Go To Campsite")
        for i in range(MAX_SPOTS + 4):
            log.marker(21 + i, JOB_A, off(FARM, 500 * (i + 1)), "m%d" % i)
        self.assertEqual([s["id"] for s in log.state.contracts[JOB_A]["_spots"]], ["m%d" % i for i in range(4, MAX_SPOTS + 4)])
        for i in range(MAX_PLANETS + 5):
            log.planet(50, "nyx1", str(910000000000 + i))
        self.assertEqual(len(log.state.planets), MAX_PLANETS)
        log.marker(51, JOB_B, SITES.by_place[FARM].at, zone=str(910000000000 + MAX_PLANETS + 4))
        self.assertIsNotNone(log.state.marker_spot(log.state.contracts[JOB_B]))


class TheBoard(unittest.TestCase):
    def test_every_hall_says_its_ground(self):
        """The user, Dec 23: the forest hides the turrets of Keern Region; the ground stands beside each hall's town."""
        rows, _ = daylight.halls(SITES, "nyx-i", 1.7e9, 0.0)
        said = {r["name"]: r["sub"] for r in rows}
        self.assertEqual((len(said), {x.rsplit(" · ", 1)[1].lower() for x in said.values()}), (25, daylight.LANDS))
        self.assertEqual((said["Burchard's Main Site"], said["Covalex Center W9IG05"]), ("Liar's Ford · Desert", "Prosperous Mission · Forest"))
        s = daylight.Site()
        s.sub, s.land = None, None
        self.assertIsNone(s.under)
        s.land = "swamp"
        self.assertEqual(s.under, "Swamp")

    def test_nothing_at_levski_and_the_site_when_heading_there(self):
        log = Log()
        log.move(10, tp.LEVSKI)
        self.assertIsNone(log.day(20))
        log.to(30, W9_CODE)
        got = log.day(40)
        self.assertEqual([(r["place"], r["why"], r["name"], r["sub"], r["job"], r["contract"]) for r in got["rows"]],
                         [(W9, "heading", "Covalex Center W9IG05", "Prosperous Mission · Forest", None, None)])
        self.assertEqual((got["body"], got["turn_min"], got["ask"]), ("Nyx I", 148.8, None))
        self.assertEqual(got["trust"], {"state": "unchecked", "text": "Not checked since the patch", "err_min": 30})
        r, now_ms = got["rows"][0], log.now * 1000
        self.assertEqual({k: r[k] for k in ("state", "next", "next_ms", "then", "then_ms", "changes")},
                         daylight.light(NYX_I, SITES.by_place[W9], log.now)[0])
        self.assertTrue(all(now_ms < ms <= now_ms + 8928001 for _, ms in r["changes"]))
        self.assertEqual(len(r["changes"]), 4)

    def test_heading_by_the_name_of_a_number(self):
        log = Log()
        log.move(10, tp.LEVSKI)
        log.target(30, "900000000143")
        self.assertIsNone(log.day(31), "a place with no name yet is on no planet known")
        log.state.stream_destination(log.state.session["start"] + 40, "traveling", "Spinebreak Farm", 60.0)
        self.assertEqual([(r["place"], r["why"]) for r in log.day(41)["rows"]], [(FARM, "heading")])

    def test_here_the_job_and_no_place_twice(self):
        log = Log()
        log.job(5, JOB_A, "Eliminate the Shattered Blades", "Report in", "Go to Spinebreak Farm", "Clear the Farm at Spinebreak Farm.")
        log.move(10, tp.LEVSKI)
        got = log.day(20)
        self.assertEqual([(r["place"], r["why"], r["job"], r["contract"]) for r in got["rows"]],
                         [(FARM, "job", "Eliminate the Shattered Blades", JOB_A)])
        log.at(30, W9_CODE)
        self.assertEqual([(r["place"], r["why"]) for r in log.day(100)["rows"]], [(W9, "here"), (FARM, "job")])
        log.to(110, FARM_CODE, "900000000150")
        got = log.day(120)["rows"]
        self.assertEqual([(r["place"], r["why"], r["job"], r["contract"]) for r in got],
                         [(FARM, "heading", None, None), (W9, "here", None, None)])

    def test_a_job_that_is_over_leaves(self):
        for how in ("Abandon", "Complete", "Fail"):
            log = Log()
            log.move(10, tp.LEVSKI)
            log.job(12, JOB_A, "Clear the Farm", "Go to Spinebreak Farm")
            self.assertEqual(len(log.day(20)["rows"]), 1)
            log.over(30, JOB_A, how)
            self.assertIsNone(log.day(31), how)

    def test_two_jobs_of_one_title_have_their_own_ids(self):
        """The ids are the ones the job views send, so the page can match a row with the contract it shows."""
        log = Log()
        log.move(10, tp.LEVSKI)
        log.job(12, JOB_A, "Clear the Board", "Go to Spinebreak Farm")
        log.job(16, JOB_B, "Clear the Board", "Go to Raven's Lab")
        got = log.board(20)
        rows = {r["contract"]: (r["name"], r["job"]) for r in got["daylight"]["rows"]}
        self.assertEqual(rows, {JOB_A: ("Spinebreak Farm", "Clear the Board"), JOB_B: ("Raven's Lab", "Clear the Board")})
        self.assertEqual((got["model"]["view"], got["model"]["contract"]["id"]), ("combat", JOB_B))
        log.state.contracts[JOB_B]["mission_id"] = None                                  # one the log gave no id
        got = log.board(21)
        self.assertEqual({r["contract"] for r in got["daylight"]["rows"]}, {JOB_A, "title:Clear the Board"})
        self.assertEqual(got["model"]["contract"]["id"], "title:Clear the Board")

    def test_every_contract_of_a_site_finds_its_row(self):
        """Two jobs at one site share a row, and a job's site can be where the user is or goes: the ids are on it still."""
        log = Log()
        log.move(10, tp.LEVSKI)
        log.job(12, JOB_A, "Clear the Board", "Go to Spinebreak Farm")
        log.job(16, JOB_B, "Clear the Farm", "Report in at Spinebreak Farm")
        rows = log.day(20)["rows"]
        self.assertEqual([(r["place"], r["why"], sorted(r["contracts"])) for r in rows], [(FARM, "job", sorted([JOB_A, JOB_B]))])
        log.at(30, W9_CODE)
        log.to(110, FARM_CODE, "900000000150")
        rows = {r["why"]: r for r in log.day(120)["rows"]}
        self.assertEqual((sorted(rows["heading"]["contracts"]), rows["here"]["contracts"]), (sorted([JOB_A, JOB_B]), []))

    def test_a_button_says_it_was_noted_for_twenty_minutes(self):
        body, w9 = SITES.bodies["nyx-i"], SITES.by_place[W9]
        t = daylight.near(body, w9, "sunset", SUNSET)
        ms = int(t * 1000)
        told = [(W9, "sunset", ms - 5000), (W9, "sunset", ms), (FARM, "dark", ms), (W9, "lamp_on", ms), (W9, "sunrise", ms)]
        got, edge = daylight.ask(SITES, W9, t + 60, 0.0, told)
        self.assertEqual((got["noted"], got["options"]), ({"sunset": ms}, ["sunset", "dark"]))
        early = [(W9, "sunset", ms - 600000)]                      # told ten minutes before the clock's own sunset
        got, edge = daylight.ask(SITES, W9, t + 60, 0.0, early)
        self.assertEqual((got["noted"], edge), ({"sunset": ms - 600000}, min(edge, ms + 600000)))
        self.assertLessEqual(daylight.ask(SITES, W9, t + 599, 0.0, early)[1], ms + 600000, "the page hears when it is over")
        self.assertEqual(daylight.ask(SITES, W9, t + 600.5, 0.0, early)[0]["noted"], {})

    def test_the_longest_name_that_stands_whole(self):
        self.assertEqual(SITES.told("Go to Spinebreak Farm")[1], FARM)
        self.assertEqual(SITES.told("clear SPINEBREAK FARM, then leave")[1], FARM)
        for text in ("Go to Spinebreak Farms", "Go to XSpinebreak Farm", "Go to Last Landings", ""):
            self.assertIsNone(SITES.told(text), text)
        longest = max((s for s in SITES._outposts), key=lambda x: len(x[0]))
        self.assertEqual(SITES.told("Nam's Hub or %s" % longest[0])[1], longest[1])
        self.assertEqual(SITES.told("Go to Nam’s Hub")[1], "nam-s-hub")

    def test_on_the_ground_by_town_and_region(self):
        st = types.SimpleNamespace(names=tp.NAMES)
        region = next(c for c, e in tp.NAMES.table.items() if e["name"] == "Keern Region" and "local" in e)
        town = next(c for c, e in tp.NAMES.table.items() if e["name"] == "Vera Rest" and "local" in e)
        for loc, ground, want in (("nyx1", None, None), ("nyx1", {"at": None, "town": None, "region": region}, "keern-region"),
                                  (region, {"at": None, "town": town, "region": region}, "vera-rest"),
                                  (region, {"at": W9_CODE, "town": town, "region": region}, W9),
                                  (W9_CODE, {"at": None, "town": town, "region": region}, W9),
                                  ("Nyx_Levski", {"at": None, "town": town, "region": region}, None)):
            st.location, st.ground_now = {"code": loc, "left": None}, lambda g=ground: g
            self.assertEqual(daylight.here(st, SITES), want, (loc, ground))
        st.location["code"], st.location["left"] = W9_CODE, 5.0
        self.assertIsNone(daylight.here(st, SITES))

    def test_the_planet_alone_has_the_halls_and_no_row(self):
        log = Log()
        log.storage(10, "nyx1")
        got = log.day(20)
        self.assertEqual((got["rows"], len(got["halls"]), got["ask"]), ([], 25, None))

    def test_the_halls_the_light_ones_by_what_is_left_then_the_first_to_get_light(self):
        log = Log()
        log.to(30, W9_CODE)
        for t in (40, 40 + 2300, 40 + 4700, 40 + 7000):
            got = log.day(t)["halls"]
            self.assertEqual(len({h["place"] for h in got}), 25)
            now_ms, at = log.now * 1000, [dict(map(tuple, h["changes"])) for h in got]
            lit = [h["state"] != "dark" for h in got]
            self.assertEqual(lit, sorted(lit, reverse=True), "the light ones first")
            n = sum(lit)
            self.assertTrue(0 < n < 25)
            left = [(x["dark"] - now_ms) for x in at[:n]]
            self.assertEqual(left, sorted(left, reverse=True))
            wait = [(x["light"] - now_ms) for x in at[n:]]
            self.assertEqual(wait, sorted(wait))
            for h in got:
                self.assertEqual([n for n, _ in h["changes"]][:2], [h["next"], h["then"]])

    def test_the_ground_left_is_no_place_any_more(self):
        log = Log()
        log.at(30, W9_CODE)
        self.assertEqual(log.day(100)["body"], "Nyx I")
        log.state.location["left"] = log.state.session["start"] + 105
        self.assertIsNone(log.day(110))

    def test_the_board_is_built_again_at_the_first_change_of_any_of_them(self):
        log = Log()
        log.to(30, W9_CODE)
        got = log.board(40)
        first = min(r["next_ms"] for r in got["daylight"]["rows"] + got["daylight"]["halls"])
        self.assertLess(first, got["daylight"]["rows"][0]["next_ms"], "a hall's comes first here")
        self.assertEqual(got["next_change_ms"], first)
        after = log.board(first / 1000 - log.state.session["start"])
        self.assertGreater(after["next_change_ms"], first)
        turned = [h["place"] for h, g in zip(sorted(got["daylight"]["halls"], key=lambda x: x["place"]),
                                             sorted(after["daylight"]["halls"], key=lambda x: x["place"])) if h["state"] != g["state"]]
        self.assertTrue(turned)

    def test_the_clocks_shift_moves_the_rows(self):
        log = Log()
        log.to(30, W9_CODE)
        a, b = (dict(map(tuple, log.day(40, clocks(s))["rows"][0]["changes"])) for s in (0.0, 5.0))
        self.assertEqual({round((b[n] - a[n]) / 1000) for n in CYCLE}, {300})

    def test_the_question_only_here_and_near_a_change(self):
        log = Log()
        log.at(30, W9_CODE)
        start = log.state.session["start"]
        s = SITES.by_place[W9]
        dark = daylight.near(NYX_I, s, "dark", start + 9000)
        down = daylight.near(NYX_I, s, "sunset", dark)
        dark, down = (round(x * 1000) / 1000 for x in (dark, down))

        def options(at, hint=clocks()):
            got = log.day(at - start, hint)["ask"]
            return got and (got["place"], got["options"])
        self.assertIsNone(options(down - 900.01))
        self.assertEqual(options(down - 899.99), (W9, ["sunset"]))
        self.assertEqual(options(down), (W9, ["sunset", "dark"]))
        self.assertEqual(options(down + 900.01), (W9, ["dark"]))
        self.assertIsNone(options(dark + 900.01))
        self.assertIsNone(options(down, clocks(ask=False)))
        self.assertIsNone(options(down, None))
        for at, holds in ((down - 1000, down - 900), (down - 1, down), (dark + 899, dark + 900)):    # it comes and goes on time
            self.assertLessEqual(log.board(at - start, clocks())["next_change_ms"], holds * 1000 + 1)
        log.to(dark - start, FARM_CODE, "900000000150")
        self.assertIsNotNone(options(dark + 10), "still here, though the drive is set")

    def test_with_the_region_alone_known_nothing_is_asked(self):
        """Its middle is up to 6 minutes of sun from its sites: the row stays, and what is seen there is held against nothing."""
        log = Log()
        log.storage(10, "nyx1")
        region = next(s for s in SITES.by_place.values() if s.name == "Keern Region")
        town = next(s for s in SITES.by_place.values() if s.kind == "settlement" and s.angles and not (s.town and s.town["map"]))
        start = log.state.session["start"]
        for s, name, asks in ((region, "Keern Region", False), (town, "Near " + town.name, True)):
            code = next(c for c, e in tp.NAMES.table.items() if e.get("place") == s.place and "local" in e)
            t = daylight.near(NYX_I, s, "sunset", start + 9000)
            ground = {"planet": "nyx1", "at": None, "town": code if asks else None, "region": None if asks else code, "in_town": asks,
                      "site": False, "t": start}                     # State.ground_now's shape
            with mock.patch.object(log.state, "ground_now", lambda g=ground: g):
                got = log.day(t - start, clocks())
                self.assertEqual((daylight.here(log.state, SITES), daylight.stands(log.state, SITES)), (s.place, s.place if asks else None))
            self.assertEqual([(r["place"], r["name"], r["why"]) for r in got["rows"]], [(s.place, name, "here")])
            self.assertEqual(got["ask"] and got["ask"]["place"], s.place if asks else None)

    def test_here_is_near_a_town_with_a_name_on_the_star_map_or_without(self):
        towns = [s for s in SITES.by_place.values() if s.kind == "settlement" and s.angles]
        mapped, plain = next(s for s in towns if s.town and s.town["map"]), next(s for s in towns if not (s.town and s.town["map"]))
        log = Log()
        log.storage(10, "nyx1")
        for s in (mapped, plain):
            with mock.patch.object(daylight, "here", return_value=s.place):
                self.assertEqual([r["name"] for r in log.day(40)["rows"]], ["Near " + s.name])
        with mock.patch.object(daylight, "here", return_value=FARM):
            self.assertEqual([r["name"] for r in log.day(40)["rows"]], ["Spinebreak Farm"], "a site is the place itself")

    def test_a_table_that_cannot_be_used_costs_the_block_alone(self):
        for text in ("{broken", '{"bodies": []}', '{"bodies": {"nyx-i": {"name": "Nyx I"}}}',
                     '{"bodies": {"nyx-i": %s}}' % json.dumps(dict(NYX_I, hours=0))):
            with tempfile.TemporaryDirectory(prefix="scdash-day-") as d:
                (Path(d) / "daylight.json").write_text(text, encoding="utf-8")
                ref = RefData(d)
                self.assertEqual((ref.daylight_bodies(), ref.day_sites(tp.NAMES).by_place), ({}, {}))
                log = Log()
                log.to(30, W9_CODE)
                with mock.patch.object(log.state.ref, "day_sites", ref.day_sites):
                    self.assertIsNone(log.day(40))
        log = Log()
        log.to(30, W9_CODE)
        with mock.patch.object(daylight, "halls", side_effect=KeyError("x")):
            got = log.board(40)
        self.assertEqual((got["daylight"], got["problems"]), (None, ["daylight: KeyError"]))
        self.assertIsNotNone(got["strip"])


class Stream:
    """The stream's reader as `_dl_turn` uses it."""

    def __init__(self):
        self.r = None

    def readings(self):
        return self.r, None, None


class TheService(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="scdash-day-")
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.log = Log()
        self.log.at(30, W9_CODE)
        self.log.state.session["build"] = BUILD
        s = SITES.by_place[W9]
        self.down = daylight.near(NYX_I, s, "sunset", self.log.state.session["start"] + 9000)

    def service(self, mode="live"):
        settings, notes = config.load_settings(self.data, {})
        svc = service.Service(self.data, None, settings, notes=notes, names=tp.NAMES, mode=mode)
        self.addCleanup(lambda: [h.close() for h in list(svc.log.handlers)])
        svc.reader = types.SimpleNamespace(state=self.log.state, follower=types.SimpleNamespace(sessions=1, offset=0))
        svc.game_running, svc._first_read_done, svc._user_loaded, svc.readouts = True, True, True, Stream()
        svc._ro_model = {"stale": False}
        self.now = self.down
        svc.clock = types.SimpleNamespace(now=lambda: self.now, anchor=lambda: {"rate": 1.0})
        return svc

    def lines(self):
        path = self.data / daylight.NAME
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def turn(self, svc, lamp="same", busy=False, mono=1000.0):
        if lamp != "same":
            svc.readouts.r = None if lamp == "gone" else {"light_amplification": lamp}
        svc._dl_turn(busy, self.now, mono)

    def test_lamp_from_off_to_on_and_nothing_else(self):
        svc = self.service()
        self.now = self.down - 1800                                                    # high sun: LAMP speaks against the clock
        self.turn(svc, False)
        self.turn(svc, True)
        self.assertEqual(self.lines(), [seen("lamp_on", self.now, by="lamp")])
        self.turn(svc, "same")
        for lamp_now in (None, True, "gone", True, False, None, True):                 # no reading, or a seat left, is no "off"
            self.turn(svc, lamp_now)
        self.assertEqual(len(self.lines()), 1)
        self.now += 700
        self.turn(svc, False)
        self.turn(svc, True)
        self.assertEqual(len(self.lines()), 2)
        self.assertEqual(svc.board_hints["daylight"]["clocks"]["nyx-i"]["state"], "doubtful")
        self.now = self.down + 2000                                                    # the clock's night: as it should be
        self.turn(svc, False)
        self.turn(svc, True)
        self.assertEqual(len(self.lines()), 2)

    def test_lamp_never_in_a_replay_nor_while_the_log_is_read_nor_away(self):
        svc = self.service("replay")
        self.now = self.down - 1800
        self.assertFalse(self.turn(svc, False) or svc.board_hints["daylight"]["ask"])
        self.turn(svc, True)
        svc = self.service()
        self.now = self.down - 1800
        self.turn(svc, False)
        self.turn(svc, True, busy=True)
        self.turn(svc, "same")                                                         # it was on when the log was done
        self.turn(svc, False)
        self.log.state.location["left"] = self.now
        self.turn(svc, True)
        self.assertEqual(self.lines(), [])

    def test_lamp_never_with_the_game_gone_nor_with_the_region_alone(self):
        svc = self.service()
        self.now = self.down - 1800
        self.turn(svc, False)
        svc.game_running = False                                                       # the stream's last reading lives on
        self.turn(svc, True)
        svc.game_running = True
        self.turn(svc, False)
        with mock.patch.object(daylight, "here", return_value="keern-region"):
            self.turn(svc, True)
        self.assertEqual(self.lines(), [])
        self.turn(svc, False)
        self.turn(svc, True)
        self.assertEqual(len(self.lines()), 1, "and as ever after that")

    def test_lamps_word_is_a_day_old_with_no_new_line(self):
        svc = self.service()
        self.now = self.down - 1800
        with open(self.data / daylight.NAME, "w", encoding="ascii") as f:
            f.writelines(json.dumps(lamp(self.now - back)) + "\n" for back in (700, 0))
        self.turn(svc)
        self.assertEqual(svc.board_hints["daylight"]["clocks"]["nyx-i"]["state"], "doubtful")
        before = svc._board_inputs()
        self.now += 86400 - 700 - service.DL_AGE_SECONDS
        self.assertEqual(svc._board_inputs(), before)
        self.now += 2 * service.DL_AGE_SECONDS
        self.assertNotEqual(svc._board_inputs(), before, "so the board is built again")
        self.assertEqual(svc.board_hints["daylight"]["clocks"]["nyx-i"]["state"], "worked_out")

    def test_the_page_hears_of_the_newest_fifty(self):
        with open(self.data / daylight.NAME, "w", encoding="ascii") as f:
            f.writelines(json.dumps(seen("sunset", self.down - k)) + "\n" for k in range(60, 0, -1))
        svc = self.service()
        self.turn(svc)
        told = svc.board_hints["daylight"]["told"]
        self.assertEqual((len(told), told[0], told[-1]), (50, *((W9, "sunset", int(round((self.down - k) * 1000))) for k in (50, 1))))

    def test_nothing_is_written_through_a_link(self):
        svc = self.service()
        self.turn(svc)
        svc._update_board(self.now)
        with mock.patch.object(svc, "_linked", return_value=True) as asked:
            self.assertEqual(self.post(svc, {"saw": "sunset"})[0], 503)
        asked.assert_called_once_with(svc.paths.daylight, include_self=True)
        self.assertEqual(self.lines(), [])

    def test_the_button_with_the_region_alone(self):
        svc = self.service()
        daylight.Sightings(self.data / daylight.NAME).add(self.down, "keern-region", "sunset", "claude", BUILD)
        self.turn(svc)
        with mock.patch.object(daylight, "here", return_value="keern-region"):
            svc._update_board(self.now)
            self.assertIsNone(svc.board["daylight"]["ask"])
            self.assertEqual(self.post(svc, {"saw": "sunset"})[0], 400)
        self.assertEqual(len(self.lines()), 1)

    def test_a_line_written_by_the_command_is_taken_in(self):
        svc = self.service()
        self.turn(svc)
        self.assertEqual(svc.board_hints["daylight"]["clocks"]["nyx-i"]["state"], "worked_out")
        before = svc._board_inputs()
        daylight.Sightings(self.data / daylight.NAME).add(self.down + 300, W9, "sunset", "claude", BUILD)
        self.turn(svc, mono=1000.0 + daylight.LOOK_SECONDS - 0.1)
        self.assertEqual(svc._board_inputs(), before, "not looked at yet")
        self.turn(svc, mono=1000.0 + daylight.LOOK_SECONDS)
        got = svc.board_hints["daylight"]["clocks"]["nyx-i"]
        self.assertEqual((got["state"], got["saw"]), ("checked", "sunset"))
        self.assertNotEqual(svc._board_inputs(), before, "so the board is built again")
        self.assertEqual(svc.status()["daylight"]["sightings"], 1)
        self.log.state.session["build"] = "99"
        self.turn(svc)
        self.assertEqual(svc.board_hints["daylight"]["clocks"]["nyx-i"]["state"], "unchecked")

    def post(self, svc, body):
        return svc._api_daylight(types.SimpleNamespace(json=body))

    def test_no_build_known_no_line(self):
        svc = self.service()
        self.turn(svc)
        self.log.state.session["build"] = None
        self.assertFalse(svc._dl_add(SITES, self.now, W9, "sunset", "page"))
        self.assertEqual(self.lines(), [])

    def test_the_button(self):
        svc = self.service()
        self.turn(svc)
        self.assertEqual(self.post(svc, {"saw": "sunset"})[0], 400, "nothing was asked yet")
        svc._update_board(self.now)
        self.assertEqual(svc.board["daylight"]["ask"], {"place": W9, "options": ["sunset", "dark"], "noted": {}})
        for bad in ({}, {"saw": "sunrise"}, {"saw": "lamp_on"}, {"saw": 5}, {"saw": ["sunset"]}, {"saw": "sunset", "t": 5}, []):
            self.assertEqual(self.post(svc, bad)[0], 400, bad)
        self.assertEqual(self.lines(), [])
        self.now += 240
        st, got = self.post(svc, {"saw": "sunset"})
        self.assertEqual((st, got["ok"], got["had"]), (200, True, False))
        self.assertEqual(self.lines(), [seen("sunset", self.now, by="page")])
        self.assertEqual(svc.board["daylight"]["trust"]["state"], "checked", "the answer's board has it")
        self.assertEqual(svc.board["daylight"]["ask"]["noted"], {"sunset": self.lines()[0]["t"]}, "and says it is noted")
        self.now += 1100
        st, got = self.post(svc, {"saw": "sunset"})
        self.assertEqual((st, got["had"], len(self.lines())), (200, True, 1))
        self.assertEqual(self.post(svc, {"saw": "sunrise"})[0], 400)

    def test_the_button_fails_softly_and_never_in_a_replay(self):
        svc = self.service()
        self.turn(svc)
        svc._update_board(self.now)
        with mock.patch.object(svc._dl, "add", side_effect=OSError("disk gone")):
            self.assertEqual(self.post(svc, {"saw": "sunset"})[0], 503)
        svc._busy_since = 5.0
        self.assertEqual(self.post(svc, {"saw": "sunset"})[0], 503)
        svc = self.service("replay")
        self.turn(svc)
        svc._update_board(self.now)
        self.assertEqual((svc.board["daylight"]["ask"], self.post(svc, {"saw": "sunset"})[0], self.lines()), (None, 400, []))

    def test_the_route_is_guarded_as_every_change_is(self):
        svc, routes = self.service(), {}
        svc.terminal = None
        svc._register(types.SimpleNamespace(route=lambda m, path, do, guard: routes.update({(m, path): guard}),
                                            stream=lambda *a: None))
        self.assertIs(routes["POST", "/api/daylight"], service.CHANGE)
        self.assertIs(routes["POST", "/api/daylight"], routes["POST", "/api/timers/add"])

    def test_a_fault_is_said_and_the_turn_goes_on(self):
        svc = self.service()
        with mock.patch.object(daylight, "judge", side_effect=KeyError("x")), mock.patch.object(svc, "_error") as said:
            self.turn(svc)
            self.turn(svc)
            svc._update_board(self.now)
        said.assert_called_once_with("judging the daylight clock")
        self.assertEqual((svc.board_hints["daylight"], svc.board["daylight"]), (None, None))
        self.assertIsNotNone(svc.board["strip"])
        svc = self.service()
        with mock.patch.object(svc.readouts, "readings", side_effect=KeyError("x")), mock.patch.object(svc, "_error") as said:
            self.turn(svc)
        said.assert_called_once_with("the daylight clock")

    def test_the_first_board_has_the_sightings(self):
        daylight.Sightings(self.data / daylight.NAME).add(self.down + 300, W9, "sunset", "claude", BUILD)
        svc = self.service()
        svc._update_board(self.now)
        self.assertEqual(svc.board["daylight"]["trust"]["state"], "checked")

    def test_the_universes_clock_is_recorded_once_and_when_it_moves(self):
        svc = self.service()
        marks = []
        svc._rec_on = svc._rec_asked = svc._rec_started = True
        svc._rec_mark = lambda what, fields=None: marks.append((what, fields)) if what == "universe clock" else None
        svc._rec_emit = lambda *a: None

        def turn(off, stale=False, t=1.8e12):
            svc._ro_model = {"stale": stale, "debug": {"universe_ms": int(6 * t + off)}, "stream": {"game_time_ms": int(t)}}
            with mock.patch.object(svc, "_error", side_effect=AssertionError):
                svc._rec_turn()
        turn(9000000, stale=True)
        self.assertEqual(marks, [])
        for k, off in enumerate((9000000, 9059000, 9060000, 8941000, 9060001, 9059000)):
            turn(off, t=1.8e12 + 1000 * k)                                             # it runs 6 times as fast as the real one
        for k in range(500):                                                           # and a little more [seen: 6.001]
            turn(9060001 + k, t=1.8e12 + 1400 * k)
        want = [("universe clock", {"off_ms": off, "rate": 6}) for off in (9000000, 9060001)]
        self.assertEqual(marks, want)
        svc._rec_conds = {}                                                            # a new recording
        turn(9060001)
        self.assertEqual(marks, want + want[1:])
        for model in (None, {"debug": None, "stream": None}, {"debug": {"universe_ms": None}, "stream": {"game_time_ms": 5}}):
            svc._ro_model = model
            svc._rec_turn()
        self.assertEqual(len(marks), 3)


class TheRecording(unittest.TestCase):
    """T1119: what the recordings' reader says of the universe's clock."""

    def texts(self, *lines):
        b = trr.Build()
        for m, fields in lines:
            b.add(m, "svc", what="universe clock", **fields)
        with tempfile.TemporaryDirectory(prefix="scdash-day-") as d:
            rec = recordread.Recording(b.write(Path(d)))
            self.assertEqual(rec.problems, [])
            return [e["text"] for e in recordread.entries(rec) if e["data"].get("what") == "universe clock"]

    def test_the_figure_is_printed_each_time_it_moved(self):
        self.assertEqual(self.texts((1000, {"off_ms": 21458822400643, "rate": 6}), (9000, {"off_ms": 21458822500643, "rate": 6})),
                         ["universe clock, off_ms 21458822400643, rate 6", "universe clock, off_ms 21458822500643, rate 6"])

    def test_a_flooded_recording_reads_as_one_line(self):
        old = [(1000 + 1400 * k, {"off_ms": 30449049489238 + 7000 * k}) for k in range(300)]
        self.assertEqual(self.texts(*old), ["universe clock, off_ms 30449049489238, and 299 more like it"])
        self.assertEqual(self.texts(*old[:1]), ["universe clock, off_ms 30449049489238"])
        self.assertEqual(len(self.texts(*old, (500000, {"off_ms": 5, "rate": 6}))), 2)


class TheCommand(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("scdash_script_day", HERE.parent / "scdash.py")
        self.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.script)
        tmp = tempfile.TemporaryDirectory(prefix="scdash-day-")
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.msg = None
        p = mock.patch.object(self.script.time, "time", return_value=MORNING)
        p.start()
        self.addCleanup(p.stop)
        for name, new in (("instance_info", lambda *a: {"healthy": self.msg is not None, "port": 1}),
                          ("http_call", lambda *a: (200, json.dumps(self.msg).encode()))):
            p = mock.patch.object(service, name, new)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(self.script, "_installed_change", lambda settings: BUILD)
        p.start()
        self.addCleanup(p.stop)

    def run_it(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.script.main(["sun", *args, "--data", str(self.data)]), 0)
        return out.getvalue().splitlines()

    def lines(self):
        path = self.data / daylight.NAME
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_one_place(self):
        got = self.run_it("Covalex Center W9IG05")
        self.assertRegex(got[0], r"^Covalex Center W9IG05 \(Prosperous Mission · Forest\): dark, light \d+:\d\d [AP]M \(14 min\), "
                                 r"sunrise \d+:\d\d [AP]M \(22 min\)$")
        self.assertEqual(got[1], "Worked out, right to about 8 min.")
        self.assertEqual(self.run_it("covalex", "center", "w9ig05"), got)
        with self.assertRaisesRegex(SystemExit, "did you mean Spinebreak Farm, Spinebreak Survey Site"):
            self.run_it("Spinebreak")

    def test_one_place_at_a_time_asked_about(self):
        local = datetime.fromtimestamp(SUNRISE)
        day, at = local.strftime("%Y-%m-%d"), local.strftime("%I:%M %p")
        got = self.run_it("Covalex Center W9IG05", "--time", (local + timedelta(minutes=2)).strftime("%H:%M"), "--date", day)
        self.assertRegex(got[0], r"^At \w+ \d+, \d+:\d\d [AP]M: Covalex Center W9IG05 \(Prosperous Mission · Forest\): light, sunset ")
        got = self.run_it("Covalex Center W9IG05", "--time", (local - timedelta(minutes=4)).strftime("%H:%M"))
        self.assertIn(": getting light, sunrise ", got[0], "today's, though it is still to come")
        for change, days, state_then in (("light", 0, "getting light"), ("sunset", 30, "getting dark")):
            t = datetime.fromtimestamp(daylight.near(NYX_I, SITES.by_place[W9], change, SUNRISE + days * 86400) + 120)
            got = self.run_it("Covalex Center W9IG05", "--time", t.strftime("%H:%M:%S"), "--date", t.strftime("%Y-%m-%d"))
            self.assertIn(": %s, " % state_then, got[0])
        self.assertEqual(self.lines(), [])
        for bad, why in ((["Nam's Hub", "--at", "Spinebreak Farm"], "--at goes with saw"), (["--at", "Nam's Hub"], "--at goes with saw"),
                         (["--time", at], "go with a place"), (["--date", day], "go with a place"),
                         (["Nam's Hub", "--date", day], "--date needs --time")):
            with self.assertRaisesRegex(SystemExit, why):
                self.run_it(*bad)

    def test_saw_never_writes_through_a_link(self):
        with mock.patch.object(service, "link_on_the_way", return_value=self.data / "x") as asked, self.assertRaisesRegex(SystemExit, "a link"):
            self.run_it("saw", "light", "--at", "Nam's Hub")
        asked.assert_called_once_with(self.data, self.data / daylight.NAME, include_self=True)
        self.assertEqual(self.lines(), [])

    def test_with_the_region_alone_saw_asks_where(self):
        log = Log()
        log.storage(10, "nyx1")
        with mock.patch.object(daylight, "here", return_value="keern-region"):
            self.msg = {"state": {"session": {"build": BUILD}}, "board": {"daylight": log.day(100)}}
        self.assertTrue(self.run_it()[1].startswith("  Keern Region (Forest), here: "), "the row itself stays")
        with self.assertRaisesRegex(SystemExit, "only the region you are in, Keern Region"):
            self.run_it("saw", "dark")
        self.assertEqual(self.lines(), [])
        self.run_it("saw", "dark", "--at", "Keern Region")                              # told outright it counts
        self.assertEqual(len(self.lines()), 1)

    def test_a_jobs_own_spot_is_listed(self):
        log = farmland()
        log.camp(JOB_A, off(FARM, 2380))
        self.msg = {"state": {"session": {"build": BUILD}}, "board": {"daylight": log.day(100)}}
        self.assertTrue(self.run_it()[1].startswith("  Near Spinebreak Farm (2.4 km, Keern Region · Forest), job Missing: A Miner: "), self.run_it()[1])

    def test_saw_with_no_service_needs_the_place(self):
        with self.assertRaisesRegex(SystemExit, "--at"):
            self.run_it("saw", "light")
        with self.assertRaises(SystemExit):
            self.run_it("saw", "moon", "--at", "Covalex Center W9IG05")
        self.script.time.time.return_value = SUNRISE
        local = datetime.fromtimestamp(SUNRISE - 60 * 20)
        got = self.run_it("saw", "light", "--at", "Covalex Center W9IG05", "--time", local.strftime("%I:%M %p"),
                          "--date", local.strftime("%Y-%m-%d"))
        self.assertEqual(self.lines(), [seen("light", local.replace(second=0, microsecond=0).timestamp())])
        self.assertTrue(got[0].startswith("Noted: light at Covalex Center W9IG05, "), got)
        self.assertRegex(got[1], r"^The sun runs -\d\.\d min against the model \(it was \+0\.0\)\. Worked out")
        for bad in (["--time", "later"], ["--date", "2026-12-23"], ["--time", "7:00 AM", "--date", "2030-01-01"],
                    ["--time", "7:00 AM", "--date", "tomorrow"]):
            with self.assertRaises(SystemExit):
                self.run_it("saw", "light", "--at", "Covalex Center W9IG05", *bad)
        self.assertEqual(len(self.lines()), 1)

    def test_a_time_still_to_come_today_was_yesterdays(self):
        late = datetime.fromtimestamp(MORNING + 3600)
        self.run_it("saw", "dark", "--at", "Nam's Hub", "--time", late.strftime("%H:%M"))
        self.assertAlmostEqual(self.lines()[0]["t"] / 1000, MORNING + 3600 - 86400, delta=60)
        with self.assertRaisesRegex(SystemExit, "still to come"):                      # ... unless the day is given
            self.run_it("saw", "dark", "--at", "Nam's Hub", "--time", late.strftime("%H:%M"), "--date", late.strftime("%Y-%m-%d"))

    def test_with_the_service_here_and_its_build(self):
        log = Log()
        log.at(30, W9_CODE)
        self.msg = {"state": {"session": {"build": "77"}}, "board": {"daylight": log.day(100)}}
        got = self.run_it()
        self.assertEqual(got[0], "Nyx I, one turn in 148.8 min. Not checked since the patch.")
        self.assertTrue(got[1].startswith("  Covalex Center W9IG05 (Prosperous Mission · Forest), here: dark, light "), got[1])
        self.assertEqual((got[2], len(got)), ("The guild halls:", 28))
        self.run_it("saw", "dark")
        self.assertEqual(self.lines(), [seen("dark", MORNING, change="77")])
        self.msg = None
        got = self.run_it()
        self.assertEqual(got[1], "The service is not running: where you are is not known.")


if __name__ == "__main__":
    unittest.main()
