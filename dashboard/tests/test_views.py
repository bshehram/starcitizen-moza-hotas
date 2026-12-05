"""Stage 3's payload (board.build): the view rules in order on real sessions and built ones, the
alerts and timers by event time (a restart raises nothing old), the hand pick, and the models.

Tests on a `built_*.log` say "unverified" in their names: those line shapes come from the
game's text and other tools' parsers, not from a log of the user's (dashboard/SURVEY.md)."""
import json
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib
from scdash import board, pipeline, timeline
from scdash import plan as P
from scdash.refdata import RefData
from scdash.state import State
from scdash.words import clock, parse_time

NAMES = timeline.load_names()
PACIFIC = timezone(timedelta(hours=-8), "PST")
T = parse_time


def read(name):
    return pipeline.read_whole(lib.sample_path(name), NAMES)


def plan_of(raw):
    plan, skipped = P.normalize(raw)
    assert not skipped, skipped
    return plan


# A plan written for the afternoon of 2026-11-26 (samples/run_a.log): Tungsten at ARC-L4, refined
# at MIC-L2, the OX hauls the lots home to New Babbage.
RUN_A = plan_of({
    "updated": "2026-11-26T15:00:00-08:00",
    "objectives": [{"id": "ore", "title": "Ore for the drives", "status": "in_progress",
                    "next_step": "Run A: Tungsten at ARC-L4",
                    "materials": [{"name": "Tungsten", "need_scu": 2.22, "held_scu": 0.4, "min_quality": 600}]}],
    "runs": [{"id": "run-a", "name": "Run A", "kind": "mining", "status": "in_progress", "targets": ["Tungsten"],
              "legs": [{"to": "ARC-L4 field", "codes": ["LOC_RR_S3_L4"], "view": "mining", "do": "Mine Tungsten"},
                       {"to": "MIC-L2", "codes": ["LOC_RR_S4_L2", "RR_MIC_L2"], "view": "refinery", "refine": ["Tungsten"]},
                       {"to": "New Babbage", "codes": ["NewBabbage_LOC", "Stanton4_NewBabbage"], "view": "cargo",
                        "do": "Haul the lots home"}]}],
    "timers": [{"id": "old", "kind": "refinery", "label": "Tungsten", "location": "MIC-L2",
                "ready_at": "2026-11-26T16:20:00-08:00"},
               {"id": "new", "kind": "refinery", "label": "Beryl", "location": "MIC-L2 Long Forest Station",
                "ready_at": "2026-11-26T18:00:00-08:00"}]})


def views_over(events, plan=None, user=None, names=NAMES, ref=None):
    """[(view, rule, event kind, time)] each time the chosen view changes, replaying the events."""
    st = State(names, ref)
    out = []
    for ev in events:
        st.apply(ev)
        p = board.build(st, plan, user, ev.t, game_running=True)
        if not out or out[-1][0] != p["view"]["name"]:
            out.append((p["view"]["name"], p["view"]["rule"], ev.kind, clock(ev.t, PACIFIC)))
    return out, st


class RunAViewsTest(unittest.TestCase):
    """A real mining session with a plan written for it: Preflight, Travel, Mining, Refinery."""

    @classmethod
    def setUpClass(cls):
        cls.r = read("run_a.log")
        cls.seq, cls.st = views_over(cls.r.events, RUN_A)

    def test_views_in_order_at_the_right_events(self):
        self.assertEqual(self.seq, [
            ("preflight", "menu", "session_start", "3:11:20 PM"),
            ("now", "else", "spawned", "3:13:32 PM"),                  # in the world, nothing yet
            ("mining", "ship", "channel_joined", "3:16:55 PM"),        # boarded the Golem, a mining ship
            ("travel", "travel", "quantum_target", "3:19:04 PM"),
            ("mining", "leg", "quantum_arrived", "3:22:51 PM"),        # the run's first leg
            ("travel", "travel", "quantum_target", "3:58:41 PM"),
            ("refinery", "leg", "quantum_arrived", "4:03:04 PM"),      # its second
            ("travel", "travel", "quantum_target", "4:26:16 PM"),
            ("cargo", "leg", "inventory_location", "4:29:05 PM"),      # home with the lots
            ("preflight", "menu", "disconnected", "4:37:29 PM"),       # back at the menu
            ("idle", "no_game", "quit", "4:37:29 PM"),
        ])

    def at(self, kind, when):
        st = State(NAMES)
        for ev in self.r.events:
            st.apply(ev)
            if ev.kind == kind and clock(ev.t, PACIFIC) == when:
                return st, board.build(st, RUN_A, {}, ev.t, game_running=True, tz=PACIFIC)
        raise AssertionError("no %s at %s" % (kind, when))

    def test_the_models_on_the_way(self):
        _, p = self.at("quantum_target", "3:19:04 PM")
        m = p["model"]
        self.assertEqual((m["dest"]["short"], m["run"]), ("ARC-L4", "Run A"))
        self.assertEqual([x["state"] for x in m["legs"]], ["now", "later", "later"])
        self.assertIn("Take rocks at 600 and up.", m["arrive"])
        self.assertEqual(p["strip"]["where"]["text"], "To ARC-L4")
        _, p = self.at("quantum_arrived", "3:22:51 PM")
        m = p["model"]
        ore = m["ores"][0]
        self.assertEqual((ore["name"], ore["take"], ore["reads"][0]["scan"]), ("Tungsten", "600+", "11,610"))
        self.assertEqual(m["spot"], "arc-l4-field")
        self.assertEqual(m["goal"]["items"][0]["note"], "1.82 to go")
        self.assertEqual(m["controls"]["mode"], "mining")
        _, p = self.at("quantum_arrived", "4:03:04 PM")
        m = p["model"]
        self.assertEqual(m["station"]["short"], "MIC-L2")
        self.assertEqual(m["method"]["name"], "Pyrometric Chromalysis")
        self.assertEqual([t["label"] for t in m["timers"]], ["Tungsten", "Beryl"])

    def test_cargo_sends_the_leg_s_next_step(self):
        """The Cargo view's `next` is the current leg's `do`, as Salvage sends it (T141): the page
        leads with it when no stop is under way. Before, the model had no `next` at all."""
        st, p = self.at("inventory_location", "4:29:05 PM")
        self.assertEqual((p["view"]["name"], p["view"]["rule"]), ("cargo", "leg"))
        m = p["model"]
        self.assertIsNone(m["this_stop"], "no contract stop: the next step is what leads")
        self.assertEqual(m["next"], "Haul the lots home")
        now = st.session["last_t"]
        picked = board.build(st, None, {"view": board.pick(st, None, "cargo", now=now)}, now,
                             game_running=True, tz=PACIFIC)
        self.assertEqual(picked["view"]["name"], "cargo", "picked by hand, with no plan")
        self.assertIn("next", picked["model"])
        self.assertIsNone(picked["model"]["next"], "no plan: no next step")

    def test_the_refinery_notice_clears_only_the_timer_it_can(self):
        notice = T("2026-11-26T16:21:31-08:00")
        p = board.build(self.st, RUN_A, {}, notice + 60, game_running=True, tz=PACIFIC)
        timers = {t["label"]: t for t in p["timers"]}
        self.assertEqual(timers["Tungsten"]["state"], "done")
        self.assertEqual(timers["Beryl"]["state"], "running")          # due at 6 PM: not this notice's
        self.assertIn("Work order complete", [a["title"] for a in p["alerts"]])


class RestartTest(unittest.TestCase):
    """BUILD-HISTORY §7 and §13: rereading a session raises no old alert, and an old completion notice
    does not clear a newer timer."""

    def test_reread_two_hours_later(self):
        r = read("run_a.log")
        later = T("2026-11-26T18:30:00-08:00")
        p = board.build(r.state, RUN_A, {}, later, game_running=True)
        self.assertEqual(p["alerts"], [])
        timers = {t["label"]: t["state"] for t in p["timers"]}
        self.assertEqual(timers, {"Tungsten": "done", "Beryl": "ready"})   # ready by its time, not cleared

    def test_a_reread_from_the_top_gives_the_same_payload(self):
        a = read("run_a.log")
        b = read("run_a.log")
        now = T("2026-11-26T16:22:00-08:00")
        self.assertEqual(board.build(a.state, RUN_A, {}, now), board.build(b.state, RUN_A, {}, now))

    def test_two_orders_at_one_station(self):
        r = read("run_a.log")
        plan = plan_of({"timers": [
            {"id": "a", "kind": "refinery", "label": "A", "location": "MIC-L2", "ready_at": "2026-11-26T16:15:00-08:00"},
            {"id": "b", "kind": "refinery", "label": "B", "location": "MIC-L2", "ready_at": "2026-11-26T16:10:00-08:00"},
            {"id": "c", "kind": "refinery", "label": "C", "location": "MIC-L1", "ready_at": "2026-11-26T16:00:00-08:00"}]})
        p = board.build(r.state, plan, {}, T("2026-11-26T16:30:00-08:00"))
        states = {t["label"]: t["state"] for t in p["timers"]}
        self.assertEqual(states, {"B": "done", "A": "ready", "C": "ready"})   # the earliest that fits


class CourierViewTest(unittest.TestCase):
    """A real courier contract (samples/courier.log) on the Cargo view, pickup then drop-off."""

    def test_cargo_with_pickup_then_drop_off(self):
        r = read("courier.log")
        st = State(NAMES)
        seen = {}
        for ev in r.events:
            st.apply(ev)
            # the accept notice, then both objectives in the same millisecond; then the pickup done
            if ev.kind in ("objective_new", "objective_complete") and ev.text.startswith("Collect Data Probe"):
                seen[ev.kind] = board.build(st, None, {}, ev.t)
        p = seen["objective_new"]
        self.assertEqual(p["view"]["rule"], "contract")
        stop = p["model"]["this_stop"]
        self.assertEqual((stop["big"], stop["unit"], stop["sub"]), ("Data Probe", "to pick up", "at HUR-L1 Green Glade Station"))
        stops = p["model"]["stops"]
        self.assertEqual([(s["kind"], s["place"]) for s in stops],
                         [("pickup", "HUR-L1 Green Glade Station"), ("dropoff", "HUR-L3 Thundering Express Station")])
        objs = p["model"]["contract"]["objectives"]
        self.assertEqual([o["state"] for o in objs], ["now", "next"])
        self.assertEqual(p["model"]["contract"]["giver"], "FTL Courier")
        p = seen["objective_complete"]
        stop = p["model"]["this_stop"]
        self.assertEqual((stop["big"], stop["unit"], stop["sub"]),
                         ("Data Probe", "to drop off", "at HUR-L3 Thundering Express Station"))
        self.assertEqual([o["state"] for o in p["model"]["contract"]["objectives"]], ["done", "now"])
        self.assertEqual(p["model"]["contract"]["count"], "Objective 2 of 2")
        self.assertEqual(p["model"]["contract_total"]["big"], "2")    # two stops, no SCU in a courier run


class BuiltViewsTest(unittest.TestCase):
    def last(self, name, plan=None):
        r = read(name)
        return r, board.build(r.state, plan, {}, r.state.session["last_t"] + 1, game_running=True)

    def test_hauling_on_cargo_with_its_stops_unverified_shape(self):
        _, p = self.last("built_hauling.log")
        m = p["model"]
        self.assertEqual(p["view"]["name"], "cargo")
        self.assertEqual([(s["index"], s["scu"], s["place"], s["state"]) for s in m["stops"]],
                         [(0, 16, "CRU-L1 Ambitious Dream Station", "done"), (1, 8, "Orison", "active")])
        self.assertEqual((m["this_stop"]["big"], m["this_stop"]["unit"]), ("8", "SCU off"))
        self.assertEqual(m["contract_total"], {"big": "24", "unit": "SCU", "sub": "in 2 stops"})
        self.assertEqual((m["grid"]["big"], m["grid"]["sub"]), ("64", "room to spare"))
        self.assertTrue(m["unverified"])
        self.assertIn("Medical Supplies", m["trade"]["bought"])

    def test_bounty_on_combat_in_a_ship_unverified_shape(self):
        _, p = self.last("built_bounty.log")
        m = p["model"]
        self.assertEqual((p["view"]["name"], m["on_foot"]), ("combat", False))
        self.assertEqual(m["where"], "Pilot seat · Origin M80")
        self.assertEqual((m["tally"]["destroyed"], m["tally"]["kills_verified"]), (2, False))
        self.assertEqual(m["controls"]["mode"], "combat")
        self.assertEqual(m["contract"]["setting"], "ship")
        self.assertEqual(m["law"]["jurisdiction"], "UEE jurisdiction")
        attacked = [a for a in p["alerts"] if a["kind"] == "Attacked"]
        self.assertEqual(attacked[0]["level"], "bad")
        self.assertNotIn("OtherPilot_7", json.dumps(p))

    def test_on_foot_combat_unverified_shape(self):
        _, p = self.last("built_onfoot.log")
        m = p["model"]
        self.assertEqual((p["view"]["name"], m["on_foot"], m["controls"], m["tally"]), ("combat", True, None, None))
        self.assertEqual(m["ship_left"]["name"], "Origin M80")
        self.assertEqual(m["health"], "Moderate injury: left arm, tier 2")
        self.assertEqual(m["contract"]["current"], "Neutralize Kade Ross")
        self.assertEqual(p["strip"]["ship"], {"icon": "walk", "text": "On foot"})

    def test_unknown_contract_on_mission_and_unmapped_unverified_shape(self):
        _, p = self.last("built_unknown.log")
        self.assertEqual(p["view"]["name"], "mission")
        self.assertEqual(p["model"]["contract"]["title"], "A Very Unusual Job")
        self.assertTrue(p["model"]["contract"]["unmapped"])
        self.assertEqual(p["unmapped_contracts"][0]["contract"], "Example_Unlisted_Contract")

    def test_failed_contract_shown_as_failed_unverified_shape(self):
        r, p = self.last("built_failed.log")
        titles = [a["title"] for a in p["alerts"]]
        self.assertIn("Contract failed: Opportunity for Independent Cargo Hauler", titles)
        self.assertEqual(r.state.to_dict()["contracts"][0]["status"], "failed")
        self.assertEqual(p["view"]["name"], "now")                    # nothing active any more
        later = board.build(r.state, None, {}, r.state.session["last_t"] + 3600)
        self.assertEqual(later["alerts"], [])                         # expired by event time


class PreflightTest(unittest.TestCase):
    def before_quit(self, name):
        r = read(name)
        st = State(NAMES)
        for ev in r.events:
            if ev.kind == "quit":
                break
            st.apply(ev)
        return board.build(st, plan_of({"preflight": ["Switch on the AB6 base"]}), {}, st.session["last_t"] + 1)

    def test_stick_base_missing_is_the_red_alert(self):
        p = self.before_quit("preflight_fail.log")
        self.assertEqual(p["view"]["name"], "preflight")
        a = p["alerts"][0]
        self.assertEqual((a["level"], a["kind"], a["title"]), ("bad", "Preflight failed", "Stick base not detected"))
        m = p["model"]
        self.assertEqual((m["verdict"], m["title"]), ("fail", "Stick base not detected"))
        self.assertEqual([(d["slot"], d["mark"]) for d in m["devices"]],
                         [("Joystick 1", "info"), ("Joystick 2", "ok"), ("Not found", "bad")])
        self.assertEqual(m["devices"][0]["role"], "keyboard")
        self.assertEqual(m["why"], "The keyboard took joystick 1. Every stick binding points at it.")
        self.assertEqual(m["plan_notes"], ["Switch on the AB6 base"])
        self.assertEqual(p["strip"]["state"], "Preflight failed")

    def test_a_different_order_passes_with_a_note(self):
        p = self.before_quit("preflight_reordered.log")
        self.assertFalse([a for a in p["alerts"] if a["level"] == "bad"])
        m = p["model"]
        self.assertEqual(m["verdict"], "pass")
        self.assertIn("different order than usual", m["note"])


class PickTest(unittest.TestCase):
    def test_a_hand_pick_stays_until_the_context_changes(self):
        r = read("run_a.log")
        st = State(NAMES)
        it = iter(r.events)
        for ev in it:
            st.apply(ev)
            if ev.kind == "quantum_arrived":
                break
        p = board.build(st, RUN_A, {}, ev.t)
        self.assertEqual(p["view"]["name"], "mining")
        user = {"view": board.pick(st, RUN_A, "now", now=ev.t)}
        p = board.build(st, RUN_A, user, ev.t + 30)
        self.assertEqual((p["view"]["name"], p["view"]["picked"], p["view"]["auto"]), ("now", True, "mining"))
        for ev in it:                                             # on to the next jump
            st.apply(ev)
            if ev.kind == "quantum_target":
                break
        p = board.build(st, RUN_A, user, ev.t)
        self.assertEqual((p["view"]["name"], p["view"]["pick_dropped"]), ("travel", True))
        self.assertIsNone(board.pick(st, RUN_A, "nonsense"))

    def test_quick_timers_through_the_user_block(self):
        r = read("run_a.log")
        now = r.state.session["last_t"]
        user = board.add_quick_timer({}, "Medgel", 10, now)
        p = board.build(r.state, None, user, now + 60)
        q = [t for t in p["timers"] if t["source"] == "quick"]
        self.assertEqual((q[0]["label"], q[0]["state"]), ("Medgel", "running"))
        self.assertEqual(p["next_change_ms"], q[0]["ready_ms"])
        self.assertEqual(board.remove_quick_timer(user, q[0]["id"])["timers"], [])
        self.assertIsNone(board.add_quick_timer({}, "", 10, now))


class PayloadTest(unittest.TestCase):
    def test_keys_privacy_and_no_clock_unverified_shape(self):
        r = read("built_law.log")
        with mock.patch("time.time", side_effect=AssertionError("wall clock read")):
            p = board.build(r.state, RUN_A, {}, r.state.session["last_t"] + 5)
        self.assertEqual(set(p), {"schema", "view", "model", "strip", "alerts", "timers", "plan",
                                  "unmapped_contracts", "next_change_ms", "readouts", "problems",
                                  "picks"})                       # PLAN T277 stage P1
        self.assertIsNone(p["readouts"])                 # no stream model given (stage 6b)
        self.assertEqual(p["problems"], [])
        text = json.dumps(p, allow_nan=False)
        for name in ("Pilot_Example", "OtherPilot_2", "OtherPilot_3", "900000000003"):
            self.assertNotIn(name, text)
        with self.assertRaises(ValueError):
            board.build(r.state, None, {}, None)

    def check_every_view(self, samples):
        # A hand pick can name any view; each model must cope with a state that has nothing for it.
        for name in samples:
            r = read(name)
            st = r.state
            for view in P.VIEWS:
                pk = board.pick(st, RUN_A, view, game_running=True)
                p = board.build(st, RUN_A, {"view": pk}, st.session["last_t"] + 1, game_running=True)
                self.assertEqual(p["model"]["view"], view, (name, view))
                self.assertEqual(p["problems"], [], (name, view))
                json.dumps(p, allow_nan=False)

    def test_every_view_has_a_model_for_any_state(self):
        self.check_every_view(("run_a.log", "courier.log", "preflight_fail.log"))
        empty = State(NAMES)
        for view in P.VIEWS:
            p = board.build(empty, None, {"view": board.pick(empty, None, view)}, 0.0 + 1.8e9)
            self.assertEqual(p["model"]["view"], view)

    def test_every_view_has_a_model_on_built_samples_unverified_shape(self):
        self.check_every_view(("built_law.log", "built_hauling.log", "built_bounty.log", "built_onfoot.log"))

    def test_hostile_texts_and_a_failing_part(self):
        from scdash import events as E
        s = "s"
        evil = "\x1b[31m\u202e Zed_Bad " + "x" * 5000
        evs = [E.SessionStart(s, 0, 1.8e9, s, None, None), E.Login(s, 1, 1.8e9, "Pilot_Example"),
               E.JoinServer(s, 2, 1.8e9 + 1, "x"), E.Spawned(s, 3, 1.8e9 + 2),
               E.ContractAccepted(s, 4, 1.8e9 + 3, evil, "m1"),
               E.ObjectiveNew(s, 5, 1.8e9 + 4, "Deliver 0/9999999 SCU of %s to %s" % (evil, evil), "m1",
                              "dropoff_e0000001-0000-4000-8000-000000000001_7"),
               E.CrimeAgainstYou(s, 6, 1.8e9 + 5, "Zed_Bad", evil), E.Fined(s, 7, 1.8e9 + 6, 1e12)]
        st = State(NAMES)
        for ev in evs:
            st.apply(ev)
        p = board.build(st, None, {}, 1.8e9 + 10)
        self.assertEqual(p["problems"], [])

        def walk(x):
            if isinstance(x, str):
                self.assertLessEqual(len(x), board.MAX_TEXT)
                self.assertNotIn("\x1b", x)
                self.assertNotIn("\u202e", x)
                self.assertNotIn("Zed_Bad", x)
            elif isinstance(x, dict):
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(p)
        from scdash import views
        name = p["view"]["name"]
        with mock.patch.dict(views.MODELS, {name: mock.Mock(side_effect=RuntimeError("broken"))}):
            p = board.build(st, None, {}, 1.8e9 + 10)
        self.assertEqual(p["model"], {"view": name, "unavailable": True})
        self.assertEqual(p["problems"], ["model: RuntimeError"])
        self.assertTrue(p["alerts"])                              # the rest is still there

    def test_plan_notice_reaches_the_payload(self):
        with lib.TempDir() as d:
            store = P.PlanStore(d / "plan.json")
            store.refresh()
            p = board.build(State(NAMES), store, {}, 1.8e9, game_running=False)
            self.assertEqual(p["plan"]["loaded"], False)
            self.assertIn("no plan.json yet", p["plan"]["notice"])
            self.assertEqual(p["view"]["name"], "idle")


class ReferenceViewsTest(unittest.TestCase):
    """The example plan's runs against the reference tables (no log needed beyond a place)."""

    def state_at(self, code, ref=None, how="quantum"):
        from scdash import events as E
        st = State(NAMES, ref)
        s = "s"
        for ev in [E.SessionStart(s, 0, 1.8e9, s, None, None), E.JoinServer(s, 1, 1.8e9 + 1, "x"),
                   E.Spawned(s, 2, 1.8e9 + 2)]:
            st.apply(ev)
        if how == "quantum":
            st.apply(E.QuantumTarget(s, 3, 1.8e9 + 10, "DRAK_Golem", "1", code))
            st.apply(E.QuantumArrived(s, 4, 1.8e9 + 60, "DRAK_Golem", "1"))
        else:
            st.apply(E.LocationInventory(s, 3, 1.8e9 + 60, code))
        return st

    def example(self, run=None):
        raw = json.loads((lib.DASHBOARD / "plan.example.json").read_text(encoding="utf-8"))
        if run:
            raw["current_run"] = run
        return plan_of(raw)

    def test_mining_at_cru_l5(self):
        st = self.state_at("LOC_RR_S2_L5")
        p = board.build(st, self.example(), {}, 1.8e9 + 61)
        m = p["model"]
        self.assertEqual((p["view"]["name"], p["view"]["rule"]), ("mining", "leg"))
        self.assertEqual([o["name"] for o in m["ores"]], ["Agricium", "Beryl"])
        self.assertEqual(m["ores"][0]["reads"][0]["scan"], "11,655")
        self.assertTrue(m["ores"][0]["tier_text"].startswith("Uncommon · 2"))
        self.assertEqual((m["ores"][1]["take"], m["ores"][1]["skip"]), ("700+", "700"))
        self.assertIn("None within 1%", m["alike"])
        self.assertEqual(m["goal"]["first"], "Agricium first: it is 3.62 SCU short.")
        self.assertTrue(m["refine"]["rows"])

    def test_mining_without_a_plan_shows_what_spawns_there(self):
        from scdash import events as E
        st = self.state_at("LOC_RR_S3_L4")
        st.apply(E.ChannelJoined("s", 5, 1.8e9 + 70, "Drake Golem", "Pilot_Example"))
        p = board.build(st, None, {}, 1.8e9 + 71)
        m = p["model"]
        self.assertEqual((p["view"]["name"], p["view"]["rule"], m["ores_from"]), ("mining", "ship", "spot"))
        self.assertEqual(m["spot"], "arc-l4-field")
        self.assertTrue(m["ores"])
        self.assertTrue(all(o["take"] is None for o in m["ores"]))
        self.assertIsNone(m["goal"])

    def test_salvage_prices_only_with_the_file(self):
        with lib.TempDir() as d:
            prices = d / "prices.json"
            lib.write(prices, json.dumps({"commodities": {
                "Recycled Material Composite": {"rows": [{"terminal": 1, "place": "cru-l1", "buy": None, "sell": 9750, "date": "2026-11-26"}]},
                "Construction Materials": {"rows": [{"terminal": 1, "place": "cru-l1", "buy": None, "sell": 2480, "date": "2026-11-25"}]}}}).encode())
            ref = RefData(prices=prices)
            st = self.state_at("RR_CRU_L4", ref, how="inventory")
            p = board.build(st, self.example("rmc"), {"view": None}, 1.8e9 + 61)
            m = p["model"]
            self.assertEqual(p["view"]["name"], "salvage")
            self.assertEqual([(x["what"], x["note"], x["price"]) for x in m["sell"]["rows"]],
                             [("RMC", "keep for repairs", "9,750"), ("Construction Materials", "sell", "2,480")])
            self.assertEqual(m["sell"]["foot"], "aUEC per SCU · UEX, Nov 26")
            self.assertEqual((m["goal"]["held"], m["goal"]["need"]), ("4.5", "12"))
            missing = RefData(prices=d / "none.json")
            st = self.state_at("RR_CRU_L4", missing, how="inventory")
            m = board.build(st, self.example("rmc"), {}, 1.8e9 + 61)["model"]
            self.assertEqual([x["price"] for x in m["sell"]["rows"]], [None, None])
            self.assertIsNone(m["sell"]["foot"])

    def test_selling_with_the_plans_list(self):
        st = self.state_at("Stanton4_NewBabbage", how="inventory")
        p = board.build(st, self.example(), {}, 1.8e9 + 61)
        self.assertEqual(p["view"]["name"], "selling")
        rows = p["model"]["rows"]
        self.assertEqual([r["what"] for r in rows], ["Taranite", "Quartz"])
        self.assertEqual(rows[0]["value"], "218,400")


class SoldLinesTest(unittest.TestCase):
    """T186, from T185's review of T183: the Selling view's "Sold here this session" lines word a
    sale's quantity as the feed does. A commodity sale's line prints a bare number (`quantity[8]`,
    no unit), so the view gives it as logged, not as SCU; only a quantity the line gives in cSCU
    reads "N SCU of". The note on sale quantities comes only with a line shown that needs it."""

    AGRICIUM = "dc6fbcbb-5990-4ed5-82ee-93152dab7845"     # the game's resource id (reference/resources.json)
    NB = ("Stanton4_NewBabbage", "SCShop_CommEx_TDD_NewBabbage")    # the TDD: one place only in shops.json
    CRU = ("RR_CRU_L1", "SCShop_Admin_lt_base_g")         # a chain's name: placed by the inventory line before it
    BARE, CSCU = "8", "800.000000 cSCU"

    def selling(self, *sales):
        """The Selling view at New Babbage (the example plan sells there) after `sales`, each
        ((inventory code, shop), quantity) with an inventory line at its place first; and the
        feed's sale lines."""
        from scdash import events as E
        s, t = "s", 1.8e9
        st = State(NAMES)
        for ev in [E.SessionStart(s, 0, t, s, None, None), E.JoinServer(s, 1, t + 1, "x"), E.Spawned(s, 2, t + 2)]:
            st.apply(ev)
        n = 3
        for (code, shop), quantity in sales:
            st.apply(E.LocationInventory(s, n, t + n, code))
            st.apply(E.CommoditySell(s, n + 1, t + n + 1, shop, self.AGRICIUM, 75942.0, quantity, None))
            n += 2
        st.apply(E.LocationInventory(s, n, t + n, self.NB[0]))
        raw = json.loads((lib.DASHBOARD / "plan.example.json").read_text(encoding="utf-8"))
        p = board.build(st, plan_of(raw), {}, t + n + 1)
        self.assertEqual(p["view"]["name"], "selling")
        return p["model"], [x["text"] for x in st.feed if x["text"].startswith("Sold ")]

    def lines(self, m):
        return [x["text"] for x in m["sold"]]

    def test_a_bare_number_is_given_as_logged_as_in_the_feed(self):
        # the shape of the sale of 2026-12-02 8:24 AM [seen], listed before as "Sold 8 SCU of Agricium"
        m, feed = self.selling((self.NB, self.BARE))
        self.assertEqual(self.lines(m), ["Sold Agricium (8 as logged) for 75,942 aUEC"])
        self.assertEqual(feed, ["Sold Agricium (8 as logged) for 75,942 aUEC at New Babbage"])
        self.assertEqual(len(m["unverified"]), 1)
        self.assertIn("as logged", m["unverified"][0])       # the note explains the line's words
        self.assertNotIn("read as SCU", m["unverified"][0])

    def test_a_commodity_the_table_does_not_know_is_a_commodity_as_in_the_feed(self):
        self.AGRICIUM = "00000000-0000-0000-0000-000000000000"     # in no table: not its id on the page
        m, feed = self.selling((self.NB, self.BARE))
        self.assertEqual(self.lines(m), ["Sold a commodity (8 as logged) for 75,942 aUEC"])
        self.assertEqual(feed, ["Sold a commodity (8 as logged) for 75,942 aUEC at New Babbage"])

    def test_scu_only_for_a_quantity_in_cscu_and_the_note_only_with_a_number_as_logged(self):
        for quantity, line, noted in (
                (self.CSCU, "Sold 8 SCU of Agricium for 75,942 aUEC", False),
                ("8 SCU", "Sold Agricium (8 SCU as logged) for 75,942 aUEC", True),   # a unit is not proof (T183)
                ("x", "Sold Agricium for 75,942 aUEC", False)):                       # no number, nothing to note
            with self.subTest(quantity=quantity):
                m, feed = self.selling((self.NB, quantity))
                self.assertEqual(self.lines(m), [line])
                self.assertEqual(feed, [line + " at New Babbage"])                    # the feed's words, its place cut
                self.assertEqual(len(m["unverified"]), 1 if noted else 0)

    def test_the_note_comes_only_with_a_line_shown_that_needs_it(self):
        # a number as logged sold elsewhere is not listed here, so it brings no note
        m, _ = self.selling((self.CRU, self.BARE), (self.NB, self.CSCU))
        self.assertEqual(self.lines(m), ["Sold 8 SCU of Agricium for 75,942 aUEC"])
        self.assertEqual(m["unverified"], [])
        # one here among the six lines shown: the note
        m, _ = self.selling((self.NB, self.BARE), *[(self.NB, self.CSCU)] * 5)
        self.assertEqual(self.lines(m)[0], "Sold Agricium (8 as logged) for 75,942 aUEC")
        self.assertEqual(len(m["unverified"]), 1)
        # pushed out of the six by later sales: no note
        m, _ = self.selling((self.NB, self.BARE), *[(self.NB, self.CSCU)] * 6)
        self.assertEqual(self.lines(m), ["Sold 8 SCU of Agricium for 75,942 aUEC"] * 6)
        self.assertEqual(m["unverified"], [])


BUILD = ("4.10.201.48085", "13220821")      # the build the pinned counts below were read from


def raw_table(name):
    return json.loads((lib.DASHBOARD / "reference" / name).read_text(encoding="utf-8"))


def raw_groups(ores, sp):
    """The Mining list's rows of a spot, computed here from the raw ores.json and nothing of
    refdata or views: per rock mix, each ship row's rock and its own cluster preset (the one the
    row names), signature times each size, one more at 1 where the entry has `alone`; one row per
    (ore, rocks); ascending. One unlabeled group unless every mix is of one setting and the
    settings all differ. [(label, [(scan, ore, rocks)])]"""
    per, sett = {}, {}
    for r in sp["rocks"].get("ship") or []:
        rk = ores[r["ore"]]["rocks"][r["rock"]]
        sett.setdefault(r["mix"], set()).add(rk["setting"])
        for c in rk["clusters"]:
            if c["preset"] != r.get("cluster"):
                continue
            for z in c["sizes"]:
                per.setdefault(r["mix"], set()).add((rk["signature"] * z["rocks"], r["ore"], z["rocks"]))
            if "alone" in c:
                per.setdefault(r["mix"], set()).add((rk["signature"], r["ore"], 1))
    mixes = [m for m in sp["mixes"] if m in per]
    labels = [{"surface": "Surface", "asteroid": "Asteroids"}.get(next(iter(sett[m]))) if len(sett[m]) == 1 else None
              for m in mixes]
    if len(mixes) > 1 and None not in labels and len(set(labels)) == len(labels):
        out = [(lab, sorted(per[m])) for lab, m in zip(labels, mixes)]
        return sorted(out, key=lambda g: g[0] != "Surface")
    return [(None, sorted(set().union(*(per[m] for m in mixes))))] if mixes else []


class ScanReadingsTest(unittest.TestCase):
    """The scan readings list on the Mining and Salvage views (design/scan/SCAN.md, "Done when" 3
    to 5): the rows against the raw table, the marks, the bounds, and a fault costing only its part."""

    @classmethod
    def setUpClass(cls):
        from types import SimpleNamespace
        from scdash import views
        cls.views = views
        cls.ores = raw_table("ores.json")
        cls.ref = RefData()
        cls.ctx = SimpleNamespace(ref=cls.ref)
        cls.this_build = (cls.ores["_meta"]["build"], cls.ores["_meta"]["change"]) == BUILD

    def model_rows(self, scan):
        return [(g["label"], [(int(r["scan"].replace(",", "")), r["name"], int(r["count"].lstrip("×")))
                              for r in g["rows"]]) for g in scan["groups"]]

    def test_every_spot_against_the_raw_table(self):
        counts, lone = {}, []
        for sid, sp in self.ores["spots"].items():
            with self.subTest(spot=sid):
                want = raw_groups(self.ores["ores"], sp)
                scan = self.views._mining_scan(self.ctx, sid, [])
                if not want:
                    self.assertIsNone(scan)
                    continue
                got = self.model_rows(scan)
                self.assertEqual(got, want)
                for _label, rows in got:
                    self.assertEqual([r[0] for r in rows], sorted(r[0] for r in rows), "sorted as numbers")
                    self.assertEqual(len(rows), len({(r[1], r[2]) for r in rows}), "one row per ore and size")
                counts[sid] = [(g[0], len(g[1])) for g in got]
                if any(r[2] == 1 for g in got for r in g[1]):
                    lone.append(sid)
        if not self.this_build:
            self.skipTest("the counts are of build %s" % BUILD[0])
        one = {k: v[0][1] for k, v in counts.items() if len(v) == 1}
        self.assertEqual(len(one), 77)
        self.assertEqual((min(one.values()), max(one.values())), (11, 26))
        self.assertEqual(counts["yela"], [("Surface", 14), ("Asteroids", 15)])
        self.assertEqual(counts["terminus"], [("Surface", 20), ("Asteroids", 15)])
        self.assertEqual(counts["pyr1-l1-field"], [(None, 12)])
        self.assertEqual(len(lone), 31)
        self.assertNotIn("arc-l4-field", lone)

    def near(self, sid, target):
        scan = self.views._mining_scan(self.ctx, sid, [target])
        return [(g["label"], r["name"], int(r["scan"].replace(",", ""))) for g in scan["groups"] for r in g["rows"]
                if r["near"]]

    def test_near_is_the_tables_look_alikes_and_plain_arithmetic(self):
        for sid, sp in self.ores["spots"].items():
            ship = sorted({r["ore"] for r in sp["rocks"].get("ship") or []})
            for ore in ship:
                with self.subTest(spot=sid, target=ore):
                    scan = self.views._mining_scan(self.ctx, sid, [ore])
                    got = {(g["label"], r["name"], int(r["scan"].replace(",", ""))) for g in scan["groups"]
                           for r in g["rows"] if r["near"]}
                    arith = set()
                    for g in scan["groups"]:
                        t = [int(r["scan"].replace(",", "")) for r in g["rows"] if r["name"] == ore]
                        for r in g["rows"]:
                            n = int(r["scan"].replace(",", ""))
                            if r["name"] != ore and any(abs(n - x) <= 0.01 * x for x in t):
                                arith.add((g["label"], r["name"], n))
                    self.assertEqual(got, arith)
                    self.assertTrue(all(r["target"] == (r["name"] == ore) for g in scan["groups"] for r in g["rows"]))
                    if len(scan["groups"]) == 1:
                        m = self.ref.mining([ore], sid)["ores"][0]
                        self.assertEqual({(n, s) for _l, n, s in got},
                                         {(a["ore"], a["scan"]) for r in m["reads"] for a in r["alike_here"]})
        if not self.this_build:
            self.skipTest("the cases are of build %s" % BUILD[0])
        bases = self.near("stanton-asteroid-mining-bases", "Aluminum")
        self.assertEqual(sorted(n for _l, n, _s in bases), ["Ice"] * 3 + ["Iron"] * 3 + ["Silicon"] * 3)
        self.assertEqual({n for _l, n, _s in self.near("fairo", "Gold")}, {"Bexalite"})
        self.assertEqual(len(self.near("fairo", "Gold")), 3)
        self.assertEqual(self.near("yela", "Agricium"), [])
        t = self.near("terminus", "Agricium")
        self.assertEqual([(lab, n) for lab, n, _s in t], [("Surface", "Titanium")] * 3)

    def test_marks_with_letter_case_and_a_target_elsewhere(self):
        scan = self.views._mining_scan(self.ctx, "cru-l5-field", ["beryl", "AGRICIUM", "Quantainium"])
        rows = [r for g in scan["groups"] for r in g["rows"]]
        self.assertEqual({r["name"] for r in rows if r["target"]}, {"Beryl", "Agricium"})
        self.assertNotIn("Quantainium", {r["name"] for r in rows})
        self.assertEqual(scan["title"], "Readings at CRU L5")
        none = self.views._mining_scan(self.ctx, "cru-l5-field", [])
        self.assertFalse(any(r["target"] or r["near"] for g in none["groups"] for r in g["rows"]))

    def test_two_targets_that_read_alike_are_named_as_a_pair(self):
        """The user's choice (2026-12-01, review T134): both keep the target's mark, no target row is
        ever `near`, and the key names the pair."""
        for spot, targets, pair in (("fairo", ["Gold", "Bexalite"], "Gold, Bexalite"),
                                    ("terminus", ["Agricium", "Titanium"], "Titanium, Agricium")):
            with self.subTest(spot=spot):
                scan = self.views._mining_scan(self.ctx, spot, targets)
                rows = [r for g in scan["groups"] for r in g["rows"]]
                self.assertEqual(scan["pairs"], [pair])
                self.assertFalse([r for r in rows if r["target"] and r["near"]], "a target row is never near")
                self.assertEqual({r["name"] for r in rows if r["target"]}, set(targets))
        self.assertEqual(self.views._mining_scan(self.ctx, "terminus", ["Agricium"])["pairs"], [])
        # a pair is two targets: Copper and Silicon read like Iron at the bases but are not targets
        # (review T134's mutant F1d made ["Copper, Iron", "Silicon, Iron", "Iron, Aluminum"])
        self.assertEqual(self.views._mining_scan(self.ctx, "stanton-asteroid-mining-bases", ["Aluminum", "Iron"])["pairs"],
                         ["Iron, Aluminum"])
        self.assertEqual(self.views._mining_scan(self.ctx, "fairo", ["gold", "BEXALITE"])["pairs"], ["Gold, Bexalite"])

    def test_the_rules_todays_data_cannot_show(self):
        """A made-up table for what no spot of today's shows (review T134's data-neutral survivors):
        a rock's own cluster preset, not all of them; "Surface" first; three mixes with two of one
        setting are one group; a look-alike counts only where `same_spots` has the spot; and a spot
        whose readings are all of another shape reads as any field."""
        size = lambda n, scan, looks=(): {"rocks": n, "chance": 1.0, "scan": scan, "lookalikes": list(looks)}
        ores = {"ores": {
            "A": {"rocks": {
                "RA_S": {"mode": "ship", "setting": "surface", "signature": 1000, "clusters": [
                    {"preset": "P1", "clustering": 100, "sizes": [size(2, 2000, [
                        {"ore": "B", "rocks": 2, "scan": 2010, "diff": 10, "same_spots": ["elsewhere"]}])]},
                    {"preset": "P2", "clustering": 100, "sizes": [size(5, 5000)]}]},
                "RA_A": {"mode": "ship", "setting": "asteroid", "signature": 1100, "clusters": [
                    {"preset": "P1", "clustering": 100, "sizes": [size(2, 2200)]}]}}},
            "B": {"rocks": {"RB_S": {"mode": "ship", "setting": "surface", "signature": 1005, "clusters": [
                {"preset": "P1", "clustering": 100, "sizes": [size(2, 2010)]}]}}}},
            "spots": {
                "two": {"name": "Two", "mixes": ["MA", "MS"], "rocks": {"ship": [
                    {"ore": "A", "rock": "RA_A", "share": 0.5, "mix": "MA", "cluster": "P1"},
                    {"ore": "A", "rock": "RA_S", "share": 0.5, "mix": "MS", "cluster": "P1"}]}},
                "three": {"name": "Three", "mixes": ["M1", "M2", "M3"], "rocks": {"ship": [
                    {"ore": "A", "rock": "RA_S", "share": 0.3, "mix": "M1", "cluster": "P1"},
                    {"ore": "B", "rock": "RB_S", "share": 0.3, "mix": "M2", "cluster": "P1"},
                    {"ore": "A", "rock": "RA_A", "share": 0.3, "mix": "M3", "cluster": "P1"}]}}}}
        good = {"kind": "hull piece", "signature": 2000, "min": 2, "max": 2, "scan_min": 4000, "scan_max": 4000}
        salvage = {"spots": {"odd": {"name": "Odd", "readings": [dict(good, min="two")]}},
                   "any": {"readings": [good]}, "others": {}}
        from types import SimpleNamespace
        with lib.TempDir() as d:
            (d / "ores.json").write_text(json.dumps(ores), encoding="utf-8")
            (d / "salvage.json").write_text(json.dumps(salvage), encoding="utf-8")
            ctx = SimpleNamespace(ref=RefData(folder=d))
            two = self.views._mining_scan(ctx, "two", [])
            self.assertEqual(self.model_rows(two), [("Surface", [(2000, "A", 2)]), ("Asteroids", [(2200, "A", 2)])],
                             "the row's own preset (P1, not P2's 5,000), and Surface first")
            three = self.views._mining_scan(ctx, "three", ["A"])
            self.assertEqual([g["label"] for g in three["groups"]], [None], "two mixes of one setting: one group")
            self.assertFalse(any(r["near"] for g in three["groups"] for r in g["rows"]),
                             "B 2,010 is within 1% of A 2,000, but the table pairs them only elsewhere")
            odd = self.views._salvage_scan(ctx, "odd")
            self.assertEqual(odd["title"], "Scan readings · any field")
        bare = SimpleNamespace(salvage_scan=lambda spot: {"here": True, "name": None, "cargo": None, "readings": [
            good, {"kind": "a very long kind of thing nobody has named yet " * 2, "name": None, "signature": 5,
                   "min": 1, "max": 1, "scan_min": 5, "scan_max": 5}]},
            spot_scan=lambda spot: {"hand": list(range(1000, 61000, 1000)), "vehicle": []})
        s = self.views._salvage_scan(SimpleNamespace(ref=bare), "x")
        self.assertEqual(s["title"], "Scan readings here", "a spot with readings and no name is not 'any field'")
        self.assertLessEqual(max(len(r["name"]) for r in s["groups"][0]["rows"]), self.views.MAX_SCAN_NAME)
        foot = self.views._mining_foot(SimpleNamespace(ref=bare), "x")
        self.assertEqual(foot, "Not ship rocks: salvage reads in 2,000s (4,000 is 2 hull pieces).",
                         "past 240 characters the last part goes whole")

    def test_mining_foot(self):
        foot = self.views._mining_foot(self.ctx, "arc-l4-field")
        self.assertEqual(foot, "Not ship rocks: salvage reads in 2,000s (2,000, 4,000 or 6,000 is 1, 2 or 3 hull "
                               "pieces, up to 30,000 a scrap field), 3,000 a derelict.")
        yela = self.views._mining_foot(self.ctx, "yela")
        self.assertTrue(yela.endswith("1,700 or 1,850 a derelict, 3,000 each hand deposit, 4,000 each ROC deposit."), yela)
        moon = next(s for s in self.ores["spots"] if s not in raw_table("salvage.json")["spots"])
        self.assertNotIn("salvage", self.views._mining_foot(self.ctx, moon))
        from types import SimpleNamespace
        bare = SimpleNamespace(salvage_scan=lambda spot: None, spot_scan=lambda spot: {"hand": [], "vehicle": []})
        self.assertIsNone(self.views._mining_foot(SimpleNamespace(ref=bare), "x"), "no part applies: no foot")

    def test_salvage_lists(self):
        here = self.views._salvage_scan(self.ctx, "arc-l4-field")
        self.assertEqual(here["title"], "Scan readings at ARC L4")
        self.assertEqual([(r["scan"], r["name"], r["count"]) for r in here["groups"][0]["rows"]],
                         [("2,000", "Hull piece", "×1"), ("3,000", "Derelict · 890", None),
                          ("4,000", "Hull pieces", "×2"), ("6,000", "Hull pieces", "×3"),
                          ("6,000+", "Scrap field, up to 30,000", "×3 to ×15")])
        self.assertEqual(here["foot"], "Every hull piece and scrap piece reads 2,000: reading ÷ 2,000 = pieces. "
                                       "A lone 1,700 can also be a cargo container.")
        anyf = self.views._salvage_scan(self.ctx, None)
        self.assertEqual(anyf["title"], "Scan readings · any field")
        rows = [(r["scan"], r["name"]) for r in anyf["groups"][0]["rows"]]
        self.assertEqual(len(rows), 9)
        self.assertEqual(rows[2:4], [("2,000", "Derelict · Redeemer"), ("2,000", "Hull piece")])
        self.assertTrue(all(not r["target"] and not r["near"] for r in anyf["groups"][0]["rows"]))
        moon = next(s for s in self.ores["spots"] if s not in raw_table("salvage.json")["spots"])
        self.assertEqual(self.views._salvage_scan(self.ctx, moon)["title"], "Scan readings · any field")

    def test_bounds_keep_the_first_rows_in_order(self):
        from types import SimpleNamespace
        g = [{"label": lab, "rows": [{"scan": 1000 + i * 10 + k, "ore": "Ore%02d" % i, "rocks": 2, "alike": []}
                                     for i in range(30)]} for k, lab in enumerate(("Surface", "Asteroids"))]
        fake = SimpleNamespace(spot_scan=lambda spot: {"spot_known": True, "name": "X", "groups": g, "hand": [],
                                                       "vehicle": []})
        scan = self.views._mining_scan(SimpleNamespace(ref=fake), "x", [])
        self.assertEqual(scan["more"], 20)
        self.assertEqual([len(x["rows"]) for x in scan["groups"]], [30, 10])
        self.assertEqual([r["name"] for x in scan["groups"] for r in x["rows"]],
                         ["Ore%02d" % i for i in range(30)] + ["Ore%02d" % i for i in range(10)])
        many = [{"label": "G%d" % i, "rows": [{"scan": 5, "ore": "A", "rocks": 1, "alike": []}]} for i in range(6)]
        fake = SimpleNamespace(spot_scan=lambda spot: {"spot_known": True, "name": "<img src=x>" * 20, "groups": many,
                                                       "hand": [], "vehicle": []})
        scan = self.views._mining_scan(SimpleNamespace(ref=fake), "x", [])
        self.assertEqual((len(scan["groups"]), scan["more"]), (4, 2))
        self.assertLessEqual(len(scan["title"]), self.views.MAX_SCAN_TITLE)

    def mining_at(self, code, ref=None, plan=True):
        st = ReferenceViewsTest().state_at(code, ref)
        return board.build(st, ReferenceViewsTest().example() if plan else None, {}, 1.8e9 + 61)

    def test_unknown_spot_gives_the_note(self):
        from scdash import views
        raw = (lib.DASHBOARD / "plan.example.json").read_text(encoding="utf-8").replace('"cru-l5-field"', '"no-such-spot"')
        st = ReferenceViewsTest().state_at("LOC_RR_S2_L5")
        p = board.build(st, plan_of(json.loads(raw)), {}, 1.8e9 + 61)
        m = p["model"]
        self.assertEqual(m["spot"], "no-such-spot")
        self.assertEqual(p["view"]["name"], "mining")
        self.assertIsNone(m["scan"])
        self.assertEqual(m["scan_note"], views.SCAN_NOTE)
        self.assertTrue(m["ores"])
        # no ores to show (no targets, a spot the table lacks): no note, the view's empty block
        raw = json.loads(raw)
        for run in raw["runs"]:
            run["targets"] = []
        for o in raw["objectives"]:
            o.pop("materials", None)
        p = board.build(ReferenceViewsTest().state_at("LOC_RR_S2_L5"), plan_of(raw), {}, 1.8e9 + 61)
        self.assertEqual((p["view"]["name"], p["model"]["ores"], p["model"]["scan"], p["model"]["scan_note"]),
                         ("mining", [], None, None))

    def test_a_missing_ore_table_is_said_as_such(self):
        """With ores.json missing the plan's targets still show, and the note blames the table, not
        the spot (review T134)."""
        from scdash import views
        import shutil
        with lib.TempDir() as d:
            for f in ("contracts.json", "ships.json", "refineries.json", "controls.json", "shops.json",
                      "resources.json", "salvage.json"):
                shutil.copy(lib.DASHBOARD / "reference" / f, d / f)
            ref = RefData(folder=d)
            p = self.mining_at("LOC_RR_S2_L5", ref)
        m = p["model"]
        self.assertEqual(p["problems"], [])
        self.assertTrue(m["ores"])
        self.assertIsNone(m["scan"])
        self.assertEqual(m["scan_note"], views.SCAN_NOTE_NO_TABLE)
        self.assertIn("ores (missing)", ref.loaded)

    def test_a_missing_or_odd_salvage_table_costs_only_its_part(self):
        import shutil
        with lib.TempDir() as d:
            for f in ("ores.json", "contracts.json", "ships.json", "refineries.json", "controls.json", "shops.json",
                      "resources.json"):
                shutil.copy(lib.DASHBOARD / "reference" / f, d / f)
            p = self.mining_at("LOC_RR_S2_L5", RefData(folder=d))
            self.assertEqual(p["problems"], [])
            self.assertTrue(p["model"]["scan"]["groups"])
            self.assertNotIn("salvage", p["model"]["scan"]["foot"] or "")
            ref = RefData(folder=d)
            st = ReferenceViewsTest().state_at("RR_CRU_L4", ref, how="inventory")
            p = board.build(st, ReferenceViewsTest().example("rmc"), {"view": None}, 1.8e9 + 61)
            self.assertEqual((p["view"]["name"], p["model"]["scan"]), ("salvage", None))
            self.assertIn("salvage (missing)", ref.loaded)
            for odd in ('{"spots": [1, 2], "any": "x", "others": 5}', '{"spots": {"cru-l4-field": {"readings": '
                        '[{"kind": "hull piece", "scan_min": "x", "scan_max": 2}]}}}', '[]', '{'):
                with self.subTest(table=odd):
                    (d / "salvage.json").write_text(odd, encoding="utf-8")
                    ref = RefData(folder=d)
                    st = ReferenceViewsTest().state_at("RR_CRU_L4", ref, how="inventory")
                    p = board.build(st, ReferenceViewsTest().example("rmc"), {"view": None}, 1.8e9 + 61)
                    self.assertEqual(p["problems"], [])
                    self.assertIsNone(p["model"]["scan"])
                    self.assertTrue(p["model"]["goal"])

    def test_a_fault_costs_only_its_part(self):
        boom = mock.Mock(side_effect=RuntimeError("broken"))
        with mock.patch.object(RefData, "salvage_scan", boom):
            p = self.mining_at("LOC_RR_S2_L5", RefData())
            m = p["model"]
            self.assertEqual(p["problems"], [])
            self.assertTrue(m["scan"]["groups"])
            self.assertIsNone(m["scan"]["foot"], "the foot alone is lost")
            st = ReferenceViewsTest().state_at("RR_CRU_L4", RefData(), how="inventory")
            p = board.build(st, ReferenceViewsTest().example("rmc"), {"view": None}, 1.8e9 + 61)
            self.assertEqual((p["problems"], p["model"]["scan"]), ([], None))
            self.assertTrue(p["model"]["goal"])
        with mock.patch.object(RefData, "spot_scan", boom):
            p = self.mining_at("LOC_RR_S2_L5", RefData())
            m = p["model"]
            self.assertEqual(p["problems"], [])
            self.assertIsNone(m["scan"])
            self.assertIsNone(m["scan_note"], "a fault at a known spot is no note")
            self.assertIn("None within 1%", m["alike"])
            self.assertTrue(m["ores"])

    def test_the_model_on_the_views(self):
        m = self.mining_at("LOC_RR_S2_L5")["model"]
        self.assertEqual(m["scan"]["title"], "Readings at CRU L5")
        self.assertEqual(len(m["scan"]["groups"][0]["rows"]), 15)
        self.assertEqual([r["name"] for r in m["scan"]["groups"][0]["rows"] if r["target"]], ["Beryl"] * 2 + ["Agricium", "Beryl", "Agricium", "Agricium"])
        self.assertIsNone(m["scan_note"])
        self.assertIn("None within 1%", m["alike"], "the sentence stays in the model")
        from scdash import events as E
        st = ReferenceViewsTest().state_at("LOC_RR_S3_L4")
        st.apply(E.ChannelJoined("s", 5, 1.8e9 + 70, "Drake Golem", "Pilot_Example"))
        m = board.build(st, None, {}, 1.8e9 + 71)["model"]
        self.assertEqual(m["ores_from"], "spot")
        self.assertFalse(any(r["target"] or r["near"] for g in m["scan"]["groups"] for r in g["rows"]), "no marks")


class KioskMarkerViewsTest(unittest.TestCase):
    """T215 (samples/kiosk_marker.log, 2026-12-03 at MIC-L1): the parked ship's marker in the strip
    and the Travel view, named for the ship and never by its id; and a refinery request the game
    refused is not ore sold to that refinery."""

    @classmethod
    def setUpClass(cls):
        cls.r = read("kiosk_marker.log")

    def at(self, kind, when):
        st = State(NAMES)
        for ev in self.r.events:
            st.apply(ev)
            if ev.kind == kind and clock(ev.t, PACIFIC) == when:
                return st, board.build(st, None, {}, ev.t, game_running=True, tz=PACIFIC)
        raise AssertionError("no %s at %s" % (kind, when))

    def test_the_marker_in_the_strip_and_the_travel_view(self):
        _, p = self.at("quantum_target", "10:56:52 AM")
        self.assertEqual(p["view"]["name"], "travel")
        self.assertEqual(p["strip"]["where"]["text"], "To your parked Anvil Liberator")
        d = p["model"]["dest"]
        self.assertEqual((d["short"], d["name"]), ("Your parked Anvil Liberator", "Your parked Anvil Liberator"))
        travel = p
        st, p = self.at("quantum_arrived", "10:57:09 AM")
        # Standing alone it takes a capital (review T224, finding 2); in a sentence it does not.
        self.assertEqual(p["view"]["name"], "now")
        self.assertEqual(p["strip"]["where"]["text"], "Your parked Anvil Liberator")
        self.assertEqual((p["model"]["location"]["name"], p["model"]["location"]["short"]),
                         ("Your parked Anvil Liberator", "Your parked Anvil Liberator"))
        from scdash import alerts, rules, views
        _, facts = rules.choose(st, None, None, True, None)
        self.assertEqual(views._here_name(views.Ctx(st, None, facts, st.session["last_t"], PACIFIC, [])),
                         "Your parked Anvil Liberator", "the mining and salvage headings")
        self.assertTrue(alerts._downed_text(st, st.session["last_t"], PACIFIC).startswith(
            "Near your parked Anvil Liberator at "), "a sentence: the small letter, the ship named")
        self.assertEqual(st.feed[-1]["text"], "Arrived at your parked Anvil Liberator")
        end = State(NAMES)
        for ev in self.r.events:
            end.apply(ev)
        idle = board.build(end, None, {}, end.session["last_t"], game_running=False, tz=PACIFIC)
        self.assertEqual(idle["view"]["name"], "idle")
        places = [x["text"] for x in idle["model"]["lists"] if x["label"] == "Places"]
        self.assertEqual(places, ["MIC-L1 Shallow Frontier Station, your parked Anvil Liberator"], "the last session's places")

        def words(x, key=None):
            """Every text in a payload but the codes the page never prints (a code, the pick's context)."""
            if isinstance(x, dict):
                return [w for k, v in x.items() if k not in ("code", "context") for w in words(v, k)]
            if isinstance(x, list):
                return [w for v in x for w in words(v)]
            return [x] if isinstance(x, str) else []
        for payload in (travel, p):
            texts = words(payload)
            self.assertIn("your parked Anvil Liberator", " ".join(texts).replace("Your", "your"))
            self.assertFalse([w for w in texts if "900000000021" in w or "Unattended" in w])

    def test_a_refused_request_is_not_ore_sold_here(self):
        from scdash import events as E
        from scdash import rules, views

        def sold(*answers):
            evs = [E.SessionStart("s", 0, 0.0, "s", None, None), E.LocationInventory("s", 1, 5.0, "RR_MIC_L1"),
                   E.RefinerySell("s", 2, 10.0, "SCShop_RefineryAdmin_ORE")] + list(answers)
            st = State(NAMES)
            for ev in evs:
                st.apply(ev)
            _, facts = rules.choose(st, None, None, True, None)
            return views.refinery_view(views.Ctx(st, None, facts, 20.0, PACIFIC, []))["sold_ore"]
        self.assertTrue(sold())
        self.assertFalse(sold(E.RefineryResult("s", 3, 10.5, "InvalidQuantityError", "Selling")))


if __name__ == "__main__":
    unittest.main()


class ModeCellWordsT218Test(unittest.TestCase):
    """Task T218: the MODE cell's new words. NAV's quantum mode is NAV/QTM (the user's choice of
    2026-12-03); an operator the rule cannot settle is "?" (the user's rule: unknown, never a guess),
    with the master word when there is one; QTM under an SCM word is not a pair the HUD has: "?"."""

    def test_the_words(self):
        from scdash import views
        cases = [("NAV", "QTM", "NAV/QTM", "NAV", "QTM"),
                 ("SCM", "?", "SCM/?", "SCM", "?"),
                 ("NAV", "?", "NAV/?", "NAV", "?"),
                 (None, "?", "?", None, "?"),
                 (None, "QTM", "QTM", None, "QTM"),
                 ("SCM", "QTM", "SCM/?", "SCM", "?"),
                 ("NAV", "GUN", "NAV/GUN", "NAV", "GUN"),
                 ("NAV", None, "NAV", "NAV", None),
                 ("SCM", "MINE", "MINING", None, "MINING")]
        for master, op, text, m, o in cases:
            got = views._mode(master, {"operator": op, "laser": None})
            self.assertEqual((got["text"], got["master"], got["operator"]), (text, m, o), (master, op))
            self.assertIn(got["text"], set(views.MODE_WORDS.values()) | set(views.OPERATOR_WORDS.values())
                          | set(views.MASTER_WORDS.values()), "every text is the module's own string")
        self.assertNotIn(("SCM", "QTM"), views.MODE_WORDS)
        self.assertEqual(views._mode("NAV", {"operator": "FLT"})["text"], "NAV", "a word the views lack: none")
