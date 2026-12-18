"""The ledger (stage FW5): `scdash/ledger.py`, the service's walk over the session
summaries (`service.ledger_walk`), the hints `ledger`, `carried_ids` and `carried_for`, the route
`POST /api/contracts/dismiss` and the user block's `tracker` key: which contracts are carried and when
they leave, the history counts, unreadable or oversized summaries skipped and counted, and a pin on a
real carried row.

Every summary here is invented, in a temporary folder: no real summary's content is in this file.
"""
import json
import math
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib  # puts dashboard/ on the path, and loads the browser tripwire
import test_service_helpers as h
import test_wiring as tw
from scdash import board as boardlib, hold as holdlib, ledger, pipeline, rules, service, timeline
from scdash.service import Service
from scdash.summary import build_summary
from scdash.words import iso, parse_time
from test_service import Clock, Probe, answers, run_in_thread, settings

NOW = parse_time("2026-12-05T12:00:00Z")
GOLEM_ID = "1001"                       # invented vehicle ids
OX_ID = "1002"


def M(n):
    """An invented mission id."""
    return "7b20e1aa-0000-4000-8000-%012d" % n


def at(hours, now=NOW):
    return iso(now - hours * 3600)


def contract(mid, status="active", giver="Covalex Shipping", ended=None, reward=None, objectives=(0, 2, 0),
             title="Direct Bulk Cargo Haul", kind="hauling", view="cargo", accepted=None):
    row = {"mission_id": mid, "title": title, "status": status, "accepted": accepted, "ended": ended,
           "end_reason": None, "internal": "Example_Haul_AToB", "giver": "Example_Generator", "objective": None,
           "kind": kind, "view": view, "setting": None, "giver_name": giver, "lookup": None, "reward": reward,
           "pushes": {"in_progress": 0, "completed": 0}, "worked": None}
    if objectives is not None:
        row["objectives"] = dict(zip(("done", "open", "failed"), objectives))
    return row


def ship(vid, name, cls, event, hours, own=True, place="Example Station", now=NOW):
    return {"vehicle_id": vid, "name": name, "class": cls, "retrieved": None, "hangar": None, "status": "seen",
            "own": own, "last": {"event": event, "t": at(hours, now),
                                 "place": {"code": "Example_Code", "name": place, "place": place}}}


def summary(session, end_hours, world=1, contracts=(), ships=(), bought=None, now=NOW, end=None):
    end = end or at(end_hours, now)
    return {"schema": 1, "session": session, "build": "13220821", "start": iso(parse_time(end) - 1800),
            "end": end, "world_entries": world, "ended": {"how": "quit", "t": end, "reason": None},
            "places": [], "jumps": [], "contracts": list(contracts), "ships": list(ships), "bought": bought}


def write_summaries(folder, *sms):
    folder.mkdir(parents=True, exist_ok=True)
    for sm in sms:
        (folder / service.summary_name(sm)).write_text(json.dumps(sm), encoding="utf-8")


class Build(unittest.TestCase):
    def test_up_r23_carried_rows_come_from_the_newest_world_summary(self):
        launch = summary("S3", 0.5, world=0, contracts=[contract(M(9))])     # an 18-second launch, newer
        world = summary("S2", 2, contracts=[
            contract(M(1), accepted=at(3)), contract(M(2), objectives=None), contract(None),
            contract(M(3), status="complete", ended=at(2.5)), contract(M(1))])
        older = summary("S1", 30, contracts=[contract(M(4))])
        out = ledger.build([launch, world, older], NOW)
        self.assertEqual(out["carried"], {"session_end": world["end"], "rows": [
            {"id": M(1), "title": "Direct Bulk Cargo Haul", "giver": "Covalex Shipping", "kind": "hauling",
             "view": "cargo", "internal": "Example_Haul_AToB", "accepted": at(3), "done": 0, "open": 2, "failed": 0}]},
            "the launch with no spawn is passed over; no row without objectives or an id; each id once")
        self.assertEqual(ledger.carried_candidates([launch, world, older], NOW), [M(1)])

    def test_up_r23_seventy_two_hours_and_a_summary_from_before_fw4(self):
        for secs, rows in ((72 * 3600 + 1, None), (72 * 3600, None), (72 * 3600 - 1, [M(1)])):
            sm = summary("S2", 0, contracts=[contract(M(1))], end=iso(NOW - secs))
            out = ledger.build([sm], NOW)["carried"]
            self.assertEqual(out and [r["id"] for r in out["rows"]], rows, secs)
        old = summary("S2", 1, contracts=[contract(M(1), objectives=None), contract(M(2), objectives=None)])
        self.assertIsNone(ledger.build([old], NOW)["carried"], "a summary without the counts gives none")
        self.assertEqual(ledger.build([summary("S9", 1, world=0, contracts=[contract(M(1))])], NOW),
                         ledger.empty(), "no world summary: nothing carried, and nothing else here")

    def test_up_r24_dismissed_held_and_a_later_world_session(self):
        world = summary("S2", 2, contracts=[contract(M(1)), contract(M(2))])
        self.assertEqual([r["id"] for r in ledger.build([world], NOW, [M(1)])["carried"]["rows"]], [M(2)])
        self.assertIsNone(ledger.build([world], NOW, [M(1), M(2)])["carried"], "all dismissed: null")
        later = summary("S4", 1, contracts=[contract(M(5))])
        self.assertEqual([r["id"] for r in ledger.build([later, world], NOW)["carried"]["rows"]], [M(5)],
                         "a later world session takes its place")
        hint = ledger.build([world], NOW)
        for held in ({"status": "active", "ended": None}, {"status": "complete", "ended": NOW - 60}):
            state = types.SimpleNamespace(contracts={M(1): dict(held, mission_id=M(1))})
            self.assertEqual([r["id"] for r in ledger.carried_now(hint, state)], [M(2)], held)
        self.assertEqual(len(ledger.carried_now(hint, {"contracts": []})), 2, "a mapping state works too")
        for bad in (None, {}, {"carried": "x"}, {"carried": {"rows": "x"}}):
            self.assertEqual(ledger.carried_now(bad, None), [])

    def test_at_most_thirty_rows(self):
        world = summary("S2", 2, contracts=[contract(M(n)) for n in range(1, 41)])
        rows = ledger.build([world], NOW)["carried"]["rows"]
        self.assertEqual([r["id"] for r in rows], [M(n) for n in range(1, 31)])
        rows = ledger.build([world], NOW, [M(n) for n in range(1, 31)])["carried"]["rows"]
        self.assertEqual([r["id"] for r in rows], [M(n) for n in range(31, 41)], "dismissed first, then cut")

    def six(self):
        a = contract(M(1), "complete", ended=at(2), reward=20000)
        return [
            summary("S1", 1, contracts=[a, contract(M(2), "failed", ended=at(3)), contract(M(3))]),
            summary("S2", 24, contracts=[contract(M(4), "complete", giver="Red Wind Linehaul", reward=15000),
                                         contract(M(5), "abandoned", ended=at(25)), dict(a)]),
            summary("S3", 72, world=0, contracts=[
                contract(M(6), "complete", giver="Bright Star", ended=at(72), reward=5000.5),
                contract(M(7), "withdrawn", giver="Bright Star", ended=at(72), reward=-5)]),
            summary("S4", 120, contracts=[
                contract(M(8), "complete", giver="Red Wind Linehaul", ended=at(120), reward=10000),
                contract(M(9), "complete", giver="Bright Star", ended=at(120), reward=float("nan")),
                contract(M(10), "complete", giver="Alpha Corp", ended=at(120), reward=1000)]),
            summary("S5", 144, contracts=[
                contract(M(11), "complete", giver="Zeta Corp", ended=at(144), reward=2000),
                contract(None, "complete", giver="Alpha Corp", ended=at(144)),
                contract(M(12), "ended", ended=at(144), reward=99)]),
            summary("S6", 192, contracts=[contract(M(13), "complete", ended=at(192), reward=7000),
                                          contract(M(14), "complete", ended=at(169), reward=7000)])]

    # Worked by hand over `six()`, the window NOW - 7 days to NOW: completed M1 (once, though in two
    # summaries), M4 (its summary's end, no end of its own), M6, M8, M9, M10, M11, the row with no id
    # = 8; failed M2; abandoned M5; withdrawn M7; M3 active, M12 "ended" (no end status), M13 and
    # M14 (8 days, and 7 days and an hour) out. Completed by giver: Red Wind 2, Bright Star 2, Alpha
    # Corp 2, Covalex 1, Zeta 1 -> the four, a tie A to Z. Pay 20000 + 15000 + 5000.5 + 10000 + 1000
    # + 2000 = 53000.5 (the negative and the NaN figures are no pay).
    HAND = {"completed": 8, "failed": 1, "abandoned": 1, "withdrawn": 1,
            "by_giver": [["Alpha Corp", 2], ["Bright Star", 2], ["Red Wind Linehaul", 2], ["Covalex Shipping", 1]],
            "pay": 53000.5}

    def test_up_r25_the_history_over_six_summaries_equals_the_hand_figures(self):
        for reached, skipped, at_least in ((True, 0, False), (False, 0, True), (True, 1, True)):
            out = ledger.build(self.six(), NOW, reached_back=reached, skipped=skipped)["history"]
            self.assertEqual(out, dict(self.HAND, at_least=at_least), (reached, skipped))
        self.assertIsNone(ledger.build([summary("S1", 1, contracts=[contract(M(1))])], NOW)["history"])
        self.assertIsNone(ledger.build(self.six()[:2], NOW + 30 * 86400)["history"], "all older than 7 days")

    def test_up_r25_history_now_adds_the_current_sessions_own_ended_contracts(self):
        hint = ledger.build(self.six(), NOW, reached_back=True)
        state = types.SimpleNamespace(contracts={
            M(20): {"mission_id": M(20), "status": "complete", "ended": NOW - 60, "giver_name": "Covalex Shipping",
                    "reward": 3000, "giver": None},
            M(21): {"mission_id": M(21), "status": "failed", "ended": NOW - 30, "giver_name": None, "reward": None},
            M(22): {"mission_id": M(22), "status": "active", "ended": None, "giver_name": "Zeta Corp"},
            M(23): {"mission_id": M(23), "status": "complete", "ended": NOW - 9 * 86400, "giver_name": "Zeta Corp"}})
        out = ledger.history_now(hint, state, NOW)
        self.assertEqual(out, {"completed": 9, "failed": 2, "abandoned": 1, "withdrawn": 1,
                               "by_giver": [["Alpha Corp", 2], ["Bright Star", 2], ["Covalex Shipping", 2],
                                            ["Red Wind Linehaul", 2]], "pay": 56000.5, "at_least": False})
        self.assertEqual(ledger.history_now(hint, state)["completed"], 10, "with no now, every end of the session")
        self.assertEqual(ledger.history_now(None, state, NOW)["at_least"], True, "no ledger: at least")
        self.assertIsNone(ledger.history_now(ledger.empty(), types.SimpleNamespace(contracts={}), NOW))

    def test_bought_and_ships(self):
        bought = {"commodity": "Titanium", "resource": "Titanium", "scu": 64.0, "price": 454400.0, "per_scu": 7100.0,
                  "at": {"code": "Example_Code", "name": "Example Mining Outpost", "place": "Example Mining Outpost"},
                  "t": at(2.5)}
        sms = [summary("S3", 0.5, world=0, bought=dict(bought, commodity="Gold"),
                       ships=[ship(GOLEM_ID, "Drake Golem", "DRAK_Golem", "seat_left", 0.6)]),
               summary("S2", 2, bought=bought, ships=[
                   ship(GOLEM_ID, "Drake Golem", "DRAK_Golem", "quantum_target", 2.2),
                   ship(OX_ID, "Drake Golem OX", "DRAK_Golem_OX", "vehicle_destroyed", 2.1),
                   ship("1003", "Anvil Liberator", "ANVL_Liberator", "seat_left", 1.5, own=False)]),
               summary("S1", 30, ships=[ship(str(1100 + n), "Ship %d" % n, "CLS_%d" % n, "ship_retrieved", 30 + n)
                                        for n in range(8)])]
        out = ledger.build(sms, NOW)
        self.assertEqual(out["bought"], {"commodity": "Titanium", "scu": 64.0, "price": 454400.0,
                                         "place": "Example Mining Outpost", "t": at(2.5)}, "the newest world summary's")
        self.assertEqual(out["ships"][:3], [
            {"ship": "Drake Golem", "class": "DRAK_Golem", "event": "seat_left", "place": "Example Station",
             "t": at(0.6), "state": "seen"},
            {"ship": "Drake Golem OX", "class": "DRAK_Golem_OX", "event": "vehicle_destroyed",
             "place": "Example Station", "t": at(2.1), "state": "destroyed"},
            {"ship": "Ship 0", "class": "CLS_0", "event": "ship_retrieved", "place": "Example Station",
             "t": at(30), "state": "retrieved"}])
        self.assertEqual(len(out["ships"]), 6, "at most 6, the newest first; a ship not the user's never")

    def test_never_raises_on_any_json_value_and_every_text_is_cleaned_and_cut(self):
        deep = []
        for _ in range(10000):
            deep = [deep]
        hostile = [None, [], "x", 5, 1.5, True, [1, "a", None], {"contracts": "x"}, {"ships": {}},
                   {"contracts": [1, "a", None, [], {"title": 5, "accepted": "nope", "objectives": {"done": True}}]},
                   {"contracts": deep, "end": deep, "world_entries": deep}, {"contracts": [{"mission_id": deep}]},
                   {"world_entries": 10 ** 30, "end": "9" * 10000, "bought": {"commodity": 5}},
                   {"contracts": [contract(M(1), reward=float("inf")), contract("0000-0000"),
                                  contract("x" * 41), contract("has space")], "world_entries": 1, "end": at(1)},
                   {"ships": [{"own": True, "last": {"event": 5, "t": at(1)}}, {"own": 1, "last": {}}]}]
        for value in (hostile, None, "x", {"a": 1}, deep):
            out = ledger.build(value, NOW, dismissed=deep, reached_back="yes", skipped=deep)
            self.assertEqual(set(out), {"carried", "history", "bought", "ships", "lots"})
            json.dumps(out, allow_nan=False)
        self.assertEqual(ledger.build(hostile, NOW)["carried"]["rows"][0]["id"], M(1), "only the real mission id")
        sneaky = summary("S2", 1, contracts=[contract(M(1), title="Ha‮ul\x07" + "z" * 500, giver="Co\x1bvalex")])
        row = ledger.build([sneaky], NOW)["carried"]["rows"][0]
        self.assertEqual((row["title"][:4], len(row["title"]), row["giver"]), ("Haul", 120, "Covalex"))
        self.assertEqual(ledger.build([ledger.digest(s) for s in self.six()], NOW, reached_back=True),
                         ledger.build(self.six(), NOW, reached_back=True), "a digest reads as its summary")

    def test_review_an_end_after_now_no_pay_a_bad_count_and_kept_digests(self):
        """Review of FW5, survivors L08, L26, L32, and the digests the service keeps."""
        later = summary("S1", 1, contracts=[contract(M(1), "complete", ended=at(-1)),
                                            contract(M(2), "failed", ended=at(2))])
        out = ledger.build([later], NOW)["history"]
        self.assertEqual((out["completed"], out["failed"]), (0, 1), "an end later than now is not counted")
        self.assertIsNone(out["pay"], "no counted contract has a pay figure: null, not 0")
        bad = summary("S2", 1, contracts=[contract(M(3), objectives=(0, 2, 0)), contract(M(4))])
        bad["contracts"][0]["objectives"]["open"] = "2"
        bad["contracts"][1]["objectives"]["done"] = -1
        self.assertIsNone(ledger.build([bad], NOW)["carried"], "a count that is not a whole number: no row")
        ds = [ledger.digest(sm) for sm in self.six()]
        self.assertEqual(ledger.build(ds, NOW, reached_back=True, digested=True),
                         ledger.build(self.six(), NOW, reached_back=True))
        self.assertEqual(ledger.carried_candidates(ds, NOW, digested=True), [M(3)])

    def test_ruling_f4_an_award_below_0_is_no_award_and_0_is_a_real_figure(self):
        """The lead's ruling F4 (after review T429 of TR1), in the tally itself: a logged award below
        0 adds nothing to the history's pay and alone leaves it null; an award of 0 is counted (pay 0,
        not null). `digest` already drops a figure below 0 (`_amount`), so a negative reaches the
        tally only in a list taken as it is (`digested`) or straight: both are tried."""
        tally = ledger._Tally()
        tally.add("complete", "Covalex Shipping", -5.0)
        self.assertIsNone(tally.out(True)["pay"], "a negative award alone: no pay figure")
        tally.add("complete", "Covalex Shipping", 1000.0)
        self.assertEqual(tally.out(True)["pay"], 1000.0, "a negative award does not lower the pay")
        zero = ledger._Tally()
        zero.add("complete", "Covalex Shipping", 0.0)
        self.assertEqual(zero.out(True)["pay"], 0.0)
        ds = [ledger.digest(summary("S1", 1, contracts=[
            contract(M(1), "complete", ended=at(2), reward=2000), contract(M(2), "complete", ended=at(2))]))]
        ds[0]["contracts"][1]["reward"] = -500.0
        out = ledger.build(ds, NOW, reached_back=True, digested=True)["history"]
        self.assertEqual((out["completed"], out["pay"]), (2, 2000.0), "counted as completed, no pay")
        ds[0]["contracts"][0]["reward"] = None
        self.assertIsNone(ledger.build(ds, NOW, digested=True)["history"]["pay"])
        for zeros in ([summary("S1", 1, contracts=[contract(M(1), "complete", ended=at(2), reward=0)])],
                      [ledger.digest(summary("S1", 1, contracts=[contract(M(1), "complete", ended=at(2),
                                                                         reward=0)]))]):
            out = ledger.build(zeros, NOW)["history"]
            self.assertEqual(out["pay"], 0.0, "an award of 0 is a real figure: pay 0, not null")
            self.assertIsNotNone(out["pay"])
        state = types.SimpleNamespace(contracts={
            M(30): {"mission_id": M(30), "status": "complete", "ended": NOW - 60, "giver_name": None, "reward": 0},
            M(31): {"mission_id": M(31), "status": "complete", "ended": NOW - 60, "giver_name": None,
                    "reward": -40}})
        self.assertEqual(ledger.history_now(None, state, NOW)["pay"], 0.0, "the session's own: 0 counted, -40 not")

    def test_mission_key(self):
        for good in (M(1), "pickup-1"):
            self.assertEqual(ledger.mission_key(good), good)
        for bad in (None, 5, "", "0000-0000", "x" * 41, "a b", "a‮b", ["x"]):
            self.assertIsNone(ledger.mission_key(bad), bad)


class Walk(unittest.TestCase):
    def test_up_r26_unreadable_and_large_files_are_skipped_and_counted(self):
        with lib.TempDir() as d:
            world = summary("S2", 2, contracts=[contract(M(1))])
            write_summaries(d, world)
            (d / "2026-12-05T11-00-00Z_x.json").write_text("not json", encoding="utf-8")
            (d / "2026-12-05T10-59-00Z_x.json").write_text("[1, 2]", encoding="utf-8")
            (d / "2026-12-05T10-58-00Z_x.json").write_text('{"contracts": 5}', encoding="utf-8")
            (d / "2026-12-05T10-57-00Z_x.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
            (d / "2026-12-05T10-56-00Z_x.json").write_text(json.dumps(dict(world, pad="z" * (1 << 20))),
                                                           encoding="utf-8")
            (d / "2026-12-05T10-55-00Z_x.json").write_text(json.dumps(summary("S0", 1.1)), encoding="utf-8")
            digests, reached, skipped, opened = service.ledger_walk(
                d, None, NOW, linked=lambda p: p.name.startswith("2026-12-05T10-55"))
        self.assertEqual((skipped, opened, reached), (6, 7, False), "five damaged, one behind a link")
        self.assertEqual([x["session"] for x in digests], ["S2"])

    def test_up_r26_the_walk_stops_after_the_first_old_summary_and_at_200_files(self):
        with lib.TempDir() as d:
            write_summaries(d, summary("S3", 1), summary("S2", 7 * 24 + 1), summary("S1", 8 * 24),
                            summary("S0", 9 * 24))
            seen = []
            real = service._read_ledger_summary
            with mock.patch.object(service, "_read_ledger_summary", side_effect=lambda p: seen.append(p.name) or real(p)):
                digests, reached, skipped, opened = service.ledger_walk(d, None, NOW)
            self.assertEqual(([x["session"] for x in digests], reached, opened), (["S3", "S2"], True, 2))
            self.assertEqual(len(seen), 2, "no file opened after the first summary older than 7 days")
        with lib.TempDir() as d:
            write_summaries(d, *[summary("S%03d" % n, n / 100.0) for n in range(250)])
            seen = []
            with mock.patch.object(service, "_read_ledger_summary", side_effect=lambda p: seen.append(p.name) or real(p)):
                digests, reached, skipped, opened = service.ledger_walk(d, None, NOW)
            self.assertEqual((len(seen), opened, len(digests), reached), (200, 200, 200, False))
            self.assertEqual(digests[0]["session"], "S000", "newest first")

    def test_a_folder_behind_a_link_is_not_read(self):
        """Review of FW5, survivor S29."""
        with lib.TempDir() as d:
            write_summaries(d, summary("S1", 1, contracts=[contract(M(1))]))
            self.assertEqual(service.ledger_walk(d, None, NOW, linked=lambda p: Path(p) == Path(d)), ([], False, 0, 0))
            self.assertEqual(len(service.ledger_walk(d, None, NOW, linked=lambda p: False)[0]), 1)

    def test_the_current_session_is_left_out_and_a_queued_summary_is_read(self):
        with lib.TempDir() as d:
            write_summaries(d, summary("CUR", 0.1), summary("S1", 3, contracts=[contract(M(1))]))
            queued = summary("S2", 1, contracts=[contract(M(2))])
            write_summaries(d, dict(queued, contracts=[]))       # an older write of the same session
            digests, _, skipped, _ = service.ledger_walk(d, "CUR", NOW, pending=[queued, summary("CUR", 0.1)])
        self.assertEqual(([x["session"] for x in digests], skipped), (["S2", "S1"], 0))
        self.assertEqual([c["mission_id"] for c in digests[0]["contracts"]], [M(2)], "the queued one, not the file")


class Tracker(unittest.TestCase):
    def test_the_user_block_reads_tracker_with_bounds(self):
        ids = [M(n) for n in range(35)]
        raw = {"tracker": {"dismissed": ["0000", 5, "x" * 41, M(1)] + ids, "other": 1}}
        out, left_out = service.user_block_from_file(raw)
        # valid, in order: M1, M0, (M1 doubled), M2 .. M34: 35 ids, the last 30 kept = M5 .. M34
        self.assertEqual(out["tracker"], {"dismissed": [M(n) for n in range(5, 35)]})
        self.assertEqual(len(left_out), 3, left_out)
        self.assertEqual(service.user_block_from_file({"tracker": "x"})[0], {})
        self.assertEqual(service.user_block_from_file({"tracker": {"dismissed": "x"}})[0], {"tracker": {"dismissed": []}})

    def test_a_huge_list_is_read_fast_by_its_tail(self):
        """Review of FW5, F-A: a list of any length is read in about the same time (a bounded tail)."""
        ids = [M(n) for n in range(60000)]
        t0 = time.perf_counter()
        out, left_out = service.user_block_from_file({"tracker": {"dismissed": ["0000"] + ids + [M(59999), "0000"]}})
        self.assertLess(time.perf_counter() - t0, 0.5)
        self.assertEqual(out["tracker"]["dismissed"], ids[-30:], "the newest 30, the double and the bad id left out")
        # Only the last 120 entries are looked at: the first "0000" is before them, so it is counted
        # with the ids over 30, not as a bad id.
        self.assertEqual(left_out, ["2 dismissed contract id(s) that were not mission ids, or doubled",
                                    "59971 dismissed contract id(s) over 30"])

    def test_the_mission_id_shape_rule(self):
        """Review of FW5, survivor S12: bad ids the cap of 30 does not cut."""
        bad = ["0000-0000", "a b", "x" * 41, "a\u202eb", "", 5, None]
        out, left_out = service.user_block_from_file({"tracker": {"dismissed": bad[:2] + [M(1)] + bad[2:]}})
        self.assertEqual(out["tracker"], {"dismissed": [M(1)]})
        self.assertEqual(left_out, ["7 dismissed contract id(s) that were not mission ids, or doubled"])

    def test_dismissed_never_holds_31_and_the_oldest_goes_first(self):
        user = {}
        for n in range(31):
            user = service.apply_user_op(user, ("tracker_dismiss", M(n)))
        self.assertEqual(user["tracker"]["dismissed"], [M(n) for n in range(1, 31)])
        user = service.apply_user_op(user, ("tracker_dismiss", M(5)))
        self.assertEqual(user["tracker"]["dismissed"][-1], M(5), "dismissed again: the newest")
        self.assertEqual(len(user["tracker"]["dismissed"]), 30)
        user = service.apply_user_op(user, ("tracker_prune", [M(5), M(7)]))
        self.assertEqual(user["tracker"]["dismissed"], [M(7), M(5)])


class InService(tw.WiringCase):
    PIN = {"mission": M(1), "at": "2026-11-26T23:00:00.000Z", "at_event": "2026-11-26T23:00:00.000Z"}

    def seed(self, *sms, pin=True, tracker=None, now=None):
        write_summaries(self.inst.data / "sessions", *sms)
        user = {"picks": {"ores": [], "pin": self.PIN}} if pin else {}
        if tracker is not None:
            user["tracker"] = tracker
        service.write_json(self.inst.data / "state.json", {"schema": 1, "user": user, "state": {}})

    def carried(self, now, *mids, hours=1):
        return summary("PREV", hours, now=now, contracts=[contract(m) for m in mids])

    def test_up_r6_a_waiting_pin_stands_again_when_the_log_names_it(self):
        now = time.time()
        self.seed(self.carried(now, M(1), M(2)))
        svc = self.started(tw.MINING_CUT)
        sid = svc.reader.state.session["id"]
        self.assertEqual((svc.board_hints["carried_ids"], svc.board_hints["carried_for"]), ([M(1), M(2)], sid))
        self.assertEqual(svc.board_hints["carried_ids"],
                         [r["id"] for r in svc.board_hints["ledger"]["carried"]["rows"]], "the carried ids are the ledger's carried rows")
        pin = tw.board(svc)["picks"]["pin"]
        self.assertEqual((pin["waiting"], pin["dropped"]), (True, False))
        self.assertNotIn(M(1), json.dumps(tw.board(svc)["picks"].get("contracts")), "never among the held")
        tw.hold(svc, mid=M(1))
        svc._board_next_ms = 0
        svc.tick()
        pin = tw.board(svc)["picks"]["pin"]
        self.assertEqual((pin["waiting"], pin["dropped"]), (False, False), "held: it stands")
        self.assertEqual([r["id"] for r in service.ledgerlib.carried_now(svc.board_hints["ledger"], svc.reader.state)],
                         [M(2)], "gone from carried_now once the state holds it")
        self.assertEqual(svc.user_data["picks"]["pin"]["mission"], M(1))
        svc.close()

    def test_up_r6_a_dismissed_pin_is_dropped_and_removed(self):
        now = time.time()
        self.seed(self.carried(now, M(1)))
        svc = self.started(tw.MINING_CUT)
        self.assertEqual(svc._api_contracts_dismiss(tw.Req({"mission": M(2)})), (400, {"error": "no such carried contract"}))
        self.assertEqual(svc._api_contracts_dismiss(tw.Req({"mission": M(1)}))[0], 200)
        self.assertEqual((svc.user_data["tracker"], svc.board_hints["carried_ids"]), ({"dismissed": [M(1)]}, []))
        svc._board_next_ms = 0
        svc.tick()
        self.assertNotIn("pin", svc.user_data["picks"], "dropped: removed")
        self.assertIn("the pinned contract is dropped", svc.paths.log.read_text(encoding="utf-8"))
        svc.close()
        self.assertEqual(self.saved_user()["tracker"], {"dismissed": [M(1)]})

    def test_up_r6_the_race_a_board_before_the_walk_keeps_the_pin(self):
        """With the game running, the first turn builds before its walk; and a new session's first
        board is built before the walk for it. Neither marks the pin, and the service keeps it."""
        now = time.time()
        self.seed(self.carried(now, M(1)))
        self.inst.write_log(tw.MINING_CUT)
        svc = self.make(running=True)
        seen = []
        real = service.ledger_walk

        def spy(*a, **kw):
            seen.append(((svc.board or {}).get("picks", {}).get("pin"), "pin" in svc.user_data.get("picks", {})))
            return real(*a, **kw)
        with mock.patch.object(service, "ledger_walk", side_effect=spy):
            svc.start_reading()
            self.drain(svc)
        self.assertEqual(seen[0][1], True)
        self.assertEqual((seen[0][0]["waiting"], seen[0][0]["dropped"]), (False, False), "built before the walk")
        self.assertTrue(tw.board(svc)["picks"]["pin"]["waiting"], "after it")
        with svc._lock:                                     # a new session's first event, before its walk
            svc.reader.state.session["id"] = "Build(1) new session"
            svc._board_next_ms = 0
            svc._update_board(svc.clock.now())
        pin = svc.board["picks"]["pin"]
        self.assertEqual((pin["waiting"], pin["dropped"], "pin" in svc.user_data["picks"]), (False, False, True))
        svc.tick()                                          # the walk for it
        self.assertEqual(svc.board_hints["carried_for"], "Build(1) new session")
        self.assertTrue(tw.board(svc)["picks"]["pin"]["waiting"])
        svc.close()

    def test_up_r6_the_race_with_a_log_that_has_no_line_yet(self):
        """A board built while the state has no session id (None) and no walk is done keeps the pin:
        `carried_for` starts as False, which no session id is (None would match)."""
        now = time.time()
        self.seed(self.carried(now, M(1)))
        self.inst.write_log(b"")
        svc = self.make(running=True)
        seen = []
        real = service.ledger_walk

        def spy(*a, **kw):
            seen.append(((svc.board or {}).get("picks", {}).get("pin"), "pin" in svc.user_data.get("picks", {})))
            return real(*a, **kw)
        with mock.patch.object(service, "ledger_walk", side_effect=spy):
            svc.start_reading()
            svc.tick()
        self.assertIsNone(svc.reader.state.session["id"])
        self.assertTrue(svc.board_hints["caught_up"])
        self.assertEqual((seen[0][0]["waiting"], seen[0][0]["dropped"], seen[0][1]), (False, False, True))
        self.assertIsNone(svc.board_hints["carried_for"], "then walked for the session None")
        svc.close()

    def test_with_no_game_the_first_board_is_built_after_the_walk(self):
        now = time.time()
        self.seed(self.carried(now, M(1)))
        self.inst.write_log(tw.MINING_CUT)
        svc = self.make(running=False)
        svc.start_reading()
        self.assertEqual(svc.board_builds, 1)
        self.assertTrue(svc.board["picks"]["pin"]["waiting"], "the first board already has the carried row")
        builds = svc.board_builds
        svc.tick()
        self.assertEqual(svc.board_builds, builds, "and no second build for the ledger")
        svc.close()

    def test_the_walk_for_a_new_session_reads_the_session_before_it(self):
        """A held contract at the end of session B is carried in session C, though B's summary write
        failed (it waits in `_pending`): the walk takes the queued summary."""
        clock = Clock(parse_time("2026-11-26T23:30:00Z"))
        self.seed(pin=False)
        svc = self.started(tw.MINING_CUT, clock=clock)
        self.assertEqual(svc.reader.state.session["spawns"], 1, "B reached the world")
        tw.hold(svc, mid=M(7))
        b_sid = svc.reader.state.session["id"]
        with mock.patch.object(svc, "write_summary", side_effect=OSError("held")):
            self.inst.write_log(lib.sample_bytes("courier.log"))
            self.drain(svc)
        self.assertNotEqual(svc.reader.state.session["id"], b_sid, "a new session")
        self.assertEqual(len(svc._pending), 1, "B's summary is not written")
        self.assertEqual(svc.board_hints["carried_ids"], [M(7)])
        self.assertEqual(svc.board_hints["carried_for"], svc.reader.state.session["id"])
        svc.close()

    def test_a_change_from_the_page_during_the_walk_neither_marks_nor_drops_the_pin(self):
        """Review of FW5, mutant S18: `carried_for` names the new session only once its walk is taken.
        Pinned in session B on a held contract; C starts; a change from the page arrives while C's walk
        runs (the walk is outside the lock): its board must not judge the pin against B's walk."""
        clock = Clock(parse_time("2026-11-26T23:30:00Z"))
        self.seed(pin=False)
        svc = self.started(tw.MINING_CUT, clock=clock)
        tw.hold(svc, mid=M(1))
        self.assertEqual(svc._api_picks_pin(tw.Req({"mission": M(1)}))[0], 200)
        self.assertEqual(svc.board_hints["carried_ids"], [], "B's walk carries nothing")
        log = lib.sample_bytes("courier.log")
        self.inst.write_log(log[:log.index(b"\n", 3000) + 1])     # session C, read in one turn
        seen = []
        real = service.ledger_walk

        def spy(*a, **kw):
            seen.append(svc._busy_since)
            self.assertEqual(svc._api_view(tw.Req({"view": "reference"}))[0], 200)
            seen.append(svc.board["picks"]["pin"])
            return real(*a, **kw)
        with mock.patch.object(service, "ledger_walk", side_effect=spy):
            self.drain(svc)
        self.assertEqual(seen[0], None, "not catching up: the change built a board")
        self.assertIsNotNone(seen[1], "the board built during the walk still has the pin")
        self.assertEqual((seen[1]["waiting"], seen[1]["dropped"]), (False, False), "built during the walk")
        self.assertIn("pin", svc.user_data["picks"], "kept")
        self.assertEqual(svc.board_hints["carried_ids"], [M(1)], "C's walk carries B's held contract")
        self.assertTrue(tw.board(svc)["picks"]["pin"]["waiting"])
        svc.close()

    def test_a_state_json_read_late_works_the_hints_out_with_its_dismissed_ids(self):
        """Review of FW5, survivor S21."""
        now = time.time()
        write_summaries(self.inst.data / "sessions", self.carried(now, M(1), M(2)))
        folder = self.inst.data / "state.json"
        folder.mkdir(parents=True)
        svc = self.started(tw.MINING_CUT, state_save_seconds=2.0)
        self.assertFalse(svc._user_loaded)
        self.assertEqual(svc.board_hints["carried_ids"], [M(1), M(2)])
        folder.rmdir()
        service.write_json(folder, {"schema": 1, "user": {"tracker": {"dismissed": [M(1), M(9)]}}, "state": {}})
        svc._next_user_try = 0.0
        svc.tick()
        self.assertTrue(svc._user_loaded)
        self.assertEqual(svc.board_hints["carried_ids"], [M(2)], "the file's dismissed id is left out")
        self.assertEqual(svc.user_data["tracker"], {"dismissed": [M(1)]}, "and an id that is no carried row goes")
        svc.close()

    def test_the_route_refuses_a_row_the_state_holds_and_answers_503_while_catching_up(self):
        """Review of FW5, survivors S14 and S22."""
        now = time.time()
        self.seed(self.carried(now, M(1), M(2)), pin=False)
        svc = self.started(tw.MINING_CUT)
        tw.hold(svc, mid=M(1))
        self.assertEqual([r["id"] for r in svc.board_hints["ledger"]["carried"]["rows"]], [M(1), M(2)])
        self.assertEqual(svc._api_contracts_dismiss(tw.Req({"mission": M(1)})),
                         (400, {"error": "no such carried contract"}), "held now: not carried")
        before = json.dumps(svc.user_data)
        svc._busy_since = 1.0                              # catching up on a large log
        self.assertEqual(svc._api_contracts_dismiss(tw.Req({"mission": M(2)}))[0], 503)
        self.assertEqual(json.dumps(svc.user_data), before, "a refusal changes nothing")
        svc._busy_since = None
        self.assertEqual(svc._api_contracts_dismiss(tw.Req({"mission": M(2)}))[0], 200)
        svc.close()

    def test_10_11_the_newest_summary_unreadable(self):
        now = time.time()
        world = summary("W1", 2, now=now, contracts=[contract(M(1)), contract(M(3), "complete", ended=at(2.5, now))])
        self.seed(world, summary("OLD", 8 * 24 + 1, now=now), pin=False)
        (self.inst.data / "sessions" / ("%s_x.json" % iso(now - 1800)[:19].replace(":", "-"))).write_text(
            "{damaged", encoding="utf-8")
        svc = self.started(tw.MINING_CUT)
        led = svc.board_hints["ledger"]
        self.assertEqual(([r["id"] for r in led["carried"]["rows"]], led["history"]["at_least"]), ([M(1)], True))
        self.assertEqual(svc.paths.log.read_text(encoding="utf-8").count("the ledger passed over 1 session"), 1)
        svc.close()

    def test_up_r26_a_changed_ledger_is_in_the_next_message_and_dismissed_ids_are_pruned(self):
        now = time.time()
        self.seed(self.carried(now, M(1), M(2), hours=3), pin=False, tracker={"dismissed": [M(2), M(9)]})
        svc = self.started(tw.MINING_CUT)
        self.assertEqual(svc.user_data["tracker"], {"dismissed": [M(2)]}, "an id that is no carried row goes")
        self.assertEqual(svc.board_hints["carried_ids"], [M(1)])
        write_summaries(self.inst.data / "sessions", summary("PREV2", 1, now=now, contracts=[contract(M(5))]))
        builds, events = svc.board_builds, svc.reader.state.session["events"]
        svc._ledger_session = object()                       # as at a session start: walked again
        with mock.patch.object(service.boardlib, "build", wraps=service.boardlib.build) as spy:
            self.assertTrue(svc.tick(), "the walk's turn asks for the next turn at once")
            self.assertFalse(svc.tick(), "which builds and sends")
        self.assertEqual((svc.board_builds, svc.reader.state.session["events"]), (builds + 1, events))
        self.assertEqual(spy.call_args.kwargs["hints"]["carried_ids"], [M(5)])
        self.assertEqual(svc.user_data["tracker"], {"dismissed": []}, "the rows changed: pruned")
        svc.close()

    def test_up_r24_the_route_has_every_check_and_a_refusal_changes_nothing(self):
        now = time.time()
        self.seed(self.carried(now, M(1)), pin=False)
        self.inst.write_log(tw.MINING_CUT)
        svc = self.make(running=True)
        t, out = run_in_thread(svc)
        path = "/api/contracts/dismiss"
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            port, token = run["port"], run["token"]
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
            self.assertTrue(h.wait_until(lambda: svc._first_read_done and svc.board_hints["carried_ids"], 5))
            self.assertTrue(h.wait_until(lambda: tw.state_bytes(svc) is not None, 10), "the first save")
            before, saved = json.dumps(svc.user_data), tw.state_bytes(svc)
            post = lambda body, tok=token, origin=None: tw.PicksRoutes.post(self, port, path, body, tok, origin)
            good = {"mission": M(1)}
            self.assertEqual(post(good, "")[0], 403)
            self.assertEqual(post(good, token + "x")[0], 403)
            self.assertEqual(post(good, origin="http://evil.example")[0], 403)
            self.assertEqual(post(json.dumps({"x": "z" * (65 * 1024)}).encode())[0], 413)
            status, _, raw = post(('{"mission": "%s", "mission": "%s"}' % (M(1), M(1))).encode())
            self.assertEqual((status, json.loads(raw)["error"]), (400, "a field is named twice"))
            for bad, reason in (({"mission": M(1), "x": 1}, "unexpected field"), ({}, "missing field"),
                                ({"mission": None}, "no such carried contract"),
                                ({"mission": "y" * 10000}, "no such carried contract"),
                                ({"mission": M(2)}, "no such carried contract")):
                status, _, raw = post(bad)
                self.assertEqual(status, 400, bad if len(json.dumps(bad)) < 200 else "long")
                self.assertIn(reason, json.loads(raw)["error"])
            self.assertEqual((json.dumps(svc.user_data), tw.state_bytes(svc)), (before, saved), "nothing changed")
            status, _, raw = post(good)
            self.assertEqual(status, 200, raw)
            self.assertEqual(svc.board_hints["carried_ids"], [])
            self.assertTrue(h.wait_until(lambda: (self.saved_user() or {}).get("tracker") == {"dismissed": [M(1)]}, 5))
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)


class NoRuleSeesIt(unittest.TestCase):
    def test_up_r24_no_chosen_view_changes_with_or_without_the_ledger(self):
        """rules.choose takes no hints at all; and every sample state's board chooses the same view
        with a ledger full of carried rows (every view a contract can name) as without one."""
        self.assertNotIn("hints", rules.choose.__code__.co_varnames[:rules.choose.__code__.co_argcount])
        rows = [contract(M(n), kind=k, view=v) for n, (k, v) in enumerate(
            (("hauling", "cargo"), ("bounty", "combat"), ("mercenary", "onfoot"), ("delivery", "travel")))]
        for name in ("run_a.log", "courier.log", "built_bounty.log", "built_hauling.log", "built_onfoot.log",
                     "ship_death.log"):
            reader, _ = timeline.run(lib.sample_path(name), lib.NAMES)
            st = reader.state
            now = (st.session["last_t"] or NOW) + 60
            led = ledger.build([summary("PREV", 1, now=now, contracts=rows)], now)
            base = {"caught_up": True, "carried_for": st.session["id"]}
            views = [boardlib.build(st, now=now, hints=dict(base, ledger=led, carried_ids=[r["id"] for r in
                                                                               led["carried"]["rows"]]))["view"],
                     boardlib.build(st, now=now, hints=dict(base, ledger=None, carried_ids=[]))["view"]]
            self.assertEqual(len(led["carried"]["rows"]), 4)
            self.assertEqual(views[0], views[1], name)


BERYL = "93c8b7df-d6ac-4b4f-a115-b0e3afc238b8"     # the reference table's Beryl (game data)
GOLD_ID = "e0000101-0000-4000-8000-000000000101"   # an invented resource id


def lot_block(hours, scu=62.0, left=None, cls="DRAK_Golem_OX", res=BERYL):
    """A summary's `hold` lot (plan T964 H-L1), invented."""
    t = NOW - hours * 3600
    return {"id": holdlib.lot_id(t, res, "%d.000000 cSCU" % (scu * 100)), "t": iso(t), "resource": res,
            "commodity": "Beryl", "scu": scu, "left": scu if left is None else left, "left_sure": True,
            "paid": 620000.0, "per_scu": 10000.0, "place": "Levski", "auto": True,
            "ship": {"class": cls} if cls else None, "sales": []}


def hold_sale(hours, scu=62.0, sure=True, cls="DRAK_Golem_OX", res=BERYL):
    return {"t": at(hours), "resource": res, "scu": scu, "sure": sure, "ship": {"class": cls} if cls else None}


def hold_summary(session, end_hours, lots=(), sales=(), lost=(), world=1):
    sm = summary(session, end_hours, world=world)
    sm["hold"] = {"lots": list(lots), "sales": list(sales), "lost": list(lost)}
    return sm


class CarriedLots(unittest.TestCase):
    """Plan T964 H-L2 (stage SW2b): the ledger hint's `lots`, from the summaries' `hold` blocks."""

    def test_p13_a_lot_carried_across_a_session_with_no_trade_and_ended_by_a_later_sale(self):
        bought = hold_summary("S1", 30, lots=[lot_block(31)])
        for nothing in (summary("S2", 20), hold_summary("S2", 20)):
            lots = ledger.build([nothing, bought], NOW)["lots"]
            self.assertEqual(lots, [dict(lot_block(31), session="earlier")], "carried, marked, a ship by class only")
            self.assertNotIn("id", lots[0]["ship"])
            sold = hold_summary("S3", 10, sales=[hold_sale(11)])
            self.assertEqual(ledger.build([sold, nothing, bought], NOW)["lots"], [], "sold in a later session")
        part = hold_summary("S3", 10, sales=[hold_sale(11, scu=30.0, sure=False)])
        lot = ledger.build([part, bought], NOW)["lots"][0]
        self.assertEqual((lot["left"], lot["left_sure"], lot["sales"]),
                         (32.0, False, [{"t": at(11), "scu": 30.0, "sure": False}]))
        before = hold_summary("S3", 10, sales=[hold_sale(32)])
        self.assertEqual(len(ledger.build([before, bought], NOW)["lots"]), 1, "a sale before the buy takes nothing")
        other = hold_summary("S3", 10, sales=[hold_sale(11, res=GOLD_ID)])
        self.assertEqual(len(ledger.build([other, bought], NOW)["lots"]), 1, "another resource takes nothing")

    def test_p13_a_later_summarys_lost_ship_of_the_lots_class_ends_it(self):
        bought = hold_summary("S1", 30, lots=[lot_block(31)])
        lost = hold_summary("S3", 10, lost=[{"class": "DRAK_Golem_OX", "t": at(11)}])
        self.assertEqual(ledger.build([lost, summary("S2", 20), bought], NOW)["lots"], [])
        other = hold_summary("S3", 10, lost=[{"class": "ANVL_C8R_Pisces_Rescue", "t": at(11)}])
        self.assertEqual(len(ledger.build([other, bought], NOW)["lots"]), 1, "another class: still carried")
        own = hold_summary("S1", 30, lots=[lot_block(31)], lost=[{"class": "DRAK_Golem_OX", "t": at(30.5)}])
        self.assertEqual(len(ledger.build([own], NOW)["lots"]), 1,
                         "a summary's own losses met its own lots by vehicle id in that session")

    def test_a_buy_8_days_old_is_not_carried_and_old_or_no_world_summaries_give_none(self):
        old = hold_summary("S1", 6.9 * 24, lots=[lot_block(8 * 24)])
        self.assertEqual(ledger.build([old], NOW)["lots"], [])
        fresh = hold_summary("S1", 5.9 * 24, lots=[lot_block(6 * 24)])
        self.assertEqual(len(ledger.build([fresh], NOW)["lots"]), 1)
        self.assertEqual(ledger.build([hold_summary("S1", 7 * 24 + 1, lots=[lot_block(7 * 24 + 0.5)])], NOW)["lots"], [])
        self.assertEqual(ledger.build([hold_summary("S1", 1, lots=[lot_block(2)], world=0)], NOW)["lots"], [])
        self.assertEqual(ledger.build([fresh], "now")["lots"], [], "no clock: none")

    def test_a_damaged_hold_gives_nothing_and_breaks_nothing(self):
        deep = []
        for _ in range(10000):
            deep = [deep]
        good = lot_block(5)
        for value in ("x", 5, None, [], deep, {"lots": 5, "sales": "x", "lost": {}},
                      {"lots": [None, "x", deep, dict(good, id="h123"), dict(good, scu="62"), dict(good, t="nope"),
                                dict(good, resource="Beryl Ore!"), dict(good, left=float("nan"))],
                       "sales": [None, dict(hold_sale(4), t="nope"), dict(hold_sale(4), resource=5), dict(hold_sale(4), scu=-1)], "lost": [{"class": 5, "t": at(4)}]}):
            sm = hold_summary("S1", 2)
            sm["hold"] = value
            d = ledger.digest(sm)
            self.assertIn(d["hold"], (None, {"lots": [], "sales": [], "lost": []}), type(value).__name__)
            out = ledger.build([sm], NOW)
            self.assertEqual(out["lots"], [])
            json.dumps(out, allow_nan=False)
        sm = hold_summary("S1", 2, lots=[good, dict(good, commodity="Be\x1bryl" + "y" * 500, id=None)])
        self.assertEqual(ledger.digest(sm)["hold"]["lots"], [good], "a lot without its id is left out")
        self.assertEqual(ledger.digest(ledger.digest(sm)), ledger.digest(sm), "a digest reads as its summary")
        sm["hold"]["sales"] = [dict(hold_sale(4), scu=float("inf"))]
        self.assertEqual(ledger.digest(sm)["hold"]["sales"][0]["scu"], None, "an amount that cannot be read: kept, not sure")
        self.assertFalse(ledger.digest(sm)["hold"]["sales"][0]["sure"])


class SummaryHold(unittest.TestCase):
    """Plan T964 H-L1: the summary's `hold` block, written from a state, read back by `ledger.digest` unchanged."""

    def test_one_open_lot_and_one_unmatched_sale(self):
        t0 = parse_time("2026-12-17T02:00:00Z")

        def stamp(s):
            return "<%s>" % iso(t0 + s)
        lines = ['%s BackupNameAttachment=" Build(13220821) 16 Dec 26 (18 00 00)"  -- used by backup system' % stamp(0),
                 "%s FileVersion: 4.10.201.48085" % stamp(0),
                 '%s [CSessionManager::RequestFrontEnd] Started - RequestFrontEndReason="ProcessBootRequest"!' % stamp(1),
                 "%s [CSessionManager::OnClientSpawned] Spawned!" % stamp(2),
                 "%s [Notice] <CEntityComponentCommodityUIProvider::SendCommodityBuyRequest> Sending "
                 "SShopCommodityBuyRequest - playerId[900000000003] shopId[900000000008] "
                 "shopName[SCShop_Levski_CargoOffice_Commodities] kioskId[900000000009] price[620000.000000] "
                 "shopPricePerCentiSCU[100.000000] resourceGUID[%s] autoLoading[1] quantity[6200.000000 cSCU] "
                 "Cargo Box Data: boxSize[2.000000] | unitAmount[31] [Team_CoreGameplayFeatures][Shops][UI]"
                 % (stamp(10.123), BERYL),
                 "%s [Notice] <CEntityComponentCommodityUIProvider::SendCommoditySellRequest> Sending "
                 "SShopCommoditySellRequest - playerId[900000000003] shopId[900000000002] "
                 "shopName[SCShop_CommEx_TDD_NewBabbage] kioskId[900000000003] amount[80000.000000] "
                 "resourceGUID[%s] autoLoading[0] quantity[8] transactionMode[ResourceContainer] "
                 "Cargo Box Data:  [boxSize[8] | unitAmount[1]] [Team_CoreGameplayFeatures][Shops][UI]"
                 % (stamp(20), GOLD_ID)]
        with lib.TempDir() as d:
            p = d / "Game.log"
            p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            st = pipeline.read_whole(p, lib.NAMES).state
        st.lost = [{"vehicle_id": "1003", "class": "DRAK_Golem_OX", "t": t0 + 30}]
        b, s = st.trade
        sm = build_summary(st)
        json.dumps(sm, allow_nan=False)
        self.assertEqual(sm["hold"], {
            "lots": [{"id": holdlib.lot_id(b["t"], BERYL, b["quantity"]), "t": iso(t0 + 10.123), "resource": BERYL,
                      "commodity": "Beryl", "scu": 62.0, "left": 62.0, "left_sure": True, "paid": 620000.0,
                      "per_scu": 10000.0, "place": st.shop_info(b)["place_name"], "auto": b.get("auto"),
                      "ship": None, "sales": []}],
            "sales": [{"t": iso(t0 + 20), "resource": GOLD_ID, "scu": 8.0,
                       "sure": s.get("scu_verified") is True or s.get("boxes_scu") == 8.0, "ship": None}],
            "lost": [{"class": "DRAK_Golem_OX", "t": iso(t0 + 30)}]})
        self.assertEqual(sm["hold"]["lots"][0]["id"], holdlib.lot_id(sm["trade"][0]["t"], sm["trade"][0]["item"],
                                                                     sm["trade"][0]["quantity"]),
                         "the summary's trade row gives the lot's id again (H-H2)")
        self.assertEqual(ledger.digest(sm)["hold"], sm["hold"], "the digest gives the block back unchanged")
        st.lost = [{"vehicle_id": "1003", "class": "DRAK_Golem_OX", "t": t0 + 30}] * 50
        self.assertEqual(len(build_summary(st)["hold"]["lost"]), holdlib.MAX_LOST_IN, "bounded")
        del st.lost
        self.assertEqual(build_summary(st)["hold"]["lost"], [], "a state without `lost` (before SW2a) gives none")


if __name__ == "__main__":
    unittest.main()
