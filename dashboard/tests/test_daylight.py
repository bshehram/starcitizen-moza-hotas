"""Day and night on every planet and moon (plans T1108, stage S, T1119 and T1144, stage B): the sun's math, the sightings,
`board.daylight` with each job's site from its map marker, the Daylight section's catalog and model, the service, the command.

The bodies' figures, the places and the times something was seen are the plans'; the log lines are invented, in the real
lines' shape. `FAR` is a small table made here of bodies beside Nyx I; `EveryBody.test_the_real_table` reads the generator's
own. Run:
    python -m unittest discover -s dashboard/tests -p "test_daylight.py"
"""
import io
import json
import math
import re
import sys
import tempfile
import types
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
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
from scdash import board, config, daylight, events, recordread, refdata, rules, service, views  # noqa: E402
from scdash.refdata import RefData  # noqa: E402
from scdash.state import MAX_PLANETS, MAX_SPOTS  # noqa: E402

PST = timezone(timedelta(hours=-8))
SITES = tp.REF.day_sites(tp.NAMES)
NYX_I = SITES.bodies["nyx-i"]
BUILD = NYX_I["checked_change"]
UNCHECKED = "Not checked on this build: may be up to 30 min off"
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
            # T1144: VerseTime's figures for the same minute (FINDINGS section 2)
            ((4.12, -121.8835, 3.9563, 221.621), 38.846, 48.042, "2026-12-25T03:20:00", -86.428, 5.328),
            ((1.82, 11.5301, 8.5030, 1.832), 146.0, -0.171, "2026-12-25T03:20:00", 149.852, -58.833),
            ((6.43, 128.4123, 5.5870, 175.383), 59.713, 43.691, "2026-12-25T03:20:00", 108.122, -9.009),
            ((2.42, 16.7702, 0.0, 346.794), 114.340, 33.829, "2026-12-25T03:20:00", 47.537, 34.113),
            ((2.37, 84.8971, 0.0, 317.295), -125.456, 20.966, "2026-12-25T03:20:00", -175.802, -68.636),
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


class TheSightings(unittest.TestCase):
    """R6: what moves the clock, and what it is worth."""

    def judge(self, *lines, change=BUILD):
        return daylight.judge(lines, SITES, "nyx-i", change)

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
        self.assertEqual(self.judge(), {"shift": 0.0, "err_min": NYX_I["err_min"], "state": "worked_out", "saw": None, "seen_t": None})
        self.assertEqual(daylight.trust(self.judge())["text"], "Worked out, right to about %d min" % NYX_I["err_min"])
        got = self.judge(old, change="99")
        self.assertEqual((got["state"], got["shift"], got["err_min"]), ("unchecked", 0.0, 30))
        self.assertEqual(daylight.trust(got)["text"], UNCHECKED)
        got = self.judge(old, seen("sunset", SUNSET - 600, change="99"), change="99")
        self.assertAlmostEqual(got["shift"], -10, delta=0.01, msg="the model has no weight on a build it was not checked on")
        self.assertEqual((got["state"], got["err_min"]), ("checked", 4))
        got = self.judge(seen("dark", SUNSET + 460, change="99"), change="99")
        self.assertEqual((got["state"], got["err_min"]), ("worked_out", 6))

    def test_old_lamp_lines_change_nothing_and_are_no_fault(self):
        """The user, Dec 24: "me pressing lamp was just messing around". Their file has such lines."""
        noon = (SUNRISE + SUNSET) / 2
        with tempfile.TemporaryDirectory(prefix="scdash-day-") as d:
            f = daylight.Sightings(Path(d) / daylight.NAME)
            f.path.write_text("".join(json.dumps(seen("lamp_on", t, by="lamp")) + "\n" for t in (noon, noon + 700, SUNSET + 2000, SUNSET + 2700)),
                              encoding="ascii")
            f.add(SUNRISE, W9, "sunrise", "claude", BUILD)
            f.refresh(SITES)
            self.assertEqual((f.lines, f.skipped), ([seen("sunrise", SUNRISE)], 0))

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
    """A log at Levski, on a server whose sign-in has named the planets; Pyro5e, Fuego, does not turn: it has no clock."""
    log = Log()
    log.planet(5)
    log.planet(5, "Pyro5e", "900000000071")
    log.move(10, tp.LEVSKI)
    return log


def nyx_state():
    """`daylight` and `next_change_ms` of the board for a log with something of everything: a jump under way, the user at a
    hall minutes after its sunset, which they pressed, a job at a place and one at a spot of its own."""
    log = farmland()
    log.camp(JOB_A, off(FARM, 2380))
    log.camp(JOB_B, SITES.by_place["raven-s-lab"].at, 25, "Missing: Another")
    log.at(30, W9_CODE)
    down = daylight.near(NYX_I, SITES.by_place[W9], "sunset", log.state.session["start"] + 9000)
    t = int(down - log.state.session["start"])
    log.to(t + 60, next(c for c, e in tp.NAMES.table.items() if e.get("place") == "nam-s-hub"), "900000000150")
    got = log.board(t + 120, dict(clocks(3.0), told=[(W9, "sunset", int(down * 1000) + 30000)]))
    assert not got["problems"], got["problems"]
    return {k: got[k] for k in ("daylight", "next_change_ms")}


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
        another body's, whose ground can be as far from its center; and it stands on the ground."""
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
        self.assertEqual((len(said), {x.rsplit(" · ", 1)[1].lower() for x in said.values()}),
                         (25, {"alpine", "arctic", "beach", "desert", "forest", "grass", "mountains", "swamp"}))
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
        self.assertEqual(got["trust"], {"state": "unchecked", "text": UNCHECKED, "err_min": 30})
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
        told = [(W9, "sunset", ms - 5000), (W9, "sunset", ms), (FARM, "dark", ms), (W9, "sunrise", ms)]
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
        for text in ("Go to Spinebreak Farms", "Go to XSpinebreak Farm", "Go to Everus Harbor", ""):
            self.assertIsNone(SITES.told(text), text)
        for names in ([x for x in SITES._outposts if x[2] is None], SITES._outposts):        # Nyx I's, and all of them, in their own letters
            longest = max(names, key=lambda x: len(x[0]))
            self.assertEqual(SITES.told("Nam's Hub or %s" % (longest[2] or longest[0]))[1], longest[1])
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


def ground(lon, lat, r):
    la, lo = math.radians(lat), math.radians(lon)
    return [round(r * math.cos(la) * math.cos(lo)), round(r * math.cos(la) * math.sin(lo)), round(r * math.sin(la))]


def far_row(name, system, *figures):
    return dict(body(*figures), name=name, system=system, err_min=30, checked_change=None)


D1, D2, D3 = ("pyro2-outpost-col-m-drlct-otpst-occ-00%d" % i for i in (1, 2, 3))              # "Derelict Outpost" on Monox
FAR = daylight.Sites(
    tp.NAMES,
    {"terminus": far_row("Terminus", "Pyro", 2.87, -45.2282, 0.0, 126.18), "yela": far_row("Yela", "Stanton", 1.82, 11.5301, 8.5030, 1.832),
     "daymar": far_row("Daymar", "Stanton", 2.48, 11.5734, 8.5423, 117.482), "monox": far_row("Monox", "Pyro", 3.11, 124.7702, 0.0, 178.721),
     "hurston": far_row("Hurston", "Stanton", 2.48, 174.1869, 12.8843, 117.481), "nyx-i": NYX_I,
     "cellin": far_row("Cellin", "Stanton", 4.45, 11.8238, 8.5096, 30.531)},
    {"hurston": {"lorville": ground(-113.617, 34.864, 1000000), "zephyr": ground(10, 85, 1000100)},
     "daymar": {"minlo-spire": ground(-81.060, 45.710, 295000), "kudre-ore": ground(20, 10, 295100)},
     "cellin": {"fetch": ground(5, 5, 260000)}, "yela": {"kosso-basin-aid-shelter": ground(40, -20, 313000)},
     "monox": {D1: ground(179, 69, 455000), D2: ground(153, -44, 455000), D3: "nowhere"}, "terminus": "nothing"})
MINLO, LORVILLE = "FOB_Abandoned_Stanton2b_FOB1", "Stanton1_Lorville"                                          # codes


def rule(p, shift_ms, now_ms, turn):
    """The page's own arithmetic on a catalog's place (plan T1144, C9 and C10): (its state, [[change, ms]] in order)."""
    if "a" in p:
        return p["a"], []
    c = dict(zip(CYCLE, p["c"]))
    ch = sorted(([k, now_ms + ((x + shift_ms - now_ms) % turn or turn)] for k, x in c.items() if x is not None), key=lambda x: x[1])
    st = {"sunset": "day", "dark": "dusk", "light": "dark", "sunrise": "dawn"}[ch[0][0]]
    for k, a, z, was, half in (("dark", "sunset", "sunrise", "dawn", "dusk"), ("sunset", "light", "dark", "dusk", "dawn")):
        if c[k] is None and st == was:                     # no change tells the middle of the night, or noon
            st = half if (now_ms - c[a] - shift_ms) % turn < ((c[z] - c[a]) % turn) / 2 else was
    return st, ch


class EveryBody(unittest.TestCase):
    """Plan T1144, stage B: the planets and moons beside Nyx I."""

    def setUp(self):
        p = mock.patch.object(tp.REF, "day_sites", return_value=FAR)
        p.start()
        self.addCleanup(p.stop)

    def model(self, log, t, hint=None):
        now = log.state.session["start"] + t
        _, facts = rules.choose(log.state, None, None, True, None, PST)
        ctx = views.Ctx(log.state, None, facts, now, PST, [])
        ctx.daylight = hint
        return views.model(ctx, "daylight")

    def test_what_is_on_the_ground_of_a_body(self):
        for code, key in ((LORVILLE, "hurston"), ("Lorville", "hurston"), ("Stanton1", "hurston"), (MINLO, "daymar"), ("Stanton2b", "daymar"),
                          ("Everus Harbor", None), ("RR_HUR_LEO", None), ("RR_HUR_L1", None), ("HDMS-Edmond", None), ("Nyx_Levski", None), (W9_CODE, "nyx-i")):
            self.assertEqual(FAR.body_of(code), key, code)
        self.assertFalse({"hdms-edmond", "everus-harbor", D3} & set(FAR.by_place), "no position, no site")
        self.assertEqual([s.place for s in FAR.places["daymar"]], ["kudre-ore", "minlo-spire"])
        self.assertEqual(FAR.order, ["nyx-i", "hurston", "cellin", "daymar", "yela", "monox", "terminus"])
        self.assertEqual([FAR.by_place[p].under for p in (D1, D2, "minlo-spire")], ["69° N, 179° E", "44° S, 153° E", None])
        self.assertEqual([k for k, h in FAR.halls.items() if h], ["nyx-i"])

    def test_a_station_over_a_body_is_on_no_ground(self):
        log = Log()
        log.at(30, "RR_HUR_LEO")
        self.assertIsNone(log.day(100))
        self.assertEqual(self.model(log, 100)["start"], {"body": "nyx-i", "name": "Nyx I", "why": None})

    def test_a_jump_to_a_moon(self):
        log = Log()
        log.move(10, tp.LEVSKI)
        log.to(30, MINLO)
        got = log.day(40)
        self.assertEqual([(r["place"], r["name"], r["why"]) for r in got["rows"]], [("minlo-spire", "Minlo Spire", "heading")])
        self.assertEqual((got["key"], got["body"], got["panel"], got["halls"], got["turn_min"]), ("daymar", "Daymar", False, [], 148.8))
        want = daylight.light(FAR.bodies["daymar"], FAR.by_place["minlo-spire"], log.now)[0]
        self.assertEqual({k: got["rows"][0][k] for k in want}, want)
        log = Log()
        log.at(30, LORVILLE)
        self.assertEqual([(r["name"], r["why"]) for r in log.day(100)["rows"]], [("Lorville", "here")], "a city is a site, not a town")
        log.to(110, "Stanton2b", "900000000150")
        got = log.day(120)
        self.assertEqual((got["key"], got["rows"]), ("daymar", []), "to the moon alone")

    def test_nyx_i_says_what_it_said(self):
        """A block as it was before T1144 (`nyx_state`, run on that code): only `key` and `panel` are new. Its times come of the
        game's positions: after a patch that moves a place of Nyx I the file is written anew."""
        was = json.loads((HERE / "daylight_fixture.json").read_text(encoding="utf-8"))
        sites = daylight.Sites(tp.NAMES, dict(FAR.bodies, **{"nyx-i": dict(NYX_I, start_deg=117.481)}))
        with mock.patch.object(tp.REF, "day_sites", return_value=sites):
            got = json.loads(json.dumps(nyx_state()))
        self.assertEqual((got["daylight"].pop("key"), got["daylight"].pop("panel")), ("nyx-i", True))
        self.assertEqual(got, was)
        self.assertTrue(was["daylight"]["ask"]["noted"] and len(was["daylight"]["rows"]) == 4, "it has something of all")

    def test_a_job_on_a_moon_while_on_nyx_i(self):
        log = farmland()
        log.planet(20, "OOC_Stanton_2b_Daymar", "900000000073")
        log.at(30, W9_CODE)
        log.marker(100, JOB_A, FAR.by_place["minlo-spire"].at, zone="900000000073")
        log.job(100, JOB_A, "Clear It", "Go There")
        self.assertEqual([(r["place"], r["why"]) for r in log.day(110)["rows"]], [(W9, "here")])
        got = self.model(log, 110, clocks(4.0))
        self.assertEqual(got["start"], {"body": "nyx-i", "name": "Nyx I", "why": "here"})
        self.assertEqual([(r["body"], r["place"], r["why"], r["contract"], r["job"]) for r in got["rows"]],
                         [("nyx-i", W9, "here", None, None), ("daymar", "minlo-spire", "job", JOB_A, "Clear It")])
        for r, shift in zip(got["rows"], (4.0, 0.0)):
            on, s = FAR.bodies[r["body"]], FAR.by_place[r["place"]]
            self.assertAlmostEqual(daylight.hour_angle(on, s.lon, r["noon_ms"] / 1000, shift), 0, delta=0.001)
            self.assertTrue(0 < r["noon_ms"] / 1000 - log.now <= on["hours"] * 3600)
            self.assertEqual(r["changes"], daylight.light(on, s, log.now, shift)[0]["changes"])
        self.assertEqual([(r["sub"], r["ground"]) for r in got["rows"]], [("Prosperous Mission · Forest", "Forest"), (None, None)])
        self.assertEqual(list(got["clocks"]), FAR.order)
        self.assertEqual((got["clocks"]["nyx-i"]["shift_ms"], got["clocks"]["daymar"]),
                         (240000, {"shift_ms": 0, "trust": {"state": "unchecked", "text": UNCHECKED, "err_min": 30}}))

    def test_the_body_the_section_opens_on(self):
        log = Log()
        self.assertEqual(self.model(log, 5)["start"], {"body": "nyx-i", "name": "Nyx I", "why": None})
        log.job(6, JOB_A, "Take It There", "Go to Kudre Ore")
        self.assertEqual(self.model(log, 10)["start"], {"body": "daymar", "name": "Daymar", "why": "job"})
        log.at(30, LORVILLE)
        self.assertEqual(self.model(log, 100)["start"], {"body": "hurston", "name": "Hurston", "why": "here"})
        log.to(110, "Stanton2c_EMShelter_KossoBasin", "900000000150")
        self.assertEqual(self.model(log, 120)["start"], {"body": "yela", "name": "Yela", "why": "heading"})
        log = Log()
        log.at(30, LORVILLE)
        log.state.location["left"] = log.state.session["start"] + 105
        self.assertEqual(self.model(log, 110)["start"], {"body": "hurston", "name": "Hurston", "why": "last"})
        with mock.patch.object(tp.REF, "day_sites", return_value=daylight.Sites(tp.NAMES, {})):
            self.assertEqual(self.model(log, 110), {"view": "daylight", "unavailable": True})

    def test_what_a_jobs_words_name(self):
        """No name two places have; a name away from Nyx I only in its own letters, one of a single word after another word."""
        for text, place in (("Go to Derelict Outpost", None), ("Go to Kudre Ore", "kudre-ore"), ("Clear out Kudre Ore.", "kudre-ore"),
                            ("find some kudre ore", None), ("Go to Fetch", "fetch"), ("Fetch the crate", None), ("Go. Fetch it", None),
                            ("go fetch the crate", None), ("Deliver to Lorville", "lorville"), ("Clear SPINEBREAK FARM", FARM)):
            self.assertEqual((FAR.told(text) or (0, None))[1], place, text)
        self.assertIsNone(FAR.named("Derelict Outpost"))
        self.assertEqual([s.place for s in FAR.called("derelict outpost")], [D1, D2])
        log = Log()
        log.job(5, JOB_A, "Clear It", "Go to Derelict Outpost")
        self.assertIsNone(log.day(20))

    def test_words_count_only_on_the_markers_body(self):
        for name, want in (("Lorville", "minlo-spire"), ("Kudre Ore", "kudre-ore")):               # Lorville is on Hurston
            log = farmland()
            log.planet(15, "OOC_Stanton_2b_Daymar", "900000000073")
            log.marker(20, JOB_A, FAR.by_place["minlo-spire"].at, "o0", zone="900000000073")
            log.job(20, JOB_A, "Pick It Up", "Go There", "Bring it to " + name)
            log.done(30, JOB_A, "Go There", "o0")
            self.assertEqual([r["place"] for r in log.day(40)["rows"]], [want])

    def test_a_sighting_settles_its_own_body_alone(self):
        """Hurston and Daymar have the same hours, and at 4.7 one moved 14 minutes, the other 29."""
        at = daylight.near(FAR.bodies["daymar"], FAR.by_place["minlo-spire"], "sunset", MORNING)
        lines = [seen("sunset", at + 25 * 60, "minlo-spire")]
        day, hur = (daylight.judge(lines, FAR, k, BUILD) for k in ("daymar", "hurston"))
        self.assertAlmostEqual(day["shift"], 25.0, delta=0.001, msg="a body never checked has no weight of its own")
        self.assertEqual((day["state"], day["err_min"]), ("checked", 4))
        self.assertEqual(hur, {"shift": 0.0, "err_min": 30, "state": "unchecked", "saw": None, "seen_t": None})
        self.assertEqual(daylight.judge(lines, FAR, "daymar", None)["state"], "unchecked", "null is no build")

    def test_a_change_25_minutes_off_is_asked_about_and_corrects_the_clock(self):
        s, on = FAR.by_place["minlo-spire"], FAR.bodies["daymar"]
        log = Log()
        log.at(30, MINLO)
        start = log.state.session["start"]
        down = daylight.near(on, s, "sunset", start + 9000)
        hint = {"ask": True, "clocks": {"daymar": daylight.judge((), FAR, "daymar", BUILD)}, "told": []}
        for off_min, asks in ((-31, False), (-25, True), (0, True), (25, True)):
            got = log.day(down + off_min * 60 - start, hint)["ask"]
            self.assertEqual("sunset" in (got or {"options": ()})["options"], asks, off_min)
        clock = daylight.judge([seen("sunset", down + 1500, "minlo-spire", by="page")], FAR, "daymar", BUILD)
        hint = {"ask": True, "clocks": {"daymar": clock}, "told": []}
        got = log.day(down + 1501 - start, hint)
        self.assertEqual((got["trust"]["state"], got["trust"]["err_min"], got["rows"][0]["state"]), ("checked", 4, "dusk"))
        self.assertIsNone(log.day(down - start, hint)["ask"], "a clock good to 4 minutes asks 15 before, no more")

    def test_of_more_than_two_changes_the_two_nearest(self):
        """A short night: four changes in the window. The two asked about are the nearest at every moment, in the order of their
        times, and the board is told when they turn into others."""
        on = FAR.bodies["yela"]
        s = spot(on, 0, 68)
        s.body = "yela"
        with mock.patch.dict(FAR.by_place, {"short": s}):
            up = daylight.near(on, s, "sunrise", MORNING)
            at = sorted((round(daylight.near(on, s, n, up - 900) * 1000), n) for n in CYCLE)
            self.assertLess(at[-1][0] - at[0][0], 60 * 60000)
            now_ms, pairs = at[0][0] - 1200000, []
            while now_ms < at[-1][0] + 1200000:
                got, edge = daylight.ask(FAR, "short", now_ms / 1000 + 1e-5, 0.0, (), 30)
                for t in (now_ms, edge - 1):
                    near2 = sorted(sorted((x for x in at if x[0] - 1800000 <= t < x[0] + 1800000), key=lambda x: (abs(x[0] - t), -x[0]))[:2])
                    self.assertEqual(got["options"], [n for _, n in near2], "they hold until the edge")
                pairs.append(tuple(got["options"]))
                now_ms = edge
            self.assertEqual({len(p) for p in pairs[1:-1]}, {2})
            self.assertGreaterEqual(len(set(pairs)), 4)

    def test_the_local_time(self):
        on, s = FAR.bodies["daymar"], FAR.by_place["minlo-spire"]
        noon = daylight._first(on, s.lon, 0.0, 5.0)
        turn = on["hours"] * 3600
        for part, want in ((0, "12:00"), (0.25, "18:00"), (0.5, "00:00"), (0.75, "06:00"), (0.5972, "02:10"), (0.5975, "02:20"), (-0.001, "11:50")):
            self.assertEqual(daylight.local_time(on, s.lon, noon + part * turn, 5.0), want, part)

    def rule_holds(self, sites):
        """The page's arithmetic from the catalog is `light()`'s own, for every place."""
        raw, rev = daylight.catalog(sites)
        doc, n = json.loads(raw), 0
        self.assertEqual((doc["rev"], [b["key"] for b in doc["bodies"]]), (rev, [k for k in sites.order if sites.places[k]]))
        for b in doc["bodies"]:
            on = sites.bodies[b["key"]]
            self.assertEqual((type(b["turn_ms"]), b["turn_ms"] / 3600000), (int, on["hours"]))
            for p in b["places"]:
                s = sites.by_place[p["p"]]
                for shift in (0.0, 7.3, -12.0):
                    for k in range(12 if None in p["c"] else 1):
                        now = 1798175456.778 + k * on["hours"] * 301
                        now_ms = math.floor(now * 1000)
                        want = daylight.light(on, s, now, shift)[0]
                        state, changes = rule(p, shift * 60000, now_ms, b["turn_ms"])
                        self.assertEqual([c for c, _ in changes], [c for c, _ in want["changes"]], p)
                        self.assertTrue(all(abs(a - z) <= 2 for (_, a), (_, z) in zip(changes, want["changes"])), p)
                        self.assertEqual("dusk" if "a" in p and want["state"] == "dawn" else want["state"], state, (p, k))
                        noon = now_ms + (p["z"] + shift * 60000 - now_ms) % b["turn_ms"]
                        self.assertAlmostEqual(daylight.hour_angle(on, s.lon, noon / 1000, shift), 0, delta=0.001)
                        n += 1
        return doc, n

    def test_the_catalog(self):
        doc, _ = self.rule_holds(FAR)
        self.assertEqual(doc["still"], [{"name": "Levski", "system": "Nyx", "say": "no day or night there"},
                                        {"name": "Fuego", "system": "Pyro", "say": "it does not turn: always light or always dark, which one is not known"}])
        by = {b["key"]: b for b in doc["bodies"]}
        self.assertNotIn("terminus", by, "no place, no row")
        self.assertEqual({k: by["hurston"][k] for k in ("name", "system", "turn_ms")}, {"name": "Hurston", "system": "Stanton", "turn_ms": 8928000})
        lor, zep = by["hurston"]["places"]
        self.assertEqual((lor["p"], lor["n"], lor["k"], set(lor)), ("lorville", "Lorville", "city", {"p", "n", "k", "c", "z"}))
        self.assertEqual((zep["k"], zep["a"], zep["c"]), ("site", "day", [None] * 4))
        self.assertEqual([(p["n"], p["s"]) for p in by["monox"]["places"]], [("Derelict Outpost", "69° N, 179° E"), ("Derelict Outpost", "44° S, 153° E")])
        nyx = {p["p"]: p for p in by["nyx-i"]["places"]}
        self.assertEqual({k: sum(1 for p in nyx.values() if p["k"] == k) for k in ("region", "hall", "site", "city")},
                         {k: sum(1 for s in SITES.by_place.values() if s.body == "nyx-i" and s.kind == kind and s.hall is hall)
                          for k, kind, hall in (("region", "region", False), ("hall", "outpost", True), ("site", "outpost", False), ("city", "", False))})
        self.assertEqual({p for p, x in nyx.items() if x.get("h") == 1},
                         {e["place"] for e in tp.NAMES.table.values() if e.get("stance") == "hostile" and e["kind"] != "settlement"})
        self.assertFalse(any("g" in b for b in doc["bodies"]))
        with mock.patch.dict(FAR.bodies["daymar"], land="desert"):
            self.assertEqual([b.get("g") for b in json.loads(daylight.catalog(FAR)[0])["bodies"]][3], "Desert", "one word for all of it")
        if NYX_I["start_deg"] == 117.481:                    # the plan's own sample
            self.assertEqual(nyx["covalex-complex-u3qn17"],
                             {"p": "covalex-complex-u3qn17", "n": "Covalex Complex U3QN17", "k": "hall", "s": "Rising Park", "g": "Desert", "r": "Planters Claim",
                              "c": [1859325, 2158822, 6622822, 6922320], "z": 4390822})
            self.assertEqual(nyx["planters-claim"], {"p": "planters-claim", "n": "Planters Claim", "k": "region", "g": "Desert",
                                                     "c": [1875901, 2175311, 6639311, 6938721], "z": 4407311})

    def test_the_ground_and_the_trees(self):
        """daylight.json's four tables of the ground (plan T1150): each figure only where there is one, the names table's own word
        before the file's, and a word the page does not have is none."""
        hur, u3, cat = {"lorville": ground(-113.617, 34.864, 1000000), "zephyr": ground(10, 40, 1000100)}, "covalex-complex-u3qn17", {}
        sites = daylight.Sites(tp.NAMES, {k: FAR.bodies[k] for k in ("nyx-i", "hurston", "daymar", "cellin")},
                               {"hurston": hur, "daymar": {"minlo-spire": ground(-81.060, 45.710, 295000), "kudre-ore": ground(20, 10, 295100)},
                                "cellin": {"fetch": ground(5, 5, 260000)}},
                               {"lands": {"hurston": {"lorville": "desert", "zephyr": "savanna"}, "daymar": {"minlo-spire": "lava", "kudre-ore": ["desert"]},
                                          "nyx-i": {W9: "snow"}, "cellin": "rock"},
                                "mixed": {"hurston": ["zephyr"], "cellin": "fetch"}, "trees": {"hurston": ["zephyr"], "cellin": {"fetch": 1}},
                                "trees_fit": {"nyx-i": [u3]}})
        for b in json.loads(daylight.catalog(sites)[0])["bodies"]:
            cat.update((p["p"], tuple(p.get(k) for k in "gtm")) for p in b["places"])
        self.assertEqual({k: cat[k] for k in ("lorville", "zephyr", "minlo-spire", "kudre-ore", "fetch", W9, u3)}, {
            "lorville": ("Desert", None, None), "zephyr": ("Savanna", 1, 1), "minlo-spire": (None,) * 3, "kudre-ore": (None,) * 3,
            "fetch": (None,) * 3, W9: ("Forest", None, None), u3: ("Desert", 2, None)})
        self.assertEqual((sites.by_place["zephyr"].under, sites.by_place[u3].under), ("Savanna", "Rising Park · Desert"), "no word of trees in it")
        near = sites.spot("hurston", tuple(ground(10, 40.5, 1000100)))
        self.assertEqual((near.name, near.ground, near.trees, near.mixed), ("Near Zephyr", "Savanna", 0, False))

    def test_a_table_from_before_the_grounds(self):
        """daylight.json without them gives the catalog it gave: the same bytes but for `g` beyond Nyx I, `t`, `m` and `rev`."""
        doc, now = json.loads((tp.REF.folder / "daylight.json").read_text(encoding="utf-8")), json.loads(daylight.catalog(SITES)[0])
        for x in ("lands", "mixed", "trees", "trees_fit"):
            self.assertTrue(doc.pop(x), x)
        for b in doc["bodies"].values():
            b.pop("land", None)
        with tempfile.TemporaryDirectory(prefix="scdash-day-") as d:
            (Path(d) / "daylight.json").write_text(json.dumps(doc), encoding="utf-8")
            raw, _ = daylight.catalog(RefData(d).day_sites(tp.NAMES))
        del now["rev"]
        for b in now["bodies"]:
            for x in [b] + b["places"]:
                for k in "tm" if b["key"] == "nyx-i" else "gtm":
                    x.pop(k, None)
        self.assertEqual(raw, daylight.encode(now)[0])

    def test_near_a_pole(self):
        """Without some of the four changes the state goes by the others; without all it is one for good."""
        hur = FAR.bodies["hurston"]
        for on, lat, gone, a in ((hur, 70, ("light", "dark"), None), (hur, -80, ("sunrise", "sunset"), None), (hur, 85, CYCLE, "day"),
                                 (hur, -90, CYCLE, "dark"), (body(2.48, 0, -5, 0), 88, CYCLE, "dusk")):
            s = daylight.Site()
            s.place, s.name, s.sub, s.kind, s.body, s.region, s.hall, s.hostile, s.land = "p", "P", None, "outpost", "x", None, False, False, None
            s.trees, s.mixed = 0, False
            s.lon, s.lat, s.angles = 30.0, lat, daylight.angles(on, lat)
            sites = types.SimpleNamespace(bodies={"x": on}, places={"x": [s]}, order=["x"], by_place={"p": s})
            doc, n = self.rule_holds(sites)
            p = doc["bodies"][0]["places"][0]
            self.assertEqual(([k for k, c in zip(CYCLE, p["c"]) if c is None], p.get("a"), n), ([k for k in CYCLE if k in gone], a, 36), lat)

    def test_the_order_of_a_list(self):
        """The page's own (`dsRank` in web/app.js): light for good, never fully dark, the most light left; twilight for good
        ends the light ones."""
        rows = [{"name": n, "state": s, "changes": c} for n, s, c in (
            ("always dusk", "dusk", []), ("dark long", "dark", [["light", 900], ["dark", 950]]), ("dark for good", "dark", []),
            ("little left", "dusk", [["dark", 100], ["light", 700]]), ("dark short", "dark", [["light", 200], ["dark", 990]]),
            ("much left", "day", [["sunset", 300], ["dark", 400]]), ("sun for good", "day", []), ("no dark", "dawn", [["sunrise", 50], ["sunset", 800]]),
            ("a place unknown", None, []))]
        self.assertEqual([r["name"] for r in sorted(rows, key=daylight._order)],
                         ["sun for good", "no dark", "much left", "little left", "always dusk", "dark short", "dark long", "dark for good", "a place unknown"])

    def test_a_body_nobody_has_checked_is_a_row(self):
        rows = {"hurston": FAR.bodies["hurston"], "daymar": {k: v for k, v in FAR.bodies["daymar"].items() if k != "checked_change"},
                "yela": dict(FAR.bodies["yela"], checked_change="")}
        with tempfile.TemporaryDirectory(prefix="scdash-day-") as d:
            (Path(d) / "daylight.json").write_text(json.dumps({"bodies": rows, "places": {"hurston": {"lorville": [1, 2, 3]}}}), encoding="utf-8")
            ref = RefData(d)
            self.assertEqual(ref.daylight_bodies(), {"hurston": FAR.bodies["hurston"]})
            self.assertEqual({p: s.at for p, s in ref.day_sites(tp.NAMES).by_place.items()}, {"lorville": (1.0, 2.0, 3.0)})

    def test_the_real_table(self):
        at = utc("2026-12-25T03:20:00")
        for place, key, lon, lat, h, alt in (("lorville", "hurston", -113.617, 34.864, -104.516, -4.188), ("new-babbage", "microtech", 38.846, 48.042, -86.428, 5.328),
                                             ("rock-bottom", "lyria", 59.713, 43.691, 108.122, -9.009), ("minlo-spire", "daymar", -81.060, 45.710, 60.313, 26.636),
                                             ("lazarus-transport-hub-phoenix-i", "pyro-i", 114.340, 33.829, 47.537, 34.113)):
            s = SITES.by_place[place]
            self.assertEqual(s.body, key)
            for got, want in ((s.lon, lon), (s.lat, lat), (daylight.hour_angle(SITES.bodies[key], s.lon, at), h), (daylight.height(SITES.bodies[key], s.lon, s.lat, at), alt)):
                self.assertAlmostEqual(got, want, delta=0.02, msg=place)
        self.assertEqual(SITES.by_place["kosso-basin-aid-shelter"].body, "yela")
        doc, _ = self.rule_holds(SITES)
        self.assertEqual((len(doc["bodies"]), sum(len(b["places"]) for b in doc["bodies"])), (27, 1166))
        gaps = [p for b in doc["bodies"] for p in b["places"] if None in p["c"]]
        self.assertEqual((len(gaps), sorted(p["a"] for p in gaps if "a" in p)), (19, ["day"] * 4 + ["dusk"] * 3))
        self.assertLess(len(daylight.catalog(SITES)[0]), 200000)
        on = {b["key"]: b["places"] for b in doc["bodies"]}
        self.assertEqual({k: b["g"] for b in doc["bodies"] for k in [b["key"]] if "g" in b},
                         {"arccorp": "City", "vatra": "Desert", "vuur": "Volcanic", "fairo": "Desert", "adir": "Desert"})
        self.assertEqual({p["p"] for k, of in on.items() if k != "nyx-i" for p in of if "g" not in p}, {p["p"] for p in on["crusader"]}, "a gas giant's four")
        self.assertEqual({(k == "nyx-i", p["t"]) for k, of in on.items() for p in of if "t" in p}, {(True, 2), (False, 1)}, "can grow, and stand")
        self.assertEqual([sum(1 for of in on.values() for p in of if p.get(k) == v) for k, v in (("t", 1), ("t", 2), ("m", 1))], [59, 167, 45])


NYX_ROWS = [e for e in tp.NAMES.table.values() if e.get("body") == "Nyx I" and e.get("local") and e.get("kind") != "settlement"]


class AnHourThere(unittest.TestCase):
    """T1178: when it is a wanted time by a place's own clock, and which places are asked about."""
    # summer time begins and ends (USA, then Europe), and an evening
    STARTS = [utc(t) for t in ("2027-03-14T09:20:00", "2027-11-07T08:20:00", "2027-03-28T00:20:00", "2026-10-25T00:20:00", "2026-12-26T07:50:00")]
    PLACES = ("kosso-basin-aid-shelter", W9, "rock-bottom")          # Yela turns in 1.82 h, Nyx I in 2.48, Lyria in 6.43

    def test_the_moment(self):
        """The next one after now, to the minute of the local day; and what STATE.md tells the page to do gives the same."""
        z = {p["p"]: p["z"] for b in json.loads(daylight.catalog(SITES)[0])["bodies"] for p in b["places"]}
        for place in self.PLACES:
            s = SITES.by_place[place]
            on, turn = SITES.bodies[s.body], SITES.bodies[s.body]["hours"] * 3600000
            for now in self.STARTS + [MORNING + k * 611.7 for k in range(12)]:
                for hour in (0.0, 5.5, 12.0, 22.0, 23 + 59 / 60):
                    for shift in (0.0, 7.3):
                        ms, about = daylight.at_local(on, s.lon, hour, now, shift)
                        self.assertTrue(0 < ms - now * 1000 <= turn, (place, now, hour, ms))
                        self.assertFalse(about)
                        read = (12 - daylight.hour_angle(on, s.lon, ms / 1000, shift) / 15 - hour + 12) % 24 - 12
                        self.assertLess(abs(read) * 3600, 1, "a second of the local day")
                        if hour in (12.0, 22.0):
                            self.assertEqual(daylight.local_time(on, s.lon, (ms + 1) / 1000, shift), "%d:00" % hour)
                        now_ms = math.floor(now * 1000)
                        self.assertAlmostEqual(now_ms + (z[place] + shift * 60000 + (hour - 12) / 24 * turn - now_ms) % turn, ms, delta=3)
                        row = daylight.local_row(SITES, place, hour, now, shift, 0)
                        self.assertEqual((row["at_ms"], row["now"], row["state"]), (ms, False, daylight.light(on, s, ms / 1000, shift)[0]["state"]))
        self.assertEqual({daylight.local_row(SITES, W9, h, MORNING, 0.0, 0)["state"] for h in (0.0, 12.0)}, {"dark", "day"})

    def test_about_now_is_as_near_as_the_clock_is_good(self):
        s, turn = SITES.by_place[W9], NYX_I["hours"] * 3600
        at = daylight.at_local(NYX_I, s.lon, 22.0, MORNING)[0]
        for minutes, err, want in ((-7, 8, (0, True)), (7, 8, (0, True)), (-9, 8, (0, False)), (9, 8, (turn, False)), (-7, 0, (0, False)),
                                   (0, 0, (0, True)), (29, 30, (0, True)), (-turn / 60 + 29, 30, (-turn, True))):
            ms, about = daylight.at_local(NYX_I, s.lon, 22.0, at / 1000 + minutes * 60, 0.0, err)
            self.assertEqual((round((ms - at) / 1000), about), want, (minutes, err))
        rows = daylight.local_listing(SITES, "nyx-i", 22.0, MORNING, 0.0, 8)
        self.assertEqual(len(rows), len(SITES.places["nyx-i"]))
        about = [r for r in rows if r["now"]]
        self.assertEqual(rows[:len(about)], about)
        self.assertTrue(about and any(r["at_ms"] < MORNING * 1000 for r in about))
        for part in ([abs(r["at_ms"] - MORNING * 1000) for r in about], [r["at_ms"] for r in rows[len(about):]]):
            self.assertEqual(part, sorted(part))
        self.assertTrue(all(abs(r["at_ms"] / 1000 - MORNING) <= 480 for r in about) and rows[len(about)]["at_ms"] / 1000 > MORNING + 480)

    def test_near_a_pole_it_is_light_at_ten(self):
        self.assertEqual([daylight.local_row(FAR, p, 22.0, MORNING, 0.0, 0)["state"] for p in ("zephyr", "minlo-spire")], ["day", "dark"])

    def test_each_way_to_write_it(self):
        for text, want in (("22:00", 22), ("22", 22), ("10pm", 22), ("10 PM", 22), ("10:30 pm", 22.5), ("10:30PM", 22.5), ("midnight", 0), ("Noon", 12),
                           ("12am", 0), ("12:15 am", 0.25), ("12pm", 12), ("0", 0), ("00:00", 0), (" 7:05 ", 7 + 5 / 60), ("7", 7), ("1 am", 1), ("23:59", 23 + 59 / 60)):
            self.assertEqual(daylight.hour_of(text), want, text)
        for text in ("", "24", "24:00", "13pm", "0am", "22:60", "22:5", "pm", "10:30 xm", "ten", "-3", "22:00:00", "10 30", "1e1", "\u0662\u0662", "noonish"):
            self.assertIsNone(daylight.hour_of(text), text)

    def test_which_places(self):
        """Each filter alone, all pairs and all together, against the names table's own rows; open ground as the page has it."""
        cat = {p["p"]: p for b in json.loads(daylight.catalog(SITES)[0])["bodies"] for p in b["places"]}
        self.assertGreater(len(NYX_ROWS), 600)
        ways = {"region": ("Planters Claim", lambda e: "Planters Claim" in (e.get("region"), e["name"] if e["kind"] == "region" else None)),
                "halls": (True, lambda e: e.get("guild_hall") is True), "hostile": (True, lambda e: e.get("stance") == "hostile"),
                "land": ("Desert", lambda e: e.get("land") == "desert"),
                "open": (daylight.NO_TREES, lambda e: "g" in cat[e["place"]] and "t" not in cat[e["place"]] and e.get("land") != "forest")}
        for n in range(1 << len(ways)):
            use = [k for i, k in enumerate(ways) if n >> i & 1]
            if {"land", "open"} <= set(use):
                continue
            only = {"land" if k == "open" else k: ways[k][0] for k in use}
            want = {e["place"] for e in NYX_ROWS if all(ways[k][1](e) for k in use)}
            for rows in (daylight.listing(SITES, "nyx-i", MORNING, 0.0, **only), daylight.local_listing(SITES, "nyx-i", 22.0, MORNING, 0.0, 8, **only)):
                self.assertEqual((len(rows), {r["place"] for r in rows}), (len(want), want), use)
            self.assertTrue(want or {"halls", "hostile"} <= set(use) or "open" in use, use)
        self.assertEqual({s.name for s in daylight.picked(SITES, "hurston", land="Forest")}, {p["n"] for p in cat.values() if p.get("g") == "Forest"
                                                                                              and p["p"] in {s.place for s in SITES.places["hurston"]}})
        trees = [s for s in SITES.places["hurston"] if s not in daylight.picked(SITES, "hurston", land=daylight.NO_TREES)]
        self.assertEqual({s.place for s in trees}, {s.place for s in SITES.places["hurston"] if s.ground in ("Forest", "Savanna", None) or s.trees})
        self.assertEqual(daylight.picked(SITES, "hurston", region="Planters Claim"), [])
        with mock.patch.dict(FAR.bodies["daymar"], land="desert"):
            self.assertEqual([len(daylight.picked(FAR, "daymar", land=w)) for w in ("Desert", daylight.NO_TREES, "Snow")], [2, 2, 0], "the body's own word")
        self.assertEqual(daylight.picked(FAR, "daymar", land=daylight.NO_TREES), [], "a ground not known is not known to be open")

    def test_the_words_that_mean_a_region(self):
        names = ["Eastern Expanse", "Keern Region", "Unified Autonomous Region", "Expanse"]
        for text, want in (("keern REGION", [1]), ("  keern ", [1]), ("region", [1, 2]), ("expanse", [3]), ("ern ex", [0]), ("mars", []), ("", []), (" ", [])):
            self.assertEqual(daylight.meant(text, names), [names[i] for i in want], text)

    def test_the_first_sixty_are_of_every_region(self):
        for rows in (daylight.listing(SITES, "nyx-i", MORNING, 0.0), daylight.local_listing(SITES, "nyx-i", 22.0, MORNING, 0.0, 8)):
            got, part = daylight.spread(SITES, rows, 60), lambda r: SITES.by_place[r["place"]].part
            self.assertLess(len({part(r) for r in rows[:60]}), 4, "why it is done")
            self.assertEqual((len(got), [r for r in rows if r in got]), (60, got), "in the order they had")
            n = Counter(map(part, got))
            self.assertEqual((len(n), n.pop(None), set(n.values())), (9, 1, {7, 8}), "the memorial has no region")
            for p, k in n.items():
                self.assertEqual([r for r in got if part(r) == p], [r for r in rows if part(r) == p][:k], "the first of each")
            self.assertEqual(daylight.spread(SITES, rows, len(rows)), rows)
        rows = daylight.listing(SITES, "hurston", MORNING, 0.0)
        self.assertEqual(daylight.spread(SITES, rows, 60), rows[:60], "no regions: the first ones")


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
        svc.game_running, svc._first_read_done, svc._user_loaded = True, True, True
        self.now = self.down
        svc.clock = types.SimpleNamespace(now=lambda: self.now, anchor=lambda: {"rate": 1.0})
        return svc

    def lines(self):
        path = self.data / daylight.NAME
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def turn(self, svc, mono=1000.0):
        svc._dl_turn(mono)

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
        with mock.patch.object(svc._dl, "refresh", side_effect=KeyError("x")), mock.patch.object(svc, "_error") as said:
            self.turn(svc)
        said.assert_called_once_with("the daylight clock")

    def test_the_catalog_is_built_once_and_a_fault_costs_it_alone(self):
        svc, routes = self.service(), {}
        svc.terminal = None
        svc._register(types.SimpleNamespace(route=lambda m, path, do, guard: routes.update({(m, path): (do, guard)}), stream=lambda *a: None))
        get, guard = routes["GET", "/api/catalog/daylight"]
        self.assertIs(guard, service.READ)
        self.assertEqual(get(None)[0], 503, "not built yet")
        others = [mock.patch.object(service.catalogslib, "build_" + n, return_value=(b"{}", "r")) for n in ("contracts", "goods", "blueprints")]
        for p in others + [mock.patch.object(service.shoplib, "build_shops", return_value=(b"{}", "r"))]:
            p.start()
            self.addCleanup(p.stop)
        with mock.patch.object(daylight, "catalog", side_effect=KeyError("x")):
            svc._build_catalogs()
        self.assertEqual((get(None), svc._api_guild(None)[0]), ((503, {"error": "the catalog could not be built: KeyError"}), 200))
        svc = self.service()
        svc._build_catalogs()
        status, (raw, kind, _) = svc._api_catalog_daylight(None)
        self.assertEqual((status, kind), (200, "application/json; charset=utf-8"))
        self.assertEqual(raw, daylight.catalog(SITES)[0])
        self.assertEqual(svc.catalogs["daylight"]["rev"], json.loads(raw)["rev"])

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
        self.assertEqual(got[1], "Worked out, right to about %d min." % NYX_I["err_min"])
        self.assertEqual(self.run_it("covalex", "center", "w9ig05"), got)
        with self.assertRaisesRegex(SystemExit, "did you mean Spinebreak Farm, Spinebreak Survey Site"):
            self.run_it("Spinebreak")

    def test_a_planets_places(self):
        with mock.patch.object(refdata.RefData, "day_sites", lambda ref, names: FAR):
            got = self.run_it("daymar")
            self.assertEqual((got[0], len(got)), ("Daymar, one turn in 148.8 min. %s." % UNCHECKED, 3))
            want = [(r["name"], daylight.local_time(FAR.bodies["daymar"], FAR.by_place[r["place"]].lon, MORNING))
                    for r in daylight.listing(FAR, "daymar", MORNING, 0.0)]
            for line, (name, local) in zip(got[1:], want):
                self.assertRegex(line, r"^  %s: [a-z ]+, \w+ \d+:\d\d [AP]M \(\d+ min\), \w+ \d+:\d\d [AP]M \(\d+ min\), local %s$" % (name, local))
            self.assertTrue(self.run_it("Daymar", "--time", "9:00 PM")[0].startswith("At "))
            got = self.run_it("Nyx", "I")
            self.assertEqual((len(got), got[-1]), (62, '  583 more. One region: --region "Holcomb Territories". The guild halls: --halls. All of them: --all.'))
            self.assertTrue(self.run_it("Lorville")[0].startswith("Lorville: "))
            with self.assertRaisesRegex(SystemExit, "2 places are called 'Derelict Outpost': say which by its id: %s \\(Monox, 69° N, 179° E\\); %s" % (D1, D2)):
                self.run_it("Derelict Outpost")
            self.assertTrue(self.run_it(D1)[0].startswith("Derelict Outpost (69° N, 179° E): "))
            self.assertTrue(self.run_it()[0].startswith("Nyx I, "), "by itself: the planet of the guild halls")
            self.run_it("saw", "dark", "--at", "Kudre Ore")
            self.assertEqual(self.lines(), [seen("dark", MORNING, "kudre-ore")])
            log = Log()
            with mock.patch.object(tp.REF, "day_sites", return_value=FAR):
                log.at(30, LORVILLE)
                self.msg = {"state": {"session": {"build": BUILD}}, "board": {"daylight": log.day(100)}}
            got = self.run_it()
            self.assertEqual((got[0][:9], got[1][:18], len(got)), ("Hurston, ", "  Lorville, here: ", 2))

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

    def refused(self, *args):
        """What the command says of an ask it cannot answer; it ends with 2 and prints nothing else."""
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as no:
            self.script.main(["sun", *args, "--data", str(self.data)])
        self.assertEqual((no.exception.code, out.getvalue()), (2, ""), args)
        return err.getvalue().strip()

    def names(self, lines):
        by = {s.name: s for s in SITES.places["nyx-i"]}
        return [by[line.strip().split(" (")[0].split(": ")[0]] for line in lines]

    def test_some_of_its_places(self):
        head = "Nyx I, one turn in 148.8 min. Worked out, right to about %d min." % NYX_I["err_min"]
        nyx, want = SITES.places["nyx-i"], {r["place"]: r for r in daylight.listing(SITES, "nyx-i", MORNING, 0.0)}
        for args, keep in ((["--region", "planters claim"], lambda s: s.part == "Planters Claim"), (["--region", "PLANT"], lambda s: s.part == "Planters Claim"),
                           (["--halls"], lambda s: s.hall), (["--hostile"], lambda s: s.hostile), (["--ground", "desert"], lambda s: s.ground == "Desert"),
                           (["--ground", "no-trees"], lambda s: s.ground not in (None, "Forest") and not s.trees), ([], lambda s: True),
                           (["--halls", "--region", "planters", "--ground", "Desert"], lambda s: s.hall and s.part == "Planters Claim" and s.ground == "Desert"),
                           (["--hostile", "--region", "planters"], lambda s: s.hostile and s.part == "Planters Claim")):
            some = {s.place for s in nyx if keep(s)}
            for more in ([], ["--local", "22"]):
                got = self.run_it("Nyx I", *args, "--all", *more)
                self.assertEqual((got[0], len(got), {s.place for s in self.names(got[1:])}), (head, len(some) + 1, some), args + more)
                if not more:
                    self.assertEqual([s.place for s in self.names(got[1:])], [p for p in want if p in some])
                got = self.run_it("Nyx I", *args, *more)
                self.assertEqual(len(got), min(len(some), 60) + 1 + (len(some) > 60))
        self.assertRegex(self.run_it("Nyx I", "--hostile")[-1], r'^  184 more\. One region: --region "[A-Z][a-z]+ [A-Z][a-z]+"\. All of them: --all\.$')
        self.assertRegex(self.run_it("Nyx I", "--region", "Western Expanse")[-1], r"^  \d+ more\. All of them: --all\.$")
        self.assertEqual(self.run_it("Hurston")[-1], "  5 more. All of them: --all.")
        self.assertEqual({s.part for s in self.names(self.run_it("Nyx I")[1:61])} - {None}, {s.part for s in nyx} - {None})

    def test_when_it_is_ten_there(self):
        """The printed minute, by this PC's clock, is one at which the place's own clock reads 22:00: over midnight, and where
        summer time begins and ends."""
        eve = datetime.fromtimestamp(MORNING).replace(hour=23, minute=40, second=17).timestamp()
        about = 0
        for now in [eve] + AnHourThere.STARTS:
            self.script.time.time.return_value = now
            for name in ("Nyx I", "Lyria"):
                key, times = SITES.body_named(name), []
                err = NYX_I["err_min"] if name == "Nyx I" else 30
                got = self.run_it(name, "--local", "22:00", "--all")
                self.assertEqual(len(got), len(SITES.places[key]) + 1)
                want = daylight.local_listing(SITES, key, 22.0, now, 0.0, err)
                for line, r in zip(got[1:], want):
                    self.assertTrue(line.startswith("  " + r["name"]), line)
                    m = re.search(r": 22:00 there (?:about now \((\d+:\d\d [AP]M)\)|at (\d+:\d\d [AP]M), in (?:(\d+) h )?(\d+) min), "
                                       r"(light|dark|getting dark|getting light) then$", line)
                    self.assertTrue(m, line)
                    self.assertEqual((m[1] is not None, m[5]), (r["now"], self.script.SUN_STATES[r["state"]]))
                    s, on = SITES.by_place[r["place"]], SITES.bodies[key]
                    first = math.floor(now / 60) * 60 + (-60 * err if m[1] else 60)
                    fit = [t for t in range(int(first), int(now + on["hours"] * 3600) + 61, 60)
                           if datetime.fromtimestamp(t).strftime("%I:%M %p").lstrip("0") == (m[1] or m[2])]
                    fit = [t for t in fit if daylight.local_time(on, s.lon, t) == "22:00"]
                    self.assertTrue(fit, line)
                    if m[2]:
                        away = int(m[3] or 0) * 60 + int(m[4])
                        self.assertIn(away, [int(t - now) // 60 for t in fit], line)
                        times.append(away)
                self.assertTrue(times and times == sorted(times))
                about += len(want) - len(times)
        self.assertGreater(about, 50)
        self.script.time.time.return_value = eve
        self.assertTrue(any(" at 12:" in line and " AM, in " in line for line in self.run_it("Nyx I", "--local", "22:00")), "past midnight here")

    def test_ten_there_counted_from_a_time_here(self):
        at = daylight.at_local(NYX_I, SITES.by_place[W9].lon, 22.0, MORNING + 2 * NYX_I["hours"] * 3600)[0] / 1000       # not the next one from now
        asked = datetime.fromtimestamp(at).replace(second=0) - timedelta(minutes=20)
        with_time = ["--time", asked.strftime("%H:%M"), "--date", asked.strftime("%Y-%m-%d")]
        told = r": 22:00 there at %s, in 2[01] min, dark then$" % datetime.fromtimestamp(math.ceil(at / 60) * 60).strftime("%I:%M %p").lstrip("0")
        got = self.run_it("Covalex Center W9IG05", "--local", "10 pm", *with_time)
        self.assertRegex(got[0], r"^At \w+ \d+, \d+:\d\d [AP]M: Covalex Center W9IG05 \(Prosperous Mission · Forest\)" + told)
        self.assertEqual(got[1:], ["Worked out, right to about %d min." % NYX_I["err_min"]])
        got = self.run_it("Nyx I", "--halls", "--local", "10 pm", *with_time)
        self.assertTrue(got[0].startswith("At "))
        self.assertRegex(next(x for x in got if "W9IG05" in x), told)
        self.assertRegex(self.run_it("Covalex Center W9IG05", "--local", "midnight")[0], r": 00:00 there (at|about now) ")

    def test_what_it_cannot_answer(self):
        self.assertEqual(self.run_it("fuego", "--local", "22:00"), ["Fuego: it does not turn: always light or always dark, which one is not known."])
        self.assertEqual(self.run_it("Levski", "--halls"), ["Levski: no day or night there."])
        regions = "Eastern Expanse, Fenwick Territories, Holcomb Territories, Keern Region, Northern Reach, Planters Claim, Unified Autonomous Region, Western Expanse"
        for args, says in ((["Nyx I", "--region", "expanse"], "'expanse' is part of 2 regions' names: Eastern Expanse, Western Expanse"),
                           (["Nyx I", "--region", "mars"], "no region of Nyx I has 'mars' in its name. They are: " + regions),
                           (["Nyx I", "--region", ""], "no region of Nyx I has '' in its name. They are: " + regions),
                           (["Daymar", "--region", "planters"], "Daymar has no regions"), (["Daymar", "--halls"], "Daymar has no guild halls"),
                           (["Daymar", "--hostile"], "Daymar has no sites known as hostile"),
                           (["Daymar", "--ground", "snow"], "no place on Daymar stands on 'snow'. There is: Barren, Desert, Rock, no-trees"),
                           (["Nyx I", "--ground", "trees"], None), (["Nyx I", "--ground", "forest", "--region", "planters"], "no place on Nyx I is all of that at once"),
                           (["Nam's Hub", "--halls"], None), (["--all"], None), (["saw", "dark", "--at", "Nam's Hub", "--region", "planters"], None),
                           (["--local", "22:00"], None), (["saw", "dark", "--at", "Nam's Hub", "--local", "22:00"], None),
                           (["Nyx I", "--local", "later"], None), (["Nyx I", "--local", "25:00"], None), (["Nam's Hub", "--local", ""], None)):
            got = self.refused(*args)
            self.assertTrue(got == says if says else got.startswith(("--region, --halls", "--local", "no place on Nyx I stands on 'trees'")), (args, got))
        self.assertEqual(self.lines(), [])

    def test_the_help_shows_each(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            self.script.main(["sun", "--help"])
        text = " ".join(out.getvalue().split())
        for x in ('--region "Planters Claim"', '"Nyx I" --halls', "--region planters --hostile", "--ground no-trees", "--hostile --all", "--halls --local 22:00",
                  "by this PC's clock", "by the place's own clock"):
            self.assertIn(x, text)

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
        self.assertEqual(got[0], "Nyx I, one turn in 148.8 min. %s." % UNCHECKED)
        self.assertTrue(got[1].startswith("  Covalex Center W9IG05 (Prosperous Mission · Forest), here: dark, light "), got[1])
        self.assertEqual((got[2], len(got)), ("The guild halls:", 28))
        self.run_it("saw", "dark")
        self.assertEqual(self.lines(), [seen("dark", MORNING, change="77")])
        self.msg = None
        got = self.run_it()
        self.assertEqual(got[1], "The service is not running: where you are is not known.")


if __name__ == "__main__":
    unittest.main()
