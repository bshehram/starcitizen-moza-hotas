"""Where the player is on a planet laid out in one file (Nyx I, 5.0), and what the Mining view says there (T1074).

The log lines are invented, in the real lines' shape [seen, three flights of Dec 18 and 19, 2026]; the places, the
planet's number and the ground are the committed tables'. Run:
    python -m unittest discover -s dashboard/tests -p "test_surface.py"
"""
import datetime
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from scdash import rules, views  # noqa: E402
from scdash.events import EventParser  # noqa: E402
from scdash.names import LocationNames  # noqa: E402
from scdash.refdata import RefData  # noqa: E402
from scdash.state import State  # noqa: E402

LOCATIONS = HERE.parent / "reference" / "locations.json"
NAMES, REF = LocationNames.load(LOCATIONS), RefData()
PLANET, SYSTEM, LEVSKI = "2452734346", "2627827560", "3723364946"
REGION, TOWN, SITE = "111111111", "222222222", "333333333"
ROCKY = "cluster_ht_a_habitation_l_004_farming (Rocky Hold)"
FAR = "cluster_ht_a_agriculture_l_002_hq_grass (Last Junction)"
SHIP = "[ItemNavigation][CL][100] | NOT AUTH | DRAK_Golem_Teach_200000000001[200000000001]|CSCItemNavigation::"


def named_sites(town):
    return sorted(k for k, e in NAMES.table.items() if e.get("kind") == "outpost" and e.get("town") == town)


class Log:
    """Lines at whole seconds from 10:00 UTC, through the real parser, into one state."""

    def __init__(self):
        self.state, self.parser, self.offset, self.out = State(names=NAMES, ref=REF), EventParser(), 0, []
        self.line(0, 'BackupNameAttachment=" Build(1) 19 Dec 26 (02 00 00)"  -- used by backup system')
        self.line(1, "[Notice] <Join PU> address[0.0.0.0] port[1] shard[x] locationId[1] [Team_X]")
        self.line(2, "[Notice] <Planet CPU Maps Loaded> Planet 'nyx1' (entity 900000000001) CPU maps: splat 4096x2048 [T]")
        self.line(3, "[CSessionManager::OnClientSpawned] Spawned!")

    def line(self, t, text):
        at = datetime.datetime(2026, 12, 19, 10) + datetime.timedelta(seconds=t)
        raw = ("<%s.000Z> %s" % (at.strftime("%Y-%m-%dT%H:%M:%S"), text)).encode("utf-8")
        self.parser.lines([raw], [self.offset])
        self.offset += len(raw) + 2
        for ev in self.parser.take():
            self.out += [x["text"] for x in self.state.apply(ev)]

    def move(self, t, landing, location=None):
        self.line(t, "[Notice] <Update Inventory Location> Player [someone] is changing location. Landing [5] -> [%s]. "
                     "Location [6] -> [%s]. Pending [0] [Team_X]" % (landing, location or landing))

    def load(self, t, *sites):
        for s in sites:
            self.line(t, "[Notice] <InitializeSlotMetadata_Success> Harvestable Slot Host [%s][200000000009] has "
                         "sucessfully found metadata for [45] slots. [Team_X][Harvestable]" % s)

    def fly(self):
        self.line(10, "[Notice] <Player Selected Quantum Target - Local> %sOnPlayerSelectedQuantumTarget|Player has "
                      "selected point 900000000001 as their destination, routing locally [Team_X]" % SHIP)
        self.line(60, "[Notice] <Quantum Drive Arrived - Arrived at Final Destination> %sOnQuantumDriveArrived|Quantum "
                      "Drive has arrived at final destination [Team_X]" % SHIP)
        self.move(61, "0", PLANET)

    def down(self):
        self.fly()
        self.load(120, *(named_sites("Rocky Hold")[:8] + named_sites("Last Junction")[:2]))
        self.move(125, REGION)
        self.move(300, TOWN)

    def code(self):
        loc = self.state.location
        return (loc["code"], loc["left"] is None) if loc else None


class WhereOnThePlanet(unittest.TestCase):
    def test_the_target_is_the_planet_by_its_number(self):
        log = Log()
        self.assertIsNone(log.state.location)                    # the planet's own line at sign-in is no arrival
        log.fly()
        self.assertIn("Quantum target: Nyx I", log.out)
        self.assertIn("Arrived at Nyx I", log.out)
        self.assertEqual(log.state.quantum["target"], "nyx1")
        self.assertNotIn("900000000001", json.dumps(log.state.to_dict()["quantum"]))

    def test_down_to_the_town_into_a_site_and_away(self):
        log = Log()
        log.down()
        self.assertEqual(log.code(), (ROCKY, True))
        self.assertEqual(log.out[-2:], ["In Eastern Expanse, Nyx I", "Near Rocky Hold, Eastern Expanse"])
        log.move(310, SITE)
        self.assertTrue(log.state.ground_now()["site"])
        self.assertEqual(log.code(), (ROCKY, True))
        log.move(320, TOWN)
        self.assertFalse(log.state.ground_now()["site"])
        log.move(330, REGION)
        self.assertEqual(NAMES.name(log.code()[0]), "Eastern Expanse")
        log.move(340, "0", SYSTEM)
        self.assertFalse(log.code()[1])
        self.assertIsNone(log.state.ground_now())
        self.assertEqual(log.out[-1], "Left Nyx I")

    def test_no_town_is_named_without_evidence(self):
        log = Log()
        log.fly()
        log.move(125, REGION)
        log.move(300, TOWN)
        self.assertEqual(log.code()[0], "nyx1")
        log.load(301, *(named_sites("Rocky Hold")[:3] + named_sites("Last Junction")[:3]))
        self.assertEqual(NAMES.name(log.code()[0]), "Eastern Expanse")           # the region is sure, the town is not

    def test_the_ground_close_by_settles_the_town(self):
        log = Log()
        log.down()
        plots = NAMES.unnamed[FAR]["sites"]
        log.load(310, plots[0])
        self.assertEqual(log.code()[0], FAR)
        self.assertEqual(log.state._ground_ids[TOWN], FAR)

    def test_another_town_is_not_taken_for_the_last_one(self):
        log = Log()
        log.down()
        log.move(330, REGION)
        log.move(600, "444444444")                               # a town not seen before, nothing of its own loaded yet
        self.assertEqual(NAMES.name(log.code()[0]), "Eastern Expanse")
        log.line(601, "CSCActorResultStateLadder::Enter ladder 1 is not a valid entity for player entity V2_X_2 in zone %s" % FAR)
        self.assertEqual(log.code()[0], FAR)
        log.move(700, REGION)
        log.move(800, TOWN)                                      # back: the number is known by now
        self.assertEqual(log.code()[0], ROCKY)

    def test_what_loads_never_moves_the_user(self):
        log = Log()
        log.load(5, *named_sites("Rocky Hold")[:8])
        self.assertIsNone(log.state.location)
        self.assertIsNone(log.state.surface)
        log.move(6, LEVSKI)
        self.assertIsNone(log.state.surface)


class MiningThere(unittest.TestCase):
    def model(self, log):
        st = log.state
        return views.mining_view(views.Ctx(st, None, rules.Facts(st, None, True), st.session["last_t"]))

    def test_the_ground_of_the_town(self):
        log = Log()
        log.down()
        m = self.model(log)
        self.assertEqual(m["where"], "Rocky Hold, Eastern Expanse, Nyx I")
        rows = {r["ground"]: r for r in m["ground"]["rows"]}
        self.assertEqual(rows["arid ground"]["share"], "87%")
        self.assertEqual([o["name"] for o in rows["arid ground"]["ores"]], ["Aluminum", "Copper"])
        text = {o["name"]: o["tier_text"] for o in m["ores"]}
        self.assertTrue(text["Copper"].endswith("arid ground, 87% near Rocky Hold"), text["Copper"])
        self.assertTrue(text["Torite"].endswith("no granite 1 ground near Rocky Hold"), text["Torite"])
        names = [o["name"] for o in m["ores"]]
        self.assertLess(names.index("Copper"), names.index("Torite"))         # what stands here comes first

    def test_over_the_planet_the_towns_to_go_to(self):
        log = Log()
        log.fly()
        m = self.model(log)
        self.assertIsNone(m["ground"])
        text = next(o["tier_text"] for o in m["ores"] if o["name"] == "Copper")
        self.assertIn("arid ground: Planters Claim (Amity Gables, Green Ward", text)


if __name__ == "__main__":
    unittest.main()
