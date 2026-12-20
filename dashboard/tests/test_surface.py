"""Where the player is on a planet laid out in one file (Nyx I, 5.0), and what the Mining view says there (T1074).

The log lines are invented, in the real lines' shape [seen, three flights of Dec 18 and 19, 2026]; the places, the
planet's number and the ground are the committed tables'. Run:
    python -m unittest discover -s dashboard/tests -p "test_surface.py"
"""
import datetime
import json
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import scdash_testlib as lib  # noqa: E402,F401  (the browser tripwire)
from scdash import bestspots, catalog, picks, rules, views  # noqa: E402
from scdash.events import EventParser  # noqa: E402
from scdash.names import NO_MAP_NAME, LocationNames, town_text  # noqa: E402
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
        self.assertEqual(log.out[-2:], ["In Eastern Expanse, Nyx I", "Near Baltz's Main Site (Rocky Hold), Eastern Expanse"])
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


def context(log, ores=()):
    """The views' context of a log, with `ores` picked."""
    st = log.state
    ctx = views.Ctx(st, None, rules.Facts(st, None, True), st.session["last_t"])
    ctx.picks = picks.block(ctx, dict(picks.empty(), ores=[{"ore": o, "min_quality": None} for o in ores],
                                      ores_at="2026-12-19T18:05:00.000Z" if ores else None))
    return ctx


class MiningThere(unittest.TestCase):
    def model(self, log, *ores):
        return views.mining_view(context(log, ores))

    def test_the_ground_of_the_town(self):
        log = Log()
        log.down()
        m = self.model(log)
        self.assertEqual(m["where"], "Near Baltz's Main Site, Rocky Hold, Eastern Expanse, Nyx I")       # T1081: the map's name first
        rows = {r["ground"]: r for r in m["ground"]["rows"]}
        self.assertEqual(rows["arid"]["share"], "87%")
        self.assertEqual([o["name"] for o in rows["arid"]["ores"]], ["Aluminum", "Copper"])
        text = {o["name"]: o["tier_text"] for o in m["ores"]}
        self.assertTrue(text["Copper"].endswith("arid ground, 87% near Baltz's Main Site (Rocky Hold)"), text["Copper"])
        self.assertTrue(text["Torite"].endswith("no granite 1 ground near Baltz's Main Site (Rocky Hold)"), text["Torite"])
        names = [o["name"] for o in m["ores"]]
        self.assertLess(names.index("Copper"), names.index("Torite"))         # what stands here comes first

    def test_over_the_planet_the_towns_to_go_to(self):
        log = Log()
        log.fly()
        m = self.model(log)
        self.assertNotIn("ground", m)
        text = next(o["tier_text"] for o in m["ores"] if o["name"] == "Copper")
        self.assertIn("arid ground: Burchard's Main Site (Liar's Ford), Spooner's Operations (Blackburn Range), \u2026", text)

    def test_the_picked_ores_are_marked_in_their_ground(self):
        log = Log()
        log.down()
        g = self.model(log, "Copper", "Torite")["ground"]
        self.assertEqual((g["title"], g["town"]), ("Ground within 15 km of Baltz's Main Site", "Rocky Hold"))
        self.assertEqual([(r["ground"], r["share"]) for r in g["rows"]], [("granite 2", "100%"), ("arid", "87%"), ("balanced", "13%")])
        self.assertEqual([o["name"] for r in g["rows"] for o in r["ores"] if o["picked"]], ["Copper"])

    def test_one_rock_at_half_the_usual_number_is_said(self):
        log = Log()
        log.down()
        self.assertEqual(self.model(log)["ores_line"], "Nothing picked: the ores that stand here first \u00b7 " + views.ALONE_LINE)
        self.assertRegex(self.model(log, "Copper")["ores_line"], "^Your picks \u00b7 .* \u00b7 each rock stands alone, half the usual number$")
        other = {"rocks": 3, "chance": 0.5}
        self.assertFalse(views._one_rock([{"reads": [{"rocks": 1, "chance": 1.0}, other]}]))
        self.assertFalse(views._one_rock([{"reads": []}]))
        # and it is so in the tables: every ship ore of Nyx I, against the same ore's rocks elsewhere
        table = json.loads((HERE.parent / "reference" / "ores.json").read_text(encoding="utf-8"))
        ship = {r["ore"]: r["rock"] for r in table["spots"]["nyx-i"]["rocks"]["ship"]}
        self.assertEqual(len(ship), 14)
        for ore, rock in ship.items():
            rocks = table["ores"][ore]["rocks"]
            usual = {v["signature"] for k, v in rocks.items() if v.get("mode") == "ship" and not k.endswith("_v5") and v.get("signature")}
            if usual:
                self.assertLess(min(abs(2 * rocks[rock]["signature"] / u - 1) for u in usual), 0.01, ore)   # Gold 1,782 and 3,585


STREAM = {"name": "Nyx I", "system": "Nyx System", "law": {"name": "Ungoverned", "armistice": False, "crime": None}}


class NowThere(unittest.TestCase):
    def test_the_towns_people_weapons_pads_and_no_services(self):
        log = Log()
        log.down()
        site = views.now_view(context(log))["site"]
        self.assertEqual((site["at"], site["town"]), ("Near Baltz's Main Site", "Rocky Hold"))
        rows = {r["k"]: r["text"] for r in site["rows"]}
        self.assertEqual(rows["People"], "13 sites friendly, 7 hostile by default, not seen in play: "
                                         "Shattered Blade, First Legion, Moraine")
        self.assertEqual(rows["Weapons"], "Off at Baltz's Main Site; allowed elsewhere")
        self.assertEqual(rows["Pads"], "4 small, 6 medium, 4 large, 1 of 100 m \u00b7 1 freight elevator at Baltz's Main Site")
        self.assertEqual(rows["Services"], "No ship services on the surface: refuel and claim at Levski")

    def test_every_town_of_the_tables_has_its_lines(self):
        towns = [c for c, e in NAMES.table.items() if e.get("kind") == "settlement" and "local" in e]
        self.assertEqual(len(towns), 99)
        for code in towns:
            now = {"planet": "nyx1", "region": None, "town": code, "in_town": True, "site": False, "at": None, "t": 0}
            ctx = types.SimpleNamespace(names=NAMES, state=types.SimpleNamespace(ground_now=lambda now=now: now))
            for r in views._site_here(ctx)["rows"]:
                self.assertTrue(r["text"] and "?" not in r["text"] and "None " not in r["text"].replace("None in the open", ""), (code, r))
                self.assertLessEqual(len(r["text"]), views.MAX_LINE)

    def test_away_from_the_ground_nothing(self):
        self.assertNotIn("site", views.now_view(context(Log())))

    def test_outside_a_town_the_services_alone(self):
        log = Log()
        log.fly()
        self.assertEqual([r["k"] for r in views.now_view(context(log))["site"]["rows"]], ["Services"])

    def test_the_logs_town_over_the_streams_planet(self):
        log = Log()
        log.down()
        got = views._where_on_ground(context(log), STREAM)
        self.assertEqual((got["name"], got["system"], got["law"]), ("Near Baltz's Main Site", "Rocky Hold, Eastern Expanse, Nyx I", STREAM["law"]))
        loc = views.now_view(context(log))["location"]
        self.assertEqual((loc["name"], loc["region"]), ("Near Baltz's Main Site", "Rocky Hold, Eastern Expanse"))
        other = dict(STREAM, name="Levski")
        self.assertIs(views._where_on_ground(context(log), other), other)        # any other place of the stream's stands
        self.assertIsNone(views._where_on_ground(context(log), None))
        self.assertIs(views._where_on_ground(context(Log()), STREAM), STREAM)


class TravelThere(unittest.TestCase):
    TARGET = ("[Notice] <Player Selected Quantum Target - Local> %sOnPlayerSelectedQuantumTarget|Player has selected "
              "point 900000000001 as their destination, routing locally [Team_X]" % SHIP)
    LEVSKI = "[Notice] <RequestLocationInventory> Player[someone] requested inventory for Location[Nyx_Levski] [Team_X]"

    def test_toward_it_the_towns_for_the_picked_ores(self):
        log = Log()
        log.line(10, self.TARGET)
        m = views.travel_view(context(log, ("Copper", "Torite")))
        self.assertEqual(m["arrive"][0], "For Copper and Torite: Devera's Square (Shadow Territory), arid 42%, granite 1 97%")
        self.assertEqual(m["arrive"][1], "Copper on arid ground: Burchard's Main Site (Liar's Ford), "
                                         "Spooner's Operations (Blackburn Range), \u2026")
        self.assertTrue(m["arrive"][2].startswith("Torite on granite 1 ground: "))
        self.assertEqual(m["arrive"][-1], "No ship services on the surface: refuel and claim at Levski")
        self.assertEqual(len(m["arrive"]), len(m["arrive_parts"]))
        self.assertNotIn("go", m)
        many = views.travel_view(context(log, ("Copper", "Aluminum", "Torite", "Tin", "Titanium", "Aslarite")))["arrive"]
        self.assertEqual(many[-1], "No ship services on the surface: refuel and claim at Levski")
        self.assertLessEqual(len(many), views.MAX_ARRIVE)

    def test_at_levski_with_ores_picked(self):
        log = Log()
        log.line(6, self.LEVSKI)
        go = views.travel_view(context(log, ("Gold", "Laranite")))["go"]
        self.assertEqual(go["at"], "Nyx I")
        self.assertTrue(any(x.startswith("Gold on granite 1 or 2 ground: ") for x in go["lines"]), go["lines"])
        self.assertEqual(go["lines"][-1], "No ship services on the surface: refuel and claim at Levski")
        self.assertNotIn("go", views.travel_view(context(log)))                   # nothing picked
        self.assertNotIn("go", views.travel_view(context(log, ("Corundum",))))    # none of them stands there

    def test_the_best_town_is_the_one_whose_scarcest_ground_is_largest(self):
        towns = bestspots.ground_towns(REF, "nyx-i", ["Copper", "Torite"])
        ranks = {}
        for text, on in towns:                # T1081: by how well a user can find it, then by its scarcest ground
            least = min(s for _, s in on)
            rank = 3 if NO_MAP_NAME in text else 2 if least < bestspots.GOOD_GROUND else 1 if "? (" in text else 0
            ranks.setdefault(rank, []).append(least)
            self.assertEqual(rank, max(ranks), text)
        for least in ranks.values():
            self.assertEqual(least, sorted(least, reverse=True))
        self.assertEqual(bestspots.ground_towns(REF, "nyx-i", ["Copper"])[0][0], "Burchard's Main Site (Liar's Ford)")
        self.assertEqual(bestspots.ground_towns(REF, "nyx-i", ["Beryl"]), [])     # loose rock has no map
        self.assertEqual(bestspots.ground_towns(REF, "lyria", ["Copper"]), [])


class MapNames(unittest.TestCase):
    """The star map shows the names of a town's sites, not the town's (T1081; told by the user, Dec 19, 2026)."""

    @classmethod
    def setUpClass(cls):
        cls.towns = NAMES.towns("Nyx I")
        cls.level = next(s["ground"] for p in catalog.build(REF, NAMES)["places"] for g in p["groups"]
                         for s in g["spots"] if s["spot"] == "nyx-i")

    def pick(self, log, town, *ores):
        ctx = context(log, ores)
        stored = dict(picks.empty(), place=picks.place_record(log.state, "nyx-i", log.state.session["last_t"], town),
                      ores=[{"ore": o, "min_quality": None} for o in ores])
        ctx.picks = picks.block(ctx, picks.clean(stored)[0])
        return ctx

    def test_every_town_by_its_hub_a_guess_or_none(self):
        hub = [t for _, t in self.towns if t["map"] and not t["guess"]]
        guess = [t for _, t in self.towns if t["guess"]]
        self.assertEqual((len(self.towns), len(hub), len(guess)), (99, 25, 47))
        self.assertTrue(all(t["hall"] for t in hub) and not any(t["hall"] for t in guess))
        halls = json.loads((HERE.parent / "reference" / "briefs.json").read_text(encoding="utf-8"))["boards"]["halls"]
        self.assertEqual({(h["town"], h["site"]) for h in halls}, {(t["name"], t["map"]) for t in hub})   # the two tables agree
        for code, t in self.towns:
            sites = NAMES.sites(code)
            self.assertEqual(t["map"] is None, not sites, t)
            if t["guess"]:
                self.assertEqual(next(s for s in sites if s["name"] == t["map"])["radius"], max(s.get("radius", 0) for s in sites))
        self.assertIsNone(NAMES.town("nyx1"))
        self.assertIsNone(NAMES.town("sector_ht_a_desert_001 (Planters Claim)"))

    def test_the_words(self):
        self.assertEqual(town_text("Liar's Ford", "Burchard's Main Site"), "Burchard's Main Site (Liar's Ford)")
        self.assertEqual(town_text("Amity Junction", "Liberated Fort Quebec", True), "Liberated Fort Quebec? (Amity Junction)")
        self.assertEqual(town_text("Amity Gables"), "Amity Gables (no name on the map)")

    def test_a_town_nobody_can_find_is_named_last(self):
        for ore in ("Copper", "Gold", "Agricium", "Tin", "Quartz", "Aslarite", "Torite"):
            text = bestspots.ground_text(REF, "nyx-i", ore, 2)
            self.assertNotIn(NO_MAP_NAME, text)
            self.assertLessEqual(len(text), bestspots.GROUND_CHARS)
        grounds = REF.spot_ground("nyx-i")["grounds"]
        for k, g in grounds.items():
            rank = [2 if not t.get("map_name") else 1 if t.get("map_guess") else 0 for t in g.get("towns") or []]
            self.assertEqual(rank, sorted(rank), k)

    def test_at_the_site_they_jumped_to(self):
        hub = "location_ht_a_surveyance_m_hubremote_002 (Burchard's Main Site)"
        region, town = NAMES.ground(hub)
        now = {"planet": "nyx1", "region": region, "town": town, "in_town": True, "site": True, "at": hub, "t": 0}
        ctx = types.SimpleNamespace(names=NAMES, state=types.SimpleNamespace(ground_now=lambda: now))
        site = views._site_here(ctx)
        self.assertEqual((site["at"], site["town"]), ("At Burchard's Main Site", "Liar's Ford"))
        self.assertEqual(views._ground_names(ctx, now), ["Burchard's Main Site", "Liar's Ford", "Planters Claim", "Nyx I"])

    def test_the_choosers_second_level(self):
        regions = {r["name"]: r["towns"] for r in self.level["regions"]}
        self.assertEqual((len(regions), sum(len(t) for t in regions.values())), (8, 99))
        self.assertEqual(list(regions), sorted(regions))
        first = regions["Planters Claim"][0]
        self.assertEqual(first, {"town": "liar-s-ford", "name": "Liar's Ford", "map": "Burchard's Main Site", "guess": False,
                                 "hall": True, "ores": "Aluminum, Copper, Bexalite, Gold, Hephaestanite +2"})
        for towns in regions.values():
            rank = [2 if not t["map"] else 1 if t["guess"] else 0 for t in towns]
            self.assertEqual(rank, sorted(rank))
        keys = {t["town"] for towns in regions.values() for t in towns}
        self.assertEqual(len(self.level["sites"]), 634)                       # 635 but the memorial, which is in no town
        self.assertTrue(all(k in keys for _, k in self.level["sites"]))
        self.assertIn(["Burchard's Main Site", "liar-s-ford"], self.level["sites"])
        plain = [s for p in catalog.build(REF, None)["places"] for g in p["groups"] for s in g["spots"]]
        self.assertFalse(any("ground" in s for s in plain))                   # no names table: the planet alone

    def test_a_town_picked_by_hand(self):
        log = Log()
        log.line(6, TravelThere.LEVSKI)
        ctx = self.pick(log, "liar-s-ford", "Copper", "Torite")
        place = ctx.picks["place"]
        self.assertEqual((place["spot"], place["name"], place["from"]), ("nyx-i", "Nyx I", "pick"))
        self.assertEqual((place["town"]["map"], place["town"]["name"]), ("Burchard's Main Site", "Liar's Ford"))
        m = views.mining_view(ctx)
        self.assertEqual((m["ground"]["title"], m["ground"]["town"]), ("Ground within 15 km of Burchard's Main Site", "Liar's Ford"))
        self.assertEqual(m["where"], "Burchard's Main Site (Liar's Ford), Nyx I \u00b7 place picked by hand")
        self.assertTrue(next(o["tier_text"] for o in m["ores"] if o["name"] == "Copper").endswith(
            "arid ground, 100% near Burchard's Main Site (Liar's Ford)"))
        log = Log()                                   # in another town: what they picked stands, not where the log has them
        log.down()
        self.assertEqual(views.mining_view(self.pick(log, "liar-s-ford"))["ground"]["town"], "Liar's Ford")
        self.assertEqual(views.mining_view(self.pick(log, None))["ground"]["town"], "Rocky Hold")

    def test_a_town_the_table_lacks_leaves_the_planet(self):
        log = Log()
        place = self.pick(log, "no-such-town").picks["place"]
        self.assertEqual((place["spot"], "town" in place), ("nyx-i", False))
        for bad in (7, "", "a\u202eb", "x" * 500):
            got, left = picks.clean(dict(picks.empty(), place=dict(picks.place_record(log.state, "nyx-i", log.state.session["last_t"]), town=bad)))
            self.assertNotIn("town", got["place"])
            self.assertIn("a place pick's town that is no name", left)


if __name__ == "__main__":
    unittest.main()
