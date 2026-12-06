"""Stage FW6 (dashboard/UPDATES.md phase 1, §5.7; rulings U18 to U20): the view rules' three new
rows, `contracts`, `operator` and `bought`, and the leading contract (`rules.leading`).

Each class names the requirement it holds: UP-R27 to R31 and R58, and UPDATES §10 item 7's states.
Every title, id and place is invented; the titles are ones the real contract table classifies
(a bounty is Combat, an inter-outpost delivery Cargo, an ATLS collection Mission). Rule `contracts`
is committed switched off (`rules.TRACKER_ON` False) and its view is not in `plan.VIEWS`: a test
that wants the rule patches the flag, and one that wants the view's name patches `VIEWS` too.
"""
import hashlib
import itertools
import unittest
from unittest import mock

import scdash_testlib as lib
from scdash import board, pipeline, rules, timeline
from scdash import events as E
from scdash import plan as P
from scdash.names import LocationNames
from scdash.refdata import RefData
from scdash.state import ACCEPT_BURST_S, State
from scdash.words import parse_time

NAMES = LocationNames({
    "RR_ARC_L1": {"name": "ARC-L1 Station", "short": "ARC-L1", "kind": "station", "place": "arc-l1",
                  "body": "ArcCorp", "system": "Stanton"},
})
REF = RefData()
T0 = parse_time("2026-11-30T16:00:00.000Z")
BOUNTY, HAUL, OTHER_HAUL, COLLECT = ("Verified Bounty: Example Target", "Inter-Outpost Delivery at Example Outpost",
                                     "Inter-Outpost Delivery at Another Outpost", "ATLS Orange Line")
B = "b0000001-0000-4000-8000-00000000000b"
H = "c0000002-0000-4000-8000-00000000000c"
H2 = "c0000003-0000-4000-8000-00000000000d"
M = "d0000004-0000-4000-8000-00000000000e"
X = "e0000005-0000-4000-8000-00000000000f"          # a mission id the state never holds
GOLD = "f0000101-0000-4000-8000-000000000101"
HYUN, GOLEM = "Gatac Hyun", "Drake Golem"           # a ship with no table job, and one whose job is mining
MODEL = {"stale": False, "ship": {}}                # the stream's model with a ship part (the band draws MODE)
WITH_TRACKER = rules.VIEWS + ("contracts",)
RUN_ONLY = P.normalize({"runs": [{"id": "r1", "name": "Run", "kind": "mining", "status": "in_progress",
                                  "targets": ["Agricium"]}]})[0]


class Play:
    """One invented session, in the game world, events one second apart unless told."""

    def __init__(self):
        self.st = State(NAMES, REF)
        self.t = T0
        self.off = itertools.count(1)
        self.ev(E.SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        self.ev(E.Login, handle="Pilot_Example")
        self.enter()

    def ev(self, cls, dt=1.0, **kw):
        self.t += dt
        self.st.apply(cls(session="s1", offset=next(self.off), t=self.t, **kw))
        return self

    def enter(self):
        self.ev(E.JoinServer, shard="x")
        return self.ev(E.Spawned)

    def accept(self, mid, title, dt=1.0):
        return self.ev(E.ContractAccepted, dt, title=title, mission_id=mid)

    def objective(self, mid, dt=1.0):
        return self.ev(E.ObjectiveNew, dt, text="Reach Example Outpost", mission_id=mid, objective_id="obj_" + mid[:8])

    def marker(self, mid, dt=1.0):
        return self.ev(E.MissionMarker, dt, mission_id=mid, giver="Example_Generator", contract="Example_Contract")

    def end(self, mid, dt=1.0):
        return self.ev(E.MissionEnded, dt, mission_id=mid, completion="Complete", reason="Mission Ended")

    def until(self, t):
        """An event that changes nothing but the session's last event time, at `t`."""
        return self.ev(E.GameVersion, t - self.t, version="4.10")

    def dock(self, code="RR_ARC_L1"):
        self.ev(E.InventoryLocation, landing_from="0", landing_to="7", location_from="0", location_to="1")
        return self.ev(E.LocationInventory, 0.01, code=code)

    def board(self, name=HYUN, owner="Pilot_Example"):
        return self.ev(E.ChannelJoined, name=name, owner=owner)

    def buy(self, rid=GOLD):
        self.ev(E.CommodityBuy, shop="Admin Office", resource_id=rid, price=54900.0, quantity="3000.000000 cSCU")
        return self.ev(E.ShopResult, 0.4, shop=None, result="Success", trade="Buying")

    def sell(self, rid=GOLD):
        self.ev(E.CommoditySell, shop="Admin Office", resource_id=rid, amount=60000.0, quantity="30", box=None)
        return self.ev(E.ShopResult, 0.4, shop=None, result="Success", trade="Selling")

    def accepted(self, mid):
        return self.st.contracts[mid]["accepted"]


def choose(st, pin=None, rig=None, readouts=None, plan=None, pick=None, tracker=True, views=True):
    """rules.choose with the flag (and the view list) patched as asked."""
    with mock.patch.object(rules, "TRACKER_ON", tracker), \
            mock.patch.object(rules, "VIEWS", WITH_TRACKER if views else rules.VIEWS):
        return rules.choose(st, plan, pick, True, readouts, None, rig=rig, pin=pin)[0]


def key_of(*ids):
    return "contracts:" + hashlib.sha1("\n".join(sorted(ids)).encode()).hexdigest()[:16]


def bounty_and_haul():
    """A bounty held, then a haul accepted 300 s later; nothing worked."""
    return Play().accept(B, BOUNTY).accept(H, HAUL, 300)


# ---------------------------------------------------------------------------- rule `contracts`

class TrackerRuleTest(unittest.TestCase):
    """UP-R27, with `TRACKER_ON` patched true."""

    def assertTracker(self, st, pin=None, n=2):
        out = choose(st, pin)
        self.assertEqual((out["rule"], out["name"]), ("contracts", "contracts"))
        self.assertEqual(out["why"], "%d contracts of different kinds are held, none pinned or worked since the last accept" % n)
        return out

    def assertContract(self, st, view, mid, pin=None):
        out = choose(st, pin)
        self.assertEqual((out["rule"], out["name"], out["context"]), ("contract", view, "contract:" + mid))
        return out

    def test_a_bounty_and_a_haul_nothing_pinned_nothing_worked(self):
        out = self.assertTracker(bounty_and_haul().st)
        self.assertEqual(out["context"], key_of(B, H))

    def test_without_its_view_in_views_the_rule_keeps_its_name_and_shows_now(self):
        out = choose(bounty_and_haul().st, views=False)
        self.assertEqual((out["rule"], out["name"], out["auto"]), ("contracts", "now", "now"))

    def test_not_with_two_hauls(self):
        self.assertContract(Play().accept(H, HAUL).accept(H2, OTHER_HAUL, 300).st, "cargo", H2)

    def test_not_with_a_pin_standing(self):
        st = bounty_and_haul().st
        self.assertContract(st, "cargo", H, pin=H)
        self.assertContract(st, "combat", B, pin=B)

    def test_a_waiting_pin_does_not_stand(self):
        self.assertTracker(bounty_and_haul().st, pin=X)

    def test_not_once_an_objective_outside_the_accept_s_burst_comes_on_either(self):
        p = bounty_and_haul()
        self.assertTracker(p.objective(H, ACCEPT_BURST_S - 2).st)                   # the haul's burst: no work
        self.assertContract(bounty_and_haul().objective(H, ACCEPT_BURST_S + 1).st, "cargo", H)
        self.assertContract(bounty_and_haul().objective(B, 5).st, "combat", B)       # outside the bounty's burst

    def test_again_when_a_third_contract_is_accepted(self):
        p = bounty_and_haul().objective(B, 120)
        self.assertContract(p.st, "combat", B)
        out = self.assertTracker(p.accept(H2, OTHER_HAUL, 300).st, n=3)
        self.assertEqual(out["context"], key_of(B, H, H2))

    def test_again_when_the_worked_contract_ends_and_two_of_different_views_remain(self):
        p = bounty_and_haul().accept(M, COLLECT, 10).objective(B, 120)
        self.assertContract(p.st, "combat", B)
        out = self.assertTracker(p.end(B, 60).st)
        self.assertEqual(out["context"], key_of(H, M))

    def test_a_contract_with_no_view_counts_as_mission(self):
        """Review F4: a contract's kind is its view, or `mission` when it has none. The state classifies
        every contract today, so the null view is set by hand: the rule must hold whatever it is given."""
        p = Play().accept(X, "Example Odd Job").accept(M, COLLECT, 10)
        p.st.contracts[X]["view"] = None
        self.assertEqual(p.st.contracts[M]["view"], "mission")
        self.assertEqual(choose(p.st)["rule"], "contract", "null and mission are one kind")
        self.assertEqual(choose(p.accept(H, HAUL, 10).st)["rule"], "contracts", "a haul beside them is another")

    def test_not_again_when_the_two_left_share_a_view(self):
        p = bounty_and_haul().accept(H2, OTHER_HAUL, 10).objective(B, 120).end(B, 60)
        self.assertEqual(choose(p.st)["rule"], "contract")

    def test_a_hand_pick_over_it_stays_until_the_set_of_held_contracts_changes(self):
        p = bounty_and_haul()
        with mock.patch.object(rules, "TRACKER_ON", True):
            rec = rules.pick(p.st, None, "combat")
        self.assertEqual(rec["context"], key_of(B, H))
        p.until(p.t + 3600)                                     # an hour with nothing on either
        out = choose(p.st, pick=rec)
        self.assertEqual((out["name"], out["picked"]), ("combat", True))
        out = choose(p.accept(H2, OTHER_HAUL).st, pick=rec)
        self.assertTrue(out["pick_dropped"])


class TrackerAsCommittedTest(unittest.TestCase):
    """UPDATES §10 item 7's last clause and UP-R58: every state that brings the tracker up with the
    flag patched true never does as committed; the leading contract's view shows instead."""

    def test_the_flag_and_the_views(self):
        self.assertIs(rules.TRACKER_ON, False)
        self.assertNotIn("contracts", rules.VIEWS)
        self.assertNotIn("crafting", rules.VIEWS)
        self.assertNotIn("contracts", P.VIEWS)
        self.assertNotIn("crafting", P.VIEWS)

    def test_each_tracker_state_as_committed(self):
        states = {
            "bounty and haul": (bounty_and_haul(), None, "cargo"),
            "waiting pin": (bounty_and_haul(), X, "cargo"),
            "haul's burst": (bounty_and_haul().objective(H, 10), None, "cargo"),
            "third accepted": (bounty_and_haul().objective(B, 120).accept(H2, OTHER_HAUL, 300), None, "cargo"),
            "worked one ended": (bounty_and_haul().accept(M, COLLECT, 10).objective(B, 120).end(B, 60), None, "mission"),
            "haul without objectives": (bounty_and_haul().until(T0 + 7200), None, "cargo"),
        }
        for name, (p, pin, view) in states.items():
            with self.subTest(name):
                self.assertEqual(choose(p.st, pin, tracker=True)["rule"], "contracts", "the state brings it up when on")
                for views in (True, False):
                    out = choose(p.st, pin, tracker=False, views=views)
                    self.assertEqual((out["rule"], out["name"]), ("contract", view))
                out = rules.choose(p.st, None, None, True, pin=pin)[0]           # nothing patched at all
                self.assertNotIn(out["name"], ("contracts", "crafting"))


# ---------------------------------------------------------------------------- §10 item 7

class TemptingStatesTest(unittest.TestCase):
    """UPDATES §10 item 7: states built to tempt the new rules (the flag patched true)."""

    def test_two_hauls_and_no_pin_is_cargo(self):
        out = choose(Play().accept(H, HAUL).accept(H2, OTHER_HAUL, 300).st)
        self.assertEqual((out["rule"], out["name"]), ("contract", "cargo"))

    def test_a_bounty_and_a_haul_with_the_haul_pinned_is_cargo(self):
        out = choose(bounty_and_haul().objective(B, 120).st, pin=H)            # even with the bounty worked
        self.assertEqual((out["rule"], out["name"], out["context"]), ("contract", "cargo", "contract:" + H))

    def test_a_pin_on_a_third_contract_not_held_is_the_tracker(self):
        self.assertEqual(choose(bounty_and_haul().st, pin=X)["rule"], "contracts")

    def test_the_haul_s_burst_keeps_the_tracker_and_the_bounty_s_objective_brings_combat(self):
        p = Play().accept(B, BOUNTY).accept(H, HAUL, 600)
        self.assertEqual(choose(p.st)["rule"], "contracts")
        p.objective(H, 10)                                       # the haul's first objective, 10 s later
        self.assertIsNone(p.st.contracts[H]["worked_t"])
        self.assertEqual(choose(p.st)["rule"], "contracts")
        p.objective(B, 300)                                      # the bounty's next objective
        out = choose(p.st)
        self.assertEqual((out["rule"], out["name"]), ("contract", "combat"))

    def test_the_golem_with_the_rig_on_salvage_stays_mining(self):
        p = Play().board(GOLEM)
        out = choose(p.st, rig={"operator": "SALV", "laser": None}, readouts=MODEL)
        self.assertEqual((out["rule"], out["name"]), ("ship", "mining"))


class LeadingContractTest(unittest.TestCase):
    """Ruling U18: `rules.leading` and rule `contract` through it."""

    def test_a_marker_line_on_the_haul_does_not_take_the_lead_from_the_worked_bounty(self):
        p = bounty_and_haul().objective(B, 120).marker(H, 30)
        self.assertEqual(p.st.current_contracts()[0]["mission_id"], H, "the marker touched the haul last")
        self.assertEqual(rules.leading(p.st, None)["mission_id"], B)
        out = choose(p.st, tracker=False)
        self.assertEqual((out["rule"], out["name"], out["context"]), ("contract", "combat", "contract:" + B))

    def test_a_pin_on_the_haul_leads_and_its_end_gives_the_lead_back_to_the_worked_one(self):
        p = bounty_and_haul().objective(B, 120)
        self.assertEqual(rules.leading(p.st, H)["mission_id"], H)
        p.end(H, 60)
        self.assertEqual(rules.leading(p.st, H)["mission_id"], B)
        self.assertEqual(choose(p.st, pin=H, tracker=False)["context"], "contract:" + B)

    def test_without_work_since_the_newest_accept_the_most_recently_touched_leads(self):
        p = bounty_and_haul()
        self.assertEqual(rules.leading(p.st, None)["mission_id"], H)
        p.objective(B, 120).accept(H2, OTHER_HAUL, 60)           # work before the newest accept counts for nothing
        self.assertEqual(rules.leading(p.st, None)["mission_id"], H2)
        self.assertIsNone(rules.leading(Play().st, None))
        self.assertIsNone(rules.leading(Play().st, X))

    def test_of_two_worked_since_the_newest_accept_the_one_worked_last_leads(self):
        """Review F3: by `worked_t`, not by the order of touching. Here the one worked last is also
        the one touched last, so it stands first in `current_contracts()`."""
        p = bounty_and_haul().objective(H, 120).objective(B, 30)
        self.assertEqual([c["mission_id"] for c in p.st.current_contracts()], [B, H])
        self.assertGreater(p.st.contracts[H]["worked_t"], p.accepted(H))
        self.assertEqual(rules.leading(p.st, None)["mission_id"], B)
        p.objective(H, 30)                                       # the haul worked again: it leads
        self.assertEqual(rules.leading(p.st, None)["mission_id"], H)

    def test_a_contract_with_no_accept_time_counts_by_the_time_it_was_first_seen(self):
        p = Play().accept(B, BOUNTY).objective(B, 120)           # the bounty worked at 120 s past its accept
        p.marker(X, 60).objective(X, 0)                          # an earlier launch's contract: seen, no accept line
        x = p.st.contracts[X]
        self.assertIsNone(x["accepted"])
        self.assertEqual((x["status"], x["t"], x["worked_t"]), ("active", p.t, p.t))
        self.assertEqual(rules._accept_t(x), x["t"])
        p.marker(B, 30)                                          # touches the bounty, works nothing
        # Counted when first seen, the earlier launch's contract is the newest "accept" and nothing was
        # worked after it: the most recently touched leads. Counted at 0, its own objective would lead.
        self.assertEqual(rules.leading(p.st, None)["mission_id"], B)
        with mock.patch.object(rules, "_accept_t", lambda c: c["accepted"] or 0):
            self.assertEqual(rules.leading(p.st, None)["mission_id"], X)
        p.objective(B, 60)
        self.assertEqual(rules.leading(p.st, None)["mission_id"], B)
        # Seen first through an objective, the state keeps no first time (`t` None): it counts as 0.
        q = Play().objective(X)
        self.assertIsNone(q.st.contracts[X]["t"])
        self.assertEqual(rules._accept_t(q.st.contracts[X]), 0)

    def test_the_accept_time_s_fallbacks(self):
        self.assertEqual(rules._accept_t({"accepted": 5.0, "t": 3.0}), 5.0)
        self.assertEqual(rules._accept_t({"accepted": None, "t": 3.0}), 3.0)
        self.assertEqual(rules._accept_t({"accepted": None, "t": None}), 0)

    def test_pinned_reads_the_cleaned_picks(self):
        self.assertEqual(rules.pinned({"pin": {"mission": H, "at": None}}), H)
        for bad in (None, {}, {"pin": None}, {"pin": {"mission": ""}}, {"pin": {"mission": 3}}, {"pin": H}, []):
            self.assertIsNone(rules.pinned(bad), bad)


class HaulWithoutObjectivesTest(unittest.TestCase):
    """Ruling U20: a haul whose objectives the log does not print is never seen being worked."""

    def test_the_tracker_stays_until_the_bounty_s_objective(self):
        p = bounty_and_haul()
        for k in range(1, 7):
            p.until(p.accepted(H) + 600 * k)                     # an hour of other events, nothing on the haul
            self.assertEqual(choose(p.st)["rule"], "contracts", k)
        p.objective(B)
        self.assertEqual(choose(p.st)["name"], "combat")


# ---------------------------------------------------------------------------- rule `operator`

class OperatorRuleTest(unittest.TestCase):
    """UP-R28 (ruling U19)."""

    def assertOperator(self, st, op, view, readouts=MODEL):
        out = choose(st, rig={"operator": op, "laser": None}, readouts=readouts)
        self.assertEqual((out["rule"], out["name"], out["mode"]), ("operator", view, view))
        self.assertEqual(out["context"], "ship:%s:%s" % (HYUN, op))
        self.assertEqual(out["why"], "The mode knob says %s, in the %s" % (view.capitalize(), HYUN))

    def rule(self, st, rig={"operator": "MINE", "laser": None}, readouts=MODEL):
        return choose(st, rig=rig, readouts=readouts)["rule"]

    def test_mining_and_salvage_in_an_own_ship_with_no_job(self):
        st = Play().board().st
        self.assertEqual(rules.Facts(st, None, True).ship_job, None)
        self.assertOperator(st, "MINE", "mining")
        self.assertOperator(st, "SALV", "salvage")

    def test_a_stale_model_keeps_it_as_it_keeps_the_seat(self):
        self.assertOperator(Play().board().st, "MINE", "mining", readouts={"stale": True, "ship": {}})

    def test_never_on_another_word_or_a_missing_one(self):
        st = Play().board().st
        for rig in ({"operator": "?"}, {"operator": "GUN"}, {"operator": "mine"}, {"operator": None},
                    {}, {"laser": "FRACTURE"}, None, "MINE", ["MINE"]):
            self.assertEqual(self.rule(st, rig=rig), "else", rig)

    def test_never_without_the_stream_s_ship_part(self):
        st = Play().board().st
        for m in (None, {}, {"stale": False}, {"stale": False, "ship": None}, {"ship": "x"}, "model"):
            self.assertEqual(self.rule(st, readouts=m), "else", m)

    def test_not_in_a_ship_with_a_job(self):
        self.assertEqual(self.rule(Play().board(GOLEM).st), "ship")
        st = Play().board().st                                   # a job rule `ship` has no view for
        with mock.patch.object(st, "ship_info", return_value={"name": HYUN, "job": "medical"}):
            self.assertEqual(self.rule(st), "else")

    def test_not_on_foot(self):
        p = Play().board()
        p.ev(E.ChannelLeft, name=HYUN, owner="Pilot_Example")
        self.assertEqual(self.rule(p.st), "else")
        self.assertEqual(self.rule(Play().board().st, readouts={"seat": "foot", "ship": {}}), "else")

    def test_not_in_a_ship_that_is_not_the_user_s(self):
        self.assertEqual(self.rule(Play().board(owner="Someone_Else").st), "else")

    def test_a_contract_still_comes_first(self):
        self.assertEqual(self.rule(Play().board().accept(H, HAUL).st), "contract")


class BoardGivesTheSameTwoValuesTest(unittest.TestCase):
    """board.build and board.pick give the rules the same rig model and pin: a view picked by hand
    in the context they make stays picked at the next build."""

    def test_a_pick_under_operator_survives_the_next_build(self):
        st, rig = Play().board().st, {"operator": "SALV", "laser": None}
        rec = board.pick(st, None, "combat", True, T0, readouts=MODEL, rig=rig, user={})
        self.assertEqual(rec["context"], "ship:%s:SALV" % HYUN)
        p = board.build(st, None, {"view": rec}, T0, True, readouts=MODEL, rig=rig)
        self.assertEqual((p["view"]["name"], p["view"]["picked"]), ("combat", True))

    def test_a_pick_under_the_pin_survives_the_next_build(self):
        st = bounty_and_haul().objective(B, 120).st              # the bounty leads without the pin
        user = {"picks": {"pin": {"mission": H, "at": None, "at_event": None}}}
        rec = board.pick(st, None, "mining", True, T0, user=user)
        self.assertEqual(rec["context"], "contract:" + H)
        p = board.build(st, None, dict(user, view=rec), T0, True)
        self.assertEqual((p["view"]["name"], p["view"]["picked"], p["view"]["rule"]), ("mining", True, "contract"))
        p = board.build(st, None, {"view": rec}, T0, True)       # the pin gone: the context moves to the bounty
        self.assertEqual(p["view"]["name"], "combat")


# ---------------------------------------------------------------------------- rule `bought`

class BoughtRuleTest(unittest.TestCase):
    """UP-R29."""

    def bought(self):
        return Play().dock().buy()

    def test_fits_after_a_buy_with_now_s_key(self):
        p = Play().dock()
        before = choose(p.st)
        self.assertEqual((before["rule"], before["context"]), ("else", "now:arc-l1"))
        out = choose(p.buy().st)
        self.assertEqual((out["rule"], out["name"], out["context"]), ("bought", "cargo", before["context"]))
        self.assertTrue(out["why"].startswith("Bought "), out["why"])
        self.assertNotIn(GOLD, out["why"])

    def test_a_view_picked_under_now_survives_the_buy(self):
        p = Play().dock()
        rec = rules.pick(p.st, None, "mining")
        out = choose(p.buy().st, pick=rec)
        self.assertEqual((out["rule"], out["name"], out["picked"]), ("bought", "mining", True))

    def test_two_hours_to_the_second_and_no_more(self):
        p = self.bought()
        t = p.st.bought["t"]
        rec = rules.pick(p.st, None, "selling")                  # picked while `bought` shows
        self.assertEqual(choose(p.until(t + rules.BOUGHT_HOLD_S).st)["rule"], "bought")
        out = choose(p.until(t + rules.BOUGHT_HOLD_S + 1).st, pick=rec)
        self.assertEqual(out["rule"], "else")
        self.assertEqual((out["name"], out["picked"]), ("selling", True), "the pick survives second 7,201")

    def test_not_with_a_run_current(self):
        self.assertEqual(choose(self.bought().st, plan=RUN_ONLY)["rule"], "else")

    def test_not_with_a_contract_active(self):
        st = self.bought().accept(H, HAUL).st
        self.assertEqual(choose(st)["rule"], "contract")
        self.assertIsNone(rules._bought(rules.Facts(st, None, True)), "the rule's own test, not only the order")

    def test_not_after_the_sale_of_that_resource(self):
        st = self.bought().sell().st
        self.assertIsNone(st.bought)
        self.assertEqual(choose(st)["rule"], "sold_here")       # the sale here is T277's rule's evidence
        other = self.bought().sell(rid="f0000102-0000-4000-8000-000000000102").st      # another resource sold
        with mock.patch.object(rules, "RULES", [r for r in rules.RULES if r[0] != "sold_here"]):
            self.assertEqual(choose(st)["rule"], "else")
            self.assertEqual(choose(other)["rule"], "bought")

    def test_below_sold_here_and_refinery_here_when_they_fit_too(self):
        """Review F2: `bought` stands last of Now's variants, so T277's two rules win where both fit."""
        st = self.bought().sell(rid="f0000102-0000-4000-8000-000000000102").st      # another resource sold here
        self.assertEqual(st.bought["resource"], GOLD, "the buy still stands")
        self.assertEqual(choose(st)["rule"], "sold_here")
        p = self.bought().ev(E.SeatLeft, vehicle_class="ANVL_Liberator", vehicle_id="2")  # a seat left since the arrival
        st = p.ev(E.RefineryDone, count=1, station="ARC-L1 Station").st  # an order completed here
        self.assertIsNotNone(st.bought)
        self.assertEqual(choose(st)["rule"], "refinery_here")

    def test_not_in_a_new_session(self):
        p = self.bought()
        p.ev(E.SessionStart, name="Build(1) 30 Nov 26 (09 00 00)", build="1", local=None)
        p.ev(E.Login, handle="Pilot_Example")
        p.enter()
        p.dock()
        self.assertIsNone(p.st.bought)
        self.assertEqual(choose(p.st)["rule"], "else")

    def test_not_outside_the_game_world(self):
        p = self.bought()
        p.ev(E.FrontEnd, reason="OnLobbyPostGameUnload")
        self.assertNotEqual(choose(p.st)["rule"], "bought")


# ---------------------------------------------------------------------------- the samples

NEW = ("contracts", "operator", "bought")
VARIANTS = (("plain", {}), ("rig on Mining", {"rig": {"operator": "MINE", "laser": None}, "readouts": MODEL}))


def old_view(st, kw):
    """The view the rules chose before this stage: the table without the three rows, the lead the
    most recently touched active contract."""
    kept = [r for r in rules.RULES if r[0] not in NEW]
    with mock.patch.object(rules, "RULES", kept), \
            mock.patch.object(rules, "_leading", lambda cs, pin: cs[0] if cs else None):
        return rules.choose(st, None, None, True, **kw)[0]["auto"]


def reasons(st, f, tracker):
    """Which of UP-R30's four exceptions hold at this event."""
    out = []
    if getattr(st, "bought", None) is not None:
        out.append("bought")
    if rules._operator(f) is not None:
        out.append("operator")
    if f.worked is not None and f.active and f.worked is not f.active[0]:
        out.append("worked")
    if tracker and len({rules._contract_kind(c) for c in f.active}) >= 2:
        out.append("tracker")
    return out


def replay(path, tracker, kw):
    """[(offset, rule, view, context)] at every event of one sample, and the events that differ
    from the old table: [(sample, offset, old, new, reasons)]."""
    events = pipeline.read_whole(path, timeline.load_names()).events
    st, seq, diff = State(timeline.load_names()), [], []
    for ev in events:
        st.apply(ev)
        with mock.patch.object(rules, "TRACKER_ON", tracker):
            out, f = rules.choose(st, None, None, True, **kw)
            old = old_view(st, kw)
        seq.append((ev.offset, out["rule"], out["name"], out["context"]))
        if out["auto"] != old:
            diff.append((path.name, ev.offset, old, out["auto"], reasons(st, f, tracker)))
    return seq, diff


def differences():
    """UP-R30's list over every sample, every variant, the flag as committed and patched true."""
    out = []
    for path in sorted(lib.SAMPLES.glob("*.log")):
        for name, kw in VARIANTS:
            for tracker in (False, True):
                out += [(name, tracker) + d for d in replay(path, tracker, kw)[1]]
    return out


class SamplesTest(unittest.TestCase):
    """UP-R30 (widened by ruling U18), R31 and R58 over every sanitized sample, event by event."""

    def test_r30_every_difference_has_one_of_the_four_reasons(self):
        diffs = differences()
        bare = [d for d in diffs if not d[-1]]
        self.assertEqual(bare, [], "a difference with none of the four exceptions")
        # Not an empty comparison: the rig variant makes `operator` differ in the samples' ships with
        # no job (counted when written, 2026-12-05).
        self.assertTrue(any("operator" in d[-1] for d in diffs))

    def test_r31_two_replays_choose_the_same_views(self):
        for path in sorted(lib.SAMPLES.glob("*.log")):
            for name, kw in VARIANTS:
                for tracker in (False, True):
                    self.assertEqual(replay(path, tracker, kw)[0], replay(path, tracker, kw)[0], (path.name, name, tracker))

    def test_r58_no_replay_chooses_the_two_views_no_page_draws(self):
        for path in sorted(lib.SAMPLES.glob("*.log")):
            for name, kw in VARIANTS:
                seq = replay(path, False, kw)[0]
                self.assertFalse([s for s in seq if s[2] in ("contracts", "crafting") or s[1] == "contracts"], (path.name, name))
        st = bounty_and_haul().st
        for view in ("contracts", "crafting"):
            self.assertIsNone(rules.pick(st, None, view))
            self.assertIsNone(board.pick(st, None, view, True, T0, user={}))


if __name__ == "__main__":
    unittest.main()
