"""Stage 3's payload (board.build): the view rules in order on real sessions and built ones, the
alerts and timers by event time (a restart raises nothing old), the hand pick, and the models.

Tests on a `built_*.log` say "unverified" in their names: those line shapes come from the
game's text and other tools' parsers, not from a log of the user's."""
import itertools
import json
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib
from scdash import board, pipeline, rules, timeline
from scdash import events as E
from scdash import plan as P
from scdash.names import LocationNames
from scdash.refdata import RefData
from scdash.state import State
from scdash.words import clock, day_clock, parse_time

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
    """Rereading a session raises no old alert, and an old completion notice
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
                                  "picks", "alerts_dismissed",   # plan DX, stage DX-S
                                  "last",                        # plan T539 §5.8: the closing state (None: no hint)                       # PLAN T277 stage P1
                                  "daylight",                    # plan T1108: day and night on Nyx I (None away from it)
                                  "guild",                       # plan T1127: the guild jobs' strategy (None with none held)
                                  "hands"})                      # stage K4 (plan T781 §4.7): the service lifts it to the message's top level
        self.assertIsNone(p["readouts"])                 # no stream model given (stage 6b)
        self.assertIsNone(p["daylight"])
        self.assertIsNone(p["guild"])
        # no keys list given (stage K4): the hands block has every key of §4.7, `context` "none" and the rest null
        self.assertEqual(p["hands"], {"context": "none", "since_s": None, "title": None, "name": None, "head": None,
                                      "keys": None, "groups": None, "total": None})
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
            self.assertIsNone(p["plan"]["notice"])               # T1210: a plan nobody made is no notice
            lib.write(d / "plan.json", b"{")
            store.refresh()
            p = board.build(State(NAMES), store, {}, 1.8e9, game_running=False)
            self.assertIn("not valid JSON", p["plan"]["notice"])
            self.assertEqual(p["view"]["name"], "idle")


class ReferenceViewsTest(unittest.TestCase):
    """The example plan's runs against the reference tables (no log needed beyond a place)."""

    def state_at(self, code, ref=None, how="quantum"):
        from scdash import events as E
        st = State(NAMES, ref)
        s = "s"
        for ev in [E.SessionStart(s, 0, 1.8e9, s, None, None), E.Login(s, 0, 1.8e9, "Pilot_Example"), E.JoinServer(s, 1, 1.8e9 + 1, "x"),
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
        for ev in [E.SessionStart(s, 0, t, s, None, None), E.Login(s, 0, t, "Pilot_Example"), E.JoinServer(s, 1, t + 1, "x"),
                   E.Spawned(s, 2, t + 2)]:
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
    """The scan readings list on the Mining and Salvage views:
    the rows against the raw table, the marks, the bounds, and a fault costing only its part."""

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

    def test_mining_share_is_the_largest_where_two_mixes_list_an_ore(self):
        """PLAN T277 §4.4, round 5b (NP-R52): a Mining card's share is the ore's largest share at the
        spot, as the catalog's `at` has it, not the last row's (Terminus has two rock mixes: Titanium
        0.285 and 0.142 [seen 2026-12-05]). Checked against the raw table for every ship ore at every spot."""
        pairs = 0
        for sid, sp in self.ores["spots"].items():
            best = {}
            for r in sp["rocks"].get("ship") or []:
                best[r["ore"]] = max(best.get(r["ore"], 0), r["share"])
            for ore, share in best.items():
                with self.subTest(spot=sid, ore=ore):
                    self.assertEqual(self.ref.mining([ore], sid)["ores"][0]["share"], share)
                    pairs += 1
        self.assertGreater(pairs, 300)
        if self.this_build:
            self.assertEqual(self.ref.mining(["Titanium"], "terminus")["ores"][0]["share"], 0.285)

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
                 ("SCM", "MINE", "MINING", None, "MINING"),
                 # stage B2 (plan T1009): the words only 5.0's stream gives
                 ("STEALTH", None, "STEALTH", "STEALTH", None),
                 ("STEALTH", "TUR", "STEALTH/TURRET", "STEALTH", "TURRET"),
                 ("STEALTH", "SALV", "SALVAGE", None, "SALVAGE"),
                 ("SCM", "TUR", "SCM/TURRET", "SCM", "TURRET"),
                 ("NAV", "REFUEL", "NAV/REFUEL", "NAV", "REFUEL"),
                 ("SCM", "INACTIVE", "SCM/INACTIVE", "SCM", "INACTIVE"),
                 (None, "TUR", "TURRET", None, "TURRET")]
        for master, op, text, m, o in cases:
            got = views._mode(master, {"operator": op, "laser": None})
            self.assertEqual((got["text"], got["master"], got["operator"]), (text, m, o), (master, op))
            self.assertIn(got["text"], set(views.MODE_WORDS.values()) | set(views.OPERATOR_WORDS.values())
                          | set(views.MASTER_WORDS.values()), "every text is the module's own string")
        self.assertNotIn(("SCM", "QTM"), views.MODE_WORDS)
        from scdash import operatormode, readouts
        self.assertEqual(set(operatormode.STREAM_WORDS.values()) - set(views.OPERATOR_WORDS), set(),
                         "every operator word the stream gives has a cell word")
        self.assertEqual(set(readouts.MASTER_MODES.values()), set(views.MASTER_WORDS), "and every master")
        longest = max(list(views.MODE_WORDS.values()) + list(views.OPERATOR_WORDS.values()), key=len)
        self.assertLessEqual(len(longest), 24, "app.js RO_WORD_MAX cuts a longer word: %s" % longest)
        self.assertEqual(views._mode("NAV", {"operator": "FLT"})["text"], "NAV", "a word the views lack: none")


# ---------------------------------------------------------------------------- PLAN T277 §4.9: two rules in Now's place
#
# Stage PR (NP-R23 to R26): `sold_here` and `refinery_here`, the states (a) to (n) of §4.9 and the
# states §7 items 8 and 11 build to tempt them. Every place here is invented but the two gateways;
# arc-l1 and hur-l2 are place keys reference/refineries.json gives a refinery, a-city one it does not.
# The two gateway codes (round 5f, NP-R63) are real codes of reference/locations.json, written as it
# has them, and refineries.json gives both their place keys a refinery: every gateway has one [game].
# Every state a test looks at is also checked for NP-R25 (`StationCase.view`): with the two rules
# taken out of RULES the view is the same, or was Now.

STOP_NAMES = LocationNames({
    "RR_ARC_L1": {"name": "ARC-L1 Station", "short": "ARC-L1", "kind": "station", "place": "arc-l1",
                  "body": "ArcCorp", "system": "Stanton"},
    "RR_HUR_L2": {"name": "HUR-L2 Station", "short": "HUR-L2", "kind": "station", "place": "hur-l2",
                  "body": "Hurston", "system": "Stanton"},
    "Somewhere_Else": {"name": "A city", "short": "City", "kind": "landing zone", "place": "a-city",
                       "body": None, "system": "Stanton"},
    "RR_JP_StantonPyro": {"name": "Pyro Gateway", "short": "Pyro Gateway (Stanton)", "kind": "gateway",
                          "place": "pyro-gateway-stanton", "body": None, "system": "Stanton"},
    "RR_JP_PyroStanton": {"name": "Stanton Gateway", "short": "Stanton Gateway (Pyro)", "kind": "gateway",
                          "place": "stanton-gateway-pyro", "body": None, "system": "Pyro"},
})
STOP_REF = RefData()
GOLEM, LIBERATOR = "Drake Golem", "Anvil Liberator"
TWO = ("sold_here", "refinery_here")
RUN_ONLY = plan_of({"runs": [{"id": "r1", "name": "Run", "kind": "mining", "status": "in_progress",
                              "targets": ["Agricium"]}]})


class Stop:
    """Events for one invented session, in order, one second apart unless told. It enters the game
    world as a log-in aboard a ship (no landing line), so that a `dock` is a landing made in play,
    an arrival (PLAN §4.9); `world=False` stays at the menu (`enter` later, as test_picks.Log does)."""

    def __init__(self, world=True):
        self.st = State(STOP_NAMES, STOP_REF)
        self.t = T("2026-11-30T16:00:00.000Z")
        self.off = itertools.count(1)
        self.ev(E.SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        self.ev(E.Login, handle="Pilot_Example")
        if world:
            self.enter()

    def ev(self, cls, dt=1.0, **kw):
        self.t += dt
        self.st.apply(cls(session="s1", offset=next(self.off), t=self.t, **kw))
        return self

    def enter(self, landing=None, code=None):
        """`<Join PU>`, then for a log-in at a station (or a re-join after the menu) its landing line
        and the line naming the place a few ms before `Spawned!`, as the game writes them."""
        self.ev(E.JoinServer, shard="x")
        if landing is not None:
            self.ev(E.InventoryLocation, landing_from="0", landing_to=landing, location_from="0", location_to="1")
            self.ev(E.LocationInventory, 0.003, code=code)
        return self.ev(E.Spawned, 0.001)

    def menu(self):
        return self.ev(E.FrontEnd, reason="OnLobbyPostGameUnload")

    def respawn(self, landing, code):
        self.ev(E.Incapacitated, 5.0)
        self.ev(E.InventoryLocation, 18.0, landing_from="0", landing_to=landing, location_from="0", location_to="9")
        self.ev(E.LocationInventory, 0.002, code=code)
        return self.ev(E.Spawned, 0.001)

    def dock(self, code, landing="7"):
        self.ev(E.InventoryLocation, landing_from="0", landing_to=landing, location_from="0", location_to="1")
        return self.ev(E.LocationInventory, 0.01, code=code)

    def undock(self, landing="7"):
        return self.ev(E.InventoryLocation, landing_from=landing, landing_to="0", location_from="1", location_to="0")

    def walk(self, landing="7"):
        """A walk between zones: the landing id stays, the zone changes."""
        return self.ev(E.InventoryLocation, landing_from=landing, landing_to=landing, location_from="1", location_to="2")

    def straight(self, to, frm="7", dt=1.0):
        """The landing id straight from one non-zero id to another, no zero between: a jump
        through a jump point, or the game writing a respawn's place again [seen 2026-12-06]."""
        return self.ev(E.InventoryLocation, dt, landing_from=frm, landing_to=to, location_from=frm, location_to="2")

    def server_change(self, dt=1.0):
        """A change of server in game: `<Join PU>` then `Spawned!` while in the game world, no
        downing line (a respawn with no incident). The join comes `dt` after the last event and
        `Spawned!` 0.5 s after the join. With no incident the respawn keeps a location whose time is
        at most 5 s before `Spawned!` (`State._respawn`): the test asserts which it was."""
        return self.ev(E.JoinServer, dt, shard="y").ev(E.Spawned, 0.5)

    def jump(self, code, vid="2"):
        """The carrier's quantum jump: a target, then its arrival (an undocked location)."""
        self.ev(E.QuantumTarget, vehicle_class="ANVL_Liberator", vehicle_id=vid, code=code)
        return self.ev(E.QuantumArrived, 60.0, vehicle_class="ANVL_Liberator", vehicle_id=vid)

    def board(self, name=GOLEM):
        return self.ev(E.ChannelJoined, name=name, owner="Pilot_Example")

    def up(self, cls="DRAK_Golem", vid="5"):
        return self.ev(E.SeatLeft, vehicle_class=cls, vehicle_id=vid)

    def off_ship(self, name=GOLEM):
        return self.ev(E.ChannelLeft, name=name, owner="Pilot_Example")

    def sell(self, result="Success"):
        self.ev(E.CommoditySell, shop="Admin Office", resource_id="r1", amount=1000.0, quantity="1", box=None)
        if result is not None:
            self.ev(E.ShopResult, 0.5, shop=None, result=result, trade="Selling")
        return self

    def order_done(self, station="ARC-L1 Station"):
        return self.ev(E.RefineryDone, count=1, station=station)

    def until(self, t):
        """An event that changes nothing but the session's last event time, at `t`."""
        return self.ev(E.GameVersion, t - self.t, version="4.10")

    def sale_t(self):
        return self.st.trade[-1]["t"]


def view_without_two(st, plan, pick=None):
    kept = [r for r in rules.RULES if r[0] not in TWO]
    with mock.patch.object(rules, "RULES", kept):
        return rules.choose(st, plan, pick, True)[0]["auto"]


class StationCase(unittest.TestCase):
    def view(self, stop, plan=None, pick=None):
        out, _ = rules.choose(stop.st, plan, pick, True)
        old = view_without_two(stop.st, plan)
        self.assertTrue(out["auto"] == old or old == "now", "NP-R25: %s took the place of %s" % (out["auto"], old))
        return out

    def assertRule(self, stop, rule, plan=None):
        out = self.view(stop, plan)
        view = {"sold_here": "selling", "refinery_here": "refinery", "else": "now"}.get(rule)
        self.assertEqual(out["rule"], rule)
        if view:
            self.assertEqual(out["auto"], view)
        return out


class SoldHereTest(StationCase):
    """NP-R23."""

    def test_fits_from_the_sale_to_second_900_not_at_901_with_now_s_key_and_the_time_in_words(self):
        s = Stop().dock("RR_ARC_L1").sell()
        out = self.assertRule(s, "sold_here")
        self.assertEqual(out["why"], "A sale was logged here at %s" % clock(s.sale_t(), seconds=False))
        self.assertEqual(out["context"], "now:arc-l1")
        self.assertRule(s.until(s.sale_t() + rules.SALE_HOLD_S), "sold_here")
        self.assertRule(s.until(s.sale_t() + 901), "else")

    def test_each_new_sale_renews_its_fifteen_minutes(self):
        s = Stop().dock("RR_ARC_L1").sell()
        first = s.sale_t()
        s.until(first + 800).sell()
        self.assertRule(s.until(first + 1000), "sold_here")

    def test_a_sale_at_another_place_does_not_fit(self):
        s = Stop().dock("RR_ARC_L1").sell().undock().dock("RR_HUR_L2", landing="8")
        self.assertRule(s, "else")

    def test_a_sale_whose_last_inventory_location_is_another_place_does_not_fit(self):
        """Review T312 (M14): a stay begun by a quantum arrival at a-city while the last inventory
        location is still ARC-L1's; a sale logged then has `at` ARC-L1, so it is not this place's:
        Now. Only the check of the sale's place keeps it out (the sale is inside the stay)."""
        s = Stop().dock("RR_ARC_L1").undock().board(LIBERATOR).jump("Somewhere_Else").up("ANVL_Liberator", "2")
        s.sell()
        self.assertEqual((s.st.stay["place"], s.st.trade[-1]["at"]), ("a-city", "RR_ARC_L1"))
        self.assertGreaterEqual(s.sale_t(), s.st.stay["t"])
        self.assertRule(s, "else")

    def test_a_sale_here_then_away_and_back_within_the_fifteen_minutes(self):
        """§7 item 8, state (o) with no mining (round 5a): a sale counts only in the stay it was made
        in. A sale at the station, a quantum arrival elsewhere, back and docked on foot within 900 s
        of the sale: Now. A new sale there brings Selling."""
        s = Stop().dock("RR_ARC_L1").sell().undock().board(LIBERATOR).jump("RR_HUR_L2")
        self.assertRule(s, "else")
        s.jump("RR_ARC_L1", vid="2").dock("RR_ARC_L1").up("ANVL_Liberator", "2")
        self.assertLess(s.t - s.sale_t(), rules.SALE_HOLD_S, "back within the fifteen minutes")
        self.assertEqual((s.st.location["docked"], s.st.stay["place"]), (True, "arc-l1"))
        self.assertRule(s, "else")
        self.assertRule(s.sell(), "sold_here")

    def test_state_o_with_mining_back_after_a_sale_is_refinery_never_selling(self):
        """State (o) after mining: the sale, away, back and docked (an arrival) within 900 s of the
        sale: Refinery, and at no event after the return Selling."""
        s = Stop().board().dock("RR_ARC_L1").up().sell().undock().dock("RR_HUR_L2", landing="8")
        sale = s.sale_t()
        s.undock(landing="8").dock("RR_ARC_L1")
        self.assertIsNotNone(s.st.stay["docked_t"], "an arrival")
        self.assertRule(s, "else")
        self.assertRule(s.up(), "refinery_here")
        while s.t < sale + rules.SALE_HOLD_S:
            self.assertRule(s.until(min(s.t + 60, sale + rules.SALE_HOLD_S)), "refinery_here")

    def test_state_p_a_sale_the_menu_and_back_at_the_same_station(self):
        s = Stop().dock("RR_ARC_L1").sell().menu().enter(landing="7", code="RR_ARC_L1")
        self.assertLess(s.t - s.sale_t(), rules.SALE_HOLD_S)
        self.assertRule(s, "else")

    def test_a_refused_sale_does_not_fit_and_one_with_no_result_logged_does(self):
        self.assertRule(Stop().dock("RR_ARC_L1").sell(result="Failed"), "else")
        self.assertRule(Stop().dock("RR_ARC_L1").sell(result=None), "sold_here")

    def test_in_a_seat_it_does_not_fit(self):
        s = Stop().dock("RR_ARC_L1").board(LIBERATOR).sell()       # the Liberator has no job: no `ship` rule
        self.assertRule(s, "else")
        self.assertRule(s.up("ANVL_Liberator", "2"), "sold_here")

    def test_a_plan_run_current_leaves_it_out(self):
        s = Stop().dock("RR_ARC_L1").sell()
        self.assertRule(s, "else", plan=RUN_ONLY)

    def test_an_active_contract_wins_whatever_was_sold(self):
        s = Stop().dock("RR_ARC_L1").ev(E.ContractAccepted, title="Deliver the crates", mission_id="m1").sell()
        self.assertEqual(self.view(s)["rule"], "contract")

    def test_no_place_no_rule(self):
        s = Stop().sell()                                          # the log names no place
        self.assertIsNone(s.st.location)
        self.assertRule(s, "else")

    # Round 5d (T321, NP-R59 and NP-R60): a respawn ends the stay, and nothing from before it counts
    # after it. A change of server in game is a respawn with no incident.

    def assertKeptAndInside(self, s):
        """The premise of the cases where the respawn kept the location: still docked at ARC-L1, a
        stay there, and the sale inside its fifteen minutes (so only the stay's start keeps it out)."""
        self.assertEqual(s.st.location["code"], "RR_ARC_L1", "the location is kept")
        self.assertEqual(s.st.stay["place"], "arc-l1")
        self.assertLess(s.t - s.sale_t(), rules.SALE_HOLD_S, "the sale is inside its fifteen minutes")

    def test_a_sale_then_a_server_change_that_keeps_the_location_is_now(self):
        """K1 and K4 (review probe7's R3): docked, a sale, a change of server within 5 s of the last
        location line. The sale was made before the respawn: Now. A new sale after it: Selling."""
        s = Stop().dock("RR_ARC_L1").sell().server_change()
        self.assertKeptAndInside(s)
        self.assertRule(s, "else")
        self.assertRule(s.until(s.t + 60).sell(), "sold_here")

    def test_a_sale_just_after_a_walk_between_zones_then_a_server_change_is_now(self):
        """K1b: docked 300 s, a walk between zones (it moves the location's time), a sale 2 s later,
        then a change of server inside the 5 s: Now."""
        s = Stop().dock("RR_ARC_L1")
        s.until(s.t + 300).walk().sell().server_change()
        self.assertKeptAndInside(s)
        self.assertRule(s, "else")

    def test_a_sale_then_a_server_change_that_forgets_the_location(self):
        """K1c, K4c and K4d: a change of server more than 5 s after the last location line forgets the
        location: Now, and a sale then (no stay) is Now too. A walk between zones at the same landing
        id sets the location anew with no arrival (NP-R60); a sale after it: Selling."""
        s = Stop().dock("RR_ARC_L1").sell().server_change(10.0)
        self.assertIsNone(s.st.location, "the location is forgotten")
        self.assertRule(s, "else")
        self.assertRule(s.until(s.t + 60).sell(), "else")
        s.walk()
        self.assertIsNone(s.st.stay["docked_t"], "a walk after a respawn is no arrival")
        self.assertRule(s, "else")
        self.assertRule(s.sell(), "sold_here")

    def test_a_sale_a_death_and_a_respawn_there_is_now_and_a_new_sale_is_selling(self):
        """K3: the sale, a death, a respawn at the same station (its place written): Now. A new sale
        there: Selling."""
        s = Stop().dock("RR_ARC_L1").sell().respawn("7", "RR_ARC_L1")
        self.assertRule(s, "else")
        self.assertRule(s.until(s.t + 30).sell(), "sold_here")


class RefineryHereTest(StationCase):
    """NP-R24: Refinery after mining, or where an order completed, from the arrival for 1,200 s."""

    def mined_and_docked(self, code="RR_ARC_L1"):
        """C1's first test: the mining ship lands, the docked line first and the seat left after it,
        with the ship record aboard before."""
        return Stop().board().dock(code)

    def test_c1_the_mining_ship_lands_then_the_seat_is_left(self):
        s = self.mined_and_docked()
        self.assertEqual(self.view(s)["rule"], "ship", "in the Golem's seat: its view")
        out = self.assertRule(s.up(), "refinery_here")
        docked = s.st.stay["docked_t"]
        self.assertLess(s.st.mined_t, docked)
        self.assertEqual(out["why"], "On foot at a refinery after mining this session (docked %s)"
                         % clock(docked, seconds=False))
        self.assertEqual(out["context"], "now:arc-l1")

    def test_until_second_1200_after_the_arrival_not_1201(self):
        s = self.mined_and_docked().up()
        docked = s.st.stay["docked_t"]
        self.assertRule(s.until(docked + rules.STATION_HOLD_S), "refinery_here")
        self.assertRule(s.until(docked + 1201), "else")

    def test_state_m_logged_in_at_the_station_flew_out_mined_landed_there_again(self):
        s = Stop(world=False).enter(landing="7", code="RR_ARC_L1").board()
        self.assertIsNone(s.st.stay["docked_t"], "a log-in is no arrival")
        s.undock().until(s.t + 1800).dock("RR_ARC_L1").up()
        self.assertRule(s, "refinery_here")

    def test_state_n_a_carrier_s_quantum_arrival_the_mining_ship_boarded_after_then_docked(self):
        s = Stop().board(LIBERATOR).jump("RR_ARC_L1").up("ANVL_Liberator", "2").off_ship(LIBERATOR)
        self.assertRule(s, "else", )
        s.board().dock("RR_ARC_L1").up()
        st = s.st
        self.assertLess(st.stay["t"], st.mined_t, "the stay began before the first evidence (C1 on `t` fails)")
        self.assertLess(st.mined_t, st.stay["docked_t"])
        self.assertRule(s, "refinery_here")

    def test_c1_the_mining_ship_first_boarded_in_this_station_s_hangar_does_not_fit(self):
        s = Stop().dock("RR_ARC_L1").board().up()
        self.assertGreater(s.st.mined_t, s.st.stay["docked_t"])
        self.assertRule(s, "else")

    def test_an_order_completed_here_fits_with_no_mining_and_says_so(self):
        s = Stop().dock("RR_ARC_L1").up("ANVL_Liberator", "2").order_done()
        self.assertIsNone(s.st.mined_t)
        out = self.assertRule(s, "refinery_here")
        self.assertEqual(out["why"], "A work order completed here at %s" % clock(s.st.refinery[-1]["t"], seconds=False))

    def test_no_mining_aboard_and_no_completed_order_here(self):
        self.assertRule(Stop().dock("RR_ARC_L1"), "else")
        self.assertRule(Stop().dock("RR_ARC_L1").order_done("HUR-L2 Station"), "else")

    def test_a_place_with_no_refinery(self):
        self.assertRule(self.mined_and_docked("Somewhere_Else").up(), "else")

    def test_not_docked_a_quantum_arrival_on_foot_in_a_carrier(self):
        """§4.9 (d), §7 item 11: arrived by quantum at the station's place in a carrier, up from its seat."""
        s = Stop().board().up().off_ship().board(LIBERATOR).jump("RR_ARC_L1").up("ANVL_Liberator", "2")
        self.assertFalse(s.st.location["docked"])
        self.assertIsNotNone(s.st.mined_t)
        self.assertRule(s, "else")

    def test_a_quantum_arrival_at_the_same_place_after_docking_is_not_docked(self):
        """A quantum arrival at the place key of the stay continues the stay (its `docked_t` kept)
        but is no docked location: Refinery needs the location docked as well as the arrival."""
        s = self.mined_and_docked().up()
        self.assertRule(s, "refinery_here")
        s.board(LIBERATOR).jump("RR_ARC_L1").up("ANVL_Liberator", "2")
        self.assertIsNotNone(s.st.stay["docked_t"], "the stay and its arrival go on")
        self.assertFalse(s.st.location["docked"])
        self.assertRule(s, "else")

    def test_both_fit_and_selling_stands_first(self):
        """After mining, a carrier's quantum arrival at the station's place starts the stay; a sale
        logged there (the last inventory location is the station's, from an earlier visit); then the
        docking, an arrival later than the sale. The sale is in this stay and not after the arrival,
        so both rules' conditions hold, and `sold_here` stands first (§4.9)."""
        s = self.mined_and_docked().up().undock().board(LIBERATOR).jump("RR_ARC_L1").up("ANVL_Liberator", "2")
        s.sell().dock("RR_ARC_L1").up()
        st = s.st
        self.assertTrue(st.stay["t"] <= s.sale_t() < st.stay["docked_t"])
        self.assertIsNotNone(rules._refinery_here(rules.Facts(st, None, True)))
        self.assertRule(s, "sold_here")

    def test_state_q_an_order_completed_while_elsewhere_then_the_arrival_there(self):
        """State (q): the order's line comes while the user is at another place; then the arrival at
        its station, on foot, no mining: Refinery, naming the order (round 5a: any order of the session)."""
        s = Stop().dock("Somewhere_Else").order_done("ARC-L1 Station")
        order = s.st.refinery[-1]["t"]
        s.undock().dock("RR_ARC_L1", landing="8").up("ANVL_Liberator", "2")
        self.assertIsNone(s.st.mined_t)
        out = self.assertRule(s, "refinery_here")
        self.assertEqual(out["why"], "A work order completed here at %s" % clock(order, seconds=False))

    def test_why_names_the_newest_order_here(self):
        """Review T312, T2: two orders completed here five minutes apart: `why` names the second."""
        s = Stop().dock("RR_ARC_L1").up("ANVL_Liberator", "2").order_done()
        first = s.st.refinery[-1]["t"]
        s.until(first + 300).order_done()
        newest = s.st.refinery[-1]["t"]
        self.assertNotEqual(clock(first, seconds=False), clock(newest, seconds=False))
        self.assertEqual(self.assertRule(s, "refinery_here")["why"],
                         "A work order completed here at %s" % clock(newest, seconds=False))

    def test_why_names_the_newest_sale_after_a_renewal(self):
        """Review T312, T2: a second sale five minutes after the first: `why` names the second."""
        s = Stop().dock("RR_ARC_L1").sell()
        first = s.sale_t()
        s.until(first + 300).sell()
        self.assertNotEqual(clock(first, seconds=False), clock(s.sale_t(), seconds=False))
        self.assertEqual(self.assertRule(s, "sold_here")["why"],
                         "A sale was logged here at %s" % clock(s.sale_t(), seconds=False))

    def test_why_is_worded_in_the_build_s_zone_two_fixed_zones(self):
        """NP-R50, through board.build so that its call of rules.choose is covered."""
        s = Stop().dock("RR_ARC_L1").sell()
        texts = []
        for tz in (timezone.utc, timezone(timedelta(hours=5, minutes=30))):
            p = board.build(s.st, None, {}, s.t + 1, game_running=True, tz=tz)
            self.assertEqual(p["view"]["why"], "A sale was logged here at %s" % clock(s.sale_t(), tz, seconds=False))
            texts.append(p["view"]["why"])
        self.assertNotEqual(texts[0], texts[1])

    def test_why_names_the_day_of_an_order_from_the_day_before(self):
        """NP-R50: a time whose local date is not the session's last event's has its day before it."""
        utc = timezone.utc
        s = Stop().order_done("ARC-L1 Station")
        order = s.st.refinery[-1]["t"]
        s.until(T("2026-12-01T01:00:00.000Z")).dock("RR_ARC_L1").up("ANVL_Liberator", "2")
        p = board.build(s.st, None, {}, s.t + 1, game_running=True, tz=utc)
        self.assertEqual(p["view"]["rule"], "refinery_here")
        self.assertEqual(p["view"]["why"], "A work order completed here at %s" % day_clock(order, utc))
        self.assertEqual(p["view"]["why"], "A work order completed here at Nov 30, 4:00 PM")

    def test_a_sale_after_docking_gives_selling_then_now_never_refinery(self):
        s = self.mined_and_docked().up()
        self.assertRule(s, "refinery_here")
        s.until(s.t + 120).sell()
        self.assertRule(s, "sold_here")
        s.until(s.sale_t() + 901)
        self.assertLess(s.t - s.st.stay["docked_t"], rules.STATION_HOLD_S, "still inside Refinery's 20 minutes")
        self.assertRule(s, "else")

    def test_in_a_seat_it_does_not_fit(self):
        """In the Golem's seat the `ship` rule stands above; in a seat of a ship with no job, only the
        on-foot condition keeps Refinery out."""
        s = self.mined_and_docked().up().off_ship().board(LIBERATOR)
        self.assertRule(s, "else")

    def test_a_plan_run_current_leaves_it_out(self):
        self.assertRule(self.mined_and_docked().up(), "else", plan=RUN_ONLY)

    def test_state_j_logged_in_already_docked_an_order_completed_here(self):
        s = Stop(world=False).enter(landing="7", code="RR_ARC_L1").order_done()
        self.assertIsNone(s.st.stay["docked_t"])
        self.assertRule(s, "else")

    def test_state_k_back_from_the_menu_with_no_arrival_before_it(self):
        s = Stop(world=False).enter(landing="7", code="RR_ARC_L1").order_done().menu().enter(landing="7", code="RR_ARC_L1")
        self.assertIsNone(s.st.stay["docked_t"])
        self.assertRule(s, "else")

    def test_state_k_back_from_the_menu_after_an_arrival_before_it(self):
        """Round 5 (P1's builder's doubt): docked at a refinery station in play after mining (an
        arrival), to the menu, back at the same station. The re-join writes its landing line before
        `Spawned!`; with the same landing id as before the menu and with a new one."""
        for landing in ("7", "9"):
            with self.subTest(landing=landing):
                s = self.mined_and_docked().up()
                self.assertRule(s, "refinery_here")
                s.menu().enter(landing=landing, code="RR_ARC_L1")
                self.assertTrue(s.st.location["docked"])
                self.assertIsNone((s.st.stay or {}).get("docked_t"), "no arrival in the stay after the re-join")
                self.assertRule(s, "else")

    def test_state_l_a_respawn_at_the_station_after_mining(self):
        s = self.mined_and_docked().up()
        self.assertRule(s, "refinery_here")
        s.respawn("7", "RR_ARC_L1")
        self.assertEqual(s.st.stay["place"], "arc-l1")
        self.assertIsNone(s.st.stay["docked_t"])
        self.assertRule(s, "else")

    # Round 5d (T321, NP-R60): a respawn ends the landing's standing, so a location set anew after it
    # without a new landing is no arrival.

    def gone_quiet(self):
        """Mined, docked on foot (Refinery), then 1,300 s on: Refinery's 1,200 s are over."""
        s = self.mined_and_docked().up()
        self.assertRule(s, "refinery_here")
        self.assertRule(s.until(s.t + 1300), "else")
        return s

    def test_after_a_death_with_no_place_line_a_walk_between_zones_does_not_bring_refinery(self):
        """K5: a death whose respawn wrote no place line (the location is forgotten), then a walk
        between zones at the same landing id: no arrival, Now."""
        s = self.gone_quiet().ev(E.Incapacitated, 5.0).ev(E.Spawned, 18.0)
        self.assertIsNone(s.st.location, "the location is forgotten")
        s.walk()
        self.assertIsNone(s.st.stay["docked_t"], "a walk after a respawn is no arrival")
        self.assertRule(s, "else")

    def test_after_a_server_change_with_no_place_line_a_walk_between_zones_does_not_bring_refinery(self):
        """K6: K5 with a change of server in game in place of the death."""
        s = self.gone_quiet().server_change()
        self.assertIsNone(s.st.location, "the location is forgotten")
        s.walk()
        self.assertIsNone(s.st.stay["docked_t"], "a walk after a respawn is no arrival")
        self.assertRule(s, "else")

    def test_refinery_showing_then_a_server_change_is_now(self):
        """K7: mined, docked on foot (Refinery), a change of server inside the 5 s (the location
        kept): a respawn's stay has no arrival, Now."""
        s = self.mined_and_docked().up()
        self.assertRule(s, "refinery_here")
        s.server_change()
        self.assertEqual(s.st.location["code"], "RR_ARC_L1", "the location is kept")
        self.assertIsNone(s.st.stay["docked_t"])
        self.assertRule(s, "else")

    # Round 5e (T373, NP-R61): a change straight from one landing id to another is no landing; it
    # keeps the standing of the landing it continues.

    def test_a_respawn_moved_to_a_refinery_seconds_after_spawned_does_not_bring_refinery(self):
        """C1 on screen: mined, died docked at a city with no refinery, woke there, then the place
        written again 4.3 s after `Spawned!`, straight to a station with one: Now."""
        s = Stop().board().dock("Somewhere_Else").up()
        self.assertRule(s, "else")
        s.respawn("7", "Somewhere_Else")
        s.straight("8", dt=4.3)
        s.ev(E.LocationInventory, 0.002, code="RR_HUR_L2")
        self.assertEqual((s.st.location["code"], s.st.stay["place"]), ("RR_HUR_L2", "hur-l2"))
        self.assertTrue(s.st.ref.has_refinery("hur-l2"), "the premise: the place has a refinery")
        self.assertIsNone(s.st.stay["docked_t"])
        self.assertRule(s, "else")

    def test_mined_then_straight_from_one_landing_made_in_play_to_a_refinery_brings_refinery(self):
        """C8 on screen: a jump through a jump point after a landing made in play is an arrival."""
        s = Stop().board().dock("Somewhere_Else").up()
        self.assertRule(s, "else")
        s.straight("8", dt=230.0)
        s.ev(E.LocationInventory, 0.002, code="RR_HUR_L2")
        self.assertEqual(s.st.stay["place"], "hur-l2")
        self.assertIsNotNone(s.st.stay["docked_t"], "an arrival at the far place (NP-R61)")
        self.assertRule(s, "else")
        self.assertRule(s.up(), "refinery_here")

    def test_ores_picked_on_foot_at_a_refinery_station_with_no_mining_stays_now(self):
        """§7 item 8: the picks are no evidence."""
        s = Stop().dock("RR_ARC_L1")
        user = {"picks": {"ores": [{"ore": "Gold", "min_quality": None}], "ores_at": "2026-11-30T15:59:00.000Z",
                          "over": None, "place": None}}
        p = board.build(s.st, None, user, s.t + 1, game_running=True)
        self.assertEqual((p["view"]["name"], p["view"]["rule"]), ("now", "else"))

    # Round 5f (T377, NP-R63): Refinery only with a pilot seat left at or after this stay's arrival
    # (`state.ship_left`). The landing id is gained in flight, on entering the place's landing zone,
    # and the state reads the user as not seated after any seat left until a new ship record: so
    # "sticky" below, `board().up()` before the docking, is the user flying in with the state
    # reading them on foot, and no seat is left after the arrival.

    def sticky(self):
        """The mining ship boarded (mining evidence) and its seat left once: from here the state
        reads the user as not seated, though no seat is left after a later arrival."""
        s = Stop().board().up()
        self.assertIs(s.st.ship["seated"], False, "the premise: the state reads not seated")
        return s

    def assertTempting(self, s, place):
        """The premises the condition alone must turn away: an arrival at `place`, a place with a
        refinery, mining before the arrival, read on foot, and no seat left since the arrival."""
        st = s.st
        self.assertEqual(st.stay["place"], place)
        self.assertIsNotNone(st.stay["docked_t"], "an arrival")
        self.assertTrue(st.ref.has_refinery(place), "the premise: the place has a refinery")
        self.assertLess(st.mined_t, st.stay["docked_t"], "mining before the arrival")
        self.assertTrue(rules.Facts(st, None, True).on_foot, "read on foot")
        self.assertLess(st.ship_left["t"], st.stay["docked_t"], "no seat left since the arrival")

    def test_a_gateway_flown_through_never_fits(self):
        """(r): the near gateway's landing zone entered after mining, the state reading not seated."""
        s = self.sticky().dock("RR_JP_StantonPyro")
        self.assertTempting(s, "pyro-gateway-stanton")
        self.assertRule(s, "else")

    def test_the_far_gateway_through_zero_never_fits(self):
        """(r): after the tunnel the id goes to zero and the far gateway's is gained from zero."""
        s = self.sticky().dock("RR_JP_StantonPyro")
        s.undock().dock("RR_JP_PyroStanton", landing="8")
        self.assertTempting(s, "stanton-gateway-pyro")
        self.assertRule(s, "else")

    def test_the_far_gateway_straight_never_fits(self):
        """(r): the id straight from the near gateway's to the far one's (NP-R61's case, an arrival)."""
        s = self.sticky().dock("RR_JP_StantonPyro").straight("8")
        s.ev(E.LocationInventory, 0.01, code="RR_JP_PyroStanton")
        self.assertTempting(s, "stanton-gateway-pyro")
        self.assertRule(s, "else")

    def test_a_station_zone_entered_fits_only_at_the_seat_left(self):
        """(s): a station's zone entered the same way: Now while flying in, Refinery at the seat left."""
        s = self.sticky().dock("RR_ARC_L1")
        self.assertTempting(s, "arc-l1")
        self.assertRule(s, "else")
        out = self.assertRule(s.up(), "refinery_here")
        self.assertEqual(s.st.ship_left["t"], s.t, "it fits at the very event the seat is left")
        self.assertEqual(out["context"], "now:arc-l1")

    def test_a_seat_left_before_the_arrival_does_not_count(self):
        """(t): the stay starts at a quantum arrival at the station's own place, a seat is left, then
        the zone is entered and no seat after: the seat is asked from `docked_t`, not `stay["t"]`."""
        s = Stop().board().jump("RR_ARC_L1").up().dock("RR_ARC_L1")
        st = s.st
        self.assertTrue(st.stay["t"] < st.ship_left["t"] < st.stay["docked_t"])
        self.assertTempting(s, "arc-l1")
        self.assertRule(s, "else")

    def test_a_seat_left_at_the_arrival_s_own_time_counts(self):
        """A seat-left line with the arrival's own event time counts: at or after, not after."""
        s = Stop().board().dock("RR_ARC_L1")
        s.ev(E.SeatLeft, 0.0, vehicle_class="DRAK_Golem", vehicle_id="5")
        self.assertEqual(s.st.ship_left["t"], s.st.stay["docked_t"])
        self.assertRule(s, "refinery_here")

    def test_a_seat_left_in_an_earlier_stay_does_not_count(self):
        """(G10): landed, the seat left, a take-off and a landing again at the same station, seated
        all the while: Now until a seat is left in the new stay."""
        s = self.mined_and_docked().up()
        self.assertRule(s, "refinery_here")
        s.undock().dock("RR_ARC_L1")
        self.assertTempting(s, "arc-l1")
        self.assertRule(s, "else")
        self.assertRule(s.up(), "refinery_here")

    def test_a_completed_order_needs_the_seat_left_too(self):
        """(q), no ship record at all: an order completed here, then an arrival: Now; the seat of a
        ship with no mining job left after it: Refinery, by the order, still no mining."""
        s = Stop().order_done().dock("RR_ARC_L1")
        self.assertIsNone(s.st.ship_left, "no seat left in the session")
        self.assertIsNone(s.st.mined_t)
        self.assertRule(s, "else")
        out = self.assertRule(s.up("ANVL_Liberator", "2"), "refinery_here")
        self.assertIsNone(s.st.mined_t, "a seat of a ship with no mining job is no mining evidence")
        self.assertEqual(out["why"], "A work order completed here at %s" % clock(s.st.refinery[-1]["t"], seconds=False))

    def test_a_landing_at_a_gateway_fits_at_the_seat_left(self):
        """(u): a gateway is a refinery station; a stop there after mining with the seat left fits."""
        s = Stop().board().dock("RR_JP_StantonPyro").up()
        self.assertGreaterEqual(s.st.ship_left["t"], s.st.stay["docked_t"])
        out = self.assertRule(s, "refinery_here")
        self.assertEqual(out["context"], "now:pyro-gateway-stanton")

    def test_a_ship_left_of_another_shape_gives_no_fit_and_no_error(self):
        """The brief's rule: a `ship_left` that is not a dict with a number `t` never fits and never
        raises (a missing fact never makes a rule fit)."""
        s = self.mined_and_docked().up()
        self.assertRule(s, "refinery_here")
        good = s.st.ship_left
        for bad in ([good["t"]], {}, dict(good, t=None), dict(good, t=str(good["t"])), "left"):
            with self.subTest(ship_left=bad):
                s.st.ship_left = bad
                self.assertIsNone(rules._refinery_here(rules.Facts(s.st, None, True)))
                self.assertRule(s, "else")
        s.st.ship_left = good
        self.assertRule(s, "refinery_here")


class StationPickTest(StationCase):
    """NP-R26: both rules carry Now's key, so a hand pick outlives them."""

    def test_a_view_picked_under_now_is_kept_when_a_sale_is_logged_here(self):
        s = Stop().dock("RR_ARC_L1")
        self.assertRule(s, "else")
        pick = rules.pick(s.st, None, "cargo", True)
        out = self.view(s.sell(), pick=pick)
        self.assertEqual((out["auto"], out["name"], out["picked"], out["pick_dropped"]), ("selling", "cargo", True, False))

    def test_a_view_picked_while_sold_here_fits_is_kept_at_second_901(self):
        s = Stop().dock("RR_ARC_L1").sell()
        self.assertRule(s, "sold_here")
        pick = rules.pick(s.st, None, "mining", True)
        out = self.view(s.until(s.sale_t() + 901), pick=pick)
        self.assertEqual((out["auto"], out["name"], out["picked"], out["pick_dropped"]), ("now", "mining", True, False))

    def test_a_view_picked_while_refinery_here_fits_is_kept_at_second_1201(self):
        s = Stop().board().dock("RR_ARC_L1").up()
        self.assertRule(s, "refinery_here")
        pick = rules.pick(s.st, None, "cargo", True)
        out = self.view(s.until(s.st.stay["docked_t"] + 1201), pick=pick)
        self.assertEqual((out["auto"], out["name"], out["pick_dropped"]), ("now", "cargo", False))

    def test_a_change_of_place_still_drops_it(self):
        s = Stop().dock("RR_ARC_L1").sell()
        pick = rules.pick(s.st, None, "mining", True)
        out = self.view(s.undock().dock("RR_HUR_L2", landing="8"), pick=pick)
        self.assertTrue(out["pick_dropped"])


class OnlyNowReplacedTest(unittest.TestCase):
    """NP-R25 over every sanitized sample, read event by event with no plan and with RUN_A: the view
    chosen with the two rules taken out of RULES is the same, or was Now."""

    def test_every_sample_at_every_event(self):
        fired = 0
        for path in sorted(lib.SAMPLES.glob("*.log")):
            events = pipeline.read_whole(path, NAMES).events
            for plan in (None, RUN_A):
                st = State(NAMES)
                for ev in events:
                    st.apply(ev)
                    out = rules.choose(st, plan, None, True)[0]
                    old = view_without_two(st, plan)
                    fired += out["rule"] in TWO
                    self.assertTrue(out["auto"] == old or old == "now",
                                    "%s at offset %d: %s took the place of %s" % (path.name, ev.offset, out["auto"], old))
        # Not an empty comparison: run_a.log read with no plan reaches Refinery at MIC-L2 after mining
        # (6 events on 2026-12-05).
        self.assertGreater(fired, 0)


# ---------------------------------------------------------------- the views without a plan (PLAN T277 §4.5, stage P3)

import test_picks as TP                     # its invented session (Log), places and pick helpers
from scdash import catalog, views as V      # noqa: E402

TP_NAMES = TP.NAMES


def _size(rocks, chance, scan, alikes=()):
    return {"rocks": rocks, "chance": chance, "scan": scan,
            "lookalikes": [{"ore": o, "scan": s, "same_spots": list(sp)} for o, s, sp in alikes]}


def _ship_ore(tier, sig, scan, alikes=(), refined=None):
    return {"tier": tier, "refined": refined, "rocks": {"R_" + str(sig): {
        "mode": "ship", "setting": "asteroid", "signature": sig,
        "clusters": [{"preset": "p", "sizes": [_size(3, 0.6, scan, alikes), _size(4, 0.3, scan + scan // 3)]}]}}}


def _deposit_ore(mode, sig):
    return {"tier": None, "refined": None, "rocks": {"D_" + str(sig): {"mode": mode, "signature": sig}}}


def _row(ore, share, rock=None):
    return {"ore": ore, "rock": rock or ("R_%s" % ore), "share": share, "mix": "m", "cluster": "p"}


# An invented ore table (every name made up but the spot keys test_picks' places use): "lyria" has
# six ship ores and two deposits; its commonest ship ore (Alpha) is its most common tier, two Rare
# ores stand in name order against their shares (Beta 0.1, Delta 0.3), Gamma is the rarest and the
# least common, Epsilon has no tier. "daymar" is the place's moon's sibling in its system;
# "far-belt" is in another system.
INVENTED = {
    "ores": {
        "Alpha": _ship_ore("Common", 1000, 3000, refined="Alpha Bar"),
        "Beta": _ship_ore("Rare", 2000, 6000, alikes=[("Gamma", 6050, ["lyria"]), ("Alpha", 6030, ["daymar"])]),
        "Delta": _ship_ore("Rare", 2500, 7500),
        "Gamma": _ship_ore("Legendary", 3000, 9000),
        "Epsilon": _ship_ore(None, 1200, 3600),
        "Omega": _ship_ore("Epic", 4000, 12000),
        "Hando": _deposit_ore("hand", 3000),
        "Rocky": _deposit_ore("vehicle", 4000),
    },
    "spots": {
        "lyria": {"name": "Lyria", "system": "Stanton", "body": "Lyria", "kind": "moon", "mixes": ["m"],
                  "rocks": {"ship": [_row("Alpha", 0.4, "R_1000"), _row("Delta", 0.3, "R_2500"), _row("Beta", 0.1, "R_2000"),
                                     _row("Epsilon", 0.1, "R_1200"), _row("Gamma", 0.05, "R_3000"), _row("Omega", 0.05, "R_4000")],
                            "hand": [_row("Hando", 0.5, "D_3000")], "vehicle": [_row("Rocky", 0.5, "D_4000")]}},
        "daymar": {"name": "Daymar", "system": "Stanton", "body": "Daymar", "kind": "moon", "mixes": ["m"],
                   "rocks": {"ship": [_row("Omega", 0.2, "R_4000"), _row("Alpha", 0.8, "R_1000")]}},
        "far-belt": {"name": "Far Belt", "system": "Pyro", "body": None, "kind": "belt", "mixes": ["m"],
                     "rocks": {"ship": [_row("Omega", 0.6, "R_4000"), _row("Beta", 0.4, "R_2000")]}},
        "near-l1": {"name": "Near L1", "system": "Stanton", "body": None, "kind": "field", "mixes": ["m"],
                    "rocks": {"ship": [_row("Omega", 0.3, "R_4000")]}},
        "lyria-2": {"name": "Lyria Two", "system": "Stanton", "body": "Lyria", "kind": "field", "mixes": ["m"],
                    "rocks": {"ship": [_row("Omega", 0.1, "R_4000")]}},
    }}
CRAFTING = {"ores": {
    "Alpha": {"blueprints": 41, "kinds": [{"kind": "ship components", "count": 22}, {"kind": "armor", "count": 12},
                                          {"kind": "ship weapons", "count": 7}],
              "stats": ["Integrity", "Cooling"], "top": [{"item": "Omnisky XII Cannon", "amount": 2.08, "unit": "SCU"}]},
    "Beta": {"blueprints": 1, "kinds": [{"kind": "armor", "count": 1}], "stats": None, "top": None}}}
PRICES = {"commodities": {
    "Alpha Bar": {"rows": [{"terminal": "t1", "place": "arc-l1", "buy": None, "sell": 9400, "date": "2026-11-26"},
                           {"terminal": "t2", "place": "hur-l2", "buy": None, "sell": 9900, "date": "2026-11-20"},
                           {"terminal": "t3", "place": "rmb-puri", "buy": None, "sell": 12000, "date": "2026-11-25"}]},
    "Recycled Material Composite": {"rows": [{"terminal": "t1", "place": "arc-l1", "buy": None, "sell": 7700, "date": "2026-11-26"}]},
    "Gold": {"rows": [{"terminal": "t1", "place": "arc-l1", "buy": 5000, "sell": 6000, "date": "2026-11-24"}]}},
    "terminals": {"t1": {"terminal": "t1", "type": "commodity", "place": "arc-l1", "system": "Stanton"},
                  "t2": {"terminal": "t2", "type": "commodity", "place": "hur-l2", "system": "Stanton"},
                  "t3": {"terminal": "t3", "type": "commodity", "place": "rmb-puri", "system": "Pyro"}}}
REFINERIES = {"methods": {}, "places": {"arc-l1": {"name": "ARC-L1"}, "hur-l2": {"name": "HUR-L2"}},
              "stations": {"arc-l1": {"name": "ARC-L1 Station", "system": "Stanton", "yields": {
                  "Alpha": [{"bonus": 3, "date": "2026-10-24"}], "Delta": [{"bonus": -2, "date": "2026-11-02"}],
                  "Beta": [{"bonus": 1, "date": "2026-10-24"}]}},
                  "hur-l2": {"name": "HUR-L2 Station", "system": "Stanton", "yields": {
                      "Alpha": [{"bonus": 7, "date": "2026-11-17"}], "Beta": [{"bonus": 2, "date": "2026-11-17"}]}}}}


class Tables:
    """A RefData over the invented tables in a folder of its own; `prices` or `crafting` False leaves
    that table out."""

    def __init__(self, prices=True, crafting=True, ores=INVENTED):
        self.dir = lib.TempDir()
        d = self.path = self.dir.__enter__()
        (d / "ores.json").write_text(json.dumps(ores), encoding="utf-8")
        (d / "refineries.json").write_text(json.dumps(REFINERIES), encoding="utf-8")
        if crafting:
            (d / "crafting.json").write_text(json.dumps(CRAFTING), encoding="utf-8")
        if prices:
            (d / "prices.json").write_text(json.dumps(PRICES), encoding="utf-8")
        self.ref = RefData(folder=d, prices=d / "prices.json")

    def close(self):
        self.dir.__exit__(None, None, None)


class PlanFreeCase(unittest.TestCase):
    def setUp(self):
        self.t = Tables()
        self.addCleanup(self.t.close)
        self.ref = self.t.ref

    def log(self, code=None, ref=None):
        lg = TP.Log(ref=ref or self.ref)
        return lg.dock(code) if code else lg

    def model(self, log, view, ores=(), place=None, plan=None, over=None):
        """`view`'s model by a hand pick of it, the picks block beside it."""
        now = log.t + 5
        user = TP.user_with(ores, place, over)
        user["view"] = board.pick(log.st, plan, view, now=now)
        out = board.build(log.st, plan, user, now, tz=PACIFIC)
        self.assertEqual(out["view"]["name"], view)
        self.assertEqual(out.get("problems") or [], [])
        return out["model"], out["picks"]

    def picked_here(self, ores=(), spot="lyria", view="mining"):
        log = self.log()
        return self.model(log, view, ores, place=TP.pick_place(log, spot))


class MiningWithoutAPlanTest(PlanFreeCase):
    def test_np_r12_picks_with_and_without_a_place_in_the_picked_order(self):
        for place in (True, False):
            with self.subTest(place=place):
                log = self.log()
                m, b = self.model(log, "mining", [("Delta", 700), ("Alpha", None)],
                                  place=TP.pick_place(log, "lyria") if place else None)
                self.assertEqual(b["showing"], "picks")
                self.assertEqual(m["ores_from"], "picks")
                self.assertEqual([o["name"] for o in m["ores"]], ["Delta", "Alpha"])
                self.assertEqual((m["ores"][0]["take"], m["ores"][0]["skip"]), ("700+", "700"))
                self.assertEqual((m["ores"][1]["take"], m["ores"][1]["skip"]), (None, None))
                self.assertEqual(m["ores"][0]["reads"][0]["scan"], "7,500")     # the ore's own signature, x3
                self.assertEqual(m["ores"][0]["mode"], "Ship")
                self.assertEqual(m["ores_line"], "Your picks · 7:59 AM")         # ores_at 15:59Z, PST
                self.assertIsNone(m["goal"])
                if place:
                    self.assertEqual(m["where"], "Lyria · place picked by hand")
                    self.assertEqual(m["ores"][0]["tier_text"], "Rare · 30% of rocks here")
                    self.assertIsNone(m["ores"][0]["found"])                    # in the place's mix
                    self.assertEqual(m["scan"]["target_word"], "picked")
                    marked = {r["name"] for g in m["scan"]["groups"] for r in g["rows"] if r["target"]}
                    self.assertEqual(marked, {"Delta", "Alpha"})
                else:
                    self.assertIsNone(m["scan"])
                    self.assertEqual(m["scan_note"], V.SCAN_NOTE_NO_PLACE)
                    self.assertEqual(m["ores"][0]["tier_text"], "Rare")
                    self.assertEqual(m["ores"][1]["found"], [{"name": "Daymar", "share": "80%"},
                                                             {"name": "Lyria", "share": "40%"}])
                    self.assertEqual(m["ores"][1]["found_more"], 0)

    def test_np_r13_a_hand_and_a_roc_ore_among_ship_ores_have_one_reading_each(self):
        m, _ = self.picked_here([("Hando", None), ("Beta", None), ("Rocky", None)])
        hand, ship, roc = m["ores"]
        self.assertEqual((hand["mode"], hand["tier_text"]), ("Hand", "Hand-mined"))
        self.assertEqual((roc["mode"], roc["tier_text"]), ("ROC", "ROC-mined"))
        for card, scan in ((hand, "3,000"), (roc, "4,000")):
            self.assertEqual(len(card["reads"]), 1)
            r = card["reads"][0]
            self.assertEqual((r["scan"], r["rocks_text"], r["chance"], r["rocks"]), (scan, "each deposit", None, None))
        self.assertEqual(len(ship["reads"]), 2)
        self.assertNotIn("Hando", m["alike"] or "")
        # mining() keeps only ship entries: a hand ore at its own spot has no share (P2's review, I17)
        self.assertIsNone(self.ref.mining(["Hando"], "lyria")["ores"][0]["share"])

    def test_np_r14_a_place_and_no_picks_the_rarest_tier_first_then_by_name(self):
        m, b = self.picked_here()
        self.assertEqual(b["showing"], "place")
        self.assertEqual(m["ores_from"], "spot")
        self.assertEqual(m["ores_line"], V.SPOT_LINE)
        # Gamma: rarest and least common; Beta before Delta though Delta is more common; every one of
        # the eight (more than four), the deposits as ores with no tier, A to Z with Epsilon.
        self.assertEqual([o["name"] for o in m["ores"]],
                         ["Gamma", "Omega", "Beta", "Delta", "Alpha", "Epsilon", "Hando", "Rocky"])
        self.assertEqual(self.ref.spot_ores("lyria"), ["Gamma", "Omega", "Beta", "Delta", "Alpha", "Epsilon"])
        self.assertEqual(self.ref.spot_ores("lyria", n=1), ["Gamma"])
        self.assertIsNone(m["scan"]["target_word"])                          # no row marked

    def test_np_r14_nothing_known(self):
        m, b = self.model(self.log(), "mining")
        self.assertEqual((m["ores"], m["ores_from"], m["ores_line"], b["showing"]), ([], None, None, None))

    def test_ores_line_from_a_plan_run_with_legs_without_and_an_objective(self):
        run = {"id": "b", "name": "Run B", "kind": "mining", "status": "in_progress", "targets": ["Alpha"]}
        legs = dict(run, legs=[{"to": "Lyria", "spot": "lyria", "view": "mining"}, {"to": "ARC-L1", "view": "refinery"},
                               {"to": "HUR-L2", "view": "selling"}])
        obj = {"objectives": [{"id": "o", "title": "Drives", "status": "in_progress",
                               "materials": [{"name": "Alpha", "need_scu": 2}]}]}
        for raw, line in (({"runs": [legs]}, "Plan: Run B, leg 1 of 3"), ({"runs": [run]}, "Plan: Run B"),
                          (obj, "Plan: Drives")):
            with self.subTest(line=line):
                m, _ = self.model(self.log(), "mining", plan=plan_of(raw))
                self.assertEqual((m["ores_from"], m["ores_line"]), ("plan", line))

    def test_target_word_plan_target(self):
        plan = plan_of({"runs": [{"id": "b", "name": "Run B", "kind": "mining", "status": "in_progress",
                                  "targets": ["Beta"], "legs": [{"to": "Lyria", "spot": "lyria", "view": "mining"}]}]})
        m, _ = self.model(self.log(), "mining", plan=plan)
        self.assertEqual(m["scan"]["target_word"], "plan target")

    def test_crafts_line_quality_and_most(self):
        m, _ = self.picked_here([("Alpha", None), ("Beta", None), ("Delta", None)])
        a, b, d = (o["crafts"] for o in m["ores"])
        self.assertEqual(a["line"], "41 blueprints: ship components 22, armor 12, ship weapons 7")
        self.assertEqual((a["quality"], a["most"]), ("moves Integrity, Cooling", "Omnisky XII Cannon, 2.08 SCU"))
        self.assertEqual(b["line"], "1 blueprint: armor 1")
        self.assertEqual((b["stats"], b["quality"], b["top"], b["most"]), (None, None, None, None))
        self.assertIsNone(d)                                                    # no row for Delta
        # whole when the prefix is missing
        with mock.patch.object(RefData, "crafts", lambda self, ore, card=False: {
                "count": "2", "kinds": "", "stats": "Integrity only", "top": "One item"}):
            c = V._card_crafts(type("C", (), {"ref": self.ref})(), "Alpha")
        self.assertEqual((c["line"], c["quality"], c["most"]), ("2 blueprints", "Integrity only", "One item"))

    def test_found_body_first_then_system_then_the_rest(self):
        m, _ = self.picked_here([("Omega", None)], spot="daymar")             # in the place's mix: not sent
        self.assertIsNone(m["ores"][0]["found"])
        m, _ = self.picked_here([("Beta", None)], spot="daymar")
        self.assertEqual(m["ores"][0]["found"], [{"name": "Lyria", "share": "10%"}, {"name": "Far Belt", "share": "40%"}])
        ctx = type("C", (), {"ref": self.ref})()
        found, more = V._card_found(ctx, "Omega", {"spot": "lyria", "system": "Stanton"}, False)
        # Lyria Two (same body) first, then Stanton by share (Near L1, Daymar), Far Belt (Pyro) left over
        self.assertEqual([f["name"] for f in found], ["Lyria Two", "Near L1", "Daymar"])
        self.assertEqual(more, 1)

    def test_no_price_table_and_no_crafting_table(self):
        t = Tables(prices=False, crafting=False)
        self.addCleanup(t.close)
        log = self.log(ref=t.ref)
        m, _ = self.model(log, "mining", [("Alpha", None)], place=TP.pick_place(log, "lyria"))
        self.assertEqual((m["ores"][0]["sell"], m["ores"][0]["crafts"]), (None, None))
        s, _ = self.model(self.log("RR_ARC_L1", ref=t.ref), "selling", [("Alpha", None)])
        self.assertEqual(s["rows"][0]["uex"], None)
        self.assertEqual((s["rows"][0]["uex_date"], s["rows"][0]["best"], s["rows"][0]["note"]), (None, None, None))
        sv, _ = self.model(self.log(ref=t.ref), "salvage")
        self.assertIsNone(sv["sell"])

    def test_sell_prefers_the_places_system_and_is_dated(self):
        m, _ = self.picked_here([("Alpha", None)])
        self.assertEqual(m["ores"][0]["sell"], {"price": "9,900", "at": "HUR-L2", "date": "Nov 20"})
        m, _ = self.model(self.log(), "mining", [("Alpha", None)])               # no place: anywhere
        self.assertEqual(m["ores"][0]["sell"], {"price": "12,000", "at": "RMB-PURI", "date": "Nov 25"})

    def test_alike_anywhere_with_no_place(self):
        m, _ = self.model(self.log(), "mining", [("Beta", None)])
        self.assertEqual(m["alike"], "Within 1% anywhere: Gamma 6,050 reads like Beta at 3 rocks; "
                                     "Alpha 6,030 reads like Beta at 3 rocks.")
        self.assertEqual(self.ref.ore_alikes("Beta"), ((3, "Gamma", 6050), (3, "Alpha", 6030)))
        self.assertEqual(self.ref.ore_alikes("Hando"), ())

    def test_found_shares_are_the_catalogs_for_every_pickable_ore(self):
        """Round 5b's done-when: on the real tables, each card's found share is the catalog's
        at[<that spot>].text for its ore."""
        ref = RefData()
        doc = catalog.build(ref)
        rows = {r["ore"]: r for r in doc["ores"]}
        names = {ref.spot_info(s)["name"]: s for s in ref.spot_keys()}
        checked = 0
        for ore, row in rows.items():
            if not row["pickable"]:
                continue
            log = TP.Log(names=TP_NAMES, ref=ref)
            m, _ = self.model(log, "mining", [(ore, None)])
            card = m["ores"][0]
            self.assertTrue(card["found"], ore)
            for f in card["found"]:
                self.assertEqual(f["share"], row["at"][names[f["name"]]]["text"], (ore, f))
                checked += 1
        self.assertGreater(checked, 60)
        # Terminus lists Titanium twice: the larger share everywhere (NP-R52)
        self.assertEqual(rows["Titanium"]["at"]["terminus"]["text"], "28%")


class OtherViewsWithoutAPlanTest(PlanFreeCase):
    def test_dated_line_three_wordings_and_its_pieces(self):
        line, parts = V._dated_line("Refinery: ", [("Laranite +3%", "Oct 24"), ("Titanium -2%", "Nov 2")])
        self.assertEqual(line, "Refinery: Laranite +3% (Oct 24), Titanium -2% (Nov 2)")
        self.assertEqual(parts, ["Refinery: Laranite +3% (Oct 24)", ", Titanium -2% (Nov 2)"])
        self.assertEqual("".join(parts), line)
        line, parts = V._dated_line("Refinery: ", [("Laranite +3%", "Oct 24"), ("Titanium -2%", "Oct 24")])
        self.assertEqual((line, parts), ("Refinery: Laranite +3%, Titanium -2% (Oct 24)", None))
        three = [("A +1%", "Oct 24"), ("B +2%", "Oct 24"), ("C +3%", "Oct 24")]
        line, parts = V._dated_line("Refinery: ", three)
        self.assertEqual(line, "Refinery: A +1% (Oct 24), B +2% (Oct 24), C +3% (Oct 24)")
        self.assertEqual("".join(parts), line)
        line, parts = V._dated_line("R: ", three, n=35)                       # whole pieces left out
        self.assertEqual(line, "R: A +1% (Oct 24), B +2% (Oct 24)")
        self.assertEqual("".join(parts), line)

    def test_travel_arrive_from_the_destination_and_now_here(self):
        log = self.log("RR_ARC_L1")
        log.quantum("RR_HUR_L2")
        t, _ = self.model(log, "travel", [("Alpha", None), ("Beta", None)])
        self.assertEqual(t["arrive_from"], "place")
        self.assertIn("Refinery: Alpha +7%, Beta +2% (Nov 17)", t["arrive"])
        self.assertIn("Buys Alpha Bar at 9,900 (Nov 20)", t["arrive"])
        self.assertEqual(len(t["arrive_parts"]), len(t["arrive"]))
        for line, parts in zip(t["arrive"], t["arrive_parts"]):
            self.assertEqual("".join(parts) if parts else line, line)
        log = self.log("RR_ARC_L1")
        n, _ = self.model(log, "now", [("Alpha", None), ("Delta", None)], place=TP.pick_place(log, "lyria"))
        self.assertEqual(n["here"]["lines"], ["Alpha: 40% of rocks here", "Delta: 30% of rocks here",
                                              "Refinery: Alpha +3% (Oct 24), Delta -2% (Nov 2)",
                                              "Buys Alpha Bar at 9,400 (Nov 26)"])
        self.assertEqual(n["here"]["parts"], [None, None, ["Refinery: Alpha +3% (Oct 24)", ", Delta -2% (Nov 2)"], None])
        n, _ = self.model(self.log("RR_ARC_L1"), "now", [("Alpha", None)])     # no place known: no digest
        self.assertIsNone(n["here"])
        m, _ = self.picked_here([("Alpha", None)], view="now")
        self.assertEqual(m["here"], {"place": "Lyria", "from": "pick", "lines": ["Alpha: 40% of rocks here"],
                                     "parts": [None]})

    def test_now_picked_and_idle_line_and_their_absence(self):
        log = self.log()
        n, _ = self.model(log, "now", [("Alpha", 600), ("Beta", None)], place=TP.pick_place(log, "lyria"))
        self.assertEqual(n["picked"], {"asof": "7:59 AM", "ores": "Alpha 600+, Beta", "place": "Place: Lyria (picked 8:00 AM)"})
        i, _ = self.model(log, "idle", [("Alpha", 600), ("Beta", None)], place=TP.pick_place(log, "lyria"))
        self.assertIn({"label": "Picked", "text": "Alpha 600+, Beta · place: Lyria (picked 8:00 AM)", "ok": False}, i["lists"])
        n, _ = self.model(self.log(), "now")
        self.assertIsNone(n["picked"])
        i, _ = self.model(self.log(), "idle")
        self.assertNotIn("Picked", [x["label"] for x in i["lists"]])

    def test_np_r16_refinery_and_selling_rows_date_every_figure(self):
        r, _ = self.model(self.log("RR_ARC_L1"), "refinery", [("Alpha", None), ("Gamma", None)])
        self.assertEqual(r["refine_from"], "picks")
        self.assertEqual(r["refine"][0], {"ore": "Alpha", "bonus": "+3%", "date": "Oct 24", "positive": True,
                                          "better": {"at": "HUR-L2", "bonus": "+7%", "date": "Nov 17"}})
        self.assertEqual(r["refine"][1], {"ore": "Gamma", "bonus": None, "date": None, "positive": False, "better": None})
        r, _ = self.model(self.log("RR_ARC_L1"), "refinery", [("Beta", None)])
        self.assertIsNone(r["refine"][0]["better"], "HUR-L2's +2% is one point better than +1%: not enough")
        r, _ = self.model(self.log("RR_ARC_L1"), "refinery")
        self.assertEqual((r["refine_from"], [x["ore"] for x in r["refine"]]), ("place", ["Alpha", "Beta", "Delta"]))
        s, _ = self.model(self.log("RR_ARC_L1"), "selling", [("Alpha", None)])   # no place known: best anywhere
        self.assertEqual(s["rows"][0]["best"], {"price": "12,000", "at": "RMB-PURI", "date": "Nov 25"})
        log = self.log("RR_ARC_L1")
        s, _ = self.model(log, "selling", [("Alpha", None)], place=TP.pick_place(log, "lyria"))   # in Stanton
        self.assertEqual(s["rows_from"], "picks")
        self.assertEqual(s["rows"][0], {"what": "Alpha Bar", "scu": None, "quality": None, "price": None, "uex": "9,400",
                                        "uex_date": "Nov 26", "value": None,
                                        "best": {"price": "9,900", "at": "HUR-L2", "date": "Nov 20"},
                                        "note": "flat price at any quality"})
        s, _ = self.model(self.log("RR_ARC_L1"), "selling")
        self.assertEqual((s["rows_from"], [x["what"] for x in s["rows"]]),
                         ("place", ["Alpha Bar", "Recycled Material Composite", "Gold"]))

    def test_salvage_sell_from_the_tables(self):
        sv, _ = self.model(self.log("RR_ARC_L1"), "salvage")
        self.assertEqual(sv["sell"], {"title": "Sell", "asof": "best anywhere", "rows": [], "foot": None,
                                      "lines": ["Recycled Material Composite 7,700 (Nov 26) at ARC-L1"]})
        sv, _ = self.picked_here(view="salvage")
        self.assertEqual(sv["sell"]["asof"], "best in Stanton")

    def test_cargo_best_with_and_without_a_gain(self):
        log = self.log("RR_ARC_L1")
        st = log.st
        st.trade.append({"kind": "commodity_buy", "result": None, "commodity": "Alpha Bar", "scu": 2, "per_scu": 4000,
                         "price": 8000, "at": None, "t": log.t, "shop": None})
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        best = V._trade_best(ctx, st.trade[-1])
        self.assertEqual(best[0], {"at": "RMB-PURI", "price": "12,000", "date": "Nov 25", "gain": "+16,000"})
        self.assertEqual([b["at"] for b in best], ["RMB-PURI", "HUR-L2", "ARC-L1"])
        best = V._trade_best(ctx, dict(st.trade[-1], per_scu=None))
        self.assertIsNone(best[0]["gain"])


class SalvageByTheEffectivePlaceTest(unittest.TestCase):
    """NP-R43, on the real tables (arc-l1-field and cru-l5-field are spots of salvage.json [seen])."""

    def test_a_place_pick_with_the_log_silent_neither_a_leg_and_the_log_naming(self):
        spot = "arc-l1-field"
        self.assertTrue(TP.REF.salvage_scan(spot)["here"])
        log = TP.Log()
        user = TP.user_with((), TP.pick_place(log, spot))
        user["view"] = board.pick(log.st, None, "salvage", now=log.t + 5)
        m = board.build(log.st, None, user, log.t + 5)["model"]
        self.assertEqual(m["scan"]["title"], "Scan readings at %s" % TP.REF.salvage_scan(spot)["name"])
        self.assertEqual(m["where"], "%s · place picked by hand" % TP.REF.spot_info(spot)["name"])
        user = {"view": board.pick(log.st, None, "salvage", now=log.t + 5)}
        m = board.build(log.st, None, user, log.t + 5)["model"]
        self.assertEqual(m["scan"]["title"], "Scan readings · any field")
        # a plan leg, and the log naming the place: the spot and head of before
        st = ReferenceViewsTest().state_at("LOC_RR_S2_L5")
        plan = ReferenceViewsTest().example()
        m = board.build(st, plan, {"view": board.pick(st, plan, "salvage", now=1.8e9 + 61)}, 1.8e9 + 61)["model"]
        old = V._salvage_scan(V.Ctx(st, plan, rules.choose(st, plan, None, True)[1], 1.8e9 + 61), "cru-l5-field")
        self.assertEqual(m["scan"], old)
        m = board.build(st, None, {"view": board.pick(st, None, "salvage", now=1.8e9 + 61)}, 1.8e9 + 61)["model"]
        self.assertEqual(m["scan"], old)
        self.assertEqual(m["where"], V._here_name(V.Ctx(st, None, rules.choose(st, None, None, True)[1], 1.8e9 + 61)))


class DamagedOreTableTest(unittest.TestCase):
    """NP-R44, and P2's review's two leftovers in RefData.mining."""

    def test_a_part_that_is_not_an_object_reads_as_empty(self):
        for part in ("spots", "ores"):
            for bad in (5, "lyria", ["lyria"], True, None):
                with self.subTest(part=part, bad=bad), lib.TempDir() as d:
                    raw = dict(INVENTED)
                    raw[part] = bad
                    (d / "ores.json").write_text(json.dumps(raw), encoding="utf-8")
                    ref = RefData(folder=d)
                    self.assertIsNone(ref.mining_spot("lyria") if part == "spots" else None)
                    self.assertEqual(ref.spot_ores("lyria") if part == "spots" else [], [])
                    m = ref.mining(["Alpha"], "lyria")
                    self.assertEqual(m["spot_known"], part != "spots")
                    for f in (ref.ore_spots, ref.ore_reading, ref.ore_alikes, ref.ore_pick):
                        f("Alpha")
                    for f in (ref.spot_mix, ref.spot_info, ref.spot_by_places, ref.spot_scan):
                        f("lyria")
                    log = TP.Log(ref=ref).dock("RR_ARC_L1")
                    out = board.build(log.st, None, TP.user_with([("Alpha", None)], TP.pick_place(log, "lyria")), log.t + 5)
                    self.assertNotIn("picks", " ".join(out["problems"]))

    def test_rocks_that_are_a_list_and_a_scan_past_the_bound(self):
        raw = json.loads(json.dumps(INVENTED))
        raw["ores"]["Alpha"]["rocks"] = ["R_1000"]
        raw["ores"]["Beta"]["rocks"]["R_2000"]["clusters"][0]["sizes"][0]["scan"] = 10 ** 400
        raw["ores"]["Beta"]["rocks"]["R_2000"]["clusters"][0]["sizes"][1]["chance"] = float("inf")
        with lib.TempDir() as d:
            (d / "ores.json").write_text(json.dumps(raw).replace("Infinity", "1e999"), encoding="utf-8")
            ref = RefData(folder=d)
            m = {o["ore"]: o for o in ref.mining(["Alpha", "Beta"], "lyria")["ores"]}
            self.assertEqual(m["Alpha"]["reads"], [])
            self.assertEqual(m["Beta"]["reads"], [])                           # both sizes passed over
            log = TP.Log(ref=ref)
            user = TP.user_with([("Alpha", None), ("Beta", None)], TP.pick_place(log, "lyria"))
            user["view"] = board.pick(log.st, None, "mining", now=log.t + 5)
            out = board.build(log.st, None, user, log.t + 5)
            self.assertEqual(out["problems"], [])
            self.assertEqual([o["reads"] for o in out["model"]["ores"]], [[], []])


# ---------------------------------------------------------------- stage P3's fix round (plan T277 round 5c)
# Invented tables beside the ones above: three more spots ("arc-l1-field", a spot by the log's place
# name; "bloom" and "hurston", planets the log reaches through a place's body), a long-named spot, a
# salvage table (lists at lyria, bloom and arc-l1-field only), a Pyro refinery, and prices with a sell
# row older than its buy row, a tie on price at two dates, four places for one good and ten goods paid
# at one place.

LONG_NAME = "The Long Spot " + "W" * 186                      # 200 characters: past MAX_LINE
FIX_ORES = json.loads(json.dumps(INVENTED))
FIX_ORES["spots"].update({
    "arc-l1-field": {"name": "ARC-L1 Field", "system": "Stanton", "body": None, "kind": "field", "mixes": ["m"],
                     "rocks": {"ship": [_row("Omega", 0.5, "R_4000"), _row("Alpha", 0.5, "R_1000")]}},
    "bloom": {"name": "Bloom", "system": "Pyro", "body": "Bloom", "kind": "planet", "mixes": ["m"],
              "rocks": {"ship": [_row("Alpha", 1.0, "R_1000")]}},
    "hurston": {"name": "Hurston", "system": "Stanton", "body": "Hurston", "kind": "planet", "mixes": ["m"],
                "rocks": {"ship": [_row("Alpha", 1.0, "R_1000")]}},
    "long-spot": {"name": LONG_NAME, "system": "Stanton", "body": None, "kind": "field", "mixes": ["m"],
                  "rocks": {"ship": [_row("Alpha", 1.0, "R_1000")]}}})


def _salv(sig):
    return {"kind": "hull piece", "name": "Hull %d" % sig, "signature": sig, "min": 1, "max": 2,
            "scan_min": sig, "scan_max": 2 * sig}


FIX_SALVAGE = {"spots": {"lyria": {"name": "Lyria", "readings": [_salv(2100)]},
                         "bloom": {"name": "Bloom", "readings": [_salv(2200)]},
                         "arc-l1-field": {"name": "ARC-L1 Field", "readings": [_salv(2300)]}},
               "any": {"readings": [_salv(2400)]}, "others": {}}
FIX_REFINERIES = json.loads(json.dumps(REFINERIES))
FIX_REFINERIES["places"]["rmb-puri"] = {"name": "RMB-PURI"}
FIX_REFINERIES["stations"]["rmb-puri"] = {"name": "RMB-PURI Station", "system": "Pyro", "yields": {
    "Alpha": [{"bonus": 12, "date": "2026-11-10"}], "Beta": [{"bonus": 1, "date": "2026-11-10"}]}}


def _price(t, place, sell, date, buy=None):
    return {"terminal": t, "place": place, "buy": buy, "sell": sell, "date": date}


FIX_PRICES = {"terminals": dict(PRICES["terminals"], t4={"terminal": "t4", "type": "commodity", "place": "a-city",
                                                         "system": "Stanton"}),
              "commodities": {
    # at arc-l1 the sell row (Oct 24) is older than the buy row (Nov 26): NP-R56
    "Alpha Bar": {"rows": [_price("t1", "arc-l1", 9400, "2026-10-24"), _price("t1", "arc-l1", None, "2026-11-26", 8000),
                           _price("t2", "hur-l2", 9900, "2026-11-20"), _price("t3", "rmb-puri", 12000, "2026-11-25"),
                           _price("t4", "a-city", 5000, "2026-11-22")]},
    # one price at two places, two dates: the newer (hur-l2) though arc-l1 comes first A to Z: NP-R55
    "Omega Bar": {"rows": [_price("t1", "arc-l1", 7000, "2026-11-20"), _price("t2", "hur-l2", 7000, "2026-11-26")]},
    "Recycled Material Composite": {"rows": [_price("t1", "arc-l1", 7700, "2026-11-26")]},
    "Undated Bar": {"rows": [_price("t4", "a-city", 9999, None), _price("t1", "arc-l1", 50, "2026-11-26")]},
    "Luminalia Gift": {"rows": [_price("t1", "arc-l1", 9000, "2026-11-26")]}}}
for _i in range(8):                                             # ten goods paid at arc-l1 in all
    FIX_PRICES["commodities"]["Good %d" % _i] = {"rows": [_price("t1", "arc-l1", 100 + _i, "2026-11-26")]}
FIX_ORES["ores"]["Omega"]["refined"] = "Omega Bar"
FIX_ORES["ores"]["Delta"]["refined"] = "Undated Bar"


class FixTables:
    """A RefData over FIX_* (any of them replaceable), in a folder of its own."""

    def __init__(self, ores=FIX_ORES, prices=FIX_PRICES, salvage=FIX_SALVAGE, refineries=FIX_REFINERIES):
        self.dir = lib.TempDir()
        d = self.dir.__enter__()
        for name, doc in (("ores", ores), ("prices", prices), ("salvage", salvage), ("refineries", refineries),
                          ("crafting", CRAFTING)):
            if doc is not None:
                (d / (name + ".json")).write_text(json.dumps(doc), encoding="utf-8")
        self.ref = RefData(folder=d, prices=d / "prices.json")

    def close(self):
        self.dir.__exit__(None, None, None)


class FixRoundCase(PlanFreeCase):
    tables = {}

    def setUp(self):
        self.t = FixTables(**self.tables)
        self.addCleanup(self.t.close)
        self.ref = self.t.ref


MINING_RUN = {"id": "b", "name": "Run B", "kind": "mining", "status": "in_progress", "targets": ["Alpha"]}


class SpotAndHeadTest(FixRoundCase):
    """PLAN T277 §4.3 "A view's spot and its head" (round 5c), NP-R43 as reworded."""

    def test_salvage_a_pick_of_a_spot_the_salvage_table_lacks_with_the_log_silent(self):
        m, _ = self.picked_here(spot="daymar", view="salvage")
        self.assertEqual(m["scan"]["title"], "Scan readings · any field")
        self.assertEqual(m["where"], "Daymar · place picked by hand")

    def test_salvage_a_pick_standing_while_the_log_names_another_listed_spot(self):
        log = self.log("RR_ARC_L1")                         # the log's place is the spot arc-l1-field (listed)
        m, _ = self.model(log, "salvage", place=TP.pick_place(log, "lyria"))
        self.assertEqual(m["scan"]["title"], "Scan readings at Lyria")
        self.assertEqual(m["where"], "Lyria · place picked by hand")
        m, _ = self.model(self.log("RR_ARC_L1"), "salvage")  # no pick: the log's spot, the head of before
        self.assertEqual(m["scan"]["title"], "Scan readings at ARC-L1 Field")
        self.assertEqual(m["where"], "ARC-L1 Station")

    def test_salvage_a_place_through_its_body_with_and_without_a_list(self):
        m, _ = self.model(self.log("Outpost_Bloom_A"), "salvage")
        self.assertEqual((m["where"], m["scan"]["title"]), ("Near Bloom", "Scan readings at Bloom"))
        m, _ = self.model(self.log("RR_HUR_L2"), "salvage")  # Hurston is a spot with no list of its own
        self.assertEqual((m["where"], m["scan"]["title"]), ("HUR-L2 Station", "Scan readings · any field"))

    def test_salvage_a_leg_with_its_own_spot_keeps_it_over_a_pick(self):
        plan = plan_of({"runs": [dict(MINING_RUN, kind="salvage", salvage={},
                                      legs=[{"to": "The Field", "spot": "arc-l1-field", "view": "salvage"}])]})
        log = self.log()
        m, _ = self.model(log, "salvage", place=TP.pick_place(log, "lyria"), plan=plan)
        self.assertEqual((m["where"], m["scan"]["title"]), ("The Field", "Scan readings at ARC-L1 Field"))

    def test_mining_a_leg_naming_a_spot_the_ore_table_lacks_with_a_pick_standing(self):
        plan = plan_of({"runs": [dict(MINING_RUN, legs=[{"to": "Nowhere", "spot": "no-such-spot", "view": "mining"}])]})
        log = self.log()
        m, _ = self.model(log, "mining", [("Alpha", None)], place=TP.pick_place(log, "lyria"), plan=plan)
        self.assertEqual(m["spot"], "no-such-spot")
        self.assertNotIn("picked by hand", m["where"])
        self.assertEqual(m["where"], "Nowhere · plan: Run B")

    def test_mining_near_a_body(self):
        """Review T340 M11: "Near X" for a place known through its body."""
        m, _ = self.model(self.log("Outpost_Bloom_A"), "mining")
        self.assertEqual((m["spot"], m["where"]), ("bloom", "Near Bloom"))


class PriceReaderTest(FixRoundCase):
    """NP-R55, NP-R56 in the views."""

    def test_views_names_nothing_private_of_refdata(self):
        src = (lib.DASHBOARD / "scdash" / "views.py").read_text(encoding="utf-8")
        self.assertNotIn("ref._", src)
        self.assertNotIn("_price_table", src)

    def test_one_price_two_dates_cargo_and_the_card_agree_on_the_newer(self):
        log = self.log()
        st = log.st
        st.trade.append({"kind": "commodity_buy", "result": None, "commodity": "Omega Bar", "scu": 1, "per_scu": 1,
                         "price": 1, "at": None, "t": log.t, "shop": None})
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        best = V._trade_best(ctx, st.trade[-1])
        m, _ = self.model(log, "mining", [("Omega", None)])
        card = m["ores"][0]["sell"]
        self.assertEqual((best[0]["at"], best[0]["date"]), ("HUR-L2", "Nov 26"))
        self.assertEqual((card["at"], card["date"], card["price"]), (best[0]["at"], best[0]["date"], best[0]["price"]))

    def test_an_undated_top_row_cargo_and_the_card_agree(self):
        """The lead's ruling (round 5c, Dec 5): the card's `sell` is the first dated entry, as Cargo's."""
        log = self.log()
        st = log.st
        st.trade.append({"kind": "commodity_buy", "result": None, "commodity": "Undated Bar", "scu": 1, "per_scu": 1,
                         "price": 1, "at": None, "t": log.t, "shop": None})
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        best = V._trade_best(ctx, st.trade[-1])
        for place in (None, "lyria"):                         # no system, and Stanton (a-city's row is undated)
            with self.subTest(place=place):
                m, _ = self.model(log, "mining", [("Delta", None)], place=TP.pick_place(log, place) if place else None)
                card = m["ores"][0]["sell"]
                self.assertEqual(card, {"price": best[0]["price"], "at": best[0]["at"], "date": best[0]["date"]})
                self.assertEqual(card, {"price": "50", "at": "ARC-L1", "date": "Nov 26"})

    def test_cargo_best_is_three_places(self):
        """Review T340 M28: MAX_BEST."""
        log = self.log()
        st = log.st
        st.trade.append({"kind": "commodity_buy", "result": None, "commodity": "Alpha Bar", "scu": 1, "per_scu": 1,
                         "price": 1, "at": None, "t": log.t, "shop": None})
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        self.assertEqual([b["at"] for b in V._trade_best(ctx, st.trade[-1])], ["RMB-PURI", "HUR-L2", "ARC-L1"])
        # an undated price is never shown, though it is the highest (NP-R16)
        self.assertEqual([b["at"] for b in V._trade_best(ctx, dict(st.trade[-1], commodity="Undated Bar"))], ["ARC-L1"])

    def test_np_r56_a_sell_row_older_than_the_buy_row(self):
        p = self.ref.price("Alpha Bar", "arc-l1")
        self.assertEqual((p["sell_date"], p["buy_date"], p["date"]), ("2026-10-24", "2026-11-26", "2026-11-26"))
        log = self.log("RR_ARC_L1")
        s, _ = self.model(log, "selling", [("Alpha", None)])
        self.assertEqual((s["rows"][0]["uex"], s["rows"][0]["uex_date"]), ("9,400", "Oct 24"))
        log = self.log()
        log.quantum("RR_ARC_L1")
        t, _ = self.model(log, "travel", [("Alpha", None)])
        self.assertIn("Buys Alpha Bar at 9,400 (Oct 24)", t["arrive"])

    def test_the_plans_own_selling_rows_carry_the_sell_rows_date(self):
        """Review T340 M23: `uex_date` on the plan's own rows."""
        plan = plan_of({"sell": [{"what": "Alpha Bar", "where": "ARC-L1", "scu": 2, "price": 9000}]})
        s, _ = self.model(self.log("RR_ARC_L1"), "selling", plan=plan)
        self.assertEqual(s["rows_from"], "plan")
        self.assertEqual((s["rows"][0]["uex"], s["rows"][0]["uex_date"]), ("9,400", "Oct 24"))

    def test_place_rows_eight_and_the_note_only_on_a_good_with_a_quality(self):
        """Review T340 M22 (MAX_PLACE_ROWS) and S4 (the note)."""
        s, _ = self.model(self.log("RR_ARC_L1"), "selling")
        self.assertEqual(s["rows_from"], "place")
        self.assertEqual([r["what"] for r in s["rows"]],
                         ["Alpha Bar", "Luminalia Gift", "Recycled Material Composite", "Omega Bar",
                          "Good 7", "Good 6", "Good 5", "Good 4"])
        self.assertEqual([r["note"] for r in s["rows"][:4]], [V.FLAT_NOTE, None, None, V.FLAT_NOTE])


# FIX_PRICES with three changes for review T340 U1 and N19: Recycled Material Composite gains an
# undated top row (a-city, Stanton) above its dated one (arc-l1, Stanton); Undated Bar gains an
# undated row at a Pyro place, so Pyro has a price for it but no dated one; and "Split Bar" at arc-l1
# has a sell row with no date beside a dated buy row (Epsilon refines to it).
U1_PRICES = json.loads(json.dumps(FIX_PRICES))
U1_PRICES["commodities"]["Recycled Material Composite"]["rows"].insert(0, _price("t4", "a-city", 9999, None))
U1_PRICES["commodities"]["Undated Bar"]["rows"].append(_price("t3", "rmb-puri", 8000, None))
U1_PRICES["commodities"]["Split Bar"] = {"rows": [_price("t1", "arc-l1", 4000, None),
                                                  _price("t1", "arc-l1", None, "2026-11-26", 3000)]}
U1_ORES = json.loads(json.dumps(FIX_ORES))
U1_ORES["ores"]["Epsilon"]["refined"] = "Split Bar"


class FirstDatedPriceTest(FixRoundCase):
    """Review T340 U1: Selling's `best` and Salvage's `sell` take the first dated entry of
    `RefData.best_prices`, as a Mining card's `sell` and Cargo's `best` do, so an undated top row
    does not leave them null. N19: a sell row with no date gives no `uex`, though the buy row beside
    it is dated (`RefData.price`'s `date` is then the buy row's)."""
    tables = {"prices": U1_PRICES, "ores": U1_ORES}

    def test_selling_best_is_the_first_dated_entry_as_the_card(self):
        log = self.log()
        # anywhere and Stanton: a-city's undated row is the top one in both; Pyro: its only row is undated
        for place in (None, "lyria", "bloom"):
            with self.subTest(place=place):
                pick = TP.pick_place(log, place) if place else None
                m, _ = self.model(log, "mining", [("Delta", None)], place=pick)
                s, _ = self.model(log, "selling", [("Delta", None)], place=pick)
                self.assertEqual(s["rows_from"], "picks")
                self.assertEqual(s["rows"][0]["what"], "Undated Bar")
                self.assertEqual(s["rows"][0]["best"], {"price": "50", "at": "ARC-L1", "date": "Nov 26"})
                self.assertEqual(s["rows"][0]["best"], m["ores"][0]["sell"])

    def test_salvage_sell_is_the_first_dated_entry(self):
        line = "Recycled Material Composite 7,700 (Nov 26) at ARC-L1"
        sv, _ = self.model(self.log(), "salvage")
        self.assertEqual(sv["sell"], {"title": "Sell", "asof": "best anywhere", "rows": [], "foot": None,
                                      "lines": [line]})
        sv, _ = self.picked_here(view="salvage")                 # lyria, Stanton
        self.assertEqual((sv["sell"]["asof"], sv["sell"]["lines"]), ("best in Stanton", [line]))

    def test_n19_an_undated_sell_row_beside_a_dated_buy_row_gives_no_uex(self):
        p = self.ref.price("Split Bar", "arc-l1")
        self.assertEqual((p["sell"], p["sell_date"], p["date"]), (4000, None, "2026-11-26"))
        s, _ = self.model(self.log("RR_ARC_L1"), "selling", [("Epsilon", None)])
        row = s["rows"][0]
        self.assertEqual(row["what"], "Split Bar")
        self.assertEqual((row["uex"], row["uex_date"], row["note"], row["best"]), (None, None, None, None))


def _t353_prices(date):
    """FIX_PRICES with two changes for review T342's findings (T353): Alpha Bar and Recycled Material
    Composite each gain a top row at a-city (Stanton) dated `date`, a text that is not a day, so no
    view may show it (F2); and Recycled Material Composite gains a dated row at rmb-puri (Pyro), below
    its best anywhere (ARC-L1's 7,700), so Pyro's best differs from the best anywhere (F1)."""
    doc = json.loads(json.dumps(FIX_PRICES))
    doc["commodities"]["Alpha Bar"]["rows"].append(_price("t4", "a-city", 99999, date))
    doc["commodities"]["Recycled Material Composite"]["rows"] += [_price("t4", "a-city", 9999, date),
                                                                  _price("t3", "rmb-puri", 6000, "2026-11-24")]
    return doc


NOT_A_DAY = ("soon", "2026-13-01", "Nov 26", "2026-11")   # date texts that `_day` reads as no day


class SalvageSystemTest(FixRoundCase):
    """Review T342 F1 (T353): Salvage's `sell` takes each good's first dated price in the effective
    place's system when it has one there ("best in Pyro"), not the best anywhere."""
    tables = {"prices": _t353_prices("2026-11-01")}     # a-city's rows dated: they are Stanton's best

    def test_salvage_sell_prefers_the_places_system(self):
        sv, _ = self.picked_here(spot="bloom", view="salvage")              # Pyro: lower than anywhere's
        self.assertEqual((sv["sell"]["asof"], sv["sell"]["lines"]),
                         ("best in Pyro", ["Recycled Material Composite 6,000 (Nov 24) at RMB-PURI"]))
        best = ["Recycled Material Composite 9,999 (Nov 1) at City"]        # a-city, Stanton: the best anywhere
        sv, _ = self.picked_here(spot="lyria", view="salvage")
        self.assertEqual((sv["sell"]["asof"], sv["sell"]["lines"]), ("best in Stanton", best))
        sv, _ = self.model(self.log(), "salvage")                          # no place
        self.assertEqual((sv["sell"]["asof"], sv["sell"]["lines"]), ("best anywhere", best))


class NotADayTest(FixRoundCase):
    """Review T342 F2 (T353): `_first_dated` counts a price only when its date is a day (`_day`), so a
    top row whose date text is not one ("soon", "2026-13-01") gives way to the dated row below it on a
    Mining card's `sell`, Selling's `best` and Salvage's `sell`, as an undated top row does."""

    def test_a_top_row_whose_date_is_not_a_day_is_never_shown(self):
        for date in NOT_A_DAY:
            with self.subTest(date=date):
                t = FixTables(prices=_t353_prices(date))
                self.addCleanup(t.close)
                self.ref = t.ref
                self.assertEqual(self.ref.best_price("Alpha Bar")["date"], date, "the top row")
                log = self.log()
                for place, card in ((None, {"price": "12,000", "at": "RMB-PURI", "date": "Nov 25"}),
                                    ("lyria", {"price": "9,900", "at": "HUR-L2", "date": "Nov 20"})):
                    pick = TP.pick_place(log, place) if place else None
                    m, _ = self.model(log, "mining", [("Alpha", None)], place=pick)
                    s, _ = self.model(log, "selling", [("Alpha", None)], place=pick)
                    self.assertEqual(m["ores"][0]["sell"], card, place)
                    self.assertEqual(s["rows"][0]["best"], card, place)
                sv, _ = self.model(log, "salvage", place=TP.pick_place(log, "lyria"))
                self.assertEqual((sv["sell"]["asof"], sv["sell"]["lines"]),
                                 ("best in Stanton", ["Recycled Material Composite 7,700 (Nov 26) at ARC-L1"]))


class CatalogSellAsTheCardTest(FixRoundCase):
    """Review T342 F3 (T353): the place chooser's ore row `sell` (`catalog.build`) is the Mining
    card's `sell` with no place known, for every ore, on tables with an undated top row (Delta's
    Undated Bar: the case the review saw, the catalog null and the card 50 at ARC-L1) and with a top
    row whose date is not a day."""
    tables = {"prices": U1_PRICES, "ores": U1_ORES}

    def check(self, ref):
        log = self.log(ref=ref)
        st = log.st
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        doc = catalog.build(ref, TP_NAMES)
        shown = 0
        for row in doc["ores"]:
            card = V._card_sell(ctx, row["ore"], None)
            got = {k: row["sell"][k] for k in ("price", "at", "date")} if row["sell"] else None
            self.assertEqual(got, card, row["ore"])
            shown += card is not None
        self.assertGreater(shown, 2)
        return {r["ore"]: r["sell"] for r in doc["ores"]}

    def test_an_undated_top_row(self):
        sells = self.check(self.ref)
        self.assertEqual(sells["Delta"], {"price": "50", "at": "ARC-L1", "date": "Nov 26", "value": 50})
        m, _ = self.model(self.log(), "mining", [("Delta", None)])
        self.assertEqual(m["ores"][0]["sell"], {"price": "50", "at": "ARC-L1", "date": "Nov 26"})

    def test_a_top_row_whose_date_is_not_a_day(self):
        for date in NOT_A_DAY:
            with self.subTest(date=date):
                t = FixTables(prices=_t353_prices(date))
                self.addCleanup(t.close)
                sells = self.check(t.ref)
                self.assertEqual(sells["Alpha"], {"price": "12,000", "at": "RMB-PURI", "date": "Nov 25", "value": 12000})


def _t379_prices(key):
    """FIX_PRICES with a new top row of Alpha Bar (99,999) and of Recycled Material Composite (9,999)
    at the place key `key`, dated Nov 27 (review T353 N1, T379). No terminal names `key`, so it is in
    no system: the best anywhere, which a card with no place, Selling's `best` with no place,
    Salvage's `sell` ("best anywhere"), Cargo's `best` and the catalog's ore row all show."""
    doc = json.loads(json.dumps(FIX_PRICES))
    doc["commodities"]["Alpha Bar"]["rows"].append(_price("t5", key, 99999, "2026-11-27"))
    doc["commodities"]["Recycled Material Composite"]["rows"].append(_price("t5", key, 9999, "2026-11-27"))
    return doc


class PlaceKeyCleanedTest(FixRoundCase):
    """Review T353 N1 (T379): every place a view words from the price table is named by
    `catalog.place_text`, the catalog's own rule: cleaned of control and bidi characters before it is
    cut, and no place at all (`at` None, no " at" in a line) when the key cleans to nothing. So no
    worded price line carries such a character or a bare "at", and a card and the catalog name the
    place alike. The views' functions are called directly here: `board.build`'s scrub takes the
    characters out of the payload but cannot put back the place a raw cut lost, nor drop an "at"."""
    UNSAFE = ("\x07", "\x85", "\u202e", "\u2066", "\u200f")

    def made(self, key):
        """(the card's `sell`, Selling's `best`, Salvage's `sell`, Cargo's `best`, the catalog's ore-row
        `sell`, the log) for Alpha (Alpha Bar) and Recycled Material Composite, on `_t379_prices(key)`."""
        t = FixTables(prices=_t379_prices(key))
        self.addCleanup(t.close)
        self.ref = t.ref
        log = self.log()
        st = log.st
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        rows = {r["ore"]: r for r in catalog.build(t.ref, TP_NAMES)["ores"]}
        return (V._card_sell(ctx, "Alpha", None), V._sell_row(ctx, "Alpha Bar", None, None)["best"],
                V._salvage_sell(ctx), V._trade_best(ctx, {"commodity": "Alpha Bar", "scu": None, "per_scu": None}),
                rows["Alpha"]["sell"], log)

    def check(self, key, at):
        card, best, salvage, cargo, row, log = self.made(key)
        want = {"price": "99,999", "at": at, "date": "Nov 27"}
        self.assertEqual(card, want)
        self.assertEqual(best, want)
        self.assertEqual(row, dict(want, value=99999), "the catalog names the place as the card does")
        self.assertEqual(cargo[0]["at"], at)
        self.assertEqual((salvage["asof"], salvage["lines"]),
                         ("best anywhere", ["Recycled Material Composite 9,999 (Nov 27)" + (" at %s" % at if at else "")]))
        text = json.dumps([card, best, salvage, cargo, row], ensure_ascii=False)
        for ch in self.UNSAFE:
            self.assertNotIn(ch, text, "U+%04X" % ord(ch))
        # through the board as the page gets it: the same place on the card, Selling's row and Salvage
        m, _ = self.model(log, "mining", [("Alpha", None)])
        s, _ = self.model(log, "selling", [("Alpha", None)])
        sv, _ = self.model(log, "salvage")
        self.assertEqual((m["ores"][0]["sell"], s["rows"][0]["best"], sv["sell"]["lines"]),
                         (want, want, salvage["lines"]))

    def test_control_and_bidi_characters_never_reach_a_price_line(self):
        for key, at in (("Bad\x07 \u202ePort\x85\u2066", "Bad Port"),
                        ("\u200f" * 20 + "L" * 70, "L" * 59 + "…")):     # cleaned first, then cut to 60
            with self.subTest(key=key[:24]):
                self.check(key, at)

    def test_a_key_that_cleans_to_nothing_names_no_place_in_the_card_or_the_catalog(self):
        # The last two: zero-width characters and a line separator (review T379 N3, T387).
        for key in ("", "   ", "\u202e\x07", "\u2066\u2069\x85", "\t\r\n",
                    "\N{ZERO WIDTH SPACE}\N{ZERO WIDTH NO-BREAK SPACE}",
                    "\N{WORD JOINER}\N{LINE SEPARATOR}\N{ZERO WIDTH JOINER}"):
            with self.subTest(key=key):
                self.check(key, None)

    def test_a_refinery_key_that_cleans_to_nothing_is_named_by_its_station(self):
        """Review T379 N1 (T387): a refinery-table station whose key cleans to nothing is named by the
        table's own station name, the fallback `catalog.place_text` takes before the key: the
        catalog's ore-row `refine.at` and the Refinery view's `better.at` alike, and the board's
        model as the page gets it."""
        want = {"at": "RMB-PURI Station", "bonus": "+12%", "date": "Nov 10"}
        for key in ("\N{RIGHT-TO-LEFT OVERRIDE}\x07", "\N{ZERO WIDTH SPACE}\N{ZERO WIDTH NO-BREAK SPACE}", "  "):
            with self.subTest(key=key):
                refin = json.loads(json.dumps(FIX_REFINERIES))
                refin["stations"][key] = refin["stations"].pop("rmb-puri")
                t = FixTables(refineries=refin)
                self.addCleanup(t.close)
                self.ref = t.ref
                log = self.log("Somewhere_Else")                 # no place: the best anywhere
                st = log.st
                ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
                row = {r["ore"]: r for r in catalog.build(t.ref, TP_NAMES)["ores"]}["Alpha"]
                self.assertEqual(V._better(ctx, "Alpha", None, None, None), want)
                self.assertEqual(row["refine"], {"bonus": "+12%", "at": "RMB-PURI Station", "date": "Nov 10",
                                                 "value": 12})
                r, _ = self.model(log, "refinery", [("Alpha", None)])
                self.assertEqual(r["refine"][0]["better"], want)

    def test_n2_one_first_dated_for_the_card_and_the_catalog(self):
        """Review T353 N2 (T379): the card's `sell`, Selling's `best`, Salvage's `sell` and the catalog's
        ore-row `sell` all take their price from `catalog.first_dated`: a stand-in for it is what each
        shows, so a second copy of the rule in either module would show the table's price instead."""
        log = self.log()
        st = log.st
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        fixed = {"commodity": "X", "place": "hur-l2", "system": "Stanton", "sell": 1234, "date": "2026-11-02"}
        want = {"price": "1,234", "at": "HUR-L2", "date": "Nov 2"}
        with mock.patch.object(catalog, "first_dated", return_value=fixed):
            rows = {r["ore"]: r for r in catalog.build(self.ref, TP_NAMES)["ores"]}
            self.assertEqual(V._card_sell(ctx, "Alpha", None), want)
            self.assertEqual(V._card_sell(ctx, "Alpha", "Pyro"), want)
            self.assertEqual(V._sell_row(ctx, "Alpha Bar", None, "Stanton")["best"], want)
            self.assertEqual(V._salvage_sell(ctx)["lines"][0], "Recycled Material Composite 1,234 (Nov 2) at HUR-L2")
        self.assertEqual(rows["Alpha"]["sell"], dict(want, value=1234))

    def test_n4_cargo_takes_its_prices_from_the_one_rule(self):
        """Review T379 N4 (T387): Cargo's `best` is the first three of `catalog.dated_prices`, the dated
        entries `catalog.first_dated` takes its one price from: a stand-in for it is what Cargo shows
        (and the card, through first_dated), so a copy of the dated filter in the views would show the
        table's prices instead."""
        log = self.log()
        st = log.st
        ctx = V.Ctx(st, None, rules.choose(st, None, None, True)[1], log.t, PACIFIC)
        places = ("hur-l2", "arc-l1", "a-city", "rmb-puri")
        fixed = [{"commodity": "X", "place": p, "system": "Stanton", "sell": s, "date": "2026-11-02"}
                 for p, s in zip(places, (1234, 1200, 1100, 1000))]
        with mock.patch.object(catalog, "dated_prices", side_effect=lambda *a: iter(fixed)) as spy:
            best = V._trade_best(ctx, {"commodity": "Alpha Bar", "scu": 2, "per_scu": 1000})
            card = V._card_sell(ctx, "Alpha", None)
        self.assertIn(mock.call(ctx.ref, "Alpha Bar"), spy.call_args_list)
        self.assertEqual([(r["price"], r["date"], r["gain"]) for r in best],
                         [("1,234", "Nov 2", "+468"), ("1,200", "Nov 2", "+400"), ("1,100", "Nov 2", "+200")])
        self.assertEqual([r["at"] for r in best], [V._place_short(ctx, p) for p in places[:3]])
        self.assertEqual(card, {"price": "1,234", "at": "HUR-L2", "date": "Nov 2"})


class PlaceLinesTest(FixRoundCase):
    """NP-R57, and review T340 M10, M29, M51, M52."""

    def test_rocks_here_in_the_mining_order_with_and_more(self):
        log = self.log()
        n, _ = self.model(log, "now", place=TP.pick_place(log, "lyria"))
        m, _ = self.model(log, "mining", place=TP.pick_place(log, "lyria"))
        names = [c["name"] for c in m["ores"]]
        self.assertEqual(len(names), 8)
        self.assertNotEqual(names[0], "Alpha", "the commonest ore is not the rarest")
        self.assertIn("Hando", names)
        self.assertEqual(n["here"]["lines"], ["Rocks here: %s and 2 more" % ", ".join(names[:6])])
        n, _ = self.model(log, "now", place=TP.pick_place(log, "daymar"))
        self.assertEqual(n["here"]["lines"], ["Rocks here: Omega, Alpha"])

    def test_a_rocks_line_never_cuts_a_name(self):
        names = ["Ore%02d " % i + "x" * 30 for i in range(8)]
        line = V._rocks_line(names)
        self.assertLessEqual(len(line), V.MAX_LINE)
        shown = line[len("Rocks here: "):line.index(" and ")].split(", ")
        self.assertEqual(shown, names[:len(shown)])
        self.assertTrue(line.endswith(" and %d more" % (8 - len(shown))))
        self.assertLess(len(shown), 6)

    def test_refinery_best_with_nothing_picked_refinery_with_picks(self):
        log = self.log()
        log.quantum("RR_HUR_L2")
        t, _ = self.model(log, "travel")
        self.assertIn("Refinery best: Alpha +7%, Beta +2% (Nov 17)", t["arrive"])
        log = self.log()
        log.quantum("RR_ARC_L1")
        t, _ = self.model(log, "travel", [("Alpha", None), ("Delta", None)])
        i = t["arrive"].index("Refinery: Alpha +3% (Oct 24), Delta -2% (Nov 2)")
        self.assertEqual(t["arrive_parts"][i], ["Refinery: Alpha +3% (Oct 24)", ", Delta -2% (Nov 2)"])
        t, _ = self.model(log, "travel")
        i = [x.startswith("Refinery best: ") for x in t["arrive"]].index(True)
        self.assertEqual("".join(t["arrive_parts"][i]), t["arrive"][i])
        self.assertEqual(t["arrive_parts"][i][0], "Refinery best: Alpha +3% (Oct 24)")

    def test_arrive_at_most_five_lines_here_at_most_four(self):
        many = [(o, None) for o in ("Alpha", "Beta", "Delta", "Gamma", "Omega", "Epsilon")]
        log = self.log()
        log.quantum("RR_ARC_L1")                              # a spot (arc-l1-field), a refinery, prices
        t, _ = self.model(log, "travel", many)
        self.assertEqual(len(t["arrive"]), 5)
        self.assertEqual(len(t["arrive_parts"]), 5)
        log = self.log("RR_ARC_L1")
        n, _ = self.model(log, "now", many, place=TP.pick_place(log, "lyria"))
        self.assertEqual(len(n["here"]["lines"]), 4)

    def test_here_cuts_a_long_place_name(self):
        log = self.log()
        n, _ = self.model(log, "now", place=TP.pick_place(log, "long-spot"))
        self.assertEqual(n["here"]["place"], V._cut(LONG_NAME, V.MAX_NAME_TEXT))
        self.assertLessEqual(len(n["here"]["place"]), V.MAX_NAME_TEXT)

    def test_the_picked_place_keeps_its_time_when_the_name_is_long(self):
        """Review T340 S2."""
        log = self.log()
        many = [(o, 1000) for o in ("Alpha", "Beta", "Delta", "Gamma", "Omega", "Epsilon", "Hando", "Rocky")]
        n, _ = self.model(log, "now", many, place=TP.pick_place(log, "long-spot"))
        self.assertGreater(len(n["picked"]["ores"]) + len(n["picked"]["place"]), V.MAX_LINE)
        self.assertTrue(n["picked"]["place"].endswith(" (picked 8:00 AM)"), n["picked"]["place"])
        i, _ = self.model(log, "idle", many, place=TP.pick_place(log, "long-spot"))
        line = next(x["text"] for x in i["lists"] if x["label"] == "Picked")
        self.assertTrue(line.endswith(" (picked 8:00 AM)"), line)
        self.assertLessEqual(len(line), V.MAX_LINE)


class SellingWithoutAPlaceTest(FixRoundCase):
    """NP-R58, and the `prices_note`."""

    def test_picks_and_no_place_known(self):
        s, _ = self.model(self.log(), "selling", [("Alpha", None)])
        self.assertEqual((s["rows_from"], s["where"]), ("picks", None))
        r = s["rows"][0]
        self.assertEqual((r["what"], r["uex"], r["uex_date"], r["note"]), ("Alpha Bar", None, None, None))
        self.assertEqual(r["best"], {"price": "12,000", "at": "RMB-PURI", "date": "Nov 25"})   # anywhere
        log = self.log()
        s, _ = self.model(log, "selling", [("Alpha", None)], place=TP.pick_place(log, "lyria"))  # Stanton
        self.assertEqual(s["rows"][0]["best"], {"price": "9,900", "at": "HUR-L2", "date": "Nov 20"})
        s, _ = self.model(self.log(), "selling")
        self.assertEqual((s["rows"], s["rows_from"]), ([], None))

    def test_prices_note(self):
        s, _ = self.model(self.log(), "selling", [("Alpha", None)])
        self.assertIsNone(s["prices_note"])
        t = FixTables(prices=None)
        self.addCleanup(t.close)
        self.ref = t.ref
        s, _ = self.model(self.log(), "selling", [("Alpha", None)])
        self.assertEqual(s["prices_note"], "No price table on this PC: prices here and elsewhere are not known.")
        self.assertEqual((s["rows"][0]["uex"], s["rows"][0]["best"]), (None, None))


class RefineAndGoalTest(FixRoundCase):
    """Review T340 M12, M20, M40 (M21: see the fix round's notes)."""

    def test_better_in_this_system_before_anywhere(self):
        log = self.log("RR_ARC_L1")
        r, _ = self.model(log, "refinery", [("Alpha", None)], place=TP.pick_place(log, "lyria"))
        self.assertEqual(r["refine"][0]["better"], {"at": "HUR-L2", "bonus": "+7%", "date": "Nov 17"})
        r, _ = self.model(self.log("Somewhere_Else"), "refinery", [("Alpha", None)])   # no place: anywhere
        self.assertEqual(r["refine"][0]["better"]["at"], "RMB-PURI")

    def test_mining_refine_rows_prefer_the_places_system(self):
        log = self.log()
        m, _ = self.model(log, "mining", place=TP.pick_place(log, "far-belt"))       # Pyro
        rows = {x["ore"]: x for x in m["refine"]["rows"]}
        self.assertEqual((rows["Beta"]["at"], rows["Beta"]["bonus"]), ("RMB-PURI", "+1%"))

    def test_goal_is_null_while_picks_show(self):
        plan = plan_of({"objectives": [{"id": "o", "title": "Drives", "status": "in_progress",
                                        "materials": [{"name": "Alpha", "need_scu": 2}]}]})
        m, _ = self.model(self.log(), "mining", plan=plan)
        self.assertEqual(m["ores_from"], "plan")
        self.assertIsNotNone(m["goal"])
        from scdash import picks as PK
        m, _ = self.model(self.log(), "mining", [("Beta", None)], plan=plan, over=PK.plan_key(plan))
        self.assertEqual(m["ores_from"], "picks")
        self.assertIsNone(m["goal"])


class ChanceAndCountBoundTest(unittest.TestCase):
    """Review T340 F1 (a chance outside 0 to 1) and O1 (spot_scan's numbers past READING_MAX)."""

    def ref_with(self, change):
        ores = json.loads(json.dumps(INVENTED))
        change(ores)
        d = lib.TempDir()
        self.addCleanup(d.__exit__, None, None, None)
        p = d.__enter__()
        (p / "ores.json").write_text(json.dumps(ores), encoding="utf-8")
        return RefData(folder=p)

    def test_a_chance_past_1(self):
        for chance in (1e307, 10 ** 400, 2.0, -0.1, float("nan")):
            with self.subTest(chance=chance):
                def change(o):
                    o["ores"]["Beta"]["rocks"]["R_2000"]["clusters"][0]["sizes"][0]["chance"] = chance
                ref = self.ref_with(change)
                beta = ref.mining(["Beta"], "lyria")["ores"][0]
                self.assertEqual([r["rocks"] for r in beta["reads"]], [4], "the size is passed over")
                self.assertEqual(ref.ore_reading("Beta")["top"], (8000, 4))
                self.assertEqual(ref.ore_alikes("Beta"), (), "its look-alikes too")
                log = TP.Log(ref=ref)
                user = TP.user_with([("Beta", None)], TP.pick_place(log, "lyria"))
                user["view"] = board.pick(log.st, None, "mining", now=log.t + 5)
                out = board.build(log.st, None, user, log.t + 5)
                self.assertEqual(out["problems"], [])
                self.assertEqual([r["chance_text"] for r in out["model"]["ores"][0]["reads"]], ["30%"])

    def test_a_count_of_rocks_that_cannot_be_worded(self):
        """Review T340 M35: `ore_alikes` passes over a size whose count of rocks is not `_reading`'s,
        and its look-alikes with it (Beta's first size holds both of them; its second has none)."""
        for rocks in (0, -3, 10 ** 9 + 1, 10 ** 400, True, 2.5, "3", None):
            with self.subTest(rocks=rocks):
                def change(o):
                    o["ores"]["Beta"]["rocks"]["R_2000"]["clusters"][0]["sizes"][0]["rocks"] = rocks
                self.assertEqual(self.ref_with(change).ore_alikes("Beta"), ())
        self.assertEqual(self.ref_with(lambda o: None).ore_alikes("Beta"), ((3, "Gamma", 6050), (3, "Alpha", 6030)))

    def test_a_look_alikes_scan_that_cannot_be_worded(self):
        """Review T342 F5 (T353): `ore_alikes` passes over a look-alike whose scan is not `_reading`'s
        (`_reading(a[2])`), and keeps the size's other look-alike; the card's `alike` line names only
        that one."""
        for scan in (0, -6050, 10 ** 9 + 1, 10 ** 400, True, 6050.0, "6050", None):
            with self.subTest(scan=scan):
                def change(o):
                    alikes = o["ores"]["Beta"]["rocks"]["R_2000"]["clusters"][0]["sizes"][0]["lookalikes"]
                    self.assertEqual(alikes[0]["ore"], "Gamma")
                    alikes[0]["scan"] = scan
                ref = self.ref_with(change)
                self.assertEqual(ref.ore_alikes("Beta"), ((3, "Alpha", 6030),))
                log = TP.Log(ref=ref)
                user = TP.user_with([("Beta", None)])
                user["view"] = board.pick(log.st, None, "mining", now=log.t + 5)
                out = board.build(log.st, None, user, log.t + 5)
                self.assertEqual(out["problems"], [])
                self.assertEqual(out["model"]["alike"], "Within 1% anywhere: Alpha 6,030 reads like Beta at 3 rocks.")

    def test_spot_scan_numbers_past_the_bound(self):
        def change(o):
            sizes = o["ores"]["Beta"]["rocks"]["R_2000"]["clusters"][0]["sizes"]
            sizes[1]["rocks"] = 10 ** 400
            sizes[0]["lookalikes"][0]["scan"] = 10 ** 400
            o["ores"]["Hando"]["rocks"]["D_3000"]["signature"] = 10 ** 400
            o["ores"]["Delta"]["rocks"]["R_2500"]["clusters"][0]["sizes"][0]["scan"] = 10 ** 9 + 1
        s = self.ref_with(change).spot_scan("lyria")
        rows = [r for g in s["groups"] for r in g["rows"]]
        self.assertTrue(rows)
        for r in rows:
            self.assertTrue(1 <= r["rocks"] <= 10 ** 9 and 1 <= r["scan"] <= 10 ** 9, r)
            for _ore, scan in r["alike"]:
                self.assertLessEqual(scan, 10 ** 9)
        self.assertEqual([r["rocks"] for r in rows if r["ore"] == "Beta"], [3])
        self.assertEqual(s["hand"], [])
