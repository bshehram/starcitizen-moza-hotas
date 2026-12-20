"""Stage EM of plan T1049 (its section 6): every other field of 5.0's stream in `Readouts`' model.

One invented frame that carries every field (`printed_frame`, as CIG's bridge prints it) is the model of
plan 6.2 key for key (`EXPECTED`), through the readings written out here (`READINGS`, held equal to what
the table makes of the frame over the real layout) and through the stand-in stream and the real bridge.
Then each rule: the pinned sets of keys, the absent messages, each range's edges, each word table, the model
without `sdk` unchanged (R-E2, by hashes made from the code before this stage), hostile values (R-E3), no
entity id and no text out of its place (R-E4), the warnings (R-E8), the force feedback count (R-E12), the
recording's kinds, and what the force feedback service reads. Every value, name and text here is invented."""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import scdash_testlib as lib          # noqa: F401 - puts the package on the path
import test_readouts_fields as tf
import test_readouts_service as trs
import test_telemetry_layout as tl
import wire_lib
from test_recordread import PRESS, RUN, TZ, Build, Case as RecCase

from scdash import readouts as ro, recorder, recordread, telemetry_readings as tr, telemetry_sdk as sdk

DROP = tf.DROP
GAME_MS = 1_797_689_161_000                       # the frame's game clock (invented)
UNIVERSE_MS = 32_100_000_000_000                  # the universe clock (invented)
ID_A, ID_B = "123456789012", "987654321098"       # invented entity ids
DEPLOY = "VEHICLE_COMPONENT_DEPLOYMENT_STATE_"
LAMP = "VehicleAnnunciator.AnnunciatorState"


# --------------------------------------------------------------------------- the invented frame

def printed_frame():
    """Every message and field of 5.0's frame once, as the bridge prints it, with the plan's invented values."""
    can = lambda on, can=True: {"enabled": can, "active": on}                           # noqa: E731
    return {
        "header": {"sequence": 139121, "game_time_unix_ms": GAME_MS},
        "actor": {"state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "crew_role": "ACTOR_CREW_ROLE_PILOT",
                            "seat_name": "CanarySeatFir_" + ID_B, "uec_balance": 4321, "crime_stat": 2,
                            "location": {"hierarchy": [{"id": "a", "display_name": "Stanton"},
                                                       {"id": "b", "display_name": "Invented Outpost"}],
                                         "armistice_zone": True}},
                  "vitals": {"health": {"current": 100.0, "max": 100.0}, "oxygen": {"current": 1.0, "max": 1.0},
                             "hunger": {"current": 97.94, "max": 100.0}, "thirst": {"current": 76.9, "max": 100.0},
                             "body_temperature": {"current": 36.5, "max": 100.0}, "heart_rate": 61.0,
                             "gravity": 1.0003, "pressure": 1.0, "intoxication_level": 0},
                  "environment": {"external_temperature": 21.0, "ambient_radiation_rate": 0.0,
                                  "breathable_atmosphere": True}},
        "vehicle": {"state": {
            "name": "Invented Golem", "class_name": "DRAK_Golem", "manufacturer": "Invented Maker",
            "type": "VEHICLE_TYPE_SPACESHIP", "lights_enabled": True, "health": 0.97,
            "doors": {"open_state": "DOOR_OPEN_STATE_CLOSED", "lock_state": "DOOR_LOCK_STATE_LOCKED"},
            "annunciators": {n: "ANNUNCIATOR_STATE_" + w for n, w in (
                ("pwr", "NOMINAL"), ("wpn", "NOMINAL"), ("thr", "MAJOR_ON"), ("shld", "OFF"), ("cool", "OFF"),
                ("qdrv", "NOMINAL"), ("radr", "MINOR_ON"), ("prox", "NOMINAL"), ("hit", "MAJOR_FLASHING"),
                ("misl", "NOMINAL"))},
            "flight": {
                "state": {"is_landed": False, "gear": DEPLOY + "RETRACTED", "vtol": DEPLOY + "RETRACTED",
                          "transformation": DEPLOY + "DEPLOYED"},
                "settings": {"ifcs_coupled": can(True), "ifcs_esp": can(False), "ifcs_gravity_compensation": can(True),
                             "ifcs_g_safe": can(True), "ifcs_cruise_mode": can(False, False),
                             "ifcs_spacebreak_enables_boost": True, "ifcs_speed_limiter": can(True),
                             "ifcs_proximity_assist": can(False), "ifcs_proximity_assist_landing": can(False),
                             "ifcs_stability": can(True), "ifcs_core": can(True), "advanced_hud_enabled_scm": True,
                             "advanced_hud_enabled_nav": True, "advanced_hud_labels": True, "course_prediction": True,
                             "ifcs_wind_compensation": can(False), "ifcs_g_safe_disabled_by_boost": True,
                             "ifcs_command_behaviour": can(False), "flight_light_amplification": False},
                "instruments": {"speed": 120.0, "hydrogen_fuel": 0.75, "quantum_fuel": 0.5,
                                "g_meter": {"current": 1.2, "max": 6.8},
                                "boost": {"engaged": False, "output": 0.0, "reserves": 0.74, "critical": False},
                                "altitude": 1250.0, "radar_altitude": 312.4, "vertical_speed_indicator": -3.2,
                                "atmospheric_density": 1.104, "heading": 271.5}},
            "power": {f: f != "gravity_generators" for f in ro.POWER_FLAGS},
            "shields": {"level": 0.82, "faces": [0.82]},
            "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM", "spooled": True},
            "quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_IDLE", "spool_ratio": 0.0, "calibration_ratio": 0.0}}},
        "weapons": {"settings": {"gimbals_locked": True}, "preset_index": 0, "preset_name": "Invented Preset",
                    "weapons": [{"name": "INVT_LaserRepeater_S1_" + ID_A, "is_powered": True, "ready_to_fire": True,
                                 "contained_in_preset": True},
                                {"name": "INVT_LaserRepeater_S1_" + ID_B, "is_powered": True, "ready_to_fire": True,
                                 "contained_in_preset": False}],
                    "countermeasures": [{"type": "COUNTERMEASURE_TYPE_DECOY", "amount": 24}]},
        "game": {"state": "GAME_STATE_IN_GAME", "menu_open": False, "game_mode": "SC_Default",
                 "debug": {"fps": 58.0, "frame_time_ms": 17.2, "main_thread_ms": 11.5, "render_thread_ms": 8.2,
                           "gpu_ms": 9.1, "vram": {"used_mb": 8397, "budget_mb": 10240},
                           "network": {"ping_ms": 64.0, "packet_loss_percent": 0.4, "bits_per_second_in": 850000,
                                       "bits_per_second_out": 64000},
                           "server": {"fps": 28.0, "min_frame_time_ms": 21.4, "max_frame_time_ms": 96.8,
                                      "hitch_count": 3},
                           "universe_time_unix_ms": UNIVERSE_MS}}}


# The readings the table makes of the fields stage EM adds or words (RealLayout holds them to `printed_frame`).
READINGS = {
    "landed": False, "transformation": "DEPLOYED", "altitude_m": 1250.0, "radar_altitude_m": 312.4,
    "vertical_speed_mps": -3.2, "heading_deg": 271.5, "g_force": 1.2, "g_limit": 6.8, "atmospheric_density": 1.104,
    "boost_engaged": False, "boost_output_frac": 0.0, "boost_reserves_frac": 0.74, "boost_critical": False,
    "coupled": True, "esp": False, "gravity_compensation": True, "g_safe": True, "cruise": False, "speed_limiter": True,
    "proximity_assist": False, "proximity_assist_landing": False, "stability": True, "ifcs_core": True,
    "wind_compensation": False, "command_behaviour": False,
    "coupled_available": True, "esp_available": True, "gravity_compensation_available": True, "g_safe_available": True,
    "cruise_available": False, "speed_limiter_available": True, "proximity_assist_available": True,
    "proximity_assist_landing_available": True, "stability_available": True, "ifcs_core_available": True,
    "wind_compensation_available": True, "command_behaviour_available": True,
    "spacebrake_boost": True, "g_safe_off_by_boost": True, "hud_scm": True, "hud_nav": True, "hud_labels": True,
    "course_prediction": True,
    "power_powerplants": True, "power_engines": True, "power_weapons": True, "power_coolers": True,
    "power_life_support": True, "power_gravity_generators": False, "power_sensors": True,
    "power_shield_generators": True, "power_shield_emitters": True,
    "warn_pwr": "NOMINAL", "warn_wpn": "NOMINAL", "warn_thr": "MAJOR_ON", "warn_shld": "OFF", "warn_cool": "OFF",
    "warn_qdrv": "NOMINAL", "warn_radr": "MINOR_ON", "warn_prox": "NOMINAL", "warn_hit": "MAJOR_FLASHING",
    "warn_misl": "NOMINAL",
    "doors_open": "CLOSED", "doors_locked": "LOCKED",
    "weapon_preset_index": 0, "weapon_preset": "Invented Preset",
    "wpn_fallback_convergence": False, "wpn_magnified_ui": False, "wpn_precision_lines": False,
    "wpn_staggered_fire": False, "wpn_lag_pips": False, "wpn_single_pips": False, "wpn_fading_pips": False,
    "wpn_gimbals_locked": True,
    "health": 100.0, "health_max": 100.0, "oxygen_frac": 1.0, "oxygen_max": 1.0, "hunger": 97.94, "hunger_max": 100.0,
    "thirst": 76.9, "thirst_max": 100.0, "body_temperature_c": 36.5, "body_temperature_max": 100.0,
    "heart_rate_bpm": 61.0, "gravity_g": 1.0003, "pressure_atm": 1.0, "intoxication": 0,
    "external_temperature_c": 21.0, "radiation_rate": 0.0, "breathable": True,
    "in_turret": False, "game_mode": "SC_Default", "frame_sequence": 139121,
    "debug_net_in_bps": 850000, "debug_net_out_bps": 64000, "debug_server_min_ms": 21.4, "debug_server_max_ms": 96.8,
    "debug_server_hitches": 3, "debug_universe_ms": UNIVERSE_MS,
    "vehicle_entity": "Invented Golem", "vehicle_manufacturer": "Invented Maker", "vehicle_type": "SPACESHIP",
    "lights_on": True, "light_amplification": False, "speed_mps": 120.0, "fuel_hydrogen_frac": 0.75,
    "fuel_quantum_frac": 0.5, "gear": "RETRACTED", "qt_state": "IDLE", "master_mode": "SCM"}
CIG_FIELDS = {"alt": "1,250 m", "heading": "271.5\u00b0", "g_current": "1.2 G", "heart_rate": "61 BPM",
              "pressure": "1013 hPa", "atmo_density": "1.104 kg/m\u00b3", "radar_alt": "\u2014", "ann_thr": "MAJOR ON"}

# Plan 6.2's example, written out, with this frame's values.
EXPECTED = {
    "flight": {"landed": False, "altitude_m": 1250.0, "radar_altitude_m": 312.4, "vertical_speed": -3.2, "heading": 271.5,
               "g": 1.2, "g_peak": 6.8, "density": 1.104,
               "boost": {"engaged": False, "output": 0.0, "reserves": 0.74, "critical": False},
               "transformation": "out"},
    "assists": {"coupled": {"can": True, "on": True}, "esp": {"can": True, "on": False},
                "gravity_compensation": {"can": True, "on": True}, "g_safe": {"can": True, "on": True},
                "cruise": {"can": False, "on": False}, "speed_limiter": {"can": True, "on": True},
                "proximity_assist": {"can": True, "on": False}, "proximity_assist_landing": {"can": True, "on": False},
                "stability": {"can": True, "on": True}, "ifcs_core": {"can": True, "on": True},
                "wind_compensation": {"can": True, "on": False}, "command_behaviour": {"can": True, "on": False},
                "spacebrake_boost": True, "g_safe_off_by_boost": True, "hud_scm": True, "hud_nav": True,
                "hud_labels": True, "course_prediction": True},
    "systems": {"power": {"powerplants": True, "engines": True, "weapons": True, "coolers": True, "life_support": True,
                          "gravity_generators": False, "sensors": True, "shield_generators": True,
                          "shield_emitters": True},
                "lamps": {"pwr": "nominal", "wpn": "nominal", "thr": "major", "shld": "off", "cool": "off",
                          "qdrv": "nominal", "radr": "minor", "prox": "nominal", "hit": "major_flashing",
                          "misl": "nominal"},
                "doors": {"open": "closed", "lock": "locked"}},
    "weapons": {"preset": 1, "ready": 2, "total": 2, "more": 0,
                "list": [{"class": "INVT_LaserRepeater_S1", "powered": True, "ready": True, "in_preset": True},
                         {"class": "INVT_LaserRepeater_S1", "powered": True, "ready": True, "in_preset": False}],
                "settings": {"fallback_convergence": False, "magnified_ui": False, "precision_lines": False,
                             "staggered_fire": False, "lag_pips": False, "single_pips": False, "fading_pips": False,
                             "gimbals_locked": True}},
    "vitals": {"health": {"now": 100.0, "max": 100.0}, "oxygen": {"now": 1.0, "max": 1.0},
               "hunger": {"now": 97.9, "max": 100.0}, "thirst": {"now": 76.9, "max": 100.0}, "body_temp_c": 36.5,
               "heart_rate": 61.0, "intoxication": 0},
    "surroundings": {"gravity_g": 1.0, "pressure_atm": 1.0, "external_temp_c": 21.0, "radiation": 0.0,
                     "breathable": True},
    "me": {"locomotion": "seated", "role": "pilot", "turret": False, "turret_lamp": None},
    "stream": {"sequence": 139121, "game_time_ms": GAME_MS, "last_event": None,
               "events": {"spawn": 0, "dead": 0, "enter_seat": 0, "leave_seat": 0, "respawn": 0, "downed": 0},
               "force_feedback": 0},
    "cig": CIG_FIELDS,
}
EXPECTED_DEBUG = {"fps": 58.0, "frame_ms": 17.2, "main_ms": 11.5, "render_ms": 8.2, "gpu_ms": 9.1, "vram_used_mb": 8397,
                  "vram_budget_mb": 10240, "ping_ms": 64.0, "loss_pct": 0.4, "server_fps": 28.0,
                  "net_in_bps": 850000, "net_out_bps": 64000, "server_min_ms": 21.4, "server_max_ms": 96.8,
                  "server_hitches": 3, "universe_ms": UNIVERSE_MS}
EXPECTED_GAME = {"state": "in_game", "menu": False, "mode": "SC_Default"}
EXPECTED_TEXTS = {"ship": "Invented Golem", "maker": "Invented Maker", "preset": "Invented Preset"}
# The pinned sets (lead's ruling, Dec 19: test_readouts_fields.py compares stage B's own keys, the whole sets are
# here): a key nobody put there fails.
MODEL_KEYS = tf.TODAY_KEYS | tf.STAGE_B_KEYS | set(EXPECTED) | {"warnings"}
INNER_KEYS = {"debug": set(EXPECTED_DEBUG), "game": set(EXPECTED_GAME),
              "texts": set(tf.EXPECTED["texts"]) | set(EXPECTED_TEXTS)}
NEW_READINGS = (
    "health_max oxygen_max hunger_max thirst_max body_temperature_max heart_rate_bpm gravity_g pressure_atm intoxication "
    "external_temperature_c radiation_rate breathable atmospheric_density boost_output_frac transformation "
    "coupled_available esp_available gravity_compensation_available g_safe_available cruise_available "
    "speed_limiter_available proximity_assist_available proximity_assist_landing_available stability_available "
    "ifcs_core_available wind_compensation_available command_behaviour_available gravity_compensation cruise "
    "proximity_assist proximity_assist_landing stability ifcs_core wind_compensation command_behaviour spacebrake_boost "
    "g_safe_off_by_boost hud_scm hud_nav hud_labels course_prediction weapon_preset_index wpn_fallback_convergence "
    "wpn_magnified_ui wpn_precision_lines wpn_staggered_fire wpn_lag_pips wpn_single_pips wpn_fading_pips "
    "wpn_gimbals_locked in_turret turret_light_amplification game_mode debug_net_in_bps debug_net_out_bps "
    "debug_server_min_ms debug_server_max_ms debug_server_hitches debug_universe_ms frame_sequence").split()
NOT_RECORDED = {"game_mode", "debug_universe_ms", "frame_sequence"}


def weapon(name="INVT_LaserRepeater_S1_" + ID_A, **kw):
    """A weapon as the sparse form has it: a flag at False is not there."""
    return dict({"name": name, "is_powered": True, "ready_to_fire": True, "contained_in_preset": True}, **kw)


def full(**over):
    """The full frame's readings: `tf.readings()`' own with READINGS over them."""
    return tf.readings(**dict(READINGS, **over))


def other(weapons=DROP, **over):
    o = tf.other(game_ms=GAME_MS)
    o["weapons"] = {"weapons": [weapon(), weapon("INVT_LaserRepeater_S1_" + ID_B, contained_in_preset=False)]
                    if weapons is DROP else weapons}
    o.update(over)
    return {k: v for k, v in o.items() if v is not DROP}


def stand_in(r=None, o=None, f=None, c=None):
    f = {k: {"v": 1, "text": t} for k, t in (CIG_FIELDS if f is None else f).items()}
    return tf.SdkStandIn(r=full() if r is None else r, o=other() if o is None else o, f=dict(tf.fields(), **f), c=c)


def model(texts=True, **kw):
    """`clean()` with `sdk` of one snapshot: no memory, so no `warnings` and no counts."""
    s = stand_in(**kw)
    return ro.clean(s.snap, sdk={"contract": s.contract_v, "fields": s.fields_v, "texts": texts})


# --------------------------------------------------------------------------- R-E2

def bare_snapshots():
    """The snapshots test_readouts_fields.py gives `clean()` without `sdk` (its stand-in's, and what its cases make of
    it), and the full frame's: name -> snapshot."""
    foot = dict(locomotion="ON_FOOT", in_vehicle=False, crew_role=DROP)
    return {
        "stage B's": tf.SdkStandIn().snap,
        "on foot": tf.SdkStandIn(r=tf.readings(**foot)).snap,
        "stage B's messages absent": tf.SdkStandIn(r=tf.readings(**{k: DROP for k in ro.STAGE_B}),
                                                   o=tf.other(hierarchy=None)).snap,
        "every field": stand_in().snap,
        "every field, on foot": stand_in(r=full(**foot)).snap,
        "every field, a turret": stand_in(r=full(in_turret=True, turret_light_amplification=True)).snap,
        "hostile": stand_in(r=full(altitude_m=float("nan"), health="x", heart_rate_bpm=3.4e38)).snap,
    }


def digest(m):
    return hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16]


# `digest(ro.clean(snapshot))` of the code before this stage (commit 3ec557b), made before its first edit to
# readouts.py's model and from that commit's own export.
BEFORE = {
    "stage B's": "c84e05786da56b5a", "on foot": "44f63d104f1f6813", "stage B's messages absent": "6e6a00031826208b",
    "every field": "3341dc0052ed3a3d", "every field, on foot": "44f63d104f1f6813",
    "every field, a turret": "3341dc0052ed3a3d", "hostile": "3341dc0052ed3a3d",
}


class WithoutSdk(unittest.TestCase):
    """R-E2: `clean()` without `sdk` gives none of the new keys and, byte for byte, what it gave before."""

    def test_the_models_are_the_ones_pinned_before_the_stage(self):
        self.assertEqual({k: digest(ro.clean(v)) for k, v in bare_snapshots().items()}, BEFORE)

    def test_none_of_the_new_keys_is_there(self):
        for name, snap in bare_snapshots().items():
            self.assertEqual(set(ro.clean(snap)), tf.TODAY_KEYS, name)


# --------------------------------------------------------------------------- the model

FOOT = dict(locomotion="ON_FOOT", in_vehicle=False, crew_role=DROP)


class TheModel(unittest.TestCase):
    maxDiff = None

    def test_the_model_is_the_plans_example_key_for_key(self):
        m = model()
        self.assertEqual({k: m[k] for k in EXPECTED}, EXPECTED)
        self.assertEqual((m["debug"], m["game"]), (EXPECTED_DEBUG, EXPECTED_GAME))
        self.assertEqual({k: m["texts"][k] for k in EXPECTED_TEXTS}, EXPECTED_TEXTS)
        self.assertIs(m["ship"]["lamp"], False)

    def test_the_whole_sets_of_keys(self):
        m = tf.sampled(stand_in())
        self.assertEqual(set(m), MODEL_KEYS)
        for k, want in INNER_KEYS.items():
            self.assertEqual(set(m[k]), want, k)
        self.assertEqual(set(model()), MODEL_KEYS - {"warnings"}, "`warnings` has a memory: `sample()` alone gives it")

    def test_texts_only_with_the_setting_on_and_the_ships_two_only_with_a_ship(self):
        self.assertNotIn("texts", model(texts=False))
        self.assertNotIn("Invented", json.dumps(model(texts=False)))
        foot = model(r=full(**FOOT))
        self.assertEqual([foot["texts"][k] for k in ("ship", "maker", "preset")], [None, None, "Invented Preset"])

    def test_the_texts_are_cut(self):
        t = model(r=full(vehicle_entity="S" * 90, vehicle_manufacturer="M" * 90, weapon_preset="P" * 90))["texts"]
        self.assertEqual((t["ship"], t["maker"], t["preset"]), ("S" * 47 + "\u2026", "M" * 47 + "\u2026", "P" * 31 + "\u2026"))

    def test_the_lamp_is_the_turrets_in_a_manned_turret(self):
        for cockpit, turret in ((False, True), (True, False)):
            m = model(r=full(in_turret=True, turret_light_amplification=turret, light_amplification=cockpit,
                             crew_role="GUNNER"))
            self.assertIs(m["ship"]["lamp"], turret)
            self.assertEqual(m["me"], {"locomotion": "seated", "role": "gunner", "turret": True, "turret_lamp": turret})
        m = model(r=full(in_turret=False, turret_light_amplification=True, light_amplification=False))
        self.assertEqual((m["ship"]["lamp"], m["me"]["turret_lamp"]), (False, None), "no turret message: the cockpit's")


class RealLayout(unittest.TestCase):
    """The table's paths and the whole model from the printed frame, over the pinned protos' layout."""
    maxDiff = None

    def snapshot(self, frame=None):
        lay = tl.real_layout_or_skip(self)
        rdg = tr.Readings(lay, lay.frame)
        self.assertEqual(rdg.missing, [])
        return rdg.build(lay.sparse(frame or printed_frame()))

    def test_the_frames_readings_are_the_ones_written_out(self):
        r = self.snapshot()["readings"]
        self.assertEqual({k: r.get(k, "missing") for k in READINGS}, READINGS)
        self.assertNotIn("turret_light_amplification", r, "no turret message")

    def test_the_model_from_the_frame_is_the_example(self):
        m = ro.clean(self.snapshot(), sdk={"contract": None, "texts": True,
                                           "fields": {k: {"text": t} for k, t in CIG_FIELDS.items()}})
        self.assertEqual({k: m[k] for k in EXPECTED}, EXPECTED)
        self.assertEqual((m["debug"], m["game"]), (EXPECTED_DEBUG, EXPECTED_GAME))
        self.assertEqual({k: m["texts"][k] for k in EXPECTED_TEXTS}, EXPECTED_TEXTS)

    def test_a_turrets_frame(self):
        f = printed_frame()
        for lamp in (True, False):                                # the message at its default is still a message
            f["turret"] = {"light_amplification": lamp}
            r = self.snapshot(f)["readings"]
            self.assertEqual((r["in_turret"], r["turret_light_amplification"]), (True, lamp))

    def test_the_force_feedback_services_density_is_the_frames(self):
        """ffb/scffb/model.py reads the density from `other` and takes a missing one for 0.0 (no air): the table's
        own reading of it must leave it there (`in_other`)."""
        ffb = Path(__file__).resolve().parents[2] / "ffb"
        if not (ffb / "scffb" / "model.py").is_file():
            self.skipTest("no ffb/ beside the dashboard")
        sys.path.insert(0, str(ffb))
        self.addCleanup(sys.path.remove, str(ffb))
        from scffb import model as ffb_model
        got = ffb_model.Model().read(self.snapshot(), 1.0)
        self.assertEqual((got.atmospheric_density, got.weapons_ready, got.g_limit), (1.104, True, 6.8))


class Absent(unittest.TestCase):
    """R-B5: a block whose message is absent is None; what was not sent inside one is None."""

    def without(self, *names):
        return model(r=full(**{n: DROP for n in names}))

    def test_on_foot_the_ships_four_are_none_and_the_players_are_there(self):
        m = model(r=full(**FOOT))
        self.assertEqual([m[k] for k in ("flight", "assists", "systems", "weapons")], [None] * 4)
        self.assertEqual(m["me"], {"locomotion": "foot", "role": None, "turret": False, "turret_lamp": None})
        self.assertEqual((m["vitals"], m["surroundings"]), (EXPECTED["vitals"], EXPECTED["surroundings"]))

    def test_no_flight_message(self):
        m = self.without(*ro.FLIGHT_READ, *ro.ASSISTS_READ)
        self.assertEqual((m["flight"], m["assists"], m["systems"]), (None, None, EXPECTED["systems"]))

    def test_no_power_no_lamps_no_doors(self):
        for key, names in (("power", ["power_" + f for f in ro.POWER_FLAGS]), ("lamps", ["warn_" + n for n in ro.LAMP_NAMES]),
                           ("doors", ["doors_open", "doors_locked"])):
            self.assertEqual(self.without(*names)["systems"], dict(EXPECTED["systems"], **{key: None}))

    def test_no_weapons_part(self):
        self.assertIsNone(self.without(*ro.WEAPONS_READ)["weapons"])
        self.assertIsNone(model(r=full(**{n: DROP for n in ro.WEAPONS_READ}),
                                o={"header": {"game_time_unix_ms": GAME_MS}})["weapons"])

    def test_an_unarmed_ship_has_its_preset_and_settings(self):
        """T1054: the message is there with no weapon in it (the readings take every other field out of `other`)."""
        want = dict(EXPECTED["weapons"], ready=0, total=0, list=[])
        for o in ({"header": {"game_time_unix_ms": GAME_MS}}, other(weapons=[]), other(weapons=None)):
            self.assertEqual(model(o=o)["weapons"], want)

    def test_no_players_part(self):
        m = self.without(*ro.PLAYER_READ)
        self.assertEqual([m[k] for k in ("vitals", "surroundings", "me")], [None] * 3)
        m = ro.clean({"readings": {"balance_auec": 5}}, sdk={})
        self.assertIsNotNone(m["me"], "the player's part is there")

    def test_the_players_part_without_its_vitals(self):
        m = self.without(*(n for n in ro.PLAYER_READ if n not in ("locomotion", "crew_role", "balance_auec", "crime_stat")))
        none = {"now": None, "max": None}
        self.assertEqual(m["vitals"], {"health": none, "oxygen": none, "hunger": none, "thirst": none, "body_temp_c": None,
                                       "heart_rate": None, "intoxication": None})
        self.assertEqual((set(m["surroundings"].values()), m["me"]["role"]), ({None}, "pilot"))

    def test_no_debug_and_no_game_message(self):
        self.assertIsNone(self.without(*(n for n in full() if n.startswith("debug_")))["debug"])
        self.assertIsNone(self.without("game_state", "menu_open", "game_mode")["game"])

    def test_values_not_sent(self):
        m = self.without("altitude_m", "transformation", "boost_output_frac", "heart_rate_bpm", "doors_open",
                         "frame_sequence", "weapon_preset_index", "esp_available", "game_mode", "debug_net_in_bps")
        for path in ("flight.altitude_m", "flight.transformation", "flight.boost.output", "vitals.heart_rate",
                     "stream.sequence", "weapons.preset", "assists.esp.can", "game.mode", "debug.net_in_bps",
                     "systems.doors.open"):
            self.assertIsNone(at(m, path), path)
        self.assertEqual((m["systems"]["doors"]["lock"], m["assists"]["esp"]["on"]), ("locked", False))


# --------------------------------------------------------------------------- ranges and words

def at(m, path):
    for step in path.split("."):
        m = m[step]
    return m


# the model's value: its reading, the lowest and the highest that are values, a step past an edge, its decimals
RANGES = {
    "flight.altitude_m": ("altitude_m", -100000.0, 1e7, 1.0, 1),
    "flight.radar_altitude_m": ("radar_altitude_m", -100000.0, 1e7, 1.0, 1),
    "flight.vertical_speed": ("vertical_speed_mps", -100000.0, 100000.0, 0.1, 1),
    "flight.heading": ("heading_deg", 0.0, 360.0, 0.01, 1),
    "flight.g": ("g_force", -1000.0, 1000.0, 0.1, 1),
    "flight.g_peak": ("g_limit", -1000.0, 1000.0, 0.1, 1),
    "flight.density": ("atmospheric_density", 0.0, 1000.0, 0.001, 3),
    "flight.boost.output": ("boost_output_frac", 0.0, 1.0, 0.01, 4),
    "flight.boost.reserves": ("boost_reserves_frac", 0.0, 1.0, 0.01, 4),
    "vitals.health.now": ("health", 0.0, 100000.0, 0.1, 1), "vitals.health.max": ("health_max", 0.0, 100000.0, 0.1, 1),
    "vitals.oxygen.now": ("oxygen_frac", 0.0, 100000.0, 0.1, 4), "vitals.oxygen.max": ("oxygen_max", 0.0, 100000.0, 0.1, 4),
    "vitals.hunger.now": ("hunger", 0.0, 100000.0, 0.1, 1), "vitals.hunger.max": ("hunger_max", 0.0, 100000.0, 0.1, 1),
    "vitals.thirst.now": ("thirst", 0.0, 100000.0, 0.1, 1), "vitals.thirst.max": ("thirst_max", 0.0, 100000.0, 0.1, 1),
    "vitals.body_temp_c": ("body_temperature_c", -273.15, 10000.0, 0.1, 1),
    "vitals.heart_rate": ("heart_rate_bpm", 0.0, 1000.0, 0.1, 1),
    "vitals.intoxication": ("intoxication", 0, 3, 1, 0),
    "surroundings.gravity_g": ("gravity_g", 0.0, 1000.0, 0.001, 3),
    "surroundings.pressure_atm": ("pressure_atm", 0.0, 1000.0, 0.001, 3),
    "surroundings.external_temp_c": ("external_temperature_c", -273.15, 10000.0, 0.1, 1),
    "surroundings.radiation": ("radiation_rate", 0.0, 1e6, 0.001, 3),
    "weapons.preset": ("weapon_preset_index", 0, 63, 1, 0),
    "debug.net_in_bps": ("debug_net_in_bps", 0, 2 ** 40, 1, 0), "debug.net_out_bps": ("debug_net_out_bps", 0, 2 ** 40, 1, 0),
    "debug.server_min_ms": ("debug_server_min_ms", 0.0, 100000.0, 0.1, 1),
    "debug.server_max_ms": ("debug_server_max_ms", 0.0, 100000.0, 0.1, 1),
    "debug.server_hitches": ("debug_server_hitches", 0, 2 ** 32, 1, 0),
    "debug.universe_ms": ("debug_universe_ms", 0, 2 ** 53, 1, 0),
    "stream.sequence": ("frame_sequence", 0, 2 ** 53, 1, 0)}
HOSTILE = (float("nan"), float("inf"), float("-inf"), 3.4e38, -3.4e38, 10 ** 400, "12", "", True, None, [], {}, [1.0], b"1")


class Ranges(unittest.TestCase):
    """R-E3, and plan 6.2's ranges: both edges are values; a step past either, or a value that is no number, is None."""

    def test_both_edges_and_one_value_past_each(self):
        for path, (name, lo, hi, step, places) in RANGES.items():
            with self.subTest(path):
                for v in (lo, hi):
                    got = at(model(r=full(**{name: v})), path)
                    self.assertEqual(got, v + 1 if path == "weapons.preset" else round(v, places))
                    self.assertIs(type(got), type(lo))
                self.assertIsNone(at(model(r=full(**{name: lo - step})), path))
                self.assertIsNone(at(model(r=full(**{name: hi + step})), path))

    def test_hostile_values_are_none(self):
        for path, (name, *_) in RANGES.items():
            for v in HOSTILE:
                with self.subTest(path, v=repr(v)[:30]):
                    self.assertIsNone(at(model(r=full(**{name: v})), path))

    def test_every_reading_hostile_at_once_still_gives_a_model(self):
        for v in HOSTILE:
            r = dict(dict.fromkeys(full(), v), in_vehicle=True, locomotion="SEATED", crew_role="PILOT")
            m = model(r=r, o={"weapons": {"weapons": [v, {"name": v, "is_powered": v}]}, "header": v, "actor": v})
            self.assertEqual(m["seat"], "pilot", repr(v)[:30])
            self.assertEqual(json.loads(json.dumps(m, allow_nan=False)), m)

    def test_the_rounding(self):
        m = model(r=full(altitude_m=1250.06, heading_deg=271.46, atmospheric_density=1.10449, gravity_g=0.98765,
                         radiation_rate=0.41249, pressure_atm=0.99951, g_force=-0.04, oxygen_frac=0.54321,
                         boost_output_frac=0.123456, heart_rate_bpm=61))
        for path, want in (("flight.altitude_m", 1250.1), ("flight.heading", 271.5), ("flight.density", 1.104),
                           ("surroundings.gravity_g", 0.988), ("surroundings.radiation", 0.412),
                           ("surroundings.pressure_atm", 1.0), ("vitals.oxygen.now", 0.5432),
                           ("flight.boost.output", 0.1235)):
            self.assertEqual(at(m, path), want, path)
        self.assertEqual((json.dumps(m["flight"]["g"]), json.dumps(m["vitals"]["heart_rate"])), ("0.0", "61.0"))

    def test_flags_are_only_flags(self):
        for v in (1, 0, "true", None, 1.0):
            m = model(r=full(landed=v, esp=v, esp_available=v, power_coolers=v, breathable=v, hud_scm=v, wpn_lag_pips=v))
            for path in ("flight.landed", "assists.esp.can", "assists.esp.on", "systems.power.coolers",
                         "surroundings.breathable", "assists.hud_scm", "weapons.settings.lag_pips"):
                self.assertIsNone(at(m, path), (path, v))

    def test_the_frames_clock(self):
        for v, want in ((GAME_MS, GAME_MS), (0, 0), (2 ** 53, 2 ** 53), (2 ** 53 + 1, None), (-1, None), (1.5, None), (True, None)):
            self.assertEqual(model(o=other(header={"game_time_unix_ms": v}))["stream"]["game_time_ms"], want, repr(v))
        self.assertIsNone(model(o=other(header=DROP))["stream"]["game_time_ms"])

    def test_the_game_mode(self):
        for v, want in (("SC_Default", "SC_Default"), ("E" * 32, "E" * 32), ("E" * 33, None), ("SC Default", None),
                        ("", None), ("Caf\u00e9", None), ("SC_Default\n", None), (5, None)):
            self.assertEqual(model(r=full(game_mode=v))["game"]["mode"], want, repr(v))


class Words(unittest.TestCase):
    """Each word table, and words outside it (None)."""

    TABLES = (
        ("systems.lamps.misl", "warn_misl", {"NOMINAL": "nominal", "OFF": "off", "MINOR_FLASHING": "minor_flashing",
                                             "MINOR_ON": "minor", "MAJOR_FLASHING": "major_flashing", "MAJOR_ON": "major"}),
        ("systems.doors.open", "doors_open", {"OPENED": "open", "CLOSED": "closed"}),
        ("systems.doors.lock", "doors_locked", {"LOCKED": "locked", "UNLOCKED": "unlocked"}),
        ("flight.transformation", "transformation", {"RETRACTED": "in", "DEPLOYED": "out", "RETRACTING": "moving",
                                                     "DEPLOYING": "moving"}),
        ("me.role", "crew_role", {"PILOT": "pilot", "GUNNER": "gunner", "CREW": "crew"}))

    def test_each_word_and_one_outside(self):
        for path, name, table in self.TABLES:
            for word, want in table.items():
                self.assertEqual(at(model(r=full(**{name: word})), path), want, name)
            for word in ("UNSPECIFIED", "HOVERING", "", 3, None, ["OFF"]):
                self.assertIsNone(at(model(r=full(**{name: word})), path), (name, word))

    def test_every_lamp_has_its_own_reading(self):
        for n in ro.LAMP_NAMES:
            lamps = model(r=full(**dict({"warn_" + x: "NOMINAL" for x in ro.LAMP_NAMES}, **{"warn_" + n: "MAJOR_ON"})))
            self.assertEqual([k for k, v in lamps["systems"]["lamps"].items() if v == "major"], [n])

    def test_the_locomotion_and_the_role_only_seated(self):
        for word, want, role in (("ON_FOOT", "foot", None), ("EVA", "eva", None), ("SEATED", "seated", "pilot"),
                                 ("SWIMMING", None, None)):
            m = model(r=full(locomotion=word, in_vehicle=word == "SEATED"))
            self.assertEqual((m["me"]["locomotion"], m["me"]["role"]), (want, role), word)


class Weapons(unittest.TestCase):
    def of(self, items):
        return model(o=other(weapons=items))["weapons"]

    def test_sixteen_listed_the_rest_counted(self):
        items = [weapon("INVT_Gun_S%d_%s" % (i, ID_A), ready_to_fire=i % 2 == 0) for i in range(20)]
        w = self.of(items)
        self.assertEqual((len(w["list"]), w["more"], w["total"], w["ready"]), (16, 4, 20, 10))
        self.assertEqual([x["class"] for x in w["list"]], ["INVT_Gun_S%d" % i for i in range(16)])
        self.assertEqual(self.of(items[:16])["more"], 0)

    def test_ten_thousand_weapons(self):
        w = self.of([weapon()] * 10000)
        self.assertEqual((len(w["list"]), w["more"], w["total"], w["ready"]), (16, 9984, 10000, 10000))

    def test_what_is_no_weapon_is_left_out(self):
        w = self.of([None, 5, "gun", [], weapon()])
        self.assertEqual((w["total"], w["more"], [x["class"] for x in w["list"]]), (1, 0, ["INVT_LaserRepeater_S1"]))
        for bad in (None, "guns", {"a": 1}, 7, []):
            w = self.of(bad)
            self.assertEqual((w["list"], w["total"], w["ready"], w["more"]), ([], 0, 0, 0), repr(bad))

    def test_a_flag_not_sent_is_false_and_one_of_the_wrong_type_is_none(self):
        w = self.of([{"name": "INVT_Gun_S1_" + ID_A}, weapon(is_powered=1, ready_to_fire="yes")])
        self.assertEqual(w["list"], [{"class": "INVT_Gun_S1", "powered": False, "ready": False, "in_preset": False},
                                     {"class": "INVT_LaserRepeater_S1", "powered": None, "ready": None, "in_preset": True}])
        self.assertEqual(w["ready"], 0)

    def test_the_class_of_a_name(self):
        for name, want in (("INVT_Gun_S1_" + ID_A, "INVT_Gun_S1"), ("INVT_Gun_S1", "INVT_Gun_S1"),
                           # a number of the class's own stays, with an id behind it and without (T1054)
                           ("INVT_Beam_S1_Utility_1", "INVT_Beam_S1_Utility_1"),
                           ("INVT_Beam_S1_Utility_1_" + ID_A, "INVT_Beam_S1_Utility_1"),
                           ("INVT_Gun_99999", "INVT_Gun_99999"), ("INVT_Gun_100000", "INVT_Gun"),
                           ("Invented Badger Laser", None), ("", None), ("_" + ID_A, None), ("G" * 65 + "_1", None),
                           ("G" * 64 + "_" + ID_A, "G" * 64), ("INVT_Gun_" + ID_A + "\n", None), (None, None), (5, None),
                           (ID_A, None), ("INVT_%s_2" % ID_A, None), ("INVT%s_Gun" % ID_A, None)):
            self.assertEqual(self.of([weapon(name)])["list"][0]["class"], want, repr(name))


class CigTexts(unittest.TestCase):
    def test_the_38_ids_and_no_name(self):
        self.assertEqual((len(ro.CIG_IDS), len(set(ro.CIG_IDS))), (38, 38))
        fs = {i: {"text": "T"} for i in ro.CIG_IDS + ("uec", "player_name", "veh_name", "seat_name", "location", "speed")}
        m = ro.clean(stand_in().snap, sdk={"contract": None, "fields": fs, "texts": True})
        self.assertEqual(m["cig"], dict.fromkeys(ro.CIG_IDS, "T"))

    def test_only_a_short_text_of_the_set(self):
        for t, kept in (("36.5\u00b0", True), ("\u2014", True), ("1.1 kg/m\u00b3", True), ("x" * 24, True), ("x" * 25, False),
                        ("", False), ("5\u00a0m", False), ("5 m\n", False), ("\u202e5", False), ("5\x7f", False), (5, False), (None, False)):
            self.assertEqual("alt" in model(f={"alt": t})["cig"], kept, repr(t))
        for fs in (None, 5, [], {"alt": None}, {"alt": "1 m"}, {"alt": {}}):
            self.assertEqual(ro.clean(stand_in().snap, sdk={"fields": fs})["cig"], {}, repr(fs))


# --------------------------------------------------------------------------- R-E4: privacy

SHIP_C, MAKER_C, PRESET_C = "CanaryShipAspen", "CanaryMakerElm", "CanaryPresetOak"
SEAT_C, WEAPON_C, MODE_C = "CanarySeatFir_" + ID_B, "CanaryWeaponYew_" + ID_A, "CanaryModeFig"


def canary_reader():
    r = full(vehicle_entity=SHIP_C, vehicle_manufacturer=MAKER_C, weapon_preset=PRESET_C, seat=SEAT_C, game_mode=MODE_C,
             in_turret=True, turret_light_amplification=True)
    return stand_in(r=r, o=other(weapons=[weapon(WEAPON_C)] * 2, force_feedback={"gunfire": 0.5}))


class Canaries(trs.RoCase):
    """A canary in every text field the stage touches: each is where the plan puts it and nowhere else."""

    service_with = tf.Privacy.service_with

    def paths(self, node, word, pre=""):
        if isinstance(node, (dict, list)):
            pairs = node.items() if isinstance(node, dict) else enumerate(node)
            return [p for k, v in pairs for p in self.paths(v, word, "%s.%s" % (pre, k) if pre else k)]
        return [pre] if isinstance(node, str) and word in node else []

    def test_the_model_holds_each_in_its_one_place_and_no_id(self):
        m = tf.sampled(canary_reader())
        self.assertEqual({w: self.paths(m, w) for w in (SHIP_C, MAKER_C, PRESET_C, MODE_C, "CanaryWeaponYew")},
                         {SHIP_C: ["texts.ship"], MAKER_C: ["texts.maker"], PRESET_C: ["texts.preset"], MODE_C: ["game.mode"],
                          "CanaryWeaponYew": ["weapons.list.0.class", "weapons.list.1.class"]})
        for word in ("CanarySeat", ID_A, ID_B):
            self.assertNotIn(word, json.dumps(m))

    def test_a_ships_name_that_holds_an_id_is_not_kept(self):
        for name in ("DRAK_Golem_" + ID_A, ID_A, "Invented %s Ship" % ID_A):
            m = model(r=full(vehicle_entity=name))
            self.assertIsNone(m["texts"]["ship"], name)
            self.assertNotIn(ID_A, json.dumps(m))
        self.assertEqual(model(r=full(vehicle_entity="Invented 300i Ship"))["texts"]["ship"], "Invented 300i Ship")

    def test_nor_is_a_makers_or_a_presets_that_holds_one(self):
        for reading, key in (("vehicle_manufacturer", "maker"), ("weapon_preset", "preset")):
            m = model(r=full(**{reading: "Invented " + ID_A}))
            self.assertIsNone(m["texts"][key], key)
            self.assertNotIn(ID_A, json.dumps(m))
            self.assertEqual(model(r=full(**{reading: "Invented 4"}))["texts"][key], "Invented 4")

    def test_none_is_in_the_page_status_log_or_a_recording(self):
        svc, live = self.service_with(canary_reader(), record={"enabled": True})
        self.assertEqual(svc._ro_model["texts"]["ship"], SHIP_C, "the model carries them")
        blobs = {"the page": json.dumps(trs.board(svc)).encode(), "status": json.dumps(svc.status(), default=str).encode()}
        svc._rec_stop()                                 # the recording's writer flushes and lets go
        svc._rec_join()
        getattr(svc.recorder, "join", lambda *a: True)(3.0)
        blobs.update((str(p), p.read_bytes()) for p in Path(self.inst.data).rglob("*") if p.is_file())
        self.assertTrue([k for k, b in blobs.items() if b'"turret_light_amplification":true' in b.replace(b" ", b"")],
                        "a recording with the new readings was written (so the scan can fail)")
        for word in (SHIP_C, MAKER_C, PRESET_C, "CanarySeat", "CanaryWeaponYew", MODE_C, ID_A, ID_B):
            self.assertEqual([k for k, b in blobs.items() if word.encode() in b], [], word)


# --------------------------------------------------------------------------- the stream's counts

class Stream(unittest.TestCase):
    def sampler(self):
        reader, events = stand_in(), []
        reader.take_events = lambda: [events.pop(0) for _ in range(len(events))]
        r = ro.Readouts(reader=reader, clock=tf.Clock())
        r.allow(True, port=50051)
        return r, reader, events

    def test_each_kind_of_event_is_counted_and_the_last_is_kept(self):
        r, reader, events = self.sampler()
        self.assertEqual(r.sample()["stream"], EXPECTED["stream"])
        events += [{"name": n} for n in ("ACTOR_SPAWN", "ACTOR_ENTER_SEAT", "ACTOR_ENTER_SEAT", "ACTOR_LEAVE_SEAT")]
        m = r.sample()
        self.assertEqual((m["stream"]["events"], m["stream"]["last_event"], m["seat_entries"]),
                         ({"spawn": 1, "dead": 0, "enter_seat": 2, "leave_seat": 1, "respawn": 0, "downed": 0}, "leave_seat", 2))
        events += [{"name": "ACTOR_DOWNED"}, {"name": "ACTOR_DEAD"}, {"name": "ACTOR_RESPAWN"}, {"name": "ACTOR_DANCED"},
                   {"name": 5}, {"name": None}, {}, "ACTOR_DEAD", None]
        m = r.sample()
        self.assertEqual((m["stream"]["events"], m["stream"]["last_event"]),
                         ({"spawn": 1, "dead": 1, "enter_seat": 2, "leave_seat": 1, "respawn": 1, "downed": 1}, "respawn"))
        self.assertEqual(r.sample()["stream"]["last_event"], "respawn", "kept while nothing comes")

    def test_a_handed_out_model_does_not_change(self):
        r, reader, events = self.sampler()
        first = r.sample()
        kept = json.dumps(first)
        events.append({"name": "ACTOR_SPAWN"})
        r.sample()
        self.assertEqual(json.dumps(first), kept)

    def test_the_samples_that_carried_a_force_feedback_part_are_counted(self):
        """R-E12."""
        r, reader, events = self.sampler()
        self.assertEqual(r.sample()["stream"]["force_feedback"], 0)
        reader.snap = dict(reader.snap, other=other(force_feedback={"gunfire": 0.5}))
        self.assertEqual([r.sample()["stream"]["force_feedback"] for _ in range(3)], [1, 2, 3])
        self.assertNotIn("gunfire", json.dumps(r.model))
        reader.snap = dict(reader.snap, other=other())
        self.assertEqual(r.sample()["stream"]["force_feedback"], 3, "the count stays")


# --------------------------------------------------------------------------- R-E8: the warnings

OK, WARN, BAD = {}, dict(health=41.5), dict(health=20.0)


def warned(**over):
    return model(r=full(**over))


class Warnings(unittest.TestCase):
    def run_of(self, *steps, w=None):
        """The one warning's level after each step (None: dark); a step is readings over the full frame's."""
        w = w or ro.Warnings()
        got = [w.step(warned(**over)) for over in steps]
        self.assertLessEqual(max(len(g) for g in got), 1)
        return [g[0]["level"] if g else None for g in got]

    def test_held_for_three_samples_lights(self):
        self.assertEqual(self.run_of(WARN, WARN, WARN, WARN), [None, None, "warn", "warn"])

    def test_two_samples_do_not(self):
        self.assertEqual(self.run_of(WARN, WARN, OK, WARN, WARN, OK), [None] * 6)

    def test_a_value_that_alternates_around_its_limit_lights_nothing(self):
        self.assertEqual(self.run_of(*([dict(health=50.0), dict(health=50.1)] * 20)), [None] * 40)

    def test_a_rise_is_at_once(self):
        self.assertEqual(self.run_of(WARN, WARN, WARN, BAD, WARN), [None, None, "warn", "bad", "bad"])
        self.assertEqual(self.run_of(WARN, WARN, BAD), [None, None, "bad"])

    def test_a_fall_waits_five(self):
        self.assertEqual(self.run_of(*[BAD] * 3, *[WARN] * 5), [None, None, "bad"] + ["bad"] * 4 + ["warn"])
        self.assertEqual(self.run_of(*[BAD] * 3, *[OK] * 5), [None, None, "bad"] + ["bad"] * 4 + [None])
        self.assertEqual(self.run_of(*[WARN] * 3, *[OK] * 4, WARN, *[OK] * 5), [None, None] + ["warn"] * 10 + [None])
        self.assertEqual(self.run_of(*[BAD] * 3, OK, OK, WARN, OK, OK, OK, OK, OK)[2:],
                         ["bad"] * 5 + ["warn"] * 3 + [None], "down to the level that still holds, then out")

    def test_a_stale_model_or_none_clears_every_count(self):
        for gone in (dict(warned(**WARN), stale=True), None):
            w = ro.Warnings()
            self.assertEqual(self.run_of(WARN, WARN, WARN, w=w)[-1], "warn")
            self.assertEqual(w.step(gone), [])
            self.assertEqual(self.run_of(WARN, WARN, w=w), [None, None], "counted afresh")
            w.step(gone)
            self.assertEqual(self.run_of(WARN, w=w), [None], "the two before it do not count")

    def test_the_missile_lights_at_the_first_sample_and_clears_after_three(self):
        for word in ("MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON"):
            self.assertEqual(self.run_of(dict(warn_misl=word), OK, OK, OK, OK), ["bad", "bad", "bad", None, None], word)
        self.assertEqual(self.run_of(dict(warn_misl="OFF"), dict(warn_misl="NOMINAL"), dict(warn_misl=DROP)), [None] * 3)

    # each warning: its reading, (value, level) pairs, and a `max` of 200 for a vital, so that its share is judged
    LEVELS = {
        "oxygen": ("oxygen_frac", ((0.51, None), (0.5, "warn"), (0.26, "warn"), (0.25, "bad"), (0.0, "bad")), {}),
        "health": ("health", ((100.1, None), (100.0, "warn"), (50.1, "warn"), (50.0, "bad"), (0.0, "bad")), {"health_max": 200.0}),
        "body_temp": ("body_temperature_c", ((35.6, None), (35.5, "warn"), (35.1, "warn"), (35.0, "bad"), (37.9, None),
                                             (38.0, "warn"), (38.9, "warn"), (39.0, "bad")), {}),
        "hunger": ("hunger", ((50.1, None), (50.0, "warn"), (20.1, "warn"), (20.0, "bad")), {"hunger_max": 200.0}),
        "thirst": ("thirst", ((50.1, None), (50.0, "warn"), (20.1, "warn"), (20.0, "bad")), {"thirst_max": 200.0}),
        "radiation": ("radiation_rate", ((0.299, None), (0.3, "warn"), (0.699, "warn"), (0.7, "bad")), {}),
        "intoxication": ("intoxication", ((0, None), (1, None), (2, "warn"), (3, "bad")), {}),
        "fuel_h2": ("fuel_hydrogen_frac", ((0.21, None), (0.2, "warn"), (0.11, "warn"), (0.1, "bad"), (0.01, "bad"),
                                           (0.0, "bad")), {}),
        "fuel_qt": ("fuel_quantum_frac", ((0.21, None), (0.2, "warn"), (0.01, "warn"), (0.0, "warn")), {}),
        "missile": ("warn_misl", (("OFF", None), ("MINOR_ON", "bad")), {})}

    def test_each_limit_at_its_edges(self):
        self.assertEqual([lim.id for lim in ro.LIMITS], list(self.LEVELS))
        for wid, (name, pairs, extra) in self.LEVELS.items():
            for value, want in pairs:
                w, m = ro.Warnings(), warned(**dict(extra, **{name: value}))
                got = [w.step(m) for _ in range(3)][-1]
                self.assertEqual(got, [{"id": wid, "level": want}] if want else [], (wid, value))

    def test_a_tank_at_0_raises_nothing_with_the_engines_off(self):
        """T1054: 5.0 reads hydrogen at 0 in every frame with the engines off; that 0 is "not known", no warning."""
        for name in ("fuel_hydrogen_frac", "fuel_quantum_frac"):
            w, m = ro.Warnings(), warned(power_engines=False, **{name: 0.0})
            self.assertEqual([w.step(m) for _ in range(4)][-1], [], name)

    def test_no_max_no_warning(self):
        for top in (DROP, 0.0, None, -5.0):
            w, m = ro.Warnings(), warned(health=1.0, health_max=top)
            self.assertEqual([w.step(m) for _ in range(4)][-1], [], repr(top))

    def test_several_at_once_in_the_tables_order_and_nothing_but_id_and_level(self):
        w, m = ro.Warnings(), warned(warn_misl="MAJOR_ON", thirst=5.0, oxygen_frac=0.1, fuel_quantum_frac=0.1, health=40.0)
        self.assertEqual([w.step(m) for _ in range(3)][-1],
                         [{"id": "oxygen", "level": "bad"}, {"id": "health", "level": "warn"}, {"id": "thirst", "level": "bad"},
                          {"id": "fuel_qt", "level": "warn"}, {"id": "missile", "level": "bad"}])

    def test_sample_puts_them_in_the_model(self):
        reader, clock, got = stand_in(r=full(thirst=5.0)), tf.Clock(), []
        r = ro.Readouts(reader=reader, clock=clock)
        r.allow(True, port=50051)
        for _ in range(4):
            got.append(r.sample()["warnings"])
            clock.t += 1.0
        self.assertEqual(got, [[], [], [{"id": "thirst", "level": "bad"}], [{"id": "thirst", "level": "bad"}]])
        reader.latest = lambda allow_stale=False: (None, 4.0)
        m = r.sample()
        self.assertEqual((m["stale"], m["warnings"]), (True, []))


# --------------------------------------------------------------------------- the table and the recording

class Table(unittest.TestCase):
    def test_the_sixty_readings(self):
        entries = {e.name: e for e in tr.TABLE}
        self.assertEqual((len(NEW_READINGS), len(set(NEW_READINGS))), (60, 60))
        for name in NEW_READINGS:
            self.assertIn("[CIG src: types.proto]", entries[name].note, name)
            self.assertNotIn("not in build", entries[name].note, name)
        self.assertEqual(set(NEW_READINGS) & tr.VERIFIED, set())
        self.assertEqual((entries["in_turret"].kind, len(tr.PRIVATE_PATHS)), ("present", 4))
        self.assertIn("peak G endured", entries["g_limit"].note)


class Records(RecCase):
    """Plan T1049 6.5: each new reading by its kind, and the recording's reader reads them."""

    STEPS = {"heart_rate_bpm": (0, 5, 0), "gravity_g": (2, 0.05, 0), "pressure_atm": (2, 0.05, 0),
             "external_temperature_c": (1, 2.0, 0), "radiation_rate": (3, 0.05, 0), "atmospheric_density": (3, 0.05, 0.1),
             "health_max": (1, 1.0, 0), "oxygen_max": (1, 1.0, 0), "hunger_max": (1, 1.0, 0), "thirst_max": (1, 1.0, 0),
             "body_temperature_max": (1, 1.0, 0), "debug_server_min_ms": (1, 5.0, 0.25), "debug_server_max_ms": (1, 5.0, 0.25),
             "debug_net_in_bps": (0, 1000, 0.5), "debug_net_out_bps": (0, 1000, 0.5)}

    def test_each_new_reading_has_its_kind(self):
        kinds = {"enum": {"transformation"}, "fraction": {"boost_output_frac"},
                 "count": {"intoxication", "weapon_preset_index", "debug_server_hitches"}, "step": set(self.STEPS)}
        kinds["bool"] = set(NEW_READINGS) - NOT_RECORDED - set().union(*kinds.values())
        tables = {"enum": recorder.TEL_ENUMS, "fraction": recorder.TEL_FRACTIONS, "count": recorder.TEL_COUNTS,
                  "step": recorder.TEL_STEPS, "bool": recorder.TEL_BOOLS}
        for kind, names in kinds.items():
            self.assertEqual({n for n in NEW_READINGS if n in tables[kind]}, names, kind)
        self.assertEqual((len(kinds["bool"]), NOT_RECORDED & recorder.TEL_KEPT), (37, set()))
        self.assertEqual({n: recorder.TEL_STEPS[n] for n in self.STEPS}, self.STEPS)

    def test_the_full_frames_readings_are_kept_and_no_text_is(self):
        kept = recorder.keep_readings(full(in_turret=True, turret_light_amplification=True, game_mode=MODE_C, seat=SEAT_C), b"salt")
        self.assertEqual(set(NEW_READINGS) - set(kept), NOT_RECORDED)
        self.assertEqual((kept["heart_rate_bpm"], kept["debug_net_in_bps"], kept["gravity_g"], kept["transformation"]),
                         (61, 850000, 1.0, "DEPLOYED"))
        text = json.dumps([kept, recorder.keep_other(other())])
        for word in ("Invented", "INVT", "Canary", ID_A):
            self.assertNotIn(word, text)

    def test_the_reader_reads_them_back(self):
        data, b = self.folder(), Build()
        b.tel(PRESS, **recorder.keep_readings(full(in_turret=True, turret_light_amplification=True), b"salt"))
        b.write(recordread.record_dir(data))
        rec = recordread.Recording(recordread.record_dir(data) / RUN)
        self.assertEqual([p for p in rec.problems if "unexpected type" in p], [])
        text = recordread.command(data, captures_folder=self.folder(), live=None, tz=TZ, show_all=True)
        for name in set(NEW_READINGS) - NOT_RECORDED:
            self.assertIn(name, rec.tel)
            self.assertIn(name + " ", text)


# --------------------------------------------------------------------------- the real bridge

class EndToEnd(unittest.TestCase):
    """The full frame through `scbridge-mock.exe`, CIG's client in the real bridge and `Readouts`."""
    maxDiff = None

    def test_every_field_of_the_frame(self):
        if not (tf.BIN / "scbridge.exe").is_file() or not (tf.BIN / "scbridge-mock.exe").is_file():
            self.skipTest("scsdk/bin has no scbridge.exe and scbridge-mock.exe (tools/scsdk.py build)")
        lay = tl.real_layout_or_skip(self)
        frame = tf._ordinals(lay, printed_frame())
        tmp = Path(tempfile.mkdtemp(prefix="em-e2e-"))
        cap, live, pp = tmp / "capture.bin", tmp / "LIVE", tmp / "passphrase.txt"
        cap.write_bytes(wire_lib.capture(wire_lib.encode(lay, lay.frame, dict(
            frame, header={"sequence": 139121 + i, "game_time_unix_ms": GAME_MS})) for i in range(40)))
        live.mkdir()
        (live / "user.cfg").write_text("server.game.telemetry.passphrase = Invented-EM-Passphrase-4K\n", encoding="utf-8")
        pp.write_text("Invented-EM-Passphrase-4K", encoding="utf-8")
        mock = subprocess.Popen([str(tf.BIN / "scbridge-mock.exe"), "--passphrase-file", str(pp), "--interval-ms", "50",
                                 "--replay", str(cap), "--after", "freeze"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            port = int(json.loads(mock.stdout.readline().decode("utf-8"))["addr"].rsplit(":", 1)[1])
            r = ro.Readouts(reader=sdk.SdkReader(live, game_running=lambda: True, default_port=port, fields=True))
            r.allow(True, port)
            r.start()
            m, end = None, time.monotonic() + 15
            while time.monotonic() < end and not (m and m["flight"] and m["debug"] and m["cig"]):
                time.sleep(0.2)
                m = r.sample()
            r.stop()
            self.assertTrue(r.join(8))
        finally:
            mock.stdin.close()
            mock.stdout.read()
            mock.stdout.close()
            mock.wait(10)
        self.assertTrue(m and m["flight"], "no model with the ship's blocks")
        for k in set(EXPECTED) - {"stream", "cig"}:
            self.assertEqual(m[k], EXPECTED[k], k)
        self.assertEqual((m["debug"], m["game"]), (EXPECTED_DEBUG, EXPECTED_GAME))
        self.assertIn(m["stream"]["sequence"], range(139121, 139161))
        self.assertEqual(set(m["cig"]), set(ro.CIG_IDS), "CIG formats every id the pages name")
        self.assertEqual((m["cig"]["heading"], m["cig"]["heart_rate"], m["cig"]["ann_thr"]), ("271.5\u00b0", "61 BPM", "MAJOR ON"))


if __name__ == "__main__":
    unittest.main()
