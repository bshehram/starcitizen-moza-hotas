"""Pure: a reader snapshot -> Inputs, the fields the effects and the gate use (plan T693 section 5.5).

The snapshot is what `dashboard/scdash/telemetry.py`'s `TelemetryReader.latest()` hands out:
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
memory, never the name. `vehicle_class` is kept only when it is 1 to 64 of [A-Za-z0-9_] (the
touchdown effect learns by class). A state word is kept only when it looks like an enum name.

No clock: the caller gives each snapshot's time `t` (the time it was received, on the caller's
monotonic clock), and the same snapshot object read again gives the same Inputs, with the same
`seq`, so filters and one-shots act once per snapshot however often the loop ticks.
"""
import hashlib
import math
import re
from collections import namedtuple

FIELDS = ("seq", "t", "locomotion", "crew_role", "in_vehicle", "vehicle_type", "vehicle_class",
          "entity_changed", "landed", "gear", "vtol", "boost_engaged", "speed_mps",
          "vertical_speed_mps", "radar_altitude_m", "g_force", "decoys", "noise",
          "atmospheric_density", "ffb_frame")

# A small immutable record; every field but seq and t is None when not known.
Inputs = namedtuple("Inputs", FIELDS, defaults=(None,) * len(FIELDS))

ENUM_RE = re.compile(r"[A-Z][A-Z0-9_]{0,31}")
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,64}")
INSTRUMENTS = ("vehicle", "state", "flight", "instruments")
FLOAT_SENTINEL = 1e38          # the game's "no value" (FLT_MAX), as the reader's own rule


def _enum(value):
    return value if isinstance(value, str) and ENUM_RE.fullmatch(value) else None


def _bool(value):
    return value if isinstance(value, bool) else None


def _num(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) \
            and abs(value) < FLOAT_SENTINEL:
        return float(value)
    return None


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
                "atmospheric_density": _density(readings, other)}
