"""Stage TR1 (rulings U64 to U69, U72 to U76): the contract tracker's
model (`views.contracts_view`), the one function that makes a held contract's row
(`views.contract_row`), the same facts on every view's contract block, and which contract each view
shows (`views.leading_contract`, `views.own_contract`).

Each class names the requirement it holds. Every title, id, name, place and amount is invented. The
view `contracts` was off until stage TR2 turned it on (`rules.TRACKER_ON` True, `contracts` in
`plan.VIEWS`, ruling U70): these tests build its model from a views context of their own, and
`BoardContextTest.test_the_view_is_on` holds it on as committed. `SamplesKeepTheirModels` holds
ruling U69 over the samples (`tests/views_baseline.py`).
"""
import itertools
import json
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_catalogs as TC
import test_view_rules as VR
import views_baseline
from scdash import board, pickgroups, plan, rules, views
from scdash import events as E
from scdash import picks as pickslib
from scdash.state import ACCEPT_BURST_S, State

TZ = timezone(timedelta(hours=-8), "PST")
B, H, H2, M = VR.B, VR.H, VR.H2, VR.M
SIX = ("now", "mission", "mining", "salvage", "combat", "cargo")
NEW_KEYS = ("n", "of", "pinned", "leads", "time", "payout", "brief", "line", "est_from")
TR2_KEYS = ("obj_n", "obj_of", "progress")     # T456: stage TR2's keys of every block (TrackerKeysTest)
OLD_KEYS = ("id", "title", "giver", "kind", "kind_name", "view", "setting", "status", "reward", "objectives",
            "before", "after", "more", "count", "current", "unmapped")
WORK = ACCEPT_BURST_S + 30          # an objective this long after the newest accept is work


def mid(i):
    return "a%07d-0000-4000-8000-%012d" % (i, i)


class Play(VR.Play):
    """test_view_rules' invented session over a RefData of the test's own (the real tables by default)."""

    def __init__(self, ref=None):
        self.st = State(VR.NAMES, ref or VR.REF)
        self.t = VR.T0
        self.off = itertools.count(1)
        self.ev(E.SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        self.ev(E.Login, handle="Pilot_Example")
        self.enter()

    def obj(self, m, text, oid, dt=1.0):
        return self.ev(E.ObjectiveNew, dt, text=text, mission_id=m, objective_id=oid)

    def done(self, m, text, oid, dt=1.0):
        return self.ev(E.ObjectiveComplete, dt, text=text, mission_id=m, objective_id=oid)

    def set(self, m, **fields):
        self.st.contracts[m].update(fields)
        return self


def ctx_of(st, pin=None, live=True, ledger=None, caught_up=True, now=None):
    f = rules.Facts(st, None, live, None, TZ, None, pin)
    ctx = views.Ctx(st, None, f, (st.session["last_t"] or VR.T0) + 5 if now is None else now, TZ)
    ctx.ledger, ctx.caught_up = ledger, caught_up
    ctx.picks = pickslib.block(ctx, {}, None)
    return ctx


def tracker(st, **kw):
    return views.contracts_view(ctx_of(st, **kw))


def models(st, **kw):
    ctx = ctx_of(st, **kw)
    return {v: views.model(ctx, v, {"name": v}) for v in SIX}


def texts(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from texts(v)
    elif isinstance(x, list):
        for v in x:
            yield from texts(v)


def ids(rows):
    return [r["id"] for r in rows]


def tables(test, briefs=None, pay=None):
    t = TC.Tables(briefs=TC.briefs_doc() if briefs is None else briefs, pay=pay)
    test.addCleanup(t.cleanup)
    return t.ref()


# ---------------------------------------------------------------------------- ruling U69

class SamplesKeepTheirModels(unittest.TestCase):
    """U69: every sample replayed event by event; each view's model and strip, less this stage's nine
    new block keys, hashes to the digests made on the commit before the stage."""

    def test_the_samples_models_are_the_baselines(self):
        want, got = views_baseline.load(), views_baseline.digests()
        self.assertEqual(got["_meta"]["left_out"], want["_meta"]["left_out"])
        self.assertEqual(got["_meta"]["events"], want["_meta"]["events"])
        self.assertEqual(got["digests"], want["digests"])

    def test_the_strip_table_takes_out_the_nine_new_keys_only(self):
        # ...and, since T456 (stage TR2), the block's three keys of TR2_KEYS, and nothing else.
        self.assertEqual(views_baseline.TR1_BLOCK_KEYS, NEW_KEYS)
        self.assertEqual(views_baseline.TR2_BLOCK_KEYS, TR2_KEYS)
        # ...and, since stage CB1 (ruling U91, the lead's word of Dec 8), Combat's seven new keys, written out;
        # since stage CG1a (ruling U98), Cargo's three and Travel's one; since stage CG1b (U98, DK1), Cargo's
        # five, Travel's one and Selling's one; since T544 stage M, each Mining card's `modules`; since
        # stage AC2b (ruling U125), Now's `health` and Idle's `fleet`; since stage AC2a (U125), Now's `crafts`; since
        # stage K4 (plan T781 §4.7, KY-M10), the five activity views' keys beside each strip row and keyboard-only
        # list (their `controls`' `where`, `what` and `status` stay hashed).
        want = {v: ["contract." + k for k in NEW_KEYS + TR2_KEYS]
                + (["brief", "after", "after_more", "after_est_from", "tally.recent", "ship.fit",
                    "law.crime"] if v == "combat" else [])
                + (["manifest", "brief", "pickup", "goods", "goods_from", "goods_line", "buy_here", "trades"]
                   if v == "cargo" else [])
                + (["ores.*.modules"] if v == "mining" else [])
                + (["health", "crafts"] if v == "now" else []) for v in SIX}
        want["travel"] = ["stops_there", "goods_there"]
        want["selling"] = ["goods"]
        want["idle"] = ["last_known", "fleet"]          # plan T539 stage K2's closing state's block; AC2b's fleet
        for v in ("travel", "mining", "salvage", "combat", "cargo"):
            want[v] += ["controls.keys", "controls.extra", "controls.items.*.parts"]   # stage K4
        want["cargo"] += ["desk", "run"]                # plan T943 TD3: the trade desk and the pinned run
        want["travel"] += ["run_there"]                 # plan T943 TD3: the pinned run's step there
        self.assertEqual(views_baseline.STRIP_TABLE, want)
        # The eleven views of fb13df4's plan.VIEWS (less "reference"), written out, so that a view a later
        # stage adds (TR2, AC3) changes nothing here (review T429 F3).
        self.assertEqual(views_baseline.VIEWS, ("now", "travel", "mining", "salvage", "combat", "cargo", "mission",
                                                "refinery", "selling", "preflight", "idle"))


# ---------------------------------------------------------------------------- the limit, ruling U73

def many(n):
    p = Play()
    for i in range(n):
        p.accept(mid(i), "%s %d" % (VR.HAUL, i))
    return p


class HeldRowsTest(unittest.TestCase):
    """U73: the limit, the leading row first, `n` and `leads`."""

    def test_max_held_plus_two_gives_max_held_rows_the_pinned_one_first(self):
        p = many(views.MAX_HELD + 2)
        pinned = mid(3)                                  # neither the first accepted nor the last touched
        m = tracker(p.st, pin=pinned)
        self.assertEqual(len(m["held"]), views.MAX_HELD)
        self.assertEqual(m["more_held"], 2)
        self.assertEqual(m["held"][0]["id"], pinned)
        self.assertEqual([r["n"] for r in m["held"]], list(range(1, views.MAX_HELD + 1)))
        self.assertEqual([r["id"] for r in m["held"] if r["pinned"]], [pinned])
        self.assertEqual([r["id"] for r in m["held"] if r["leads"]], [pinned])
        self.assertEqual(m["head"], {"held": views.MAX_HELD + 2, "text": "%d contracts held" % (views.MAX_HELD + 2),
                                     "kinds": "%d delivery" % (views.MAX_HELD + 2), "pinned": True})
        rest = [c["mission_id"] for c in p.st.current_contracts() if c["mission_id"] != pinned]
        self.assertEqual(ids(m["held"][1:]), rest[:views.MAX_HELD - 1], "then current_contracts()'s order")

    def test_the_worked_contract_leads_though_another_was_touched_later(self):
        p = Play().accept(B, VR.BOUNTY).accept(H, VR.HAUL, 300).objective(B, WORK).marker(H, 30)
        self.assertEqual(p.st.current_contracts()[0]["mission_id"], H, "the haul is the most recently touched")
        m = tracker(p.st)
        self.assertEqual(ids(m["held"]), [B, H])
        self.assertEqual(m["held"][0]["n"], 1)
        self.assertEqual([r["leads"] for r in m["held"]], [True, False])
        self.assertEqual(m["head"]["kinds"], "1 bounty, 1 delivery")   # the tables' type words
        self.assertFalse(m["head"]["pinned"])

    def test_the_leading_one_least_recently_touched_of_max_held_plus_two_is_still_first(self):
        p = many(views.MAX_HELD + 2)
        p.objective(mid(0), WORK)
        for i in range(1, views.MAX_HELD + 2):
            p.marker(mid(i))                             # touched, not worked
        self.assertEqual(p.st.current_contracts()[-1]["mission_id"], mid(0))
        m = tracker(p.st)
        self.assertEqual(m["held"][0]["id"], mid(0))
        self.assertTrue(m["held"][0]["leads"])
        self.assertEqual(m["more_held"], 2)

    def test_no_brief_no_objective_no_award_gives_nulls(self):
        p = Play().accept(H, VR.HAUL)
        row = tracker(p.st)["held"][0]
        self.assertEqual(row["payout"], {"pay": None, "pay_from": None, "rep": None, "blueprints": None, "partial": None})
        for k in ("time", "where", "brief", "objective"):
            self.assertIsNone(row[k], k)
        self.assertEqual(row["accepted"]["ms"], p.st.contracts[H]["accepted"] * 1000)
        self.assertTrue(row["accepted"]["text"].startswith("Accepted "))


# ---------------------------------------------------------------------------- ruling U76

class NoObjectiveTest(unittest.TestCase):
    """U76: a held row with no open objective says which is true; the block does not gain the key."""

    def test_the_two_lines(self):
        p = Play().accept(H, VR.HAUL).accept(B, VR.BOUNTY)
        p.obj(B, "Go to Example Yard", "o1", WORK).obj(B, "Neutralize Example Target", "o2")
        p.done(B, "Go to Example Yard", "o1").done(B, "Neutralize Example Target", "o2")
        rows = {r["id"]: r for r in tracker(p.st)["held"]}
        self.assertEqual((rows[H]["objective"], rows[H]["progress"]["text"], rows[H]["no_objective"]),
                         (None, None, "No objective in the log yet"))
        self.assertEqual((rows[B]["objective"], rows[B]["progress"]["text"], rows[B]["no_objective"]),
                         (None, "2 of 2 done", "No open objective in the log"))
        self.assertEqual(rows[B]["progress"], {"done": 2, "open": 0, "failed": 0, "text": "2 of 2 done"})

    def test_a_row_with_an_objective_and_every_block(self):
        p = Play().accept(B, VR.BOUNTY).accept(H, VR.HAUL).objective(B, WORK)
        row = tracker(p.st)["held"][0]
        self.assertEqual(row["objective"], {"text": "Reach Example Outpost", "count": None,
                                            "obj_n": None, "obj_of": None})
        self.assertIsNone(row["no_objective"])
        for v, m in models(p.st).items():
            if m.get("contract"):
                self.assertNotIn("no_objective", m["contract"], v)


# ---------------------------------------------------------------------------- every view's block, ruling U69

class EveryViewsBlockTest(unittest.TestCase):
    """U69: the nine new keys on every block, and which contract each view shows."""

    def test_two_held_one_pinned_every_block_has_the_new_and_the_old_keys(self):
        p = Play().accept(B, VR.BOUNTY).accept(H, VR.HAUL, 300).objective(B, WORK).marker(H, 30)
        for pin in (B, H):
            with self.subTest(pin=pin):
                ms = models(p.st, pin=pin)
                blocks = {v: m["contract"] for v, m in ms.items() if m.get("contract")}
                self.assertEqual(set(blocks), {"now", "mission", "combat", "cargo"})
                for v, blk in blocks.items():
                    for k in OLD_KEYS + NEW_KEYS:
                        self.assertIn(k, blk, (v, k))
                    self.assertEqual(blk["of"], 2)
                self.assertEqual(blocks["now"]["id"], pin)
                self.assertEqual(blocks["mission"]["id"], pin)
                self.assertEqual((blocks["now"]["n"], blocks["now"]["line"]), (1, "Contract 1 of 2 · pinned"))
                other = blocks["cargo" if pin == B else "combat"]
                self.assertEqual((other["n"], other["line"], other["pinned"], other["leads"]),
                                 (2, "Contract 2 of 2", False, False))

    def test_the_bounty_worked_last_leads_combat_and_a_pin_moves_the_lead(self):
        p = Play().accept(B, VR.BOUNTY).accept(H, VR.HAUL, 300).objective(B, WORK).marker(H, 30)
        ms = models(p.st)
        self.assertEqual((ms["combat"]["contract"]["id"], ms["combat"]["contract"]["leads"]), (B, True))
        self.assertEqual(ms["now"]["contract"]["id"], B)
        self.assertEqual(views.leading_contract(ctx_of(p.st))["mission_id"], B)
        ms = models(p.st, pin=H)
        self.assertEqual((ms["cargo"]["contract"]["id"], ms["cargo"]["contract"]["leads"]), (H, True))
        self.assertEqual((ms["combat"]["contract"]["id"], ms["combat"]["contract"]["leads"]), (B, False))
        self.assertEqual((ms["now"]["contract"]["id"], ms["mission"]["contract"]["id"]), (H, H))

    def test_one_contract_held_has_no_line(self):
        blk = models(Play().accept(B, VR.BOUNTY).st)["combat"]["contract"]
        self.assertEqual((blk["n"], blk["of"], blk["line"], blk["leads"]), (1, 1, None, True))

    # The table: in each state W leads and T is the most recently touched (P is pinned in (c)); every
    # contract is given the view under test. On main's views.py each row naming W or P fails.
    def _state(self, which, view, other_view=None):
        p = Play().board()
        W, T, P = mid(1), mid(2), mid(3)
        if which == "c":
            p.accept(P, VR.COLLECT)                      # the oldest accept, touched before both
        # T's objective comes inside its accept's burst, so it is not work (state._worked).
        if which == "a":                                 # W the newer accept, worked; T touched later
            p.accept(T, VR.HAUL).obj(T, "Deliver 0/9 SCU of Gold to Another Outpost", "t1", 1)
            p.accept(W, VR.BOUNTY, 300)
        else:                                            # W the older accept, worked after T's accept
            p.accept(W, VR.BOUNTY).accept(T, VR.HAUL, 300).obj(T, "Deliver 0/9 SCU of Gold to Another Outpost", "t1", 1)
        p.obj(W, "Deliver 0/4 SCU of Titanium to Example Outpost", "w1", WORK)
        p.ev(E.GameVersion, 1, version="4.10")
        p.st.contracts[T]["touched"] = p.t                # touched last, after W's work (not worked)
        for m in (W, T, P):
            if m in p.st.contracts:
                p.set(m, view=view, setting="ship")
        if other_view:
            p.set(T, view=other_view)
        p.set(W, setting="foot")
        return p, W, T, P

    def test_the_table_of_shown_contracts(self):
        for view in ("mining", "salvage", "combat", "cargo"):
            other = "combat" if view != "combat" else "cargo"
            for which in ("a", "b", "c"):
                with self.subTest(view=view, state=which):
                    p, W, T, P = self._state(which, view, other if which == "a" else None)
                    pin = P if which == "c" else None
                    shown = P if which == "c" else W
                    self.assertEqual(p.st.current_contracts()[0]["mission_id"], T)
                    if which == "a":
                        want = {"now": W, "mission": W, view: W, other: T}
                    else:
                        want = {"now": shown, "mission": shown, view: shown}
                    ms = models(p.st, pin=pin)
                    got = {v: (m.get("contract") or {}).get("id") for v, m in ms.items()}
                    self.assertEqual(got, {v: want.get(v) for v in SIX})
                    self.assertEqual(ms["now"]["contract"]["n"], 1)
                    self.assertEqual(ms[view]["contract"]["n"], 1)
                    others = [c["mission_id"] for c in p.st.current_contracts() if c["mission_id"] != shown]
                    self.assertEqual(ms["mission"]["others"]["count"], len(others))
                    self.assertEqual([x["title"] for x in ms["mission"]["others"]["items"]],
                                     [p.st.contracts[m]["title"] for m in others])

    def test_in_state_a_combat_and_cargo_follow_the_shown_contract(self):
        p, W, T, _ = self._state("a", "combat")
        self.assertFalse(ctx_of(p.st).f.on_foot, "seated in the ship: on foot only by the contract")
        m = models(p.st)["combat"]
        self.assertEqual(m["contract"]["id"], W)
        self.assertTrue(m["on_foot"], "W's setting is foot, T's ship")
        p, W, T, _ = self._state("a", "cargo")
        m = models(p.st)["cargo"]
        self.assertEqual(m["contract"]["id"], W)
        self.assertEqual([s["place"] for s in m["stops"]], ["Example Outpost"])
        mi = models(p.st)["mission"]
        self.assertEqual([x["title"] for x in mi["others"]["items"]], [VR.HAUL], "the rest: T, not the lead")


# ---------------------------------------------------------------------------- the states, ruling U66

LEDGER = {"carried": {"session_end": "2026-11-29T20:14:00-08:00",
                      "rows": [{"id": mid(50), "title": "Direct Bulk Cargo Haul", "giver": "Example Shipping",
                                "kind": "hauling", "view": "cargo", "internal": None, "accepted": None,
                                "done": 0, "open": 2, "failed": 0}]},
          "history": {"completed": 14, "failed": 1, "abandoned": 2, "withdrawn": 0,
                      "by_giver": [["Example Shipping", 8]], "pay": 61000.0, "at_least": False},
          "bought": None, "ships": []}


class TrackerStatesTest(unittest.TestCase):
    """One test for each of the tracker's states."""

    def test_nothing_held_and_nothing_carried(self):
        m = tracker(Play().st)
        self.assertEqual(m["head"], {"held": 0, "text": "No contract held", "kinds": None, "pinned": False})
        self.assertEqual((m["held"], m["more_held"], m["carried"], m["last"], m["ended"], m["history"], m["est_from"]),
                         ([], 0, None, None, None, None, None))
        self.assertEqual(m["view"], "contracts")

    def test_held_rows_and_the_carried_and_history_words(self):
        p = Play().accept(B, VR.BOUNTY)
        m = tracker(p.st, ledger=LEDGER)
        self.assertEqual(m["head"]["text"], "1 contract held")
        self.assertEqual(ids(m["held"]), [B])
        self.assertEqual(m["carried"]["text"], "Held when the last session ended, Nov 29, 8:14 PM. Not seen in this one.")
        self.assertEqual(m["carried"]["rows"], [{"id": mid(50), "title": "Direct Bulk Cargo Haul", "giver": "Example Shipping",
                                                 "kind_name": "Hauling", "progress": "0 of 2 done", "pinned": False}])
        self.assertEqual(m["history"], {"text": "Last 7 days: 14 completed, 1 failed, 2 abandoned", "at_least": False,
                                        "by_giver": [{"giver": "Example Shipping", "done": 8}],
                                        "pay": "61,000 aUEC printed by the log"})

    def test_only_carried_rows(self):
        led = json.loads(json.dumps(LEDGER))
        led["carried"]["session_end"] = "not a time"
        led["history"] = dict(led["history"], at_least=True, failed=0, abandoned=0)
        m = tracker(Play().st, ledger=led)
        self.assertEqual(m["head"]["text"], "No contract held")
        self.assertEqual(m["carried"]["text"], "Held when the last session ended. Not seen in this one.")
        self.assertEqual(m["history"]["text"], "Last 7 days, at least: 14 completed")

    def test_the_brief_table_missing(self):
        p = Play(tables(self, briefs=False)).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
        p.obj(B, "Go to Example Yard", "o1", WORK)
        m = tracker(p.st)
        self.assertEqual(m["note"], "The contract table is missing: no briefs.")
        row = m["held"][0]
        self.assertIsNone(row["brief"])
        self.assertEqual((row["where"], row["objective"]["text"]), ({"text": "Example Yard", "from": "objective", "current": True},
                                                                    "Go to Example Yard"))
        self.assertIsNone(tracker(Play(tables(self)).st)["note"])

    def test_catching_up_no_row_can_pin(self):
        p = Play().accept(B, VR.BOUNTY).accept(H, VR.HAUL)
        self.assertEqual([r["can_pin"] for r in tracker(p.st, caught_up=False)["held"]], [False, False])
        self.assertEqual([r["can_pin"] for r in tracker(p.st, caught_up=True)["held"]], [True, True])
        self.assertEqual([r["pinnable"] for r in tracker(p.st, caught_up=False)["held"]], [True, True],
                         "catching up changes can_pin, never pinnable")

    def test_a_contract_held_without_a_mission_id_is_not_pinnable(self):
        # T453 fix round 1 (review finding 5): a contract the log names by title only has the id "title:<title>",
        # which the pin route always refuses (pickgroups.contract_of finds no contract of that mission id):
        # `pinnable` false and `can_pin` false, decided with the route's own test; a mission-id contract beside
        # it stays pinnable
        p = Play().accept(B, VR.BOUNTY).ev(E.ContractAccepted, 1.0, title="Example Title Only Contract", mission_id=None)
        rows = {r["id"]: r for r in tracker(p.st)["held"]}
        tid = "title:Example Title Only Contract"
        self.assertEqual(sorted(rows), sorted([B, tid]))
        self.assertEqual((rows[tid]["pinnable"], rows[tid]["can_pin"]), (False, False))
        self.assertEqual((rows[B]["pinnable"], rows[B]["can_pin"]), (True, True))
        for mid_, row in rows.items():
            self.assertEqual(row["pinnable"], pickgroups.is_active(pickgroups.contract_of(p.st, mid_)),
                             "the pin route's test of the id the page sends")

    def test_no_game_running(self):
        p = Play().accept(B, VR.BOUNTY).accept(H, VR.HAUL)
        m = tracker(p.st, live=False, ledger=LEDGER)
        self.assertEqual(m["head"], {"held": 0, "text": "No game running", "kinds": None, "pinned": False})
        self.assertEqual((m["held"], m["more_held"]), ([], 0))
        self.assertEqual(ids(m["last"]["rows"]), [H, B])
        self.assertTrue(m["last"]["text"].startswith("As the last session ended, "))
        self.assertGreater(p.st.session["spawns"], 0)
        self.assertIsNone(m["carried"], "the session reached the world: it took the carried session's place")
        self.assertIsNotNone(m["history"])
        q = Play()
        q.st.session["spawns"] = 0                       # a launch that never reached the world
        self.assertEqual(ids(tracker(q.st, live=False, ledger=LEDGER)["carried"]["rows"]), [mid(50)])
        self.assertIsNone(tracker(p.st, live=True, ledger=LEDGER)["last"])

    def test_a_part_that_raises_is_null(self):
        p = Play().accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
        bad = {"carried": {"session_end": 5, "rows": "not a list"}, "history": {"completed": "x", "by_giver": 7}}
        m = tracker(p.st, ledger=bad)
        self.assertEqual((m["carried"], m["history"]), (None, None))
        self.assertEqual(ids(m["held"]), [B])
        with mock.patch.object(views, "_history", side_effect=ValueError), \
                mock.patch.object(views, "_carried", side_effect=KeyError), \
                mock.patch.object(views, "_ended", side_effect=TypeError):
            m = tracker(p.st, ledger=LEDGER)
        self.assertEqual((m["carried"], m["history"], m["ended"]), (None, None, None))
        self.assertEqual(ids(m["held"]), [B])
        ref = tables(self)
        p = Play(ref).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
        with mock.patch.object(type(ref), "brief", side_effect=RuntimeError("broken table")):
            row = tracker(p.st)["held"][0]
        self.assertIsNone(row["brief"])
        self.assertEqual((row["id"], row["title"]), (B, VR.BOUNTY))
        with mock.patch.object(views, "_payout", side_effect=RuntimeError), \
                mock.patch.object(views, "_brief", side_effect=RuntimeError):
            row = tracker(p.st)["held"][0]
        self.assertEqual((row["payout"], row["brief"], row["id"]), (None, None, B))

    def test_unknown_pay_window_where_and_site(self):
        doc = TC.briefs_doc()
        doc["contracts"]["Gang_Eliminate_Agree"]["deadline"] = 300
        doc["sites"]["Example_Cave_002"]["where"] = "open"            # the two candidates disagree
        p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal="Gang_Eliminate_Agree",
                                                                    setting="foot", reward=None)
        row = tracker(p.st)["held"][0]
        self.assertEqual((row["payout"]["pay"], row["where"]), (None, None))
        self.assertEqual(row["time"], {"window": True, "text": "Delivery window: ?", "ends_ms": None})
        self.assertEqual(row["brief"]["site"]["where"], "?")


# ---------------------------------------------------------------------------- the pay's words

class PayWordsTest(unittest.TestCase):
    """The pay's order and words."""

    def setUp(self):
        self.ref = tables(self, pay=TC.PAY)

    def row(self, internal, reward=None, ref=None):
        p = Play(ref or self.ref).accept(B, VR.BOUNTY).set(B, internal=internal, reward=reward)
        return tracker(p.st), models(p.st)["now"]["contract"]     # these tables classify no title: Now's block

    def test_the_log_wins_without_est(self):
        m, blk = self.row("Guild_Bounty_Medium_01", reward=15250)       # record 20,000 and an estimate of 1
        self.assertEqual((m["held"][0]["payout"]["pay"], m["held"][0]["payout"]["pay_from"]), ("15,250 aUEC", "log"))
        self.assertEqual((blk["reward"], blk["payout"]["pay"], blk["est_from"]), ("15,250", "15,250 aUEC", None))
        self.assertIsNone(m["est_from"])

    def test_a_fixed_record_has_no_est(self):
        m, blk = self.row("Guild_Bounty_Medium_01")
        self.assertEqual((m["held"][0]["payout"]["pay"], m["held"][0]["payout"]["pay_from"]), ("20,000 aUEC", "record"))
        self.assertEqual((m["est_from"], blk["est_from"], blk["reward"]), (None, None, None))

    def test_an_estimate_says_est_and_names_its_source(self):
        m, blk = self.row("Guild_Bounty_Easy_01")
        self.assertEqual((m["held"][0]["payout"]["pay"], m["held"][0]["payout"]["pay_from"]), ("est. 15,000 aUEC", "estimate"))
        self.assertEqual((m["est_from"], blk["est_from"]), ("SCMDB, Dec 5", "SCMDB, Dec 5"))

    def test_pay_of_another_change_is_no_estimate(self):
        other = json.loads(json.dumps(TC.PAY))
        other["_meta"]["change"] = "13000000"
        m, blk = self.row("Guild_Bounty_Easy_01", ref=tables(self, pay=other))
        self.assertEqual((m["held"][0]["payout"]["pay"], m["est_from"], blk["est_from"]), (None, None, None))

    def test_a_figure_of_0_or_a_text_is_no_figure(self):
        doc = TC.briefs_doc()
        doc["contracts"]["Guild_Bounty_Medium_01"]["pay"] = 0
        doc["contracts"]["Guild_Bounty_VeryHard_01"]["pay"] = "90000"
        pay = json.loads(json.dumps(TC.PAY))
        pay["pay"].update({"Guild_Bounty_Medium_01": 0, "Guild_Bounty_VeryHard_01": 0})
        ref = tables(self, briefs=doc, pay=pay)
        for internal in ("Guild_Bounty_Medium_01", "Guild_Bounty_VeryHard_01"):
            with self.subTest(internal):
                m, _ = self.row(internal, ref=ref)
                self.assertEqual(m["held"][0]["payout"]["pay"], None)

    def test_rep_and_partial(self):
        doc = TC.briefs_doc()
        doc["contracts"]["Guild_Bounty_Hard_01"]["rep"] = 1250
        doc["contracts"]["Guild_Bounty_Hard_01"]["partial_pay"] = [[76, 99, 0.76], [51, 75, 0.45], [26, 50, 0.15]]
        m, _ = self.row("Guild_Bounty_Hard_01", ref=tables(self, briefs=doc))
        po = m["held"][0]["payout"]
        self.assertEqual(po["rep"], "+1,250 with Example Guild")
        self.assertEqual(po["partial"], "Pays 76% at 76 to 99% done, 45% at 51 to 75%, 15% at 26 to 50%")
        self.assertEqual(po["blueprints"], "25%: one of 12 in Example Pool B")


# ---------------------------------------------------------------------------- a deadline as a window, no figure

class WindowTest(unittest.TestCase):
    def test_a_deadline_is_a_window_with_no_figure(self):
        doc = TC.briefs_doc()
        doc["contracts"]["Guild_Bounty_Easy_01"].update(deadline=7321, expected=8467)
        p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
        m = tracker(p.st)
        self.assertEqual(m["held"][0]["time"], {"window": True, "text": "Delivery window: ?", "ends_ms": None})
        blk = models(p.st)["now"]["contract"]
        self.assertEqual(blk["time"], m["held"][0]["time"])
        self.assertFalse(views.DEADLINE_CHECKED)
        for t in itertools.chain(texts(m), texts(blk)):
            for fig in ("7321", "7,321", "8467", "8,467"):
                self.assertNotIn(fig, t)


# ---------------------------------------------------------------------------- the site's facts, ruling U67's site

class SiteWordsTest(unittest.TestCase):
    """The site's five lines; a disagreeing `where`; the site of no candidate (U67)."""

    def site(self, doc, text=None, setting="foot", internal="Gang_Eliminate_Agree"):
        p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY)
        if text:
            p.obj(B, text, "o1", WORK)
        p.set(B, internal=internal, setting=setting)
        return tracker(p.st)["held"][0]["brief"]["site"]

    def test_the_five_own_lines(self):
        cases = (("no people", (None, None), "No people of the site's own"),
                 ("not hostile", ({"groups": 1, "not_hostile": True}, {"groups": 1, "not_hostile": True}),
                  "The site's own people are not hostile by default"),
                 ("hostile", ({"groups": 1, "not_hostile": False}, {"groups": 1, "not_hostile": False}),
                  "The site's own people are hostile by default"),
                 ("if any", (None, {"groups": 1, "not_hostile": False}),
                  "The site's own people, if any, are hostile by default"),
                 ("unknown", ({"groups": 1, "not_hostile": True}, {"groups": 1, "not_hostile": False}), "?"))
        for name, (a, c), words in cases:
            with self.subTest(name):
                doc = TC.briefs_doc()
                doc["sites"]["Example_Outpost_001"]["own"] = a
                doc["sites"]["Example_Cave_002"]["own"] = c
                self.assertEqual(self.site(doc), {"where": "Indoors", "own": words, "candidates": "2 sites"})

    def test_where_words_and_one_site(self):
        doc = TC.briefs_doc()
        self.assertEqual(self.site(doc, "Go to Example Field", internal="Gang_Eliminate_Differ"),
                         {"where": "In the open", "own": "The site's own people are not hostile by default",
                          "candidates": "1 site"})
        self.assertEqual(self.site(doc, internal="Gang_Eliminate_Differ")["where"], "?")
        self.assertIsNone(tables(self).site_for("Gang_Eliminate_NoList", None))
        p = Play(tables(self)).accept(B, VR.BOUNTY).set(B, internal="Gang_Eliminate_Agree", setting="ship")
        self.assertIsNone(tracker(p.st)["held"][0]["brief"]["site"], "a site only on an on-foot contract")

    def test_mx_r5_partly_indoors(self):
        """Stage MIX (MX-R5): every candidate "mixed" gives `brief.site.where` "Partly indoors"
        (`views.SITE_WHERE`); "mixed" beside "open", and "mixed" beside "indoors", give "?" (`site_for`'s
        rule: no word merges two); a place that picks the one mixed site gives its word."""
        doc = TC.briefs_doc()
        for k in ("Example_Outpost_001", "Example_Cave_002"):
            doc["sites"][k]["where"] = "mixed"
        self.assertEqual(self.site(doc), {"where": "Partly indoors", "own": "The site's own people are hostile by default",
                                          "candidates": "2 sites"})
        self.assertEqual(self.site(doc, internal="Gang_Eliminate_Differ")["where"], "?", "mixed and open")
        self.assertEqual(self.site(doc, "Go to Example Field", internal="Gang_Eliminate_Differ")["where"], "In the open")
        doc = TC.briefs_doc()
        doc["sites"]["Example_Outpost_001"]["where"] = "mixed"
        self.assertEqual(self.site(doc)["where"], "?", "mixed and indoors")
        self.assertEqual(self.site(doc, "Go to Remote Outpost near Example Moon", internal="Gang_Eliminate_Differ")["where"],
                         "Partly indoors")
        self.assertEqual(self.site(doc, "Go to Example Cave")["where"], "Indoors")
        self.assertEqual(views.SITE_WHERE, {"indoors": "Indoors", "mixed": "Partly indoors", "open": "In the open"})

    def test_no_candidate_for_the_place_gives_every_site_and_none_with_none(self):
        doc = TC.briefs_doc()
        self.assertEqual(self.site(doc, "Go to Nowhere Known")["candidates"], "2 sites")
        doc["contracts"]["Gang_Eliminate_Agree"]["sites"] = []
        self.assertIsNone(self.site(doc, "Go to Nowhere Known"))

    def test_the_place_handed_over_is_before_its_cut(self):
        ref = tables(self)
        long_place = "Example Cave " + "Z" * 187                       # 200 characters
        p = Play(ref).accept(B, VR.BOUNTY).obj(B, "Go to " + long_place, "o1", WORK)
        p.set(B, internal="Gang_Eliminate_Agree", setting="foot")
        with mock.patch.object(type(ref), "site_for", wraps=ref.site_for) as spy:
            row = tracker(p.st)["held"][0]
        self.assertEqual(len(row["where"]["text"]), views.MAX_NAME_TEXT)
        self.assertTrue(row["where"]["text"].endswith("…"))
        self.assertEqual(spy.call_args_list[0][0][1], long_place)


# ---------------------------------------------------------------------------- ruling U67

class BriefWordsTest(unittest.TestCase):
    def row(self, doc, internal="Guild_Bounty_Easy_01", **fields):
        p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal=internal, **fields)
        return tracker(p.st)

    def test_needs_by_the_band(self):
        top = 5
        for band, want in (([0, top], None), ([2, top], "Journeyman or higher"), ([2, 4], "Journeyman to Hunter"),
                           ([3, 3], "Tracker only"), ([2, 9], None), ([None, 3], None), ([4, 2], None)):
            with self.subTest(band=band):
                doc = TC.briefs_doc()
                doc["contracts"]["Guild_Bounty_Easy_01"]["rank"] = band
                self.assertEqual(self.row(doc)["held"][0]["brief"]["needs"], want)

    def test_group_law_shape_scales_and_marks(self):
        doc = TC.briefs_doc()
        doc["contracts"]["Guild_Bounty_Easy_01"].update(risk=7, mental=2,
                                                        marks={"from_start": True, "at_percent_left": 34})
        doc["contracts"]["Guild_Bounty_Hard_01"].update(mental=None, risk=3, skill=3)
        m = self.row(doc)
        br = m["held"][0]["brief"]
        self.assertEqual((br["group"], br["law"], br["shape"], br["solo"], br["risk"], br["marks"]),
                         ("Not soloable", "Lawful", "Ship bounty", "Step two", "Without help all die",
                          "From the start; at 34% left"))
        br = self.row(doc, internal="Guild_Bounty_Hard_01")["held"][0]["brief"]
        self.assertEqual((br["group"], br["solo"], br["marks"]), (None, None, None))
        for t in texts(m):
            self.assertNotRegex(t.lower(), r"\byou(r)?\b")

    def test_pools(self):
        doc = TC.briefs_doc()
        bps = doc["contracts"]["Guild_Bounty_Easy_01"]
        for chances, want in (((0.25, 1.0, 1.0), "25 to 100%: 3 pools: Pool One (12), Pool Two (4), +1 more"),
                              ((1.0, 1.0, 1.0), "100%: 3 pools: Pool One (12), Pool Two (4), +1 more"),
                              ((None, None, None), "3 pools: Pool One (12), Pool Two (4), +1 more")):
            with self.subTest(chances=chances):
                bps["blueprints"] = [TC._bp("Pool_One", 12, chances[0]), TC._bp("Pool_Two", 4, chances[1]),
                                     TC._bp("Pool_Three", 3, chances[2])]
                self.assertEqual(self.row(doc)["held"][0]["payout"]["blueprints"], want)
        bps["blueprints"] = [{"pool": "Example_Pool_" + "Q" * 60, "size": 12}]
        self.assertEqual(self.row(doc)["held"][0]["payout"]["blueprints"], "one of 12 in Example Pool " + "Q" * 26 + "…")


# ---------------------------------------------------------------------------- U66, U68, U74

def ledger_of(n, pin_at=None):
    rows = [{"id": mid(100 + i), "title": "Old Haul %d" % i, "giver": "Example Shipping", "kind": "hauling",
             "view": "cargo", "internal": None, "accepted": None, "done": 1, "open": 1, "failed": 0} for i in range(n)]
    return {"carried": {"session_end": "2026-11-29T20:14:00-08:00", "rows": rows}, "history": None,
            "bought": None, "ships": []}


class EndedAndCarriedTest(unittest.TestCase):
    def test_u68_an_ended_contract_shows_only_the_logs_pay(self):
        ref = tables(self, pay=TC.PAY)
        p = Play(ref).accept(B, VR.BOUNTY).accept(H, VR.HAUL).set(B, internal="Guild_Bounty_Medium_01")
        p.end(B).end(H)
        p.set(H, reward=15250.0)
        m = tracker(p.st)
        self.assertGreater(p.st.contracts[H]["ended"], p.st.contracts[B]["ended"])
        self.assertEqual([(r["title"], r["end"], r["pay"]) for r in m["ended"]["rows"]],
                         [(VR.HAUL, "Complete", "15,250 aUEC"), (VR.BOUNTY, "Complete", None)])
        self.assertTrue(all(r["text"] for r in m["ended"]["rows"]))
        self.assertEqual(m["ended"]["more"], 0)

    def test_ended_limit_order_and_words(self):
        p = many(views.MAX_ENDED + 2)
        for i in range(views.MAX_ENDED + 2):
            p.end(mid(i))
        p.set(mid(0), status="withdrawn").set(mid(1), status="odd word")
        m = tracker(p.st)
        self.assertEqual(len(m["ended"]["rows"]), views.MAX_ENDED)
        self.assertEqual(m["ended"]["more"], 2)
        self.assertEqual(m["ended"]["rows"][0]["title"], "%s %d" % (VR.HAUL, views.MAX_ENDED + 1), "the newest end first")
        q = many(2)
        q.end(mid(0)).end(mid(1))
        q.set(mid(0), status="withdrawn").set(mid(1), status="odd word")
        self.assertEqual([r["end"] for r in tracker(q.st)["ended"]["rows"]], ["Odd word", "Withdrawn"])

    def test_carried_limit_and_a_held_id_is_not_drawn(self):
        m = tracker(Play().st, ledger=ledger_of(views.MAX_CARRIED_ROWS + 1))
        self.assertEqual((len(m["carried"]["rows"]), m["carried"]["more"]), (views.MAX_CARRIED_ROWS, 1))
        self.assertEqual(m["carried"]["rows"][0]["progress"], "1 of 2 done")
        p = Play().accept(mid(100), VR.HAUL)
        m = tracker(p.st, ledger=ledger_of(2))
        self.assertEqual(ids(m["carried"]["rows"]), [mid(101)])
        self.assertEqual(ids(m["held"]), [mid(100)], "held once and nowhere else")
        self.assertNotIn(mid(100), [r["id"] for r in m["carried"]["rows"]])

    def test_u74_the_pins_row_first_in_carried_and_in_last(self):
        n = views.MAX_CARRIED_ROWS + 2
        led = ledger_of(n)
        m = tracker(Play().st, ledger=led, pin=mid(100 + n - 1))
        self.assertEqual((m["carried"]["rows"][0]["id"], m["carried"]["rows"][0]["pinned"], m["carried"]["more"]),
                         (mid(100 + n - 1), True, 2))
        self.assertEqual([r["pinned"] for r in m["carried"]["rows"][1:]], [False] * (views.MAX_CARRIED_ROWS - 1))
        p = many(views.MAX_CARRIED_ROWS + 1)
        oldest = p.st.current_contracts()[-1]["mission_id"]
        m = tracker(p.st, live=False, pin=oldest)
        self.assertEqual((m["last"]["rows"][0]["id"], m["last"]["rows"][0]["pinned"], m["last"]["more"]), (oldest, True, 1))
        for t in itertools.chain(texts(m), texts(tracker(Play().st, ledger=led, pin=mid(100)))):
            self.assertNotIn("aiting", t)


# ---------------------------------------------------------------------------- addendum T426: U78, U80

class AddendumT426Test(unittest.TestCase):
    """U78: `where` asks the row's own objective first, `current` says whose place it is. U80:
    `brief.unlawful` and an ended row's `tone`."""

    def test_u78_the_drawn_stop_names_the_place(self):
        p = Play().accept(H, VR.HAUL)
        p.obj(H, "Collect Data Probe From Alpha Station", "s1", 1)
        p.obj(H, "Deliver Data Probe To Bravo Station", "s2", 1)
        p.obj(H, "Deliver Data Probe To Charlie Station", "s3", 1)
        self.assertEqual([(o.get("stop") or {}).get("place") for o in p.st.contracts[H]["objectives"]],
                         ["Alpha Station", "Bravo Station", "Charlie Station"])
        row = tracker(p.st)["held"][0]
        self.assertEqual(row["objective"]["text"], "Collect Data Probe From Alpha Station")
        self.assertEqual(row["where"], {"text": "Alpha Station", "from": "objective", "current": True})
        p.done(H, "Collect Data Probe From Alpha Station", "s1")
        row = tracker(p.st)["held"][0]
        self.assertEqual(row["objective"]["text"], "Deliver Data Probe To Bravo Station")
        self.assertEqual(row["where"], {"text": "Bravo Station", "from": "objective", "current": True})

    def test_u78_another_objectives_place_and_the_site(self):
        ref = tables(self)
        p = Play(ref).accept(B, VR.BOUNTY).obj(B, "Go to Example Yard", "o1", WORK)
        p.done(B, "Go to Example Yard", "o1").obj(B, "Neutralize Example Target", "o2")
        p.set(B, internal="Gang_Eliminate_Agree", setting="foot")
        with mock.patch.object(type(ref), "site_for", wraps=ref.site_for) as spy:
            row = tracker(p.st)["held"][0]
        self.assertEqual(row["objective"]["text"], "Neutralize Example Target")
        self.assertEqual(row["where"], {"text": "Example Yard", "from": "objective", "current": False})
        self.assertEqual(spy.call_args_list[0][0][1], "Example Yard")
        self.assertEqual(row["brief"]["site"], {"where": "Indoors", "own": "The site's own people are hostile by default",
                                                "candidates": "2 sites"}, "no site fits the yard: every site")

    def test_u78_no_place_named(self):
        p = Play().accept(B, VR.BOUNTY).obj(B, "Neutralize Example Target", "o1", WORK)
        self.assertIsNone(tracker(p.st)["held"][0]["where"])

    def test_u80_unlawful(self):
        for lawful, want in ((True, False), (False, True), (None, None)):
            with self.subTest(lawful=lawful):
                doc = TC.briefs_doc()
                fam = doc["contracts"]["Guild_Bounty_Easy_01"]["family"]
                doc["families"][fam]["lawful"] = lawful
                p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
                br = tracker(p.st)["held"][0]["brief"]
                self.assertIs(br["unlawful"], want)
                self.assertEqual(br["law"] is None, want is None)

    def test_u80_tone(self):
        p = many(3)
        p.end(mid(0))
        p.ev(E.MissionEnded, mission_id=mid(1), completion="Fail", reason="x")
        p.ev(E.MissionEnded, mission_id=mid(2), completion="Abandon", reason="Player left")
        rows = tracker(p.st)["ended"]["rows"]
        self.assertEqual([(r["end"], r["tone"]) for r in rows], [("Abandoned", None), ("Failed", "bad"), ("Complete", "ok")])


# ---------------------------------------------------------------------------- review T429, fix round T431

class ReviewT429Test(unittest.TestCase):
    """Review T429's findings and the lead's rulings on them (Dec 6): `est_from` in a guard of its own
    (F1 of the fix brief), the five mutants the tests let through (F2), an award below 0 (F4), a
    withdrawn objective and `where` (F5), a pool's chance out of range and a pool with no size or name
    (F6), one threshold's partial pay (choice 3), a carried row with no title (choice 4)."""

    def test_f1_a_raising_pay_source_costs_est_from_only(self):
        ref = tables(self, pay=TC.PAY)
        p = Play(ref).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")      # an estimate of 15,000
        with mock.patch.object(type(ref), "pay_source", side_effect=RuntimeError("broken pay doc")):
            m, blk = tracker(p.st), models(p.st)["now"]["contract"]
        self.assertIsNone(m["est_from"])
        self.assertEqual((m["held"][0]["id"], m["held"][0]["payout"]["pay"]), (B, "est. 15,000 aUEC"))
        self.assertIsNone(blk["est_from"])
        self.assertEqual((blk["id"], blk["payout"]["pay"], blk["n"]), (B, "est. 15,000 aUEC", 1))

    def test_f2a_a_record_figure_counts_only_when_its_pay_kind_is_fixed(self):
        doc = TC.briefs_doc()
        doc["contracts"]["Guild_Bounty_Hard_01"].update(pay=50250, pay_kind="calculated")    # estimate 45,000
        doc["contracts"]["Guild_Bounty_Easy_01"].update(pay=50250, pay_kind=None)
        for pay, internal, want in ((TC.PAY, "Guild_Bounty_Hard_01", ("est. 45,000 aUEC", "estimate")),
                                    (None, "Guild_Bounty_Hard_01", (None, None)),
                                    (None, "Guild_Bounty_Easy_01", (None, None))):
            with self.subTest(pay=bool(pay), internal=internal):
                p = Play(tables(self, briefs=doc, pay=pay)).accept(B, VR.BOUNTY).set(B, internal=internal)
                po = tracker(p.st)["held"][0]["payout"]
                self.assertEqual((po["pay"], po["pay_from"]), want)

    def test_f2b_only_step_7_is_not_soloable(self):
        for key in ("mental", "risk", "skill"):
            for step, want in ((7, "Not soloable"), (8, None), (6, None)):
                with self.subTest(key=key, step=step):
                    doc = TC.briefs_doc()
                    doc["contracts"]["Guild_Bounty_Easy_01"].update(mental=2, risk=3, skill=None)
                    doc["contracts"]["Guild_Bounty_Easy_01"][key] = step
                    p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
                    self.assertEqual(tracker(p.st)["held"][0]["brief"]["group"], want)

    def test_f2c_head_kinds_the_most_first_then_a_to_z(self):
        p = many(4)
        for i, word in enumerate(("Zeta", "Beta", "Zeta", "Alpha")):
            p.set(mid(i), type_name=word)
        self.assertEqual(tracker(p.st)["head"]["kinds"], "2 zeta, 1 alpha, 1 beta")

    def test_f2d_at_percent_left_alone_has_its_capital(self):
        for marks, want in (({"from_start": None, "at_percent_left": 34}, "At 34% left"),
                            ({"at_percent_left": 34}, "At 34% left"),
                            ({"from_start": False, "at_percent_left": 34}, "Not from the start; at 34% left")):
            with self.subTest(marks=marks):
                doc = TC.briefs_doc()
                doc["contracts"]["Guild_Bounty_Easy_01"]["marks"] = marks
                p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
                self.assertEqual(tracker(p.st)["held"][0]["brief"]["marks"], want)

    def _award(self, reward, internal):
        p = Play(tables(self, pay=TC.PAY)).accept(B, VR.BOUNTY).set(B, internal=internal, reward=reward)
        return tracker(p.st), models(p.st)["now"]["contract"], p

    def test_f2e_f4_a_logged_award_of_0_is_a_figure(self):
        m, blk, p = self._award(0, "Guild_Bounty_Medium_01")           # a fixed record of 20,000, an estimate of 1
        po = m["held"][0]["payout"]
        self.assertEqual((po["pay"], po["pay_from"], m["est_from"]), ("0 aUEC", "log", None))
        self.assertEqual((blk["reward"], blk["payout"]["pay"], blk["est_from"]), ("0", "0 aUEC", None))
        p.end(B)
        self.assertEqual(tracker(p.st)["ended"]["rows"][0]["pay"], "0 aUEC")

    def test_f4_a_logged_award_below_0_is_as_none(self):
        for internal in ("Guild_Bounty_Hard_01", "Guild_Bounty_Medium_01", "Story_Example_01"):
            with self.subTest(internal=internal):
                m, blk, p = self._award(-500, internal)
                m0, blk0, _ = self._award(None, internal)
                self.assertEqual(m["held"], m0["held"])
                self.assertEqual(m["est_from"], m0["est_from"])
                self.assertIsNone(blk["reward"])
                self.assertEqual({k: blk[k] for k in ("reward", "payout", "est_from")},
                                 {k: blk0[k] for k in ("reward", "payout", "est_from")}, "the block and the row agree")
                p.end(B)
                self.assertIsNone(tracker(p.st)["ended"]["rows"][0]["pay"])
        m, blk, _ = self._award(-500, "Guild_Bounty_Hard_01")
        self.assertEqual((blk["payout"]["pay"], blk["est_from"]), ("est. 45,000 aUEC", "SCMDB, Dec 5"))

    def test_f5_a_withdrawn_objective_is_never_where(self):
        ref = tables(self)
        p = Play(ref).accept(B, VR.BOUNTY).obj(B, "Go to Example Yard", "o1", WORK)
        p.ev(E.ObjectiveWithdrawn, 1.0, text="Go to Example Yard", mission_id=B, objective_id="o1")
        p.obj(B, "Neutralize Example Target", "o2").set(B, internal="Gang_Eliminate_Agree", setting="foot")
        self.assertEqual([o["state"] for o in p.st.contracts[B]["objectives"]], ["withdrawn", "active"])
        with mock.patch.object(type(ref), "site_for", wraps=ref.site_for) as spy:
            row = tracker(p.st)["held"][0]
        self.assertIsNone(row["where"])
        self.assertEqual(row["progress"]["text"], "0 of 1 done")
        self.assertIsNone(spy.call_args_list[0][0][1], "no place: site_for is asked for every site")
        self.assertEqual(row["brief"]["site"]["candidates"], "2 sites")
        q = Play().accept(B, VR.BOUNTY).obj(B, "Go to Example Yard", "o1", WORK)
        q.ev(E.ObjectiveWithdrawn, 1.0, text="Go to Example Yard", mission_id=B, objective_id="o1")
        self.assertIsNone(tracker(q.st)["held"][0]["where"], "the withdrawn objective alone")
        q.obj(B, "Go to Other Yard", "o2").done(B, "Go to Other Yard", "o2")
        self.assertEqual(tracker(q.st)["held"][0]["where"], {"text": "Other Yard", "from": "objective", "current": False})

    def test_f6_pools_out_of_range_and_unknown_read_question_marks(self):
        doc = TC.briefs_doc()
        row = doc["contracts"]["Guild_Bounty_Easy_01"]
        for bps, want in (([TC._bp("Example_Pool", 12, 1.5)], "?: one of 12 in Example Pool"),
                          ([TC._bp("Example_Pool", 12, -0.25)], "?: one of 12 in Example Pool"),
                          ([TC._bp("Pool_One", 12, 0.25), TC._bp("Pool_Two", 4, 1.5)], "?: 2 pools: Pool One (12), Pool Two (4)"),
                          ([TC._bp("Example_Pool", 12, 1.0)], "100%: one of 12 in Example Pool"),
                          ([{"pool": None, "size": None, "chance": 0.25}], "25%: one of ? in ?"),
                          ([{"pool": "Example_Pool", "chance": 0.25}, {"size": 4, "chance": 0.25}],
                           "25%: 2 pools: Example Pool (?), ? (4)")):
            with self.subTest(bps=bps):
                row["blueprints"] = bps
                p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Easy_01")
                self.assertEqual(tracker(p.st)["held"][0]["payout"]["blueprints"], want)

    def test_choice_3_one_thresholds_partial_pay(self):
        doc = TC.briefs_doc()
        doc["contracts"]["Guild_Bounty_Hard_01"]["partial_pay"] = [[76, 76, 0.5]]
        p = Play(tables(self, briefs=doc)).accept(B, VR.BOUNTY).set(B, internal="Guild_Bounty_Hard_01")
        self.assertEqual(tracker(p.st)["held"][0]["payout"]["partial"], "Pays 50% at 76% done")

    def test_choice_4_a_carried_row_with_no_title(self):
        led = ledger_of(3)
        led["carried"]["rows"][0]["title"] = None
        led["carried"]["rows"][1].update(title=None, internal="Example_Internal_Haul")
        rows = tracker(Play().st, ledger=led)["carried"]["rows"]
        self.assertEqual([r["title"] for r in rows], ["Untitled contract", "Example_Internal_Haul", "Old Haul 2"])


# ---------------------------------------------------------------------------- board

class TrackerKeysTest(unittest.TestCase):
    """T456 (stage TR2): the keys the tracker's page draws that the model gave only as words. The
    numbers of `count` (`obj_n`, `obj_of`) on the block and in the row's `objective`, null exactly
    when `count` is; and "N of M done" on the block as the row has it (`progress`)."""

    def five(self):
        """A bounty with five objectives: the fourth open, the rest done, and a sixth withdrawn."""
        p = Play().accept(B, VR.BOUNTY)
        for i in range(1, 7):
            p.obj(B, "Example step %d" % i, "o%d" % i, WORK if i == 1 else 1.0)
        for i in (1, 2, 3, 5):
            p.done(B, "Example step %d" % i, "o%d" % i)
        p.st.contracts[B]["objectives"][5]["state"] = "withdrawn"   # never counted, as `count` leaves it out
        return p

    def blocks(self, st, mid=B):
        return {v: m["contract"] for v, m in models(st).items() if (m.get("contract") or {}).get("id") == mid}

    def test_the_numbers_and_the_done_words_on_the_row_and_every_block(self):
        st = self.five().st
        row = tracker(st)["held"][0]
        self.assertEqual(row["objective"], {"text": "Example step 4", "count": "Objective 4 of 5",
                                            "obj_n": 4, "obj_of": 5})
        self.assertEqual(row["progress"], {"done": 4, "open": 1, "failed": 0, "text": "4 of 5 done"})
        blocks = self.blocks(st)
        self.assertEqual(set(blocks), {"now", "mission", "combat"})
        for v, blk in blocks.items():
            for k in OLD_KEYS + NEW_KEYS + TR2_KEYS:
                self.assertIn(k, blk, (v, k))
            # the place in the whole list, not in the window (Now's compact block shows 3 rows)
            self.assertEqual((blk["count"], blk["obj_n"], blk["obj_of"]), ("Objective 4 of 5", 4, 5), v)
            self.assertEqual(blk["progress"], row["progress"], v)
            self.assertEqual(blk["progress"]["text"], "4 of 5 done", v)
        self.assertLess(len(blocks["now"]["objectives"]), 5, "the compact window cuts rows")

    def test_null_exactly_when_count_is_null(self):
        cases = {
            "no objective seen": Play().accept(B, VR.BOUNTY),
            "one objective": Play().accept(B, VR.BOUNTY).obj(B, "Example step 1", "o1", WORK),
            "every objective done": Play().accept(B, VR.BOUNTY).obj(B, "Example step 1", "o1", WORK)
                                          .obj(B, "Example step 2", "o2").done(B, "Example step 1", "o1")
                                          .done(B, "Example step 2", "o2"),
            "two of three": Play().accept(B, VR.BOUNTY).obj(B, "Example step 1", "o1", WORK)
                                  .obj(B, "Example step 2", "o2").obj(B, "Example step 3", "o3")
                                  .done(B, "Example step 1", "o1").done(B, "Example step 3", "o3"),
            "four of five": self.five(),
        }
        seen = set()
        for name, p in cases.items():
            with self.subTest(name):
                row = tracker(p.st)["held"][0]
                obj = row["objective"]
                if obj is not None:
                    self.assertEqual(obj["count"] is None, obj["obj_n"] is None)
                    self.assertEqual(obj["count"] is None, obj["obj_of"] is None)
                for v, blk in self.blocks(p.st).items():
                    self.assertEqual(blk["count"] is None, blk["obj_n"] is None, v)
                    self.assertEqual(blk["count"] is None, blk["obj_of"] is None, v)
                    self.assertEqual(blk["count"], (obj or {}).get("count"), v)
                    if blk["count"] is not None:
                        self.assertIs(type(blk["obj_n"]), int)
                        self.assertIs(type(blk["obj_of"]), int)
                        self.assertEqual(blk["count"], "Objective %d of %d" % (blk["obj_n"], blk["obj_of"]), v)
                        seen.add((blk["obj_n"], blk["obj_of"]))
                    self.assertEqual(blk["progress"], row["progress"], v)
        self.assertEqual(seen, {(2, 3), (4, 5)})
        none = self.blocks(cases["no objective seen"].st)["combat"]
        self.assertEqual((none["obj_n"], none["obj_of"], none["progress"]["text"]), (None, None, None))
        self.assertEqual(self.blocks(cases["every objective done"].st)["combat"]["progress"]["text"], "2 of 2 done")
        self.assertEqual(self.blocks(cases["two of three"].st)["combat"]["progress"]["text"], "2 of 3 done")


class BoardContextTest(unittest.TestCase):
    """board._build puts the ledger hint and `caught_up` on the views' context; the view stays off."""

    def test_the_two_attributes(self):
        p = Play().accept(B, VR.BOUNTY)
        seen = []
        real = views.model

        def spy(ctx, view, chosen=None):
            seen.append((ctx.ledger, ctx.caught_up))
            return real(ctx, view, chosen)
        with mock.patch.object(views, "model", side_effect=spy):
            board.build(p.st, None, None, p.t + 5, hints={"ledger": LEDGER, "caught_up": True})
            board.build(p.st, None, None, p.t + 5, hints={"ledger": "x", "caught_up": 1})
            board.build(p.st, None, None, p.t + 5)
        self.assertEqual(seen, [(LEDGER, True), (None, False), (None, False)])
        ctx = views.Ctx(p.st, None, rules.Facts(p.st, None, True), p.t)
        self.assertEqual((ctx.ledger, ctx.caught_up), (None, False))

    def test_the_view_is_on(self):
        """Since stage TR2 (ruling U70), as committed with nothing patched: a bounty and a haul held,
        nothing pinned or worked, and the board shows the tracker with its own model. Until TR2 this
        test held the view off."""
        self.assertIn("contracts", plan.VIEWS)
        self.assertIs(rules.TRACKER_ON, True)
        p = Play().accept(B, VR.BOUNTY).accept(H, VR.HAUL, 300)
        out = board.build(p.st, None, None, p.t + 5)
        self.assertEqual(out["view"]["name"], "contracts")
        self.assertEqual(out["model"]["view"], "contracts")
        self.assertEqual((out["model"]["head"]["held"], len(out["model"]["held"])), (2, 2))
        self.assertIs(views.MODELS["contracts"], views.contracts_view)


if __name__ == "__main__":
    unittest.main()
