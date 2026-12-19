"""Stage B1 of plan T1009 (5.3, 5.4): 5.0's new fields in `Readouts`' model on the SDK path.

A scripted stand-in for `telemetry_sdk.SdkReader` (`SdkStandIn`) gives the plan's invented frame
(as the readings `Readings.build()` makes of it), its contract and CIG's formatted fields; the
model's new keys are checked against plan 5.4's example key for key (with stage BM's `waiting`, class
`Waiting`), each range check, the texts
rule (R-B3) and its setting `telemetry.texts`, and the privacy rules R-B1, R-B2 and R-B3. `RealPath`
builds the snapshot from a printed frame through the real layout (`scbridge layout`) and
`EndToEnd` replays a capture of invented frames through `scbridge-mock.exe` and the real bridge;
both skip without the programs. Every value, name and text here is invented.
"""
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import scdash_testlib as lib          # noqa: F401 - puts the package on the path
import test_readouts_service as trs
import test_telemetry_layout as tl
import wire_lib

from scdash import config, readouts as ro, telemetry_readings as tr, telemetry_sdk as sdk
from scdash import tradedesk as tradelib

BIN = Path(__file__).resolve().parents[2] / "scsdk" / "bin"
GAME_MS = 1_765_000_000_000                       # the frame's header.game_time_unix_ms (invented)
ENDS_MS = GAME_MS + 872_400                       # the contract's end: 872 whole seconds later
CANARY_PLACE, CANARY_SYSTEM = "CanaryPlaceWalnut", "CanarySystemHarbor"
CANARY_TEXTS = (CANARY_PLACE, CANARY_SYSTEM, "CanaryLawCedar", "CanaryDestinationPine",
                "CanaryTitleBirch", "CanaryGiverAlder", "CanaryObjectiveMaple")
PRIVATE_CANARIES = ("CanaryPlayerName", "CanaryShardId", "CanaryShardName", "CanaryContractId")

# Plan 5.4's example (its keys B1 builds; `master`, `master_from`, `master_spooling`, `jump_from` and
# `operator` are stage B2's), with the debug block's two keys the example leaves out (main_ms, render_ms).
EXPECTED = {
    "qt": {"state": "traveling", "spool": 1.0, "calibration": 1.0, "eta_s": 312.0, "distance_m": 4.12e10,
           "eta_text": "5:12", "distance_text": "41.2 Gm"},
    "shields": {"level": 0.82, "faces": [1.0, 0.4, 0.9, 0.9], "text": "82%"},
    "hull": 0.97,
    "crime": 2, "armistice": True,
    "game": {"state": "in_game", "menu": False},
    "debug": {"fps": 58.0, "frame_ms": 17.2, "main_ms": 11.5, "render_ms": 8.2, "gpu_ms": 9.1,
              "vram_used_mb": 8397, "vram_budget_mb": 10240, "ping_ms": 64.0, "loss_pct": 0.4, "server_fps": 28.0},
    "contract": {"revision": 3, "done": 2, "total": 5, "ends_in_s": 872, "waiting": False},
    "texts": {"place": "Invented Outpost", "system": "Stanton", "jurisdiction": "Invented Law",
              "destination": "Invented Station", "contract_title": "Invented Contract",
              "contract_giver": "Invented Giver", "contract_objective": "Deliver 3/5 boxes to Invented Place"},
}
STAGE_B_KEYS = set(EXPECTED)
TODAY_KEYS = {"seat", "eva", "balance", "stale", "seat_entries", "ship"}


DROP = object()


def readings(**over):
    """A pilot's snapshot readings as Readings.build() makes them of the plan's invented frame."""
    r = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT", "vehicle_class": "DRAK_Golem",
         "vehicle_entity": "DRAK_Golem_1234", "balance_auec": 4321, "speed_mps": 0.0,
         "qt_state": "TRAVELING", "qt_spool_frac": 1.0, "qt_calibration_frac": 1.0, "qt_eta_s": 312.0,
         "qt_distance_m": 4.12e10, "qt_destination": "Invented Station",
         "shield_level": 0.82, "shield_faces": [1.0, 0.4, 0.9, 0.9], "hull_health": 0.97,
         "crime_stat": 2, "armistice": True, "jurisdiction": "Invented Law",
         "game_state": "IN_GAME", "menu_open": False,
         "debug_fps": 58.0, "debug_frame_ms": 17.2, "debug_main_ms": 11.5, "debug_render_ms": 8.2,
         "debug_gpu_ms": 9.1, "debug_vram_used_mb": 8397, "debug_vram_budget_mb": 10240,
         "debug_ping_ms": 64.0, "debug_loss_pct": 0.4, "debug_server_fps": 28.0}
    r.update(over)
    return {k: v for k, v in r.items() if v is not DROP}


def other(hierarchy=("Stanton", "Invented Moon", "Invented Outpost"), game_ms=GAME_MS, tracked=DROP):
    """The snapshot's `other` tree; `tracked` the frame's own `tracked_contract` message, when given."""
    o = {"header": {"sequence": 7, "game_time_unix_ms": game_ms}}
    if hierarchy is not None:
        o["actor"] = {"state": {"location": {"hierarchy": [{"id": "x%d" % i, "display_name": n}
                                                           for i, n in enumerate(hierarchy)]}}}
    if tracked is not DROP:
        o.setdefault("actor", {}).setdefault("state", {})["tracked_contract"] = tracked
    return o


def contract(**over):
    d = {"title": "Invented Contract", "giver_name": "Invented Giver",
         "current_objective": {"text": "Deliver 3/5 boxes to Invented Place"},
         "objectives_completed": 2, "objectives_total": 5, "ends_at_unix_ms": ENDS_MS}
    d.update(over)
    return {"revision": 3, "details": {k: v for k, v in d.items() if v is not DROP}}


def fields(**over):
    f = {"qt_eta": {"v": 312.0, "text": "5:12"}, "qt_dist": {"v": 4.12e10, "text": "41.2 Gm"},
         "shields": {"v": 0.82, "text": "82%"}, "speed": {"v": 0.0, "text": "0"}}
    f.update(over)
    return f


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class SdkStandIn:
    """`SdkReader`'s interface, scripted: `snap`, `contract_v` and `fields_v` are what it gives."""

    connected = True

    def __init__(self, r=None, o=None, c=None, f=None):
        self.snap = {"source": "telemetry", "readings": readings() if r is None else r, "withheld": {},
                     "other": other() if o is None else o, "schema": "test", "stale": False}
        self.contract_v = contract() if c is None else (c or None)     # {}: None, as SdkReader gives none
        self.fields_v = fields() if f is None else (f or None)

    def start(self): pass
    def stop(self): pass
    def join(self, timeout=None): return True
    def wake(self): pass
    def set_port(self, port): pass
    def take_events(self): return []
    def status(self): return {"source": "telemetry", "state": "streaming", "reason": "", "port": 50051}
    def latest(self, allow_stale=False): return self.snap, 0.0
    def contract(self): return self.contract_v
    def fields(self): return self.fields_v


def sampled(reader=None, texts=True):
    """A Readouts on `reader` (an SdkStandIn) past the vehicle's settle second: its model."""
    clock = Clock()
    r = ro.Readouts(reader=reader or SdkStandIn(), clock=clock, texts=texts)
    r.allow(True, port=50051)
    r.sample()
    clock.t += 2.0
    return r.sample()


def without_stage_b(m):
    """`m` as a model with none of stage B's keys, nor stage EM's, what `ro.clean` gives without the bridge's parts: the
    payload for it is pinned to the one before stage B (test_views_fields, test_sysstats_server)."""
    return {k: v for k, v in m.items() if k in TODAY_KEYS}


def b_of(m):
    """Stage B's own keys of `m`: stage EM (plan T1049) put more keys beside them and inside `debug`, `game` and
    `texts`; the whole sets are pinned in test_readouts_all.py."""
    cut = lambda k, v: {x: v[x] for x in EXPECTED[k]} if k in ("debug", "game", "texts") and v else v   # noqa: E731
    return {k: cut(k, m[k]) for k in m if k in STAGE_B_KEYS}


class TheModel(unittest.TestCase):
    def test_the_model_equals_the_plans_example_key_for_key(self):
        m = sampled()
        self.assertEqual(set(m) & (TODAY_KEYS | STAGE_B_KEYS), TODAY_KEYS | STAGE_B_KEYS)
        for k in EXPECTED:
            self.assertEqual(b_of(m)[k], EXPECTED[k], k)
        self.assertEqual(m["seat"], "pilot")
        self.assertIsInstance(m["ship"], dict)

    def test_clean_gives_the_same_keys_from_one_snapshot(self):
        s = SdkStandIn()
        m = ro.clean(s.snap, sdk={"contract": s.contract_v, "fields": s.fields_v, "texts": True})
        self.assertEqual(b_of(m), EXPECTED)

    def test_clean_without_the_bridges_parts_has_none_of_stage_bs_keys(self):
        m = ro.clean(SdkStandIn().snap)            # no `sdk`
        self.assertEqual(set(m), TODAY_KEYS)
        self.assertEqual(set(without_stage_b(sampled())), TODAY_KEYS)

    def test_sdk_with_no_contract_and_no_fields(self):
        m = sampled(SdkStandIn(c={}, f={}))
        self.assertIsNone(m["contract"])
        self.assertEqual((m["qt"]["eta_text"], m["qt"]["distance_text"], m["shields"]["text"]), (None,) * 3)
        self.assertEqual((m["texts"]["contract_title"], m["texts"]["contract_giver"],
                          m["texts"]["contract_objective"]), (None,) * 3)
        self.assertEqual(m["qt"]["eta_s"], 312.0, "the reading still stands")

    def test_a_reader_that_raises_gives_none_for_that_part(self):
        s = SdkStandIn()
        s.contract = lambda: 1 / 0
        m = sampled(s)
        self.assertIsNone(m["contract"])
        self.assertEqual(m["qt"]["eta_text"], "5:12")


class Absent(unittest.TestCase):
    """R-B5: a block whose message is absent is None; a value not sent inside one is None; 0 is real."""

    def test_absent_messages_give_none_blocks(self):
        r = readings(**{k: DROP for k in ro.STAGE_B})
        m = sampled(SdkStandIn(r=r, o=other(hierarchy=None), c={}))
        for k in ("qt", "shields", "hull", "crime", "armistice", "game", "debug", "contract"):
            self.assertIsNone(m[k], k)
        self.assertEqual(set(b_of(m)["texts"].values()), {None})

    def test_a_shield_level_of_zero_is_a_real_zero(self):
        m = sampled(SdkStandIn(r=readings(shield_level=0.0, shield_faces=[0.0])))
        self.assertEqual(m["shields"]["level"], 0.0)
        self.assertEqual(m["shields"]["faces"], [0.0])

    def test_a_shields_message_with_no_faces(self):
        m = sampled(SdkStandIn(r=readings(shield_faces=[])))
        self.assertEqual((m["shields"]["level"], m["shields"]["faces"]), (0.82, None))

    def test_optional_values_not_sent(self):
        m = sampled(SdkStandIn(r=readings(qt_eta_s=DROP, qt_distance_m=DROP, qt_destination=DROP, debug_gpu_ms=DROP,
                                          hull_health=DROP)))
        self.assertEqual((m["qt"]["eta_s"], m["qt"]["distance_m"], m["debug"]["gpu_ms"], m["hull"]), (None,) * 4)
        self.assertIsNone(m["texts"]["destination"])
        self.assertEqual(m["qt"]["state"], "traveling")

    def test_on_foot_the_ships_blocks_are_none(self):
        r = readings(locomotion="ON_FOOT", in_vehicle=False, crew_role=DROP)
        m = sampled(SdkStandIn(r=r))
        self.assertEqual((m["seat"], m["qt"], m["shields"], m["hull"]), ("foot", None, None, None))
        self.assertEqual((m["crime"], m["armistice"]), (2, True))
        self.assertIsNone(m["texts"]["destination"])
        self.assertEqual(m["texts"]["place"], "Invented Outpost")

    def test_one_level_of_hierarchy_is_the_system_alone(self):
        m = sampled(SdkStandIn(o=other(hierarchy=("Stanton",))))
        self.assertEqual((m["texts"]["system"], m["texts"]["place"]), ("Stanton", None))


class Ranges(unittest.TestCase):
    def one(self, **kw):
        return sampled(SdkStandIn(**kw))

    def test_a_fraction_of_1_2(self):
        m = self.one(r=readings(shield_level=1.2, hull_health=1.2, qt_spool_frac=1.2))
        self.assertEqual((m["shields"]["level"], m["hull"], m["qt"]["spool"]), (None, None, None))

    def test_three_faces_and_a_bad_face(self):
        self.assertIsNone(self.one(r=readings(shield_faces=[1.0, 1.0, 1.0]))["shields"]["faces"])
        self.assertIsNone(self.one(r=readings(shield_faces=[1.0, 1.5]))["shields"]["faces"])
        self.assertIsNone(self.one(r=readings(shield_faces=[1.0, "x"]))["shields"]["faces"])
        self.assertEqual(self.one(r=readings(shield_faces=[0.5, 0.25]))["shields"]["faces"], [0.5, 0.25])

    def test_crime_9_and_a_bool(self):
        self.assertIsNone(self.one(r=readings(crime_stat=9))["crime"])
        self.assertIsNone(self.one(r=readings(crime_stat=True))["crime"])
        self.assertEqual(self.one(r=readings(crime_stat=0))["crime"], 0)

    def test_eta_negative_and_too_far(self):
        m = self.one(r=readings(qt_eta_s=-1.0, qt_distance_m=2e13))
        self.assertEqual((m["qt"]["eta_s"], m["qt"]["distance_m"]), (None, None))
        self.assertIsNone(self.one(r=readings(qt_eta_s=86400.5))["qt"]["eta_s"])
        self.assertIsNone(self.one(r=readings(qt_eta_s=float("nan")))["qt"]["eta_s"])

    def test_words_outside_their_sets(self):
        m = self.one(r=readings(qt_state="WARPING", game_state="MENU"))
        self.assertEqual((m["qt"]["state"], m["game"]["state"]), (None, None))

    def test_debug_values_out_of_range(self):
        m = self.one(r=readings(debug_loss_pct=101.0, debug_vram_used_mb=8397.5, debug_fps=-1.0))
        self.assertEqual((m["debug"]["loss_pct"], m["debug"]["vram_used_mb"], m["debug"]["fps"]), (None,) * 3)

    def test_a_500_character_title_and_the_other_cuts(self):
        long = "T" * 500
        m = self.one(c=contract(title=long, giver_name=long, current_objective={"text": long}),
                     r=readings(jurisdiction=long, qt_destination=long), o=other(hierarchy=(long, long)))
        t = m["texts"]
        for key, cut in ro.TEXT_CUTS.items():
            self.assertEqual(t[key], "T" * (cut - 1) + "\u2026", key)
            self.assertEqual(len(t[key]), cut, key)
        self.assertEqual((ro.TEXT_CUTS["place"], ro.TEXT_CUTS["contract_title"], ro.TEXT_CUTS["contract_giver"],
                          ro.TEXT_CUTS["contract_objective"], ro.TEXT_CUTS["jurisdiction"]), (48, 60, 40, 120, 48))

    def test_a_text_as_long_as_its_cut_is_whole_and_a_cut_one_drops_the_space_before_the_mark(self):
        cut = ro.TEXT_CUTS["contract_title"]
        self.assertEqual(self.one(c=contract(title="T" * cut))["texts"]["contract_title"], "T" * cut)
        self.assertEqual(self.one(c=contract(title="T" * (cut - 3) + "  tail"))["texts"]["contract_title"],
                         "T" * (cut - 3) + "\u2026")

    def test_a_text_with_control_characters(self):
        m = self.one(c=contract(title="Invented\x00 Con\u202etract\tTitle\n"))
        self.assertEqual(m["texts"]["contract_title"], "Invented Contract Title")
        m = self.one(c=contract(title="\x00\u202e \t"))
        self.assertIsNone(m["texts"]["contract_title"], "nothing left: None")
        m = self.one(c=contract(title=5))
        self.assertIsNone(m["texts"]["contract_title"])

    def test_cigs_texts_only_as_short_printable_ascii(self):
        for bad in ("12345678901234567", "", "5\u00a012", "5:1\n", 512, None):
            m = self.one(f=fields(qt_eta={"v": 1, "text": bad}))
            self.assertIsNone(m["qt"]["eta_text"], repr(bad))
        self.assertIsNone(self.one(f=fields(qt_dist=None))["qt"]["distance_text"])
        self.assertEqual(self.one(f=fields(qt_eta={"v": 1, "text": "1234567890123456"}))["qt"]["eta_text"],
                         "1234567890123456")

    def test_ends_in_s_is_on_the_frames_game_clock(self):
        m = self.one(o=other(game_ms=ENDS_MS + 5000))
        self.assertEqual(m["contract"]["ends_in_s"], 0, "past: 0, never negative")
        m = self.one(o=other(game_ms=GAME_MS - 10_000_000))
        self.assertEqual(m["contract"]["ends_in_s"], 10872)
        m = self.one(o={"header": {"sequence": 1}})
        self.assertIsNone(m["contract"]["ends_in_s"], "no game time: not the PC's clock")
        m = self.one(c=contract(ends_at_unix_ms=DROP))
        self.assertIsNone(m["contract"]["ends_in_s"])
        self.assertEqual(m["contract"]["done"], 2)

    def test_counts_default_to_zero_and_stay_in_range(self):
        m = self.one(c=contract(objectives_completed=DROP, objectives_total=DROP))
        self.assertEqual((m["contract"]["done"], m["contract"]["total"]), (0, 0))
        m = self.one(c=contract(objectives_total=10_000))
        self.assertIsNone(m["contract"]["total"])


class Waiting(unittest.TestCase):
    """Stage BM (plan T1009 K8): the frame says a contract is tracked before its details arrive."""

    def test_a_tracked_revision_with_no_latched_contract_is_waiting(self):
        m = sampled(SdkStandIn(o=other(tracked={"revision": 4}), c={}))
        self.assertEqual(m["contract"], {"revision": 4, "done": None, "total": None, "ends_in_s": None, "waiting": True})
        self.assertEqual((m["texts"]["contract_title"], m["texts"]["contract_giver"], m["texts"]["contract_objective"]),
                         (None,) * 3)

    def test_a_latched_contract_beside_a_frames_revision_is_not_waiting(self):
        m = sampled(SdkStandIn(o=other(tracked={"revision": 4})))
        self.assertEqual(m["contract"], EXPECTED["contract"])

    def test_no_revision_is_no_contract(self):
        for tracked in ({"revision": 0}, {"revision": -1}, {"revision": True}, {"revision": "4"}, {"revision": 4.0},
                        {"revision": None}, {}, None, 4, DROP):
            self.assertIsNone(sampled(SdkStandIn(o=other(tracked=tracked), c={}))["contract"], repr(tracked))


class TextsSetting(unittest.TestCase):
    def test_texts_false_leaves_texts_out(self):
        m = sampled(texts=False)
        self.assertNotIn("texts", m)
        self.assertEqual(m["qt"], EXPECTED["qt"])
        for v in CANARY_TEXTS:
            self.assertNotIn(v, json.dumps(m))

    def test_only_true_lets_texts_in(self):
        for v in (None, 1, "true"):
            self.assertNotIn("texts", sampled(texts=v), repr(v))

    def test_the_setting(self):
        kinds = (("object", {"telemetry": {"texts": False}}), ("object", {"telemetry": {"texts": True}}),
                 ("object", {"telemetry": {}}), ("object", {}))
        got = [config.telemetry_texts(config.telemetry_setting(k, raw)) for k, raw in kinds]
        self.assertEqual(got, [False, True, True, True])
        bad = config.telemetry_setting("object", {"telemetry": {"texts": "no"}})
        self.assertEqual((bad["enabled"], "telemetry.texts" in bad["refused"]), (False, True))
        self.assertEqual(config.telemetry_setting("object", {"telemetry": {"enabled": True}}), {"enabled": True},
                         "a file that does not name it gives today's block")


def canary_reader():
    o = other(hierarchy=("CanarySystemHarbor", "CanaryPlaceWalnut"))
    o["actor"]["state"]["player_name"] = "CanaryPlayerName"
    o["game"] = {"debug": {"shard_id": "CanaryShardId", "shard_name": "CanaryShardName"}}
    c = contract(title="CanaryTitleBirch", giver_name="CanaryGiverAlder",
                 current_objective={"text": "CanaryObjectiveMaple"}, contract_id="CanaryContractId")
    r = readings(jurisdiction="CanaryLawCedar", qt_destination="CanaryDestinationPine")
    return SdkStandIn(r=r, o=o, c=c)


class Privacy(trs.RoCase):
    """R-B1, R-B2 and R-B3 through a service turn."""

    def service_with(self, reader, **kw):
        live = ro.Readouts(reader=reader, clock=Clock())
        live.allow = lambda on, port=None, bridge=None: ro.Readouts.allow(live, True, 50051)
        svc = self.started(trs.RUN_A, live, **kw)
        for _ in range(3):
            live._clock.t += 1.5
            self.turn(svc)
        return svc, live

    def test_r_b1_the_trade_desks_request_holds_no_stream_text(self):
        svc, live = self.service_with(canary_reader())
        m = svc._ro_model
        self.assertEqual(m["texts"]["place"], CANARY_PLACE, "the model carries the texts")
        ship, _ = svc._td_ship()
        req = tradelib.commands(ship, svc._td_place(), m.get("balance"), "trade.py", holds=None,
                                system=svc._td_system())
        text = json.dumps(req, default=str)
        for v in CANARY_TEXTS:
            self.assertNotIn(v, text)

    def test_r_b2_the_private_paths_stay_out(self):
        svc, live = self.service_with(canary_reader())
        page = json.dumps(trs.board(svc))
        sample = json.dumps(live.sample())
        for v in PRIVATE_CANARIES:
            self.assertNotIn(v, sample)
            self.assertNotIn(v, page)

    def test_r_b3_texts_are_in_no_log_status_record_or_recording(self):
        svc, live = self.service_with(canary_reader(), record={"enabled": True})
        self.assertEqual(svc._ro_model["texts"]["contract_title"], "CanaryTitleBirch")
        status = json.dumps(svc.status(), default=str)
        svc._rec_stop()                                 # the recording's writer flushes and lets go
        svc._rec_join()
        getattr(svc.recorder, "join", lambda *a: True)(3.0)
        found, tel = [], False
        for path in Path(self.inst.data).rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                found += [(str(path), v) for v in CANARY_TEXTS if v.encode("utf-8") in data]
                tel = tel or (b'"DRAK_Golem"' in data and b'"tel"' in data)
        self.assertTrue(tel, "a recording with the stream's readings was written (so the scan can fail)")
        self.assertEqual(found, [])
        for v in CANARY_TEXTS:
            self.assertNotIn(v, status)


# --------------------------------------------------------------------------- the real layout

def printed_frame():
    """The plan's invented frame as the bridge prints it (proto3 JSON, full enum names)."""
    return {"header": {"sequence": 7, "game_time_unix_ms": GAME_MS},
            "actor": {"state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "crew_role": "ACTOR_CREW_ROLE_PILOT",
                                "uec_balance": 4321, "crime_stat": 2, "player_name": "CanaryPlayerName",
                                "location": {"hierarchy": [{"id": "a", "display_name": "Stanton"},
                                                           {"id": "b", "display_name": "Invented Moon"},
                                                           {"id": "c", "display_name": "Invented Outpost"}],
                                             "jurisdiction": {"id": "j", "display_name": "Invented Law"},
                                             "armistice_zone": True}}},
            "vehicle": {"state": {"name": "Invented Golem", "class_name": "DRAK_Golem",
                                  "shields": {"level": 0.82, "faces": [1.0, 0.4, 0.9, 0.9]}, "health": 0.97,
                                  "quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_TRAVELING", "spool_ratio": 1.0,
                                                     "calibration_ratio": 1.0,
                                                     "destination": {"id": "d", "display_name": "Invented Station"},
                                                     "eta_seconds": 312.0, "remaining_distance_m": 4.12e10}}},
            "game": {"state": "GAME_STATE_IN_GAME", "menu_open": False,
                     "debug": {"fps": 58.0, "frame_time_ms": 17.2, "main_thread_ms": 11.5, "render_thread_ms": 8.2,
                               "gpu_ms": 9.1, "vram": {"used_mb": 8397, "budget_mb": 10240},
                               "network": {"ping_ms": 64.0, "packet_loss_percent": 0.4},
                               "server": {"fps": 28.0}, "shard_id": "CanaryShardId", "shard_name": "CanaryShardName"}}}


class RealPath(unittest.TestCase):
    """The table's paths against the real layout: a printed frame -> Layout.sparse -> Readings.build."""

    def test_every_entry_compiles_and_the_model_holds_every_new_key(self):
        lay = tl.real_layout_or_skip(self)
        rdg = tr.Readings(lay, lay.frame)
        self.assertEqual(rdg.missing, [])
        snap = rdg.build(lay.sparse(printed_frame()))
        snap.pop("events", None)
        r = snap["readings"]
        # floats of a `float` field come back as float32 to 7 digits: the model rounds them
        self.assertEqual(r["qt_state"], "TRAVELING")
        self.assertEqual(r["game_state"], "IN_GAME")
        m = ro.clean(snap, sdk={"contract": contract(), "fields": fields(), "texts": True})
        self.assertEqual({k: b_of(m)[k] for k in ("qt", "crime", "armistice", "game", "contract", "texts")},
                         {k: EXPECTED[k] for k in ("qt", "crime", "armistice", "game", "contract", "texts")})
        self.assertEqual(b_of(m)["debug"], EXPECTED["debug"])
        self.assertEqual((m["shields"], m["hull"]), (EXPECTED["shields"], EXPECTED["hull"]))
        for v in PRIVATE_CANARIES[:3]:
            self.assertNotIn(v, json.dumps(snap))

    def test_a_printed_frames_tracked_revision_reaches_the_model(self):
        """Stage BM's `waiting` from the printed frame: the revision is in the snapshot's `other` tree."""
        lay = tl.real_layout_or_skip(self)
        frame = printed_frame()
        frame["actor"]["state"]["tracked_contract"] = {"revision": 4}
        snap = tr.Readings(lay, lay.frame).build(lay.sparse(frame))
        m = ro.clean(snap, sdk={"contract": None, "fields": None, "texts": True})
        self.assertEqual((m["contract"]["revision"], m["contract"]["waiting"]), (4, True))


class EndToEnd(unittest.TestCase):
    """`scbridge-mock.exe --replay` of a capture of invented frames carrying every new field once,
    through the real bridge (`SdkReader`) and `Readouts`: the model shows each."""

    def test_the_mock_replays_every_new_field(self):
        if not (BIN / "scbridge.exe").is_file() or not (BIN / "scbridge-mock.exe").is_file():
            self.skipTest("scsdk/bin has no scbridge.exe and scbridge-mock.exe (tools/scsdk.py build)")
        lay = tl.real_layout_or_skip(self)
        frames = [_ordinals(lay, dict(printed_frame(), header={"sequence": i + 1, "game_time_unix_ms": GAME_MS}))
                  for i in range(40)]
        tmp = Path(tempfile.mkdtemp(prefix="b1-e2e-"))
        cap = tmp / "capture.bin"
        cap.write_bytes(wire_lib.capture(wire_lib.encode(lay, lay.frame, f) for f in frames))
        live = tmp / "LIVE"
        live.mkdir()
        (live / "user.cfg").write_text("server.game.telemetry.passphrase = Invented-B1-Passphrase-4K\n",
                                       encoding="utf-8")       # as test_telemetry_sdk's Base writes it
        pp = tmp / "passphrase.txt"
        pp.write_text("Invented-B1-Passphrase-4K", encoding="utf-8")
        mock = subprocess.Popen([str(BIN / "scbridge-mock.exe"), "--passphrase-file", str(pp), "--interval-ms", "50",
                                 "--replay", str(cap), "--after", "freeze"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        reader = None
        try:
            first = json.loads(mock.stdout.readline().decode("utf-8"))
            port = int(first["addr"].rsplit(":", 1)[1])
            reader = sdk.SdkReader(live, game_running=lambda: True, default_port=port)
            r = ro.Readouts(reader=reader)
            r.allow(True, port)
            r.start()
            m, end = None, time.monotonic() + 15
            while time.monotonic() < end:
                m = r.sample()
                if m and m.get("qt") and m.get("shields") and m.get("debug"):
                    break
                time.sleep(0.2)
            self.assertTrue(m and m.get("qt"), "no model with stage B's keys: %r / %r" % (m, reader.status()))
            want = dict(EXPECTED, qt=dict(EXPECTED["qt"], distance_text="41.20 Gm"))
            for k in ("qt", "shields", "hull", "crime", "armistice", "game", "debug"):
                self.assertEqual(b_of(m)[k], want[k], k)
            self.assertEqual({k: m["texts"][k] for k in ("place", "system", "jurisdiction", "destination")},
                             {k: EXPECTED["texts"][k] for k in ("place", "system", "jurisdiction", "destination")})
            self.assertEqual(m["qt"]["eta_text"], "5:12")
            # CIG's own formatter (R-B6): "41.20 Gm", where plan 5.4's invented example has "41.2 Gm"
            self.assertEqual(m["qt"]["distance_text"], "41.20 Gm")
            self.assertEqual(m["shields"]["text"], "82%")
            r.stop()
            self.assertTrue(r.join(8))
        finally:
            mock.stdin.close()
            mock.stdout.read()
            mock.wait(10)


def _ordinals(lay, tree, mname=None):
    """`tree` with each enum word as its ordinal and int64s as ints (wire_lib.encode's input)."""
    mname = mname or lay.frame
    out = {}
    for f in lay.messages[mname].values():
        if f.name not in tree:
            continue
        v = tree[f.name]
        if f.type == tl.proto.T_MESSAGE:
            out[f.name] = [_ordinals(lay, x, f.type_name) for x in v] if f.repeated else _ordinals(lay, v, f.type_name)
        elif f.type == tl.proto.T_ENUM:
            names = {name: int(no) for no, name in lay.enums[f.type_name].items()}
            out[f.name] = names[v] if v in names else next(int(no) for no, name in lay.enums[f.type_name].items()
                                                           if v.endswith(name))
        else:
            out[f.name] = v
    return out


if __name__ == "__main__":
    unittest.main()
