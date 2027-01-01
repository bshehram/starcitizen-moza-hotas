"""Stage FW4: the state's new events and facts, the four alerts and
the summaries' new fields.

Every line here is built by hand from the game's line shapes and its own notice
texts, with invented ids. The `<EndMission>` line prints the user's handle and player id: here and
in samples/built_pushes.log they are the placeholders `<handle>` and `<n>` only,
which `NothingPrivate` checks.
"""
import calendar
import json
import re
import time
import unittest
from dataclasses import fields
from pathlib import Path

import scdash_testlib as lib
from scdash import alerts, events as E, pipeline, service
from scdash.refdata import RefData
from scdash.state import ACCEPT_BURST_S
from scdash.summary import build_summary

T0 = calendar.timegm(time.strptime("2026-11-29T02:00:00", "%Y-%m-%dT%H:%M:%S"))
MID = "a0000001-0000-4000-8000-000000000001"
OTHER = "b0000002-0000-4000-8000-000000000002"
OBJ = "pickup_a0000011-0000-4000-8000-000000000011_0"
TITLE = "Example Courier Run"
ME = "900000000003"
NOWHERE = "00000000-0000-0000-0000-000000000000"
GOLD = "e0000101-0000-4000-8000-000000000101"
IRON = "e0000102-0000-4000-8000-000000000102"
HERE = Path(__file__).resolve()


def stamp(s):
    whole = int(s)
    return "<%s.%03dZ>" % (time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(T0 + whole)),
                           int(round((s - whole) * 1000)))


HEAD = ['%s BackupNameAttachment=" Build(13220821) 28 Nov 26 (18 00 00)"  -- used by backup system' % stamp(0),
        "%s FileVersion: 4.10.201.48085" % stamp(0),
        '%s [CSessionManager::RequestFrontEnd] Started - RequestFrontEndReason="ProcessBootRequest"!' % stamp(1),
        "%s [CSessionManager::OnClientSpawned] Spawned!" % stamp(2)]


def notice(s, text, mid=NOWHERE, oid=""):
    return ('%s [Notice] <SHUDEvent_OnNotification> Added notification "%s: " [10] to queue. New queue size: 1, '
            "MissionId: [%s], ObjectiveId: [%s] [Team_CoreGameplayFeatures][Missions][Comms]" % (stamp(s), text, mid, oid))


def accept(s, mid=MID):
    return notice(s, "Contract Accepted:  %s" % TITLE, mid)


def objective(s, kind="New Objective", text="Collect Example Parcel from Example Station", mid=MID, oid=OBJ):
    return notice(s, "%s: %s" % (kind, text), mid, oid)


def push(s, state, mid=MID, oid=OBJ, flags="ShowInLog|ShowProgress|"):
    return ("%s [Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id %s - "
            "objective_id %s - state %s - created 0 - flags=%s [Team_GameServices][Missions]" % (stamp(s), mid, oid, state, flags))


def ended_push(s, state="MISSION_STATE_COMPLETED", mid=MID):
    return ("%s [Notice] <MissionEnded> Received MissionEnded push message for: mission_id %s - mission_state %s "
            "[Team_GameServices][Missions]" % (stamp(s), mid, state))


def character(s=3):
    return ("%s [Notice] <AccountLoginCharacterStatus_Character> Character: createdAt 1 - updatedAt 2 - geid %s - accountId <n> "
            "- name <handle> - state STATE_CURRENT [Team_GameServices][Login]" % (stamp(s), ME))


def player_left(s, mid=MID, player=ME):
    return ("%s [Notice] <PlayerLeft> Received PlayerLeft push message for: mission_id %s - player_id %s "
            "[Team_GameServices][Missions]" % (stamp(s), mid, player))


def end_mission(s, mid=MID, how="Complete", reason="Mission Ended"):
    return ("%s [Notice] <EndMission> Ending mission for player. MissionId[%s] Player[<handle>] PlayerId[<n>] "
            "CompletionType[%s] Reason[%s] [Team_MissionFeatures][Missions]" % (stamp(s), mid, how, reason))


def complete_notice(s, mid=MID):
    return notice(s, "Contract Complete:  %s" % TITLE, mid)


def buy(s, rid, price=54900, cscu=3000):
    return ("%s [Notice] <CEntityComponentCommodityUIProvider::SendCommodityBuyRequest> Sending SShopCommodityBuyRequest - "
            "playerId[900000000003] shopId[900000000008] shopName[SCShop_CommEx_TDD_NewBabbage] kioskId[900000000009] "
            "price[%d.000000] shopPricePerCentiSCU[18.300000] resourceGUID[%s] autoLoading[1] quantity[%d.000000 cSCU] "
            "Cargo Box Data: boxSize[8.000000] | unitAmount[3] [Team_CoreGameplayFeatures][Shops][UI]" % (stamp(s), price, rid, cscu))


def sell(s, rid, amount=60000, qty=30):
    return ("%s [Notice] <CEntityComponentCommodityUIProvider::SendCommoditySellRequest> Sending SShopCommoditySellRequest - "
            "playerId[900000000003] shopId[900000000002] shopName[SCShop_CommEx_TDD_NewBabbage] kioskId[900000000003] "
            "amount[%d.000000] resourceGUID[%s] autoLoading[0] quantity[%d] transactionMode[ResourceContainer] "
            "Cargo Box Data:  [boxSize[2] | unitAmount[1]] [Team_CoreGameplayFeatures][Shops][UI]" % (stamp(s), amount, rid, qty))


def result(s, word="Success"):
    return ("%s [Notice] <CEntityComponentShoppingProvider::RmShopFlowResponse> Shop Flow Response - "
            "playerId[900000000003] result[%s] [Team_CoreGameplayFeatures][Shops][UI]" % (stamp(s), word))


def read(*lines, head=True):
    with lib.TempDir() as d:
        p = d / "Game.log"
        p.write_text("\n".join((HEAD if head else []) + list(lines)) + "\n", encoding="utf-8", newline="\n")
        return pipeline.read_whole(p, lib.NAMES).state


def contract(st, mid=MID):
    return st.contracts.get(mid)


def feed_texts(st):
    return [x["text"] for x in st.feed]


class TheTwoEvents(unittest.TestCase):
    """The two push lines as the game prints them become the two events, nothing more."""

    def parse(self, line):
        p = E.EventParser()
        p.begin(HEAD[0][27:])
        raw = line.encode("utf-8")
        p.lines([raw], [0])
        p.flush()
        return p.take()

    def test_objective_push_fields(self):
        evs = self.parse(push(10, "MISSION_OBJECTIVE_STATE_INPROGRESS", flags="Hidden|HiddenInUI|SilentUpdates|"))
        self.assertEqual(len(evs), 1)
        ev = evs[0]
        self.assertEqual(ev.kind, "objective_upserted")
        self.assertEqual((ev.mission_id, ev.objective_id, ev.state, ev.flags),
                         (MID, OBJ, "MISSION_OBJECTIVE_STATE_INPROGRESS", ("Hidden", "HiddenInUI", "SilentUpdates")))
        self.assertEqual({f.name for f in fields(ev)}, {"session", "offset", "t", "mission_id", "objective_id",
                                                        "state", "flags", "created"})
        self.assertEqual([self.parse(line.replace("created 0", x))[0].created for line in [push(10, "MISSION_OBJECTIVE_STATE_INPROGRESS")]
                          for x in ("created 0", "created 1", "created x")], [False, True, None])

    def test_flags_bounded(self):
        many = "|".join("Flag%02d" % i for i in range(12)) + "|" + "X" * 70 + "||"
        ev = self.parse(push(10, "MISSION_OBJECTIVE_STATE_INPROGRESS", flags=many))[0]
        self.assertEqual(len(ev.flags), 8)
        many = "X" * 70 + "|Short|"
        ev = self.parse(push(10, "MISSION_OBJECTIVE_STATE_INPROGRESS", flags=many))[0]
        self.assertEqual(ev.flags, ("X" * 40, "Short"))

    def test_mission_push_fields(self):
        ev = self.parse(ended_push(10))[0]
        self.assertEqual(ev.kind, "mission_ended_push")
        self.assertEqual((ev.mission_id, ev.state), (MID, "MISSION_STATE_COMPLETED"))
        self.assertEqual({f.name for f in fields(ev)}, {"session", "offset", "t", "mission_id", "state"})

    def test_registered(self):
        self.assertIs(E.TAG_HANDLERS["ObjectiveUpserted"], E._h_objective_push)
        self.assertIs(E.TAG_HANDLERS["MissionEnded"], E._h_mission_push)
        self.assertIs(E.EVENT_TYPES["objective_upserted"], E.ObjectiveUpserted)
        self.assertIs(E.EVENT_TYPES["mission_ended_push"], E.MissionEndedPush)
        self.assertIs(E.EVENT_TYPES["mission_ended"], E.MissionEnded)      # <EndMission>, as before
        ev = self.parse(push(10, "MISSION_OBJECTIVE_STATE_COMPLETED"))[0]
        self.assertEqual(E.event_from_dict(json.loads(json.dumps(ev.to_dict()))), ev)

    def test_a_line_that_does_not_fit_is_unreadable(self):
        bad = ("%s [Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission %s"
               " [Team_GameServices][Missions]" % (stamp(10), MID))
        badm = ("%s [Notice] <MissionEnded> Received MissionEnded push message for: mission_id %s - state X"
                " [Team_GameServices][Missions]" % (stamp(11), MID))
        st = read(accept(5), bad, badm)
        self.assertEqual(st.session["unreadable"], 2)
        self.assertEqual(contract(st)["pushes"], {"in_progress": 0, "completed": 0})


class WhatThePushesDo(unittest.TestCase):
    """A test per line shape the state reads."""

    def test_in_progress_counts_and_touches_nothing(self):
        before = read(accept(5), objective(5))
        st = read(accept(5), objective(5), push(200, "MISSION_OBJECTIVE_STATE_INPROGRESS"),
                  push(201, "MISSION_OBJECTIVE_STATE_INPROGRESS"),
                  push(202, "MISSION_OBJECTIVE_STATE_INPROGRESS", oid="phase_a0000012-0000-4000-8000-000000000012"))
        c, b = contract(st), contract(before)
        self.assertEqual(c["pushes"], {"in_progress": 2, "completed": 0})       # distinct ids
        for k in ("touched", "status", "objective", "worked_t", "ended"):
            self.assertEqual(c[k], b[k], k)
        self.assertEqual(c["objectives"], b["objectives"])
        self.assertEqual(feed_texts(st), feed_texts(before))

    def test_completed_completes_the_objective_once(self):
        st = read(accept(5), objective(5), push(300, "MISSION_OBJECTIVE_STATE_COMPLETED"))
        c = contract(st)
        o = c["objectives"][0]
        self.assertEqual((o["state"], o["done"]), ("complete", T0 + 300))
        self.assertEqual(c["touched"], T0 + 300)
        self.assertEqual(c["pushes"], {"in_progress": 0, "completed": 1})
        self.assertEqual(build_summary(st)["contracts"][0]["objectives"], {"done": 1, "open": 0, "failed": 0})
        # a notice that completed it before: the done time and count stay as they were
        st = read(accept(5), objective(5), objective(250, "Objective Complete"),
                  push(300, "MISSION_OBJECTIVE_STATE_COMPLETED"))
        o = contract(st)["objectives"][0]
        self.assertEqual((o["state"], o["done"]), ("complete", T0 + 250))
        self.assertEqual(build_summary(st)["contracts"][0]["objectives"], {"done": 1, "open": 0, "failed": 0})
        # the push for an objective no notice named: counted, nothing drawn
        st = read(accept(5), objective(5), push(300, "MISSION_OBJECTIVE_STATE_COMPLETED", oid="hidden_x"))
        self.assertEqual(contract(st)["objectives"][0]["state"], "active")
        self.assertEqual(contract(st)["pushes"]["completed"], 1)

    def test_a_completed_push_keeps_the_current_objective(self):
        # Ruling L5 (review T338): a haul, pickup then drop-off, the drop-off completed by a push:
        # `objective` stays the drop-off's words (no recompute by list order).
        pick = "pickup_a0000011-0000-4000-8000-000000000011_0"
        drop = "dropoff_a0000014-0000-4000-8000-000000000014_0"
        st = read(accept(5), objective(5, text="Collect Example Parcel from Example Station", oid=pick),
                  objective(6, text="Deliver Example Parcel to Example City", oid=drop),
                  push(300, "MISSION_OBJECTIVE_STATE_COMPLETED", oid=drop))
        c = contract(st)
        self.assertEqual(c["objective"], "Deliver Example Parcel to Example City")
        self.assertEqual([o["state"] for o in c["objectives"]], ["active", "complete"])

    def test_a_completed_push_keeps_the_current_objective_drop_off_listed_first(self):
        # Review M53 (T338): as a real haul lists them, the drop-off first; the pickup completed by a
        # push and its notice, then the drop-off by a push. `objective` stays the drop-off's words; a
        # recompute to the last listed objective (the pickup) is caught here.
        pick = "pickup_a0000011-0000-4000-8000-000000000011_0"
        drop = "dropoff_a0000014-0000-4000-8000-000000000014_0"
        st = read(accept(5), objective(5, text="Deliver Example Parcel to Example City", oid=drop),
                  objective(5, text="Collect Example Parcel from Example Station", oid=pick),
                  push(100, "MISSION_OBJECTIVE_STATE_COMPLETED", oid=pick),
                  objective(100.01, "Objective Complete", text="Collect Example Parcel from Example Station", oid=pick),
                  push(200, "MISSION_OBJECTIVE_STATE_COMPLETED", oid=drop))
        c = contract(st)
        self.assertEqual([o["text"] for o in c["objectives"]],
                         ["Deliver Example Parcel to Example City", "Collect Example Parcel from Example Station"])
        self.assertEqual([o["state"] for o in c["objectives"]], ["complete", "complete"])
        self.assertEqual(c["objective"], "Deliver Example Parcel to Example City")

    def test_a_failed_objective_stays_failed(self):
        st = read(accept(5), objective(5), objective(100, "Objective Failed"),
                  push(300, "MISSION_OBJECTIVE_STATE_COMPLETED"))
        o = contract(st)["objectives"][0]
        self.assertEqual((o["state"], o["done"]), ("failed", T0 + 100))

    def test_unknown_states_reset_with_a_new_session(self):
        st = read(accept(5), push(10, "WORD_EXAMPLE"),
                  '%s BackupNameAttachment=" Build(13220821) 29 Nov 26 (18 00 00)"  -- used by backup system' % stamp(100))
        self.assertEqual(st.unknown_states, {})
        self.assertEqual(st.session["pushes_unheld"], 0)

    def test_the_objective_id_bound(self):
        st = read(accept(5), push(10, "MISSION_OBJECTIVE_STATE_INPROGRESS", oid="x" * 200))
        self.assertEqual((contract(st)["pushes"]["in_progress"], st.session["unreadable"]), (1, 0))
        st = read(accept(5), push(10, "MISSION_OBJECTIVE_STATE_INPROGRESS", oid="x" * 201))
        self.assertEqual((contract(st)["pushes"]["in_progress"], st.session["unreadable"]), (0, 1))

    def test_an_unknown_objective_word_changes_no_contract(self):
        before = read(accept(5), objective(5))
        st = read(accept(5), objective(5), push(300, "MISSION_OBJECTIVE_STATE_FAILED_EXAMPLE"),
                  push(301, "MISSION_OBJECTIVE_STATE_FAILED_EXAMPLE"))
        self.assertEqual(st.unknown_states, {"MISSION_OBJECTIVE_STATE_FAILED_EXAMPLE": 2})
        c, b = contract(st), contract(before)
        self.assertEqual({k: v for k, v in c.items() if not k.startswith("_")},
                         {k: v for k, v in b.items() if not k.startswith("_")})

    def test_an_unknown_mission_word_ends_nothing(self):
        st = read(accept(5), objective(5), ended_push(300, "MISSION_STATE_ABANDONED_EXAMPLE"))
        c = contract(st)
        self.assertEqual((c["status"], c["ended"]), ("active", None))
        self.assertEqual(st.unknown_states, {"MISSION_STATE_ABANDONED_EXAMPLE": 1})
        self.assertEqual(st.to_dict()["unknown_states"], {"MISSION_STATE_ABANDONED_EXAMPLE": 1})

    def test_unknown_words_are_bounded(self):
        lines = [accept(5)] + [push(10 + i, "WORD_%02d" % i) for i in range(25)] + [push(40, "WORD_00")]
        st = read(*lines)
        self.assertEqual(len(st.unknown_states), 20)
        self.assertNotIn("WORD_22", st.unknown_states)
        self.assertEqual(st.unknown_states["WORD_00"], 2)        # a word held is still counted
        st = read(accept(5), push(40, "W" * 70))
        self.assertEqual(st.unknown_states, {"W" * 64: 1})       # cut to 64 characters
        st = read(accept(5), push(40, "W" * 100))                # past the pattern's 80: unreadable
        self.assertEqual((st.unknown_states, st.session["unreadable"]), ({}, 1))

    def test_a_push_for_a_mission_not_held_opens_nothing(self):
        st = read(accept(5), push(10, "MISSION_OBJECTIVE_STATE_COMPLETED", mid=OTHER),
                  push(11, "MISSION_OBJECTIVE_STATE_INPROGRESS", mid=OTHER), ended_push(12, mid=OTHER))
        self.assertNotIn(OTHER, st.contracts)
        self.assertEqual(list(st.contracts), [MID])
        self.assertEqual(st.session["pushes_unheld"], 3)
        self.assertEqual(st.to_dict()["session"]["pushes_unheld"], 3)

    def test_push_ids_are_bounded_and_never_output(self):
        lines = [accept(5)] + [push(10 + i, "MISSION_OBJECTIVE_STATE_INPROGRESS", oid="id_%03d" % i) for i in range(70)]
        st = read(*lines)
        c = contract(st)
        self.assertEqual(len(c["_push_ids"]["in_progress"]), 64)
        self.assertEqual(c["pushes"]["in_progress"], 64)
        out = st.to_dict()["contracts"][0]
        self.assertNotIn("_push_ids", out)
        self.assertEqual(out["pushes"], {"in_progress": 64, "completed": 0})
        json.dumps(st.to_dict())

    def test_end_mission_rows_as_today(self):
        st = read(accept(5), end_mission(300, how="Abandon", reason="Player left"))
        self.assertEqual((contract(st)["status"], contract(st)["end_reason"]), ("abandoned", "Player left"))
        st = read(accept(5), end_mission(300))
        self.assertEqual(contract(st)["status"], "complete")


class OneEndInAnyOrder(unittest.TestCase):
    """The push, the <EndMission> line and the notice, in each order, end the
    contract once, with the first line's time, and announce once."""

    ENDS = {"push": ended_push, "end": end_mission, "notice": complete_notice}

    def run_order(self, order, titled=True):
        lines = [accept(5)] if titled else [objective(5)]
        lines += [self.ENDS[k](300 + i) for i, k in enumerate(order)]
        return read(*lines)

    def test_each_order(self):
        for order in (("push", "end", "notice"), ("push", "notice", "end"), ("end", "push", "notice"),
                      ("end", "notice", "push"), ("notice", "push", "end"), ("notice", "end", "push")):
            with self.subTest(order=order):
                st = self.run_order(order)
                c = contract(st)
                self.assertEqual((c["status"], c["ended"]), ("complete", T0 + 300))
                texts = feed_texts(st)
                self.assertEqual(sum(1 for t in texts if t.startswith(("Contract complete", "Contract ended"))), 1, texts)
                self.assertEqual(c["end_reason"], "Mission Ended")

    def test_a_contract_from_an_earlier_launch(self):
        # No accept and no title: the push's line is the one announcement of the end; the
        # <EndMission> line after it says nothing again.
        for order in (("push", "end"), ("end", "push")):
            with self.subTest(order=order):
                st = self.run_order(order, titled=False)
                c = contract(st)
                self.assertEqual((c["status"], c["ended"]), ("complete", T0 + 300))
                self.assertEqual(sum(1 for t in feed_texts(st) if t.startswith("Contract ended")), 1)

    def test_a_push_after_an_abandon_changes_nothing(self):
        st = read(accept(5), end_mission(300, how="Abandon", reason="Player left"), ended_push(301))
        c = contract(st)
        self.assertEqual((c["status"], c["ended"]), ("abandoned", T0 + 300))


class TheUserLeftAMission(unittest.TestCase):
    """`<PlayerLeft>`: a job left behind with the server gets no other line, and stayed held (Dec 31, 2026)."""

    def ended(self, st):
        c = contract(st)
        return c["status"], c["ended"], sum(t.startswith("Contract abandoned") for t in feed_texts(st))

    def test_it_ends_the_contract_and_says_so_once(self):
        st = read(character(), accept(5), player_left(300))
        self.assertEqual(self.ended(st), ("abandoned", T0 + 300, 1))
        self.assertNotIn(ME, json.dumps([st.to_dict(), build_summary(st, True)]))

    def test_a_dropped_job_is_said_once_in_either_order(self):
        drop = end_mission(300, how="Abandon", reason="Player left")
        for lines in ((player_left(300), drop), (drop, player_left(300))):
            st = read(character(), accept(5), *lines)
            self.assertEqual(self.ended(st), ("abandoned", T0 + 300, 1))
            self.assertEqual(contract(st)["end_reason"], "Player left")

    def test_what_it_does_not_end(self):
        self.assertEqual(contract(read(character(), accept(5), player_left(300, player="900000000099")))["status"], "active")
        self.assertEqual(contract(read(accept(5), player_left(300)))["status"], "active")   # no id read
        self.assertEqual(contract(read(character(), accept(5), end_mission(300), player_left(301)))["status"], "complete")
        self.assertIsNone(contract(read(character(), player_left(300))))

    def test_the_same_job_taken_again_is_held(self):
        again = MID[:-1] + ("0" if MID[-1] != "0" else "1")
        st = read(character(), accept(5), player_left(300), accept(400, mid=again))
        self.assertEqual((contract(st)["status"], contract(st, again)["status"]), ("abandoned", "active"))

    def test_another_shape_is_unreadable(self):
        st = read(character(), accept(5), player_left(300).replace("player_id", "player"))
        self.assertEqual((st.session["unreadable"], contract(st)["status"]), (1, "active"))


class Worked(unittest.TestCase):
    """`worked_t`, and the accept's burst at 59 and 60 s."""

    def test_each_objective_notice_sets_it(self):
        for kind in ("New Objective", "Objective Complete", "Objective Failed", "Objective Withdrawn"):
            with self.subTest(kind=kind):
                st = read(accept(5), objective(100, kind))
                self.assertEqual(contract(st)["worked_t"], T0 + 100)

    def test_a_completed_push_sets_it_an_in_progress_one_does_not(self):
        st = read(accept(5), push(100, "MISSION_OBJECTIVE_STATE_INPROGRESS"))
        self.assertIsNone(contract(st)["worked_t"])
        st = read(accept(5), push(100, "MISSION_OBJECTIVE_STATE_COMPLETED"))
        self.assertEqual(contract(st)["worked_t"], T0 + 100)

    def test_the_burst_edge(self):
        self.assertEqual(ACCEPT_BURST_S, 60.0)
        st = read(accept(5), objective(5 + 59))
        self.assertIsNone(contract(st)["worked_t"])
        st = read(accept(5), objective(5 + 60))
        self.assertEqual(contract(st)["worked_t"], T0 + 65)
        st = read(accept(5), push(5 + 59, "MISSION_OBJECTIVE_STATE_COMPLETED"))
        self.assertIsNone(contract(st)["worked_t"])

    def test_no_accept_no_burst(self):
        st = read(objective(5))
        self.assertEqual(contract(st)["worked_t"], T0 + 5)

    def test_output(self):
        st = read(accept(5), objective(100))
        self.assertEqual(st.to_dict()["contracts"][0]["worked_t"], "2026-11-29T02:01:40.000Z")
        self.assertEqual(build_summary(st)["contracts"][0]["worked"], "2026-11-29T02:01:40.000Z")


class Bought(unittest.TestCase):
    """`state.bought`, set by a successful commodity buy (ruling U7)."""

    def test_set_kept_cleared(self):
        st = read(buy(10, GOLD), result(10.4))
        b = st.bought
        self.assertEqual((b["resource"], b["price"], b["scu"], b["per_scu"], b["t"]), (GOLD, 54900.0, 30.0, 1830.0, T0 + 10))
        self.assertEqual(set(b), {"commodity", "resource", "scu", "price", "per_scu", "at", "t"})
        st = read(buy(10, GOLD), result(10.4), sell(20, IRON), result(20.4))
        self.assertEqual(st.bought["resource"], GOLD)                   # a sale of another commodity
        st = read(buy(10, GOLD), result(10.4), sell(20, GOLD), result(20.4))
        self.assertIsNone(st.bought)                                    # the same resource sold
        self.assertIsNone(st.to_dict()["bought"])

    def test_a_refused_sale_does_not_clear_it(self):
        st = read(buy(10, GOLD), result(10.4), sell(20, GOLD), result(20.4, "Failure"))
        self.assertEqual(st.bought["resource"], GOLD)

    def test_a_refused_buy(self):
        st = read(buy(10, GOLD), result(10.4, "Failure"))
        self.assertIsNone(st.bought)
        st = read(buy(5, IRON), result(5.4), buy(10, GOLD), result(10.4, "Failure"))
        self.assertEqual(st.bought["resource"], IRON)

    def test_two_open_buys_the_newer(self):
        st = read(buy(10, IRON), result(10.4), buy(20, GOLD), result(20.4))
        self.assertEqual(st.bought["resource"], GOLD)
        st = read(buy(10, IRON), result(10.4), buy(20, GOLD), result(20.4), sell(30, GOLD), result(30.4))
        self.assertEqual(st.bought["resource"], IRON)

    def test_a_new_session_clears_it(self):
        lines = [buy(10, GOLD), result(10.4),
                 '%s BackupNameAttachment=" Build(13220821) 29 Nov 26 (18 00 00)"  -- used by backup system' % stamp(100)]
        st = read(*lines)
        self.assertIsNone(st.bought)

    def test_output(self):
        st = read(buy(10, GOLD), result(10.4))
        self.assertEqual(st.to_dict()["bought"]["t"], "2026-11-29T02:00:10.000Z")
        sm = build_summary(st)
        self.assertEqual(sm["bought"]["t"], "2026-11-29T02:00:10.000Z")
        self.assertEqual(sm["bought"]["resource"], GOLD)
        self.assertIsNone(sm["bought"]["at"])
        # with a place: its code worded by the summary's place() (M39, review T338)
        st.bought = dict(st.bought, at="Example_Place_Code")
        at = build_summary(st)["bought"]["at"]
        self.assertEqual(at, {"code": "Example_Place_Code", "name": st.place_word("Example_Place_Code"),
                              "place": st.names.place("Example_Place_Code")})
        self.assertEqual(st.to_dict()["bought"]["at"], "Example_Place_Code")


class TheFourAlerts(unittest.TestCase):
    """Each notice raises its alert for its lifetime from the event's own time."""

    CASES = (("Cargo Transfer Complete", "cargo_transfer_complete", alerts.OK, "Cargo", 120),
             ("Cargo Transfer Interrupted: Loading Area Obstruction", "cargo_obstruction", alerts.WARN, "Cargo", 120),
             ("Cargo Repossessed: Failure to Collect", "cargo_repossessed", alerts.WARN, "Cargo", 600),
             ("Entering Hostile Territory - Caution Advised", "hostile_territory", alerts.WARN, "Attention", 120))

    def test_each(self):
        for text, kind, level, label, life in self.CASES:
            with self.subTest(kind=kind):
                st = read(notice(100, text))
                self.assertEqual([n["kind"] for n in st.notable], [kind])
                out, _ = alerts.build_alerts(st, T0 + 101, True)
                mine = [a for a in out if a["id"].startswith(kind + ":")]
                self.assertEqual(len(mine), 1, out)
                a = mine[0]
                self.assertEqual((a["level"], a["kind"], a["do"]), (level, label, None))
                self.assertEqual(a["until_ms"] - a["t_ms"], life * 1000)
                self.assertEqual(a["t_ms"], (T0 + 100) * 1000)
                gone, _ = alerts.build_alerts(st, T0 + 100 + life + 1, True)
                self.assertFalse([a for a in gone if a["id"].startswith(kind + ":")])
                # a state rebuilt from the log later than that raises none
                later = read(notice(100, text), notice(100 + life + 1, "Example Notice Afterwards"))
                gone, _ = alerts.build_alerts(later, T0 + 100 + life + 1, True)
                self.assertFalse([a for a in gone if a["id"].startswith(kind + ":")])

    def test_what_raises_nothing(self):
        for text in ("Leaving Hostile Territory", "Assigned Loading Area Revoked: Failure to Report",
                     "Cargo Transfer Interrupted:  Vehicle Movement", "Cargo Transfer Resumed"):
            with self.subTest(text=text):
                st = read(notice(100, text))
                self.assertEqual(st.notable, [])
        st = read(notice(100, "Leaving Hostile Territory"))
        self.assertIn("Leaving Hostile Territory", feed_texts(st))

    def test_the_events(self):
        p = E.EventParser()
        p.begin(HEAD[0][27:])
        for i, text in enumerate(("Cargo Transfer Complete", "Cargo Transfer Interrupted: Loading Area Obstruction",
                                  "Cargo Repossessed: Failure to Collect", "Entering Hostile Territory - Caution Advised",
                                  "Leaving Hostile Territory", "Assigned Loading Area Revoked")):
            p.lines([notice(100 + i, text).encode("utf-8")], [i * 1000])
        p.flush()
        evs = p.take()
        self.assertEqual([(e.kind, getattr(e, "what", getattr(e, "entered", None))) for e in evs],
                         [("cargo_deck", "transfer_complete"), ("cargo_deck", "obstruction"),
                          ("cargo_deck", "repossessed"), ("hostile_territory", True),
                          ("hostile_territory", False), ("notice", None)])


class TheSummary(unittest.TestCase):
    """Every new key, and an older summary without them still read by last_seen."""

    def built(self):
        return pipeline.read_whole(lib.sample_path("built_pushes.log"), lib.NAMES).state

    def test_every_key(self):
        st = self.built()
        sm = build_summary(st, True)
        self.assertEqual(sm["schema"], 1)
        c = sm["contracts"][0]
        for k in ("objectives", "pushes", "worked"):
            self.assertIn(k, c)
        self.assertEqual(c["pushes"], {"in_progress": 2, "completed": 1})
        self.assertEqual(c["objectives"], {"done": 1, "open": 0, "failed": 0})
        self.assertEqual(sm["unknown_states"], {"MISSION_OBJECTIVE_STATE_EXAMPLE": 1, "MISSION_STATE_EXAMPLE": 1})
        self.assertEqual(sm["pushes_unheld"], 1)
        self.assertEqual(sm["bought"]["resource"], "d5506a24-5729-4354-81fb-0959173357c4")
        json.dumps(sm)

    def test_ship_rows(self):
        line = ("%s [Notice] <Vehicle Control Flow> CVehicleMovementBase::ClearDriver: Local client node [900000000003] "
                "releasing control token for 'DRAK_Golem_900000000020' [900000000020] [Team_VehicleFeatures][Vehicle]")
        st = read(line % stamp(100))
        sm = build_summary(st, True)
        row = next(r for r in sm["ships"] if r["vehicle_id"] == "900000000020")
        self.assertEqual(row["own"], True)
        self.assertEqual(row["last"]["event"], "seat_left")
        self.assertEqual(row["last"]["t"], "2026-11-29T02:01:40.000Z")
        self.assertIn("place", row["last"])
        v = st.to_dict()["vehicles"]["900000000020"]
        self.assertEqual((v["own"], v["last"]["t"]), (True, "2026-11-29T02:01:40.000Z"))
        self.assertIsNone(row["last"]["place"])                # at no place
        # at a place: its code is kept, and the summary words it
        p = E.EventParser()
        p.begin(HEAD[0][27:])
        p.lines([(line % stamp(200)).encode("utf-8")], [99999])
        p.flush()
        ev = p.take()[0]
        st.location = {"code": "Example_Place_Code", "left": None, "how": None, "t": None, "docked": False}
        st.apply(ev)
        self.assertEqual(st.vehicles["900000000020"]["last"]["at"], "Example_Place_Code")
        row = next(r for r in build_summary(st, True)["ships"] if r["vehicle_id"] == "900000000020")
        self.assertEqual(row["last"]["place"]["code"], "Example_Place_Code")

    def test_objective_counts_by_state(self):
        st = read(accept(5), objective(100, oid="o1", text="Example One"),
                  objective(101, oid="o2", text="Example Two"), objective(102, oid="o3", text="Example Three"),
                  objective(103, oid="o4", text="Example Four"), objective(200, "Objective Complete", oid="o1", text="Example One"),
                  objective(201, "Objective Failed", oid="o2", text="Example Two"),
                  objective(202, "Objective Withdrawn", oid="o3", text="Example Three"),
                  objective(203, "Objective Failed", oid="o5", text="Example Five"))
        self.assertEqual(build_summary(st)["contracts"][0]["objectives"], {"done": 1, "open": 1, "failed": 2})

    def test_an_older_summary_is_read(self):
        sm = build_summary(self.built(), True)
        old = json.loads(json.dumps(sm))
        for k in ("unknown_states", "pushes_unheld", "bought"):
            del old[k]
        for c in old["contracts"]:
            for k in ("objectives", "pushes", "worked"):
                del c[k]
        for r in old["ships"]:
            del r["own"], r["last"]
        with lib.TempDir() as d:
            (d / "2026-11-28T02-00-00Z_13220821.json").write_text(json.dumps(old), encoding="utf-8")
            (d / "2026-11-29T02-00-00Z_13220821.json").write_text(json.dumps(sm), encoding="utf-8")
            _hint, skipped = service.last_seen(d, None, lib.NAMES, RefData())
            self.assertEqual(skipped, 0)
            (d / "2026-11-29T02-00-00Z_13220821.json").unlink()            # the older one alone
            _hint, skipped = service.last_seen(d, None, lib.NAMES, RefData())
            self.assertEqual(skipped, 0)


class NothingPrivate(unittest.TestCase):
    """No event field, sample or test file of this stage holds the handle or
    player id of an `<EndMission>` line: the bracketed values are placeholders only."""

    FIELDS = re.compile(r"\b(Player|PlayerId)\[([^\]\[]*)\]")

    def test_placeholders_only(self):
        for path in (lib.sample_path("built_pushes.log"), HERE):
            text = path.read_text(encoding="utf-8")
            found = self.FIELDS.findall(text)
            self.assertTrue(found, path.name)
            for name, value in found:
                self.assertEqual(value, {"Player": "<handle>", "PlayerId": "<n>"}[name], (path.name, name, value))

    def test_no_event_keeps_them(self):
        for cls in (E.MissionEnded, E.ObjectiveUpserted, E.MissionEndedPush, E.CargoDeck, E.HostileTerritory):
            names = {f.name for f in fields(cls)}
            self.assertFalse(names & {"player", "player_id", "handle"}, cls.__name__)
        st = read(accept(5), end_mission(300))
        text = json.dumps([st.to_dict(), build_summary(st, True)])
        self.assertNotIn("<handle>", text)
        self.assertNotIn("<n>", text)


if __name__ == "__main__":
    unittest.main()
