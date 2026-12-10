"""Stage M2: the rig's own buttons (`scdash/riginput.py`) and the operator rule
(`scdash/operatormode.py`), alone, without a service (design/modes/MODES.md §2, "The operator rule";
dashboard/CLAUDE.md, "The rig's inputs"). The service's side is tests/test_riginput_service.py.

**No test here reaches the real stick or throttle.** The run sets the tests' fence
(SCDASH_TEST_NO_GAME, tests/scdash_testlib.py), under which `riginput.default_backend()` gives the
fenced backend, which loads no DLL (`TheFence`); every other test hands the reader a stand-in
backend, or an `HidBackend` whose loader gives fakes of cfgmgr32.dll, hid.dll and kernel32.dll,
and since stage H2 user32.dll for the foreground look (`World`: every function refuses a call unless the backend set the probe's signature, and any
function they do not define is a fault). Where a test could reach a real DLL by mistake,
`ctypes.WinDLL`, and ctypes' own `_dlopen` under it, are replaced by recorders that refuse
(`no_dll`). The numbered tests are design/modes/HID.md §5's."""
import contextlib
import ctypes
import ctypes.wintypes as wt
import json
import os
import random
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
from scdash import operatormode as om, refdata, riginput as ri, service

MTQ, AB6 = ri.MTQ, ri.AB6


def m(*buttons):
    """A dwButtons mask with these buttons held (bit n-1 is button n)."""
    out = 0
    for b in buttons:
        out |= 1 << (b - 1)
    return out


REST = m(17, 22, 26, 28, 30)                     # the MTQ at rest, as T171's probe read it
GAME, OTHER = 4242, 5151                         # made-up process ids: the game's, another program's (stage H2)


def pairs(edges):
    """The (device, button) of each edge `take()` gave; each must be a triple whose third part is a
    process id or None (stage H2: every edge carries its poll's foreground look)."""
    for e in edges:
        assert len(e) == 3 and (e[2] is None or (isinstance(e[2], int) and e[2] > 0)), e
    return [(d, b) for d, b, _ in edges]


# ---------------------------------------------------------------------------- the operator rule

STATES = [{"operator": None, "laser": None}] + [{"operator": o, "laser": None} for o in om.OPERATORS]
KNOB = {17: "GUN", 18: "MSL", 19: "SCN", 20: "MINE", 21: "SALV"}
NOTHING = {"operator": None, "laser": None}


def pub(st):
    """The board's part of a model (`Tracker.model`): the operator and the laser."""
    return {"operator": st["operator"], "laser": st["laser"]}


class TheRule(unittest.TestCase):
    """Every event in every state, the laser left out (LASER_TRACKING False, the shipped value), with
    no seat lists and no master word (a class the ships table lacks, the stream off): the rule before
    T218 but for the toggle, which since T218 gives "?" where the game's files do not settle it (from
    MSL with no mode before it known, and from SCN, MINE or SALV). The seat-aware rule is
    TheSeatAwareRule below."""

    def test_the_shipped_flags(self):
        # Checked in a ship since the user's flight of 2026-12-03 (the mode knob; the missile toggle
        # not settled, task T216): test_readouts.CheckedInFlightTest holds what it changes on the
        # band's key.
        self.assertIs(om.CHECKED, True)
        self.assertIs(om.LASER_TRACKING, False)
        self.assertIsNone(om.LASER_START)
        self.assertEqual(om.KNOB, KNOB)
        self.assertEqual((om.MISSILE_TOGGLE, om.LASER_TOGGLE), (4, 24))
        self.assertEqual((om.MTQ, om.AB6), (ri.MTQ, ri.AB6))

    def test_every_event_in_every_state(self):
        for state in STATES:
            op = state["operator"]
            for b, mode in KNOB.items():
                self.assertEqual(pub(om.step(state, MTQ, b)), {"operator": mode, "laser": None}, (state, b))
            want = {"GUN": "MSL", "MSL": "?", "SCN": "?", "MINE": "?", "SALV": "?"}.get(op)
            self.assertEqual(pub(om.step(state, AB6, 4)), {"operator": want, "laser": None}, state)
            self.assertEqual(pub(om.step(state, AB6, 24)), state, "the rocker center with no laser tracking")
            for device, b in ((AB6, 1), (AB6, 17), (MTQ, 4), (MTQ, 24), (MTQ, 22), (MTQ, 16), (MTQ, 26), ("x", 17)):
                self.assertEqual(pub(om.step(state, device, b)), state, (state, device, b))

    def test_mining_shows_no_laser_while_tracking_is_off(self):
        st = om.step(om.EMPTY, MTQ, 20)
        self.assertEqual(pub(st), {"operator": "MINE", "laser": None})
        for _ in range(3):
            st = om.step(st, AB6, 24)
            self.assertEqual(pub(st), {"operator": "MINE", "laser": None})
        with mock.patch.object(om, "LASER_START", "FRACTURE"):        # a start state alone switches nothing on
            self.assertEqual(om.step(om.EMPTY, MTQ, 20)["laser"], None)

    def test_step_is_pure(self):
        st = {"operator": "GUN", "laser": None}
        before = dict(st)
        new = om.step(st, AB6, 4)
        self.assertEqual(st, before)
        self.assertIsNot(new, st)

    def test_odd_models_are_read_as_unknown(self):
        for bad in (None, {}, {"operator": "gun"}, {"operator": 5, "laser": "FRACTURE"}, "GUN", []):
            self.assertEqual(pub(om.step(bad, AB6, 4)), {"operator": None, "laser": None}, bad)
        self.assertEqual(pub(om.step({"operator": "GUN", "laser": "EXTRACT"}, AB6, 99)), {"operator": "GUN", "laser": None},
                         "a laser outside Mining is dropped")


class TheLaserBehindItsFlag(unittest.TestCase):
    """The fracture and extract toggle, built and tested behind LASER_TRACKING (Q7)."""

    def setUp(self):
        p1 = mock.patch.object(om, "LASER_TRACKING", True)
        p2 = mock.patch.object(om, "LASER_START", "FRACTURE")
        p1.start(), p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def test_every_event_with_the_laser(self):
        states = STATES + [{"operator": "MINE", "laser": "FRACTURE"}, {"operator": "MINE", "laser": "EXTRACT"}]
        for state in states:
            op = state["operator"]
            for b, mode in KNOB.items():
                if mode != "MINE":
                    want = {"operator": mode, "laser": None}
                elif op == "MINE":
                    want = {"operator": "MINE", "laser": None}   # a repeat set in Mining: not known
                else:
                    want = {"operator": "MINE", "laser": "FRACTURE"}
                self.assertEqual(pub(om.step(state, MTQ, b)), want, (state, b))
            self.assertEqual(om.step(state, AB6, 4)["laser"], None)
            flip = {"FRACTURE": "EXTRACT", "EXTRACT": "FRACTURE"}.get(state["laser"])
            want24 = {"operator": "MINE", "laser": flip} if flip else state
            self.assertEqual(pub(om.step(state, AB6, 24)), want24, state)

    def test_a_round_trip(self):
        t = om.Tracker()
        seen = []
        for device, b in ((MTQ, 20), (AB6, 24), (AB6, 24), (AB6, 24), (MTQ, 19), (MTQ, 20)):
            t.press(device, b)
            seen.append(t.model["laser"])
        self.assertEqual(seen, ["FRACTURE", "EXTRACT", "FRACTURE", "EXTRACT", None, "FRACTURE"])

    def test_an_unset_start_keeps_the_laser_unknown(self):
        with mock.patch.object(om, "LASER_START", None):
            st = om.step(om.EMPTY, MTQ, 20)
            self.assertEqual(pub(st), {"operator": "MINE", "laser": None})
            self.assertEqual(om.step(st, AB6, 24), st)


class TheTracker(unittest.TestCase):
    def test_press_and_reset_say_whether_the_model_changed(self):
        t = om.Tracker()
        self.assertEqual(t.model, NOTHING)
        self.assertFalse(t.reset())
        first = t.model
        self.assertTrue(t.press(MTQ, 17))
        self.assertEqual(t.model, {"operator": "GUN", "laser": None})
        self.assertEqual(first, NOTHING, "the model is replaced, never changed in place")
        self.assertFalse(t.press(MTQ, 17))
        self.assertFalse(t.press(AB6, 24))
        self.assertTrue(t.press(AB6, 4))
        self.assertEqual(t.model["operator"], "MSL")
        self.assertTrue(t.press(AB6, 4))
        self.assertEqual(t.model["operator"], "GUN")
        held = t.model
        self.assertTrue(t.reset())
        self.assertEqual(t.model, NOTHING)
        self.assertEqual(held, {"operator": "GUN", "laser": None})
        self.assertFalse(t.press(AB6, 4), "the toggle from unknown stays unknown")
        self.assertTrue(t.press(MTQ, 19))
        self.assertTrue(t.press(AB6, 4))
        self.assertEqual(t.model, {"operator": "?", "laser": None}, "the toggle from scan: not known (T218: \"?\")")
        self.assertFalse(t.press(AB6, 4), "the toggle from \"?\" stays \"?\"")


# ---------------------------------------------------------------------------- the reader, step by step

# ------------------------------------------------- task T218: the seat's lists and the master word

# The Golem's pilot seat as ships.json carries it: written out here from the game's record
# (OperatorModeAvailability_DRAK_Golem_MiningSeat, T216's DIAGNOSIS §4.1 and out/availability.txt),
# not read from the table or the code. `by_master` is the record's second array.
GOLEM = {"seat": "DRAK_Golem_SCItem_Seat_Pilot", "record": "OperatorModeAvailability_DRAK_Golem_MiningSeat",
         "SCM": {"default": "GUN", "modes": ["GUN", "MSL", "SCN", "MINE"]},
         "NAV": {"default": "QTM", "modes": ["FLT", "SCN", "MINE", "QTM"]},
         "by_master": {"SCM": {"default": "GUN", "modes": ["GUN", "MSL", "SCN", "MINE"]},
                       "NAV": {"default": "QTM", "modes": ["GUN", "MSL", "SCN", "MINE", "QTM"]}}}
# The Salvation's (SalvageSeat_onlyguns): no Missile in any list.
SALVATION = {"seat": "RSI_Salvation_SCItem_SeatDashboard", "record": "OperatorModeAvailability_SalvageSeat_onlyguns",
             "SCM": {"default": "GUN", "modes": ["GUN", "SCN", "SALV"]},
             "NAV": {"default": "QTM", "modes": ["FLT", "SCN", "QTM", "SALV"]},
             "by_master": {"SCM": {"default": "GUN", "modes": ["GUN", "SCN", "SALV"]},
                           "NAV": {"default": "QTM", "modes": ["GUN", "SCN", "QTM", "SALV"]}}}
EVENTS = ("K17", "K18", "K19", "K20", "K21", "T")
# Every cell of T216 §1's table for the Golem, with the open points open (the shipped constants): the
# state's label -> the operator after each event. "MSL<GUN" is Missile entered from GUN, "MSL<SCN" from
# SCN by the knob, "MSL<-" with nothing known before it. In NAV the record's two arrays disagree on
# GUN and MSL, so a request for either, and the toggle, is "?" (T216 step 8 settles which array).
CELLS = {
    "SCM": {
        "none":    (("GUN", "MSL", "SCN", "MINE", None, None)),
        "GUN":     (("GUN", "MSL", "SCN", "MINE", "GUN", "MSL")),
        "MSL<GUN": (("GUN", "MSL", "SCN", "MINE", "MSL", "GUN")),
        "MSL<SCN": (("GUN", "MSL", "SCN", "MINE", "MSL", "?")),
        "MSL<-":   (("GUN", "MSL", "SCN", "MINE", "MSL", "?")),
        "SCN":     (("GUN", "MSL", "SCN", "MINE", "SCN", "?")),
        "MINE":    (("GUN", "MSL", "SCN", "MINE", "MINE", "?")),
    },
    "NAV": {
        "none":    (("?", "?", "SCN", "MINE", None, None)),
        "QTM":     (("?", "?", "SCN", "MINE", "QTM", "?")),
        "SCN":     (("?", "?", "SCN", "MINE", "SCN", "?")),
        "MINE":    (("?", "?", "SCN", "MINE", "MINE", "?")),
        "GUN":     (("GUN", "?", "SCN", "MINE", "GUN", "?")),
    },
}
# A master switch from each state: (from, state) -> the operator after it. Into NAV it is NAV's default,
# QTM, whatever the state (KEEP_ON_SWITCH False since 2026-12-09, task T507).
SWITCHES = {
    ("SCM", "none"): "QTM", ("SCM", "GUN"): "QTM", ("SCM", "MSL<GUN"): "QTM", ("SCM", "SCN"): "QTM", ("SCM", "MINE"): "QTM",
    ("NAV", "QTM<GUN"): "GUN", ("NAV", "QTM<MSL"): "?", ("NAV", "QTM<-"): "?", ("NAV", "SCN"): "?",
    ("NAV", "MINE"): "?", ("NAV", "none"): "?",
}


def state(master, label):
    """A model a test writes: the master, and the operator with what it was entered from."""
    op, _, before = label.partition("<")
    st = {"operator": None if op == "none" else op, "laser": None, "master": master}
    if before and before != "-":
        st["before_msl" if op == "MSL" else "before_nav"] = before
    return st


def event(st, e, seat=GOLEM):
    if e == "T":
        return om.step(st, AB6, 4, seat)
    return om.step(st, MTQ, int(e[1:]), seat)


def play(events, seat=GOLEM):
    """A Tracker through a script: "SCM" / "NAV" / None a master word, "K17".."K21" a detent, "T" the
    toggle, "OUT" a press with another window in front. The operator after each step."""
    t = om.Tracker()
    t.seat = seat
    seen = []
    for e in events:
        if e in ("SCM", "NAV", None):
            t.master(e)
        elif e == "OUT":
            t.outside()
        elif e == "T":
            t.press(AB6, 4)
        else:
            t.press(MTQ, int(e[1:]))
        seen.append(t.model["operator"])
    return seen


class TheSeatAwareRule(unittest.TestCase):
    """T218 (T216's DIAGNOSIS §4.2 and §4.5): the seat's lists per master mode, the master switch, and
    "?" wherever the game's files leave the game's answer open."""

    def test_the_open_points_ship_open(self):
        # Each is settled only on evidence (the session recorder, the user's captures): until then None.
        # KEEP_ON_SWITCH was settled False on 2026-12-09 (task T507: the user's capture and word).
        self.assertEqual((om.LIST, om.KEEP_ON_SWITCH, om.TOGGLE_BACK, om.SCM_RETURN, om.TOGGLE_ENTERS),
                         (None, False, None, None, None))
        self.assertEqual(om.WORDS, ("GUN", "MSL", "SCN", "MINE", "SALV", "QTM"))
        self.assertEqual(om.UNKNOWN, "?")

    def test_every_cell_of_the_table(self):
        for master, rows in CELLS.items():
            for label, want in rows.items():
                st = state(master, label)
                got = tuple(event(st, e)["operator"] for e in EVENTS)
                self.assertEqual(got, want, (master, label))

    def test_every_master_switch(self):
        for (frm, label), want in SWITCHES.items():
            to = "NAV" if frm == "SCM" else "SCM"
            got = om.master(state(frm, label), to, GOLEM)
            self.assertEqual((got["operator"], got["master"]), (want, to), (frm, label))

    def test_the_first_master_and_a_master_gone_and_back_change_nothing(self):
        self.assertEqual(play(["K19", "SCM"]), ["SCN", "SCN"])
        self.assertEqual(play(["K17", "SCM"]), ["?", "GUN"], "the press read in the first word's master (review T235, 1)")
        self.assertEqual(play(["K17", "SCM"], None), ["GUN", "GUN"])
        self.assertEqual(play(["SCM", "K17", None, "SCM", None, "SCM"]), [None, "GUN", "GUN", "GUN", "GUN", "GUN"])
        self.assertEqual(play(["SCM", "K17", None, "NAV"]), [None, "GUN", "GUN", "QTM"], "None between is one switch")
        st = om.master(om.EMPTY, "NAV", GOLEM)
        self.assertEqual((st["operator"], st["master"]), (None, "NAV"))
        for bad in ("SCM ", "nav", 1, "STEALTH"):
            self.assertEqual(om.master(state("SCM", "GUN"), bad, GOLEM)["operator"], "GUN", bad)

    def test_presses_before_the_first_master_are_read_in_it(self):
        # Review T235 finding 1 (its probe1's R-a, R-b and K): the first master word after a reset is taken
        # to hold since the presses: a record's worlds of the other master go, and without a record the
        # fallback's NAV rule makes GUN and MSL not known. Never NAV/MSL or NAV/GUN without a list.
        self.assertEqual(play(["K18", "NAV"], None), ["MSL", "?"], "R-b")
        self.assertEqual(play(["K17", "NAV", "T"], None), ["GUN", "?", "?"], "R-a")
        self.assertEqual(play(["K17", "SCM", "K18", "T"]), ["?", "GUN", "MSL", "GUN"], "K: SCM's worlds settle GUN")
        self.assertEqual(play(["K17", "NAV"]), ["?", "?"], "NAV's two lists still disagree on GUN")
        self.assertEqual(play(["K19", "K18", "SCM"]), ["SCN", "?", "MSL"])
        self.assertEqual(play(["K20", "NAV"], None), ["MINE", "MINE"], "the fallback keeps Mining in NAV")
        self.assertEqual(play(["K18", "SCM"], None), ["MSL", "MSL"])
        st = om.master(om.step(om.EMPTY, MTQ, 20, GOLEM, laser_tracking=True, laser_start="FRACTURE"), "NAV", GOLEM)
        self.assertEqual((st["operator"], st["laser"]), ("MINE", "FRACTURE"), "Mining kept: the laser too")
        st = om.master(om.step(om.EMPTY, MTQ, 18, None), "NAV", None)
        self.assertEqual((st["operator"], st["master"], st["laser"]), ("?", "NAV", None))

    def test_the_fallback_s_toggle_in_nav_is_not_known(self):
        # Review T235's R10: without a list the toggle in NAV is not known, from GUN as from MSL.
        self.assertEqual(event(state("NAV", "GUN"), "T", None)["operator"], "?")
        self.assertEqual(event(state("NAV", "MSL<GUN"), "T", None)["operator"], "?")
        self.assertEqual(event(state("SCM", "GUN"), "T", None)["operator"], "MSL", "in SCM the rule before T218")

    def test_a_seat_whose_record_is_not_known_follows_every_record(self):
        # Fix round T252 (review T235 item 3, the lead's decision under the user's rule that unknown shows
        # "?"): with the seat's record not known the service hands every distinct record of the table, and a
        # word shows only when every record gives it.
        both = (GOLEM, SALVATION)
        self.assertEqual(play(["SCM", "K20", "K19", "K21", "K17", "T"], both), [None, "?", "SCN", "?", "GUN", "?"])
        self.assertEqual(play(["K17", "SCM"], both), ["?", "GUN"])
        self.assertEqual(play(["SCM", "K19", "NAV", "SCM"], both), [None, "SCN", "QTM", "?"])
        self.assertEqual(play(["SCM", "K21", "T"], (GOLEM, {}, "x")), play(["SCM", "K21", "T"], GOLEM),
                         "a malformed record is left out")
        self.assertEqual(play(["SCM", "K21", "T"], [GOLEM]), play(["SCM", "K21", "T"], GOLEM), "a list as a tuple")
        t = om.Tracker()
        t.seat = both
        t.press(MTQ, 21)
        t.seat = GOLEM                                  # each world keeps the record it was made with
        t.press(MTQ, 19)
        t.press(MTQ, 21)
        self.assertEqual(t.model["operator"], "?")

    def test_the_repro_cases_of_t216(self):
        # T216's scripts/repro.py R1 to R6, now giving "?" or the game's word, never a wrong word.
        self.assertEqual(play(["SCM", "K19", "T", "T", "T"]), [None, "SCN", "?", "?", "?"], "R1")
        self.assertEqual(play(["SCM", "K20", "T"]), [None, "MINE", "?"], "R2")
        self.assertEqual(play(["SCM", "K18", "NAV", "SCM"]), [None, "MSL", "QTM", "?"], "R3")
        self.assertEqual(play(["NAV", "K17", "T"]), [None, "?", "?"], "R4")
        self.assertEqual(play(["SCM", "K17", "K21"]), [None, "GUN", "GUN"], "R5: the Golem has no Salvage")
        self.assertEqual(play(["SCM", "K19", "K18", "T"]), [None, "SCN", "MSL", "?"], "R6")

    def test_the_everyday_paths_keep_their_word(self):
        self.assertEqual(play(["SCM", "K17", "T", "T", "T"]), [None, "GUN", "MSL", "GUN", "MSL"])
        self.assertEqual(play(["SCM", "K17", "NAV", "SCM"]), [None, "GUN", "QTM", "GUN"],
                         "GUN, a quantum trip, back: GUN in every reading of the open points")
        self.assertEqual(play(["SCM", "K19", "T", "K17"]), [None, "SCN", "?", "GUN"], "a detent ends the \"?\"")
        self.assertEqual(play(["SCM", "NAV", "K19", "SCM"]), [None, "QTM", "SCN", "?"])

    def test_a_switch_into_nav_reads_qtm_in_every_fleet_seat(self):
        # Task T507 (KEEP_ON_SWITCH settled False, 2026-12-09): a switch into NAV reads NAV's default, QTM,
        # after a seat entry with no press seen and after every SCM mode, in each fleet seat's record as
        # the committed table has it, under either array (LIST) and with LIST open. Never "?".
        ref = refdata.shared()
        fleet = ("ANVL_C8R_Pisces", "ANVL_Liberator", "DRAK_Golem_OX", "DRAK_Golem_Teach", "MISC_Prospector", "ORIG_m80")
        records = {c: ref.operator_modes(c) for c in fleet}
        self.assertEqual({c: r["record"] for c, r in records.items()},
                         {"ANVL_C8R_Pisces": "OperatorModeAvailability_CombatSeat",
                          "ANVL_Liberator": "OperatorModeAvailability_CombatSeat",
                          "DRAK_Golem_OX": "OperatorModeAvailability_SalvageSeat_Missiles",
                          "DRAK_Golem_Teach": "OperatorModeAvailability_DRAK_Golem_MiningSeat",
                          "MISC_Prospector": "OperatorModeAvailability_MiningSeat",
                          "ORIG_m80": "OperatorModeAvailability_CombatSeat"})
        for which in (None,) + om.LISTS:
            with mock.patch.object(om, "LIST", which):
                for cls, seat in records.items():
                    self.assertEqual(play(["SCM", "NAV"], seat), [None, "QTM"], (which, cls, "seat entry"))
                    for k in sorted(om.KNOB):
                        got = play(["SCM", "K%d" % k, "NAV"], seat)
                        self.assertEqual(got[-1], "QTM", (which, cls, k, got))
        # What is left: a seat whose record is not known follows every record of the table, and two of
        # them give NAV another default (CombatSeat_Missiles_Only's second array MSL, GravLev GUN).
        self.assertEqual(play(["SCM", "NAV"], ref.operator_records()), [None, "?"])

    def test_a_seat_without_missile_refuses_the_toggle(self):
        self.assertEqual(play(["SCM", "K17", "T", "K18", "K21", "T"], SALVATION), [None, "GUN", "GUN", "GUN", "SALV", "SALV"])

    def test_with_the_master_not_known_both_lists_are_tried(self):
        self.assertEqual(play(["K17", "T"]), ["?", "?"], "GUN is allowed in SCM, open in NAV")
        self.assertEqual(play(["K19", "K21"]), ["SCN", "SCN"], "SCN in every list, SALV in none")
        self.assertEqual(play(["SCM", "OUT", "K17"]), [None, None, "GUN"],
                         "a press outside keeps the master: the knob is SCM's again")

    def test_each_open_point_once_settled(self):
        cases = [({"LIST": "masterModes"}, ["SCM", "K18", "NAV"], [None, "MSL", "QTM"]),
                 ({"LIST": "masterModes"}, ["NAV", "K17", "T"], [None, None, None]),
                 ({"LIST": "operatorModeByMasterMode"}, ["NAV", "K17", "T"], [None, "GUN", "MSL"]),
                 ({"LIST": "masterModes", "SCM_RETURN": "default"}, ["SCM", "K18", "NAV", "SCM"], [None, "MSL", "QTM", "GUN"]),
                 ({"LIST": "masterModes", "SCM_RETURN": "cached"}, ["SCM", "K18", "NAV", "SCM"], [None, "MSL", "QTM", "MSL"]),
                 ({"KEEP_ON_SWITCH": True}, ["SCM", "K19", "NAV", "SCM"], [None, "SCN", "SCN", "SCN"]),
                 ({"KEEP_ON_SWITCH": False}, ["SCM", "K19", "NAV"], [None, "SCN", "QTM"]),
                 ({"TOGGLE_BACK": "before"}, ["SCM", "K19", "K18", "T"], [None, "SCN", "MSL", "SCN"]),
                 ({"TOGGLE_BACK": "default"}, ["SCM", "K19", "K18", "T"], [None, "SCN", "MSL", "GUN"]),
                 ({"TOGGLE_ENTERS": True}, ["SCM", "K19", "T", "T"], [None, "SCN", "MSL", "?"]),
                 ({"TOGGLE_ENTERS": True, "TOGGLE_BACK": "before"}, ["SCM", "K19", "T", "T"], [None, "SCN", "MSL", "SCN"])]
        for patch, script, want in cases:
            with contextlib.ExitStack() as stack:
                for name, value in patch.items():
                    stack.enter_context(mock.patch.object(om, name, value))
                self.assertEqual(play(script), want, (patch, script))

    def test_no_seat_lists(self):
        # A class the table lacks, or a seat that is not the pilot's (T216 §4.2, "No seat").
        self.assertEqual(play(["K17", "T", "T"], None), ["GUN", "MSL", "GUN"], "no master either: the rule before T218")
        self.assertEqual(play(["SCM", "K17", "T", "T", "K21"], None), [None, "GUN", "MSL", "GUN", "SALV"])
        self.assertEqual(play(["SCM", "K17", "NAV", "K17", "T", "K19", "SCM"], None), [None, "GUN", "?", "?", "?", "SCN", "?"])
        self.assertEqual(play(["NAV", "K18", "K20"], None), [None, None, "MINE"])

    def test_a_malformed_seat_is_no_seat(self):
        for bad in ({}, {"SCM": {"modes": []}}, {"SCM": {"modes": []}, "NAV": {"modes": "x"}, "by_master": {}}, [], "GOLEM"):
            self.assertEqual(play(["SCM", "K21", "T", "T"], bad), [None, "SALV", "?", "?"], bad)

    def test_the_board_part_moves_only_with_the_operator_or_the_laser(self):
        t = om.Tracker()
        t.seat = GOLEM
        self.assertFalse(t.master("SCM"), "a first master word moves nothing the page draws")
        self.assertTrue(t.press(MTQ, 17))
        before = t.model
        self.assertTrue(t.master("NAV"))
        self.assertEqual(t.model, {"operator": "QTM", "laser": None})
        self.assertEqual(before, {"operator": "GUN", "laser": None}, "replaced, never changed in place")
        self.assertEqual(t.state["master"], "NAV")


class Script:
    """A stand-in backend and clock for `RigReader._run` driven in this thread. `frames` is one dict
    per poll ({device: mask, None for a failed read, or NOT_YET}; a device missing from a frame keeps
    its last value); `present(i)` gives the devices `find()` finds at poll i (a key each, any hashable
    value but None). The fake `sleep` moves the clock and the frame on; after the last frame it sets
    the stop event. With `glitch`, the first read of a device that a `find()` gives and the one before
    did not is empty, as T171's probe saw winmm's first read in a process [seen 2026-12-02]. Every
    `find`, `release` and `close` is recorded."""

    def __init__(self, frames, present=lambda i: {MTQ: 0, AB6: 3}, glitch=False, offer_all=False, fg=None):
        self.frames = frames
        self.looked_at = []                     # stage H2: the poll of each foreground look
        if fg is not None:                      # a backend with the look: `fg(i)` gives poll i's id
            self.foreground = lambda: (self.looked_at.append(self.i), fg(self.i))[1]
        self.present = present
        self.offer_all = offer_all              # find() also names keys for names not asked for
        self.read_keys = []
        self.i = 0
        self.t = 1000.0
        self.finds = []
        self.asked = []
        self.reads = []
        self.released = []
        self.closed = 0
        self.names = {}
        self.masks = {MTQ: 0, AB6: 0}
        self.stop = threading.Event()
        self.glitch = glitch
        self.found_before = set()
        self.fresh = set()
        self.empty_reads = []

    def clock(self):
        return self.t

    def sleep(self, d):
        self.t += d
        self.i += 1
        if self.i >= len(self.frames):
            self.stop.set()

    def find(self, names):
        self.finds.append(self.i)
        self.asked.append(tuple(names))
        got = self.present(self.i)
        now = {n for n in names if got.get(n) is not None}
        if self.glitch:
            self.fresh |= now - self.found_before
        self.found_before = (self.found_before | now)
        out = {}
        for n in ((MTQ, AB6) if self.offer_all else names):
            out[n] = got.get(n)
            if out[n] is not None:
                self.names[out[n]] = n
        return out

    def buttons(self, key):
        self.read_keys.append(key)
        name = self.names[key]
        frame = self.frames[min(self.i, len(self.frames) - 1)]
        if name in frame:
            self.masks[name] = frame[name]
        self.reads.append((self.i, name))
        value = self.masks[name]
        if name in self.fresh and isinstance(value, int):
            self.fresh.discard(name)
            self.empty_reads.append((self.i, name))
            return 0
        return value

    def release(self, key):
        self.released.append((self.i, key))
        self.found_before.discard(self.names.get(key))

    def close(self):
        self.closed += 1

    def run(self, reader=None, **kw):
        r = reader or ri.RigReader(backend_factory=lambda: self, clock=self.clock, sleep=self.sleep, **kw)
        r._run(r._gen, self.stop)
        return r


def polls(seconds):
    """Polls in `seconds` at the reader's rate."""
    return int(round(seconds * ri.POLL_HZ))


SETTLE = int(ri.SETTLE_SECONDS * ri.POLL_HZ) + 2      # polls in the settle window, and two more


def frames(*parts):
    """Frames from (count, {device: mask}) parts."""
    out = []
    for n, f in parts:
        out.extend([f] * n)
    return out


class TheEdges(unittest.TestCase):
    def test_rising_edges_of_the_watched_buttons_only(self):
        sc = Script(frames(
            (SETTLE, {MTQ: REST, AB6: 0}),
            (5, {MTQ: m(22, 26, 28, 30)}),                       # the knob between detents: no edge
            (5, {MTQ: m(18, 22, 26, 28, 30)}),                   # detent 2: one edge
            (5, {MTQ: m(18, 23, 25, 27, 29)}),                   # the rocker and the toggles: not watched
            (5, {MTQ: m(19, 23, 25, 27, 29)}),                   # detent 3
            (5, {AB6: m(4)}), (5, {AB6: 0}),                     # the missile toggle, pressed and let go
            (5, {AB6: m(24, 5, 1)}), (5, {AB6: m(5)}),           # the rocker center (5 and 1 not watched)
            (5, {MTQ: m(17, 18, 19, 20, 21)}),                   # every detent at once (the new ones, in order)
            (3, {MTQ: 0, AB6: 0})))                              # everything let go: no edge
        r = sc.run()
        self.assertEqual(pairs(r.take()), [(MTQ, 18), (MTQ, 19), (AB6, 4), (AB6, 24), (MTQ, 17), (MTQ, 18), (MTQ, 20),
                                    (MTQ, 21)])
        self.assertEqual(r.take(), [], "taken once")

    def test_a_held_button_is_one_press(self):
        sc = Script(frames((SETTLE, {MTQ: REST}), (polls(1), {MTQ: REST | m(18)}), (3, {MTQ: REST}),
                           (3, {MTQ: REST | m(18)})))
        self.assertEqual(pairs(sc.run().take()), [(MTQ, 18), (MTQ, 18)])

    def test_the_watched_lists(self):
        self.assertEqual(ri.WATCHED, {MTQ: (17, 18, 19, 20, 21), AB6: (4, 24)})
        self.assertEqual(dict(ri.DEVICES), {MTQ: (0x346E, 0x1101), AB6: (0x346E, 0x1002)})
        self.assertEqual(ri.POLL_HZ, 20.0, "HID.md D2")
        self.assertEqual(ri.LOOKUP_SECONDS, 10.0)
        self.assertEqual(ri.SETTLE_SECONDS, 0.5)
        self.assertEqual(ri.RELEASE_WAIT_SECONDS, 0.5)
        self.assertLess(ri.RELEASE_WAIT_SECONDS, service.RIG_JOIN_SECONDS, "the service's join is not outrun")
        self.assertEqual(ri.MAX_LEAKED, 4)


class TheBaseline(unittest.TestCase):
    def every_10_s(self, finds, n):
        """Looked up `n` times, about 10 s apart (float steps make it a poll more or less)."""
        self.assertEqual(len(finds), n, finds)
        self.assertEqual(finds[0], 0)
        ten = polls(10)
        self.assertTrue(all(ten - 1 <= b - a <= ten + 3 for a, b in zip(finds, finds[1:])), finds)

    def test_a_knob_resting_on_a_detent_is_never_a_press(self):
        for detent in (17, 18, 19, 20, 21):
            sc = Script(frames((SETTLE + 30, {MTQ: m(detent, 22, 26), AB6: m(4)})))
            self.assertEqual(sc.run().take(), [], detent)

    def test_the_first_read_may_be_empty(self):
        """T171's probe [seen 2026-12-02]: the first joyGetPosEx in a process gave success and no
        button, the held ones about 21 ms later. A baseline of one read made the resting knob a press;
        the settle window does not."""
        sc = Script(frames((1, {MTQ: 0, AB6: 0}), (2, {MTQ: REST}), (SETTLE + 20, {MTQ: REST})))
        r = sc.run()
        self.assertEqual(r.take(), [])

    def test_a_press_after_the_settle_window_counts(self):
        sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(20, 22, 26, 28, 30)})))
        self.assertEqual(pairs(sc.run().take()), [(MTQ, 20)])

    def test_a_new_baseline_at_every_reacquire(self):
        """Review T166, finding 4: a device lost and found again gives its held buttons as a new
        baseline, not presses. The AB6's read fails; the lookups 10 s and 20 s after the first find
        it gone, then present again with 4 held (a USB drop and reconnect): no press; then a real one."""
        gone = SETTLE + 10

        def present(i):
            return {MTQ: 0, AB6: None if gone <= i < gone + polls(11.7) else 3}

        sc = Script(frames(
            (SETTLE, {MTQ: REST, AB6: 0}),
            (10, {}),
            (1, {AB6: None}),                                      # the read fails: lost
            (polls(21.7), {AB6: m(4)}),                             # found again at the lookup at 20 s, 4 held
            (3, {AB6: 0}), (3, {AB6: m(4)})), present=present)       # then a real press
        r = sc.run()
        self.assertEqual(pairs(r.take()), [(AB6, 4)])
        self.every_10_s(sc.finds, 3)
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})
        self.assertEqual(sc.released, [(gone, 3)], "released once, at the drop")
        self.assertEqual(sc.asked, [(MTQ, AB6), (AB6,), (AB6,)], "only the missing device is looked up")

    def test_a_failed_read_of_the_mtq_then_the_knob_moved(self):
        gone = SETTLE + 5

        def present(i):
            return {MTQ: None if gone <= i < gone + polls(10.8) else 0, AB6: 3}

        sc = Script(frames((SETTLE, {MTQ: REST}), (5, {}), (1, {MTQ: None}), (polls(21.7), {MTQ: m(21, 22, 26, 28, 30)})),
                    present=present)
        r = sc.run()
        self.assertEqual(r.take(), [], "detent 5 found held after the reacquire is a baseline")
        self.every_10_s(sc.finds, 3)
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})

    def test_a_reacquire_whose_first_read_is_empty(self):
        """Review T175 finding 3: the settle window after a reacquire, not only after the first
        acquire. The MTQ is lost, found again with the knob on detent 5, and its first read after the
        reacquire is empty (the probe's glitch): the empty read is not the baseline, so the resting
        knob is no press."""
        gone = SETTLE + 5

        def present(i):
            return {MTQ: None if gone <= i < gone + polls(10.8) else 0, AB6: 3}

        sc = Script(frames((SETTLE, {MTQ: REST}), (5, {}), (1, {MTQ: None}), (polls(21.7), {MTQ: m(21, 22, 26, 28, 30)})),
                    present=present, glitch=True)
        r = sc.run()
        self.assertEqual(r.take(), [], "detent 5 after an empty first read is still a baseline")
        self.every_10_s(sc.finds, 3)
        self.assertEqual([n for _, n in sc.empty_reads], [MTQ, AB6, MTQ],
                         "an empty first read at the start (both) and after the reacquire (the MTQ)")
        self.assertGreater(sc.empty_reads[-1][0], gone + polls(10.8), "the last one after the reacquire")
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})

    def test_lookups_while_one_is_missing_and_none_when_both_are_found(self):
        sc = Script(frames((polls(50), {MTQ: REST})), present=lambda i: {MTQ: 0})          # 50 s, no AB6
        sc.run()
        self.assertEqual(len(sc.finds), 5, sc.finds)                                    # at 0, 10, 20, 30, 40 s
        self.assertEqual(sc.asked[1:], [(AB6,)] * 4, "the held MTQ is never asked for again")
        sc = Script(frames((polls(50), {MTQ: REST})))
        sc.run()
        self.assertEqual(sc.finds, [0], "both found: never looked up again")

    def test_a_device_is_found_by_its_ids_whatever_its_place(self):
        sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(19)})), present=lambda i: {MTQ: 0, AB6: None})
        r = sc.run()
        self.assertEqual(pairs(r.take()), [(MTQ, 19)])
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: False})


class TheNewInterface(unittest.TestCase):
    """HID.md §3.1 and §3.2 (test 15's new ones): keys of any kind, NOT_YET, the settle window from the
    first state, `release` once per drop, `close` once per run."""

    def test_keys_that_are_strings(self):
        keys = {MTQ: "\\\\?\\hid#vid_346e&pid_1101#one", AB6: "\\\\?\\hid#vid_346e&pid_1002#two"}
        sc = Script(frames((SETTLE, {MTQ: REST, AB6: 0}), (3, {MTQ: m(18), AB6: m(24)})), present=lambda i: dict(keys))
        r = sc.run()
        self.assertEqual(pairs(r.take()), [(MTQ, 18), (AB6, 24)])
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})
        self.assertNotIn("hid#", json.dumps(r.status()), "no key in status")

    def test_a_key_only_for_a_name_asked_for(self):
        """The AB6 is held; at the MTQ's lookup the backend also names a key for the AB6: not taken."""
        n = [0]

        def present(i):
            n[0] += 1
            return {MTQ: None if n[0] == 1 else 0, AB6: 3 if n[0] == 1 else 99}

        sc = Script(frames((polls(12), {MTQ: REST, AB6: 0})), present=present, offer_all=True)
        sc.run()
        self.assertEqual(sc.asked, [(MTQ, AB6), (MTQ,)])
        self.assertIn(3, sc.read_keys)
        self.assertNotIn(99, sc.read_keys, "99 was offered only for a name not asked for")

    def test_not_yet_for_n_polls_is_neither_a_failure_nor_a_baseline(self):
        sc = Script(frames((40, {MTQ: ri.NOT_YET, AB6: ri.NOT_YET}), (1, {MTQ: m(19, 22), AB6: m(4)}),
                           (SETTLE + 5, {}), (3, {MTQ: m(20, 22)})))
        r = sc.run()
        self.assertEqual(pairs(r.take()), [(MTQ, 20)], "the first state (19, 4 held) is the baseline, 40 polls late")
        self.assertEqual(sc.released, [], "NOT_YET is not a failure")
        self.assertEqual(sc.finds, [0])
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})

    def test_the_settle_window_starts_at_the_first_state(self):
        """A device that reports only on change: no state for 2 s after its acquire, then its first,
        with the knob resting on detent 3; a change 0.2 s later is still in the window (a baseline),
        and one after the window is a press."""
        late = polls(2)
        sc = Script(frames((late, {MTQ: ri.NOT_YET}), (polls(0.2), {MTQ: m(19)}), (polls(0.2), {MTQ: m(20)}),
                           (SETTLE, {}), (3, {MTQ: m(21)})), present=lambda i: {MTQ: 0})
        r = sc.run()
        self.assertEqual(pairs(r.take()), [(MTQ, 21)])

    def test_release_once_per_drop_and_close_once_per_run(self):
        drops = [SETTLE + 3, SETTLE + 3 + polls(10) + SETTLE + 5]

        def frame(i):
            return {MTQ: None} if i in drops else {MTQ: REST}

        sc = Script([frame(i) for i in range(polls(25))], present=lambda i: {MTQ: "k%d" % (i // 100)})
        r = sc.run()
        self.assertEqual([k for _, k in sc.released], ["k%d" % (drops[0] // 100), "k%d" % (drops[1] // 100)])
        self.assertEqual([i for i, _ in sc.released], drops)
        self.assertEqual(sc.closed, 1)
        self.assertEqual(r.take(), [])
        for bad in (True and "text", 1.5, [1], None):
            sc2 = Script(frames((SETTLE, {MTQ: REST}), (2, {MTQ: bad}), (3, {})), present=lambda i: {MTQ: 0})
            sc2.run()
            self.assertEqual(len(sc2.released), 1, repr(bad))

    def test_close_once_after_a_stop_and_after_an_exception_in_the_loop(self):
        sc = Script(frames((5, {MTQ: REST})))
        sc.run()
        self.assertEqual(sc.closed, 1, "after the stop")

        sc = Script(frames((50, {MTQ: REST})))
        calls = [0]

        def clock():
            calls[0] += 1
            if calls[0] > 20:
                raise RuntimeError("the clock fails")
            return sc.t

        r = ri.RigReader(backend_factory=lambda: sc, clock=clock, sleep=sc.sleep)
        with self.assertRaises(RuntimeError):
            r._run(r._gen, sc.stop)
        self.assertEqual(sc.closed, 1, "after the exception")

    def test_a_factory_that_raises_closes_nothing_and_a_close_that_raises_is_counted(self):
        r = ri.RigReader(backend_factory=lambda: (_ for _ in ()).throw(OSError("no backend")))
        r._run(r._gen, threading.Event())
        self.assertEqual(r.errors, 1)
        sc = Script(frames((3, {MTQ: REST})))
        sc.close = lambda: (_ for _ in ()).throw(OSError("close failed"))
        r = sc.run()
        self.assertEqual(r.errors, 1)

    def test_the_poll_intervals_are_kept_for_a_measurement(self):
        sc = Script(frames((polls(3), {MTQ: REST})))
        r = sc.run()
        st = r.interval_stats()
        self.assertEqual(st["count"], polls(3) - 1)
        self.assertIn(st["p95_ms"], (49, 50))
        self.assertAlmostEqual(st["max_ms"], 50.0, delta=1.0)
        self.assertNotIn("p95", json.dumps(r.status()))
        self.assertIsNone(ri.interval_percentile([0] * 5, 0.95))


# ---------------------------------------------------------------------------- stage H2: the foreground look

class TheForegroundLook(unittest.TestCase):
    """Stage H2 (design/modes/HID.md §6): each edge carries the foreground window's process id, read
    once at a poll that found an edge, never at a poll without one (the two user32 calls)."""

    def test_each_edge_carries_its_poll_s_look(self):
        turn = SETTLE + 3
        sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(18, 22)}), (3, {MTQ: m(19, 22)}), (2, {})),
                    fg=lambda i: GAME if i < turn else OTHER)
        r = sc.run()
        self.assertEqual(r.take(), [(MTQ, 18, GAME), (MTQ, 19, OTHER)])
        self.assertEqual(sc.looked_at, [SETTLE, turn], "one look at each poll that found an edge")
        self.assertEqual(r.looks, 2)

    def test_the_edges_of_one_poll_share_one_look(self):
        """A quick knob turn handed on in order (a tuple) and the missile toggle in the same poll."""
        sc = Script(frames((SETTLE, {MTQ: m(19), AB6: 0}), (1, {MTQ: (m(18), m(17)), AB6: m(4)}),
                           (3, {MTQ: m(17), AB6: 0})), fg=lambda i: GAME)
        r = sc.run()
        self.assertEqual(r.take(), [(MTQ, 18, GAME), (MTQ, 17, GAME), (AB6, 4, GAME)])
        self.assertEqual(sc.looked_at, [SETTLE])

    def test_no_look_at_a_poll_without_an_edge(self):
        """The knob moving inside the settle window (the baseline), watched buttons let go, buttons
        not watched pressed, a state not yet read, a failed read and its reacquire: no call at all."""
        sc = Script(frames((3, {MTQ: ri.NOT_YET, AB6: ri.NOT_YET}), (3, {MTQ: m(19), AB6: m(4)}),
                           (SETTLE, {MTQ: m(20), AB6: m(4, 24)}),          # in the window: a baseline
                           (5, {MTQ: m(20, 22, 23, 1, 2), AB6: m(4, 24, 5)}),   # not watched
                           (5, {MTQ: 0, AB6: 0}),                         # let go: falling edges only
                           (1, {MTQ: None}), (polls(12), {MTQ: m(21)})),  # lost; at the reacquire 21 held
                    fg=lambda i: GAME)
        r = sc.run()
        self.assertEqual(r.take(), [])
        self.assertEqual((sc.looked_at, r.looks), ([], 0))
        self.assertGreater(r.polls, 100)

    def test_a_backend_without_the_look_gives_none(self):
        sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(20)})))
        self.assertFalse(hasattr(sc, "foreground"))
        r = sc.run()
        self.assertEqual(r.take(), [(MTQ, 20, None)])
        self.assertEqual((r.looks, r.errors), (0, 0))

    def test_a_look_that_raises_or_gives_no_id_gives_none(self):
        def boom(i):
            raise OSError("user32 refused")

        sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(20)})), fg=boom)
        r = sc.run()
        self.assertEqual(r.take(), [(MTQ, 20, None)], "the press is kept, outside the game")
        self.assertEqual((r.looks, r.errors), (1, 1))
        for bad in (0, -5, True, "4242", 4242.0, None, [GAME]):
            sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(20)})), fg=lambda i, bad=bad: bad)
            self.assertEqual(sc.run().take(), [(MTQ, 20, None)], repr(bad))

    def test_the_look_reaches_take_through_a_real_thread(self):
        be = Live()
        r = ri.RigReader(backend_factory=lambda: be, settle_seconds=0.05)
        r.start()
        try:
            self.assertTrue(until(lambda: r.status()["found"][MTQ]))
            time.sleep(0.2)
            self.assertEqual(be.looks, 0, "no look while nothing is pressed")
            be.fg = OTHER
            be.masks[MTQ] = m(21, 22)
            self.assertTrue(until(r.pending))
            self.assertEqual(r.take(), [(MTQ, 21, OTHER)])
            self.assertEqual(be.looks, 1)
        finally:
            r.stop()
            r.join(2.0)


# ---------------------------------------------------------------------------- the thread

class Live:
    """A thread-safe stand-in backend for a real reader thread: `masks` set by the test; `flash()`
    adds buttons to the next read only, as the HID backend's batch adds a press shorter than a poll."""

    fenced = False

    def __init__(self, ids=None):
        self.ids = ids if ids is not None else {MTQ: 0, AB6: 3}
        self.masks = {MTQ: REST, AB6: 0}
        self.flashes = {MTQ: 0, AB6: 0}
        self.lock = threading.Lock()
        self.reads = 0
        self.made = 0
        self.released = []
        self.closed = 0
        self.fg = GAME                  # stage H2: the foreground window's process id the look gives
        self.looks = 0

    def find(self, names):
        return {n: self.ids.get(n) for n in names}

    def foreground(self):
        self.looks += 1
        return self.fg

    def buttons(self, key):
        self.reads += 1
        name = MTQ if key == self.ids.get(MTQ) else AB6
        with self.lock:
            extra, self.flashes[name] = self.flashes[name], 0
        state = self.masks[name]
        return (state | extra, state) if extra else state

    def flash(self, name, mask):
        with self.lock:
            self.flashes[name] |= mask

    def release(self, key):
        self.released.append(key)

    def close(self):
        self.closed += 1


def until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def rig_threads():
    return [t for t in threading.enumerate() if t.name == "scdash-riginput" and t.is_alive()]


class TheThread(unittest.TestCase):
    def setUp(self):
        self.readers = []

    def tearDown(self):
        for r in self.readers:
            r.stop()
            r.join(2.0)

    def reader(self, backend, **kw):
        kw.setdefault("settle_seconds", 0.05)
        r = ri.RigReader(backend_factory=lambda: backend, **kw)
        self.readers.append(r)
        return r

    def test_start_reads_and_stop_ends_within_a_poll(self):
        be = Live()
        woke = threading.Event()
        r = self.reader(be, on_press=woke.set)
        self.assertEqual(r.status(), {"running": False, "looked": False, "found": {MTQ: False, AB6: False},
                                      "fenced": None})
        self.assertTrue(r.start())
        self.assertFalse(r.start(), "one thread at a time")
        self.assertTrue(until(lambda: r.status()["found"] == {MTQ: True, AB6: True}))
        self.assertEqual(r.status()["looked"], True)
        self.assertEqual(r.status()["fenced"], False)
        time.sleep(0.25)
        self.assertFalse(r.pending(), "the resting knob is no press")
        be.masks[MTQ] = m(20, 22, 26, 28, 30)
        self.assertTrue(until(woke.is_set, 2.0), "on_press called")
        self.assertEqual(pairs(r.take()), [(MTQ, 20)])
        t0 = time.monotonic()
        r.stop()
        self.assertLess(time.monotonic() - t0, 0.05, "stop never blocks")
        self.assertTrue(r.join(1.0), "ended within a second")
        self.assertEqual(rig_threads(), [])
        self.assertEqual(be.closed, 1, "the backend closed once, at the thread's end")
        self.assertEqual(r.status(), {"running": False, "looked": False, "found": {MTQ: False, AB6: False},
                                      "fenced": False})

    def test_about_poll_hz_reads_a_second(self):
        be = Live()
        r = self.reader(be)
        r.start()
        time.sleep(0.3)
        n0, t0 = be.reads, time.monotonic()
        time.sleep(1.5)
        rate = (be.reads - n0) / (time.monotonic() - t0) / 2       # two devices a poll
        r.stop()
        self.assertTrue(0.75 * ri.POLL_HZ <= rate <= 1.1 * ri.POLL_HZ, rate)

    def test_a_press_longer_than_a_poll_is_seen_through_the_newest_state(self):
        be = Live()
        r = self.reader(be)
        r.start()
        time.sleep(0.3)
        for _ in range(4):
            be.masks[AB6] = m(4)
            time.sleep(2.5 / ri.POLL_HZ)
            be.masks[AB6] = 0
            time.sleep(3.0 / ri.POLL_HZ)
        self.assertEqual(pairs(r.take()), [(AB6, 4)] * 4)
        be.masks[AB6] = m(4)
        self.assertTrue(until(r.pending))
        r.stop()
        self.assertEqual(r.take(), [], "a stop drops the edges not yet taken")

    def test_a_press_shorter_than_a_poll_is_seen_through_the_backend_s_seen_bits(self):
        be = Live()
        r = self.reader(be)
        r.start()
        time.sleep(0.3)
        for _ in range(4):
            be.flash(AB6, m(4))                     # down and up again between two polls
            time.sleep(3.0 / ri.POLL_HZ)
        self.assertEqual(pairs(r.take()), [(AB6, 4)] * 4, "one rising edge each")

    def test_an_old_thread_queues_nothing_after_a_restart(self):
        be = Live()
        r = self.reader(be)
        r.start()
        until(lambda: r.status()["found"][MTQ])
        old_gen = r._gen
        r.stop()
        r.start()
        r._queue(old_gen, [(MTQ, 17)])
        self.assertEqual(r.take(), [])

    def test_the_queue_is_bounded(self):
        r = ri.RigReader(backend_factory=Live)
        r._queue(r._gen, [(AB6, 4)] * (ri.MAX_PRESSES + 10))
        self.assertEqual(len(r.take()), ri.MAX_PRESSES)

    def test_a_backend_that_raises_is_nothing_found(self):
        class Broken:
            fenced = False
            closed = 0

            def find(self, names):
                raise OSError("the lookup failed")

            def buttons(self, key):
                raise AssertionError("never read")

            def release(self, key):
                raise AssertionError("nothing to release")

            def close(self):
                Broken.closed += 1

        r = self.reader(Broken())
        r.start()
        self.assertTrue(until(lambda: r.status()["looked"] or r.errors > 0))
        self.assertTrue(until(lambda: r.status()["looked"]))
        self.assertEqual(r.status()["found"], {MTQ: False, AB6: False})
        self.assertTrue(r.running(), "the thread goes on, looking again every 10 s")
        self.assertGreaterEqual(r.errors, 1)
        r.stop()
        self.assertTrue(r.join(1.0))
        self.assertEqual(Broken.closed, 1)


# ---------------------------------------------------------------------------- the HID backend, over fakes of its DLLs

UNSET = object()
PTR = ctypes.sizeof(ctypes.c_void_p)
P = ctypes.POINTER
SUCCESS = 0x00110000
GENERIC_READ = 0x80000000
INVALID = ctypes.c_void_p(-1).value
_USAGES = [ctypes.c_int, wt.USHORT, wt.USHORT, P(wt.USHORT), P(wt.ULONG), ctypes.c_void_p, ctypes.c_char_p, wt.ULONG]
# The T174 probe's signatures (`.claude/scbot/notes/T174/hidlib.py` and `probe_e.py`, which read the
# real devices [seen 2026-12-02]), written out again here so that the backend's own table is checked
# against them, not against itself.
SIGNATURES = {
    "cfgmgr32": {
        "CM_Get_Device_Interface_List_SizeW": (wt.DWORD, [P(wt.ULONG), P(ri._GUID), wt.LPCWSTR, wt.ULONG]),
        "CM_Get_Device_Interface_ListW": (wt.DWORD, [P(ri._GUID), wt.LPCWSTR, ctypes.c_void_p, wt.ULONG, wt.ULONG]),
    },
    "hid": {
        "HidD_GetHidGuid": (None, [P(ri._GUID)]),
        "HidD_GetAttributes": (wt.BOOLEAN, [wt.HANDLE, P(ri._HIDD_ATTRIBUTES)]),
        "HidD_GetPreparsedData": (wt.BOOLEAN, [wt.HANDLE, P(ctypes.c_void_p)]),
        "HidD_FreePreparsedData": (wt.BOOLEAN, [ctypes.c_void_p]),
        "HidD_GetNumInputBuffers": (wt.BOOLEAN, [wt.HANDLE, P(wt.ULONG)]),
        "HidP_GetCaps": (ctypes.c_long, [ctypes.c_void_p, P(ri._HIDP_CAPS)]),
        "HidP_GetButtonCaps": (ctypes.c_long, [ctypes.c_int, P(ri._HIDP_BUTTON_CAPS), P(wt.USHORT), ctypes.c_void_p]),
        "HidP_GetUsages": (ctypes.c_long, _USAGES),
        "HidP_SetUsages": (ctypes.c_long, _USAGES),
        "HidP_MaxUsageListLength": (wt.ULONG, [ctypes.c_int, wt.USHORT, ctypes.c_void_p]),
    },
    "kernel32": {
        "CreateFileW": (wt.HANDLE, [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]),
        "CloseHandle": (wt.BOOL, [wt.HANDLE]),
        "CreateEventW": (wt.HANDLE, [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]),
        "ReadFile": (wt.BOOL, [wt.HANDLE, ctypes.c_void_p, wt.DWORD, P(wt.DWORD), P(ri._OVERLAPPED)]),
        "GetOverlappedResult": (wt.BOOL, [wt.HANDLE, P(ri._OVERLAPPED), P(wt.DWORD), wt.BOOL]),
        "CancelIoEx": (wt.BOOL, [wt.HANDLE, P(ri._OVERLAPPED)]),
        "WaitForSingleObject": (wt.DWORD, [wt.HANDLE, wt.DWORD]),
    },
    # Stage H2 (HID.md §6, rule 3): an HWND pointer-wide, the id through a DWORD by reference
    # [ref: Microsoft Learn, GetForegroundWindow and GetWindowThreadProcessId, read 2026-12-02].
    "user32": {
        "GetForegroundWindow": (ctypes.c_void_p, []),
        "GetWindowThreadProcessId": (wt.DWORD, [ctypes.c_void_p, P(wt.DWORD)]),
    },
}

GUID_TAIL = "#{4d1e55b2-f16f-11cf-88cb-001111000030}"
MTQ_PATH = "\\\\?\\hid#vid_346e&pid_1101&mi_02#7&aa11bb2&0&0000" + GUID_TAIL
AB6_PATH = "\\\\?\\hid#vid_346e&pid_1002&mi_02#7&cc33dd4&0&0000" + GUID_TAIL
# The Razer keyboard's 15 interfaces, a Bluetooth-shaped path, one with no ids: never to be opened.
RAZER = ["\\\\?\\hid#vid_1532&pid_02a6&mi_%02d&col%02d#8&ee55ff%d&0&%04d" % (i % 4, i, i, i) + GUID_TAIL
         for i in range(15)]
OTHERS = RAZER + ["\\\\?\\hid#{00001124-0000-1000-8000-00805f9b34fb}_vid&0002045e_pid&0b13#9&aa&0&0000" + GUID_TAIL,
                  "\\\\?\\hid#odd_device#1&2&3" + GUID_TAIL]


class Dev:
    """A fake HID device behind one interface path. A button's place is a byte and a bit (`places`):
    by default button b at byte `first + (b - 1) // 8`, bit `(b - 1) % 8` (the MTQ's 17 at byte 19,
    bit 0, as the scan check read it [seen 2026-12-02])."""

    def __init__(self, path, ids, page=1, usage=4, length=33, bcaps=((9, 1, 1, 128),), first=17, buffers=32):
        self.path, self.ids, self.page, self.usage, self.length = path, ids, page, usage, length
        self.bcaps = list(bcaps)
        self.buffers = buffers
        self.places = {b: (first + (b - 1) // 8, 1 << ((b - 1) % 8)) for b in range(1, 129)
                       if first + (b - 1) // 8 < length}
        self.queue = []
        self.mode = "now"                # ReadFile: "now" (the queue at once, pending when empty), "fail"
        self.cancel = "now"              # a cancelled read completes "now", "late" (after `late` s) or "never"
        self.late = 0.0
        self.getusages = SUCCESS
        self.setusages = None            # None: the place; "two", "twobits", "none" or "error"
        self.ring = False                # a pending read takes the first report alone, the queue the newest `buffers"
        self.refuse = None               # CreateFileW's error for this path
        self.raise_open = False
        self.parses = 0
        self.reads = 0

    def report(self, *buttons, rid=1, axis=0):
        r = bytearray(self.length)
        r[0] = rid
        r[1] = axis & 0xFF
        for b in buttons:
            off, bit = self.places[b]
            r[off] |= bit
        return bytes(r)


def mtq_dev(path=MTQ_PATH, **kw):
    return Dev(path, (0x346E, 0x1101), **kw)


def ab6_dev(path=AB6_PATH, **kw):
    kw.setdefault("length", 34)
    kw.setdefault("bcaps", ((9, 1, 1, 128), (0x0F, 18, 0x66, 0x6E)))   # the force-feedback (PID) report too
    return Dev(path, (0x346E, 0x1002), **kw)


class Fn:
    """A fake DLL function: it refuses every call unless the backend set its `argtypes` and `restype`
    to the probe's, handles and pointers pointer-wide (review T182 finding 3)."""

    def __init__(self, world, dll, name, impl):
        self.world, self.dll, self.name, self.impl = world, dll, name, impl
        self.argtypes = UNSET
        self.restype = UNSET

    def __call__(self, *args):
        restype, argtypes = SIGNATURES[self.dll][self.name]
        ok = (self.restype is not UNSET and self.argtypes is not UNSET and self.restype == restype
              and list(self.argtypes) == list(argtypes)
              and all(ctypes.sizeof(t) == PTR for t in self.argtypes
                      if t is ctypes.c_void_p or (isinstance(t, type) and issubclass(t, ctypes._Pointer))))
        if not ok:
            self.world.fault("%s called without the probe's signature" % self.name)
            raise AssertionError("%s called without the probe's signature" % self.name)
        if len(args) != len(argtypes):
            self.world.fault("%s called with %d arguments" % (self.name, len(args)))
        self.world.calls.append(self.name)
        return self.impl(*args)


class FakeDll:
    """Only the functions given; anything else asked for is a fault and raises."""

    def __init__(self, world, name, impls):
        self._world, self._name = world, name
        for fname, impl in impls.items():
            object.__setattr__(self, fname, Fn(world, name, fname, impl))

    def __getattr__(self, attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        self._world.fault("%s.%s is not an allowed function" % (self._name, attr))
        raise AttributeError("the fake %s has no %s" % (self._name, attr))


class World:
    """Fakes of cfgmgr32.dll, hid.dll and kernel32.dll over a few `Dev`s and other interface paths,
    as `loader` hands them to `HidBackend`. Every open, close, read, cancel and wait is recorded;
    `faults` collects anything the backend must never do (asserted empty by every test)."""

    def __init__(self, devices=(), others=OTHERS, order=None):
        self.devices = {d.path: d for d in devices}
        self.paths = list(order) if order is not None else list(others) + [d.path for d in devices]
        self.grow = None                 # a path added after the size call, once (the list grew)
        self.small = 0
        self.calls, self.faults, self.loads, self.creates, self.waits = [], [], [], [], []
        self.handles = {}
        self.next = 0x100
        self.pp = {}
        self.pp_made = self.pp_freed = 0
        k = {"CreateFileW": self.CreateFileW, "CloseHandle": self.CloseHandle, "CreateEventW": self.CreateEventW,
             "ReadFile": self.ReadFile, "GetOverlappedResult": self.GetOverlappedResult,
             "CancelIoEx": self.CancelIoEx, "WaitForSingleObject": self.WaitForSingleObject}
        h = {"HidD_GetHidGuid": self.HidD_GetHidGuid, "HidD_GetAttributes": self.HidD_GetAttributes,
             "HidD_GetPreparsedData": self.HidD_GetPreparsedData, "HidD_FreePreparsedData": self.HidD_FreePreparsedData,
             "HidD_GetNumInputBuffers": self.HidD_GetNumInputBuffers, "HidP_GetCaps": self.HidP_GetCaps,
             "HidP_GetButtonCaps": self.HidP_GetButtonCaps, "HidP_GetUsages": self.HidP_GetUsages,
             "HidP_SetUsages": self.HidP_SetUsages, "HidP_MaxUsageListLength": self.HidP_MaxUsageListLength}
        c = {"CM_Get_Device_Interface_List_SizeW": self.CM_Size, "CM_Get_Device_Interface_ListW": self.CM_List}
        self.dlls = {"kernel32": FakeDll(self, "kernel32", k), "hid": FakeDll(self, "hid", h),
                     "cfgmgr32": FakeDll(self, "cfgmgr32", c)}
        # Stage H2: the foreground window (a handle value above 32 bits on 64-bit Python, so a
        # 32-bit HWND would lose it), its process id, and the thread id GetWindowThreadProcessId gives
        self.fg_hwnd = 0x1_0000_5150 if PTR == 8 else 0x5150
        self.fg_pid = GAME
        self.fg_thread = 77
        self.fg_fail_writes = None       # a failed call that still writes this id (not to be trusted)
        u = {"GetForegroundWindow": self.GetForegroundWindow,
             "GetWindowThreadProcessId": self.GetWindowThreadProcessId}
        self.dlls["user32"] = FakeDll(self, "user32", u)

    # -- the seam ---------------------------------------------------------------
    def loader(self, name, **kw):
        self.loads.append((name, kw))
        if name not in self.dlls:
            self.fault("a load of " + name)
            raise OSError("no such fake DLL")
        return self.dlls[name]

    def backend(self, **kw):
        return ri.HidBackend(loader=self.loader, **kw)

    def fault(self, words):
        self.faults.append(words)

    # -- what the tests read ---------------------------------------------------
    def opened(self, path, access=None):
        return [c for c in self.creates if c[0] == path and (access is None or c[1] == access)]

    def open_handles(self):
        return [h for h, r in self.handles.items() if r["open"]]

    def read_handle(self, dev):
        for h, r in self.handles.items():
            if r["kind"] == "file" and r["dev"] is dev and r["open"] and r["access"] == GENERIC_READ:
                return h
        return None

    def feed(self, dev, *reports):
        """Reports arriving from the device: queued, and a pending read completes with them."""
        h = self.read_handle(dev)
        rec = self.handles.get(h)
        waiting = (rec is not None and rec["read"] is not None and rec["read"]["state"] == "pending"
                   and not rec["read"].get("cancelled"))
        if dev.ring and waiting and reports:
            dev.queue.append(reports[0])                # the first report completes the read alone ...
            self._fill(rec)
            dev.queue.extend(reports[1:])
            del dev.queue[:max(0, len(dev.queue) - dev.buffers)]   # ... and the queue keeps the newest
            return
        dev.queue.extend(reports)
        if dev.ring:
            del dev.queue[:max(0, len(dev.queue) - dev.buffers)]
        if waiting:
            self._fill(rec)

    def fail_pending(self, dev, code=1167):
        rec = self.handles[self.read_handle(dev)]
        rec["read"].update(state="done", n=0, err=code)
        self.handles[rec["read"]["ev"]]["signaled"] = True

    def _fill(self, rec):
        r, dev = rec["read"], rec["dev"]
        k = min(len(dev.queue), r["size"] // dev.length)
        data = b"".join(dev.queue[:k])
        del dev.queue[:k]
        ctypes.memmove(r["buf"], data, len(data))
        r.update(state="done", n=len(data), err=0)
        self.handles[r["ev"]]["signaled"] = True

    def _new(self, kind, **kw):
        self.next += 4
        self.handles[self.next] = dict(kind=kind, open=True, read=None, signaled=False, **kw)
        return self.next

    def _file(self, h):
        rec = self.handles.get(h)
        if rec is None or rec["kind"] != "file" or not rec["open"]:
            self.fault("a call on a handle that is not an open file")
            raise AssertionError("not an open file handle")
        return rec

    # -- kernel32 --------------------------------------------------------------
    def CreateFileW(self, path, access, share, sa, disposition, flags, template):
        self.creates.append((path, access, share, flags))
        if access not in (0, GENERIC_READ) or share != 3 or disposition != 3 or sa is not None or template is not None:
            self.fault("an open other than the designed ones")
        if access == GENERIC_READ and flags != 0x40000000:
            self.fault("a read handle without the overlapped flag")
        if access == 0 and flags != 0:
            self.fault("a check handle with flags")
        dev = self.devices.get(path)
        if dev is None:
            ctypes.set_last_error(2)
            return INVALID
        if dev.raise_open:
            raise RuntimeError("a fault in the open")
        if dev.refuse:
            ctypes.set_last_error(dev.refuse)
            return INVALID
        return self._new("file", dev=dev, access=access)

    def CloseHandle(self, h):
        rec = self.handles.get(h)
        if rec is None or not rec["open"]:
            self.fault("a handle closed twice, or never opened")
            return 0
        if rec["kind"] == "event":
            for f in self.handles.values():
                if f["kind"] == "file" and f["read"] is not None and f["read"].get("ev") == h \
                        and f["read"]["state"] == "pending":
                    self.fault("an event closed while its read was pending")
        rec["open"] = False
        return 1

    def CreateEventW(self, sa, manual, initial, name):
        if not manual or initial or sa is not None or name is not None:
            self.fault("an event other than a nameless manual-reset one")
        return self._new("event")

    def ReadFile(self, h, buf, size, nread, ov):
        rec = self._file(h)
        if rec["access"] != GENERIC_READ:
            self.fault("a read on a check handle")
        if nread is not None:
            self.fault("the byte count not through the OVERLAPPED")
        if rec["read"] is not None and rec["read"]["state"] == "pending":
            self.fault("a second read while one is pending")
        ev = ov._obj.hEvent
        if ev not in self.handles or not self.handles[ev]["open"]:
            self.fault("a read with no open event")
        self.handles[ev]["signaled"] = False
        dev = rec["dev"]
        dev.reads += 1
        if dev.mode == "fail":
            rec["read"] = None
            ctypes.set_last_error(1167)
            return 0
        rec["read"] = {"state": "pending", "buf": buf, "size": size, "ev": ev}
        if dev.queue:
            self._fill(rec)
            return 1
        ctypes.set_last_error(997)
        return 0

    def GetOverlappedResult(self, h, ov, n, wait):
        rec = self._file(h)
        if wait:
            self.fault("GetOverlappedResult told to wait")
        r = rec["read"]
        if r is None:
            self.fault("GetOverlappedResult with no read")
            ctypes.set_last_error(1168)
            return 0
        if r["state"] == "pending":
            ctypes.set_last_error(996)
            return 0
        rec["read"] = None
        if r["err"]:
            ctypes.set_last_error(r["err"])
            return 0
        n._obj.value = r["n"]
        return 1

    def CancelIoEx(self, h, ov):
        rec = self._file(h)
        self.calls.append(("cancel", rec["dev"].path))
        r = rec["read"]
        if r is None or r["state"] != "pending":
            ctypes.set_last_error(1168)
            return 0
        dev = rec["dev"]
        r["cancelled"] = True
        if dev.cancel == "now":
            r.update(state="done", n=0, err=995)
            self.handles[r["ev"]]["signaled"] = True
        elif dev.cancel == "late":
            r["late_at"] = time.monotonic() + dev.late
        return 1

    def WaitForSingleObject(self, ev, ms):
        self.waits.append((ev, ms))
        self.calls.append(("wait", ev))
        rec = self.handles.get(ev)
        if rec is None or rec["kind"] != "event" or not rec["open"]:
            self.fault("a wait on a handle that is not an open event")
            return 0xFFFFFFFF
        if rec["signaled"]:
            return 0
        read = None
        for f in self.handles.values():
            if f["kind"] == "file" and f["read"] is not None and f["read"].get("ev") == ev:
                read = f["read"]
        if read is not None and read.get("late_at") is not None:
            left = read["late_at"] - time.monotonic()
            if left * 1000 <= ms:
                time.sleep(max(0.0, left))
                read.update(state="done", n=0, err=995)
                rec["signaled"] = True
                return 0
        time.sleep(ms / 1000.0)                 # a cancel that never completes: the whole wait
        return 0x102

    # -- hid -------------------------------------------------------------------
    def HidD_GetHidGuid(self, ref):
        ref._obj.Data1 = 0x4D1E55B2
        return None

    def HidD_GetAttributes(self, h, ref):
        dev = self._file(h)["dev"]
        a = ref._obj
        if a.Size != ctypes.sizeof(a):
            self.fault("HIDD_ATTRIBUTES.Size not set")
        a.VendorID, a.ProductID = dev.ids
        return 1

    def HidD_GetPreparsedData(self, h, ref):
        dev = self._file(h)["dev"]
        self.next += 4
        self.pp[0x50000 + self.next] = dev
        self.pp_made += 1
        ref._obj.value = 0x50000 + self.next
        return 1

    def _dev_of(self, pp):
        token = pp.value if isinstance(pp, ctypes.c_void_p) else pp
        if token not in self.pp:
            self.fault("preparsed data used after it was freed, or never made")
            raise AssertionError("no such preparsed data")
        return self.pp[token], token

    def HidD_FreePreparsedData(self, pp):
        dev, token = self._dev_of(pp)
        del self.pp[token]
        self.pp_freed += 1
        return 1

    def HidD_GetNumInputBuffers(self, h, ref):
        dev = self._file(h)["dev"]
        if dev.buffers is None:
            return 0
        ref._obj.value = dev.buffers
        return 1

    def HidP_GetCaps(self, pp, ref):
        dev, _ = self._dev_of(pp)
        c = ref._obj
        c.UsagePage, c.Usage, c.InputReportByteLength = dev.page, dev.usage, dev.length
        c.NumberInputButtonCaps = len(dev.bcaps)
        return SUCCESS

    def HidP_GetButtonCaps(self, kind, arr, nref, pp):
        dev, _ = self._dev_of(pp)
        if kind != 0:
            self.fault("button caps of a report other than input")
        n = min(nref._obj.value, len(dev.bcaps))
        for i, (page, rid, lo, hi) in enumerate(dev.bcaps[:n]):
            arr[i].UsagePage, arr[i].ReportID, arr[i].IsRange, arr[i].UsageMin, arr[i].UsageMax = page, rid, 1, lo, hi
        nref._obj.value = n
        return SUCCESS

    def HidP_GetUsages(self, kind, page, link, ulist, nref, pp, report, length):
        dev, _ = self._dev_of(pp)
        dev.parses += 1
        if (kind, page, link) != (0, 9, 0) or len(report) != length:
            self.fault("HidP_GetUsages asked for something else")
        if dev.getusages != SUCCESS:
            return dev.getusages
        us = [b for b, (off, bit) in sorted(dev.places.items()) if report[off] & bit]
        if len(us) > nref._obj.value:
            return -1072627705                  # HIDP_STATUS_BUFFER_TOO_SMALL
        for i, u in enumerate(us):
            ulist[i] = u
        nref._obj.value = len(us)
        return SUCCESS

    def HidP_SetUsages(self, kind, page, link, ulist, nref, pp, buf, length):
        dev, _ = self._dev_of(pp)
        if (kind, page, link) != (0, 9, 0) or nref._obj.value != 1:
            self.fault("HidP_SetUsages asked for something else")
        if dev.setusages == "error":
            return -1072627708                  # HIDP_STATUS_USAGE_NOT_FOUND
        raw = bytearray(buf.raw)
        if dev.setusages != "none":
            off, bit = dev.places[ulist[0]]
            raw[off] |= bit
            if dev.setusages == "two":
                raw[off + 1 if off + 1 < length else off - 1] |= 1
            elif dev.setusages == "twobits":
                raw[off] |= (bit << 1) & 0xFF or bit >> 1      # a second bit in the same byte
        ctypes.memmove(buf, bytes(raw), len(raw))
        return SUCCESS

    def HidP_MaxUsageListLength(self, kind, page, pp):
        self._dev_of(pp)
        return 128

    # -- cfgmgr32 --------------------------------------------------------------
    def _multi(self):
        return "".join(p + "\0" for p in self.paths) + "\0"

    def GetForegroundWindow(self):
        return self.fg_hwnd or None                 # ctypes gives None for a null c_void_p

    def GetWindowThreadProcessId(self, hwnd, ref):
        if hwnd != self.fg_hwnd or not hwnd:
            self.fault("GetWindowThreadProcessId given another window than the foreground one")
            return 0
        if not self.fg_thread:
            if self.fg_fail_writes is not None:
                ref._obj.value = self.fg_fail_writes
            return 0                                # the window went away: no thread, no id
        ref._obj.value = self.fg_pid
        return self.fg_thread

    def CM_Size(self, nref, gref, devid, flags):
        if flags != 0 or devid is not None:
            self.fault("an interface list other than the present ones")
        nref._obj.value = len(self._multi())
        if self.grow is not None:
            self.paths.insert(0, self.grow)
            self.grow = None
        return 0

    def CM_List(self, gref, devid, buf, n, flags):
        text = self._multi()
        if len(text) > n:
            self.small += 1
            return 0x1A
        data = text.encode("utf-16-le")
        ctypes.memmove(buf, data, len(data))
        return 0


class Steps:
    """A fake clock and sleep for `RigReader._run` in this thread over an HidBackend on fakes: `each(i)`
    runs between poll i and poll i + 1 (reports arriving); the run ends after `n` polls."""

    def __init__(self, n, each=None):
        self.t, self.i, self.n, self.each = 1000.0, 0, n, each
        self.stop = threading.Event()

    def clock(self):
        return self.t

    def sleep(self, d):
        self.t += d
        self.i += 1
        if self.each is not None:
            self.each(self.i)
        if self.i >= self.n:
            self.stop.set()

    def run(self, factory, **kw):
        r = ri.RigReader(backend_factory=factory, clock=self.clock, sleep=self.sleep, **kw)
        r._run(r._gen, self.stop)
        return r


class FakesCase(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(ri, "_LEAKED", [])
        patch.start()
        self.addCleanup(patch.stop)
        self.worlds = []

    def world(self, *devices, **kw):
        w = World(devices, **kw)
        self.worlds.append(w)
        return w

    def tearDown(self):
        for w in self.worlds:
            self.assertEqual(w.faults, [], "nothing the backend may never do")

    def assertBalanced(self, w):
        self.assertEqual(w.open_handles(), [], "every handle opened is closed")
        self.assertEqual(w.pp_made, w.pp_freed, "every preparsed data freed")

    def held(self, w, b):
        """Both devices found, their first reads made (pending)."""
        got = b.find([MTQ, AB6])
        return got


class Finding(FakesCase):
    def test_01_only_moza_paths_are_opened_whatever_the_order_case_or_count_of_the_others(self):
        upper = MTQ_PATH.upper()
        for seed in range(6):
            mtq, mtq2, ab6 = mtq_dev(upper), mtq_dev(MTQ_PATH.replace("0000#", "0001#")), ab6_dev()
            order = OTHERS + [upper, mtq2.path, ab6.path]
            random.Random(seed).shuffle(order)
            w = self.world(mtq, mtq2, ab6, order=order)
            w.grow = RAZER[0].replace("col00", "col99")         # the list grows once between the two calls
            b = w.backend()
            got = b.find([MTQ, AB6])
            self.assertEqual(got[AB6], ab6.path)
            self.assertIn(got[MTQ], (upper, mtq2.path))
            for path, *_ in w.creates:
                self.assertTrue("vid_346e&pid_1101" in path.lower() or "vid_346e&pid_1002" in path.lower(), path)
            self.assertFalse(any(p in RAZER for p, *_ in w.creates), "the Razer's paths never reach CreateFileW")
            self.assertEqual(w.small, 1, "the grown list read again")
            b.close()
            self.assertBalanced(w)

    def test_02_every_open_is_read_only_shared_and_nothing_else_is_called(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        w = self.world(mtq, ab6)
        steps = Steps(polls(3), lambda i: (w.feed(mtq, mtq.report(17, axis=i)), w.feed(ab6, ab6.report())))
        steps.run(w.backend, settle_seconds=0.1)
        self.assertTrue(w.creates)
        for path, access, share, flags in w.creates:
            self.assertIn(access, (0, GENERIC_READ))
            self.assertEqual(share, 3, "shared for read and write")
            self.assertEqual(flags, 0x40000000 if access == GENERIC_READ else 0)
        allowed = {n for table in SIGNATURES.values() for n in table}
        self.assertEqual({c for c in w.calls if isinstance(c, str)} - allowed, set())
        self.assertBalanced(w)

    def test_03_a_path_whose_attributes_or_caps_differ_is_closed_and_skipped(self):
        bad = [mtq_dev(MTQ_PATH.replace("0000#", "000%d#" % i)) for i in range(1, 4)]
        bad[0].ids = (0x346E, 0x1002)                                # wrong ids in its attributes
        bad[1].page = 12                                             # another collection
        bad[2].bcaps = [(0x0F, 18, 1, 20)]                           # no page-9 buttons
        good = mtq_dev()
        w = self.world(*bad, good, order=[d.path for d in bad] + [good.path])
        b = w.backend()
        self.assertEqual(b.find([MTQ]), {MTQ: good.path})
        for d in bad:
            self.assertEqual([c[1] for c in w.opened(d.path)], [0], "checked with access 0, never read")
        self.assertEqual(sorted(b.refusals), sorted(["the attributes name another device", "not a joystick collection",
                                                     "no buttons"]))
        self.assertEqual([h for h in w.open_handles() if w.handles[h].get("dev") in bad], [])
        b.close()
        self.assertBalanced(w)

    def test_04_find_opens_only_the_names_given_and_never_a_held_one_again(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        w = self.world(mtq, ab6)
        b = w.backend()
        self.assertEqual(b.find([MTQ]), {MTQ: mtq.path})
        self.assertEqual(w.opened(ab6.path), [], "the AB6 was not asked for")
        n = len(w.opened(mtq.path))
        self.assertEqual(b.find([MTQ, AB6]), {MTQ: mtq.path, AB6: ab6.path})
        self.assertEqual(b.find([AB6, MTQ]), {MTQ: mtq.path, AB6: ab6.path})
        self.assertEqual(len(w.opened(mtq.path)), n, "the held MTQ's open count does not rise")
        self.assertEqual(len(w.opened(ab6.path)), 2, "the AB6: one check, one read handle")
        self.assertEqual(b.find(["something else"]), {"something else": None})
        b.close()
        self.assertBalanced(w)

    def test_19_the_watched_buttons_in_two_report_ids_fail_the_open_with_fixed_words(self):
        split = mtq_dev(MTQ_PATH.replace("0000#", "0009#"), bcaps=((9, 1, 1, 18), (9, 2, 19, 128)))
        good = mtq_dev()
        w = self.world(split, good, order=[split.path, good.path])
        b = w.backend()
        self.assertEqual(b.find([MTQ]), {MTQ: good.path}, "the next candidate is tried")
        self.assertEqual(b.refusals, {"the watched buttons are not in one report": 1})
        for words in b.refusals:
            self.assertNotIn("hid#", words.lower())
        b.close()
        self.assertBalanced(w)

    def test_06b_each_watched_button_needs_a_single_bit_of_its_own(self):
        for how in ("two", "twobits", "none", "error"):
            mtq = mtq_dev()
            mtq.setusages = how
            w = self.world(mtq)
            b = w.backend()
            self.assertEqual(b.find([MTQ]), {MTQ: None}, how)
            self.assertEqual(b.refusals, {"a watched button has no single place in its report": 1}, how)
            self.assertBalanced(w)
            mtq.setusages = None                                     # a lookup later tries again
            self.assertEqual(b.find([MTQ]), {MTQ: mtq.path}, how)
            b.close()
            self.assertBalanced(w)
        # Review T188 finding 4: two bits in one byte. The MTQ's watched bits sit side by side, so
        # there the second bit also lands on its neighbour's place; the AB6's do not.
        ab6 = ab6_dev()
        ab6.setusages = "twobits"
        w = self.world(ab6)
        b = w.backend()
        self.assertEqual(b.find([AB6]), {AB6: None})
        self.assertEqual(b.refusals, {"a watched button has no single place in its report": 1})
        self.assertBalanced(w)

    def test_a_refused_open_and_a_failed_list_are_nothing_found_with_no_path_in_the_words(self):
        mtq = mtq_dev()
        mtq.refuse = 32                                              # a sharing violation
        w = self.world(mtq)
        b = w.backend()
        self.assertEqual(b.find([MTQ, AB6]), {MTQ: None, AB6: None})
        self.assertBalanced(w)
        w.dlls["cfgmgr32"].CM_Get_Device_Interface_ListW.impl = lambda *a: 0x3B   # CR_FAILURE... any error
        with self.assertRaises(OSError) as e:
            b.find([MTQ])
        self.assertNotIn("hid#", str(e.exception).lower())

    def test_21_no_second_handle_for_a_name_held(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        ab6.raise_open = True
        w = self.world(mtq, ab6, order=[mtq.path, ab6.path])
        b = w.backend()
        with self.assertRaises(RuntimeError):
            b.find([MTQ, AB6])                                       # the MTQ opened, then the AB6's open raised
        self.assertEqual(len(w.opened(mtq.path, GENERIC_READ)), 1)
        ab6.raise_open = False
        self.assertEqual(b.find([MTQ, AB6]), {MTQ: mtq.path, AB6: ab6.path}, "the key held, opening nothing")
        self.assertEqual(len(w.opened(mtq.path, GENERIC_READ)), 1, "the MTQ's open count stays 1")
        b.close()
        self.assertBalanced(w)

    def test_a_failed_queue_query_gives_room_for_64(self):
        mtq = mtq_dev(buffers=None)
        w = self.world(mtq)
        b = w.backend()
        b.find([MTQ])
        self.assertEqual(b._held[MTQ].reports, ri.DEFAULT_REPORTS)
        self.assertEqual(len(b._held[MTQ].buf), 64 * mtq.length)
        b.close()
        self.assertBalanced(w)


class Reading(FakesCase):
    def found(self, *devs):
        w = self.world(*devs)
        b = w.backend()
        b.find([MTQ, AB6])
        return w, b

    def test_05_the_newest_report_of_the_button_id_is_the_state(self):
        ab6 = ab6_dev()
        w, b = self.found(ab6)
        junk = bytes([18]) + bytes([0xFF] * (ab6.length - 1))       # force feedback: every byte set
        self.assertIs(b.buttons(AB6_PATH), ri.NOT_YET)
        w.feed(ab6, ab6.report(5), ab6.report(6), junk, junk)
        self.assertEqual(b.buttons(AB6_PATH), m(6), "the last id-1 report, not the front, not the id-18 ones")
        w.feed(ab6, junk, junk, junk)
        self.assertEqual(b.buttons(AB6_PATH), m(6), "a batch of force feedback only keeps the last state")
        w.feed(ab6, ab6.report(), junk)
        self.assertEqual(b.buttons(AB6_PATH), 0)
        b.close()
        self.assertBalanced(w)

    def test_06_get_usages_only_when_the_report_changes(self):
        mtq = mtq_dev()
        w, b = self.found(mtq)
        b.buttons(MTQ_PATH)
        for _ in range(5):
            w.feed(mtq, *[mtq.report(17, 22)] * 8)
            self.assertEqual(b.buttons(MTQ_PATH), m(17, 22))
        self.assertEqual(mtq.parses, 1)
        w.feed(mtq, mtq.report(17, 22, axis=7))
        self.assertEqual(b.buttons(MTQ_PATH), m(17, 22))
        self.assertEqual(mtq.parses, 2, "an axis moved: parsed again")
        b.close()

    def test_06_a_failed_parse_keeps_the_last_state_and_is_tried_again(self):
        mtq = mtq_dev()
        w, b = self.found(mtq)
        b.buttons(MTQ_PATH)
        w.feed(mtq, mtq.report(17))
        self.assertEqual(b.buttons(MTQ_PATH), m(17))
        mtq.getusages = -1072627711
        w.feed(mtq, mtq.report(17, 23))
        self.assertEqual(b.buttons(MTQ_PATH), m(17))
        self.assertEqual(b.errors, 1)
        mtq.getusages = SUCCESS
        w.feed(mtq, mtq.report(17, 23))
        self.assertEqual(b.buttons(MTQ_PATH), m(17, 23), "the report was not remembered: parsed again")
        b.close()

    def test_06a_a_press_inside_one_batch_is_in_that_call_only(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        w, b = self.found(mtq, ab6)
        b.buttons(MTQ_PATH), b.buttons(AB6_PATH)
        w.feed(mtq, mtq.report(17), mtq.report(17, 18), mtq.report(17, 18), mtq.report(17))
        self.assertEqual(b.buttons(MTQ_PATH), (m(17, 18), m(17)), "18 down in the middle: in order, the state last")
        w.feed(mtq, mtq.report(17))
        self.assertEqual(b.buttons(MTQ_PATH), m(17), "and forgotten after the call")
        junk = bytes([18]) + bytes([0xFF] * (ab6.length - 1))
        w.feed(ab6, ab6.report(), ab6.report(4), junk, ab6.report())  # with force feedback between
        self.assertEqual(b.buttons(AB6_PATH), (m(4), 0))
        w.feed(ab6, ab6.report(), junk)
        self.assertEqual(b.buttons(AB6_PATH), 0)
        w.feed(ab6, ab6.report(), ab6.report(5), ab6.report())      # not watched: never seen
        self.assertEqual(b.buttons(AB6_PATH), 0)
        b.close()

    def test_06a_one_rising_edge_through_the_thread(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        w = self.world(mtq, ab6)
        junk = bytes([18]) + bytes([0xFF] * (ab6.length - 1))

        def each(i):
            w.feed(mtq, mtq.report(17, 22, axis=i))
            if i == SETTLE + 5:
                w.feed(ab6, ab6.report(), ab6.report(4), junk, ab6.report())   # a tap inside one poll
            elif i == SETTLE + 10:
                w.feed(mtq, mtq.report(17, 22), mtq.report(17, 19, 22), mtq.report(17, 22))
            else:
                w.feed(ab6, ab6.report())

        r = Steps(SETTLE + 20, each).run(w.backend)
        self.assertEqual(pairs(r.take()), [(AB6, 4), (MTQ, 19)])
        self.assertBalanced(w)

    def test_07_the_first_report_is_the_baseline_and_a_detent_turn_one_press(self):
        mtq = mtq_dev()
        w = self.world(mtq)
        rest = (17, 22, 26, 28, 30, 43, 49)

        def each(i):
            if i < SETTLE + 5:
                w.feed(mtq, *[mtq.report(*rest)] * 3)
            else:
                w.feed(mtq, *[mtq.report(18, *rest[1:])] * 3)

        r = Steps(SETTLE + 10, each).run(w.backend)
        self.assertEqual(pairs(r.take()), [(MTQ, 18)])
        self.assertBalanced(w)

    def test_08_not_yet_until_the_first_report_and_the_window_from_it(self):
        """A device that reports only on change, the knob resting on detent 2: nothing for 2 s, then its
        first report; no press at it, and a turn after the window is one press."""
        mtq = mtq_dev()
        w = self.world(mtq)
        first = polls(2)

        def each(i):
            if i == first:
                w.feed(mtq, mtq.report(18, 22))
            elif i == first + SETTLE + 2:
                w.feed(mtq, mtq.report(19, 22))

        b = []
        r = Steps(first + SETTLE + 6, each).run(lambda: b.append(w.backend()) or b[0])
        self.assertEqual(pairs(r.take()), [(MTQ, 19)])
        self.assertEqual(r.lookups, 1, "still found: NOT_YET is not a failure")
        self.assertEqual(len(w.opened(MTQ_PATH, GENERIC_READ)), 1)
        self.assertBalanced(w)

    def test_09_a_failed_read_releases_the_device_and_a_lookup_reopens_it(self):
        for how in ("now", "pending"):
            mtq = mtq_dev()
            w = self.world(mtq)
            drop, back = SETTLE + 3, polls(10)

            def each(i, how=how, mtq=mtq, w=w):
                if i < drop:
                    w.feed(mtq, mtq.report(17, 22))
                elif i == drop:
                    if how == "now":
                        w.feed(mtq, mtq.report(17, 22))
                        mtq.mode = "fail"                       # the next ReadFile fails (1167)
                    else:
                        w.fail_pending(mtq)                     # the pending read completes with 1167
                elif i >= back + SETTLE + 5:
                    w.feed(mtq, mtq.report(21, 22))
                else:
                    mtq.mode = "now"
                    w.feed(mtq, mtq.report(20, 22))             # the knob moved while it was gone

            r = Steps(back + SETTLE + 10, each).run(w.backend)
            self.assertEqual(pairs(r.take()), [(MTQ, 21)], how + ": detent 4 held at the reopen is a baseline")
            self.assertEqual(len(w.opened(MTQ_PATH, GENERIC_READ)), 2, how)
            self.assertEqual(r.lookups, 2, how)                     # the start, and 10 s on (the AB6 is missing)
            self.assertBalanced(w)

    def test_22_a_completed_read_is_followed_by_a_new_one_in_the_same_call(self):
        mtq = mtq_dev()
        w, b = self.found(mtq)
        self.assertIs(b.buttons(MTQ_PATH), ri.NOT_YET)
        self.assertEqual(mtq.reads, 1)
        self.assertIs(b.buttons(MTQ_PATH), ri.NOT_YET, "still pending: no new read")
        self.assertEqual(mtq.reads, 1)
        w.feed(mtq, mtq.report(19))                                 # the pending read completes between polls
        self.assertEqual(b.buttons(MTQ_PATH), m(19))
        self.assertEqual(mtq.reads, 2, "taken, then a new ReadFile in the same call")
        w.feed(mtq, mtq.report(20))
        self.assertEqual(b.buttons(MTQ_PATH), m(20), "the state is never a poll old")
        b.close()
        self.assertBalanced(w)

    def test_23_an_unknown_key_gives_none_and_does_nothing(self):
        mtq = mtq_dev()
        w, b = self.found(mtq)
        before = list(w.calls)
        for key in ("\\\\?\\hid#vid_dead&pid_beef#x", 12345, ("a", 1), None):
            self.assertIsNone(b.buttons(key))
            self.assertIsNone(b.release(key))
        self.assertEqual(w.calls, before, "nothing called")
        self.assertIsNone(ri.HidBackend(loader=w.loader).buttons(MTQ_PATH), "nothing held, nothing loaded")
        b.close()


class InOrder(FakesCase):
    """Fix round 1 of review T188 (finding 1, with 2 and D8): the watched buttons' changes inside one
    batch reach the thread in the order the device reported them."""

    RESTING = (22, 26, 28, 30, 43, 49)

    def knob(self, sequence):
        """Settled on detent 3, then one batch passing `sequence` (4 reports each); the edges, and the
        operator the tracker shows after them (it knew SCN before)."""
        mtq = mtq_dev()
        w = self.world(mtq)

        def each(i):
            if i == SETTLE + 5:
                w.feed(mtq, *[mtq.report(d, *self.RESTING) for d in sequence for _ in range(4)])
            else:
                w.feed(mtq, *[mtq.report(19 if i < SETTLE + 5 else sequence[-1], *self.RESTING)] * 3)

        edges = Steps(SETTLE + 12, each).run(w.backend).take()
        t = om.Tracker()
        t.press(MTQ, 19)
        for device, button, _pid in edges:
            t.press(device, button)
        self.assertBalanced(w)
        return [b for _, b in pairs(edges)], t.model["operator"]

    def test_a_quick_turn_down_ends_on_the_detent_it_rests_on(self):
        self.assertEqual(self.knob([19, 18, 17]), ([18, 17], "GUN"))

    def test_a_quick_turn_up(self):
        self.assertEqual(self.knob([19, 20, 21]), ([20, 21], "SALV"))

    def tap_batch(self, ab6, *parts):
        out = []
        for n, held in parts:
            out += [ab6.report(*held)] * n
        return out

    def taps(self, batch, ring=False):
        ab6 = ab6_dev()
        ab6.ring = ring
        w = self.world(ab6)

        def each(i):
            w.feed(ab6, *(batch(ab6) if i == SETTLE + 5 else [ab6.report()] * 3))

        edges = Steps(SETTLE + 10, each).run(w.backend).take()
        self.assertBalanced(w)
        return pairs(edges)

    def test_a_double_tap_with_a_short_release_is_two_presses(self):
        edges = self.taps(lambda d: self.tap_batch(d, (3, ()), (4, (4,)), (3, ()), (4, (4,)), (3, ())))
        self.assertEqual(edges, [(AB6, 4), (AB6, 4)])

    def test_a_tap_wholly_in_the_reports_a_full_queue_dropped_is_not_seen(self):
        """The fake's ring: a pending read takes the first report alone, the queue keeps the newest 32
        of the 50 a poll brings (the class driver's end is [verify]; HID.md §3.3 step 6)."""
        dropped = self.taps(lambda d: self.tap_batch(d, (6, ()), (5, (4,)), (39, ())), ring=True)
        self.assertEqual(dropped, [], "reports 7 to 11 of 50: dropped with the queue's oldest")
        kept = self.taps(lambda d: self.tap_batch(d, (30, ()), (5, (4,)), (15, ())), ring=True)
        self.assertEqual(kept, [(AB6, 4)], "inside the newest 32: seen")

    def test_a_force_feedback_report_between_keeps_the_order(self):
        junk = bytes([18]) + bytes([0xFF] * 33)
        edges = self.taps(lambda d: [d.report(), d.report(24), junk, d.report(), junk, d.report(4), d.report()])
        self.assertEqual(edges, [(AB6, 24), (AB6, 4)])


class TheLookOverFakes(FakesCase):
    """Stage H2 over the fakes of the DLLs: user32 loaded at the first look through the same seam,
    with the probe-style signatures; its two calls only at a poll that found an edge (HID.md §6)."""

    def knob_run(self, w, mtq, turns):
        """Settled on detent 3; at each poll in `turns` the knob moves to the detent given (None:
        between two detents, no button)."""
        state = {"d": 19}

        def each(i):
            if i in turns:
                state["d"] = turns[i]
            held = (22, 26, 28, 30) if state["d"] is None else (state["d"], 22, 26, 28, 30)
            w.feed(mtq, *[mtq.report(*held)] * 3)

        return Steps(SETTLE + 20, each).run(w.backend)

    def test_user32_at_the_first_look_through_the_seam(self):
        mtq = mtq_dev()
        w = self.world(mtq)
        r = self.knob_run(w, mtq, {SETTLE + 4: 20, SETTLE + 10: 21})
        self.assertEqual(r.take(), [(MTQ, 20, GAME), (MTQ, 21, GAME)])
        self.assertEqual([n for n, _ in w.loads], ["cfgmgr32", "hid", "kernel32", "user32"], "user32 last, once")
        self.assertTrue(all(kw == {"use_last_error": True} for _, kw in w.loads), w.loads)
        self.assertEqual((w.calls.count("GetForegroundWindow"), w.calls.count("GetWindowThreadProcessId")), (2, 2),
                         "two calls at each of the two polls that found an edge")
        self.assertBalanced(w)

    def test_no_call_without_an_edge(self):
        mtq = mtq_dev()
        w = self.world(mtq)
        r = self.knob_run(w, mtq, {3: 20, SETTLE + 4: None})     # in the window: a baseline; then a release
        self.assertEqual(r.take(), [])
        self.assertNotIn("user32", [n for n, _ in w.loads], "not even loaded")
        self.assertEqual([c for c in w.calls if c in ("GetForegroundWindow", "GetWindowThreadProcessId")], [])

    def test_a_quick_turn_is_one_look(self):
        mtq = mtq_dev()
        w = self.world(mtq)

        def each(i):
            if i == SETTLE + 5:
                w.feed(mtq, *[mtq.report(d, 22) for d in (19, 18, 17) for _ in range(4)])
            else:
                w.feed(mtq, *[mtq.report(19 if i < SETTLE + 5 else 17, 22)] * 3)

        r = Steps(SETTLE + 12, each).run(w.backend)
        self.assertEqual(r.take(), [(MTQ, 18, GAME), (MTQ, 17, GAME)])
        self.assertEqual(w.calls.count("GetForegroundWindow"), 1)

    def test_the_window_and_its_id(self):
        w = self.world()
        b = w.backend()
        self.assertEqual(b.foreground(), GAME)
        w.fg_pid = OTHER
        self.assertEqual(b.foreground(), OTHER)
        w.fg_thread = 0                                       # the window is gone between the two calls
        self.assertIsNone(b.foreground())
        w.fg_fail_writes = OTHER
        self.assertIsNone(b.foreground(), "a failed call: whatever it wrote is not an id")
        w.fg_thread, w.fg_pid = 77, 0
        self.assertIsNone(b.foreground(), "no id")
        calls = len(w.calls)
        w.fg_hwnd = 0                                         # no foreground window (a desktop switch)
        self.assertIsNone(b.foreground())
        self.assertEqual(w.calls[calls:], ["GetForegroundWindow"], "no second call without a window")
        self.assertEqual([n for n, _ in w.loads], ["user32"], "loaded once, and nothing else for a look")

    def test_the_fakes_refuse_a_look_without_the_signatures(self):
        for name, wrong in (("GetForegroundWindow", (wt.HWND if PTR == 4 else wt.DWORD, [])),
                            ("GetWindowThreadProcessId", (wt.DWORD, [wt.DWORD, P(wt.DWORD)]))):
            w = self.world()
            with mock.patch.dict(ri._SIGNATURES["user32"], {name: wrong}):
                with self.assertRaises(AssertionError):
                    w.backend().foreground()
            self.assertEqual(w.faults, ["%s called without the probe's signature" % name])
            w.faults.clear()

    def test_a_look_never_opens_or_sends_anything(self):
        """Only the two functions are ever asked of user32 (FakeDll faults on any other), and a whole
        knob run with looks opens nothing but the device."""
        mtq = mtq_dev()
        w = self.world(mtq)
        self.knob_run(w, mtq, {SETTLE + 4: 20})
        user = [c for c in w.calls if c in ("GetForegroundWindow", "GetWindowThreadProcessId")]
        self.assertEqual(user, ["GetForegroundWindow", "GetWindowThreadProcessId"])
        self.assertEqual({c[0] for c in w.creates}, {MTQ_PATH})
        source = Path(ri.__file__).read_text(encoding="utf-8")
        for never in ("OpenProcess", "PostMessage", "SendMessage", "AttachThreadInput", "SetForegroundWindow"):
            self.assertNotIn(never, source)


class Releasing(FakesCase):
    def test_10_close_at_the_thread_s_end_after_a_stop_and_after_an_exception(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        w = self.world(mtq, ab6)
        Steps(5).run(w.backend)                                      # nothing ever reported: both reads pending
        self.assertBalanced(w)
        for path in (MTQ_PATH, AB6_PATH):
            cancel = w.calls.index(("cancel", path))
            fh = [h for h, r in w.handles.items() if r["kind"] == "file" and r["dev"].path == path
                  and r["access"] == GENERIC_READ][0]
            self.assertGreater(len(w.calls), cancel)
            self.assertFalse(w.handles[fh]["open"])
        waits = [i for i, c in enumerate(w.calls) if isinstance(c, tuple) and c[0] == "wait"]
        cancels = [i for i, c in enumerate(w.calls) if isinstance(c, tuple) and c[0] == "cancel"]
        self.assertEqual(len(cancels), 2)
        self.assertLess(max(cancels), min(waits), "every cancel before any wait")

        mtq, ab6 = mtq_dev(), ab6_dev()
        w = self.world(mtq, ab6)
        n = [0]

        def clock():
            n[0] += 1
            if n[0] > 8:
                raise RuntimeError("the loop fails")
            return 1000.0 + n[0]

        r = ri.RigReader(backend_factory=w.backend, clock=clock, sleep=lambda d: None)
        with self.assertRaises(RuntimeError):
            r._run(r._gen, threading.Event())
        self.assertBalanced(w)

    def test_11_release_and_close_twice_are_harmless(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        w = self.world(mtq, ab6)
        b = w.backend()
        b.find([MTQ, AB6])
        b.buttons(MTQ_PATH)
        b.release(MTQ_PATH)
        b.release(MTQ_PATH)
        self.assertIsNone(b.buttons(MTQ_PATH))
        b.close()
        b.close()
        self.assertBalanced(w)
        self.assertEqual(b.handles_opened, b.handles_closed)
        self.assertEqual(b.find([MTQ]), {MTQ: MTQ_PATH}, "released: found and opened afresh")
        b.close()
        self.assertBalanced(w)

    def test_20_both_cancels_before_any_wait_one_shared_limit_and_a_record_kept_whole(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        mtq.cancel, mtq.late = "late", 0.15
        ab6.cancel = "never"
        w = self.world(mtq, ab6)
        b = w.backend()
        b.find([MTQ, AB6])
        self.assertIs(b.buttons(MTQ_PATH), ri.NOT_YET)
        self.assertIs(b.buttons(AB6_PATH), ri.NOT_YET)
        kept = b._held[AB6]
        t0 = time.monotonic()
        b.close()
        took = time.monotonic() - t0
        tail = [c for c in w.calls if isinstance(c, tuple)]
        self.assertEqual([c[0] for c in tail], ["cancel", "cancel", "wait", "wait"], "both cancels before either wait")
        self.assertLessEqual(w.waits[0][1], 500)
        self.assertLessEqual(w.waits[1][1], 500 - 120, "the second wait gets what is left of one 0.5 s")
        self.assertLess(took, 0.65)
        self.assertEqual(ri._LEAKED, [kept], "the AB6's record kept")
        self.assertTrue(w.handles[kept.ev]["open"], "its event handle stays open")
        self.assertIsNotNone(kept.buf)
        fh = [h for h, r in w.handles.items() if r["kind"] == "file" and r["dev"] is ab6 and r["access"] == GENERIC_READ][0]
        self.assertFalse(w.handles[fh]["open"], "its file handle closed (which cancels too)")
        self.assertEqual(w.pp_made, w.pp_freed)
        self.assertEqual([h for h in w.open_handles() if h != kept.ev], [], "the MTQ's all closed")
        # With MAX_LEAKED records kept, find() opens nothing.
        ri._LEAKED.extend([object()] * (ri.MAX_LEAKED - 1))
        w2 = self.world(mtq_dev(), ab6_dev())
        b2 = w2.backend()
        self.assertEqual(b2.find([MTQ, AB6]), {MTQ: None, AB6: None})
        self.assertEqual(w2.creates, [])
        self.assertEqual(b2.errors, 1)
        del ri._LEAKED[1:]
        self.assertEqual(b2.find([MTQ, AB6]), {MTQ: MTQ_PATH, AB6: AB6_PATH}, "room again")
        b2.close()

    def test_the_leak_bound_counts_the_devices_held(self):
        """Review T188 finding 4: three records kept and one device held reach MAX_LEAKED."""
        ri._LEAKED.extend([object()] * (ri.MAX_LEAKED - 1))
        w = self.world(mtq_dev(), ab6_dev())
        b = w.backend()
        self.assertEqual(b.find([MTQ]), {MTQ: MTQ_PATH})
        lists = w.calls.count("CM_Get_Device_Interface_List_SizeW")
        self.assertEqual(b.find([AB6]), {AB6: None}, "3 kept + 1 held: nothing more opened")
        self.assertEqual(w.calls.count("CM_Get_Device_Interface_List_SizeW"), lists, "not even a lookup")
        self.assertEqual(w.opened(AB6_PATH), [])
        self.assertEqual(b.errors, 1)
        b.close()
        self.assertBalanced(w)

    def test_the_handle_counts_balance(self):
        mtq, ab6 = mtq_dev(), ab6_dev()
        w = self.world(mtq, ab6)
        b = []
        Steps(polls(2), lambda i: (w.feed(mtq, mtq.report(17)), w.feed(ab6, ab6.report()))).run(
            lambda: b.append(w.backend()) or b[0])
        self.assertEqual(b[0].handles_opened, 6, "two checks, two read handles, two events")
        self.assertEqual(b[0].handles_opened, b[0].handles_closed)
        self.assertGreater(b[0].batches, 0)
        self.assertEqual(b[0].full_batches, 0, "one report a poll: never the whole queue")
        self.assertBalanced(w)


class TheSeam(FakesCase):
    def test_13_the_structures_sizes(self):
        if PTR != 8:
            self.skipTest("64-bit Python only")
        self.assertEqual(ctypes.sizeof(ri._HIDP_CAPS), 64)
        self.assertEqual(ctypes.sizeof(ri._HIDP_BUTTON_CAPS), 72)
        self.assertEqual(ctypes.sizeof(ri._OVERLAPPED), 32)
        self.assertEqual(ctypes.sizeof(ri._HIDD_ATTRIBUTES), 12)
        self.assertEqual(ctypes.sizeof(ri._GUID), 16)

    def test_17_the_loader_is_resolved_at_the_first_find(self):
        with no_dll() as (refuse, dlopen):
            b = ri.HidBackend()
            self.assertEqual(refuse.calls, [], "making one loads nothing")
            with mock.patch.dict(os.environ):
                os.environ.pop(ri.FENCE_ENV, None)
                with self.assertRaises(OSError):
                    b.find([MTQ, AB6])
            self.assertEqual([c[0] for c in refuse.calls], ["cfgmgr32"], "the recorder, looked up at the find")
            self.assertEqual(refuse.kw[0], {"use_last_error": True})
            self.assertEqual(dlopen.calls, [], "and nothing else")
        w = self.world(mtq_dev())
        w.backend().find([MTQ])
        self.assertEqual(sorted(n for n, _ in w.loads), ["cfgmgr32", "hid", "kernel32"])
        self.assertTrue(all(kw == {"use_last_error": True} for _, kw in w.loads), w.loads)
        with no_dll() as (refuse, dlopen):
            b = ri.HidBackend()
            with self.assertRaises(OSError):
                b.foreground()                                   # stage H2: user32, looked up at the look
            self.assertEqual(([c[0] for c in refuse.calls], refuse.kw), (["user32"], [{"use_last_error": True}]))
            self.assertEqual(dlopen.calls, [])
        source = Path(ri.__file__).read_text(encoding="utf-8")
        self.assertNotIn("windll", source, "never the shared loader")
        self.assertNotIn("loader=ctypes", source)

    def test_18_the_fakes_refuse_a_function_without_its_signature(self):
        w = self.world(mtq_dev())
        with mock.patch.dict(ri._SIGNATURES["kernel32"], {"CloseHandle": (wt.BOOL, [wt.DWORD])}):
            with self.assertRaises(AssertionError):
                w.backend().find([MTQ])
        self.assertEqual(w.faults, ["CloseHandle called without the probe's signature"])
        w.faults.clear()
        w2 = self.world(mtq_dev())
        with mock.patch.dict(ri._SIGNATURES["hid"], {"HidD_FreePreparsedData": (wt.BOOLEAN, [wt.ULONG])}):
            with self.assertRaises(AssertionError):
                w2.backend().find([MTQ])
        self.assertTrue(w2.faults)
        w2.faults.clear()
        w3 = self.world()
        fn = w3.dlls["kernel32"].CloseHandle
        with self.assertRaises(AssertionError):
            fn(5)                                                    # never given a signature
        w3.faults.clear()
        w4 = self.world()
        with self.assertRaises(AttributeError):
            w4.dlls["hid"].HidD_GetInputReport                       # a function not allowed
        self.assertEqual(w4.faults, ["hid.HidD_GetInputReport is not an allowed function"])
        w4.faults.clear()


class Refuse:
    """Stands for ctypes.WinDLL (or its _dlopen): records the call and refuses, so nothing real is ever loaded."""

    def __init__(self):
        self.calls = []
        self.kw = []

    def __call__(self, *a, **kw):
        self.calls.append(a)
        self.kw.append(kw)
        raise OSError("a test may not load a DLL")


@contextlib.contextmanager
def no_dll():
    """`ctypes.WinDLL` replaced by a recorder that refuses, and under it ctypes' own `_dlopen` too, so
    that even a loader bound before the patch (the mutation `loader=ctypes.WinDLL`) loads nothing real."""
    refuse, dlopen = Refuse(), Refuse()
    with mock.patch.object(ri.ctypes, "WinDLL", refuse), mock.patch.object(ctypes, "_dlopen", dlopen):
        yield refuse, dlopen


# ---------------------------------------------------------------------------- the fence

class TheFence(unittest.TestCase):
    """No test can reach the real devices: under the run's variable the default backend is the
    fenced one, which finds nothing and loads nothing."""

    def test_the_run_has_the_fence(self):
        self.assertEqual(ri.FENCE_ENV, service.GAME_FENCE_ENV)
        self.assertEqual(ri.FENCE_ENV, lib.GAME_FENCE_ENV)
        self.assertEqual(os.environ.get(ri.FENCE_ENV), "1")
        self.assertTrue(ri.fenced())

    def test_14_a_reader_with_the_default_backend_loads_nothing(self):
        with no_dll() as (refuse, dlopen):
            self.assertIsInstance(ri.default_backend(), ri.FencedBackend)
            r = ri.RigReader(settle_seconds=0.05)                 # the default backend factory
            r.start()
            try:
                self.assertTrue(until(lambda: r.status()["looked"]))
                time.sleep(0.2)
                self.assertEqual(r.status(), {"running": True, "looked": True,
                                              "found": {MTQ: False, AB6: False}, "fenced": True})
            finally:
                r.stop()
                r.join(1.0)
            ri.HidBackend()                                       # made alone: nothing loaded
        self.assertEqual(refuse.calls, [], "no DLL was loaded")
        self.assertEqual(dlopen.calls, [])

    def test_14_without_the_fence_the_default_is_hid(self):
        with no_dll() as (refuse, dlopen), mock.patch.dict(os.environ):
            del os.environ[ri.FENCE_ENV]
            self.assertFalse(ri.fenced())
            b = ri.default_backend()
            self.assertIsInstance(b, ri.HidBackend)
            self.assertEqual(refuse.calls, [])
            with self.assertRaises(OSError):
                b.find([MTQ])                                     # it would load cfgmgr32: the recorder refuses
        self.assertEqual(len(refuse.calls), 1)
        self.assertEqual(dlopen.calls, [])

    def test_the_fenced_backend_has_the_whole_interface(self):
        b = ri.FencedBackend()
        self.assertEqual(b.find([AB6]), {AB6: None})
        self.assertIsNone(b.buttons("x"))
        self.assertIsNone(b.release("x"))
        self.assertIsNone(b.close())
        with no_dll() as (refuse, dlopen):
            self.assertIsNone(b.foreground(), "stage H2: no window read under the fence")
        self.assertEqual((refuse.calls, dlopen.calls), ([], []))


if __name__ == "__main__":
    unittest.main()
