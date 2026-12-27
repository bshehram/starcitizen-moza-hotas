"""T1138: the dashboard says it when a guild's kill target was never made (`scdash/killtargets.py`, a job's `missing`), and since
T1186 when a generator job's generators were not.

`samples/guild/never_made.log` is one Clear the Board of Dec 23, 2026 (build 13486822), cut with `sanitize.py`: Clement Glidewell, who
was there, and Rashad Arrieta, whom the server never made; every id in it is invented. `no_generator.log` is the Generator Strike at
Killjoy Habs of Dec 26, 2026 (the same build), whose one generator was never made, up to the respawn after it; `generators.log` the Generator
Demolition Contract at Raven's Habs of the same morning, with its two; cut the same way. The other lines are invented, in the real
lines' shape. The times are the log's, in UTC. Run:
    python -m unittest discover -s dashboard/tests -p "test_killtargets.py"
"""
import json
import unittest

import test_guildjobs as G
import test_place_numbers as tp
from scdash import board, guildjobs, killtargets
from scdash.state import State

td, JOB, OTHER = G.td, G.JOBS[0], G.JOBS[1]
STOP, CRASH = "CB_MG_R_Eckhart_KillHVT_M", "CB_MG_R_Eckhart_MultiKillHVT_M"
TRACK, CLEAR = "CB_MG_L_Eckhart_Locate-KillHVT_E", "CB_MG_R_Eckhart_LocateMultiChain-KillHVT_Multi_M"
FORT, DEPOT, LAB, DIG = "liberated-fort-elias", "moraine-depot-of-dedication-vi", "crashcourse-s-growlab", "moraine-dig-site-of-loyalty-ix"
MADE = "Hidden|HiddenInUI|ShowInLog|"                         # the flags of a step as it is made, shown, and of a phase, as logged
SHOWN, PHASE = "ShowInLog|", "Hidden|HiddenInUI|SilentUpdates|IgnoredForInheritedVisibility|OverallPhase|"
COMPUTER = "ShowInLog|DisplayMarkerDistance|AutoAddNewPlayers|"
ARRIETA, GLIDEWELL = "Rashad Arrieta", "Clement Glidewell"
SHIP, FOOT = "phase_a17dc94b-1111-4222-8333-444455556666", "phase_245bbb0e-1111-4222-8333-444455556666"
SOFT, FIRM = ("soft", "No sign of Rashad Arrieta yet: wait before you fly"), ("firm", "Rashad Arrieta never spawned")


INSHIP = ("soft", "The target is in a ship, not here yet: wait before you fly")


def build(state, now, caught_up=True, game=True):
    got = board.build(state, None, None, now, game, td.PST, hints={"caught_up": caught_up})
    assert not got["problems"], got["problems"]
    return got


def word(got, job=0):
    """(level, say) of a job in a payload, or None."""
    g = got["guild"]
    m = g["jobs"][job]["missing"] if g and len(g["jobs"]) > job else None
    return m and (m["level"], m["say"])


def replay(name, after=3600.0):
    """[(the time, the word)] at each change of a sample's word, as the service sees it: the board is built after each line, and
    with no new line only when `next_change_ms` says so; `after`: for how long past the last line."""
    s, state, out, was = G.Sample(name), State(names=tp.NAMES, ref=G.REF), [], None
    for i, ev in enumerate(s.events):
        state.apply(ev)
        t, end = ev.t, s.events[i + 1].t if i + 1 < len(s.events) else ev.t + after
        while t < end or t == ev.t:
            got = build(state, t)
            if word(got) != was:
                was = word(got)
                out.append((round(t, 2), was))
            t = max(got["next_change_ms"] / 1000.0, t + 0.001)
    return out


class Log(G.Log):
    """A job whose lines this file writes. Every method takes the second in the session; `word` builds the board there."""

    def push(self, t, objective, flags, created=0, state="INPROGRESS", mission=JOB):
        return self.line(t, "[Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id %s - objective_id %s - state "
                            "MISSION_OBJECTIVE_STATE_%s - created %d - flags=%s [Team_GameServices][Missions]" % (mission, objective, state, created, flags))

    def new(self, t, text, objective, mission=JOB):
        return self.notice(t, "New Objective: " + text, mission, objective)

    def named(self, t, text="Rashad Arrieta Located at Crashcourse's Growlab", objective="p1", place=LAB, contract=CLEAR, n=1, created=1, phase=None):
        """What a computer done writes: a new phase, the place's marker, its notice."""
        self.push(t, phase or "phase_%d" % n, PHASE, created)
        self.mark(t + .001, JOB, contract, place, objective)
        return self.new(t + .01, text, objective)

    def word(self, t, job=0, **kw):
        return word(build(self.state, self.state.session["start"] + t, **kw), job)

    def next(self, t):
        """The second of the next change with no new line."""
        return build(self.state, self.state.session["start"] + t)["next_change_ms"] / 1000.0 - self.state.session["start"]


def chain(contract=CLEAR):
    """A job that needs a computer first, its computer's site reached and the computer found."""
    log = Log()
    log.take(20, JOB, contract, "Clear the Board", DIG)
    log.new(21, "Go to " + G.LOYALTY, "o0")
    log.done(40, JOB, "Go to " + G.LOYALTY, "o0")
    log.push(40.3, "c1", COMPUTER, 1)
    log.new(40.31, "Use Computer to Get Intel", "c1")
    return log


def accepted(contract=STOP, *places):
    """A job whose targets the accept names."""
    log = Log()
    log.take(20, JOB, contract, "Put a Stop to A Miner", *(places or (FORT,)))
    for i, p in enumerate(places or (FORT,)):
        log.new(21 + i, "Go to " + G.SITES.by_place[p].name, "o%d" % i)
    return log


class TheRealLogs(unittest.TestCase):
    def test_the_target_that_was_never_made(self):
        """Dec 23: named at 7:38:11.77 PM, reached at 7:55:09.88, killed there, and again at 8:02:35; never a step. A minute after the
        computer the page says so: 16 minutes before he got there."""
        self.assertEqual(replay("never_made.log"), [(G.utc("24T03:38:26.780"), SOFT), (G.utc("24T03:39:11.780"), FIRM)])

    def test_the_target_that_was_there(self):
        """The first half of the same job, 7:02 to 7:34 PM: named, made 1.5 s later, reached, dead. No word at any line, nor between them."""
        self.assertEqual([x for x in replay("never_made.log") if x[0] < G.utc("24T03:38:11")], [])
        kill = G.Sample("never_made.log").at("24T03:30:00").contracts["e0000001-0000-4000-8000-000000000001"]["_kill"]
        self.assertEqual([(r.name, r.step in kill.hidden, r.at is not None) for r in kill.rows], [(GLIDEWELL, True, True)])

    def test_the_jobs_of_the_other_samples(self):
        for name in ("one_target.log", "two_steps.log", "two_targets.log"):
            with self.subTest(name):
                self.assertEqual(replay(name), [])

    def test_the_panel_is_at_the_targets_own_site(self):
        """The game's words put Arrieta at the computer's site; his marker stood 231 km from it. And the first computer's work is
        over while the second one, with the same words, is not."""
        s = G.Sample("never_made.log")
        for at, sites in (("24T03:14:31", [("Moraine Farm of Dedication", True), ("Lulu's Lab", False)]),       # reached: he is there
                          ("24T03:20:20", [("Lulu's Lab", False)]), ("24T03:36:00", [("Lulu's Lab", True)]),
                          ("24T03:38:12", [("Warrior's Pride Bunk", False)]), ("24T03:55:20", [("Warrior's Pride Bunk", True)]),
                          ("24T03:56:00", [("Warrior's Pride Bunk", False)])):                                 # named again after the respawn
            with self.subTest(at):
                self.assertEqual([(x["name"], x["at"]) for x in s.guild(at)["jobs"][0]["sites"]], sites)


class NamedByAComputer(unittest.TestCase):
    def test_the_soft_word_comes_by_the_clock_alone_and_goes_with_the_step(self):
        log = chain()
        log.named(100)
        self.assertIsNone(log.word(100.02))
        due = log.next(100.02)
        self.assertAlmostEqual(due, 100.01 + killtargets.SOFT_S, delta=.02)
        self.assertIsNone(log.word(due - .01))
        self.assertEqual(log.word(due), SOFT)
        log.push(due + 19, "k1", MADE, 1)                                         # 34 s after the computer, a target in a ship [seen: Dec 24]
        self.assertIsNone(log.word(due + 19.1))
        self.assertIsNone(log.word(due + 3000))

    def test_a_minute_of_silence_is_the_firm_word_before_the_flight(self):
        """Dec 25: named at 5:37:03 PM, no step in 41 minutes. It comes by the clock alone, at no site, and goes if the step comes after all."""
        log = chain()
        log.named(100)
        due = log.next(100.01 + killtargets.SOFT_S + 1)
        self.assertAlmostEqual(due, 100.01 + killtargets.NEVER_S, delta=.02)
        self.assertEqual(log.word(due - .01), SOFT)
        self.assertEqual(log.word(due), FIRM)
        self.assertEqual(log.word(due + 3000), FIRM)
        job = build(log.state, log.state.session["start"] + due)["guild"]["jobs"][0]
        self.assertEqual((job["take"], job["plan"], job["missing"]["do"]), ("leave", [], "Drop this job. Dropping costs nothing."))
        self.assertEqual(job["lead"], {"level": "stop", "say": "Drop this job", "why": "Rashad Arrieta never spawned"})
        log.push(due + 3600, "k1", MADE, 1)
        self.assertIsNone(log.word(due + 3601))

    def test_a_target_in_a_ship_gets_three_minutes(self):
        """Dec 26, 3:55 PM: the step of a target in a ship came 55.3 s after the computer, Dec 24's after 34 s. The phase's id says which kind
        it is; the one with the man on the ground keeps its minute."""
        for phase, wait in ((SHIP, killtargets.SHIP_S), (FOOT, killtargets.NEVER_S)):
            log = chain()
            log.named(100, phase=phase)
            due, kill = 100.01 + wait, log.state.contracts[JOB]["_kill"]
            self.assertAlmostEqual(kill.due(log.state.session["start"] + due - 1), log.state.session["start"] + due, delta=.02)
            self.assertEqual((log.word(due - .05), log.word(due + .05)), (INSHIP if phase == SHIP else SOFT, FIRM))
        log = chain()
        log.named(100, phase="phase_a17dc94b-1111-4222-8333-444455556666")
        self.assertEqual(log.word(100 + killtargets.NEVER_S + 60), INSHIP)
        log.push(100 + killtargets.NEVER_S + 61, "k1", MADE, 1)
        self.assertIsNone(log.word(100 + killtargets.NEVER_S + 62))
        self.assertIsNone(log.word(100 + killtargets.SHIP_S + 60))
        log = chain()                                                             # the server left within the three minutes: not settled
        log.named(100, phase="phase_a17dc94b-1111-4222-8333-444455556666")
        t = log.state.session["start"]
        log.state.contracts[JOB]["_kill"].cut(t + 100 + killtargets.NEVER_S + 60)
        self.assertIsNone(log.word(100 + killtargets.SHIP_S + 60))

    def test_the_kind_of_target_is_said_at_the_computer(self):
        """Dec 26: Stronghold Oscar's target was in a ship and died in the air; the user flew to Stronghold Malachi in the hope of the same,
        and lost the M80 there in two seconds. The phase said "on foot" five minutes before."""
        chase, title = "CB_MG_G_Eckhart_Locate-KillHVT_H", "Chase Down A Miner"
        for place, name, own in (("killjoy-habs", "Killjoy Habs", "Rule of target"), ("diablo-s-quarters", "Diablo's Quarters", "Red of target")):
            for phase in (SHIP, FOOT, "phase_6a6322fb-1111-4222-8333-444455556666"):
                log = Log()
                log.take(20, JOB, chase, title, "spinebreak-farm")
                log.new(21, "Go to Spinebreak Farm", "o0")
                log.done(40, JOB, "Go to Spinebreak Farm", "o0")
                log.new(41, "Use Computer to Get Intel", "c1")
                log.done(99, JOB, "Use Computer to Get Intel", "c1")
                log.named(100, "Go to " + name, "p1", place, chase, phase=phase)
                log.push(101, "k1", MADE, 1)
                got = build(log.state, log.state.session["start"] + 102)["guild"]["jobs"][0]
                site = got["sites"][0]
                with self.subTest(place=place, phase=phase):
                    self.assertEqual((got["step"], got["missing"], site["name"], site["at"]), ("target", None, name, False))
                    was = "red" if place == "diablo-s-quarters" else "green"
                    if phase == SHIP:
                        self.assertEqual((got["take"], site["rate"], got["rule"], got["plan"], site["note"]), ("yes", "yellow", guildjobs.IN_A_SHIP, [], None))
                    else:
                        self.assertEqual((site["rate"], got["rule"]), (was, (guildjobs.ON_FOOT + " " if phase == FOOT else "") + own))
                    worst = phase == FOOT and place == "diablo-s-quarters"                # the table's own FOS-M8
                    self.assertEqual(got["take"], "leave" if worst else "yes")
                    self.assertEqual(got["lead"], {"level": "stop", "say": "Drop this job", "why": "The target is on foot, under 1 x FOS-M8"} if worst
                                     else {"level": "ship", "say": None, "why": "The target is in a ship"} if phase == SHIP else None)

    def test_the_words(self):
        log = chain()
        log.named(100)
        at = log.state.session["start"]
        self.assertEqual(build(log.state, at + 120)["guild"]["jobs"][0]["missing"],
                         {"level": "soft", "say": SOFT[1], "do": None})
        log.done(200, JOB, "Rashad Arrieta Located at Crashcourse's Growlab", "p1")
        job = build(log.state, at + 211)["guild"]["jobs"][0]
        self.assertEqual(job["missing"], {"level": "firm", "say": FIRM[1], "do": "Drop this job. Dropping costs nothing."})
        self.assertEqual((job["take"], job["rule"], job["plan"], job["sites"][0]["note"]), ("leave", None, [], None))

    def test_a_step_made_in_time_and_two_targets_in_turn(self):
        log = chain()
        log.named(100, "Clement Glidewell Located at Crashcourse's Growlab")
        log.push(101.5, "k1", MADE, 1)
        self.assertIsNone(log.word(200))
        log.named(300, "Rashad Arrieta Located at " + G.ELIAS, "p2", FORT, n=2)
        self.assertEqual(log.word(320), SOFT)                                    # the first one's step is not his
        log.push(321, "k2", MADE, 1)
        self.assertIsNone(log.word(330))

    def test_only_a_new_phase_is_a_computers_word(self):
        """The same notice with no phase, or with an old phase pushed again, or long after one: nobody named him now."""
        for why, kw in (("no phase", None), ("an old one", {"created": 0})):
            with self.subTest(why):
                log = chain()
                if kw is None:
                    log.mark(100, JOB, CLEAR, LAB, "p1")
                    log.new(100, "Rashad Arrieta Located at Crashcourse's Growlab", "p1")
                else:
                    log.named(100, **kw)
                self.assertIsNone(log.word(500))
        log = chain()
        log.push(100, "phase_1", PHASE, 1)
        log.new(100 + killtargets.PHASE_S + 1, "Rashad Arrieta Located at Crashcourse's Growlab", "p1")
        self.assertIsNone(log.word(500))

    def test_go_to_is_the_target_only_after_the_phase_of_a_job_with_one_computer(self):
        log = chain(TRACK)
        self.assertIsNone(log.word(400))                                         # the computer's own site, reached at 40
        log.named(500, "Go to Crashcourse's Growlab", contract=TRACK)
        self.assertEqual(log.word(520), ("soft", "No sign of the target yet: wait before you fly"))
        log.done(600, JOB, "Go to Crashcourse's Growlab", "p1")
        self.assertEqual(log.word(611), ("firm", "The target never spawned"))
        for record in (CLEAR, "CB_MG_R_Eckhart_LocateChain-KillHVT_M", "CB_MG_G_Eckhart_Locate-KillHVT_Locked_H"):
            with self.subTest(record):                                           # the next computer's site, as far as anyone knows
                log = chain(record)
                log.named(500, "Go to Crashcourse's Growlab", contract=record)
                log.done(600, JOB, "Go to Crashcourse's Growlab", "p1")
                self.assertIsNone(log.word(700))


class NamedAtTheAccept(unittest.TestCase):
    def test_no_word_before_the_site_is_reached(self):
        """The step came up to 7 minutes after the accept."""
        self.assertIsNone(accepted().word(4000))

    def test_the_firm_word_comes_by_the_clock_alone_and_goes_with_the_step(self):
        for why, late in (("the notice", lambda log, t: log.new(t, "Neutralize A Miner", "k1")),
                          ("the push", lambda log, t: log.push(t, "k1", SHOWN)), ("made only now", lambda log, t: log.push(t, "k1", MADE, 1))):
            with self.subTest(why):
                log = accepted()
                log.done(100, JOB, "Go to " + G.ELIAS, "o0")
                due = log.next(100.5)
                self.assertAlmostEqual(due, 100 + killtargets.FIRM_S, delta=.002)
                self.assertIsNone(log.word(due - .01))
                self.assertEqual(log.word(due), ("firm", "The target never spawned"))
                late(log, due + 60)
                self.assertIsNone(log.word(due + 61))

    def test_reached_with_the_step(self):
        """Its push a few ms before the arrival [seen: Dec 23, 5:20 PM], or its notice after it; made before in both."""
        for before in (True, False):
            log = accepted()
            log.push(50, "k1", MADE, 1)
            if before:
                log.push(99.99, "k1", SHOWN)
            log.done(100, JOB, "Go to " + G.ELIAS, "o0")
            if not before:
                log.new(100.3, "Neutralize A Miner", "k1")
            self.assertIsNone(log.word(500))

    def test_a_step_that_was_made_and_not_shown_is_not_settled(self):
        log = accepted()
        log.push(50, "k1", MADE, 1)
        log.done(100, JOB, "Go to " + G.ELIAS, "o0")
        self.assertIsNone(log.word(500))

    def test_two_targets(self):
        """One step made: at the first site reached it is not shown, so it is the other's. Two made: not settled."""
        for made, want in ((1, "firm"), (2, None)):
            with self.subTest(made=made):
                log = accepted(CRASH, FORT, DEPOT)
                for i in range(made):
                    log.push(50 + i, "k%d" % i, MADE, 1)
                log.done(100, JOB, "Go to " + G.ELIAS, "o0")
                self.assertEqual((log.word(120) or [None])[0], want)
        log = accepted(CRASH, FORT, DEPOT)
        log.push(50, "k0", MADE, 1)
        log.done(100, JOB, "Go to " + G.ELIAS, "o0")
        log.done(300, JOB, "Go to " + G.DEDICATION, "o1")
        log.new(300.2, "Neutralize The Other", "k0")
        self.assertEqual(log.word(400)[0], "firm", "the second man is there; the first one never was")

    def test_someone_else_did_it(self):
        """The game takes the place back [seen: Dec 23, 9:39 AM]; the other man's site is judged for itself."""
        log = accepted(CRASH, FORT, DEPOT)
        log.push(50, "k0", MADE, 1)
        log.push(51, "k1", MADE, 1)
        log.push(90, "k0", "Hidden|ShowInLog|", state="COMPLETED")
        log.notice(90, "Objective Withdrawn: Go to " + G.ELIAS, JOB, "o0")
        self.assertIsNone(log.word(200))
        log.done(300, JOB, "Go to " + G.DEDICATION, "o1")
        self.assertIsNone(log.word(400), "his step was made")
        log = accepted()
        log.done(100, JOB, "Go to " + G.ELIAS, "o0")
        log.over(105, JOB, "Complete")
        self.assertIsNone(log.word(200))


class ARespawn(unittest.TestCase):
    def again(self, log, t, objective="p2"):
        log.mark(t, JOB, CLEAR, LAB, objective)
        log.notice(t, "Contract Accepted:  Clear the Board", JOB)
        log.new(t, "Rashad Arrieta Located at Crashcourse's Growlab", objective)

    def test_a_target_seen_before_it_is_not_missing_after_it(self):
        log = chain()
        log.named(100)
        log.push(101, "k1", MADE, 1)
        log.done(200, JOB, "Rashad Arrieta Located at Crashcourse's Growlab", "p1")
        log.new(200.3, "Neutralize Rashad Arrieta", "k1")
        self.again(log, 300)
        log.done(400, JOB, "Rashad Arrieta Located at Crashcourse's Growlab", "p2")   # no notice of the step this time
        self.assertIsNone(log.word(500))

    def test_the_firm_word_stays(self):
        log = chain()
        log.named(100)
        log.done(200, JOB, "Rashad Arrieta Located at Crashcourse's Growlab", "p1")
        self.assertEqual(log.word(211), FIRM)
        self.again(log, 300)
        self.assertEqual(log.word(301), FIRM)
        log.done(400, JOB, "Rashad Arrieta Located at Crashcourse's Growlab", "p2")
        self.assertEqual(log.word(401), FIRM)

    def test_a_wait_cut_short_starts_again(self):
        log = accepted()
        log.done(100, JOB, "Go to " + G.ELIAS, "o0")
        log.new(105, "Go to " + G.ELIAS, "o7")
        self.assertIsNone(log.word(200))
        log.done(300, JOB, "Go to " + G.ELIAS, "o7")
        self.assertIsNone(log.word(305))
        self.assertEqual(log.word(310)[0], "firm")


class WhatTheLogCannotSettle(unittest.TestCase):
    def test_a_job_kept_from_another_log(self):
        """Announced half a second after the user came into the world. What a computer names from then on is judged."""
        log = Log()
        came = log.state.session["in_game_since"] - log.state.session["start"]
        log.mark(came + .4, JOB, STOP, FORT, "o0")
        log.notice(came + .5, "Contract Accepted:  Put a Stop to A Miner", JOB)
        log.new(came + .5, "Go to " + G.ELIAS, "o0")
        log.done(100, JOB, "Go to " + G.ELIAS, "o0")
        self.assertIsNone(log.word(200))
        log = Log()
        log.mark(came + .4, JOB, CLEAR, FORT, "o0")
        log.notice(came + .5, "Contract Accepted:  Clear the Board", JOB)
        log.new(came + .5, "Clement Glidewell Located at " + G.ELIAS, "o0")
        log.done(100, JOB, "Clement Glidewell Located at " + G.ELIAS, "o0")
        self.assertIsNone(log.word(200))
        log.named(300)
        self.assertEqual(log.word(320), SOFT)

    def test_the_server_left_while_the_time_ran(self):
        for why, end in (("another server", lambda log: log.line(105, "[Notice] <Join PU> address[0.0.0.0] port[1] shard[x] locationId[1] [Team_X]")),
                         ("the menu", lambda log: log.line(105, "[Notice] <RequestFrontEnd> x"))):
            for named in (True, False):
                with self.subTest(why, named=named):
                    log = chain() if named else accepted()
                    if named:
                        log.named(100)
                    else:
                        log.done(100, JOB, "Go to " + G.ELIAS, "o0")
                    end(log)
                    if why == "the menu":
                        log.state._on_front_end(G.types.SimpleNamespace(t=log.state.session["start"] + 105, reason="OnLobbyPostGameUnload"))
                    self.assertIsNone(log.word(300))

    def test_no_wait_runs_out_in_a_log_half_read_or_after_a_crash(self):
        """The time is then the last line's."""
        for kw in ({"caught_up": False}, {"game": False}):
            with self.subTest(**kw):
                log = accepted()
                log.done(100, JOB, "Go to " + G.ELIAS, "o0")
                self.assertIsNone(log.word(500, **kw))
                log.notice(130, "Entering Private Property", td.JOB_B)
                self.assertEqual(log.word(500, **kw)[0], "firm")

    def test_other_jobs(self):
        for record in ("CFP_Pyro_RegionD_M_KillShip", "CB_MG_G_Hockrow_Sabotage_Generators_Single_H", "CB_MG_L_Eckhart_AttackOnAllFronts_VE", "", None):
            self.assertIsNone(killtargets.of(record), record)
        for shape in ("KillHVT", "MultiKillHVT", "Locate-KillHVT", "Locate_Locked-KillHVT", "LocateMultiChain-KillHVT_Multi", "KillHVT_Locked"):
            self.assertEqual(killtargets.of("CB_MG_G_Eckhart_%s_VH" % shape).shape, shape)
        table = json.loads((G.HERE.parent / "reference" / "contracts.json").read_text(encoding="utf-8"))
        records = [r for r in table["contracts"] if "HVT" in r]
        self.assertGreater(len(records), 10)
        self.assertEqual([r for r in records if killtargets.of(r) is None], [], "every such record of the game's table")

    def test_a_hostile_log_is_bounded(self):
        k = killtargets.of(CRASH)
        for i in range(2000):
            k.pushed("k%d" % i, ("Hidden", "ShowInLog"), True, False, float(i))
            k.told("active", "Go to Place %d" % i, "o%d" % i, float(i))
            k.told("active", "Go to One Place", "x%d" % i, float(i))
            k.told("active", "Read page %d" % i, "r%d" % i, float(i))
        self.assertLessEqual(max(len(k.steps), len(k.hidden), len(k.others), *(len(r.ids) for r in k.rows)), killtargets.MAX_IDS)
        self.assertLessEqual(len(k.rows), killtargets.MAX_TARGETS)


# ------------------------------------------------------------------------------ the generators (T1186)

STRIKE, KILLJOY, SPINE = "CB_MG_G_Hockrow_Sabotage_Generators_Single_H", "killjoy-habs", "spinebreak-farm"      # in the table: one generator, and four
OWN = "Hidden|SilentUpdates|"                                 # a step of the job itself as it is made, and one half of a generator's
MACHINE = "SilentUpdates|DisplayMarkerDistance|AutoAddNewPlayers|"
ONE, SEVERAL = ("firm", "The generator never spawned"), ("firm", "The generators never spawned")


def strike(place=KILLJOY, made=(), reached=None):
    """A generator job taken at 20; `made`: when each generator was; `reached`: when the user was there."""
    log = Log()
    log.take(20, JOB, STRIKE, "Generator Strike", place)
    log.new(21, "Go to " + G.SITES.by_place[place].name, "o0")
    for i, t in enumerate(made):
        machine(log, t, i)
    if reached:
        there(log, reached, place)
    return log


def machine(log, t, i=0, created=1):
    log.push(t, "h%d" % i, OWN, created)
    log.push(t, "g%d" % i, MACHINE, created)


def there(log, t, place=KILLJOY, objective="o0"):
    """Reached, and the job's own steps shown, as at Killjoy Habs."""
    log.done(t, JOB, "Go to " + G.SITES.by_place[place].name, objective)
    log.push(t + .18, "d1", "ShowInLog|RespectInheritedVisibility|", 1)
    log.push(t + .18, "d2", "SilentUpdates|", 1)
    log.new(t + .19, "Destroy Power Generators", "d1")


class TheGeneratorsOfTheRealLogs(unittest.TestCase):
    def test_the_generator_that_was_never_made(self):
        """Dec 26: Killjoy Habs reached at 9:08:07.985 AM. The word stands through the return, the death and the respawn, and an hour on."""
        self.assertEqual(replay("no_generator.log"), [(G.utc("26T17:08:17.980"), ONE)])

    def test_the_generators_that_were_there(self):
        """Raven's Habs, half an hour before: both made 44 s before the arrival. No word at any line, nor between them."""
        self.assertEqual(replay("generators.log"), [])
        rule = G.Sample("generators.log").at("26T16:50:00").contracts["e0000001-0000-4000-8000-000000000001"]["_kill"]
        self.assertEqual((rule.made, rule.kept, rule.at), (True, False, G.utc("26T16:49:23.180")))


class AGeneratorNeverMade(unittest.TestCase):
    def test_the_word_comes_by_the_clock_alone_and_goes_with_a_generator(self):
        for why, late in (("made only now", lambda log, t: machine(log, t)), ("one made before", lambda log, t: machine(log, t, created=0))):
            with self.subTest(why):
                log = strike(reached=100)
                due = log.next(100.5)
                self.assertAlmostEqual(due, 100 + killtargets.FIRM_S, delta=.002)
                self.assertIsNone(log.word(due - .01))
                self.assertEqual(log.word(due), ONE)
                self.assertEqual(log.word(due + 3000), ONE)
                late(log, due + 60)
                self.assertIsNone(log.word(due + 60.1))
                self.assertIsNone(log.word(due + 3000))

    def test_the_words(self):
        """As many as the site's row has; more than one where nobody counted them."""
        self.assertNotIn("moraine-farm-of-vigor-ix", G.TABLE["sites"])
        for place, want in ((KILLJOY, ONE), (SPINE, SEVERAL), ("moraine-farm-of-vigor-ix", SEVERAL)):
            with self.subTest(place):
                self.assertEqual(strike(place, reached=100).word(111), want)
        log = strike(reached=100)
        job = build(log.state, log.state.session["start"] + 111)["guild"]["jobs"][0]
        self.assertEqual(job["missing"], {"level": "firm", "say": ONE[1], "do": "Drop this job. Dropping costs nothing."})
        self.assertEqual((job["take"], job["rule"], job["plan"], job["sites"][0]["note"]), ("leave", None, [], None))

    def test_no_word_before_the_site_is_reached(self):
        log = strike()
        self.assertIsNone(log.word(4000))
        log.push(4000, "d1", "Hidden|ShowInLog|", 1)                             # the job's own steps, as the site loads
        log.push(4000, "d2", OWN, 1)
        self.assertIsNone(log.word(5000))

    def test_the_jobs_own_steps_are_no_generators(self):
        """One of them is made with the flags of a generator's other half."""
        log = strike()
        log.push(50, "d0", "Hidden|ShowInLog|", 1)
        log.push(50, "d3", OWN, 1)
        log.push(50.2, "d3", "SilentUpdates|ShowProgress|RespectInheritedVisibility|")
        there(log, 100)
        self.assertEqual(log.word(111), ONE)

    def test_made_before_the_arrival(self):
        """At the accept, or as the site loads; a wreck by the time he is there has its step too [seen: Dec 22 and 23]."""
        for made in ((21.5, 21.6), (99.4,)):
            self.assertIsNone(strike(made=made, reached=100).word(4000))

    def test_a_return_is_no_arrival(self):
        log = strike()
        log.new(50, "Return to Killjoy Habs", "r1")
        log.done(60, JOB, "Return to Killjoy Habs", "r1")
        self.assertIsNone(log.word(200))

    def test_the_place_taken_back_and_the_job_over(self):
        log = strike(reached=100)
        log.notice(200, "Objective Withdrawn: Go to Killjoy Habs", JOB, "o0")
        self.assertIsNone(log.word(300))
        log = strike(reached=100)
        log.over(105, JOB, "Complete")
        self.assertIsNone(log.word(300))


class ARespawnAtTheGenerators(unittest.TestCase):
    def again(self, log, t):
        """What the game writes then: the marker with a new objective, the accept, both notices."""
        log.mark(t, JOB, STRIKE, KILLJOY, "o7")
        log.notice(t, "Contract Accepted:  Generator Strike", JOB)
        log.new(t, "Destroy Power Generators", "d1")
        log.new(t, "Go to Killjoy Habs", "o7")

    def test_a_generator_seen_before_it_is_not_missing_after_it(self):
        """They are not made again [seen: Dec 22, taken at 1:41 PM, dead before 2:06 PM, there at 2:54 PM]."""
        log = strike(made=(50,))
        self.again(log, 300)
        there(log, 400, objective="o7")
        self.assertIsNone(log.word(4000))

    def test_the_word_stays(self):
        log = strike(reached=100)
        self.assertEqual(log.word(111), ONE)
        self.again(log, 300)
        self.assertEqual(log.word(301), ONE)
        there(log, 400, objective="o7")
        self.assertEqual(log.word(401), ONE)

    def test_a_wait_cut_short_starts_again(self):
        log = strike(reached=100)
        self.again(log, 105)
        self.assertIsNone(log.word(200))
        there(log, 300, objective="o7")
        self.assertIsNone(log.word(309))
        self.assertEqual(log.word(310), ONE)


class GeneratorsTheLogCannotSettle(unittest.TestCase):
    def test_a_job_kept_from_another_log(self):
        """Announced half a second after the user came into the world: they may have been made in the log before."""
        log = Log()
        came = log.state.session["in_game_since"] - log.state.session["start"]
        log.mark(came + .4, JOB, STRIKE, KILLJOY, "o0")
        log.notice(came + .5, "Contract Accepted:  Generator Strike", JOB)
        log.new(came + .5, "Go to Killjoy Habs", "o0")
        there(log, 100)
        self.assertIsNone(log.word(4000))

    def test_the_server_left_while_the_time_ran(self):
        for at, want in ((105, None), (150, ONE)):                               # after it the word had been said
            with self.subTest(at=at):
                log = strike(reached=100)
                log.line(at, "[Notice] <Join PU> address[0.0.0.0] port[1] shard[x] locationId[1] [Team_X]")
                self.assertEqual(log.word(300), want)

    def test_no_wait_runs_out_in_a_log_half_read_or_after_a_crash(self):
        for kw in ({"caught_up": False}, {"game": False}):
            with self.subTest(**kw):
                log = strike(reached=100)
                self.assertIsNone(log.word(500, **kw))
                log.notice(130, "Entering Private Property", td.JOB_B)
                self.assertEqual(log.word(500, **kw), ONE)

    def test_the_records(self):
        table = json.loads((G.HERE.parent / "reference" / "contracts.json").read_text(encoding="utf-8"))["contracts"]
        mine = {r for r in table if killtargets.generators_of(r)}
        self.assertEqual(mine, {r for r, row in table.items() if row.get("template") == "DestroyItems_Starchitect_Generators"})
        self.assertEqual(len(mine), 3)
        self.assertFalse([r for r in mine if killtargets.of(r)], "no record has both rules")
        for record in (STOP, "CB_MG_L_NorthRock_Sabotage_Infrastructures_Single_E", "CB_MG_G_Hockrow_Sabotage_Servers_Single_H_Locked", "", None):
            self.assertIsNone(killtargets.generators_of(record), record)


if __name__ == "__main__":
    unittest.main()
