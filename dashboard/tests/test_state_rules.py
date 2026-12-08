"""State rules found in review: travel, the ship flown, queues, downings, respawn places, end
times, feed ids, other players' names, and what is not the user's. Each test names its rule."""
import ast
import json
import unittest
from unittest import mock

import scdash_testlib as lib
from scdash import events as E
from scdash import pipeline
from scdash.state import State, build_state, clock_facts
from scdash.summary import build_summary

S = "s"
HANDLE = "Pilot_Example"


def run(*evs):
    """Events with the session start and login put in front; offsets and times in order."""
    head = [E.SessionStart(S, 0, 0.0, S, None, None), E.Login(S, 1, 1.0, HANDLE),
            E.JoinServer(S, 2, 2.0, "x"), E.Spawned(S, 3, 3.0)]
    return build_state(head + list(evs))


def at(cls, offset, t, *args):
    return cls(S, offset, float(t), *args)


class TravelTest(unittest.TestCase):
    def test_a_plotted_route_is_not_a_jump(self):
        # "Player Requested Fuel to Quantum Target" logs route lines too [seen: 15 phantom jumps]
        st = run(at(E.RouteStart, 10, 10, "1", "New Babbage", "LOC_B"),
                 at(E.RouteFuel, 11, 10, "1", "LOC_B", 99.0))
        self.assertEqual(st.jumps, [])
        st = run(at(E.QuantumTarget, 10, 10, "DRAK_Golem", "1", "LOC_A"),
                 at(E.RouteFuel, 11, 10, "1", "LOC_A", 50.0),
                 at(E.RouteStart, 12, 20, "1", "ARC L4", "LOC_B"),
                 at(E.RouteFuel, 13, 20, "1", "LOC_B", 99.0))
        self.assertEqual(len(st.jumps), 1)
        self.assertEqual((st.quantum["target"], st.quantum["fuel"]), ("LOC_A", 50.0))

    def test_a_carriers_same_moment_selection_is_one_jump_for_the_boarded_ship(self):
        for order in ((("ORIG_m80", "1"), ("ANVL_Liberator", "2")), (("ANVL_Liberator", "2"), ("ORIG_m80", "1"))):
            st = run(at(E.ChannelJoined, 10, 10, "Origin M80", HANDLE),
                     at(E.QuantumTarget, 11, 20, order[0][0], order[0][1], "OOC_Stanton_1_Hurston"),
                     at(E.QuantumTarget, 12, 20, order[1][0], order[1][1], "OOC_Stanton_1_Hurston"),
                     at(E.QuantumArrived, 13, 60, "ORIG_m80", "1"))
            self.assertEqual(len(st.jumps), 1, order)
            self.assertEqual(st.quantum["vehicle_class"], "ORIG_m80", order)
            self.assertIsNotNone(st.quantum["arrived"], order)
            self.assertEqual((st.ship["name"], st.ship["class"]), ("Origin M80", "ORIG_m80"), order)
            lines = [x for x in st.feed if x["kind"] == "quantum_target"]
            self.assertEqual(len(lines), 1, order)

    def test_another_ships_arrival_is_not_the_users(self):
        st = run(at(E.QuantumTarget, 10, 10, "DRAK_Golem", "1", "LOC_A"),
                 at(E.QuantumArrived, 11, 30, "DRAK_Golem_OX", "9"))
        self.assertIsNone(st.quantum["arrived"])
        self.assertIsNone(st.location)


class ShipTest(unittest.TestCase):
    def test_a_ship_left_is_never_filled_in_with_another(self):
        st = run(at(E.ChannelJoined, 10, 10, "RSI Ursa Medivac", HANDLE),
                 at(E.ChannelLeft, 11, 20, "RSI Ursa Medivac", HANDLE),
                 at(E.SeatLeft, 12, 30, "ANVL_Liberator", "2"))
        self.assertEqual((st.ship["name"], st.ship["class"]), ("Anvil Liberator", "ANVL_Liberator"))

    def test_a_name_that_does_not_fit_is_not_filled_in(self):
        st = run(at(E.ChannelJoined, 10, 10, "RSI Ursa Medivac", HANDLE),
                 at(E.SeatLeft, 12, 30, "ANVL_Liberator", "2"))
        self.assertEqual(st.ship["name"], "Anvil Liberator")

    # T145: the user's ships ride inside one another (a Pisces in the Liberator), so the ship
    # boarded after a retrieval is not always the one retrieved.
    PISCES = "Anvil C8R Pisces Rescue"

    def test_a_ship_known_by_its_name_is_the_one_boarded_not_the_last_retrieval(self):
        st = run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.ChannelJoined, 11, 20, self.PISCES, HANDLE),
                 at(E.SeatLeft, 12, 30, "ANVL_C8R_Pisces", "1"),
                 at(E.ShipRetrieved, 13, 100, "2", "XL Hangar"),          # the Liberator
                 at(E.ChannelJoined, 14, 140, self.PISCES, HANDLE))       # the Pisces again
        self.assertEqual((st.ship["vehicle_id"], st.ship["class"]), ("1", "ANVL_C8R_Pisces"))
        self.assertIsNone(st.vehicles["2"]["name"])
        st = run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.ChannelJoined, 11, 20, self.PISCES, HANDLE),
                 at(E.Stowed, 12, 30, "1", "LandingArea_ShipElevator_HangarXLTop"),
                 at(E.ShipRetrieved, 13, 100, "2", "XL Hangar"),          # stored, then out again
                 at(E.ChannelJoined, 14, 140, self.PISCES, HANDLE))
        self.assertEqual(st.ship["vehicle_id"], "2")
        self.assertEqual(st.vehicles["2"]["name"], self.PISCES)

    def test_a_guessed_name_gives_way_to_the_class(self):
        # The Pisces boarded inside a Liberator retrieved a moment before, the Pisces not yet seen
        # by its id: the guess names the Liberator; its first line with a class corrects it.
        evs = (at(E.ShipRetrieved, 10, 10, "2", "XL Hangar"),
               at(E.ChannelJoined, 11, 40, self.PISCES, HANDLE),
               at(E.SeatLeft, 12, 100, "ANVL_C8R_Pisces", "1"),
               at(E.ChannelJoined, 13, 110, "Anvil Liberator", HANDLE),
               at(E.SeatLeft, 14, 170, "ANVL_Liberator", "2"))
        st = run(*evs)
        self.assertEqual(st.vehicles["2"]["name"], "Anvil Liberator")
        self.assertEqual(st.ship_left["name"], "Anvil Liberator")
        seats = [x["text"] for x in st.feed if x["kind"] == "seat_left"]
        self.assertEqual(len(seats), 2)
        # The Pisces was never retrieved here, so its seat exit is read by its class: the game's
        # name of the class, "Anvil C8R Pisces Rescue" (plan T442 R7; the class's words, "Anvil C8R
        # Pisces", until then).
        self.assertEqual(seats, ["Left the pilot seat of the Anvil C8R Pisces Rescue",
                                 "Left the pilot seat of the Anvil Liberator"])
        st = run(*evs[:2], at(E.FatalCollision, 12, 100, "ANVL_Liberator", "2", None, True))
        self.assertIn("Crashed the Anvil Liberator", [x["text"] for x in st.feed])

    def test_a_record_tied_to_a_vehicle_by_a_wrong_guess_becomes_that_vehicle(self):
        # The Liberator's own channel notice missing [ref: often missing]: its seat exit is the
        # only word, and the ship record the guess tied to it takes its class's name.
        st = run(at(E.ShipRetrieved, 10, 10, "2", "XL Hangar"),
                 at(E.ChannelJoined, 11, 40, self.PISCES, HANDLE),
                 at(E.SeatLeft, 12, 170, "ANVL_Liberator", "2"))
        self.assertEqual((st.ship["name"], st.ship["class"], st.ship["vehicle_id"]),
                         ("Anvil Liberator", "ANVL_Liberator", "2"))

    # Review T155, finding 1: `words.fit` rejects the right name of about 105 player ships (the
    # Super Hornet Mk II, the 890 Jump, the Constellation Mk IV...), so a name that does not fit
    # its class is dropped only on evidence that it is another ship's.
    def one_ship(self, name, cls):
        return run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                   at(E.ChannelJoined, 11, 20, name, HANDLE),
                   at(E.SeatLeft, 13, 30, cls, "1"),
                   at(E.ChannelLeft, 14, 35, name, HANDLE))

    def assert_named(self, st, name, vid="1"):
        """Read as on main (43ad787): the channel's name everywhere, and the ship left."""
        self.assertEqual((st.ship["name"], st.ship["vehicle_id"], st.ship["aboard"]), (name, vid, False))
        self.assertEqual(st.ship_left["name"], name)
        self.assertEqual(st.vehicles[vid]["name"], name)
        texts = [x["text"] for x in st.feed]
        self.assertIn("Left the pilot seat of the %s" % name, texts)
        self.assertIn("Left the %s" % name, texts)
        self.assertEqual([s["name"] for s in build_summary(st, complete=True)["ships"]], [name])

    def test_a_ships_own_name_that_its_class_words_miss_is_kept(self):
        # The review's S2b and S2: each the reference's own name of its class [game: ships.json].
        self.assert_named(self.one_ship("Anvil F7C-M Super Hornet Mk II", "ANVL_Hornet_F7CM_Mk2"),
                          "Anvil F7C-M Super Hornet Mk II")
        st = run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.ChannelJoined, 11, 20, "Anvil F8C Lightning", HANDLE),
                 at(E.QuantumTarget, 12, 25, "ANVL_Lightning_F8C_Plat", "1", "LOC_A"),
                 at(E.SeatLeft, 13, 30, "ANVL_Lightning_F8C_Plat", "1"),
                 at(E.ChannelLeft, 14, 35, "Anvil F8C Lightning", HANDLE))
        self.assert_named(st, "Anvil F8C Lightning")

    def test_a_name_with_no_other_ship_to_belong_to_is_kept(self):
        # A ship the reference does not know yet (an invented class), whose channel name is worded
        # otherwise than its class: nothing says the name is another ship's.
        self.assert_named(self.one_ship("Aegis Example Mark III", "AEGS_Example_Mk3"), "Aegis Example Mark III")

    def test_the_class_s_own_name_is_kept_when_another_class_seen_fits_it(self):
        # "RSI Constellation Mk IV Phoenix" (RSI_Constellation_Phoenix_GS) fits the plain Phoenix's
        # class by its words; a plain Phoenix flown earlier in the session is no evidence against it.
        mk4 = "RSI Constellation Mk IV Phoenix"
        st = run(at(E.ChannelJoined, 5, 5, "RSI Constellation Phoenix", HANDLE),
                 at(E.SeatLeft, 6, 6, "RSI_Constellation_Phoenix", "9"),
                 at(E.ChannelLeft, 7, 7, "RSI Constellation Phoenix", HANDLE),
                 at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.ChannelJoined, 11, 20, mk4, HANDLE),
                 at(E.SeatLeft, 13, 30, "RSI_Constellation_Phoenix_GS", "1"),
                 at(E.ChannelLeft, 14, 35, mk4, HANDLE))
        self.assertEqual(st.vehicles["9"]["name"], "RSI Constellation Phoenix")
        self.assertEqual((st.ship["name"], st.ship["vehicle_id"], st.ship["aboard"]), (mk4, "1", False))
        self.assertEqual(st.vehicles["1"]["name"], mk4)
        self.assertIn("Left the pilot seat of the %s" % mk4, [x["text"] for x in st.feed])

    def test_a_name_that_fits_another_vehicle_seen_gives_way_outside_the_fleet(self):
        # The carried-ship guess with a ship not in the fleet: the evidence is the other vehicle's
        # class seen this session (the fleet's names are the other source).
        st = run(at(E.ShipRetrieved, 10, 10, "2", "XL Hangar"),                 # the carrier
                 at(E.ChannelJoined, 11, 40, "Aegis Avenger Titan", HANDLE),     # guess: "2"
                 at(E.SeatLeft, 12, 100, "AEGS_Avenger_Titan", "1"),
                 at(E.ChannelJoined, 13, 110, "Anvil Liberator", HANDLE),
                 at(E.SeatLeft, 14, 170, "ANVL_Liberator", "2"))
        self.assertEqual(st.vehicles["2"]["name"], "Anvil Liberator")
        self.assertEqual([x["text"] for x in st.feed if x["kind"] == "seat_left"],
                         ["Left the pilot seat of the Aegis Avenger Titan",
                          "Left the pilot seat of the Anvil Liberator"])

    # Review T155, findings 2 and 3: a ship claimed again under a new id, and the rule that ties a
    # boarding to a ship known by its name.
    def claimed(self):
        return (at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                at(E.ChannelJoined, 11, 20, self.PISCES, HANDLE),
                at(E.SeatLeft, 12, 30, "ANVL_C8R_Pisces", "1"),
                at(E.ChannelLeft, 13, 35, self.PISCES, HANDLE),
                at(E.ShipRetrieved, 20, 1000, "2", "XL Hangar"),                 # lost unlogged, claimed
                at(E.ChannelJoined, 21, 1040, self.PISCES, HANDLE))

    def test_a_ship_claimed_again_under_a_new_id_keeps_its_name(self):
        # The review's S1: boarded by its old id until a line with its class names the new one.
        st = run(*self.claimed(),
                 at(E.QuantumTarget, 22, 1050, "ANVL_C8R_Pisces", "2", "LOC_A"),
                 at(E.SeatLeft, 23, 1100, "ANVL_C8R_Pisces", "2"))
        self.assertEqual((st.ship["name"], st.ship["vehicle_id"], st.ship["class"]),
                         (self.PISCES, "2", "ANVL_C8R_Pisces"))
        self.assertEqual(st.ship["t"], 1040.0)                     # boarded then, not at the line
        self.assertEqual(st.ship_left["name"], self.PISCES)
        self.assertEqual((st.vehicles["1"]["name"], st.vehicles["2"]["name"]), (self.PISCES, self.PISCES))
        self.assertEqual([x["text"] for x in st.feed if x["kind"] == "seat_left"][-1],
                         "Left the pilot seat of the %s" % self.PISCES)
        self.assertEqual([s["name"] for s in build_summary(st, complete=True)["ships"]], [self.PISCES] * 2)
        # The next boarding goes to the newest ship of that name, not the first one known.
        st = run(*self.claimed(),
                 at(E.SeatLeft, 22, 1100, "ANVL_C8R_Pisces", "2"),
                 at(E.ChannelLeft, 23, 1110, self.PISCES, HANDLE),
                 at(E.ChannelJoined, 24, 1200, self.PISCES, HANDLE))
        self.assertEqual(st.ship["vehicle_id"], "2")

    def test_a_ship_the_user_did_not_retrieve_never_takes_the_name(self):
        # Only a retrieval is the user's own: a line from another ship of the model does not move
        # the name to it (the record follows the line, as on main; the vehicle stays unnamed).
        st = run(*self.claimed()[:4],
                 at(E.ChannelJoined, 14, 100, self.PISCES, HANDLE),
                 at(E.QuantumTarget, 15, 110, "ANVL_C8R_Pisces", "7", "LOC_A"))
        self.assertEqual(st.ship["vehicle_id"], "7")
        self.assertIsNone(st.vehicles["7"]["name"])

    def test_a_destroyed_ship_is_not_the_one_boarded_by_its_name(self):
        st = run(*self.claimed()[:4],
                 at(E.VehicleDestroyed, 14, 60, "ANVL_C8R_Pisces", "1", "", "Collision", 0, 2, "", ""),
                 *self.claimed()[4:])
        self.assertEqual(st.vehicles["1"]["status"], "destroyed")
        self.assertEqual(st.ship["vehicle_id"], "2")
        self.assertEqual(st.vehicles["2"]["name"], self.PISCES)

    # Review T159: N1, and the carry-over's guards (N8, N9 and the mutants of `mutate_t159.py`).
    def test_a_guessed_name_ties_no_boarding_after_ten_minutes(self):
        # N1, read as main (43ad787) reads it: the Liberator took the Pisces's name by the
        # retrieval guess and no line has borne it out; 30 minutes on, the Pisces boarded again is
        # not tied to it, and its own line ties it.
        evs = (at(E.ShipRetrieved, 10, 10, "2", "XL Hangar"),                   # the Liberator
               at(E.ChannelJoined, 11, 40, self.PISCES, HANDLE),                 # guess: "2"
               at(E.QuantumTarget, 12, 60, "ANVL_C8R_Pisces", "1", "LOC_A"),
               at(E.SeatLeft, 13, 100, "ANVL_C8R_Pisces", "1"),
               at(E.ChannelLeft, 14, 105, self.PISCES, HANDLE),
               at(E.ChannelJoined, 15, 2000, self.PISCES, HANDLE),
               at(E.QuantumTarget, 16, 2010, "ANVL_C8R_Pisces", "1", "LOC_B"),
               at(E.SeatLeft, 17, 2100, "ANVL_C8R_Pisces", "1"),
               at(E.ChannelLeft, 18, 2105, self.PISCES, HANDLE))
        self.assertIsNone(run(*evs[:6]).ship["vehicle_id"])
        st = run(*evs)
        self.assertEqual((st.ship["name"], st.ship["vehicle_id"], st.ship["aboard"]), (self.PISCES, "1", False))
        self.assertEqual(st.vehicles["1"]["name"], self.PISCES)
        self.assertEqual([x["text"] for x in st.feed if x["kind"] in ("seat_left", "channel_left")][-2:],
                         ["Left the pilot seat of the %s" % self.PISCES, "Left the %s" % self.PISCES])

    def test_a_guessed_name_ties_the_boarding_within_ten_minutes(self):
        # T159's N10: the Pisces named by the retrieval guess (no class yet), left, another ship
        # retrieved, the Pisces boarded again 3 minutes on: it is the Pisces's id (main gave the
        # newer retrieval the name).
        st = run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.ChannelJoined, 11, 20, self.PISCES, HANDLE),
                 at(E.ChannelLeft, 12, 60, self.PISCES, HANDLE),
                 at(E.ShipRetrieved, 13, 100, "3", "XL Hangar"),
                 at(E.ChannelJoined, 14, 200, self.PISCES, HANDLE))
        self.assertEqual(st.ship["vehicle_id"], "1")
        self.assertIsNone(st.vehicles["3"]["name"])

    def test_a_retrieved_ship_of_another_model_never_takes_the_name(self):
        # N8: the Golem and the Liberator retrieved, the Pisces boarded (the guess: the Liberator),
        # then the Golem's seat exit with its channel notice missing.
        st = run(at(E.ShipRetrieved, 10, 10, "3", "XL Hangar"),
                 at(E.ShipRetrieved, 11, 20, "2", "XL Hangar"),
                 at(E.ChannelJoined, 12, 40, self.PISCES, HANDLE),
                 at(E.SeatLeft, 13, 100, "DRAK_Golem", "3"))
        self.assertIsNone(st.vehicles["3"]["name"])
        self.assertEqual((st.ship["name"], st.ship["vehicle_id"]), ("Drake Golem", "3"))
        # Nor one the name fits by its words, of another model than the one boarded under it (a
        # plain Titan for the Titan Renegade): the record is read by the line's class, as on main.
        ren = "Aegis Avenger Titan Renegade"
        st = run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.ChannelJoined, 11, 20, ren, HANDLE),
                 at(E.SeatLeft, 12, 30, "AEGS_Avenger_Titan_Renegade", "1"),
                 at(E.ChannelLeft, 13, 35, ren, HANDLE),
                 at(E.ShipRetrieved, 20, 1000, "2", "XL Hangar"),
                 at(E.ChannelJoined, 21, 1040, ren, HANDLE),
                 at(E.SeatLeft, 22, 1100, "AEGS_Avenger_Titan", "2"))
        self.assertIsNone(st.vehicles["2"]["name"])
        self.assertEqual(st.ship["name"], "Aegis Avenger Titan")

    def test_a_line_after_the_channel_was_left_is_a_ship_aboard(self):
        # N9: the Pisces's channel left, then a line from a Pisces retrieved under a new id with no
        # channel notice: the user is aboard that ship (as on main), not left with the record.
        st = run(*self.claimed()[:5], at(E.QuantumTarget, 21, 1050, "ANVL_C8R_Pisces", "2", "LOC_A"))
        self.assertEqual((st.ship["vehicle_id"], st.ship["aboard"]), ("2", True))

    def test_the_old_id_flying_again_takes_the_record_back(self):
        # After the carry-over the first id flies again (the loss was not one): the record goes
        # back to it, still the ship boarded at the join (both ids carry the name).
        st = run(*self.claimed(),
                 at(E.SeatLeft, 22, 1100, "ANVL_C8R_Pisces", "2"),
                 at(E.ChannelLeft, 23, 1105, self.PISCES, HANDLE),
                 at(E.ChannelJoined, 24, 1200, self.PISCES, HANDLE),            # tied to "2"
                 at(E.SeatLeft, 25, 1300, "ANVL_C8R_Pisces", "1"))
        self.assertEqual((st.ship["vehicle_id"], st.ship["t"]), ("1", 1200.0))
        self.assertEqual(st.ship_left["name"], self.PISCES)

    def test_a_ship_read_from_its_lines_alone_gives_no_vehicle_a_name(self):
        # No channel notice at all: the record is named by the game's name of its class (plan T442
        # R7: "Anvil C8R Pisces Rescue", the class's words "Anvil C8R Pisces" until then), and that
        # is no name for a vehicle to carry (only a channel names one).
        st = run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.SeatLeft, 11, 30, "ANVL_C8R_Pisces", "1"),
                 at(E.ShipRetrieved, 12, 1000, "2", "XL Hangar"),
                 at(E.SeatLeft, 13, 1100, "ANVL_C8R_Pisces", "2"))
        self.assertEqual((st.ship["name"], st.ship["vehicle_id"]), ("Anvil C8R Pisces Rescue", "2"))
        self.assertEqual((st.vehicles["1"]["name"], st.vehicles["2"]["name"]), (None, None))

    def test_the_class_s_own_name_counts_however_it_is_spaced(self):
        # ships.json writes "RSI Aurora Mk I  LX" with two spaces [game]; the claimed-again ship
        # keeps a channel name spelled with one (how the channel writes it is not seen).
        lx = "RSI Aurora Mk I LX"
        st = run(at(E.ShipRetrieved, 10, 10, "1", "XL Hangar"),
                 at(E.ChannelJoined, 11, 20, lx, HANDLE),
                 at(E.SeatLeft, 12, 30, "RSI_Aurora_GS_LX", "1"),
                 at(E.ChannelLeft, 13, 35, lx, HANDLE),
                 at(E.ShipRetrieved, 20, 1000, "2", "XL Hangar"),
                 at(E.ChannelJoined, 21, 1040, lx, HANDLE),
                 at(E.SeatLeft, 22, 1100, "RSI_Aurora_GS_LX", "2"))
        self.assertEqual((st.ship["name"], st.ship["vehicle_id"]), (lx, "2"))
        self.assertEqual(st.vehicles["2"]["name"], lx)


class QueueTest(unittest.TestCase):
    def test_queue_closes_on_respawn_menu_disconnect_and_quit(self):
        q = at(E.HangarQueue, 10, 10, 2, 100.0)
        enders = [[at(E.Incapacitated, 11, 20), at(E.Spawned, 12, 40)],
                  [at(E.FrontEnd, 11, 20, "OnLobbyPostGameUnload")],
                  [at(E.Disconnected, 11, 20, 30016, "Remote Disconnect - Player requested disconnect", False)],
                  [at(E.Quit, 11, 20, 30016, "Quit via console command")]]
        for end in enders:
            st = run(q, *end)
            self.assertIsNone(st.hangar["queue"], end[-1].kind)
            self.assertFalse(clock_facts(st, 10 + 1000)["hangar_stuck"], end[-1].kind)
            self.assertEqual(st.hangar["waits"][-1]["ready"], None)


class HealthTest(unittest.TestCase):
    def test_a_medical_bed_ends_a_downing(self):
        st = run(at(E.Incapacitated, 10, 10), at(E.MedicalBed, 11, 60))
        self.assertEqual(st.health["status"], "ok")
        st2 = build_state([*_head(), at(E.Incapacitated, 10, 10), at(E.MedicalBed, 11, 60),
                           at(E.Quit, 12, 90, 30016, "Quit via console command")])
        self.assertEqual(st2.deaths, [])
        self.assertEqual(len(st2.recoveries), 1)

    def test_a_respawn_soon_after_the_bed_is_still_a_death(self):
        st = run(at(E.Incapacitated, 10, 10), at(E.MedicalBed, 11, 24), at(E.Spawned, 12, 33))
        self.assertEqual(len(st.deaths), 1)

    def test_a_respawn_keeps_the_place_logged_just_before_it(self):
        st = run(at(E.InventoryLocation, 5, 5, "0", "500", "0", "500"),
                 at(E.LocationInventory, 6, 5.1, "Stanton4_NewBabbage"),
                 at(E.Incapacitated, 10, 100),
                 at(E.InventoryLocation, 11, 130, "0", "500", "0", "777"),   # the hospital, ms before
                 at(E.Spawned, 12, 130.004),
                 at(E.LocationInventory, 13, 131, "Stanton4_NewBabbage"))
        self.assertEqual(st.location["code"], "Stanton4_NewBabbage")
        arrivals = [x for x in st.feed if x["text"].startswith("At ")]
        self.assertEqual(len(arrivals), 1)                    # not "At New Babbage" twice

    def test_moving_inside_a_place_is_not_leaving_it(self):
        st = run(at(E.InventoryLocation, 5, 5, "0", "500", "0", "500"),
                 at(E.LocationInventory, 6, 5.1, "Stanton4_NewBabbage"),
                 at(E.InventoryLocation, 7, 50, "500", "500", "500", "777"),
                 at(E.InventoryLocation, 8, 60, "500", "500", "777", "500"))
        self.assertEqual([x["text"] for x in st.feed if "Babbage" in x["text"]], ["At Stanton4_NewBabbage"])
        st = run(at(E.InventoryLocation, 5, 5, "0", "500", "0", "500"),
                 at(E.LocationInventory, 6, 5.1, "Stanton4_NewBabbage"),
                 at(E.InventoryLocation, 7, 50, "500", "0", "500", "900"))
        self.assertTrue(st.location["left"])


class EndTimeTest(unittest.TestCase):
    def test_no_quit_line_ends_at_the_last_line(self):
        data = lib.sample_bytes("run_a.log")
        cut = data.index(b"<2026-11-27T00:22:07")          # after the refinery notice
        tail = b"<2026-11-27T00:30:00.000Z> [Notice] <Nothing of interest> just a line [Team_X]\r\n"
        mem = lib.MemoryLog(data[:cut] + tail)
        r = pipeline.LogReader("x.log", lib.NAMES, opener=mem.opener)
        r.poll()
        r.finish()
        sm = r.summary(complete=True)
        self.assertEqual(sm["ended"]["t"], "2026-11-27T00:30:00.000Z")
        self.assertEqual(sm["end"], "2026-11-27T00:30:00.000Z")


class FeedIdTest(unittest.TestCase):
    def test_ids_are_unique_and_stable(self):
        a = pipeline.read_whole(lib.sample_path("courier.log"), lib.NAMES)
        b = pipeline.read_whole(lib.sample_path("courier.log"), lib.NAMES)
        ids = [x["id"] for x in a.all_lines]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [x["id"] for x in b.all_lines])

    def test_a_changed_line_comes_out_again_with_its_id(self):
        data = lib.sample_bytes("run_a.log")
        target = data.index(b"<2026-11-26T23:19:04.767Z> [Notice] <Player Selected")
        route = data.index(b"<2026-11-26T23:19:04.767Z> [Notice] <Calculate Route>")
        mem = lib.MemoryLog(data[:route])
        r = pipeline.LogReader("x.log", lib.NAMES, opener=mem.opener)
        r.poll()
        first = [x for x in r.take_lines() if x["kind"] == "quantum_target"]
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["id"], "%d.0" % target)
        mem.data.extend(data[route:data.index(b"\n", data.index(b"fuel estimate", route)) + 1])
        r.poll()
        again = [x for x in r.take_lines() if x["kind"] == "quantum_target"]
        self.assertEqual([x["id"] for x in again], [first[0]["id"]])
        self.assertIn("fuel estimate 153,453", again[0]["text"])
        self.assertGreater(again[0]["rev"], 0)

    def test_recovery_line_has_its_own_id(self):
        st = State()
        lines = []
        for ev in [*_head(), at(E.Incapacitated, 10, 10), at(E.ShopBuy, 11, 100, "shop", "thing", 5.0, 1)]:
            lines += st.apply(ev)
        ids = [x["id"] for x in lines]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([x["kind"] for x in lines[-2:]], ["recovered", "shop_buy"])


class OtherPlayersTest(unittest.TestCase):
    def test_other_players_names_never_leave_the_state(self):
        st = run(at(E.VehicleDestroyed, 10, 10, "AEGS_Gladius", "5", "77", "Combat", 0, 2, "Zed_Invented", "88"),
                 at(E.ContractAccepted, 11, 20, "Bounty on Zed_Invented", "e0000001-0000-4000-8000-000000000001"),
                 at(E.ObjectiveNew, 12, 20, "Find zed_invented near Lyria", "e0000001-0000-4000-8000-000000000001", None))
        public = json.dumps(st.to_dict())
        self.assertNotIn("Zed_Invented", public)
        self.assertNotIn("zed_invented", public)
        self.assertIn("Bounty on another player", public)
        summary = json.dumps(build_summary(st, complete=True))
        self.assertNotIn("Zed_Invented", summary)
        self.assertIn("Bounty on another player", summary)
        self.assertIn("Zed_Invented", json.dumps(st.to_dict(private=True)))   # memory only

    def test_another_players_channel_and_ejection_are_not_the_users(self):
        st = run(at(E.ChannelJoined, 10, 10, "Drake Cutlass Black", "OtherPilot"),
                 at(E.ThrownOut, 11, 20, "OtherPilot", "DRAK_Cutlass_Black", "5"))
        self.assertFalse(st.ship["own"])
        self.assertEqual(st.health["status"], "ok")
        self.assertIsNone(st._incident)
        self.assertNotIn("Boarded", " ".join(x["text"] for x in st.feed))

    def test_another_players_ship_destroyed_is_not_the_users(self):
        st = run(at(E.VehicleDestroyed, 10, 10, "AEGS_Gladius", "5", "77", "Combat", 0, 2, HANDLE, "1"))
        self.assertEqual(st.ships_lost, [])


class NoClockTest(unittest.TestCase):
    """The state, the events and the records never read the clock (BUILD-HISTORY §7), by any route."""

    FORBIDDEN = {("time", "time"), ("time", "monotonic"), ("time", "perf_counter"),
                 ("datetime", "now"), ("datetime", "utcnow"), ("datetime", "today"), ("date", "today")}

    def test_no_clock_calls_in_the_source(self):
        # Stage 3's modules too: the views, rules, alerts and timers take "now" as an argument.
        for name in ("records.py", "events.py", "state.py", "summary.py", "words.py", "names.py",
                     "refdata.py", "plan.py", "rules.py", "alerts.py", "views.py", "board.py"):
            tree = ast.parse((lib.DASHBOARD / "scdash" / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    obj = node.func.value
                    base = obj.attr if isinstance(obj, ast.Attribute) else getattr(obj, "id", None)
                    self.assertNotIn((base, node.func.attr), self.FORBIDDEN, "%s line %d" % (name, node.lineno))
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    mod = getattr(node, "module", None) or ""
                    names = {a.name for a in node.names}
                    self.assertFalse(mod == "time" and names & {"time", "monotonic", "perf_counter"},
                                     "%s imports a clock" % name)
                    self.assertFalse(mod == "datetime" and name not in ("summary.py", "words.py") and names & {"datetime", "date"},
                                     "%s imports datetime" % name)


class MinedTest(unittest.TestCase):
    """PLAN T277 §4.9 and NP-R34 (stage PR): `state.mined_t` is the event time of the session's first
    mining evidence, of two kinds, and never moves; None in a session with neither; reset at a
    session's start; in `to_dict`. Only the Golem has the job "mining" in the ship table today."""

    def test_aboard_the_users_own_mining_ship_sets_it_at_that_event(self):
        st = run(at(E.ChannelJoined, 10, 10, "Drake Golem", HANDLE))
        self.assertEqual(st.mined_t, 10.0)
        self.assertEqual(st.to_dict()["mined_t"], "1970-01-01T00:00:10.000Z")

    def test_a_seat_left_line_naming_a_mining_class_sets_it_with_no_channel_line(self):
        st = run(at(E.SeatLeft, 10, 20, "DRAK_Golem", "5"))
        self.assertEqual(st.mined_t, 20.0)

    def test_the_seat_left_line_is_evidence_by_itself_whatever_the_record_becomes(self):
        """The second kind stands on the line's class alone: with the ship record left untouched by
        the line (`_ship_seen` stubbed out), the line still sets it, and a line of another class does not."""
        with mock.patch.object(State, "_ship_seen"):
            self.assertIsNone(run(at(E.SeatLeft, 10, 20, "ANVL_Liberator", "2")).mined_t)
            st = run(at(E.SeatLeft, 10, 20, "DRAK_Golem", "5"))
        self.assertIsNone(st.ship, "no record was made from the line")
        self.assertEqual(st.mined_t, 20.0)

    def test_the_seat_left_line_counts_even_when_the_record_is_not_the_users_own(self):
        st = run(at(E.ChannelJoined, 10, 10, "Anvil Liberator", "Someone_Else"),
                 at(E.SeatLeft, 11, 30, "DRAK_Golem", "5"))
        self.assertEqual(st.mined_t, 30.0)

    def test_a_later_piece_of_evidence_does_not_move_it(self):
        st = run(at(E.ChannelJoined, 10, 10, "Drake Golem", HANDLE),
                 at(E.SeatLeft, 11, 50, "DRAK_Golem", "5"),
                 at(E.ChannelLeft, 12, 60, "Drake Golem", HANDLE),
                 at(E.ChannelJoined, 13, 400, "Drake Golem", HANDLE),
                 at(E.SeatLeft, 14, 500, "DRAK_Golem", "5"))
        self.assertEqual(st.mined_t, 10.0)

    def test_none_with_neither_kind_another_players_golem_and_a_ship_with_another_job(self):
        st = run(at(E.ChannelJoined, 10, 10, "Anvil Liberator", HANDLE),
                 at(E.SeatLeft, 11, 20, "ANVL_Liberator", "2"),
                 at(E.ChannelLeft, 12, 30, "Anvil Liberator", HANDLE),
                 at(E.ChannelJoined, 13, 40, "Drake Golem", "Someone_Else"),
                 at(E.ChannelJoined, 14, 50, "Gatac Hyun", HANDLE))
        self.assertIsNone(st.mined_t, "another player's Golem, the Liberator and the Hyun (no job) are no evidence")
        self.assertIsNone(st.to_dict()["mined_t"])

    def test_a_golem_left_before_the_event_is_no_evidence_at_it(self):
        """Aboard is the record's own state at the event: a Golem record the user has left counts no
        more (an event after the channel was left does not set it)."""
        st = run(at(E.ChannelJoined, 10, 10, "Anvil Liberator", HANDLE))
        self.assertIsNone(st.mined_t)
        st.ship.update(name="Drake Golem", aboard=False)          # a left Golem record
        st.apply(at(E.GameVersion, 11, 20, "4.10"))
        self.assertIsNone(st.mined_t)

    def test_reset_at_a_sessions_start(self):
        st = run(at(E.ChannelJoined, 10, 10, "Drake Golem", HANDLE))
        self.assertIsNotNone(st.mined_t)
        st.apply(E.SessionStart("s2", 0, 100.0, "s2", None, None))
        self.assertIsNone(st.mined_t)
        self.assertIsNone(st.to_dict()["mined_t"])


def _head():
    return [E.SessionStart(S, 0, 0.0, S, None, None), E.Login(S, 1, 1.0, HANDLE),
            E.JoinServer(S, 2, 2.0, "x"), E.Spawned(S, 3, 3.0)]


if __name__ == "__main__":
    unittest.main()
