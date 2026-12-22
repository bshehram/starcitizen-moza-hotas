"""Pure: a reader snapshot -> Inputs, the fields the effects and the gate use (plan T693 section 5.5).

The snapshot is what `dashboard/scdash/telemetry_sdk.py`'s `SdkReader.latest()` hands out:
{"source", "stale", "readings", "withheld", "other", "schema"}. In `readings` a name is left out
when its message is missing, and holds the proto default when the message is there and the field
was not sent (F1: absent means zero, but only inside a message that is present) [seen 2026-12-13,
read in telemetry_readings.py]. This module keeps that rule:

- with no vehicle part (`in_vehicle` not true) every vehicle field is None, whatever else came;
- `atmospheric_density` is read from `other` (F3); when the flight instruments message is present
  (`speed_mps` is in `readings`) and the density is not, it is 0.0; else None;
- the countermeasure counts are items of a repeated field: the reader gives 0 for an item that is
  there with no amount, and leaves the name out when the item is missing [seen 2026-12-13, read in
  telemetry_readings.py]. So a count left out is not known (None), never 0, whatever else the
  snapshot holds (G8): one dropped list in flight must not read as a launch.

Inputs never holds the balance, the seat, an entity id or a preset name (R29). `vehicle_entity`
is kept only as `entity_changed`; to tell a change, the model keeps a digest of the last entity in
memory, never the name. `vehicle_class` is kept only when it is 1 to 64 of [A-Za-z0-9_] (a
change of it starts the touchdown effect's sink history afresh). A state word is kept only when it looks like an enum name.

No clock: the caller gives each snapshot's time `t` (the time it was received, on the caller's
monotonic clock), and the same snapshot object read again gives the same Inputs, with the same
`seq`, so filters and one-shots act once per snapshot however often the loop ticks.

Plan section 13.6 (R55) adds nine vehicle fields, each None when not known: `g_limit` (the G
gauge's `max`, finite and >= 0), `boost_critical`, `warn_hit` and `warn_misl` (enum words),
`power_engines` and `power_weapons`, `weapons_ready` (true when an item of
`other["weapons"]["weapons"]` has `ready_to_fire` true, false when that list is there and none has,
None with no list), and `master` and `jump`, the dashboard's two rules (`master_of`, `jump_of`:
`dashboard/scdash/readouts.py`'s `_master` and `_jump` written again here, because the service
imports nothing of the dashboard's but its sources, R20; a test runs every combination of their
inputs through both). The rules' other inputs (`warn_qdrv`, `speed_limiter`, the two shield flags,
5.0's `master_mode`) are read here and not kept.

Plan section 13.16.6 (RW1) adds eleven more, each None when not known and with no vehicle part:
`esp`, `g_safe`, `power_powerplants`, `power_shields` (the reading `power_shield_generators`),
`power_sensors`, `lights_on` and `lamp` (`light_amplification`), booleans; `warn_prox` and
`warn_shld`, enum words; and `boost_reserves` (`boost_reserves_frac`) and `fuel_hydrogen`
(`fuel_hydrogen_frac`), finite numbers from 0 to 1 inclusive, anything else None. `esp` and
`power_powerplants` are the same readings the two rules read: the rules take them from the
snapshot's readings, the fields keep them as booleans, and nothing reads them twice into different
values. A trace line written before them reads with them None.

T1082 (Dec 19, 2026) adds `op_mode`: the seat's operator mode in the ship's own word (5.0's
`actor.state.operator_mode`, the dashboard's reading `operator_mode`), one of OPERATOR_MODES; None
for anything else (not sent, UNSPECIFIED, a word the list lacks) and with no vehicle part. The game
sends it only while seated [ref: CIG's field text]. What it decides is in effects.py (`seat_mode`).

Dec 22, 2026 adds `shield_level` (the reading of the same name), a fraction as `boost_reserves` is; None
when not known. The mining laser's belief reads it (effects.py, `beliefs`, rule 8).
"""
import hashlib
import math
import re
from collections import namedtuple

FIELDS = ("seq", "t", "locomotion", "crew_role", "in_vehicle", "vehicle_type", "vehicle_class",
          "entity_changed", "landed", "gear", "vtol", "boost_engaged", "speed_mps",
          "vertical_speed_mps", "radar_altitude_m", "g_force", "decoys", "noise",
          "atmospheric_density", "ffb_frame",
          # plan T1009 stage B2: which source gave `master` and `jump` ("stream" or "rule"), None with no
          # vehicle part; before the 13.6 fields, which tests pin as the last ones
          "master_from", "jump_from",
          # T1082: the ship's own operator mode, one of OPERATOR_MODES; here for the same reason
          "op_mode",
          # Dec 22, 2026: the shields' level, 0 to 1; here for the same reason
          "shield_level",
          # plan section 13.6 (R55); an Inputs made without them (an old trace) has them None
          "g_limit", "boost_critical", "warn_hit", "warn_misl", "power_engines", "power_weapons",
          "weapons_ready", "master", "jump",
          # plan section 13.16.6 (RW1); None as above in an Inputs made without them
          "esp", "g_safe", "warn_prox", "warn_shld", "power_powerplants", "power_shields",
          "power_sensors", "lights_on", "lamp", "boost_reserves", "fuel_hydrogen")

# A small immutable record; every field but seq and t is None when not known.
Inputs = namedtuple("Inputs", FIELDS, defaults=(None,) * len(FIELDS))

ENUM_RE = re.compile(r"[A-Z][A-Z0-9_]{0,31}")
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,64}")
INSTRUMENTS = ("vehicle", "state", "flight", "instruments")
WEAPONS = ("weapons", "weapons")
FLOAT_SENTINEL = 1e38          # the game's "no value" (FLT_MAX), as the reader's own rule

# The dashboard's words for the two rules (readouts.QDRV_LIT, MASTER_MODES and QT_STATES, H9): the quantum
# drive's light lit; 5.0's own master field, which wins when it gives one of these words (plan T1009 stage
# B2, R-B4: UNSPECIFIED or another word is absent, and the rule decides); and 5.0's quantum states, of which
# TRAVELING is the jump (readouts.JUMP_FIELD). Only the sources change: no effect, size or timing does.
QDRV_LIT = ("NOMINAL", "MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")
MASTER_MODES = {"NAVIGATION": "NAV", "SCM": "SCM", "STEALTH": "STEALTH"}
QT_STATES = ("OFF", "IDLE", "ALIGNING", "TRAVELING", "COOLDOWN")
# The operator modes 5.0 sends (CIG's proto through the dashboard's readings table, T1082).
OPERATOR_MODES = ("INACTIVE", "FLIGHT", "COMBAT", "TURRET", "MISSILE", "SCANNING", "MINING",
                  "QUANTUM_NAVIGATION", "REFUEL", "SALVAGE")


def master_field(r):
    """5.0's own master word ("NAV", "SCM" or "STEALTH"), or None (absent, UNSPECIFIED, unknown)."""
    value = r.get("master_mode")
    return MASTER_MODES[value] if isinstance(value, str) and value in MASTER_MODES else None


def jump_field(r):
    """5.0's own word for the jump: True while `qt_state` is TRAVELING, False in another known state,
    None when absent, UNSPECIFIED or unknown (the rule decides)."""
    value = r.get("qt_state")
    return value == "TRAVELING" if isinstance(value, str) and value in QT_STATES else None


def master_of(r):
    """The master mode from one snapshot's readings: "SCM", "NAV", "STEALTH" (5.0's field only) or
    None. The dashboard's `readouts._master`, word for word in effect (plan 13.4, H9): 5.0's field when
    it gives a word (`master_field`); else SCM is the quantum light `OFF` with shields or engines
    powered, and NAV is the light lit, both shield flags not on, and the engines or the power plant
    on. Pure."""
    word = master_field(r)
    if word is not None:
        return word
    qdrv = r.get("warn_qdrv")
    shields = r.get("power_shield_generators") is True or r.get("power_shield_emitters") is True
    engines = r.get("power_engines") is True
    if qdrv == "OFF":
        return "SCM" if shields or engines else None
    powered = engines or r.get("power_powerplants") is True
    if isinstance(qdrv, str) and qdrv in QDRV_LIT and not shields and powered:
        return "NAV"
    return None


def jump_of(r):
    """Whether one snapshot's readings say the ship is in a quantum jump: True, False or None (not
    known). The dashboard's `readouts._jump` (plan 13.4, H9): `speed_limiter` on and `esp` off,
    the quantum light lit, the engines on and both shield flags off. False when the pair does not
    hold or one of the four shows no jump; None when the pair holds and one of the four is not
    sent. 5.0's `qt_state` decides alone when it gives a word (`jump_field`, plan T1009 B2). Pure."""
    word = jump_field(r)
    if word is not None:
        return word
    if r.get("speed_limiter") is not True or r.get("esp") is not False:
        return False
    qdrv, engines = r.get("warn_qdrv"), r.get("power_engines")
    shields = (r.get("power_shield_generators"), r.get("power_shield_emitters"))
    if ((isinstance(qdrv, str) and qdrv not in QDRV_LIT) or engines is False
            or any(s is True for s in shields)):
        return False
    if not isinstance(qdrv, str) or engines is not True or any(s is not False for s in shields):
        return None
    return True


def operator_mode(r):
    """The seat's operator mode in the ship's own word, or None (module text)."""
    value = r.get("operator_mode")
    return value if isinstance(value, str) and value in OPERATOR_MODES else None


def _enum(value):
    return value if isinstance(value, str) and ENUM_RE.fullmatch(value) else None


def _bool(value):
    return value if isinstance(value, bool) else None


def _num(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    try:                                     # an int too large for a float raises here
        finite = math.isfinite(value)
    except OverflowError:
        return None
    if finite and abs(value) < FLOAT_SENTINEL:
        return float(value)
    return None


def _frac(value):
    """A fraction: a finite number from 0 to 1 inclusive, else None (plan 13.16.6). A value within
    FRAC_SLACK outside it (the dashboard's reader passes -0.001 to 1.001) is clamped into it."""
    value = _num(value)
    if value is None or not -FRAC_SLACK <= value <= 1.0 + FRAC_SLACK:
        return None
    return min(1.0, max(0.0, value))


FRAC_SLACK = 0.001


def _count(readings, name):
    """A count of 0 or more; None for anything else, a count left out included (G8)."""
    value = readings.get(name)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _path(tree, path):
    for part in path:
        if not isinstance(tree, dict):
            return None
        tree = tree.get(part)
    return tree


def _density(readings, other):
    instruments = _path(other, INSTRUMENTS)
    if isinstance(instruments, dict) and "atmospheric_density" in instruments:
        value = _num(instruments["atmospheric_density"])
        return value if value is not None and value >= 0 else None
    if "speed_mps" in readings:        # the instruments message is there: absent means zero (F1)
        return 0.0
    return None


def _weapons_ready(other):
    """True when an item of other["weapons"]["weapons"] has `ready_to_fire` true; False when that
    list is there and none has (an empty list included); None with no list (plan 13.4)."""
    items = _path(other, WEAPONS)
    if not isinstance(items, list):
        return None
    return any(isinstance(item, dict) and item.get("ready_to_fire") is True for item in items)


class Model:
    """Reads snapshots into Inputs. Keeps, in memory only: the newest snapshot object (to tell a
    new snapshot from the same one), its Inputs, a digest of the last vehicle entity, and
    `ffb_frames`, the count of snapshots that carried `other["force_feedback"]` (R20)."""

    def __init__(self):
        self._snapshot = None
        self._inputs = None
        self._seq = 0
        self._entity = None
        self.ffb_frames = 0

    def read(self, snapshot, t):
        """The Inputs of `snapshot` received at time `t`, or None for no snapshot."""
        if snapshot is None:
            return None
        if snapshot is self._snapshot:
            return self._inputs
        if _num(t) is None:
            raise TypeError("t must be a finite number")
        get = snapshot.get if isinstance(snapshot, dict) else (lambda _k: None)
        readings = get("readings")
        readings = readings if isinstance(readings, dict) else {}
        withheld = get("withheld")
        withheld = withheld if isinstance(withheld, dict) else {}
        other = get("other")
        other = other if isinstance(other, dict) else {}
        self._seq += 1
        frame = "force_feedback" in other
        if frame:
            self.ffb_frames += 1
        fields = {"seq": self._seq, "t": float(t),
                  "locomotion": _enum(readings.get("locomotion")),
                  "crew_role": _enum(readings.get("crew_role")),
                  "in_vehicle": _bool(readings.get("in_vehicle")), "ffb_frame": frame}
        if fields["in_vehicle"] is True:
            fields.update(self._vehicle(readings, withheld, other))
        inputs = Inputs(**fields)
        self._snapshot, self._inputs = snapshot, inputs
        return inputs

    def _vehicle(self, readings, withheld, other):
        entity = readings.get("vehicle_entity")
        changed = False
        if isinstance(entity, str) and entity:
            digest = hashlib.blake2b(entity.encode("utf-8", "replace"), digest_size=16).digest()
            changed = self._entity is not None and digest != self._entity
            self._entity = digest
        cls = readings.get("vehicle_class")
        g_limit = _num(readings.get("g_limit"))
        return {"vehicle_type": _enum(readings.get("vehicle_type")),
                "vehicle_class": cls if isinstance(cls, str) and CLASS_RE.fullmatch(cls) else None,
                "entity_changed": changed,
                "landed": _bool(readings.get("landed")),
                "gear": _enum(readings.get("gear")),
                "vtol": _enum(withheld.get("vtol")),
                "boost_engaged": _bool(readings.get("boost_engaged")),
                "speed_mps": _num(readings.get("speed_mps")),
                "vertical_speed_mps": _num(readings.get("vertical_speed_mps")),
                "radar_altitude_m": _num(readings.get("radar_altitude_m")),
                "g_force": _num(readings.get("g_force")),
                "decoys": _count(readings, "decoys"),
                "noise": _count(readings, "noise"),
                "atmospheric_density": _density(readings, other),
                "g_limit": g_limit if g_limit is not None and g_limit >= 0 else None,
                "boost_critical": _bool(readings.get("boost_critical")),
                "warn_hit": _enum(readings.get("warn_hit")),
                "warn_misl": _enum(readings.get("warn_misl")),
                "power_engines": _bool(readings.get("power_engines")),
                "power_weapons": _bool(readings.get("power_weapons")),
                "weapons_ready": _weapons_ready(other),
                "master": master_of(readings),
                "jump": jump_of(readings),
                "master_from": "stream" if master_field(readings) is not None else "rule",
                "jump_from": "stream" if jump_field(readings) is not None else "rule",
                "op_mode": operator_mode(readings),
                "shield_level": _frac(readings.get("shield_level")),
                "esp": _bool(readings.get("esp")),
                "g_safe": _bool(readings.get("g_safe")),
                "warn_prox": _enum(readings.get("warn_prox")),
                "warn_shld": _enum(readings.get("warn_shld")),
                "power_powerplants": _bool(readings.get("power_powerplants")),
                "power_shields": _bool(readings.get("power_shield_generators")),
                "power_sensors": _bool(readings.get("power_sensors")),
                "lights_on": _bool(readings.get("lights_on")),
                "lamp": _bool(readings.get("light_amplification")),
                "boost_reserves": _frac(readings.get("boost_reserves_frac")),
                "fuel_hydrogen": _frac(readings.get("fuel_hydrogen_frac"))}
