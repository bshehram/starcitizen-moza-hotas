"""A decoded telemetry snapshot -> plain readings with units a view can use directly.

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES). Everything else in this file is
this project's own.

TABLE below is the one place that maps the stream's field names to reading names. It is
compiled against the bridge's layout (`telemetry_layout.Layout`: CIG's protos at the pinned SDK), so:

- a field that layout does not declare (one a later SDK renamed or took out) simply
  gives no reading, and `Readings.missing` lists it for `status`;
- every field the table does not use is kept in `other`, a tree with the stream's own names, so
  that a new patch's fields can be shown without touching the decoder (and so is one a table entry
  marks `in_other`, which something reads there). The exception is the
  four PRIVATE_PATHS (a player's name, a contract's id, the server's id and name): they never
  leave `build()`.

How each entry is known. The field paths are **[game]**: read from build 4.10.201's descriptors
on 2026-11-27, except the ones in the 5.0 part of the table, which are **[CIG src]**: CIG's own
protos at the pinned SDK (scsdk/proto/sc/game/telemetry/v1/types.proto; stage B1 of plan T1009,
2026-12-18, whose notes quote CIG's comments), compiled against `scbridge layout` with none missing,
and absent from 4.10's layout. Until stage B1 the five 5.0 entries then known came from CSR's notes
on a 5.0 test build (docs/telemetry/schema-ptu-5.0.201.txt). Units, meanings and
quirks are **[ref]** (CSR's docs/telemetry/NOTES.md, Starglance's docs/FIELDS.md),
my own reading, or, where a note says `[seen 2026-11-27, recordings]`, what the two
recordings of that evening show (the Golem, the pilot's seat, one quantum jump; read offline by our own
reader, which left at stage S7). A recording shows how a value moves, not that it is
what the cockpit shows. The user compared the countermeasure counts with the cockpit on 2026-12-01,
and on 2026-12-02 (the dashboard's final test session, stage 5) H2, speed, coupled, gear, VTOL,
Lights, LAMP, the weapons, thrusters and shields power lamps, and the balance. VERIFIED (below)
holds those, and `verified` is False for every other reading until the user has checked it: QT fuel
never showed, and the main power lamp and the readings behind the seat and the jump rule were not
compared.

Proto3 sends no field that holds its default (0, false, ""), so a field missing from a message
that is present means that default, while a missing *message* means "no data". A reading is
left out of `readings` when its message is missing; it is None when a rule says the value means
"none".
"""
import math
from collections import namedtuple

from .telemetry_layout import LEN_TYPES, T_BOOL, T_DOUBLE, T_ENUM, T_FLOAT, T_MESSAGE, T_STRING

# From CSR sc_telemetry.py line 455 (FLOAT_SENTINEL): the game sends about 3.4e38 (FLT_MAX)
# for "no value" [ref]. Unchanged.
FLOAT_SENTINEL = 1e38

# kind: "value" (the field's value), "present" (whether the message is there), "count" (a
# repeated message summed per type: params = (type field, amount field, {type: reading name})).
Entry = namedtuple("Entry", "name field unit rules note kind params")


def _e(name, field, unit, rules=(), note="", kind="value", params=None):
    return Entry(name, field, unit, tuple(rules), note, kind, params)


_CSR = "[ref: CSR NOTES.md]"
_SG = "[ref: Starglance FIELDS.md]"
_REC = "[seen 2026-11-27, recordings]"
# What `.active` of an Availability is, for the three readings that are not `coupled`.
_ACTIVE = ("reads `active`, which is not the user's setting " + _REC + ": `enabled` stayed on "
           "throughout while `active` was off until the engines were on and off for the whole "
           "quantum jump")
_50 = "5.0 test builds only [ref: CSR schema-ptu-5.0.201.txt]; not in build 4.10.201"
_CIG = "[CIG src: types.proto]; a 5.0 field, absent from build 4.10.201"
_CIG_4 = "[CIG src: types.proto]"                # CIG's comment on a field that build 4.10.201 declares too

# The 12 pilot's assists: (reading name, the stream's field under vehicle.state.flight.settings, CIG's
# comment). Each is an Availability: `<name>` reads its `active`, `<name>_available` its `enabled`.
ASSISTS = (
    ("coupled", "ifcs_coupled", "Coupled vs decoupled flight mode"),
    ("esp", "ifcs_esp", "Enhanced Stick Precision (ESP)"),
    ("gravity_compensation", "ifcs_gravity_compensation", "Gravity compensation. active: thrusters "
     "automatically counteract gravitational pull"),
    ("g_safe", "ifcs_g_safe", "G-Safe"),
    ("cruise", "ifcs_cruise_mode", "Cruise control. active: current velocity is maintained without sustained "
     "throttle input"),
    ("speed_limiter", "ifcs_speed_limiter", "Speed limiter"),
    ("proximity_assist", "ifcs_proximity_assist", "Proximity assist. active: slows down the ship when "
     "potential collision dangers have been detected"),
    ("proximity_assist_landing", "ifcs_proximity_assist_landing", "Proximity assist (landing). active: slows "
     "down the ship when potential collision dangers have been detected, but only when landing gear is extended"),
    ("stability", "ifcs_stability", "Stability assist. active: IFCS keeps velocities stable for safer flight"),
    ("ifcs_core", "ifcs_core", "IFCS core. active: core IFCS functionalities like rotational stabilization are "
     "running"),
    ("wind_compensation", "ifcs_wind_compensation", "Wind compensation. active: thrusters automatically "
     "counteract atmospheric wind forces"),
    ("command_behaviour", "ifcs_command_behaviour", "Command behaviour. active: aerodynamic control surfaces "
     "automatically adjust to keep the current attitude stable"),
)
# The two whose `enabled` is seen to be the pilot's switch (T1083); of the other ten it is not known.
_SWITCH = {name: "; the pilot's switch: it followed each press of " + control + " both ways [seen 2026-12-19, recording]"
           for name, control in (("g_safe", "js2 16"), ("speed_limiter", "js2 13"))}
# The four whose `active` the table read before stage EM, with notes of their own.
_ASSISTS_READ = ("coupled", "esp", "g_safe", "speed_limiter")

# Reading names the user has compared with the cockpit and found right. A recording shows how a
# value moves, not that it is the cockpit's (the module docstring). A name goes in here only
# after the user's own check; `Readings.info[name]["verified"]` says whether it is.
# - decoys, noise: the user, 2026-12-01, with the dashboard open in the Liberator ("it does look
#   like its getting the right values because i was in liberator and it has the 90 something
#   noisemakers and chaffs"). The seat is taken to be the pilot's [verify: not stated].
# - The rest: the user, 2026-12-02, the dashboard's final test session (stage 5, 8:00 to 8:25 AM, the
#   Golem OX, MIC-L1 to New Babbage, with a quantum jump that arrived at 8:10:50 AM [seen 2026-12-02,
#   Game.log]), the ship band against the cockpit
#   with the steps of stage 5's checklist (step 7). Their words, relayed by the lead: "the gauge
#   indicators all seemed to work, except i did not see gauge for QT" and "all the switches seemed
#   to work"; they ticked as compared H2; gear, VTOL, lights; speed and decoupled; the power toggles
#   (WPN, THR, SHD), LAMP and the balance. So: fuel_hydrogen_frac (H2), speed_mps (speed),
#   coupled (decoupled), gear, vtol, lights_on (lights), light_amplification (LAMP), power_weapons
#   (WPN), power_engines (THR), power_shield_generators and power_shield_emitters (SHD: the one
#   lamp needs both, so the two were checked together as that lamp), balance_auec (the balance).
#   The seat is taken to be the pilot's [verify: not stated].
# Not in it, on purpose: fuel_quantum_frac (QT never showed: not checked; why is task T164's),
# power_powerplants (the "Main" lamp: not among the toggles checked), and the readings the band is
# chosen by rather than shows (locomotion, in_vehicle, crew_role, vehicle_class; speed_limiter and
# esp, the jump rule: whether the speed read a dash in the jump was not reported).
VERIFIED = frozenset({"decoys", "noise",
                      "fuel_hydrogen_frac", "speed_mps", "coupled", "gear", "vtol", "lights_on",
                      "light_amplification", "power_weapons", "power_engines",
                      "power_shield_generators", "power_shield_emitters", "balance_auec"})

# Rules, applied in this order: unspecified_none, empty_none, flt_max_none, fraction, withhold. Each is
# a quirk recorded by another tool, or my reading, and unverified. `in_other` is no quirk: the field is a
# reading and stays in `other` too, because something reads it there. `zero_unpowered` (the two fuels, T1054,
# the lead's ruling of Dec 19) reads a second field, so `Readings.build` applies it last: 0 is a value, an
# empty tank, only while `power_engines` is on; with the engines off it is none, as 0 always was before.
# `unsent_none`: a build whose field has no presence (4.10's quantum fuel) and that leaves it out gave no
# value, not proto3's 0.
TABLE = [
    # --- the player -------------------------------------------------------------------
    _e("balance_auec", "actor.state.uec_balance", "aUEC", (), "the wallet " + _CSR),
    _e("locomotion", "actor.state.locomotion", "state", ("unspecified_none",),
       "ON_FOOT, EVA or SEATED; reads ON_FOOT about 5 s after leaving a seat " + _CSR),
    _e("crew_role", "actor.state.crew_role", "state", ("unspecified_none",), "PILOT, GUNNER or CREW"),
    _e("seat", "actor.state.seat_name", "text", ("empty_none",),
       "the seat entity, with its id " + _CSR),
    _e("health", "actor.vitals.health.current", "points (0-100)", (), _CSR),
    _e("oxygen_frac", "actor.vitals.oxygen.current", "fraction", ("fraction",), _CSR),
    _e("hunger", "actor.vitals.hunger.current", "points (0-100)", (), _CSR),
    _e("thirst", "actor.vitals.thirst.current", "points (0-100)", (), _CSR),
    _e("body_temperature_c", "actor.vitals.body_temperature.current", "degrees C", (),
       "my reading: 36.5 in CSR's captures"),
    # --- the ship: identity and state -------------------------------------------------
    _e("in_vehicle", "vehicle", "bool", (),
       "the ship block is there: sent only while seated, 5-6 s after sitting down " + _SG +
       "; read as taking the seat from it appearing", kind="present"),
    _e("vehicle_class", "vehicle.state.class_name", "text", ("empty_none",),
       "the clean class name, <MAKER>_<Model> " + _CSR),
    _e("vehicle_entity", "vehicle.state.name", "text", ("empty_none",),
       "the class name and entity id, <CLASS>_<id>, as in the log's vehicle lines " + _CSR),
    _e("vehicle_type", "vehicle.state.type", "state", ("unspecified_none",),
       "SPACESHIP, GROUND, GRAVLEV or BOAT"),
    _e("vehicle_manufacturer", "vehicle.state.manufacturer", "text", ("empty_none",),
       "always empty on 4.10 " + _SG),
    _e("lights_on", "vehicle.state.lights_enabled", "bool", (),
       "the ship band's Lights cell (the MTQ toggle B); compared with the cockpit by the user in the "
       "Golem OX, 2026-12-02"),
    _e("doors_open", "vehicle.state.doors.open_state", "state", ("unspecified_none",),
       "OPENED or CLOSED; never sent in CSR's captures"),
    _e("doors_locked", "vehicle.state.doors.lock_state", "state", ("unspecified_none",),
       "UNLOCKED or LOCKED; never sent in CSR's captures"),
    _e("landed", "vehicle.state.flight.state.is_landed", "bool", (),
       "turns true 2-3 s after contact " + _CSR),
    _e("gear", "vehicle.state.flight.state.gear", "state", ("unspecified_none",),
       "RETRACTED, DEPLOYING, DEPLOYED or RETRACTING"),
    _e("vtol", "vehicle.state.flight.state.vtol", "state", ("unspecified_none", "withhold"),
       "followed the switch truthfully on the Golem " + _REC + ": DEPLOYED parked and unpowered, "
       "RETRACTING then RETRACTED at power-on, then each throw of the switch; said to read "
       "DEPLOYED always on a ship without VTOL " + _SG + ". Withheld here; "
       "readouts.py shows it only for a vehicle whose VTOL the stream has shown moving"),
    # --- flight instruments ---------------------------------------------------------------
    _e("speed_mps", "vehicle.state.flight.instruments.speed", "m/s", (),
       "CSR reads it as m/s (a NAV to SCM drop went 1073 to 766); frozen at its value when the "
       "quantum drive engaged for the whole jump (344.78 for 147 s) " + _REC + ", so it is not "
       "the travel speed then"),
    _e("fuel_hydrogen_frac", "vehicle.state.flight.instruments.hydrogen_fuel", "fraction",
       ("zero_unpowered", "fraction"),
       "0 to 1; not sent until the ship has power (2 s before the engines flag), then 1.0 "
       "falling, and it did not move during the quantum jump " + _REC + "; on 5.0 it reads 0 in every "
       "frame with the engines off [seen 2026-12-19, the capture: 1,905 of 30,190]; so 0 is none then, and "
       "an empty tank only with the engines on (the rule above)"),
    _e("fuel_quantum_frac", "vehicle.state.flight.instruments.quantum_fuel", "fraction",
       ("zero_unpowered", "unsent_none", "fraction"), "always 0 on 4.10 " + _SG + " and never "
       "sent at all in the recordings, the quantum jump included " + _REC + "; the ship band "
       "draws its QT row, under H2, only with a value, and the user saw none in the Golem OX on "
       "2026-12-02 (their report), through a quantum jump to New Babbage (arrival 8:10:50 AM) "
       "[seen 2026-12-02, Game.log]; on 5.0 it is sent with the engines on and not with them off [seen "
       "2026-12-19, the capture], and 'Not set when the vehicle has no quantum fuel capacity' [CIG "
       "src], so a 0 is an empty tank, read as one by the rule above"),
    _e("g_force", "vehicle.state.flight.instruments.g_meter.current", "G", (),
       "spikes far past the limit on mode switches and contact " + _CSR),
    _e("g_limit", "vehicle.state.flight.instruments.g_meter.max", "G", (),
       "the peak G endured, not a limit: 'Current G-force and peak G-force endured (peak resets with the "
       "v_ifcs_reset_gmeter_max action)' [CIG src: types.proto]; the name is history (CSR's notes read it as "
       "the ship's limit, and old recordings hold it); the model says `g_peak`"),
    _e("boost_engaged", "vehicle.state.flight.instruments.boost.engaged", "bool", (), ""),
    _e("boost_reserves_frac", "vehicle.state.flight.instruments.boost.reserves", "fraction",
       ("fraction",), _CSR),
    _e("boost_critical", "vehicle.state.flight.instruments.boost.critical", "bool", (),
       "true when reserves are near empty " + _CSR),
    _e("altitude_m", "vehicle.state.flight.instruments.altitude", "m", ("flt_max_none",),
       "FLT_MAX with no body below, which shows as none " + _CSR + "; unit my guess"),
    _e("radar_altitude_m", "vehicle.state.flight.instruments.radar_altitude", "m",
       ("flt_max_none",), "as altitude; unit my guess"),
    _e("vertical_speed_mps", "vehicle.state.flight.instruments.vertical_speed_indicator", "m/s",
       (), "unit my guess"),
    _e("heading_deg", "vehicle.state.flight.instruments.heading", "degrees", (),
       "unit my guess (180.0068 in CSR's captures)"),
    # --- flight settings: the rig switches these with no light of its own ------
    _e("coupled", "vehicle.state.flight.settings.ifcs_coupled.active", "bool", (),
       "the message is sent in every seated snapshot; decoupled, it is sent empty, so this reads "
       "False, not missing; coupled again, both parts return " + _REC),
    _e("esp", "vehicle.state.flight.settings.ifcs_esp.active", "bool", (),
       _ACTIVE + "; not shown on the page"),
    _e("g_safe", "vehicle.state.flight.settings.ifcs_g_safe.active", "bool", (),
       _ACTIVE + ", and also off during each boost; not shown on the page"),
    _e("speed_limiter", "vehicle.state.flight.settings.ifcs_speed_limiter.active", "bool", (),
       "whether the limiter acts now: on all the while the pilot's switch is (speed_limiter_available), "
       "and through a quantum jump with the switch off [seen 2026-12-19, recording]; on with esp off is "
       "part of readouts.py's jump rule; not shown on the page"),
    _e("light_amplification", "vehicle.state.flight.settings.flight_light_amplification",
       "bool", (), "the cockpit LAMP (the MTQ keypad A4), first a reading of the name; the ship "
       "band's LAMP cell, compared with the cockpit by the user in the Golem OX, 2026-12-02"),
] + [
    # --- power on/off flags (the AB6 wing panel) ----------------------------------------
    _e("power_" + f, "vehicle.state.power." + f, "bool", (), "")
    for f in ("powerplants", "engines", "weapons", "coolers", "life_support",
              "gravity_generators", "sensors", "shield_generators", "shield_emitters")
] + [
    # --- the ten warning lights ---------------------------------------------------------
    _e("warn_" + f, "vehicle.state.annunciators." + f, "state", ("unspecified_none",),
       "NOMINAL, OFF, MINOR_FLASHING, MINOR_ON, MAJOR_FLASHING or MAJOR_ON; NAV mode shows as "
       "shld OFF with qdrv NOMINAL " + _CSR)
    for f in ("pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr", "prox", "hit", "misl")
] + [
    # --- weapons --------------------------------------------------------------------------
    _e("countermeasures", "weapons.countermeasures", "count", (),
       "decoys and noise left, per type; in the first snapshot of the vehicle part both read 0, "
       "and were right one snapshot (63 ms) later " + _REC + "; none were spent in the "
       "recordings; both compared with the cockpit by the user in the Liberator, 2026-12-01",
       kind="count",
       params=("type", "amount", {"DECOY": "decoys", "NOISE": "noise"})),
    _e("weapon_preset", "weapons.preset_name", "text", ("empty_none",), ""),
    # --- 5.0 (absent from 4.10's layout: compiled away there; plan T1009 5.3, stage B1) -----
    # The notes quote CIG's own comments in scsdk/proto/sc/game/telemetry/v1/types.proto [CIG
    # src], read 2026-12-18 at the pinned SDK; none has been compared with the cockpit (VERIFIED).
    _e("shield_level", "vehicle.state.shields.level", "fraction", ("fraction",),
       "'Overall shield level (0.0-1.0, clamped)'; the message 'if the vehicle has shields' " + _CIG),
    _e("shield_faces", "vehicle.state.shields.faces", "fractions", (),
       "'Per-face health ratio (0.0-1.0, clamped) ... in face order: Front, Back, Left, Right. Count "
       "depends on the ship's shield layout: 1 (bubble), 2 (front/back) or 4 (quadrant)' " + _CIG +
       "; a list, [] when the message has none; readouts.py checks the count and each face"),
    _e("hull_health", "vehicle.state.health", "fraction", ("fraction",),
       "'Overall health ratio over all items and Maelstrom damage (0.0-1.0, 1.0 = undamaged). Not set "
       "when the game has no health source for the vehicle' " + _CIG),
    _e("master_mode", "vehicle.state.master_mode.mode", "state", ("unspecified_none",),
       "NAVIGATION, SCM or STEALTH; the message 'if the vehicle supports master modes' " + _CIG),
    _e("master_mode_spooled", "vehicle.state.master_mode.spooled", "bool", (),
       "'False while the ship is still spooling into the current master mode' " + _CIG),
    _e("qt_state", "vehicle.state.quantum_travel.state", "state", ("unspecified_none",),
       "OFF, IDLE, ALIGNING, TRAVELING or COOLDOWN, 'reduced to what the HUD shows'; the message "
       "'if the vehicle has a quantum drive' " + _CIG),
    _e("qt_spool_frac", "vehicle.state.quantum_travel.spool_ratio", "fraction", ("fraction",),
       "'Spool progress (0.0-1.0)' " + _CIG),
    _e("qt_calibration_frac", "vehicle.state.quantum_travel.calibration_ratio", "fraction",
       ("fraction",), "'Calibration progress toward the target (0.0-1.0)' " + _CIG),
    _e("qt_eta_s", "vehicle.state.quantum_travel.eta_seconds", "s", (),
       "'Seconds until the planned arrival, only set while traveling. Clears early if the travel "
       "ends early' " + _CIG),
    _e("qt_distance_m", "vehicle.state.quantum_travel.remaining_distance_m", "m", (),
       "'Distance left along the travel path to the planned arrival, in meters. Same rules as "
       "eta_seconds' " + _CIG + "; a double"),
    _e("qt_destination", "vehicle.state.quantum_travel.destination.display_name", "text",
       ("empty_none",), "'Travel target, only set while aligning or traveling to a visible named "
       "location' " + _CIG + "; a text the game sent: readouts.py keeps it only under the model's "
       "`texts` (plan T1009 R-B3)"),
    _e("operator_mode", "actor.state.operator_mode", "state", ("unspecified_none",),
       "INACTIVE, FLIGHT, COMBAT, TURRET, MISSILE, SCANNING, MINING, QUANTUM_NAVIGATION, REFUEL or "
       "SALVAGE; 'Operator mode of the current seat (only set when seated)' " + _CIG),
    _e("crime_stat", "actor.state.crime_stat", "count", (),
       "'CrimeStat rating in the jurisdiction the player is in, as the HUD shows it. 0 when none' " + _CIG),
    _e("armistice", "actor.state.location.armistice_zone", "bool", (),
       "'True while the player is inside an armistice zone' " + _CIG + "; with the optional "
       "`location` only"),
    _e("jurisdiction", "actor.state.location.jurisdiction.display_name", "text", ("empty_none",),
       "'Law jurisdiction the player is in, as the HUD names it. Not set outside any jurisdiction' " +
       _CIG + "; a text the game sent: readouts.py keeps it only under the model's `texts` (R-B3). The "
       "place and the system are `location.hierarchy`, a repeated message no entry can name: "
       "readouts.py reads them from `other`"),
    _e("game_state", "game.state", "state", ("unspecified_none",),
       "FRONT_END ('Main menu, or no game session running'), LOADING or IN_GAME " + _CIG),
    _e("menu_open", "game.menu_open", "bool", (), "'True while the pause menu is open' " + _CIG),
] + [
    # --- 5.0's debug statistics: 'Present in every frame while
    # server.game.telemetry.debug.displayinfo is on' (the game's Debug Info option), 'refreshed about
    # once per second' [CIG src]
    _e(name, "game.debug." + field, unit, (), note + " " + _CIG)
    for name, field, unit, note in (
        ("debug_fps", "fps", "fps", "'Frames per second, from the averaged frame time'"),
        ("debug_frame_ms", "frame_time_ms", "ms", "'Real frame time in milliseconds, averaged over "
         "recent frames'"),
        ("debug_main_ms", "main_thread_ms", "ms", "'Main thread time without the wait for the GPU'"),
        ("debug_render_ms", "render_thread_ms", "ms", "'Render thread time in milliseconds'"),
        ("debug_gpu_ms", "gpu_ms", "ms", "'GPU frame time ... Not set when the renderer reports none'"),
        ("debug_vram_used_mb", "vram.used_mb", "MiB", "'Dedicated video memory in use ... in MiB'; "
         "vram 'Not set when the renderer reports no video memory statistics'"),
        ("debug_vram_budget_mb", "vram.budget_mb", "MiB", "'Video memory budget reported by the "
         "driver, in MiB'"),
        ("debug_ping_ms", "network.ping_ms", "ms", "'Round-trip time of the last ping'; network "
         "'Not set while not connected to a game server'"),
        ("debug_loss_pct", "network.packet_loss_percent", "percent", "'Lost sent packets over the "
         "recent window, in percent'"),
        ("debug_server_fps", "server.fps", "fps", "'Mean server frames per second'; server 'Not set "
         "until the game server has reported its statistics'"))
] + [
    # --- every other field of 5.0's stream (plan T1049 6.1, stage EM, 2026-12-19) -----------------------
    # The notes quote CIG's comments in types.proto [CIG src]; none has been compared with the cockpit.
    # 4.10's layout declares all of them but `game_mode`, `frame_sequence` and the six debug ones [game: the
    # layout of 4.10.201], and no reading named them then (`_CIG_4`).
    # The player's vitals: the gauges' maxima, and the four plain readings.
    _e(name, "actor.vitals." + field + ".max", unit, rules, "'" + note + "'; 'Maximum possible value' " + _CIG_4)
    for name, field, unit, rules, note in (
        ("health_max", "health", "points", (), "Overall health pool"),
        ("oxygen_max", "oxygen", "fraction", ("fraction",), "Blood oxygen saturation level"),
        ("hunger_max", "hunger", "points", (), "Hunger level (decreases over time, replenished by eating)"),
        ("thirst_max", "thirst", "points", (), "Hydration level (decreases over time, replenished by drinking)"),
        ("body_temperature_max", "body_temperature", "degrees C", (), "Core body temperature in degrees Celsius"))
] + [
    _e("heart_rate_bpm", "actor.vitals.heart_rate", "BPM", (), "'Heart rate in beats per minute' " + _CIG_4),
    _e("gravity_g", "actor.vitals.gravity", "G", (),
       "'Local gravitational acceleration in G (1.0 = Earth standard gravity)' " + _CIG_4),
    _e("pressure_atm", "actor.vitals.pressure", "atm", (),
       "'Atmospheric pressure surrounding the player in atmospheres' " + _CIG_4),
    _e("intoxication", "actor.vitals.intoxication_level", "level (0-3)", (),
       "'Drug intoxication level: 0 = sober, 1 = mildly intoxicated, 2 = intoxicated, 3 = overdosed' " + _CIG_4),
    _e("external_temperature_c", "actor.environment.external_temperature", "degrees C", (),
       "'Apparent temperature outside the player's suit in degrees Celsius' " + _CIG_4),
    _e("radiation_rate", "actor.environment.ambient_radiation_rate", "rate", (),
       "'Environmental radiation exposure rate at the player's position' " + _CIG_4),
    _e("breathable", "actor.environment.breathable_atmosphere", "bool", (),
       "'Whether the surrounding atmosphere is safe to breathe without a helmet' " + _CIG_4),
    # The ship: instruments, state, assists and the six plain flight settings.
    _e("atmospheric_density", "vehicle.state.flight.instruments.atmospheric_density", "kg/m3", ("in_other",),
       "'Atmospheric density at current position in kg/m\u00b3' " + _CIG_4 + "; the force feedback service reads it "
       "from `other` (ffb/scffb/model.py, `_density`) and takes a missing one for 0.0, so it stays there too"),
    _e("boost_output_frac", "vehicle.state.flight.instruments.boost.output", "fraction", ("fraction",),
       "'Current thrust output (0.0 to 1.0)' " + _CIG_4),
    _e("transformation", "vehicle.state.flight.state.transformation", "state", ("unspecified_none",),
       "RETRACTED, DEPLOYING, DEPLOYED or RETRACTING; 'Vehicle transformation state (e.g. ship mode "
       "changes)' " + _CIG_4),
] + [
    _e(name + "_available", "vehicle.state.flight.settings." + field + ".enabled", "bool", (),
       "'" + note + "'; `enabled`: 'True if the system is installed and can be toggled' " + _CIG_4 + _SWITCH.get(name, ""))
    for name, field, note in ASSISTS
] + [
    _e(name, "vehicle.state.flight.settings." + field + ".active", "bool", (),
       "'" + note + "'; `active`: 'True if the system is currently active' " + _CIG_4)
    for name, field, note in ASSISTS if name not in _ASSISTS_READ
] + [
    _e(name, "vehicle.state.flight.settings." + field, "bool", (), "'" + note + "' " + _CIG_4)
    for name, field, note in (
        ("spacebrake_boost", "ifcs_spacebreak_enables_boost", "Whether holding spacebrake also engages "
         "afterburner"),
        ("g_safe_off_by_boost", "ifcs_g_safe_disabled_by_boost", "Whether G-Safe is automatically disabled "
         "while afterburner boost is engaged"),
        ("hud_scm", "advanced_hud_enabled_scm", "Advanced HUD elements shown while in SCM (Space Combat "
         "Maneuvering) mode"),
        ("hud_nav", "advanced_hud_enabled_nav", "Advanced HUD elements shown while in NAV (Navigation) mode"),
        ("hud_labels", "advanced_hud_labels", "Additional target and waypoint labels on the HUD"),
        ("course_prediction", "course_prediction", "Predicted flight path indicator on the HUD (available on "
         "larger ships only)"))
] + [
    # The weapons: the preset and the eight settings. The weapons list itself is a repeated message no entry
    # can name: readouts.py reads it from `other`.
    _e("weapon_preset_index", "weapons.preset_index", "count", (),
       "'Index of the active weapon preset group (0-based)' " + _CIG_4),
] + [
    _e("wpn_" + name, "weapons.settings." + field, "bool", (), "'" + note + "' " + _CIG_4)
    for name, field, note in (
        ("fallback_convergence", "fallback_convergence_distance", "Whether weapons use a fallback convergence "
         "distance when no target is locked"),
        ("magnified_ui", "magnified_ui", "Magnified weapon UI overlay"),
        ("precision_lines", "precision_lines", "Precision aiming indicator lines on the HUD"),
        ("staggered_fire", "staggered_fire", "Staggered fire \u2014 weapons in a group fire sequentially instead "
         "of simultaneously"),
        ("lag_pips", "use_lag_pips", "Lag compensation pips \u2014 lead indicators account for target velocity"),
        ("single_pips", "use_single_pips", "Single pip \u2014 all weapons share one combined lead indicator"),
        ("fading_pips", "use_fading_pips", "Fading pips \u2014 lead indicators fade based on hit probability"),
        ("gimbals_locked", "gimbals_locked", "Gimbals locked \u2014 weapon gimbals fixed forward, aiming follows "
         "ship nose"))
] + [
    _e("in_turret", "turret", "bool", (),
       "the turret message is there: 'present when the player is operating a manned turret' " + _CIG_4,
       kind="present"),
    _e("turret_light_amplification", "turret.light_amplification", "bool", (),
       "'Night vision / light amplification mode on the turret canopy' " + _CIG_4),
    _e("game_mode", "game.game_mode", "text", ("empty_none",),
       "'Active game mode id name, for example \"SC_Default\" or \"EA_Duel\". Empty when unknown' " + _CIG),
    _e("frame_sequence", "header.sequence", "count", (),
       "'Increases by 1 for each built frame and never resets while the game runs. A repeated value means the "
       "same frame was sent again' " + _CIG),
] + [
    _e(name, "game.debug." + field, unit, (), note + " " + _CIG)
    for name, field, unit, note in (
        ("debug_net_in_bps", "network.bits_per_second_in", "bits/s", "'Received data rate, in bits per second'"),
        ("debug_net_out_bps", "network.bits_per_second_out", "bits/s", "'Sent data rate, in bits per second'"),
        ("debug_server_min_ms", "server.min_frame_time_ms", "ms", "'Shortest server frame time, in milliseconds'"),
        ("debug_server_max_ms", "server.max_frame_time_ms", "ms", "'Longest server frame time, in milliseconds'"),
        ("debug_server_hitches", "server.hitch_count", "count", "'Server frames that took longer than the maximum "
         "time step'"),
        ("debug_universe_ms", "universe_time_unix_ms", "ms", "'In-game universe clock, in milliseconds since the "
         "Unix epoch'"))
]

# The events list is read by events_of(), not by the table, and is left out of `other`.
EVENTS_PATH = ("events", "events")
MAX_EVENTS_PER_SNAPSHOT = 16     # a real snapshot carries one event at most [CSR's captures]
SOURCE = "telemetry"             # the tag on everything this source produces

# Fields of the stream that name a person, a contract or a server (plan T981 section 5.8, R14).
# None of them is ever a reading (an entry naming one is not compiled), and build() drops each
# from `other` whatever the layout: through dicts, and through every message of a repeated field
# on the way. The 5.0 layout declares all four [PTU build 13461600, provisional: T979's dump of
# its descriptors]; 4.10's declares none, so a 4.10 snapshot is what it was before. The stream
# itself still sends them, so a raw capture (telemetry.capture) holds them, as it holds the
# balance. Matched by name: a field the layout does not declare reaches `other` as `#<number>`
# under its message (the sparse form keeps unknown keys so), and is not matched here.
PRIVATE_PATHS = (
    "actor.state.player_name",                             # the player's name (their handle)
    "actor.state.tracked_contract.details.contract_id",
    "game.debug.shard_id",
    "game.debug.shard_name",
)
_PRIVATE = tuple(tuple(p.split(".")) for p in PRIVATE_PATHS)


def _default(schema, f):
    """Proto3's value for a field that was not sent, or None for a field with presence."""
    if f.repeated:
        return []
    if f.optional or f.type == T_MESSAGE:
        return None
    if f.type == T_BOOL:
        return False
    if f.type == T_STRING:
        return ""
    if f.type == T_ENUM:
        return schema.enums.get(f.type_name, {}).get(0, 0)
    if f.type in LEN_TYPES:
        return ""
    if f.type in (T_FLOAT, T_DOUBLE):
        return 0.0
    return 0


def _apply_rules(value, rules):
    """(value, withheld?) after the entry's rules."""
    if isinstance(value, float) and not math.isfinite(value):
        value = None
    for r in rules:
        if value is None:
            break
        if r == "unspecified_none" and value == "UNSPECIFIED":
            value = None
        elif r == "empty_none" and value == "":
            value = None
        elif r == "flt_max_none" and isinstance(value, (int, float)) and value >= FLOAT_SENTINEL:
            value = None
        elif r == "fraction" and isinstance(value, (int, float)) and not -1e-3 <= value <= 1.001:
            value = None
    return value, "withhold" in rules


class Readings:
    """TABLE compiled against one schema. `build(decoded)` gives the readings of a snapshot."""

    def __init__(self, schema, response_type, table=TABLE):
        self.schema = schema
        self.response_type = response_type
        self.entries = []      # (entry, [Field per path step])
        self.missing = []      # reading names whose field this build does not declare
        self.info = {}         # reading name -> {"unit", "field", "note", "verified"}
        for e in table:
            if e.field in PRIVATE_PATHS:
                continue                  # never a reading, never listed: see PRIVATE_PATHS
            steps = self._resolve(e.field)
            if steps is None or not self._fits(e, steps):
                self.missing.append(e.name)
                continue
            self.entries.append((e, steps))
            names = [e.name] if e.kind != "count" else list(e.params[2].values())
            for n in names:
                self.info[n] = {"unit": e.unit, "field": e.field, "note": e.note,
                                "verified": n in VERIFIED, "withheld": "withhold" in e.rules}

    def _resolve(self, field):
        msg, steps = self.response_type, []
        for part in field.split("."):
            table = self.schema.messages.get(msg)
            if table is None:
                return None
            f = next((f for f in table.values() if f.name == part), None)
            if f is None:
                return None
            steps.append(f)
            msg = f.type_name
        return steps

    def _fits(self, e, steps):
        last = steps[-1]
        if any(f.repeated for f in steps[:-1]):
            return False
        if e.kind == "present":
            return last.type == T_MESSAGE and not last.repeated
        if e.kind == "count":
            if last.type != T_MESSAGE or not last.repeated:
                return False
            sub = self.schema.messages.get(last.type_name, {})
            names = {f.name for f in sub.values()}
            return e.params[0] in names and e.params[1] in names
        return last.type != T_MESSAGE

    def build(self, decoded):
        """{"source": "telemetry", "readings": {...}, "withheld": {...}, "other": {...},
        "events": [...]}. Live readings only: never history, never fed to the log's
        State.apply, never written to the session records. No PRIVATE_PATHS field is anywhere
        in it."""
        readings, withheld, used, zeros = {}, {}, set(), []
        for e, steps in self.entries:
            node = decoded
            parts = e.field.split(".")
            ok = True
            for part in parts[:-1]:
                node = node.get(part) if isinstance(node, dict) else None
                if not isinstance(node, dict):
                    ok = False
                    break
            if not ok:
                continue
            leaf = parts[-1]
            if e.kind == "present":
                readings[e.name] = isinstance(node.get(leaf), dict)
                continue
            if "in_other" not in e.rules:
                used.add(tuple(parts))
            if e.kind == "count":
                items = node.get(leaf)
                if not isinstance(items, list):
                    continue
                tkey, akey, names = e.params
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    name = names.get(item.get(tkey))
                    amount = item.get(akey, 0)
                    if name and isinstance(amount, int) and not isinstance(amount, bool):
                        readings[name] = readings.get(name, 0) + amount
                continue
            if leaf in node:
                value = node[leaf]
            else:
                value = _default(self.schema, steps[-1])
                if value is None:
                    continue
                if "unsent_none" in e.rules:
                    value = None
            value, hold = _apply_rules(value, e.rules)
            (withheld if hold else readings)[e.name] = value
            if value == 0 and "zero_unpowered" in e.rules:
                zeros.append(e.name)
        if readings.get("power_engines") is not True:
            readings.update(dict.fromkeys(zeros))
        events = events_of(decoded)
        other = _without(decoded, used | {EVENTS_PATH}, ())
        for private in _PRIVATE:
            other = _drop(other, private)
        return {"source": SOURCE, "readings": readings, "withheld": withheld,
                "other": other or {}, "events": events}


def events_of(decoded, limit=MAX_EVENTS_PER_SNAPSHOT):
    """The event type names in a snapshot, e.g. ["ACTOR_ENTER_SEAT"], at most `limit`. From
    CSR sc_telemetry.py lines 508-510 (`frame_events`). Changed: bad shapes are skipped,
    numbers kept as numbers, a cap."""
    node = decoded.get(EVENTS_PATH[0]) if isinstance(decoded, dict) else None
    items = node.get(EVENTS_PATH[1]) if isinstance(node, dict) else None
    out = []
    for e in (items[:limit] if isinstance(items, list) else ()):
        if isinstance(e, dict):
            t = e.get("type", "UNSPECIFIED")
            out.append(t if isinstance(t, (str, int)) else "UNSPECIFIED")
    return out


def _without(node, used, prefix):
    """A copy of the tree without the used leaves, empty messages dropped."""
    if not isinstance(node, dict):
        return node
    out = {}
    for k, v in node.items():
        p = prefix + (k,)
        if p in used:
            continue
        if isinstance(v, dict):
            v = _without(v, used, p)
            if not v:
                continue
        out[k] = v
    return out


def _drop(node, steps):
    """A copy of `node` without the leaf at `steps` (a tuple of names), looked for in every
    message of a repeated field on the way. A message the drop leaves empty is dropped, as
    `_without` drops one, except an item of a list, which keeps its place. `node` is never
    changed (the lists `_without` keeps are the decoded tree's own)."""
    if isinstance(node, list):
        return [_drop(x, steps) if isinstance(x, dict) else x for x in node]
    if not isinstance(node, dict) or steps[0] not in node:
        return node
    out = dict(node)
    if len(steps) == 1:
        del out[steps[0]]
        return out
    child = _drop(out[steps[0]], steps[1:])
    if isinstance(child, dict) and not child:
        del out[steps[0]]
    else:
        out[steps[0]] = child
    return out


# From CSR sc_telemetry.py lines 486-505 (`flatten`). Changed: keeps the events, no sentinel
# cleaning (the rules above do that for the table's fields), and a depth cap.
def flatten(tree, prefix="", out=None, depth=0):
    """{"vehicle.state.shields.level": 0.8, ...}: the `other` tree as dotted paths, for a view
    that lists whatever a new build sends."""
    out = {} if out is None else out
    if depth > 32:
        return out
    if isinstance(tree, dict):
        for k, v in tree.items():
            flatten(v, "%s.%s" % (prefix, k) if prefix else str(k), out, depth + 1)
    elif isinstance(tree, list) and tree and all(isinstance(x, dict) for x in tree):
        for i, x in enumerate(tree):
            flatten(x, "%s[%d]" % (prefix, i), out, depth + 1)
    else:
        out[prefix] = tree
    return out
