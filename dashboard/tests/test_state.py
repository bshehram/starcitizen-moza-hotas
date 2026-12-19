"""Events to state: session life cycle, travel, arrivals, other people's ships, deaths, contracts."""
import json
import unittest
from dataclasses import replace
from unittest import mock

import scdash_testlib as lib
from scdash import events as E
from scdash import pipeline
from scdash.state import State, build_state, clock_facts
from scdash.summary import build_summary


def read(name):
    return pipeline.read_whole(lib.sample_path(name), lib.NAMES)


class RunATest(unittest.TestCase):
    """The afternoon of 2026-11-26: New Babbage -> ARC-L4 -> MIC-L2 in the Golem, OX home."""

    @classmethod
    def setUpClass(cls):
        cls.r = read("run_a.log")
        cls.st = cls.r.state

    def test_session_life_cycle(self):
        s = self.st.session
        self.assertEqual(s["id"], "Build(13220821) 26 Nov 26 (15 11 12)")
        self.assertEqual(s["game"], "ended")
        self.assertEqual(s["ended"]["how"], "quit")
        self.assertEqual(s["spawns"], 1)                     # the menu's own spawn is not counted
        self.assertEqual(s["version"], "4.10.201.48085")
        self.assertEqual(self.st.server["shard"], "pub_example_00000000_001")
        self.assertEqual([x["what"] for x in self.st.left_server], ["left"])   # the twin line counts once
        # in the world from 3:13:32 PM to the disconnect at 4:37:29 PM
        self.assertAlmostEqual(s["in_game_s"], 1 * 3600 + 23 * 60 + 57.4, delta=1)

    def test_game_state_steps(self):
        st = State(lib.NAMES)
        seen = []
        for ev in self.r.events:
            st.apply(ev)
            if not seen or seen[-1] != st.session["game"]:
                seen.append(st.session["game"])
        self.assertEqual(seen, ["menu", "in_game", "menu", "ended"])

    def test_quantum_travel(self):
        jumps = self.st.jumps
        self.assertEqual([j["target"] for j in jumps], ["LOC_RR_S3_L4", "LOC_RR_S4_L2", "NewBabbage_LOC"])
        self.assertEqual([j["start"] for j in jumps], ["New Babbage", "ARC L4", "MIC-L2 Long Forest Station"])
        self.assertAlmostEqual(jumps[0]["fuel"], 153453.046875)
        self.assertIsNotNone(jumps[0]["arrived"])
        self.assertIsNotNone(jumps[1]["arrived"])
        self.assertIsNone(jumps[2]["arrived"])                # the OX's jump logged no arrival [seen]
        self.assertEqual(jumps[2]["closed_by"], "docked")
        self.assertEqual(self.st.quantum["closed_by"], "docked")
        lines = [x["text"] for x in self.r.all_lines]
        self.assertIn("Quantum target: ARC-L4 Faint Glen Station, from New Babbage, fuel estimate 153,453", lines)

    def test_arrivals_and_departures(self):
        places = [p["code"] for p in self.st.places]
        self.assertEqual(places, ["Stanton4_NewBabbage", "LOC_RR_S3_L4", "LOC_RR_S4_L2", "RR_MIC_L2",
                                  "Stanton4_NewBabbage"])
        lines = [x["text"] for x in self.r.all_lines]
        self.assertIn("Left New Babbage", lines)
        self.assertIn("Left MIC-L2 Long Forest Station", lines)
        loc = self.st.location
        self.assertEqual((loc["code"], loc["docked"]), ("Stanton4_NewBabbage", True))

    def test_other_ships_are_not_the_users(self):
        own = set(self.st.vehicles)
        self.assertEqual(own, {"900000000014", "900000000037"})   # Golem and Golem OX
        self.assertEqual(self.st.ships_lost, [])               # the drone destroyed nearby is not ours
        stowed = [v for v in self.st.vehicles.values() if v["status"] == "stowed"]
        self.assertEqual(stowed, [])                           # the hangars' stows are other ships
        self.assertEqual(self.st.vehicles["900000000037"]["name"], "Drake Golem OX")

    def test_hangar_and_refinery(self):
        self.assertIsNone(self.st.hangar["queue"])
        w = self.st.hangar["waits"][0]
        self.assertEqual(w["wait_s"], 100.0)                   # the last estimate before it opened
        self.assertEqual(self.st.refinery[0]["station"], "MIC-L2 Long Forest Station")
        self.assertEqual([t["kind"] for t in self.st.trade], ["refinery_sell"])

    def test_preflight_pass(self):
        self.assertTrue(self.st.preflight["ok"])

    def test_handle_stays_private(self):
        d = json.dumps(self.st.to_dict())
        self.assertNotIn("Pilot_Example", d)
        self.assertIn("Pilot_Example", json.dumps(self.st.to_dict(private=True)))
        sm = json.dumps(build_summary(self.st, complete=True))
        self.assertNotIn("Pilot_Example", sm)
        self.assertNotIn("900000000003", sm)                  # the player id

    def test_no_wall_clock(self):
        with mock.patch("time.time", side_effect=AssertionError("wall clock read")):
            st = build_state(self.r.events, lib.NAMES)
            st.to_dict()
            build_summary(st, complete=True)
        self.assertEqual(st.to_dict(), self.st.to_dict())

    def test_clock_facts_take_now(self):
        st = State(lib.NAMES)
        for ev in self.r.events:
            st.apply(ev)
            if ev.kind == "hangar_queue":
                break
        q = st.hangar["queue"]
        self.assertFalse(clock_facts(st, q["joined"] + 100)["hangar_stuck"])
        self.assertTrue(clock_facts(st, q["joined"] + 401)["hangar_stuck"])


class CarriedShipTest(unittest.TestCase):
    """2026-12-01, 2:57 PM (T145): the Pisces retrieved and flown, the Golem OX and the Golem, then
    the Liberator retrieved and the Pisces boarded a minute later to fly it into the Liberator, then
    the Liberator boarded. The Liberator took the Pisces's name at that boarding: its seat exits
    read "the Anvil C8R Pisces Rescue" and the ships list named the Pisces twice."""
    PISCES, OX, GOLEM, LIBERATOR = "900000000003", "900000000005", "900000000009", "900000000010"

    @classmethod
    def setUpClass(cls):
        cls.r = read("carried_ship.log")
        cls.st = cls.r.state

    def test_each_vehicle_keeps_its_own_name(self):
        names = {vid: v["name"] for vid, v in self.st.vehicles.items()}
        self.assertEqual(names, {self.PISCES: "Anvil C8R Pisces Rescue", self.OX: "Drake Golem OX",
                                 self.GOLEM: "Drake Golem", self.LIBERATOR: "Anvil Liberator"})

    def test_the_seat_exits_name_the_ship_left(self):
        exits = [(ev.vehicle_class, x["text"]) for ev in self.r.events if ev.kind == "seat_left"
                 for x in self.r.all_lines if x["offset"] == ev.offset and x["kind"] == "seat_left"]
        self.assertEqual(len(exits), 10)
        word = {"ANVL_C8R_Pisces": "Anvil C8R Pisces Rescue", "DRAK_Golem_OX": "Drake Golem OX",
                "DRAK_Golem": "Drake Golem", "ANVL_Liberator": "Anvil Liberator"}
        for cls, text in exits:
            self.assertEqual(text, "Left the pilot seat of the %s" % word[cls])
        self.assertEqual(sum(cls == "ANVL_Liberator" for cls, _ in exits), 4)

    def test_the_pisces_boarded_after_the_liberators_retrieval_is_the_pisces(self):
        st = State(lib.NAMES)
        boarded = []
        for ev in self.r.events:
            st.apply(ev)
            if ev.kind == "channel_joined":
                boarded.append((ev.name, st.ship["vehicle_id"]))
        self.assertEqual(boarded[3], ("Anvil C8R Pisces Rescue", self.PISCES))   # 3:25:02 PM
        self.assertEqual(boarded[4], ("Anvil Liberator", self.LIBERATOR))         # 3:28:14 PM
        self.assertEqual(boarded[5], ("Drake Golem OX", self.OX))                 # its id at once now

    def test_the_ship_and_where_it_was_left(self):
        sh = self.st.ship
        self.assertEqual((sh["name"], sh["class"], sh["vehicle_id"]),
                         ("Anvil Liberator", "ANVL_Liberator", self.LIBERATOR))
        left = self.st.ship_left
        self.assertEqual((left["name"], left["class"]), ("Anvil Liberator", "ANVL_Liberator"))

    def test_the_summary_lists_each_ship_once(self):
        sm = build_summary(self.st, complete=True)
        self.assertEqual([s["name"] for s in sm["ships"]],
                         ["Anvil C8R Pisces Rescue", "Drake Golem OX", "Drake Golem", "Anvil Liberator"])


class CourierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = read("courier.log")
        cls.st = cls.r.state

    def test_contracts_one_per_mission_id(self):
        cs = list(self.st.contracts.values())
        self.assertEqual(len(cs), 5)
        self.assertEqual([c["status"] for c in cs], ["complete", "complete", "abandoned", "complete", "complete"])
        self.assertEqual(cs[0]["internal"], "FTL_Courier_Stanton_Food_Rank0")
        self.assertEqual(cs[0]["objective"], "Deliver Food Supplies To Storehouse")
        # the game announces a contract again after a relog: still one contract
        again = [e for e in self.r.events if e.kind == "contract_accepted"][0]
        st = build_state(self.r.events + [replace(again, offset=10**9, t=again.t + 9999)], lib.NAMES)
        self.assertEqual(len(st.contracts), 5)

    def test_blueprints(self):
        self.assertEqual([b["name"] for b in self.st.blueprints], ["Defiant", "Sedulity", "Endurance", "Colossus"])

    def test_death_and_respawn(self):
        self.assertEqual(len(self.st.deaths), 1)
        d = self.st.deaths[0]
        self.assertEqual(d["cause"], "ship destroyed")
        self.assertEqual(d["items_lost"], 6)
        self.assertEqual(self.st.health["status"], "ok")
        self.assertEqual(self.st.ships_lost[0]["reason"], "SelfDestruct")
        self.assertEqual(self.st.location["code"], "Stanton4_NewBabbage")     # where the respawn was


class MenuReturnTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = read("menu_return.log")
        cls.st = cls.r.state

    def test_return_to_menu_is_not_an_end(self):
        st = State(lib.NAMES)
        after_exit = None
        for ev in self.r.events:
            st.apply(ev)
            if ev.kind == "front_end" and ev.reason == "OnLobbyPostGameUnload" and after_exit is None:
                after_exit = (st.session["game"], st.session["ended"])
        self.assertEqual(after_exit, ("menu", None))
        self.assertEqual(self.st.session["spawns"], 2)       # back into the world after the menu
        self.assertEqual([x["what"] for x in self.st.left_server], ["menu", "left"])
        self.assertEqual(self.st.server["shards"], ["pub_example_00000000_001", "pub_example_00000000_002"])
        self.assertEqual(self.st.session["ended"]["how"], "quit")

    def test_downed_then_respawn_is_a_death(self):
        causes = [d["cause"] for d in self.st.deaths]
        self.assertEqual(causes, ["downed", "ship destroyed"])


class PreflightTest(unittest.TestCase):
    """Both the AB6 and the MTQ must be connected; their order does not matter (the user's
    report, 2026-11-27). A missing one is the red failure (12 AB6-missing launches)."""

    def test_stick_base_missing(self):
        st = read("preflight_fail.log").state
        self.assertIs(st.preflight["ok"], False)
        self.assertEqual(st.preflight["missing"], ["MOZA AB6 FFB Base"])
        self.assertEqual(st.preflight["text"], "AB6 not connected; joystick 1 is Joystick (Razer Huntsman V3 Pro)")

    def test_throttle_missing(self):
        st = read("preflight_no_mtq.log").state
        self.assertIs(st.preflight["ok"], False)
        self.assertEqual(st.preflight["missing"], ["MOZA MTQ Throttle Panel"])
        self.assertIn("MTQ not connected; joystick 1 is MOZA AB6 FFB Base", st.preflight["text"])

    def test_all_three_present_keyboard_first_passes(self):
        r = read("preflight_reordered.log")
        pf = r.state.preflight
        self.assertIs(pf["ok"], True)
        self.assertEqual((pf["order"], pf["missing"]), ("differs", []))
        self.assertIn("AB6 is joystick 3, MTQ is joystick 2", pf["text"])
        self.assertIn("which has worked", pf["text"])
        # never a failure on the way, not even between the second and the third joystick line
        st = State(lib.NAMES)
        for ev in r.events:
            st.apply(ev)
            self.assertIsNot(st.preflight["ok"], False, ev.kind)
        sm = build_summary(r.state, complete=True)["preflight"]
        self.assertEqual((sm["ok"], sm["order"], sm["missing"]), (True, "differs", []))

    def test_usual_order(self):
        st = read("run_a.log").state
        self.assertEqual((st.preflight["ok"], st.preflight["order"], st.preflight["missing"]), (True, "usual", []))

    def test_swapped_pair_passes(self):
        st = build_state([E.SessionStart("s", 0, 0.0, "s", None, None),
                          E.Joystick("s", 1, 1.0, 0, "MOZA MTQ Throttle Panel", "1101346E-0000-0000-0000-504944564944"),
                          E.Joystick("s", 2, 1.1, 1, "MOZA AB6 FFB Base", "1002346E-0000-0000-0000-504944564944")])
        self.assertIs(st.preflight["ok"], True)
        self.assertEqual(st.preflight["order"], "differs")

    def test_waits_before_failing(self):
        evs = [E.SessionStart("s", 0, 0.0, "s", None, None),
               E.Joystick("s", 1, 1.0, 0, "Joystick (Razer Huntsman V3 Pro)", "02A61532-0000-0000-0000-504944564944"),
               E.Joystick("s", 2, 1.1, 1, "MOZA MTQ Throttle Panel", "1101346E-0000-0000-0000-504944564944")]
        st = build_state(evs)
        self.assertIsNone(st.preflight["ok"])                 # the AB6 line may still come
        st.apply(E.Login("s", 3, 9.0, "Pilot_Example"))
        self.assertIs(st.preflight["ok"], False)


class RecoveryTest(unittest.TestCase):
    def test_up_again_without_respawn_is_not_a_death(self):
        s = "s"
        evs = [E.SessionStart(s, 0, 0.0, s, None, None), E.JoinServer(s, 1, 1.0, "x"),
               E.Spawned(s, 2, 2.0), E.Incapacitated(s, 3, 10.0),
               E.QuantumTarget(s, 4, 100.0, "DRAK_Golem", "1", "LOC_RR_S3_L4")]
        st = build_state(evs)
        self.assertEqual(st.deaths, [])
        self.assertEqual(len(st.recoveries), 1)
        self.assertEqual(st.health["status"], "ok")

    def test_items_without_respawn_are_not_a_death(self):
        s = "s"
        evs = [E.SessionStart(s, 0, 0.0, s, None, None), E.JoinServer(s, 1, 1.0, "x"), E.Spawned(s, 2, 2.0),
               E.ItemLost(s, 3, 10.0, "body_01", "Body_ItemPort"),
               E.ShopBuy(s, 4, 200.0, "shop", "thing", 10.0, 1)]
        st = build_state(evs)
        self.assertEqual(st.deaths, [])
        self.assertEqual(st.health["status"], "ok")


def _died_lines(reader):
    return [x for x in reader.all_lines if x["text"].startswith("Died")]


class BodyNearbyTest(unittest.TestCase):
    """T194: an item-recovery burst for another character's body is not the user's death.

    samples/body_nearby.log is the session of 2026-12-02, 7:16 PM, sanitized: the user sat in the
    Golem's pilot seat from 7:18 to 7:46 PM, alive (their report), and at 7:40 PM the game logged a
    burst of 37 items for a body whose id is not the user's (8 of them kept in the sample)."""

    def test_another_characters_body_raises_no_death(self):
        r = read("body_nearby.log")
        st = State(lib.NAMES)
        for ev in r.events:
            st.apply(ev)
            if ev.kind == "item_lost":
                self.assertEqual(st.health["status"], "ok", ev.offset)
                self.assertIsNone(st._incident)
        self.assertEqual(_died_lines(r), [])
        self.assertEqual((r.state.deaths, r.state.recoveries), ([], []))
        self.assertFalse(any(x["kind"] == "recovered" for x in r.all_lines))
        self.assertEqual(build_summary(r.state, complete=True)["deaths"], [])

    def test_the_users_own_body_still_reads_as_a_death(self):
        r = read("ship_death.log")
        self.assertEqual([(d["cause"], d["items_lost"]) for d in r.state.deaths], [("ship destroyed", 7)])
        self.assertEqual(len(_died_lines(r)), 1)
        self.assertEqual(_died_lines(r)[0]["level"], "alert")
        self.assertEqual(r.state.recoveries, [])
        self.assertEqual(r.state.health["status"], "ok")


class BurstOwnerTest(unittest.TestCase):
    """T194: whose body a burst is for. By the body's id when the user's is known; otherwise only
    with another death marker already open."""

    S = "s"

    def run_events(self, *evs):
        s = self.S
        head = [E.SessionStart(s, 0, 0.0, s, None, None), E.Login(s, 1, 1.0, "Pilot_Example"),
                E.JoinServer(s, 2, 2.0, "x")]
        st = State(lib.NAMES)
        out = []
        for ev in head + list(evs):
            out.extend(st.apply(ev))
        return st, out

    def at(self, cls, offset, t, *args):
        return cls(self.S, offset, float(t), *args)

    def body(self, offset, t, item_id, cls="body_01_noMagicPocket", port="Body_ItemPort"):
        return self.at(E.ItemLost, offset, t, cls, port, item_id)

    def test_the_users_body_alone_is_a_death(self):
        st, out = self.run_events(self.at(E.BodyReceived, 3, 3.0, "Pilot_Example", "900000000004"),
                                  self.at(E.Spawned, 4, 3.1),
                                  self.body(5, 100, "900000000004"),
                                  self.body(6, 100, "900000000006", "vgl_undersuit_01_02_01", "Armor_Undersuit"))
        self.assertEqual(st.health["status"], "dead")
        self.assertEqual([x["text"] for x in out if x["level"] == "alert"],
                         ["Died (a respawn confirms it)"])
        st.apply(self.at(E.Spawned, 7, 120))
        self.assertEqual([(d["cause"], d["items_lost"]) for d in st.deaths], [("died", 2)])

    def test_another_body_while_downed_is_not_counted(self):
        st, out = self.run_events(self.at(E.BodyReceived, 3, 3.0, "Pilot_Example", "900000000004"),
                                  self.at(E.Spawned, 4, 3.1),
                                  self.at(E.Incapacitated, 5, 50),
                                  self.body(6, 100, "900000000099"),
                                  self.body(7, 100, "900000000098", "vgl_undersuit_01_02_01", "Armor_Undersuit"))
        self.assertEqual(st.health["status"], "downed")
        self.assertFalse(any(x["text"].startswith("Died") for x in out))
        st.apply(self.at(E.Spawned, 8, 120))
        self.assertEqual([(d["cause"], d["items_lost"]) for d in st.deaths], [("downed", 0)])

    def test_another_players_body_line_does_not_name_the_users_body(self):
        st, out = self.run_events(self.at(E.BodyReceived, 3, 3.0, "Pilot_Example", "900000000004"),
                                  self.at(E.Spawned, 4, 3.1),
                                  self.at(E.BodyReceived, 5, 50, "OtherPilot_1", "900000000099"),
                                  self.body(6, 100, "900000000099"))
        self.assertEqual(st.health["status"], "ok")
        self.assertFalse(any(x["text"].startswith("Died") for x in out))

    def test_unknown_body_with_no_other_marker_is_not_a_death_yet(self):
        # No body line in this log (a fragment, an older log): the burst alone says nothing...
        st, out = self.run_events(self.at(E.Spawned, 3, 3.1), self.body(4, 100, "900000000004"))
        self.assertEqual(st.health["status"], "ok")
        self.assertIsNone(st._incident)
        self.assertFalse(any(x["text"].startswith("Died") for x in out))
        # ...and a respawn still records the death
        st.apply(self.at(E.Spawned, 5, 120))
        self.assertEqual([(d["cause"], d["items_lost"]) for d in st.deaths], [("unknown", 0)])

    def test_unknown_body_after_being_thrown_out_is_counted(self):
        st, out = self.run_events(self.at(E.Spawned, 3, 3.1),
                                  self.at(E.ThrownOut, 4, 70, "Pilot_Example", "ORIG_m80", "900000000007"),
                                  self.body(5, 100, None),
                                  self.body(6, 100, None, "vgl_undersuit_01_02_01", "Armor_Undersuit"))
        self.assertEqual(st.health["status"], "dead")
        st.apply(self.at(E.Spawned, 7, 120))
        self.assertEqual([(d["cause"], d["items_lost"]) for d in st.deaths], [("ship destroyed", 2)])

    def test_a_body_line_without_an_id_falls_back_to_the_markers(self):
        """Review T197 F3 (its mutation M7): the user's body id known, the burst's body line with
        no number. Thrown out first: a death; no marker: nothing."""
        st, out = self.run_events(self.at(E.BodyReceived, 3, 3.0, "Pilot_Example", "900000000004"),
                                  self.at(E.Spawned, 4, 3.1),
                                  self.at(E.ThrownOut, 5, 70, "Pilot_Example", "ORIG_m80", "900000000007"),
                                  self.body(6, 100, None),
                                  self.body(7, 100, None, "vgl_undersuit_01_02_01", "Armor_Undersuit"))
        self.assertEqual(st.health["status"], "dead")
        self.assertEqual(st._incident["items_lost"], 2)
        st, out = self.run_events(self.at(E.BodyReceived, 3, 3.0, "Pilot_Example", "900000000004"),
                                  self.at(E.Spawned, 4, 3.1),
                                  self.body(5, 100, None),
                                  self.body(6, 100, None, "vgl_undersuit_01_02_01", "Armor_Undersuit"))
        self.assertEqual(st.health["status"], "ok")
        self.assertIsNone(st._incident)

    def test_a_new_session_forgets_the_body(self):
        st, out = self.run_events(self.at(E.BodyReceived, 3, 3.0, "Pilot_Example", "900000000004"))
        self.assertEqual(st._body_id, "900000000004")
        st.apply(E.SessionStart("t", 0, 500.0, "t", None, None))
        self.assertIsNone(st._body_id)


SOLD = "Sold ore to the refinery (what and for how much is not logged)"
REFUSED = "Ore not sold to the refinery: the sale did not go through (InvalidQuantityError)"
MARKER = "UnattendedVehicleMarker_900000000021"


class KioskMarkerTest(unittest.TestCase):
    """T215, from the log checks of 2026-12-03 (T213): samples/kiosk_marker.log, sanitized from the
    session of that morning. At MIC-L1 the user pressed "sell to refinery" twice: the first request
    went through (no answer line), the second was refused (`RmToken_RefineryTransactionResponse ...
    result[InvalidQuantityError] type[Selling]`), and both were taken for sales. Then the Golem OX
    jumped to `UnattendedVehicleMarker_<id>`, the marker of the user's parked Liberator, which was
    shown as a raw code with its id. The sample's marker id is its Liberator's invented id plus one,
    as in the real log (the sanitizer numbers ids in the order it meets them, so that relation was
    put back by hand: ...020 and ...021)."""

    @classmethod
    def setUpClass(cls):
        cls.r = read("kiosk_marker.log")
        cls.st = cls.r.state

    def texts(self, kind=None):
        return [x["text"] for x in self.r.all_lines if kind is None or x["kind"] == kind]

    # ---- the refused request

    def test_a_refused_refinery_request_is_not_a_sale(self):
        self.assertEqual([(t["kind"], t["result"]) for t in self.st.trade],
                         [("refinery_sell", None), ("refinery_sell", "InvalidQuantityError")])
        self.assertEqual(self.texts("refinery_sell"), [SOLD, REFUSED])

    def test_the_refusal_changes_its_request_s_line_in_place(self):
        """No line of its own: the request's line is handed out again with the same id and a new
        `rev`, as a jump's line is when its route arrives."""
        st = State(lib.NAMES)
        out = {}
        for ev in self.r.events:
            lines = st.apply(ev)
            if ev.kind in ("refinery_sell", "refinery_result"):
                out.setdefault(ev.kind, []).append([(x["id"], x["rev"], x["text"]) for x in lines])
        asks, answers = out["refinery_sell"], out["refinery_result"]
        self.assertEqual([a[0][1:] for a in asks], [(0, SOLD), (0, SOLD)])
        self.assertEqual(answers, [[(asks[1][0][0], 1, REFUSED)]])

    def answered(self, *after):
        """A request at t=10, then `after`: events built from the sample's shapes."""
        evs = [E.SessionStart("s", 0, 0.0, "s", None, None), E.RefinerySell("s", 1, 10.0, "SCShop_RefineryAdmin_ORE")]
        evs += [e for e in after]
        st = build_state(evs, lib.NAMES)
        return st.trade[-1]["result"], [x["text"] for x in st.feed if x["kind"] == "refinery_sell"]

    def test_which_answer_counts(self):
        res = lambda t, result="InvalidQuantityError", trade="Selling": E.RefineryResult("s", 2, t, result, trade)
        self.assertEqual(self.answered(res(10.5)), ("InvalidQuantityError", [REFUSED]))
        self.assertEqual(self.answered(res(10.5, trade=None)), ("InvalidQuantityError", [REFUSED]))
        self.assertEqual(self.answered(res(10.5, result="Success")), ("Success", [SOLD]))
        self.assertEqual(self.answered(res(10.0 + 120)), (None, [SOLD]), "two minutes later: not its answer")
        self.assertEqual(self.answered(res(10.0 + 119)), ("InvalidQuantityError", [REFUSED]), "inside two minutes")
        self.assertEqual(self.answered(res(10.5, trade="Buying")), (None, [SOLD]), "not a sale's answer")
        st = build_state([E.SessionStart("s", 0, 0.0, "s", None, None), res(10.5)], lib.NAMES)
        self.assertEqual((st.trade, [x["text"] for x in st.feed if x["kind"] != "session_start"]), ([], []),
                         "an answer to nothing changes nothing")
        # The newest request still unanswered gets it; one answer per request.
        evs = [E.SessionStart("s", 0, 0.0, "s", None, None),
               E.RefinerySell("s", 1, 10.0, "SCShop_RefineryAdmin_ORE"), res(10.5),
               E.RefinerySell("s", 3, 20.0, "SCShop_RefineryAdmin_ORE"),
               E.RefinerySell("s", 4, 30.0, "SCShop_RefineryAdmin_ORE"), E.RefineryResult("s", 5, 30.4, "InvalidQuantityError", "Selling")]
        st = build_state(evs, lib.NAMES)
        self.assertEqual([t["result"] for t in st.trade], ["InvalidQuantityError", None, "InvalidQuantityError"])
        self.assertEqual([x["text"] for x in st.feed if x["kind"] == "refinery_sell"], [REFUSED, SOLD, REFUSED])
        # A later answer when the newest is answered goes nowhere: never back to an older request.
        st = build_state(evs + [E.RefineryResult("s", 6, 30.5, "InvalidQuantityError", "Selling")], lib.NAMES)
        self.assertEqual([t["result"] for t in st.trade], ["InvalidQuantityError", None, "InvalidQuantityError"])
        # So many requests are remembered for an answer, no more.
        st = build_state([E.SessionStart("s", 0, 0.0, "s", None, None)]
                         + [E.RefinerySell("s", 1 + k, 10.0 + k, "SCShop_RefineryAdmin_ORE") for k in range(25)], lib.NAMES)
        self.assertEqual(len(st._refinery_asks), 10)

    def test_an_answer_logged_twice_never_reaches_the_sale_before(self):
        """Review T224, finding 1: the sample's refusal line logged twice, 1 ms apart (not seen in
        41 logs; a failure by reasoning). Only the newest request is refused: the 10:51:37 sale
        that went through stays a sale, and the timeline still counts it."""
        lines = lib.sample_path("kiosk_marker.log").read_bytes().splitlines(True)
        out = []
        for ln in lines:
            out.append(ln)
            if b"RmToken_RefineryTransactionResponse" in ln:
                out.append(ln.replace(b"18:51:48.331Z", b"18:51:48.332Z"))
        with lib.TempDir() as d:
            path = d / "Game.log"
            path.write_bytes(b"".join(out))
            r = pipeline.read_whole(path, lib.NAMES)
        self.assertEqual(len(out), len(lines) + 1)
        self.assertEqual([e.kind for e in r.events].count("refinery_result"), 2)
        self.assertEqual([(t["kind"], t["result"]) for t in r.state.trade],
                         [("refinery_sell", None), ("refinery_sell", "InvalidQuantityError")])
        self.assertEqual([x["text"] for x in r.all_lines if x["kind"] == "refinery_sell"], [SOLD, REFUSED])

    # ---- the parked ship's marker

    def test_the_marker_is_named_for_the_ship_it_stands_for(self):
        texts = self.texts()
        self.assertIn("Quantum target: your parked Anvil Liberator, from MIC L1, fuel estimate 0", texts)
        self.assertIn("Arrived at your parked Anvil Liberator", texts)
        self.assertEqual(self.st.places[-1]["code"], MARKER)
        self.assertEqual(self.st.place_word(MARKER), "your parked Anvil Liberator")
        self.assertEqual(self.st.place_word(MARKER, short=True), "your parked Anvil Liberator")
        d = self.st.to_dict()
        self.assertEqual((d["location"]["name"], d["location"]["short"]),
                         ("your parked Anvil Liberator", "your parked Anvil Liberator"))
        self.assertEqual(d["places"][-1]["name"], "your parked Anvil Liberator")

    def test_the_marker_s_id_is_never_in_a_text(self):
        self.assertNotIn(MARKER, self.st.unmapped(), "a marker is not a place the names table lacks")
        for text in self.texts():
            self.assertNotIn("900000000021", text)
            self.assertNotIn("Unattended", text)
        d = self.st.to_dict()
        sm = build_summary(self.st, True, None)
        shown = ([d["location"]["name"], d["location"]["short"]] + [p["name"] for p in d["places"]]
                 + [p["name"] for p in sm["places"]] + [sm["jumps"][-1]["target"]["name"]])
        self.assertEqual(shown[-1], "your parked Anvil Liberator", "the summary's jump")
        for text in shown:
            self.assertNotIn("900000000021", text)
            self.assertNotIn("Unattended", text)

    def test_a_destination_logged_as_a_bare_id_is_an_unnamed_place(self):
        """5.0 logs a spot on Nyx I as a number (Dec 18): never shown, never "unmapped"."""
        from scdash import views
        st = build_state([E.SessionStart("s", 0, 0.0, "s", None, None),
                          E.QuantumTarget("s", 1, 10.0, "ORIG_m60", "900000000007", "900000000031"),
                          E.QuantumArrived("s", 2, 30.0, "ORIG_m60", "900000000007")], lib.NAMES)
        self.assertEqual([x["text"] for x in st.feed][-2:], ["Quantum target: an unnamed place", "Arrived at an unnamed place"])
        self.assertEqual(st.unmapped(), [])
        self.assertEqual(views.alone(st, "900000000031"), "An unnamed place")
        self.assertEqual(lib.NAMES.name("Some_Code_7"), "Some_Code_7", "a code with a word in it is as before")

    def test_a_marker_of_a_ship_this_state_never_saw_is_your_parked_ship(self):
        st = build_state([E.SessionStart("s", 0, 0.0, "s", None, None),
                          E.QuantumTarget("s", 1, 10.0, "DRAK_Golem_OX", "900000000007", "UnattendedVehicleMarker_900000000031"),
                          E.QuantumArrived("s", 2, 30.0, "DRAK_Golem_OX", "900000000007")], lib.NAMES)
        self.assertEqual([x["text"] for x in st.feed][-2:],
                         ["Quantum target: your parked ship", "Arrived at your parked ship"])
        self.assertEqual(lib.NAMES.name("UnattendedVehicleMarker_900000000031"), "your parked ship")
        self.assertTrue(lib.NAMES.dynamic("UnattendedVehicleMarker_900000000031"))
        self.assertEqual(st.unmapped(), [])
        # the id one below is the OX's own: it is named for it (the jump is from the OX itself, so
        # this is only the rule, not a case seen)
        st = build_state([E.SessionStart("s", 0, 0.0, "s", None, None),
                          E.QuantumTarget("s", 1, 10.0, "DRAK_Golem_OX", "900000000007", "UnattendedVehicleMarker_900000000008")],
                         lib.NAMES)
        self.assertEqual(st.feed[-1]["text"], "Quantum target: your parked Drake Golem OX")

    def test_only_the_marker_shape_is_read_as_one(self):
        from scdash.names import marker_vehicle
        self.assertEqual(marker_vehicle("UnattendedVehicleMarker_900000000021"), "900000000020")
        for code in ("UnattendedVehicleMarker_", "UnattendedVehicleMarker_x1", "UnattendedVehicleMarker_0",
                     "LOC_RR_S4_L1", None, "", "xUnattendedVehicleMarker_12", "UnattendedVehicleMarker_12 ",
                     "UnattendedVehicleMarker_" + "9" * 31):
            self.assertIsNone(marker_vehicle(code), code)



class TallyRecentTest(unittest.TestCase):
    """Stage CB1 (ruling U83): `State.tally_recent(n)`, copies of the tally's rows at crippled or more,
    the newest first, at most `n`; `to_dict()` unchanged. Invented events; the player id and the
    vehicle ids are made up."""

    S = "s"
    PID = "900000000003"
    # State.to_dict()'s keys on main at 2e0c937, before stage CB1 (a guard: tally_recent adds none), and
    # since T787 (plan T781 stage K3) `held`, the item in the user's hand, and since plan T964 stage SW2a
    # `kiosk`, `kiosk_lists` and `lost`, and since plan T998 stage MG4 (M-R3) `kiosk_t`
    TO_DICT_KEYS = ["alerts", "blueprints", "body", "bought", "contracts", "deaths", "feed", "hangar", "health",
                    "held", "joysticks", "jumps", "kiosk", "kiosk_lists", "kiosk_t", "law", "left_server", "location", "lost",
                    "mined_t", "notable", "places", "plan",
                    "preflight", "profile", "quantum", "recoveries", "refinery", "rewards", "schema", "screenshots",
                    "server", "session", "ship", "ship_left", "ships_lost", "stay", "storage", "stream", "surface", "tally",
                    "timers", "trade", "unknown_states", "unmapped", "unmapped_contracts", "vehicles", "view", "zone"]

    def run_events(self, *evs):
        head = [E.SessionStart(self.S, 0, 0.0, self.S, None, None), E.Character(self.S, 1, 0.5, self.PID, True),
                E.Login(self.S, 2, 1.0, "Pilot_Example"), E.JoinServer(self.S, 3, 2.0, "x"), E.Spawned(self.S, 4, 3.0)]
        return build_state(head + list(evs), lib.NAMES)

    def hit(self, offset, t, cls, vid, level_to, owner="77", reason="Combat", killer_id=None, level_from=0):
        return E.VehicleDestroyed(self.S, offset, float(t), cls, vid, owner, reason, level_from, level_to,
                                  "PU_Example_Pilot", self.PID if killer_id is None else killer_id)

    def test_crippled_then_destroyed_is_one_row(self):
        st = self.run_events(self.hit(10, 10, "AEGS_Gladius", "5", 1),
                             self.hit(11, 20, "AEGS_Gladius", "5", 2, level_from=1))
        self.assertEqual(st.tally_recent(), [{"t": 20.0, "class": "AEGS_Gladius", "level": 2, "side": "kill"}])
        self.assertEqual((st.tally["destroyed"], st.tally["crippled"]), (1, 0))
        st = self.run_events(self.hit(10, 10, "AEGS_Gladius", "5", 1))
        self.assertEqual(st.tally_recent(), [{"t": 10.0, "class": "AEGS_Gladius", "level": 1, "side": "kill"}])

    def test_the_users_ship_lost_is_side_lost(self):
        st = self.run_events(self.hit(10, 10, "ORIG_m80", "9", 2, owner=self.PID, killer_id="88"))
        self.assertEqual(st.tally_recent(), [{"t": 10.0, "class": "ORIG_m80", "level": 2, "side": "lost"}])

    def test_what_the_tally_does_not_count_gives_no_row(self):
        st = self.run_events(self.hit(10, 10, "AEGS_Sabre", "6", 2, reason="GameRules"),       # removed by the game's rules
                             self.hit(11, 11, "AEGS_Gladius", "7", 2, reason="SelfDestruct"),  # never trusted
                             self.hit(12, 12, "AEGS_Gladius", "8", 2, killer_id="88"),          # someone else's kill
                             self.hit(13, 13, "Orbital_Sentry_Example", "10", 2))              # not a vehicle class
        self.assertEqual(st.tally_recent(), [])
        st = self.run_events(self.hit(10, 10, "ORIG_m80", "9", 2, owner=self.PID, reason="GameRules"))
        self.assertEqual(st.tally_recent(), [])

    def test_the_newest_first_and_at_most_n(self):
        st = self.run_events(self.hit(10, 10, "AEGS_Gladius", "5", 2), self.hit(11, 30, "DRAK_Buccaneer", "6", 2),
                             self.hit(12, 20, "ORIG_m80", "9", 2, owner=self.PID, killer_id="88"),
                             self.hit(13, 40, "AEGS_Sabre", "11", 1))
        self.assertEqual([r["t"] for r in st.tally_recent()], [40.0, 30.0, 20.0])
        self.assertEqual([r["t"] for r in st.tally_recent(10)], [40.0, 30.0, 20.0, 10.0])
        self.assertEqual([r["class"] for r in st.tally_recent(2)], ["AEGS_Sabre", "DRAK_Buccaneer"])
        self.assertEqual(st.tally_recent(0), [])
        for bad in (-1, True, 2.0, "3", None, [3]):
            with self.subTest(n=bad):
                self.assertEqual(st.tally_recent(bad), [])
        # two rows of one time: the one met later first
        st = self.run_events(self.hit(10, 10, "AEGS_Gladius", "5", 2), self.hit(11, 10, "DRAK_Buccaneer", "6", 2))
        self.assertEqual([r["class"] for r in st.tally_recent()], ["DRAK_Buccaneer", "AEGS_Gladius"])

    def test_answers_are_copies_and_the_snapshot_is_unchanged(self):
        st = self.run_events(self.hit(10, 10, "AEGS_Gladius", "5", 2))
        first = st.tally_recent()
        first[0]["level"] = 99
        first.append({"t": 1})
        self.assertEqual(st.tally_recent(), [{"t": 10.0, "class": "AEGS_Gladius", "level": 2, "side": "kill"}])
        # a row below crippled is never answered (`_tally_level` writes none today: planted by hand)
        st._tally["planted"] = {"level": 0, "side": "kill", "class": "AEGS_Sabre", "t": 99.0}
        self.assertEqual([r["class"] for r in st.tally_recent()], ["AEGS_Gladius"])
        # (guard) the serialized state's keys are as on main, and nothing of the new method is in it
        self.assertEqual(sorted(st.to_dict()), self.TO_DICT_KEYS)
        self.assertNotIn("tally_recent", json.dumps(st.to_dict()))


if __name__ == "__main__":
    unittest.main()
