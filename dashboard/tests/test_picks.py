"""The user's picks in the board (PLAN T277 stage P1 and its fix round, requirements NP-R3 to R7,
NP-R34 and NP-R40, round 5d's NP-R59 and NP-R60, and round 5e's NP-R61 and NP-R62): the stored
block read with bounds, the
payload's `picks` block, `showing`, the
place pick's drop rule with its six named tests and round 4's four (a log-in, a return from the
menu, a respawn: no arrival), `state.stay` (its arrival and its ends), `effective_place`'s five
orders, and the purity of the build. The routes, the user block across the service and `hints` in
the rebuild signature are in tests/test_wiring.py (`PicksRoutes`, `PicksInService`).

Every place, plan and pick here is invented; the spots are real keys of reference/ores.json. The
two sanitized samples read here (`run_a.log`, `menu_return.log`) are read to a given line."""
import copy
import itertools
import json
import tempfile
import unittest
from unittest import mock

import scdash_testlib as lib  # puts dashboard/ on the path
from scdash import board, picks, pipeline, timeline, views
from scdash.alerts import when
from scdash import plan as P
from scdash.events import (FrontEnd, Incapacitated, InventoryLocation, JoinServer, LocationInventory,
                           QuantumArrived, QuantumTarget, SessionStart, Spawned)
from scdash.names import LocationNames
from scdash.refdata import RefData
from scdash.state import State
from scdash.words import iso, parse_time

T0 = parse_time("2026-11-30T16:00:00.000Z")
NAMES = LocationNames({
    "RR_ARC_L1": {"name": "ARC-L1 Station", "short": "ARC-L1", "kind": "station", "place": "arc-l1",
                  "body": "ArcCorp", "system": "Stanton"},
    "RR_ARC_L1_Hab": {"name": "ARC-L1 Station, habs", "short": "ARC-L1", "kind": "station", "place": "arc-l1",
                      "body": "ArcCorp", "system": "Stanton"},
    "RR_HUR_L2": {"name": "HUR-L2 Station", "short": "HUR-L2", "kind": "station", "place": "hur-l2",
                  "body": "Hurston", "system": "Stanton"},
    "Outpost_Bloom_A": {"name": "An outpost on Bloom", "short": "Outpost A", "kind": "outpost",
                        "place": "outpost-bloom-a", "body": "Bloom", "system": "Pyro"},
    "Base_RMB": {"name": "RMB-PURI", "short": "RMB-PURI", "kind": "asteroid base", "place": "rmb-puri",
                 "body": None, "system": "Pyro"},
    "Somewhere_Else": {"name": "A city", "short": "City", "kind": "landing zone", "place": "a-city",
                       "body": None, "system": "Stanton"},
})
REF = RefData()


def plan_of(raw):
    plan, skipped = P.normalize(raw)
    assert not skipped, skipped
    return plan


PLAN_DONE = plan_of({"runs": [{"id": "r1", "name": "Old run", "kind": "mining", "status": "done",
                               "targets": ["Agricium"]}]})
PLAN_RUN = plan_of({"runs": [{"id": "r1", "name": "Run", "kind": "mining", "status": "in_progress",
                              "targets": ["Agricium", "Beryl"]}]})
PLAN_OBJ = plan_of({"objectives": [{"id": "drives", "title": "Drives", "status": "in_progress",
                                    "materials": [{"name": "Tungsten", "need_scu": 2, "min_quality": 700}]}]})
PLAN_LEG = plan_of({"runs": [{"id": "r2", "name": "Run", "kind": "mining", "status": "in_progress",
                              "legs": [{"to": "Lyria", "spot": "lyria", "view": "mining"}]}]})


class Log:
    """Events for one invented session, in order, one second apart unless told. It enters the game
    world at once as a log-in aboard a ship (no landing line), so that a `dock` is a landing made in
    play, an arrival (PLAN §4.9, round 4); `world=False` stays at the menu (`enter` later)."""

    def __init__(self, names=NAMES, ref=REF, world=True):
        self.st = State(names, ref)
        self.t = T0
        self.off = itertools.count(1)
        self.apply(SessionStart, name="Build(1) 30 Nov 26 (08 00 00)", build="1", local=None)
        if world:
            self.enter()

    def apply(self, cls, dt=1.0, **kw):
        self.t += dt
        self.st.apply(cls(session="s1", offset=next(self.off), t=self.t, **kw))
        return self

    def enter(self, landing=None, code=None, storage_first=False):
        """Into the game world as the game writes it: `<Join PU>`, then for a log-in at a station
        (or a re-join after the menu) its landing line and the line naming the place a few ms
        before `Spawned!` [seen: menu_return.log lines 63 to 67]; `storage_first` puts the naming
        line first. With no landing: a log-in aboard a ship."""
        self.apply(JoinServer, shard="x")
        land = dict(landing_from="0", landing_to=landing, location_from="0", location_to="1")
        if landing is not None and storage_first:
            self.apply(LocationInventory, code=code).apply(InventoryLocation, 0.003, **land)
        elif landing is not None:
            self.apply(InventoryLocation, **land)
            if code is not None:
                self.apply(LocationInventory, 0.003, code=code)
        return self.apply(Spawned, 0.001)

    def menu(self):
        """Back to the main menu: the session's game leaves `in_game`."""
        return self.apply(FrontEnd, reason="OnLobbyPostGameUnload")

    def respawn(self, landing=None, code=None, named_before=True, each=None):
        """Downed, then a respawn as the game writes it: the place's landing line a few ms before
        `Spawned!` while the user is down, and the line naming it [seen: menu_return.log lines 44 to
        50, where it follows `Spawned!`; `named_before` puts it first]. With no landing the log gave
        no place. `each(step)` is called after every event of the respawn."""
        each = each or (lambda step: None)
        self.apply(Incapacitated, 5.0)
        each("downed")
        if landing is not None:
            self.apply(InventoryLocation, 18.0, landing_from="0", landing_to=landing, location_from="0", location_to="9")
            each("landing line")
        if code is not None and named_before:
            self.apply(LocationInventory, 0.002, code=code)
            each("named")
        self.apply(Spawned, 0.001)
        each("Spawned!")
        if code is not None and not named_before:
            self.apply(LocationInventory, 0.001, code=code)
            each("named")
        return self

    def dock(self, code, landing="7", dt=1.0):
        self.apply(InventoryLocation, dt, landing_from="0", landing_to=landing, location_from="0", location_to="1")
        return self.apply(LocationInventory, 0.01, code=code)

    def undock(self, landing="7"):
        return self.apply(InventoryLocation, landing_from=landing, landing_to="0", location_from="1", location_to="0")

    def zone_walk(self, landing="7"):
        return self.apply(InventoryLocation, landing_from=landing, landing_to=landing, location_from="1", location_to="2")

    def straight(self, to, frm="7", dt=1.0):
        """The landing id straight from one non-zero id to another, no zero between: a jump
        through a jump point, or the game writing a respawn's place again [seen 2026-12-06]."""
        return self.apply(InventoryLocation, dt, landing_from=frm, landing_to=to, location_from=frm, location_to="2")

    def quantum(self, code):
        return self.apply(QuantumTarget, vehicle_class=None, vehicle_id=None, code=code)

    def other(self):
        """An event that names no place (a storage screen refresh at the current code)."""
        return self.apply(LocationInventory, code=self.st.location["code"]) if self.st.location else self


def user_with(ores=(), place=None, over=None, ores_at="2026-11-30T15:59:00.000Z"):
    return {"picks": {"ores": [{"ore": o, "min_quality": q} for o, q in ores], "ores_at": ores_at,
                      "over": over, "place": place}}


def pick_place(log, spot, now=None):
    return picks.place_record(log.st, spot, now if now is not None else log.t)


def block(log, user=None, plan=None, hints=None, now=None):
    return board.build(log.st, plan, user, now if now is not None else log.t + 5, hints=hints)["picks"]


SAMPLE_NAMES = timeline.load_names()          # the real table: the samples use real station codes


def sample_state(name, last_line):
    """The state after a sanitized sample of tests/samples read to its line `last_line` (counted
    from 1, that line included), as the service reads a log."""
    lines = lib.sample_bytes(name).splitlines(keepends=True)
    with lib.TempDir() as d:
        path = d / name
        path.write_bytes(b"".join(lines[:last_line]))
        return pipeline.read_whole(path, SAMPLE_NAMES, keep_events=False).state


def sample_time(name, line):
    """The event time of a sample's line `line` (counted from 1)."""
    text = lib.sample_bytes(name).splitlines()[line - 1].decode("utf-8")
    return parse_time(text[1:text.index(">")])


# ---------------------------------------------------------------------------- NP-R3: read with bounds

class CleanTest(unittest.TestCase):
    def test_wrong_types_seven_twice_range_and_long_names_are_left_out_and_counted(self):
        raw = {"ores": [{"ore": "Laranite", "min_quality": 600}, {"ore": "laranite", "min_quality": None},
                        {"ore": "x" * 41}, {"ore": 5}, "junk", {"ore": "Beryl", "min_quality": 1001},
                        {"ore": "Beryl", "min_quality": True}, {"ore": "Beryl", "min_quality": 0},
                        {"ore": "Beryl", "min_quality": 600.5}, {"ore": "Gold‮"},
                        {"ore": "Beryl", "min_quality": 950.0}, {"ore": "Agricium"}, {"ore": "Taranite"},
                        {"ore": "Bexalite"}, {"ore": "Gold"}, {"ore": "Iron"}],
               "ores_at": "not a time", "over": "nope", "place": {"spot": "lyria"}}
        out, left = picks.clean(raw)
        self.assertEqual([x["ore"] for x in out["ores"]], ["Laranite", "Beryl", "Agricium", "Taranite", "Bexalite", "Gold"])
        self.assertEqual(out["ores"][1]["min_quality"], 950)
        self.assertEqual((out["ores_at"], out["over"], out["place"]), (None, None, None))
        self.assertEqual(len(left), 13, left)       # 10 ores, the time, the key, the place without an anchor

    def test_never_raises_and_a_good_block_reads_back_the_same(self):
        for junk in (None, 1, "x", [], [1], {"ores": "x"}, {"ores": [None]}, {"place": []}, {"place": {"spot": 1}},
                     {"over": 3}, {"ores_at": 5}, {"ores": [{"ore": "Iron", "min_quality": float("nan")}]}):
            out, _ = picks.clean(junk)
            self.assertEqual(set(out), {"ores", "ores_at", "over", "place"})
        good = {"ores": [{"ore": "Laranite", "min_quality": 600}, {"ore": "Titanium", "min_quality": None}],
                "ores_at": "2026-11-30T16:05:00.000Z", "over": "run:r1",
                "place": {"spot": "lyria", "at": "2026-11-30T16:04:40.000Z", "at_event": "2026-11-30T16:04:31.512Z",
                          "anchor": "-"}}
        self.assertEqual(picks.clean(good), (good, []))
        self.assertEqual(P.clean_user({"timers": []})["picks"], picks.empty(), "no picks key: no picks")

    def test_keys_it_does_not_know_are_carried_through_unchanged_by_the_service_rule(self):
        """Plan review T301: a pick group a later build stores in
        `picks` survives this build, within the user block's other-key rule, and never reaches the
        payload."""
        later = {"items": [{"name": "Hull scrap", "at": "2026-12-05T06:00:00.000Z"}], "over": None}
        deep = d = {}
        for _ in range(16):                              # 17 objects: one level past the 16
            d["a"] = {}
            d = d["a"]
        raw = {"ores": [{"ore": "Gold", "min_quality": None}], "ores_at": None, "over": None, "place": None,
               "later_group": later, "not_an_object": [1, 2], "x" * 65: {"a": 1}, "deep": deep,
               "big": {"t": "z" * 17000}}
        raw.update({"g%02d" % i: {"i": i} for i in range(40)})
        out, left = picks.clean(raw)
        self.assertIs(out["later_group"], later, "unchanged")
        self.assertEqual(list(out)[:4], list(picks.KNOWN_KEYS)[:4])
        carried = [k for k in out if k not in picks.KNOWN_KEYS]
        self.assertEqual(carried, ["later_group"] + ["g%02d" % i for i in range(31)], "file order, 32 at most")
        refused = [w for w in left if w.startswith("a picks key")]
        self.assertEqual(len(refused), 4 + 9, refused)
        for word in ("not an object", "a key name over 64", "nested deeper than 16", "over 16 KB", "more than 32"):
            self.assertTrue(any(word in w for w in refused), word)
        self.assertEqual(picks.clean(out)[0], out, "read again: the same")
        log = Log()
        payload = board.build(log.st, None, {"picks": out}, log.t + 5)
        self.assertEqual(set(payload["picks"]), set(picks.empty_block()))
        self.assertNotIn("Hull scrap", json.dumps(payload), "a carried key never reaches the payload")
        self.assertEqual([x["ore"] for x in payload["picks"]["ores"]], ["Gold"])


# ---------------------------------------------------------------------------- NP-R3: judged at build time

class JudgedTest(unittest.TestCase):
    def test_unknown_ores_are_left_out_of_the_payload_and_counted_the_stored_list_untouched(self):
        log = Log().dock("Somewhere_Else")
        user = user_with([("Laranite", 600), ("Unobtainium", None), ("Vlk Limpet", None), ("Titanium", None)])
        kept = copy.deepcopy(user)
        b = block(log, user)
        self.assertEqual([{k: v for k, v in o.items() if k not in ("best_spots", "modules")} for o in b["ores"]],
                         [{"ore": "Laranite", "min_quality": "600"}, {"ore": "Titanium", "min_quality": None}])
        self.assertTrue(all("modules" in o for o in b["ores"]), "T544: each picked ore's modules (test_modules)")
        # T534: each picked ore carries its best spots at its own floor (Any: 800); test_bestspots has the rest
        self.assertEqual([o["best_spots"]["floor"] for o in b["ores"]], [600, 800])
        self.assertEqual(b["left_out"], 2,
                         "an ore the table lacks, and one with no spawn record (Vlk Limpet, the only one since T655)")
        self.assertEqual(user, kept)

    def test_a_missing_table_judges_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            ref = RefData(folder=d)
            log = Log(ref=ref).dock("RR_ARC_L1")
            user = user_with([("Laranite", 600)], place={"spot": "no-such-spot", "at": None, "at_event": None,
                                                        "anchor": "nowhere"})
            kept = copy.deepcopy(user)
            b = block(log, user)
            self.assertEqual((b["ores"], b["left_out"], b["place_dropped"], b["showing"], b["place"]),
                             ([], 0, False, None, None))
            self.assertEqual(user, kept)

    def test_a_hand_ore_and_a_roc_ore_with_a_spawn_record_can_be_picked(self):
        """Hadanite is mined by hand only and Beradom by a ground vehicle (ROC) only; each has a
        spawn record in reference/ores.json. Vlk Limpet has none: the only ore without one since T655's
        slot presets placed Jaclium (by hand) and four others (Jaclium was this test's example until then)."""
        for name in ("Hadanite", "Beradom"):
            self.assertEqual(REF.ore_pick(name.lower()), {"ore": name, "pickable": True}, name)
        self.assertEqual(REF.ore_pick("Vlk Limpet"), {"ore": "Vlk Limpet", "pickable": False})
        self.assertEqual(picks.ores_from_request([{"ore": "hadanite", "min_quality": 700}, {"ore": "BERADOM"}], REF),
                         [{"ore": "Hadanite", "min_quality": 700}, {"ore": "Beradom", "min_quality": None}])
        b = block(Log(), user_with([("Hadanite", None), ("Beradom", None)]))
        self.assertEqual(([x["ore"] for x in b["ores"]], b["left_out"]), (["Hadanite", "Beradom"], 0))

    def test_an_unknown_spot_is_dropped(self):
        log = Log()
        user = user_with(place={"spot": "no-such-spot", "at": iso(log.t), "at_event": iso(log.t), "anchor": "-"})
        self.assertTrue(block(log, user)["place_dropped"])


# ---------------------------------------------------------------------------- NP-R4: showing

class ShowingTest(unittest.TestCase):
    def test_the_four_rules(self):
        log = Log()
        self.assertIsNone(block(log)["showing"], "nothing picked, no plan, no place")
        self.assertEqual(block(log, user_with([("Gold", None)]), PLAN_DONE)["showing"], "picks")
        b = block(log, user_with([("Gold", None)]), PLAN_RUN)
        self.assertEqual((b["showing"], b["plan_targets"], b["can_switch"]), ("plan", ["Agricium", "Beryl"], True))
        b = block(log, user_with([("Gold", None)], over="run:r1"), PLAN_RUN)
        self.assertEqual((b["showing"], b["can_switch"]), ("picks", True))
        self.assertEqual(block(log, None, PLAN_RUN)["showing"], "plan")
        log.dock("RR_ARC_L1")
        b = block(log)
        self.assertEqual((b["showing"], b["place"]["spot"], b["place"]["from"]), ("place", "arc-l1-field", "log"))

    def test_the_plan_key_from_an_objective(self):
        self.assertEqual(picks.plan_key(PLAN_OBJ), "objective:drives")
        self.assertEqual(picks.plan_key(PLAN_RUN), "run:r1")
        self.assertIsNone(picks.plan_key(PLAN_DONE))
        self.assertIsNone(picks.plan_key(None))
        b = block(Log(), user_with([("Gold", None)], over="objective:drives"), PLAN_OBJ)
        self.assertEqual((b["showing"], b["plan_targets"]), ("picks", ["Tungsten"]))

    def test_a_run_made_current_after_a_pick_shows_the_plan_the_stored_ores_unchanged(self):
        log = Log()
        user = user_with([("Laranite", 600), ("Gold", None)], over=picks.plan_key(PLAN_DONE))
        kept = copy.deepcopy(user)
        self.assertEqual(block(log, user, PLAN_DONE)["showing"], "picks")
        b = block(log, user, PLAN_RUN)                   # the very build where the key stops equalling `over`
        self.assertEqual(b["showing"], "plan")
        self.assertEqual([x["ore"] for x in b["ores"]], ["Laranite", "Gold"], "still listed, one click away")
        self.assertEqual(user, kept)
        self.assertEqual(block(log, user, PLAN_DONE)["showing"], "picks", "the run done: the picks again")


# ---------------------------------------------------------------------------- NP-R5: the place pick's drop

class PlaceDropTest(unittest.TestCase):
    def picked(self, log, spot="lyria"):
        return user_with(place=pick_place(log, spot))

    def test_picked_while_docked_then_undock_kept(self):
        log = Log().dock("RR_ARC_L1")
        user = self.picked(log)
        log.undock()
        b = block(log, user)
        self.assertFalse(b["place_dropped"])
        self.assertEqual((b["place"]["spot"], b["place"]["from"]), ("lyria", "pick"))

    def test_a_walk_to_another_zone_of_the_same_place_kept(self):
        log = Log().dock("RR_ARC_L1")
        user = self.picked(log)
        log.zone_walk().apply(LocationInventory, code="RR_ARC_L1_Hab")     # and a new code of the same place
        self.assertFalse(block(log, user)["place_dropped"])

    def test_picked_with_no_place_then_dock_anywhere_dropped(self):
        log = Log()
        user = self.picked(log)
        self.assertEqual(user["picks"]["place"]["anchor"], "-")
        self.assertFalse(block(log, user)["place_dropped"])
        log.dock("RR_HUR_L2")
        self.assertTrue(block(log, user)["place_dropped"])

    def test_dock_again_at_the_anchors_own_place_dropped(self):
        log = Log().dock("RR_ARC_L1")
        user = self.picked(log)
        log.undock().dock("RR_ARC_L1")
        self.assertTrue(block(log, user)["place_dropped"], "a new arrival is newer than the pick")

    def test_a_service_restart_mid_session_kept(self):
        log = Log().dock("RR_ARC_L1")
        user = self.picked(log)
        log.zone_walk().other()
        again = Log().dock("RR_ARC_L1").zone_walk().other()     # the state rebuilt from the log's top
        self.assertEqual(again.st.stay, log.st.stay)
        self.assertFalse(block(again, user)["place_dropped"])

    def test_a_new_session_that_names_no_place_kept(self):
        log = Log().dock("RR_ARC_L1")
        user = self.picked(log)
        new = Log()                                      # a bed log-in: the log names no place
        new.t = log.t + 3600
        new.other()
        self.assertFalse(block(new, user)["place_dropped"])

    def test_a_quantum_target_after_the_pick_dropped_before_it_kept(self):
        log = Log().dock("RR_ARC_L1").quantum("RR_HUR_L2")
        user = self.picked(log)
        self.assertFalse(block(log, user)["place_dropped"])
        log.quantum("RR_ARC_L1")
        self.assertTrue(block(log, user)["place_dropped"])

    def test_picked_during_a_quantum_jump_then_arrived_elsewhere_dropped(self):
        """Only the anchor rule sees this one: the target was chosen before the pick, and a quantum
        arrival is not docked."""
        log = Log().dock("RR_ARC_L1").undock().apply(QuantumTarget, vehicle_class=None, vehicle_id="v1",
                                                     code="RR_HUR_L2")
        user = self.picked(log)
        self.assertEqual(user["picks"]["place"]["anchor"], "arc-l1")
        log.apply(QuantumArrived, vehicle_class=None, vehicle_id="v1")
        self.assertEqual((log.st.location["code"], log.st.stay["docked_t"]), ("RR_HUR_L2", None))
        self.assertTrue(block(log, user)["place_dropped"])

    def test_at_event_none_counts_as_earlier_than_any_event(self):
        log = Log()
        place = dict(pick_place(log, "lyria"), at_event=None)
        self.assertFalse(block(log, user_with(place=place))["place_dropped"])
        log.quantum("RR_HUR_L2")
        self.assertTrue(block(log, user_with(place=place))["place_dropped"])

    def test_a_dropped_pick_is_not_the_place_in_the_build_that_drops_it(self):
        """Review T293's M46: the service removes a dropped pick after the build that reports it (and
        not while a large log is half read), so that build must not show it as the place."""
        log = Log().dock("RR_ARC_L1")
        user = self.picked(log)
        log.quantum("RR_HUR_L2")
        b = block(log, user)
        self.assertTrue(b["place_dropped"])
        self.assertEqual((b["place"]["spot"], b["place"]["from"]), ("arc-l1-field", "log"))

    # (round 4) The user has not moved: no arrival, so the pick stays at the anchor's own place.

    def test_a_log_in_at_the_anchors_own_place_kept(self):
        before = Log().dock("RR_ARC_L1")
        user = self.picked(before)                       # picked in an earlier session
        log = Log(world=False)
        log.t = before.t + 3600
        log.enter(landing="7")                           # the landing line before `Spawned!` ...
        log.zone_walk()                                  # (a line that leaves the landing id as it was)
        log.apply(LocationInventory, 46.0, code="RR_ARC_L1")    # ... the place named 46 s into play
        self.assertEqual(log.st.stay["place"], "arc-l1")
        b = block(log, user)
        self.assertFalse(b["place_dropped"])
        self.assertEqual((b["place"]["spot"], b["place"]["from"]), ("lyria", "pick"))

    def back_from_the_menu(self, storage_first):
        log = Log().dock("RR_ARC_L1")
        user = self.picked(log)
        log.zone_walk().menu()
        self.assertFalse(block(log, user)["place_dropped"])
        log.enter(landing="7", code="RR_ARC_L1", storage_first=storage_first)
        self.assertEqual(log.st.stay["place"], "arc-l1")
        self.assertFalse(block(log, user)["place_dropped"], "back in the world")
        log.zone_walk().apply(LocationInventory, code="RR_ARC_L1_Hab")     # a walk, a new code of it
        self.assertFalse(block(log, user)["place_dropped"], "walking about the station")

    def test_back_from_the_menu_at_the_same_station_landing_line_first_kept(self):
        self.back_from_the_menu(storage_first=False)

    def test_back_from_the_menu_at_the_same_station_storage_screen_line_first_kept(self):
        self.back_from_the_menu(storage_first=True)

    def test_a_respawn_at_the_anchors_own_place_kept_at_every_step(self):
        """Picked at ARC-L1, flown off it, downed in space and put back at ARC-L1 by the respawn:
        never an arrival, not even for the milliseconds before `Spawned!` (the service removes a
        dropped pick for good)."""
        log = Log().dock("RR_ARC_L1").undock()
        user = self.picked(log)
        self.assertEqual(user["picks"]["place"]["anchor"], "arc-l1")
        dropped = []
        log.respawn(landing="7", code="RR_ARC_L1",
                    each=lambda step: dropped.append((step, block(log, user)["place_dropped"])))
        self.assertEqual(dropped, [("downed", False), ("landing line", False), ("named", False),
                                   ("Spawned!", False)])
        self.assertEqual((log.st.stay["place"], log.st.stay["docked_t"]), ("arc-l1", None))

    def test_a_respawn_at_another_place_dropped(self):
        log = Log().dock("RR_HUR_L2", landing="8").undock(landing="8").dock("RR_ARC_L1")
        user = self.picked(log)
        log.respawn(landing="8", code="RR_HUR_L2", named_before=False)
        self.assertEqual(log.st.stay["docked_t"], None, "no arrival: the anchor rule drops it")
        self.assertTrue(block(log, user)["place_dropped"])

    def test_an_ore_table_whose_spots_is_not_an_object_drops_nothing(self):
        """Review T293 saw such a file drop the pick: a table not read for spots judges none."""
        for spots in (["somewhere"], "lyria", 5, None, [], {}):
            with self.subTest(spots=spots), lib.TempDir() as d:
                (d / "ores.json").write_text(json.dumps({"ores": {"Gold": {"tier": 1}}, "spots": spots}),
                                             encoding="utf-8")
                ref = RefData(folder=d)
                self.assertTrue(ref.has_ores(), "valid JSON: the table was read")
                log = Log(ref=ref).dock("RR_ARC_L1")
                place = dict(pick_place(log, "lyria"), anchor="arc-l1")
                self.assertFalse(picks.place_dropped(log.st, place, ref))
                out = board.build(log.st, None, user_with([("Gold", None)], place=place), log.t + 5)
                b = out["picks"]
                self.assertEqual((b["place_dropped"], b["ores"], b["left_out"]), (False, [], 0))
                self.assertNotIn("picks", " ".join(out["problems"]), "the picks block was built")
                self.assertEqual(b["place"], None, "a pick no table judged is kept, and not shown")


# ---------------------------------------------------------------------------- state.stay (PLAN §4.9)

class StayTest(unittest.TestCase):
    def test_a_zone_walk_and_a_new_code_of_the_same_place_keep_t_and_docked_t(self):
        log = Log().dock("RR_ARC_L1")
        first = dict(log.st.stay)
        self.assertEqual(first, {"place": "arc-l1", "t": log.t, "docked_t": log.t})
        log.zone_walk().apply(LocationInventory, code="RR_ARC_L1_Hab")
        self.assertEqual(log.st.stay, first)

    def test_leaving_ends_it_and_docking_again_at_the_same_code_starts_a_new_one(self):
        log = Log().dock("RR_ARC_L1")
        first = dict(log.st.stay)
        log.undock()
        self.assertIsNone(log.st.stay)
        log.dock("RR_ARC_L1")
        self.assertEqual(log.st.stay["place"], "arc-l1")
        self.assertGreater(log.st.stay["docked_t"], first["docked_t"])

    def test_another_place_starts_a_new_stay_and_a_session_start_clears_it(self):
        log = Log().dock("RR_ARC_L1")
        log.apply(LocationInventory, code="RR_HUR_L2")
        self.assertEqual((log.st.stay["place"], log.st.stay["t"]), ("hur-l2", log.t))
        log.apply(SessionStart, name="Build(1) 30 Nov 26 (09 00 00)", build="1", local=None)
        self.assertIsNone(log.st.stay)
        self.assertIsNone(log.st.to_dict()["stay"])

    def test_in_to_dict(self):
        log = Log().dock("RR_ARC_L1")
        self.assertEqual(log.st.to_dict()["stay"], {"place": "arc-l1", "t": iso(log.t), "docked_t": iso(log.t)})

    # NP-R40 (round 4): `docked_t` is set only by an arrival, a landing made in play.

    def test_run_a_a_log_in_at_a_station_named_46_s_into_play_is_no_arrival(self):
        """The landing line comes 4 ms before `Spawned!` (lines 20, 23), the naming line 46 s into
        play (line 35): only the landing line's moment counts."""
        st = sample_state("run_a.log", 35)
        self.assertEqual(st.session["game"], "in_game")
        self.assertIsNotNone(st.stay)
        self.assertEqual(st.stay["place"], st.names.place("Stanton4_NewBabbage"))
        self.assertIsNone(st.stay["docked_t"])

    def test_menu_return_a_log_in_a_rejoin_and_a_walk_are_no_arrival_a_docking_in_play_is(self):
        st = sample_state("menu_return.log", 24)                 # the log-in at New Babbage
        self.assertIsNotNone(st.stay)
        self.assertIsNone(st.stay["docked_t"])
        st = sample_state("menu_return.log", 67)                 # back from the menu, same station
        self.assertEqual(st.session["game"], "in_game")
        self.assertIsNotNone(st.stay)
        self.assertIsNone(st.stay["docked_t"])
        st.apply(InventoryLocation(session=st.session["id"], offset=10 ** 9, t=st.session["last_t"] + 30,
                                   landing_from="900000000006", landing_to="900000000006",
                                   location_from="900000000006", location_to="900000000099"))
        self.assertIsNotNone(st.stay, "a walk between zones continues the stay")
        self.assertIsNone(st.stay["docked_t"], "a walk is no arrival")
        st = sample_state("menu_return.log", 104)                # landed at Covalex in play
        self.assertEqual(st.stay["place"], st.names.place("Stanton4_DistributionCentre_Covalex_S4DC05"))
        self.assertEqual(st.stay["docked_t"], sample_time("menu_return.log", 104))

    def test_a_log_in_aboard_a_ship_then_a_docking_in_play_is_the_arrival(self):
        log = Log()                                              # no landing line at the log-in
        self.assertIsNone(log.st.stay)
        log.dock("RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": log.t})

    def test_a_quantum_arrival_then_the_docking_at_the_same_place_key(self):
        log = Log().apply(QuantumTarget, vehicle_class=None, vehicle_id="v1", code="RR_ARC_L1")
        log.apply(QuantumArrived, vehicle_class=None, vehicle_id="v1")
        t_quantum = log.t
        self.assertEqual(log.st.stay, {"place": "arc-l1", "t": t_quantum, "docked_t": None})
        log.dock("RR_ARC_L1_Hab", landing="8")
        self.assertEqual(log.st.stay, {"place": "arc-l1", "t": t_quantum, "docked_t": log.t})

    def test_a_place_named_with_no_landing_line_seen_is_no_arrival(self):
        log = Log().apply(LocationInventory, code="RR_ARC_L1")   # as in a log fragment
        self.assertEqual(log.st.stay, {"place": "arc-l1", "t": log.t, "docked_t": None})

    def test_a_place_named_while_no_landing_is_held_is_no_arrival(self):
        """After leaving (landing id "0") the earlier landing in play counts no more: a place named
        then, with no new landing line, is no arrival."""
        log = Log().dock("RR_ARC_L1").undock()
        log.apply(LocationInventory, code="RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})

    def test_a_docked_location_after_a_docked_one_of_the_same_place_is_no_arrival(self):
        """Back from the menu at the same station the landing id is unchanged (so it still counts as
        made in play, before the menu), and a new code of the same place follows: no arrival."""
        log = Log().dock("RR_ARC_L1").menu()
        self.assertIsNone(log.st.stay)
        log.enter(landing="7", code="RR_ARC_L1")
        self.assertEqual((log.st.stay["place"], log.st.stay["docked_t"]), ("arc-l1", None))
        log.apply(LocationInventory, code="RR_ARC_L1_Hab")
        self.assertIsNone(log.st.stay["docked_t"])

    # NP-R34 (round 4): every respawn ends the stay; so does leaving the world.

    def test_a_respawn_where_the_user_died_docked_and_woke_at_the_same_place_starts_a_new_stay(self):
        """NP-R59 (round 5d, T321): the new stay starts at the respawn's own `Spawned!` line, not at
        the kept location's time (its landing line, before `Spawned!`)."""
        log = Log().dock("RR_ARC_L1")
        self.assertIsNotNone(log.st.stay["docked_t"])
        spawned = []
        log.respawn(landing="7", code="RR_ARC_L1", named_before=False,
                    each=lambda step: spawned.append(log.t) if step == "Spawned!" else None)
        t_landing = log.st.location["t"]
        self.assertGreater(t_landing, log.st.deaths[-1]["t"], "the place was set after the incident")
        self.assertEqual(log.st.stay, {"place": "arc-l1", "t": spawned[0], "docked_t": None})
        self.assertGreater(log.st.stay["t"], log.st.location["t"])

    def test_a_respawn_with_no_incident_starts_its_stay_at_its_spawned_line(self):
        """NP-R59: a change of server in game (`<Join PU>`, then `Spawned!`, no downing) within 5 s
        of the docking keeps the location; the stay after it starts at that `Spawned!`."""
        log = Log().dock("RR_ARC_L1")
        log.apply(JoinServer, shard="y").apply(Spawned, 0.5)
        self.assertEqual(log.st.location["code"], "RR_ARC_L1", "the location is kept")
        self.assertEqual(log.st.stay, {"place": "arc-l1", "t": log.t, "docked_t": None})

    def test_after_a_respawn_that_clears_the_location_a_walk_between_zones_is_no_arrival(self):
        """NP-R60: a respawn ends the landing's standing; a walk between zones at the same landing id
        then sets the location anew with no arrival. After a death with no place line, and after a
        change of server in game more than 5 s after the docking."""
        for how in ("death", "server change"):
            with self.subTest(how=how):
                log = Log().dock("RR_ARC_L1")
                if how == "death":
                    log.respawn()                                # the log gave no place
                else:
                    log.apply(JoinServer, 10.0, shard="y").apply(Spawned, 0.5)
                self.assertIsNone(log.st.location)
                self.assertIsNone(log.st.stay)
                log.zone_walk()
                self.assertEqual(log.st.stay, {"place": "arc-l1", "t": log.t, "docked_t": None})

    def test_a_respawn_with_no_incident_named_after_its_spawned_line_is_no_arrival(self):
        """NP-R60, both halves: a change of server in game whose new landing line (a new id, in play,
        no incident) comes before `Spawned!` and whose naming line comes after it. The respawn ends
        the landing's standing whether it forgot the location (the docking 30 s before) or kept it
        (1 s before), so the place named after it is no arrival."""
        for wait, kept in ((30.0, False), (1.0, True)):
            with self.subTest(kept=kept):
                log = Log().dock("RR_ARC_L1").apply(JoinServer, wait, shard="y")
                log.apply(InventoryLocation, landing_from="7", landing_to="8", location_from="1", location_to="1")
                log.apply(Spawned, 0.004)
                self.assertEqual(log.st.location is not None, kept, "forgotten after 30 s, kept after 1 s")
                log.apply(LocationInventory, 1.5, code="RR_HUR_L2")
                self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})

    def test_after_a_respawn_a_take_off_and_a_landing_in_play_is_an_arrival(self):
        """NP-R60: after a respawn (at another place, or at the same one) a landing made in play is
        an arrival again: its `docked_t` is that docking's landing line."""
        for landing, code in (("8", "RR_HUR_L2"), ("7", "RR_ARC_L1")):
            with self.subTest(code=code):
                log = Log().dock("RR_ARC_L1").respawn(landing=landing, code=code).undock(landing=landing)
                t_landing = log.t + 1.0                          # `dock`'s landing line, its first event
                log.dock("RR_ARC_L1")
                self.assertEqual(log.st.stay, {"place": "arc-l1", "t": t_landing, "docked_t": t_landing})

    def test_a_respawn_that_clears_the_location_leaves_no_stay(self):
        log = Log().dock("RR_ARC_L1").respawn()                  # the log gave no place
        self.assertIsNone(log.st.location)
        self.assertIsNone(log.st.stay)

    def test_died_away_and_woke_at_a_docked_place_a_stay_there_at_no_moment_an_arrival(self):
        log = Log().dock("RR_HUR_L2", landing="8").undock(landing="8").dock("RR_ARC_L1").undock()
        self.assertIsNone(log.st.stay)
        seen = []
        log.respawn(landing="8", code="RR_HUR_L2",
                    each=lambda step: seen.append((step, log.st.stay and dict(log.st.stay))))
        self.assertEqual([s for s, _ in seen], ["downed", "landing line", "named", "Spawned!"])
        for step, stay in seen:
            self.assertTrue(stay is None or stay["docked_t"] is None, (step, stay))
        self.assertEqual((log.st.stay["place"], log.st.stay["docked_t"]), ("hur-l2", None))

    def test_the_game_leaving_in_game_ends_it(self):
        log = Log().dock("RR_ARC_L1")
        log.menu()
        self.assertEqual(log.st.session["game"], "menu")
        self.assertIsNone(log.st.stay)

    # Round 5e (T373, NP-R61, NP-R62): a line that changes the landing id straight from one non-zero
    # id to another is no landing. It keeps the standing of the id it replaced (and only while it is
    # itself in play with no incident open), and never gains it; leaving the world ends it.

    @staticmethod
    def died_at_a():
        """Landed at A in play, died there; the respawn's landing line names the id held, and A is
        named after `Spawned!` (the real case's first half)."""
        return Log().dock("RR_ARC_L1").respawn(landing="7", code="RR_ARC_L1", named_before=False)

    def test_a_respawn_whose_place_the_game_writes_again_after_spawned_is_no_arrival(self):
        """C1, seen once in the real logs: the place the user woke at written 4.3 s after
        `Spawned!`, the id straight from the one died at to another."""
        log = self.died_at_a()
        self.assertEqual((log.st.stay["place"], log.st.stay["docked_t"]), ("arc-l1", None))
        log.straight("8", dt=4.3).apply(LocationInventory, 0.002, code="RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})

    def test_a_respawn_moved_straight_to_another_landing_is_no_arrival_however_long_after(self):
        """C3 and C3b: died away from any landing, woke at a new id, then straight to another; the
        rule has no time limit."""
        for wait in (9.0, 600.0):
            with self.subTest(wait=wait):
                log = Log().dock("RR_ARC_L1").undock().respawn(landing="8", code="RR_HUR_L2", named_before=False)
                log.straight("9", frm="8", dt=wait).apply(LocationInventory, 0.002, code="RR_ARC_L1_Hab")
                self.assertEqual(log.st.stay, {"place": "arc-l1", "t": log.t, "docked_t": None})

    def test_a_respawn_moved_twice_is_no_arrival_at_either_place(self):
        """C4."""
        log = self.died_at_a()
        log.straight("8", dt=4.3).apply(LocationInventory, 0.002, code="RR_HUR_L2")
        self.assertIsNone(log.st.stay["docked_t"])
        log.straight("9", frm="8", dt=3.0).apply(LocationInventory, 0.002, code="RR_ARC_L1_Hab")
        self.assertEqual(log.st.stay, {"place": "arc-l1", "t": log.t, "docked_t": None})

    def test_a_respawn_moved_straight_to_a_landing_named_before_is_no_arrival(self):
        """C5: the far id's code is known, so the location is set at the straight line itself."""
        log = Log().dock("RR_HUR_L2", landing="8").undock(landing="8").dock("RR_ARC_L1")
        log.respawn(landing="7", code="RR_ARC_L1", named_before=False)
        log.straight("8", dt=4.3)
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})

    def test_after_a_respawn_was_moved_a_take_off_and_a_landing_in_play_is_an_arrival(self):
        """C6: a landing from zero in play gains the standing again; both ids are named, so the
        arrival is at the landing line."""
        for code, landing in (("RR_ARC_L1", "7"), ("RR_HUR_L2", "8")):
            with self.subTest(code=code):
                log = self.died_at_a()
                log.straight("8", dt=4.3).apply(LocationInventory, 0.002, code="RR_HUR_L2")
                log.undock(landing="8")
                t_landing = log.t + 1.0                          # `dock`'s landing line, its first event
                log.dock(code, landing=landing)
                self.assertAlmostEqual(log.st.stay["docked_t"], t_landing, delta=0.001)

    def test_a_change_straight_from_a_landing_made_in_play_to_another_is_an_arrival(self):
        """C8, the two real jumps through a jump point: the standing is kept. The far id named after
        the line (the arrival at the naming line) and named before it (at the straight line)."""
        for named in ("after", "before"):
            with self.subTest(named=named):
                if named == "after":
                    log = Log().dock("RR_ARC_L1")
                    log.straight("8", dt=230.0).apply(LocationInventory, 0.002, code="RR_HUR_L2")
                else:
                    log = Log().dock("RR_HUR_L2", landing="8").undock(landing="8").dock("RR_ARC_L1")
                    log.straight("8", dt=230.0)
                self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": log.t})

    def test_a_change_straight_from_a_log_in_s_landing_to_another_is_no_arrival(self):
        """C11: a log-in's landing (written before `Spawned!`) was never one made in play."""
        log = Log(world=False).enter(landing="7", code="RR_ARC_L1")
        log.straight("8", dt=230.0).apply(LocationInventory, 0.002, code="RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})

    def test_leaving_the_world_ends_the_landing_s_standing(self):
        """C12, NP-R62: landed in play, the menu, a re-join at the same id, then straight to another:
        no arrival. A take-off and a landing in play after it: an arrival at the landing line."""
        log = Log().dock("RR_ARC_L1").menu().enter(landing="7", code="RR_ARC_L1")
        log.straight("8", dt=230.0).apply(LocationInventory, 0.002, code="RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})
        log.undock(landing="8").dock("RR_ARC_L1")
        self.assertAlmostEqual(log.st.stay["docked_t"], log.t - 0.01, delta=0.001)

    def test_died_docked_and_woke_at_another_docked_place_at_no_moment_an_arrival(self):
        """C9: the respawn's own line goes straight to another id while the incident is open; the
        line itself is not in play, whatever the standing of the id it replaced."""
        log = Log().dock("RR_ARC_L1")
        seen = []
        log.respawn(landing="8", code="RR_HUR_L2",
                    each=lambda step: seen.append((step, log.st.stay and dict(log.st.stay))))
        self.assertEqual([s for s, _ in seen], ["downed", "landing line", "named", "Spawned!"])
        for step, stay in seen:
            self.assertTrue(stay is None or stay["place"] == "arc-l1" or stay["docked_t"] is None, (step, stay))
        self.assertEqual((log.st.stay["place"], log.st.stay["docked_t"]), ("hur-l2", None))

    def test_a_server_change_whose_landing_line_follows_its_spawned_line_is_no_arrival(self):
        """C10: a change of server in game (no incident), its landing line after its `Spawned!`."""
        log = Log().dock("RR_ARC_L1").apply(JoinServer, 1.0, shard="y").apply(Spawned, 0.5)
        log.straight("8", dt=0.004).apply(LocationInventory, 1.5, code="RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})

    def test_woke_with_no_landing_then_a_landing_in_play_is_an_arrival(self):
        """C7: died in flight, the respawn's line `[0] -> [0]` (woke aboard a ship), then a landing
        in play: an arrival (id 8 has no code yet, so at the naming line)."""
        log = Log().dock("RR_ARC_L1").undock()
        log.apply(Incapacitated, 5.0)
        log.apply(InventoryLocation, 18.0, landing_from="0", landing_to="0", location_from="0", location_to="0")
        log.apply(Spawned, 0.003)
        self.assertIsNone(log.st.stay)
        log.dock("RR_HUR_L2", landing="8")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": log.t})

    # The id the state holds decides whether a line is a straight change, not the line's own
    # `Landing [a]` (review of RULING T373): `a` is `[0]` on every entry into the world and keeps the
    # last non-zero id in flight [seen 2026-12-06].

    def test_a_straight_change_whose_own_from_is_zero_is_no_arrival(self):
        """C10 with the line's own "from" `[0]`: the state holds 7, so the line is still a straight
        change, and the standing the respawn ended is not gained."""
        log = Log().dock("RR_ARC_L1").apply(JoinServer, 1.0, shard="y").apply(Spawned, 0.5)
        log.straight("8", frm="0", dt=0.004).apply(LocationInventory, 1.5, code="RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": None})

    def test_a_landing_from_flight_whose_own_from_is_the_last_landing_s_id_is_an_arrival(self):
        """Took off (the state holds "0"), then landed elsewhere in play with a line whose own "from"
        is the last landing's id, as the game writes it in flight: a landing from zero, an arrival
        (id 8 has no code yet, so at the naming line)."""
        log = Log().dock("RR_ARC_L1").undock()
        log.apply(InventoryLocation, 60.0, landing_from="7", landing_to="8", location_from="0", location_to="1")
        log.apply(LocationInventory, 0.002, code="RR_HUR_L2")
        self.assertEqual(log.st.stay, {"place": "hur-l2", "t": log.t, "docked_t": log.t})


# ---------------------------------------------------------------------------- NP-R7: effective_place

class EffectivePlaceTest(unittest.TestCase):
    def ctx(self, log, plan=None, user=None):
        st = log.st
        b = board.build(st, plan, user, log.t + 5)
        from scdash import rules
        _, facts = rules.choose(st, plan, None, True, None)
        c = views.Ctx(st, plan, facts, log.t + 5)
        c.picks = b["picks"]
        return c, b["picks"]

    def test_the_five_orders(self):
        log = Log().dock("RR_ARC_L1")
        c, b = self.ctx(log, PLAN_LEG, user_with(place=pick_place(log, "aaron-halo")))
        self.assertEqual(views.effective_place(c)["from"], "plan", "1: the plan's leg wins")
        self.assertEqual(views.effective_place(c, pick=None)["spot"], "lyria")
        c, b = self.ctx(log, None, user_with(place=pick_place(log, "aaron-halo")))
        self.assertEqual(views.effective_place(c), {"spot": "aaron-halo", "name": "Aaron Halo", "system": "Stanton",
                                                    "from": "pick"})
        self.assertEqual(b["place"]["text"], "Picked " + c.when(log.t))
        c, _ = self.ctx(log)
        self.assertEqual(views.effective_place(c)["spot"], "arc-l1-field", "3: the station's field by name")
        log.dock("Base_RMB", landing="8")
        c, _ = self.ctx(log)
        self.assertEqual(views.effective_place(c), {"spot": "pyro-asteroid-mining-bases",
                                                    "name": views.effective_place(c)["name"],
                                                    "system": "Pyro", "from": "log"}, "4: a base of a group")
        log.dock("Outpost_Bloom_A", landing="9")
        c, b = self.ctx(log)
        self.assertEqual((views.effective_place(c)["spot"], views.effective_place(c)["from"]), ("bloom", "body"),
                         "5: on a planet that is a spot")
        self.assertEqual(b["place"]["from"], "body")
        log.dock("Somewhere_Else", landing="10")
        c, b = self.ctx(log)
        self.assertIsNone(views.effective_place(c))
        self.assertIsNone(b["place"])

    def test_the_suggestion_is_never_the_place(self):
        log = Log()
        hint = {"spot": "lyria", "name": "Lyria", "text": "Last seen Nov 30, 7:56 AM"}
        b = block(log, None, hints={"last_seen": hint, "catalog_rev": "3f9a1c"})
        self.assertEqual((b["place"], b["last_seen"], b["catalog_rev"], b["showing"]), (None, hint, "3f9a1c", None))
        log.dock("RR_ARC_L1")
        b = block(log, None, hints={"last_seen": hint, "catalog_rev": None})
        self.assertIsNone(b["last_seen"], "only while no place is known")


# ---------------------------------------------------------------------------- NP-R6: pure

class PureTest(unittest.TestCase):
    def test_the_same_inputs_give_the_same_picks_block_and_no_clock_is_read(self):
        log = Log().dock("RR_ARC_L1")
        user = user_with([("Laranite", 600)], place=pick_place(log, "lyria"))
        now = log.t + 60
        first = board.build(log.st, PLAN_DONE, user, now)["picks"]
        with mock.patch("time.time", side_effect=AssertionError("the clock was read")):
            again = board.build(log.st, PLAN_DONE, user, now)["picks"]
        self.assertEqual(first, again)
        self.assertEqual(first["ores_text"], "Picked " + when(parse_time("2026-11-30T15:59:00.000Z"), now))
        self.assertEqual((first["max_ores"], first["quality_steps"]), (6, [600, 700, 800, 900, 950]))

    def test_the_payload_of_a_failed_build_carries_the_empty_picks_block(self):
        log = Log().dock("RR_ARC_L1")
        with mock.patch.object(board, "_build", side_effect=RuntimeError("x")):
            out = board.build(log.st, None, user_with([("Gold", None)]), log.t)
        self.assertEqual(out["view"]["rule"], "error")
        self.assertEqual(out["picks"], picks.empty_block())

    def test_a_block_that_raises_leaves_the_rest_and_is_named(self):
        log = Log()
        with mock.patch.object(picks, "block", side_effect=KeyError("x")):
            p = board.build(log.st, None, user_with([("Gold", None)]), log.t)
        self.assertEqual(p["picks"], picks.empty_block())
        self.assertIn("picks: KeyError", p["problems"])
        self.assertNotEqual(p["model"].get("unavailable"), True)


if __name__ == "__main__":
    unittest.main()
