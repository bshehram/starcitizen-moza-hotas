"""A decoded telemetry snapshot -> plain readings with units a view can use directly.

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES). Everything else in this file is
this project's own.

TABLE below is the one place that maps the stream's field names to reading names. It is
compiled against the schema read from the installed program file, so:

- a field this build does not declare (a 5.0 field on 4.10, or a field a patch renamed) simply
  gives no reading, and `Readings.missing` lists it for `status`;
- every field the table does not use is kept in `other`, a tree with the stream's own names, so
  that a new patch's fields can be shown without touching the decoder. The exception is the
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

# Rules, applied in this order: unspecified_none, empty_none, flt_max_none, zero_none, fraction,
# withhold. Each is a quirk recorded by another tool, or my reading, and unverified.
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
       ("zero_none", "fraction"),
       "0 to 1; not sent until the ship has power (2 s before the engines flag), then 1.0 "
       "falling, and it did not move during the quantum jump " + _REC + "; so 0 shows as none: "
       "a truly empty tank shows as none too"),
    _e("fuel_quantum_frac", "vehicle.state.flight.instruments.quantum_fuel", "fraction",
       ("zero_none", "fraction"), "always 0 on 4.10 " + _SG + ", so 0 shows as none; never "
       "sent at all in the recordings, the quantum jump included " + _REC + "; the ship band "
       "draws its QT row, under H2, only above 0, and the user saw none in the Golem OX on "
       "2026-12-02 (their report), through a quantum jump to New Babbage (arrival 8:10:50 AM) "
       "[seen 2026-12-02, Game.log]"),
    _e("g_force", "vehicle.state.flight.instruments.g_meter.current", "G", (),
       "spikes far past the limit on mode switches and contact " + _CSR),
    _e("g_limit", "vehicle.state.flight.instruments.g_meter.max", "G", (),
       "the ship's limit, changes with flight state " + _CSR),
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
       "on for exactly the quantum jump and never otherwise, with esp off then: that pair is "
       "readouts.py's jump rule (one jump, one ship) " + _REC + "; not the user's limiter, "
       "not shown on the page"),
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
        elif r == "zero_none" and value == 0:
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
        readings, withheld, used = {}, {}, set()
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
            value, hold = _apply_rules(value, e.rules)
            (withheld if hold else readings)[e.name] = value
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
