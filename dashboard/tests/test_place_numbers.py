"""Every landing named at once, by the number the log gives it, and a quantum target given as a number named by the
log's own lines (T1080).

The log lines are invented, in the real lines' shape [seen, the 121 logs of Nov 27 to Dec 19, 2026]; the places and their
numbers are the committed table's. Run:
    python -m unittest discover -s dashboard/tests -p "test_place_numbers.py"
"""
import datetime
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "reference"))

import scdash_testlib as lib  # noqa: E402,F401  (the browser tripwire)
from scdash import rules, views  # noqa: E402
from scdash.events import EventParser  # noqa: E402
from scdash.names import AT_KINDS, LocationNames  # noqa: E402
from scdash.refdata import RefData  # noqa: E402
from scdash.state import State  # noqa: E402

NAMES, REF = LocationNames.load(HERE.parent / "reference" / "locations.json"), RefData()
# the number of each place, its code and its kind: the numbers stand beside these codes in the logs [seen]
LEVSKI, BABBAGE, ARC_L1 = "3723364946", "3170699229", "979247948"
PLACES = ((BABBAGE, "Stanton4_NewBabbage", "landing zone"), (LEVSKI, "Nyx_Levski", "landing zone"),
          (ARC_L1, "RR_ARC_L1", "station"), ("3531251586", "RR_P5_L2", "station"),
          ("3335971174", "RR_JP_StantonMagnus", "gateway"), ("3978634644", "RR_JP_NyxPyro", "gateway"),
          ("3549512226", "Pyro4_Outpost_col_m_trdpst_otlw_001", "outpost"),
          ("1180994372", "Stanton3b_JunkSite_SamsonSonsSalvageCenter", "outpost"))
MOON, SPACE, NYX, NYX_I = "2239851768", "1902223495", "2627827560", "2452734346"      # Cellin, Stanton, Nyx, Nyx I
KAREAH, RAB_ECHO = "4028075238", "439683525"
REGION, OTHER_REGION, TOWN = "111111111", "444444444", "222222222"
HUB = "location_ht_a_surveyance_m_hubremote_002 (Burchard's Main Site)"
CALL = "[ItemNavigation][CL][100] | NOT AUTH | DRAK_Golem_Teach_200000000001[200000000001]|CSCItemNavigation::"


class Log:
    """Lines at whole seconds from 10:00 UTC, through the real parser, into one state; the feed's lines in `out`."""

    def __init__(self, names=NAMES, world=True):
        self.state, self.parser, self.offset, self.out = State(names=names, ref=REF), EventParser(), 0, []
        self.line(0, 'BackupNameAttachment=" Build(1) 19 Dec 26 (02 00 00)"  -- used by backup system')
        self.line(1, "[Notice] <Join PU> address[0.0.0.0] port[1] shard[x] locationId[1] [Team_X]")
        if world:
            self.move(2, "0", SPACE)
            self.enter(3)

    def line(self, t, text):
        at = datetime.datetime(2026, 12, 19, 10) + datetime.timedelta(seconds=t)
        raw = ("<%s.000Z> %s" % (at.strftime("%Y-%m-%dT%H:%M:%S"), text)).encode("utf-8")
        self.parser.lines([raw], [self.offset])
        self.offset += len(raw) + 2
        new = []
        for ev in self.parser.take():
            new += [x["text"] for x in self.state.apply(ev)]
        self.out += new
        return new

    def enter(self, t):
        return self.line(t, "[CSessionManager::OnClientSpawned] Spawned!")

    def move(self, t, landing, location=None):
        return self.line(t, "[Notice] <Update Inventory Location> Player [someone] is changing location. Landing [5] -> "
                            "[%s]. Location [6] -> [%s]. Pending [0] [Team_X]" % (landing, location or landing))

    def storage(self, t, code):
        return self.line(t, "[Notice] <RequestLocationInventory> Player[someone] requested inventory for "
                            "Location[%s] [Team_X]" % code)

    def target(self, t, code):
        return self.line(t, "[Notice] <Player Selected Quantum Target - Local> %sOnPlayerSelectedQuantumTarget|Player has "
                            "selected point %s as their destination, routing locally [Team_X]" % (CALL, code))

    def arrive(self, t):
        return self.line(t, "[Notice] <Quantum Drive Arrived - Arrived at Final Destination> %sOnQuantumDriveArrived|"
                            "Quantum Drive has arrived at final destination [Team_X]" % CALL)

    def host(self, t, name, number):
        return self.line(t, "[Notice] <InitializeSlotMetadata_Success> Harvestable Slot Host [%s][%s] has sucessfully "
                            "found metadata for [82] slots. [Team_X][Harvestable]" % (name, number))

    def zone(self, t, name, number):
        return self.line(t, "[Notice] <CEntity::OnOwnerRemoved - unblock removal> Moving zone hosted child id = 7 name = x_7 "
                            "to unblock removal of parent id = 8 name = y into zone host id = %s name = %s [Team_X]"
                         % (number, name))

    def planet(self, t, name="nyx1", number="900000000001"):
        return self.line(t, "[Notice] <Planet CPU Maps Loaded> Planet '%s' (entity %s) CPU maps: x [T]" % (name, number))

    def seat_left(self, t):
        return self.line(t, "[Notice] <Vehicle Control Flow> CVehicleMovementBase::ClearDriver: Local client node "
                            "[900000000013] releasing control token for 'DRAK_Golem_Teach_200000000001' [200000000001] [Team_X]")

    @property
    def at(self):
        loc = self.state.location
        return None if loc is None or loc["left"] is not None else (NAMES.name(loc["code"]), loc["docked"])


class TheNumbers(unittest.TestCase):
    """The generator's part: one number per star-map place."""

    def test_each_record_has_its_number_and_a_clash_names_neither(self):
        import build_reference as br
        guids = {"Nyx_Levski": "468d4102-a210-47b5-8bc3-084f791a173c", "A": "g1", "B": "g2", "C": "g3"}
        real, made = br.location_id, {"g1": 7, "g2": 8, "g3": 7}
        with mock.patch.object(br, "location_id", side_effect=lambda g: made.get(g) or real(g)):
            self.assertEqual(br.log_numbers(guids), {"Nyx_Levski": int(LEVSKI), "B": 8})

    def test_the_stars_maps_codes_get_it_and_no_other_key(self):
        import build_reference as br
        entries = {k: {"name": "x"} for k in ("Nyx1", "nyx1", "LOC_RR_S3_L1", "Nyx I")}
        entries["NYX1"] = {"name": "x", "local": [1, 2, 3]}                          # a site of a planet's own file
        br.put_log_numbers(entries, {"Nyx1": 5})
        self.assertEqual({k for k, e in entries.items() if e.get("log_id") == 5}, {"Nyx1", "nyx1"})

    def test_the_table(self):
        of = {}
        for code, e in NAMES.table.items():
            if "log_id" in e:
                of.setdefault(e["log_id"], set()).add(e["place"])
                self.assertNotIn("local", e)
        self.assertEqual([n for n, places in of.items() if len(places) != 1], [])
        self.assertGreater(len(of), 1500)
        for system in ("Stanton", "Pyro", "Nyx"):
            for kind in ("station", "landing zone", "gateway", "outpost"):
                # the star map's own records of the kind: every one of them has its number
                rows = [e for e in NAMES.table.values() if (e["kind"], e["system"]) == (kind, system) and "local" not in e]
                have = {e["place"] for e in rows if "log_id" in e}
                self.assertEqual(sorted({e["place"] for e in rows if e.get("place")} - have), [], (system, kind))

    def test_the_numbers_of_the_logs(self):
        for number, code, kind in PLACES:
            self.assertEqual((NAMES.place_at(number), NAMES.entry(code)["kind"]), (code, kind))
        for number in (MOON, SPACE, NYX, NYX_I, "308027484", REGION, "0", None):
            self.assertIsNone(NAMES.place_at(number), number)
        self.assertEqual((NAMES.planet_of(NYX_I), NAMES.planet_of("308027484"), NAMES.planet_of(LEVSKI)), ("nyx1", None, None))

    def test_two_places_on_one_number_name_neither(self):
        e = {"kind": "station", "log_id": 5}
        names = LocationNames({"A": dict(e, place="a"), "B": dict(e, place="b"), "C": dict(e, place="c", log_id=6),
                               "c": dict(e, place="c", log_id=6)})
        self.assertEqual((names.by_number("5"), names.place_at(5), names.by_number(6), names.place_at("6")),
                         ((), None, ("C", "c"), "C"))


class TheLanding(unittest.TestCase):
    def test_every_kind_of_place_is_named_by_the_line_alone(self):
        for number, code, _kind in PLACES:
            log = Log()
            self.assertEqual(log.move(100, number), ["At %s" % NAMES.name(code)])
            self.assertEqual(log.at, (NAMES.name(code), True))
            self.assertEqual(log.state.stay["docked_t"], log.state.location["t"])     # a landing made in play
            self.assertEqual(log.storage(500, code), [])                              # the code later says nothing new
            self.assertEqual(log.move(600, "0", SPACE), ["Left %s" % NAMES.name(code)])
            self.assertIsNone(log.at)
            self.assertIsNone(log.state.stay)

    def test_a_number_the_table_does_not_know_names_nothing(self):
        log = Log()
        for number in (REGION, MOON, SPACE):
            self.assertEqual((log.move(100, number), log.at), ([], None), number)
        self.assertEqual((log.move(110, "0", MOON), log.at), ([], None))               # over a moon: no place there
        self.assertEqual(log.move(120, REGION), [])
        self.assertEqual(log.storage(121, "Nyx_Levski"), ["At Levski"])                # its code names it, as before

    def test_at_sign_in_it_is_here_and_no_arrival(self):
        log = Log(world=False)
        self.assertEqual(log.move(2, LEVSKI), ["At Levski"])
        self.assertEqual((log.at, log.state.session["game"]), (("Levski", True), "menu"))
        log.enter(3)
        log.storage(20, "Nyx_Levski")
        self.assertEqual((log.at, log.state.stay["docked_t"]), (("Levski", True), None))
        self.assertEqual([p["code"] for p in log.state.places], ["Nyx_Levski"])

    def test_the_logs_own_code_for_a_landing_stands_first(self):
        log = Log()
        log.move(100, LEVSKI)
        log.storage(101, "RR_ARC_L1")
        self.assertEqual(log.at[0], NAMES.name("RR_ARC_L1"))
        log.move(200, "0", SPACE)
        self.assertEqual(log.move(300, LEVSKI), ["At %s" % NAMES.name("RR_ARC_L1")])

    def test_straight_from_one_landing_to_another(self):
        log = Log()
        log.move(100, "1547955914")                                                   # through the jump point
        self.assertEqual(log.move(160, "639835600"), ["At Stanton Gateway"])
        self.assertEqual(log.at, ("Stanton Gateway", True))

    def test_a_respawn_is_named_at_its_line(self):
        log = Log()
        log.move(50, ARC_L1)
        log.move(90, "0", SPACE)
        log.line(100, '[Notice] <SHUDEvent_OnNotification> Added notification "Incapacitated: While incapacitated, ask others '
                      'in your party to revive you." [18] to queue. New queue size: 1, MissionId: [0], ObjectiveId: [] [Team_X]')
        self.assertEqual(log.move(130, BABBAGE), ["At New Babbage"])
        self.assertIn("Respawned", log.enter(130))
        self.assertEqual((log.at, log.state.stay["docked_t"]), (("New Babbage", True), None))

    def test_the_drives_arrival_after_the_landing_line_leaves_it_docked(self):
        log = Log()
        log.target(50, "LOC_RR_S3_L1")
        self.assertEqual(log.move(100, ARC_L1), ["At %s" % NAMES.name("RR_ARC_L1")])
        self.assertEqual(log.arrive(100), ["Arrived at %s" % NAMES.name("RR_ARC_L1")])
        self.assertEqual(log.at, (NAMES.name("RR_ARC_L1"), True))
        self.assertIsNotNone(log.state.quantum["arrived"])
        self.assertEqual(log.move(200, "0", SPACE), ["Left %s" % NAMES.name("RR_ARC_L1")])

    def test_the_refinery_view_waits_for_the_seat(self):
        """The landing line comes in flight, minutes before the pads [seen]: no view for the place until a seat is left
        there."""
        self.assertTrue(REF.has_refinery("levski"))
        log = Log()
        log.seat_left(50)                                                             # mined out there
        self.assertIsNotNone(log.state.mined_t)
        view = lambda: rules.auto(log.state, None, True)[:2]                          # noqa: E731
        log.move(1000, LEVSKI)
        self.assertEqual((log.at, view()), (("Levski", True), ("else", "now")))
        log.seat_left(1180)
        self.assertEqual(view(), ("refinery_here", "refinery"))


class InsideAPlace(unittest.TestCase):
    """A place with no landing of its own: `Landing [0]`, its number as the Location."""

    def test_at_it_and_away(self):
        log = Log()
        self.assertEqual(log.move(100, "0", KAREAH), ["At Security Post Kareah"])
        self.assertEqual((log.at, log.state.stay["docked_t"]), (("Security Post Kareah", False), None))
        self.assertEqual(log.move(140, "0", KAREAH), [])
        self.assertEqual(log.move(150, "0", MOON), ["Left Security Post Kareah"])
        self.assertIsNone(log.at)
        self.assertIsNone(log.state.stay)

    def test_out_of_a_landing_into_one(self):
        log = Log()
        log.move(100, LEVSKI)
        self.assertEqual(log.move(200, "0", KAREAH), ["Left Levski", "At Security Post Kareah"])
        self.assertEqual(log.move(300, LEVSKI), ["At Levski"])

    def test_the_beacon_beside_it_comes_back(self):
        log = Log()
        log.target(50, "MISSION_QT_Quantum_Beacon_1")
        log.arrive(90)
        self.assertEqual(log.move(100, "0", RAB_ECHO), ["At RAB-ECHO"])
        self.assertEqual(log.move(200, "0", "3184339241"), ["Left RAB-ECHO"])
        self.assertEqual(log.at, ("Mission beacon", False))
        self.assertEqual(log.move(300, "0", SPACE), [])

    def test_the_place_the_drive_ended_at_stays(self):
        code = next(k for k, e in sorted(NAMES.table.items()) if e.get("place") == NAMES.place(NAMES.place_at(RAB_ECHO))
                    and "log_id" not in e and " " not in k)
        log = Log()
        log.target(50, code)
        log.arrive(90)
        self.assertEqual((log.move(100, "0", RAB_ECHO), log.move(200, "0", "3184339241")), ([], []))
        self.assertEqual(log.at, ("RAB-ECHO", False))


class ANumberForATarget(unittest.TestCase):
    """5.0 logs a quantum target as its entity's number alone where the star map has no code for it."""
    NUMBER = "900000000042"

    def test_named_before_the_target(self):
        for tell in (lambda log: log.host(10, HUB, self.NUMBER), lambda log: log.zone(10, HUB, self.NUMBER)):
            log = Log()
            tell(log)
            self.assertEqual(log.target(50, self.NUMBER), ["Quantum target: Burchard's Main Site"])
            self.assertEqual(log.arrive(90), ["Arrived at Burchard's Main Site"])
            self.assertEqual(log.at, ("Burchard's Main Site", False))

    def test_named_between_the_target_and_the_arrival(self):
        log = Log()
        self.assertEqual(log.target(50, self.NUMBER), ["Quantum target: an unnamed place"])
        self.assertEqual(log.host(80, HUB, self.NUMBER), ["Quantum target: Burchard's Main Site"])
        self.assertEqual(log.state.quantum["target"], HUB)
        self.assertEqual([x["rev"] for x in log.state.feed if x["kind"] == "quantum_target"], [1])
        self.assertEqual(log.arrive(90), ["Arrived at Burchard's Main Site"])            # the same travel, by its number

    def test_named_after_the_arrival(self):
        log = Log()
        log.target(50, self.NUMBER)
        self.assertEqual(log.arrive(90), ["Arrived at an unnamed place"])
        log.seat_left(95)
        self.assertEqual(log.host(99, HUB, self.NUMBER), ["Quantum target: Burchard's Main Site", "Arrived at Burchard's Main Site"])
        self.assertEqual(log.at, ("Burchard's Main Site", False))
        self.assertEqual(log.state.ground_now()["at"], HUB)
        out = log.state.to_dict()
        self.assertEqual({out["location"]["place"], out["stay"]["place"], out["quantum"]["target"]["place"], out["places"][-1]["place"]},
                         {"burchard-s-main-site"})
        self.assertEqual((log.state.ship_left["code"], log.state.vehicles["200000000001"]["last"]["at"]), (HUB, HUB))
        self.assertNotIn(self.NUMBER, str(out["places"]) + str(out["location"]) + str(out["jumps"]) + str(out["unmapped"]))

    def test_levski_and_the_planet(self):
        log = Log()
        log.zone(10, "levski_all-001", self.NUMBER)
        log.planet(11)
        self.assertEqual(log.target(50, self.NUMBER), ["Quantum target: Levski"])
        self.assertEqual(log.target(60, "900000000001"), ["Quantum target: Nyx I"])
        log.zone(70, "cluster_ht_a_surveyance_s_004_remote (Liar's Ford)", "900000000043")        # a town's own zone
        self.assertEqual(log.target(80, "900000000043"), ["Quantum target: Liar's Ford"])

    def test_what_is_never_learned(self):
        log = Log()
        log.host(10, "some_container_001", "900000000051")                              # no place in the table
        log.zone(11, "DRAK_Golem_900000000052", "900000000052")                         # a ship, by its own number
        log.host(12, "levski_all-001", "900000000053")                                  # two places on one number: neither
        log.host(13, HUB, "900000000053")
        log.line(14, "LOGGER: on (class X entity Y[1]) on gateway (Z [2]) on destination (Levski)[900000000054] on manager "
                     "(TransportManager)[3] [Team_X]")                                  # a lift's stop, not the place
        for n in "1234":
            self.assertEqual(log.target(50 + int(n), "90000000005" + n), ["Quantum target: an unnamed place"], n)

    def test_for_this_session_only(self):
        log = Log()
        log.host(10, HUB, self.NUMBER)
        log.line(20, 'BackupNameAttachment=" Build(1) 19 Dec 26 (03 00 00)"  -- used by backup system')
        self.assertEqual(log.state.entities, {})

    def test_the_memory_is_bounded(self):
        log = Log()
        with mock.patch("scdash.state.MAX_ENTITIES", 2):
            for k, name in enumerate(("levski_all-001", "nyx1", HUB)):
                log.host(10 + k, name, str(900000000061 + k))
        self.assertEqual(log.state.entities, {"900000000062": "nyx1", "900000000063": HUB})


class TheHubSite(unittest.TestCase):
    """The jump from orbit down to a town ends at its hub site, which the star map shows."""
    NUMBER = "900000000042"

    def down(self):
        log = Log()
        log.planet(10)
        log.move(20, "0", NYX_I)
        log.host(30, HUB, self.NUMBER)
        log.target(50, self.NUMBER)
        log.arrive(90)
        return log

    def sites(self, log, t, town):
        for k in sorted(k for k, e in NAMES.table.items() if e.get("town") == town)[:8]:
            log.host(t, k, "900000000099")

    def test_it_stands_in_its_region_until_they_leave_it(self):
        log = self.down()
        now = log.state.ground_now()
        self.assertEqual([NAMES.name(now[k]) for k in ("planet", "region", "town", "at")],
                         ["Nyx I", "Planters Claim", "Liar's Ford", "Burchard's Main Site"])
        self.assertEqual(log.move(130, REGION), [])                                      # its region's own number
        self.sites(log, 131, "Crystal Rock")                                             # names the region, not the place
        self.assertEqual((log.at, log.state._ground_ids), (("Burchard's Main Site", False),
                                                           {REGION: "sector_ht_a_desert_001 (Planters Claim)"}))
        self.assertEqual(log.state.to_dict()["surface"]["at"], "burchard-s-main-site")
        self.assertEqual(log.move(300, "0", NYX_I), ["Over Nyx I"])
        self.assertIsNone(log.state.ground_now()["at"])
        self.assertEqual(log.move(400, REGION), ["In Planters Claim, Nyx I"])            # back in it: where is not said

    def test_the_planets_number_right_after_the_arrival_changes_nothing(self):
        log = self.down()
        self.assertEqual((log.move(91, "0", NYX_I), log.at), ([], ("Burchard's Main Site", False)))

    def test_another_region_or_town_ends_it(self):
        log = self.down()
        self.sites(log, 100, "Rocky Hold")
        log.move(130, OTHER_REGION)
        self.assertEqual((log.at, log.state.ground_now()["at"]), (("Eastern Expanse", False), None))
        log = self.down()
        log.move(130, REGION)
        self.sites(log, 140, "Crystal Rock")
        log.move(150, TOWN)
        self.assertEqual((log.at, log.state.ground_now()["at"]), (("Crystal Rock", False), None))

    def test_straight_from_space(self):
        log = Log()
        log.host(30, HUB, self.NUMBER)
        log.target(50, self.NUMBER)
        log.arrive(90)
        self.assertEqual(log.state.ground_now()["planet"], "nyx1")
        self.assertEqual(log.move(200, "0", NYX), ["Left Nyx I"])
        self.assertIsNone(log.at)

    def test_now_says_the_maps_name_first(self):
        stream = {"name": "Nyx I", "system": "Nyx System", "law": None}
        ctx = types.SimpleNamespace(state=self.down().state, names=NAMES)
        got = views._where_on_ground(ctx, stream)
        self.assertEqual((got["name"], got["system"]), ("Burchard's Main Site", "Liar's Ford, Planters Claim, Nyx I"))


class TheKinds(unittest.TestCase):
    def test_every_kind_is_one_the_table_has(self):
        self.assertEqual(AT_KINDS - {e["kind"] for e in NAMES.table.values()}, set())


if __name__ == "__main__":
    unittest.main()
