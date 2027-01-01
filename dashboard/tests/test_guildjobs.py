"""The Mercenary Guild jobs' strategy in the service (plan T1127, stage S): each job's sites and steps, private property's
clock, a guild hall's list, `GET /api/guild`, the recorder's key.

The three samples in samples/guild are cut from the logs of Dec 22 and 23, 2026 (build 13468618) with `sanitize.py`: the job's
own lines, private property's notices, the sign-in; every id is invented. The other lines are invented, in the real lines'
shape (`test_daylight.Log`). TABLE is a small one in the shape of `reference/guild_jobs.json` (PLAN 3.2). Run:
    python -m unittest discover -s dashboard/tests -p "test_guildjobs.py"
"""
import copy
import json
import math
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import scdash_testlib as lib  # noqa: E402,F401  (the browser tripwire)
import test_daylight as td  # noqa: E402
import test_place_numbers as tp  # noqa: E402
import test_service_helpers  # noqa: E402,F401  (it switches the actions step off)
from scdash import board, config, daylight, guildjobs, recorder, recordread, service  # noqa: E402
from scdash.events import EventParser  # noqa: E402
from scdash.refdata import RefData  # noqa: E402
from scdash.server import READ  # noqa: E402
from scdash.state import State  # noqa: E402

SITES = td.SITES
JOBS = ["c000000%d-0000-4000-8000-000000000001" % i for i in range(1, 6)]
GREEN = {"target": "green", "terminal": "yellow", "generators": "green", "indoors": "red"}


def job(id, name, match, take="yes", steps=(), **kw):
    return dict({"id": id, "name": name, "match": match, "take": take, "prize": None, "what": "What it is.", "runs": None,
                 "steps": [dict({"rule": "Rule of " + k, "red": "Red of " + k, "plan": [k + " 1", k + " 2", k + " 3", k + " 4"]}, kind=k, sizes=sizes)
                           for k, sizes in steps]}, **kw)


def site(size, turrets, open=5, generators=0, rate=GREEN, **kw):
    return dict({"name": "x", "size": size, "turrets": turrets, "generators": generators, "open": open, "indoors": 0,
                 "rate": rate}, **kw)


NONE = {"go": None, "harder": None, "ground": None, "why": {}, "leave": None}         # a job's names at a hall that has none


WORDS = {"go": "Take it", "harder": "Take it, trees", "ground": "Give back"}           # a job's own for its groups (T1256)


TABLE = {
    "_meta": {"build": "x"}, "fire_s": 9, "late_s": 17, "tip": "A bad site: drop it.", "drop": "Dropping costs nothing.",
    "way_in": {"title": "The way in", "lines": ["The bike to the notice.", "On foot from there."]},
    "opening": {"title": "Opening a site with turrets", "lines": ["Stop at Entering Private Property."], "turrets": {"8": {"do": "On the ground", "reach": "2,916 m"}}},
    "standing": "For standing: Put a Stop to.",
    "jobs": [
        job("chase-down", "Chase Down", ["CB_MG_G_Eckhart_Locate-KillHVT_H"], prize="EE16 16x scope",
            steps=[("terminal", ["S"]), ("target", ["L", "XL"])], how=["Small first.", "Then large."],
            board={"go": "Nearly any small site", "harder": ["Ratbag's Mine"], "ground": "A target with an M8", "why": {"harder": "Two M1"}}),
        job("generator-strike", "Generator Strike", ["CB_MG_R_Hockrow_Sabotage_Generators_Single_H"], prize="Stoic Suppressor2",
            steps=[("generators", ["L", "XL"])], board={"harder": "Diablo's", "ground": ["Killjoy Habs"]}, words=WORDS, on_foot=True),
        job("crash-the-party", "Crash the Party", ["CB_MG_R_Eckhart_MultiKillHVT_M"], prize="Demeco LMG", steps=[("target", ["M"])]),
        job("track-down", "Track Down", ["CB_MG_L_Eckhart_Locate-KillHVT_E"], "ok", [("terminal", ["S"]), ("target", ["XS", "S", "M"])]),
        job("put-a-stop", "Put a Stop to", ["CB_MG_R_Eckhart_KillHVT_M"], "ok", [("target", ["M"])]),
        job("cease", "Cease and Desist", ["CB_MG_L_Eckhart_KillHVT_E"], "ok", [("target", ["XS", "S"])]),
        job("crash-the-party-2", "Crash the Party", ["CB_MG_G_Eckhart_MultiKillHVT_H"], "leave", why="Two large sites."),
        job("ferret-out", "Ferret Out", ["CB_MG_G_Eckhart_Locate-KillHVT_Locked_H"], "leave", why="A locked terminal.")],
    "sites": {
        "liberated-fort-elias": site("M", [1, 3], 24), "moraine-depot-of-dedication-vi": site("M", [1, 3], 20),
        "dagger-s-edge-stash": site("M", [1, 3], 16), "deadbolt-s-survey-site": site("XS", []),
        "crashcourse-s-growlab": site("S", [1], 9, notes={"terminal": "Long house, 35 m southeast of the turret"}),
        "moraine-dig-site-of-loyalty-ix": site("S", [1, 3]), "spinebreak-farm": site("S", [1], 8, 4),
        "killjoy-habs": site("L", [3, 6, 3], 30, 1, notes={"generators": "One, 135 m northwest"}),
        "diablo-s-quarters": site("L", [1, 8], rate={"target": "red"}, notes={"target": "Its target stands on the roof"})}}


def flown(doc):
    """`doc`, the real table or hand file, with the three jobs whose prizes are owned as they stood while they were worth a flight
    (T1256; samples/guild/jobs_flown.json): the job with a terminal and a target, the one with two sites, one for standing."""
    old = json.loads((lib.TESTS / "samples" / "guild" / "jobs_flown.json").read_text(encoding="utf-8"))["jobs"]
    doc = copy.deepcopy(doc)
    rest = [j for j in doc["jobs"] if j["id"] not in {o["id"] for o in old}]
    n = sum(j["take"] == "yes" for j in rest)
    return dict(doc, jobs=rest[:n] + old + rest[n:])


def ref_of(table):
    ref = RefData()
    ref._guild = (guildjobs.clean(table),)
    return ref


REF = ref_of(TABLE)


def utc(text):
    return datetime.fromisoformat("2026-12-" + text).replace(tzinfo=timezone.utc).timestamp()


def lit(place, now, shift=0.0):
    return daylight.light(td.NYX_I, SITES.by_place[place], now, shift)[0]


def clock(change):
    """`board.guild.daylight` on a build with nothing seen of the light."""
    return {"key": "nyx-i", "body": "Nyx I", "turn_min": 148.8, "trust": daylight.trust(daylight.judge((), SITES, "nyx-i", change))}


def guild(state, now, user=None, game=True):
    got = board.build(state, None, user, now, game, td.PST)
    assert not got["problems"], got["problems"]
    return got["guild"]


class Sample:
    """A sample's events through the real parser; `at(t)` is the state with the lines up to `t`."""

    def __init__(self, name):
        parser, offset, raws, offsets = EventParser(), 0, [], []
        for raw in (HERE / "samples" / "guild" / name).read_bytes().replace(b"\r", b"").split(b"\n"):
            raws.append(raw)
            offsets.append(offset)
            offset += len(raw) + 1
        parser.lines(raws, offsets)
        self.events = list(parser.take())

    def at(self, text, ref=REF):
        state = State(names=tp.NAMES, ref=ref)
        for ev in self.events:
            if ev.t <= utc(text):
                state.apply(ev)
        return state

    def guild(self, text):
        return guild(self.at(text), utc(text))


class Log(td.Log):
    """Invented lines, with a guild job's marker and the board built from this file's table."""

    def __init__(self, ref=REF):
        super().__init__()
        self.state.ref = ref
        self.planet(4)

    def mark(self, t, mission, contract, place, objective="o0", zone=td.NYX_NUMBER):
        at = SITES.by_place[place].at if isinstance(place, str) else place
        return self.line(t, "[Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: missionId [%s], generator "
                            "name [EckhartSecurity_CareerBoard], contract [%s], contractDefinitionId[%s], objectiveId [%s], "
                            "markerEntityId [6906], zoneHostId [%s], position [x: %f, y: %f, z: %f] [Team_MissionFeatures][Missions]"
                         % ((mission, contract, td.JOB_B, objective, zone) + tuple(at)))

    def take(self, t, mission, contract, title, *places):
        for i, place in enumerate(places):
            self.mark(t, mission, contract, place, "o%d" % i)
        self.notice(t, "Contract Accepted:  " + title, mission)

    def edge(self, t, word="Entering"):
        return self.notice(t, word + " Private Property", "0" * 8 + "-0000-0000-0000-" + "0" * 12)

    def on_foot_at(self, t, code):
        """Flown to a place, and out of the seat there."""
        self.at(t, code)
        self.state.ship["seated"] = False

    def guild(self, t, **kw):
        self.now = self.state.session["start"] + t
        return guild(self.state, self.now, **kw)


def short(g):
    """The sites of each job: [(its id, its step, [(name, at, rate)])]."""
    return [(j["id"], j["step"], [(s["name"], s["at"], s["rate"]) for s in j["sites"]]) for j in g["jobs"]]


ELIAS, DEDICATION, STASH = "Liberated Fort Elias", "Moraine Depot of Dedication-VI", "Dagger's Edge Stash"
GROWLAB, LOYALTY = "Crashcourse's Growlab", "Moraine Dig Site of Loyalty-IX"


class TheSitesOfAJob(unittest.TestCase):
    def test_two_sites_at_the_accept(self):
        s = Sample("two_targets.log")
        self.assertIsNone(s.guild("23T20:13:37"))
        got = s.guild("23T20:13:39")                                # 12:13:39 PM: no "Go to" until 12:16:05
        self.assertEqual([o for c in s.at("23T20:13:39").current_contracts() for o in c["objectives"]], [])
        self.assertEqual(got, {
            "jobs": [{"contract": "e0000001-0000-4000-8000-000000000001", "id": "crash-the-party", "name": "Crash the Party",
                      "take": "yes", "prize": "Demeco LMG", "why": None, "step": "target", "rule": "Rule of target",
                      "plan": ["target 1", "target 2", "target 3", "target 4"], "missing": None, "lead": None, "words": None, "on_foot": False,
                      "sites": [{"place": place, "name": name, "sub": "Last County · Forest", "at": False, "rate": "green",
                                 "turrets": [["FOS-M3", 1], ["FOS-M1", 1]], "generators": 0, "open": n, "note": None,
                                 **lit(place, utc("23T20:13:39"))}
                                for place, name, n in (("liberated-fort-elias", ELIAS, 24),
                                                       ("moraine-depot-of-dedication-vi", DEDICATION, 20))]}],
            "more": 0, "fire_s": 9, "clock": None, "hall": None, "daylight": clock("13468618")})      # the sample's build
        # tracked now, "Go to" for both: the same sites, first the one in the view's large line
        self.assertEqual(short(s.guild("23T20:16:30")), [("crash-the-party", "target", [(DEDICATION, False, "green"), (ELIAS, False, "green")])])

    def test_the_light_at_each_site(self):
        """As a row of `board.daylight`, by the same clock, and the board is built again when the first of them changes."""
        state = Sample("two_targets.log").at("23T20:24:00")
        now, hint = utc("23T20:24:00"), td.clocks(shift=7.0)
        got = board.build(state, None, None, now, True, td.PST, hints={"daylight": hint})
        sites, keys = got["guild"]["jobs"][0]["sites"], ("state", "next", "next_ms", "then", "then_ms", "changes")
        self.assertEqual([{k: s[k] for k in keys} for s in sites], [lit(s["place"], now, 7.0) for s in sites])
        self.assertNotEqual(sites[0]["next_ms"], sites[1]["next_ms"])
        self.assertNotEqual(sites[0]["next_ms"], lit(sites[0]["place"], now)["next_ms"])
        row = next(r for r in got["daylight"]["rows"] if r["contract"])
        self.assertEqual({k: row[k] for k in keys}, {k: next(s for s in sites if s["place"] == row["place"])[k] for k in keys})
        first = min(s["next_ms"] for s in sites)
        self.assertLessEqual(got["next_change_ms"], first)
        with mock.patch.object(board.daylight, "block", return_value=(None, None)):
            alone = board.build(state, None, None, now, True, td.PST, hints={"daylight": hint})
        self.assertEqual(alone["next_change_ms"], first)
        self.assertEqual((alone["guild"], alone["guild"]["daylight"]), (got["guild"], {k: got["daylight"][k] for k in ("key", "body", "turn_min", "trust")}), "its own clock, the same as the block's")

    def test_the_clock_is_the_sites_own_wherever_the_user_is(self):
        """T1149: on the page a change of the light comes round by the clock that came with it, and `board.daylight` may be another planet's."""
        hint = td.clocks(shift=7.0)
        hint["clocks"]["daymar"] = {"shift": -12.0, "err_min": 3, "state": "checked", "saw": "sunset", "seen_t": utc("24T01:00:00")}
        at = {"nyx": (td.W9_CODE, "nyx-i"), "levski": (None, "nyx-i"), "daymar": (td.MINLO, "daymar"), "jump": ("Stanton2b", "daymar"), "hurston": (td.LORVILLE, "hurston")}
        for case, (code, body) in at.items():
            with self.subTest(case), mock.patch.object(REF, "day_sites", return_value=td.FAR):
                log = Log()
                log.move(5, tp.LEVSKI)
                log.take(20, JOBS[0], "CB_MG_R_Eckhart_MultiKillHVT_M", "Crash the Party", "liberated-fort-elias", "moraine-depot-of-dedication-vi")
                if code:
                    (log.to if case == "jump" else log.at)(30, code)
                got = log.board(100, hint)
                self.assertEqual((got["problems"], got["daylight"]["key"]), ([], body))
                self.assertEqual(got["guild"]["daylight"], dict(clock(None), trust=daylight.trust(hint["clocks"]["nyx-i"])))
                keys = ("state", "next", "next_ms", "then", "then_ms", "changes")
                sites = got["guild"]["jobs"][0]["sites"]
                self.assertEqual([{k: s[k] for k in keys} for s in sites], [lit(s["place"], log.now, 7.0) for s in sites])
                self.assertEqual(len(sites), 2)

    def test_a_site_on_another_planet_has_no_light(self):
        """No guild job has one; a clock turns one planet's changes alone."""
        with mock.patch.object(REF, "day_sites", return_value=td.FAR):
            log = Log()
            log.planet(6, "OOC_Stanton_2b_Daymar", "900000000073")
            log.mark(20, JOBS[0], "CB_MG_R_Eckhart_MultiKillHVT_M", "liberated-fort-elias", "o0")
            log.mark(20, JOBS[0], "CB_MG_R_Eckhart_MultiKillHVT_M", td.FAR.by_place["minlo-spire"].at, "o1", zone="900000000073")
            log.notice(20, "Contract Accepted:  Crash the Party", JOBS[0])
            got = log.board(100, td.clocks())
            self.assertEqual(got["problems"], [])
            here, there = got["guild"]["jobs"][0]["sites"]
            self.assertEqual((here["place"], there["place"], got["guild"]["daylight"]["key"]), ("liberated-fort-elias", "minlo-spire", "nyx-i"))
            self.assertEqual({k: there[k] for k in daylight.no_light()}, {"state": None, "next": None, "next_ms": None, "then": None, "then_ms": None, "changes": []})
            self.assertEqual(here["changes"], lit("liberated-fort-elias", log.now)["changes"])

    def test_open_until_go_to_is_done_then_at(self):
        s = Sample("one_target.log")
        self.assertEqual(short(s.guild("23T18:22:43")), [("put-a-stop", "target", [(STASH, False, "green")])])
        self.assertEqual(short(s.guild("23T18:22:46")), [("put-a-stop", "target", [(STASH, True, "green")])])
        self.assertIsNone(s.guild("23T18:24:30"))                   # complete at 10:23:59 AM

    def test_a_terminal_then_a_target(self):
        """The Contractor's two-step job as it was played: both of its sites are small, so the terminal's objective decides."""
        s = Sample("two_steps.log")
        first, second = [("track-down", "terminal", [(GROWLAB, at, "yellow")]) for at in (False, True)]
        self.assertEqual(short(s.guild("22T21:45:00")), [first])
        got = s.guild("22T22:05:00")
        self.assertEqual(short(got), [second])
        self.assertEqual(got["jobs"][0]["sites"][0]["note"], "Long house, 35 m southeast of the turret")
        self.assertEqual(short(s.guild("22T22:29:13")), [second])
        got = s.guild("22T22:29:20")                                # "Computer" done 2:29:14 PM
        self.assertEqual(short(got), [("track-down", "target", [(LOYALTY, False, "green")])])
        self.assertIsNone(got["jobs"][0]["sites"][0]["note"])       # a note is its step's
        self.assertEqual(short(s.guild("22T22:34:50")), [("track-down", "target", [(LOYALTY, True, "green")])])

    def test_a_small_site_then_a_large_one(self):
        log = Log()
        log.take(20, JOBS[0], "CB_MG_G_Eckhart_Locate-KillHVT_H", "Chase Down", "spinebreak-farm")
        log.notice(21, "New Objective: Go to Spinebreak Farm", JOBS[0], "o0")
        self.assertEqual(short(log.guild(22)), [("chase-down", "terminal", [("Spinebreak Farm", False, "yellow")])])
        log.done(60, JOBS[0], "Go to Spinebreak Farm", "o0")
        log.notice(60, "New Objective: Locate Computer to Get Intel", JOBS[0], "o1")
        self.assertEqual(short(log.guild(61)), [("chase-down", "terminal", [("Spinebreak Farm", True, "yellow")])])
        log.done(90, JOBS[0], "Locate Computer to Get Intel", "o1")
        self.assertEqual(short(log.guild(91)), [("chase-down", "terminal", [("Spinebreak Farm", False, "yellow")])])   # the last stays
        log.mark(92, JOBS[0], "CB_MG_G_Eckhart_Locate-KillHVT_H", "killjoy-habs", "o2")
        got = log.guild(93)
        self.assertEqual(short(got), [("chase-down", "target", [("Killjoy Habs", False, "green")])])
        self.assertEqual(got["jobs"][0]["sites"][0]["turrets"], [["FOS-M6", 1], ["FOS-M3", 2]])
        self.assertIsNone(got["jobs"][0]["sites"][0]["note"])       # its note is for generators

    def two(self):
        log = Log()
        log.take(20, JOBS[0], "CB_MG_R_Eckhart_MultiKillHVT_M", "Crash the Party", "liberated-fort-elias", "moraine-depot-of-dedication-vi")
        for i, name in enumerate((ELIAS, DEDICATION)):
            log.notice(30, "New Objective: Go to " + name, JOBS[0], "o%d" % i)
        return log

    def sites(self, log, t):
        return [(s["name"], s["at"]) for s in log.guild(t)["jobs"][0]["sites"]]

    def test_the_first_man_dead(self):
        log = self.two()
        log.done(60, JOBS[0], "Go to " + DEDICATION, "o1")
        log.notice(60, "New Objective: Neutralize A Miner", JOBS[0], "o2")
        self.assertEqual(self.sites(log, 61), [(DEDICATION, True), (ELIAS, False)])          # where the user is comes first
        log.notice(70, "New Objective: Return to " + DEDICATION, JOBS[0], "o3")
        log.done(80, JOBS[0], "Return to " + DEDICATION, "o3")
        self.assertEqual(self.sites(log, 81), [(DEDICATION, True), (ELIAS, False)])          # being back ends nothing
        log.done(90, JOBS[0], "Neutralize A Miner", "o2")
        self.assertEqual(self.sites(log, 91), [(ELIAS, False)])

    def test_both_reached_and_one_man_dead(self):
        """Each finished objective ends the work at one site, the one reached last before it."""
        log = self.two()
        log.done(60, JOBS[0], "Go to " + ELIAS, "o0")
        log.done(80, JOBS[0], "Go to " + DEDICATION, "o1")
        self.assertEqual(self.sites(log, 81), [(DEDICATION, True), (ELIAS, True)])
        log.done(90, JOBS[0], "Neutralize A Miner", "o2")
        self.assertEqual(self.sites(log, 91), [(ELIAS, True)])
        log.done(95, JOBS[0], "Neutralize B Miner", "o3")
        self.assertEqual(self.sites(log, 96), [(DEDICATION, False)])

    def test_the_site_of_the_views_large_line_leads(self):
        """With two "Go to" open the large line is the newest one; the panel under it begins with the same site."""
        def both():
            m = board.build(log.state, None, None, log.now, True, td.PST)
            return next(o["text"] for o in m["model"]["contract"]["objectives"] if o["state"] == "now"), m["guild"]["jobs"][0]["sites"][0]["name"]
        log = Log()
        log.take(20, JOBS[0], "CB_MG_R_Eckhart_MultiKillHVT_M", "Crash the Party", "liberated-fort-elias", "moraine-depot-of-dedication-vi", "dagger-s-edge-stash")
        for t, i, first, name in ((30, 1, DEDICATION, "Moraine Depot of Dedication-VI"), (40, 0, ELIAS, "Liberated Fort Elias")):
            log.notice(t, "New Objective: Go to " + name, JOBS[0], "o%d" % i)
            rest = [x for x in (ELIAS, DEDICATION, STASH) if x != first]
            self.assertEqual(self.sites(log, t + 1), [(first, False)] + [(x, False) for x in rest], "the others in the markers' order")
        self.assertEqual(both(), ("Go to " + ELIAS, ELIAS))
        # its marker says which site, whatever its words are
        log.notice(50, "New Objective: Neutralize A Miner", JOBS[0], "o2")
        self.assertEqual(self.sites(log, 51)[0], (STASH, False))
        log.done(60, JOBS[0], "Go to " + DEDICATION, "o1")
        self.assertEqual(self.sites(log, 61), [(DEDICATION, True), (STASH, False), (ELIAS, False)], "where the user is comes first")
        log = self.two()
        self.assertEqual(self.sites(log, 31)[0], (DEDICATION, False))
        log.notice(40, "New Objective: Wait for the target", JOBS[0], "o9")
        self.assertEqual(self.sites(log, 41)[0], (ELIAS, False), "a line that names no site of the job leaves the markers' order")

    def test_a_site_rated_red_has_its_own_rule_the_word_on_another_site_and_no_plan(self):
        log = Log()
        log.take(20, JOBS[0], "CB_MG_G_Eckhart_Locate-KillHVT_H", "Chase Down", "diablo-s-quarters")
        j = log.guild(21)["jobs"][0]
        self.assertEqual((j["sites"][0]["rate"], j["rule"], j["plan"], j["sites"][0]["note"]), ("red", "Red of target", ["Dropping costs nothing."], None))
        self.assertEqual(REF.guild_jobs()["sites"]["diablo-s-quarters"]["notes"], {"target": "Its target stands on the roof"}, "the table has a note")
        log = Log(ref_of({k: v for k, v in TABLE.items() if k != "drop"}))
        log.take(20, JOBS[0], "CB_MG_G_Eckhart_Locate-KillHVT_H", "Chase Down", "diablo-s-quarters")
        self.assertEqual(log.guild(21)["jobs"][0]["plan"], [], "an older table has no such word")
        table = json.loads(json.dumps(TABLE))
        del table["jobs"][0]["steps"][1]["red"]
        log = Log(ref_of(table))
        log.take(20, JOBS[0], "CB_MG_G_Eckhart_Locate-KillHVT_H", "Chase Down", "diablo-s-quarters")
        self.assertEqual(log.guild(21)["jobs"][0]["rule"], "Rule of target", "a step with no word of its own for such a site")

    def test_a_board_of_another_shape(self):
        for bad in ({"go": 1}, {"harder": [1]}, {"ground": {}}, {"go": "x", "why": "x"}):
            table = json.loads(json.dumps(TABLE))
            table["jobs"][0]["board"] = bad
            with self.subTest(bad=bad):
                self.assertNotIn("chase-down", [j["id"] for j in guildjobs.clean(table)["jobs"]], "a job that cannot be read is left out")
        table["jobs"][0]["board"] = {"go": "x", "why": {"go": "y", "harder": "of no group", "ground": 3}}
        self.assertEqual(guildjobs.clean(table)["jobs"][0]["board"], {"go": "x", "harder": None, "ground": None, "why": {"go": "y"}})

    def test_a_push_ends_a_site_before_its_text(self):
        """A job that is not tracked has no "Go to" in the log; the push says its marker's objective is done."""
        log = Log()
        log.take(20, JOBS[0], "CB_MG_R_Eckhart_MultiKillHVT_M", "Crash the Party", "liberated-fort-elias", "moraine-depot-of-dedication-vi")
        log.line(60, "[Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id %s - objective_id %s - state "
                     "MISSION_OBJECTIVE_STATE_COMPLETED - created 0 - flags=ShowInLog| [Team_GameServices][Missions]" % (JOBS[0], "o0"))
        self.assertEqual(self.sites(log, 61), [(ELIAS, True), (DEDICATION, False)])
        log.notice(70, "Objective Withdrawn: Go to " + DEDICATION, JOBS[0], "o1")
        self.assertEqual(self.sites(log, 71), [(ELIAS, True)])                                # withdrawn: no site of the job

    def test_a_relog_writes_the_markers_again(self):
        log = self.two()
        log.done(60, JOBS[0], "Go to " + ELIAS, "o0")
        far = [v * (1 + 40 / math.hypot(*SITES.by_place["liberated-fort-elias"].at)) for v in SITES.by_place["liberated-fort-elias"].at]
        log.mark(100, JOBS[0], "CB_MG_R_Eckhart_MultiKillHVT_M", far, "o7")                   # 40 m off: another marker, one site
        self.assertEqual(len(log.state.contracts[JOBS[0]]["_spots"]), 3)
        self.assertEqual(self.sites(log, 101), [(DEDICATION, False), (ELIAS, False)])

    def test_a_site_only_a_text_names(self):
        log = Log()
        log.line(20, "[Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: missionId [%s], generator name "
                     "[EckhartSecurity_CareerBoard], contract [CB_MG_R_Eckhart_KillHVT_M], contractDefinitionId[%s], objectiveId [o0], "
                     "markerEntityId [6906], zoneHostId [900000000077], position [x: 1.0, y: 2.0, z: 3.0] [Team_X]" % (JOBS[0], td.JOB_B))
        log.notice(20, "Contract Accepted:  Put a Stop to A Miner", JOBS[0])
        self.assertIsNone(log.guild(21))                                                      # no site on Nyx I known
        log.notice(22, "New Objective: Go to " + STASH, JOBS[0], "o0")
        self.assertEqual(self.sites(log, 23), [(STASH, False)])
        log.done(40, JOBS[0], "Go to " + STASH, "o0")
        self.assertEqual(self.sites(log, 41), [(STASH, True)])

    def test_a_campsite_has_a_name_and_no_rating(self):
        got = Sample("one_target.log").guild("23T17:20:00")["jobs"][0]
        s = got["sites"][0]
        self.assertEqual((got["id"], got["step"], got["rule"], got["plan"]), ("cease", None, None, []))
        self.assertEqual((s["place"], s["name"]), (None, "Near Warrior's Pride Habs"))
        self.assertEqual([s[k] for k in ("rate", "turrets", "generators", "open", "note")], [None] * 5)

    def test_no_turret_is_an_empty_list(self):
        log = Log()
        log.take(20, JOBS[0], "CB_MG_L_Eckhart_KillHVT_E", "Cease and Desist", "deadbolt-s-survey-site")
        self.assertEqual(log.guild(21)["jobs"][0]["sites"][0]["turrets"], [])

    def test_a_job_with_no_row(self):
        log = Log()
        log.take(20, JOBS[0], "CB_MG_X_Someone_New_H", "A New Job", "killjoy-habs")
        got = log.guild(21)["jobs"][0]
        self.assertEqual({k: got[k] for k in ("id", "name", "take", "prize", "why", "step", "rule", "plan")},
                         {"id": None, "name": "A New Job", "take": None, "prize": None, "why": None, "step": None, "rule": None, "plan": []})
        self.assertEqual((got["sites"][0]["turrets"], got["sites"][0]["rate"]), ([["FOS-M6", 1], ["FOS-M3", 2]], None))

    def test_a_job_is_its_record_and_not_its_title(self):
        log = Log()
        log.take(20, JOBS[0], "CB_MG_G_Eckhart_MultiKillHVT_H", "Crash the Party", "killjoy-habs")
        got = log.guild(21)["jobs"][0]
        self.assertEqual((got["id"], got["take"], got["why"], got["sites"][0]["rate"]), ("crash-the-party-2", "leave", "Two large sites.", None))

    def test_another_boards_job_is_not_shown(self):
        log = Log()
        log.take(20, JOBS[0], "CFP_Data_Retrieval_M", "Crash the Party", "liberated-fort-elias")
        self.assertIsNone(log.guild(21))

    def test_four_jobs(self):
        log = Log()
        for i, place in enumerate(("liberated-fort-elias", "dagger-s-edge-stash", "killjoy-habs", "spinebreak-farm")):
            log.take(20 + i, JOBS[i], "CB_MG_R_Eckhart_KillHVT_M", "Put a Stop to %d" % i, place)
        log.take(25, JOBS[4], "Other_Job", "Another board's", "killjoy-habs")
        order = lambda g: [j["contract"] for j in g["jobs"]]                                  # noqa: E731
        got = log.guild(30)
        self.assertEqual((order(got), got["more"]), ([JOBS[3], JOBS[2], JOBS[1]], 1))         # the last touched first
        got = log.guild(30, user={"picks": {"pin": {"mission": JOBS[0]}}})
        self.assertEqual((order(got), got["more"]), ([JOBS[0], JOBS[3], JOBS[2]], 1))         # the pinned one first


class TheClock(unittest.TestCase):
    def test_from_the_notices_own_time(self):
        s = Sample("two_targets.log")
        self.assertIsNone(s.guild("23T20:23:40")["clock"])
        want = {"in_ms": round(utc("23T20:23:40.705") * 1000), "fire_s": 9, "late_s": 17}
        state = s.at("23T20:24:12")
        for now in ("23T20:23:41", "23T20:24:12"):                  # the same whenever the board is built: nothing ticks
            self.assertEqual(guild(state, utc(now))["clock"], want)
        self.assertNotIn("trespass", state.to_dict(private=True))
        self.assertIsNone(s.guild("23T20:24:13")["clock"])          # gone at 12:24:12.753

    def test_the_last_entry_counts(self):
        """In at 12:17:11.468 after an exit 0.6 s before it, and out again 0.4 s later [seen]."""
        s = Sample("two_targets.log")
        for t, entry in (("23T20:17:07", "23T20:17:06.326"), ("23T20:17:11.400", None), ("23T20:17:11.500", "23T20:17:11.468"),
                         ("23T20:17:12", None)):
            clock = s.guild(t)["clock"]
            self.assertEqual(clock and clock["in_ms"], entry and round(utc(entry) * 1000), t)

    def inside(self):
        log = Log()
        log.take(20, JOBS[0], "CB_MG_R_Eckhart_KillHVT_M", "Put a Stop to A Miner", "dagger-s-edge-stash")
        log.at(30, td.FARM_CODE)
        self.assertEqual(log.edge(100), ["Entering Private Property"])                        # the feed's line is as it was
        self.assertEqual(log.guild(101)["clock"]["in_ms"], round((log.state.session["start"] + 100) * 1000))
        return log

    def test_what_ends_it(self):
        ways = {"leaving": lambda log: log.edge(110, "Leaving"), "a respawn": lambda log: log.enter(110),
                "the menu": lambda log: log.line(110, "[Notice] <RequestFrontEnd> x"),
                "another server": lambda log: log.line(110, "[Notice] <Join PU> address[0.0.0.0] port[1] shard[x] locationId[1] [Team_X]"),
                "off the planet": lambda log: log.move(110, "0", tp.SPACE)}
        for why, end in ways.items():
            with self.subTest(why):
                log = self.inside()
                end(log)
                if why == "the menu":
                    log.state._on_front_end(types.SimpleNamespace(t=log.state.session["start"] + 111, reason="OnLobbyPostGameUnload"))
                self.assertIsNone(log.state.trespass)
        log = self.inside()
        log.state._on_quit(types.SimpleNamespace(t=log.state.session["start"] + 111, cause=0, reason="x"))
        self.assertIsNone(log.state.trespass)

    def test_a_place_off_the_planet_ends_it(self):
        log = self.inside()
        log.state._arrive(types.SimpleNamespace(t=log.state.session["start"] + 110), td.W9_CODE, "surface", False)
        self.assertIsNotNone(log.state.trespass)                    # another place on the ground: the notice says when it ends
        log.state._arrive(types.SimpleNamespace(t=log.state.session["start"] + 111), "a_code_nobody_knows", "surface", False)
        self.assertIsNotNone(log.state.trespass)
        code = next(k for k, e in tp.NAMES.table.items() if e.get("system") == "Nyx" and e.get("kind") == "station")
        log.state._arrive(types.SimpleNamespace(t=log.state.session["start"] + 112), code, "quantum", False)
        self.assertIsNone(log.state.trespass)

    def test_no_guild_job_no_clock(self):
        log = Log()
        log.on_foot_at(30, td.FARM_CODE)
        log.edge(100)
        self.assertIsNotNone(log.state.trespass)
        self.assertIsNone(log.guild(101))

    def test_a_players_land_is_another_notice(self):
        log = self.inside()
        since = log.state.trespass
        log.notice(105, "Trespassing on Someone's Private Property", "0" * 8 + "-0000-0000-0000-" + "0" * 12)
        self.assertEqual(log.state.trespass, since)                 # it neither starts the clock again nor ends it
        log.edge(106, "Leaving")
        log.notice(107, "Trespassing on Someone's Private Property", "0" * 8 + "-0000-0000-0000-" + "0" * 12)
        self.assertIsNone(log.state.trespass)


class AtAHall(unittest.TestCase):
    def test_a_regional_job_has_each_halls_own_names(self):
        table = json.loads(json.dumps(TABLE))
        w9, other = "Covalex Center W9IG05", dict(NONE, go=["A"], ground="B", why={"ground": "An M6"})
        crash = table["jobs"][2]
        crash.update(regional=True, board={"go": ["First"], "ground": "Third"})
        first = dict(NONE, go=["First"], ground="Third")
        for halls, at, want in (([w9], {}, first), ([], {}, first), (["Best"], {}, dict(NONE, leave="Not from here: take it at Best")),
                                (["Best", w9], {w9: other}, other)):
            with self.subTest(halls=halls):
                crash["at"], table["halls"] = at, [{"name": h, "say": "Desert"} for h in halls]
                log = Log(ref_of(table))
                log.on_foot_at(30, td.W9_CODE)
                got = {j["id"]: {k: j[k] for k in NONE} for j in log.guild(100)["hall"]["jobs"]}
                self.assertEqual(got["crash-the-party"], want)
                self.assertEqual(got["chase-down"]["go"], "Nearly any small site", "a job of the whole planet is the same at every hall")

    def test_the_jobs_worth_taking(self):
        log = Log()
        log.on_foot_at(30, td.W9_CODE)
        got = log.guild(100)
        self.assertEqual(got, {"jobs": [], "more": 0, "fire_s": 9, "clock": None, "daylight": None, "hall": {
            "name": "Covalex Center W9IG05",
            "jobs": [{"id": "chase-down", "name": "Chase Down", "prize": "EE16 16x scope", "what": "What it is.",
                      "go": "Nearly any small site", "harder": ["Ratbag's Mine"], "ground": "A target with an M8", "why": {"harder": "Two M1"}, "leave": None, "words": None},
                     {"id": "generator-strike", "name": "Generator Strike", "prize": "Stoic Suppressor2", "what": "What it is.",
                      **dict(NONE, harder="Diablo's", ground=["Killjoy Habs"]), "words": WORDS},
                     {"id": "crash-the-party", "name": "Crash the Party", "prize": "Demeco LMG", "what": "What it is.",
                      **NONE, "words": None}],
            "leave": ["Crash the Party", "Ferret Out"], "tip": "A bad site: drop it."}})
        log.take(101, JOBS[0], "CB_MG_R_Hockrow_Sabotage_Generators_Single_H", "Generator Strike", "killjoy-habs")
        got = log.guild(102)
        self.assertEqual([j["id"] for j in got["hall"]["jobs"]], ["chase-down", "crash-the-party"])
        s = got["jobs"][0]["sites"][0]
        self.assertEqual((s["generators"], s["note"], s["rate"]), (1, "One, 135 m northwest", "green"))
        self.assertEqual((got["jobs"][0]["words"], got["jobs"][0]["on_foot"]), (WORDS, True))

    def test_not_in_a_ship_and_not_at_another_site(self):
        log = Log()
        log.at(30, td.W9_CODE)
        self.assertIsNone(log.guild(100))
        log.state.ship["seated"] = False
        self.assertIsNotNone(log.guild(100))
        log.edge(110)                                               # on foot at a job, the log still naming the hall
        self.assertIsNone(log.guild(111))
        log.edge(112, "Leaving")
        self.assertIsNotNone(log.guild(113))
        log.at(200, td.FARM_CODE)
        self.assertIsNone(log.guild(270))


class TheTable(unittest.TestCase):
    def folder(self, text):
        tmp = tempfile.TemporaryDirectory(prefix="scdash-guild-")
        self.addCleanup(tmp.cleanup)
        if text is not None:
            Path(tmp.name, "guild_jobs.json").write_text(text, encoding="utf-8")
        return RefData(tmp.name)

    def test_none_and_broken_ones(self):
        """No block, and the rest of the board as it was."""
        broken = [None, "", "{", "[]", "{}", json.dumps(dict(TABLE, jobs={})), json.dumps(dict(TABLE, sites=[])),
                  json.dumps(dict(TABLE, jobs=[])), json.dumps(dict(TABLE, fire_s="9")), json.dumps(dict(TABLE, late_s=3))]
        want = Sample("two_targets.log").at("23T20:24:00")
        want = board.build(want, None, None, utc("23T20:24:00"), True, td.PST)
        self.assertIsNotNone(want["guild"])
        for text in broken:
            ref = self.folder(text)
            self.assertIsNone(ref.guild_jobs(), text)
            self.assertEqual(ref.loaded, ["guild_jobs (missing)"])
            with self.assertRaises(guildjobs.TableError):
                guildjobs.make(ref)
            whole = RefData()
            whole._guild = (ref.guild_jobs(),)
            got = board.build(Sample("two_targets.log").at("23T20:24:00", whole), None, None, utc("23T20:24:00"), True, td.PST)
            self.assertEqual(got, dict(want, guild=None))

    def test_read_once_and_a_bad_row_dropped_alone(self):
        table = copy.deepcopy(TABLE)
        table["jobs"][0]["take"] = "maybe"
        table["jobs"][1]["steps"][0]["kind"] = "swim"
        table["jobs"][3]["steps"][0]["plan"] = "one line"
        table["jobs"][5]["board"] = {"go": 3}
        table["opening"]["turrets"]["6"] = "Leave"
        table["way_in"]["lines"] = "one line"
        table["jobs"][6]["words"] = {"go": "Take it", "harder": ""}
        table["jobs"][6]["on_foot"] = "yes"
        table["jobs"].append("x")
        table["jobs"].append(job("late", "Late", ["CB_MG_R_Eckhart_KillHVT_M"]))              # a record name that is taken
        table["sites"]["killjoy-habs"]["turrets"] = 3
        table["sites"]["spinebreak-farm"]["rate"]["target"] = "blue"
        ref = self.folder(json.dumps(table))
        got = ref.guild_jobs()
        self.assertIs(ref.guild_jobs(), got)
        self.assertEqual(ref.loaded, ["guild_jobs"])
        self.assertEqual([j["id"] for j in got["jobs"]], ["crash-the-party", "put-a-stop", "crash-the-party-2", "ferret-out"])
        self.assertEqual(got["opening"]["turrets"], TABLE["opening"]["turrets"])
        self.assertIsNone(got["way_in"])
        self.assertEqual([(j["words"], j["on_foot"]) for j in got["jobs"]], [(None, False)] * 4, "words of its own are three texts, or the page's")
        self.assertEqual(guildjobs.job_for(got, "CB_MG_R_Eckhart_KillHVT_M")["id"], "put-a-stop")
        self.assertIsNone(guildjobs.job_for(got, "Crash the Party"))
        self.assertEqual(sorted(set(TABLE["sites"]) - set(got["sites"])), ["killjoy-habs"])
        self.assertNotIn("target", got["sites"]["spinebreak-farm"]["rate"])

    def test_a_fault_costs_the_block_alone(self):
        state = Sample("two_targets.log").at("23T20:24:00")
        with mock.patch.object(guildjobs, "job_sites", side_effect=KeyError("x")):
            got = board.build(state, None, None, utc("23T20:24:00"), True, td.PST)
        self.assertEqual((got["guild"], got["problems"]), (None, ["guild: KeyError"]))
        self.assertIsNotNone(got["daylight"])


class TheRealTable(unittest.TestCase):
    """The jobs held, by `reference/guild_jobs.json` itself (T1256)."""
    REAL = RefData()
    STRIKE = "CB_MG_G_Hockrow_Sabotage_Generators_Single_H"

    def held(self, record, place):
        log = Log(ref=self.REAL)
        log.take(20, JOBS[0], record, "A job", place)
        return log.guild(100)["jobs"][0]

    def test_a_generator_strike_at_each_of_its_eighteen_sites(self):
        table = self.REAL.guild_jobs()
        job, sites = guildjobs.job_for(table, self.STRIKE), {k: s for k, s in table["sites"].items() if s["size"] in ("L", "XL") and s["generators"]}
        rates = {"diablo-s-quarters": "green", "razor-s-edge-habs": "green", "slinger-s-quarters": "yellow", "killjoy-habs": "yellow", "liberated-habs-leonard": "yellow"}
        self.assertEqual((len(sites), set(rates) - set(sites)), (18, set()))
        for place in sites:
            with self.subTest(place=place):
                got, rate = self.held(self.STRIKE, place), rates.get(place, "red")
                step, note = job["steps"][0], got["sites"][0]["note"]
                self.assertEqual((got["take"], got["sites"][0]["rate"], got["words"], got["on_foot"], got["lead"]), ("yes", rate, job["words"], True, None))
                self.assertEqual((got["rule"], got["plan"]), (step["rule"], step["plan"]) if rate != "red" else (step["red"], [table["drop"]]))
                if rate == "red":
                    self.assertIsNone(note)
                else:
                    self.assertRegex(note, r"^Machine \d+ m .* Stand \d+ m ")

    def test_the_jobs_that_are_done(self):
        """Owned: each says so and plans no flight, at a site of any kind and whatever the log says of its target."""
        for record, place, why in (("CB_MG_G_Eckhart_Locate-KillHVT_H", "biter-s-quarters", "Owned since Dec 31."),
                                   ("CB_MG_G_Eckhart_Locate-KillHVT_H", "liberated-fort-goring", "Owned since Dec 31."),
                                   ("CB_MG_R_Eckhart_MultiKillHVT_M", "strongsteel-stash", "Owned since Dec 24."),
                                   ("CB_MG_L_Hockrow_Sabotage_Generators_Single_E", "biter-s-quarters", "Owned since Dec 26.")):
            with self.subTest(record=record, place=place):
                got = self.held(record, place)
                self.assertEqual((got["take"], got["why"], got["rule"], got["plan"], got["step"], got["lead"]), ("leave", why, None, [], None, None))
                self.assertIsNotNone(got["sites"][0]["turrets"], "what shoots there is still said")
                self.assertEqual((got["sites"][0]["rate"], got["sites"][0]["note"]), (None, None))

    def test_at_the_best_hall(self):
        log = Log(ref=self.REAL)
        log.on_foot_at(30, "location_ht_a_logistics_m_hubremote_001 (Covalex Complex U3QN17)")
        hall = log.guild(100)["hall"]
        self.assertEqual([j["id"] for j in hall["jobs"]], ["generator-strike", "clear-the-board"])
        self.assertEqual(hall["leave"][:3], ["Chase Down", "Crash the Party", "Generator Demolition Contract"])
        self.assertEqual((hall["jobs"][0]["go"], len(hall["jobs"][0]["harder"]), hall["jobs"][0]["words"]["ground"]), (["Diablo's Quarters", "Razor's Edge Habs"], 3, "Give back"))


class InTheService(unittest.TestCase):
    def service(self, ref):
        tmp = tempfile.TemporaryDirectory(prefix="scdash-guild-")
        self.addCleanup(tmp.cleanup)
        settings, notes = config.load_settings(Path(tmp.name), {})
        svc = service.Service(Path(tmp.name), None, settings, notes=notes, names=tp.NAMES)
        self.addCleanup(lambda: [h.close() for h in list(svc.log.handlers)])
        svc.reader = types.SimpleNamespace(state=State(names=tp.NAMES, ref=ref))
        return svc

    def test_the_route(self):
        svc = self.service(REF)
        srv = service.Server(0, "t" * 43, logger=svc.log)
        svc._register(srv)
        guard, route = srv.routes["/api/guild"]["GET"]
        self.assertIs(guard, READ)
        self.assertEqual(route(None), (503, {"error": "the catalog is not built yet"}))
        svc._build_catalogs()
        self.assertFalse(svc.game_running)                          # its answer needs no game
        status, (data, kind, _) = route(None)
        doc = json.loads(data)
        self.assertEqual((status, kind), (200, "application/json; charset=utf-8"))
        self.assertEqual(sorted(doc), ["halls", "jobs", "opening", "rev", "standing", "way_in"])
        self.assertEqual((doc["way_in"], doc["opening"], doc["standing"]), (dict(TABLE["way_in"], turrets={}), TABLE["opening"], TABLE["standing"]))
        self.assertEqual([j["id"] for j in doc["jobs"]], [j["id"] for j in TABLE["jobs"]])
        want = {k: v for k, v in TABLE["jobs"][0].items() if k != "match"}
        self.assertEqual(doc["jobs"][0], dict(want, why=None, regional=False, at={}, words=None, on_foot=False))
        self.assertEqual([(j["words"], j["on_foot"]) for j in doc["jobs"][1:3]], [(WORDS, True), (None, False)])
        self.assertEqual(doc["jobs"][1]["board"], {"go": None, "harder": "Diablo's", "ground": ["Killjoy Habs"], "why": {}})
        self.assertEqual([j["how"] for j in doc["jobs"][:2]], [["Small first.", "Then large."], []])
        self.assertEqual(guildjobs.make(ref_of(TABLE)), (data, doc["rev"]))
        other = copy.deepcopy(TABLE)
        other["jobs"][0]["what"] = "Another thing."
        self.assertNotEqual(guildjobs.make(ref_of(other))[1], doc["rev"])

    def test_no_table_is_said_once_in_the_log(self):
        svc = self.service(ref_of(None))
        with self.assertLogs(svc.log, "WARNING") as said:
            svc._build_catalogs()
        self.assertEqual([x for x in said.output if "guild" in x], ["WARNING:%s:the guild catalog could not be built: TableError" % svc.log.name])
        self.assertEqual(svc._api_guild(None), (503, {"error": "the catalog could not be built: TableError"}))


class TheRecorder(unittest.TestCase):
    def line(self, g):
        return service.page_projection({"guild": g})["guild"]

    def test_the_pages_line(self):
        s = Sample("two_targets.log")
        self.assertEqual(self.line(s.guild("23T20:16:30")), ["target", "green", False])
        self.assertEqual(self.line(s.guild("23T20:24:00")), ["target", "green", True])
        self.assertEqual(self.line(Sample("one_target.log").guild("23T17:20:00"))[:2], [None, None])
        log = Log()
        log.on_foot_at(30, td.W9_CODE)
        self.assertIsNotNone(log.guild(100)["hall"])
        self.assertIsNone(self.line(log.guild(100)))                # a hall's list is no job
        self.assertIsNone(self.line(None))

    def test_the_writer_and_the_reader_take_that_alone(self):
        good = [None, ["target", "green", True], [None, None, False]]
        bad = ["target", ["target", "green"], ["target", "green", 1], ["swim", "green", True], ["target", "blue", True], {"a": 1}]
        for ok, v in [(True, v) for v in good] + [(False, v) for v in bad]:
            faults = [0]
            out = recorder._page({"view": "combat", "guild": v}, faults)
            self.assertEqual((out.get("guild", "none"), faults[0]), (v, 0) if ok else ("none", 1), v)
            self.assertIs(recordread.SHAPES["page"]["guild"](v), ok, v)


if __name__ == "__main__":
    unittest.main()
