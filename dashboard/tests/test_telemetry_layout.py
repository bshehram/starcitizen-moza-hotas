"""`telemetry_layout.Layout` (plan T1009 4.2, stage S3): the layout line as tables, and `sparse()`,
the bridge's printed frame in the old decoder's form.

R-P2 by machine: frames generated over an invented layout (`FIXTURE`, in 4.2's shape: every type
protobuf has, `optional`, a oneof, repeated scalars, enums and messages, an enum whose values do
not all carry its prefix, NaN, unknown ordinals, empty sub-messages), each encoded once to the
wire's bytes by a test-only encoder and printed once as the bridge prints it (proto3 JSON with
every no-presence field, prost-reflect's rules, `scsdk/bridge/src/wire.rs`), then decoded by both
paths: `telemetry_proto.Schema.decode` (the old decoder, a `Schema` built from the same layout)
and `Layout.sparse`; `Readings.build()` of the two must agree in `readings`, `withheld`, `other`
and `events`, floats to 6 significant digits. When `scsdk/bin/scbridge.exe layout` works, the same
runs over the real layout too (`RealLayout`; it skips otherwise). Every value here is invented.
"""
import base64
import copy
import json
import math
import random
import struct
import subprocess
import sys
import unittest
from pathlib import Path

import scdash_testlib as lib  # noqa: F401 - puts dashboard/ on sys.path

from scdash import telemetry_proto as proto
from scdash import telemetry_readings as readings_mod
from scdash.telemetry_layout import Layout, MAX_STRING

P = "sc.game.telemetry.v1."


def F(name, number, ftype, type_name="", repeated=False, optional=False, oneof=None):
    return {"name": name, "number": number, "type": ftype, "type_name": type_name and P + type_name,
            "repeated": repeated, "optional": optional, "oneof": oneof}


def _msgs():
    return {
        "TelemetryStreamResponse": [F("header", 1, "message", "FrameHeader"), F("vehicle", 3, "message", "VehicleFrame"),
                                    F("events", 5, "message", "EventsFrame"), F("actor", 6, "message", "ActorFrame"),
                                    F("game", 9, "message", "GameFrame"), F("extras", 20, "message", "Extras")],
        "FrameHeader": [F("sequence", 1, "uint64"), F("game_time_unix_ms", 2, "int64")],
        "VehicleFrame": [F("state", 1, "message", "VehicleState")],
        "VehicleState": [F("name", 1, "string"), F("health", 2, "float"), F("shields", 3, "message", "Shields"),
                         F("flight", 4, "message", "VehicleFlight"), F("lights_enabled", 5, "bool"),
                         F("master_mode", 6, "message", "MasterMode"), F("type", 7, "enum", "VehicleType")],
        "MasterMode": [F("mode", 1, "enum", "VehicleMasterMode"), F("spooled", 2, "bool")],
        "Shields": [F("level", 1, "float"), F("faces", 2, "float", repeated=True)],
        "VehicleFlight": [F("state", 1, "message", "FlightState"), F("instruments", 2, "message", "Instruments"),
                          F("settings", 3, "message", "FlightSettings")],
        "FlightState": [F("is_landed", 1, "bool"), F("gear", 2, "enum", "GearState")],
        "Instruments": [F("speed", 1, "float"), F("altitude", 2, "float", optional=True, oneof=0),
                        F("radar_altitude", 3, "float"), F("g_meter", 4, "message", "Gauge")],
        "FlightSettings": [F("ifcs_coupled", 1, "message", "Toggle")],
        "Toggle": [F("active", 1, "bool"), F("enabled", 2, "bool")],
        "Gauge": [F("current", 1, "float"), F("max", 2, "float")],
        "EventsFrame": [F("events", 1, "message", "GameEvent", repeated=True)],
        "GameEvent": [F("type", 1, "enum", "GameEvent.GameEventType")],
        "ActorFrame": [F("vitals", 1, "message", "ActorVitals"), F("state", 2, "message", "ActorState")],
        "ActorVitals": [F("health", 1, "message", "Gauge")],
        "ActorState": [F("locomotion", 1, "enum", "ActorLocomotionState"), F("uec_balance", 2, "int64"),
                       F("seat_name", 3, "string"), F("player_name", 9, "string"),
                       F("tracked_contract", 10, "message", "TrackedContract")],
        "TrackedContract": [F("revision", 1, "uint32"), F("details", 2, "message", "ContractDetails")],
        "ContractDetails": [F("contract_id", 1, "string"), F("title", 2, "string"),
                            F("objectives_completed", 3, "uint32"), F("objectives_total", 4, "uint32")],
        "GameFrame": [F("state", 1, "enum", "GameState"), F("menu_open", 2, "bool"),
                      F("debug", 3, "message", "GameDebug")],
        "GameDebug": [F("server_fps", 1, "float", optional=True, oneof=0),
                      F("shard_id", 10, "string", optional=True, oneof=1),
                      F("shard_name", 11, "string", optional=True, oneof=2)],
        "Extras": [F("d", 1, "double"), F("f", 2, "float"), F("i64", 3, "int64"), F("u64", 4, "uint64"),
                   F("i32", 5, "int32"), F("fx64", 6, "fixed64"), F("fx32", 7, "fixed32"), F("b", 8, "bool"),
                   F("s", 9, "string"), F("by", 10, "bytes"), F("u32", 11, "uint32"), F("mixed", 12, "enum", "Mixed"),
                   F("sf32", 13, "sfixed32"), F("sf64", 14, "sfixed64"), F("si32", 15, "sint32"),
                   F("si64", 16, "sint64"), F("rf", 17, "float", repeated=True),
                   F("re", 18, "enum", "GearState", repeated=True), F("rm", 19, "message", "Gauge", repeated=True),
                   F("oi", 20, "int32", optional=True, oneof=0), F("os", 21, "string", optional=True, oneof=1),
                   F("ca", 22, "int32", oneof=2), F("cb", 23, "message", "Gauge", oneof=2),
                   F("rs", 24, "string", repeated=True)],
    }


def _enum(name, *values):
    prefix = proto.enum_prefix(name.rsplit(".", 1)[-1])
    return {str(n): v[1:] if v.startswith("=") else prefix + v for n, v in values}


ENUMS = {
    "GearState": _enum("GearState", (0, "UNSPECIFIED"), (1, "RETRACTED"), (2, "DEPLOYED")),
    "VehicleMasterMode": _enum("VehicleMasterMode", (0, "UNSPECIFIED"), (1, "NAV"), (2, "SCM")),
    "VehicleType": _enum("VehicleType", (0, "UNSPECIFIED"), (1, "SPACESHIP")),
    "GameEvent.GameEventType": _enum("GameEventType", (0, "UNSPECIFIED"), (2, "ACTOR_DEAD"), (3, "ACTOR_ENTER_SEAT")),
    "ActorLocomotionState": _enum("ActorLocomotionState", (0, "UNSPECIFIED"), (1, "ON_FOOT"), (2, "SEATED")),
    "GameState": _enum("GameState", (0, "UNSPECIFIED"), (1, "MENU"), (2, "IN_GAME")),
    "Mixed": _enum("Mixed", (0, "NONE"), (1, "=OTHER_ONE"), (-1, "NEGATIVE")),   # not all prefixed: kept whole
}


def layout_line():
    """The invented layout as the `layout` line's object (a fresh copy each call)."""
    return {"t": "layout", "schema": "sc.game.telemetry.v1", "hash": "0123456789abcdef",
            "frame": P + "TelemetryStreamResponse", "contract": P + "ContractDetails",
            "messages": {P + k: v for k, v in _msgs().items()}, "enums": {P + k: dict(v) for k, v in ENUMS.items()}}


def layout():
    return Layout.from_line(layout_line())


def schema_of(lay):
    """The old decoder built from the same layout (its tables filled directly)."""
    s = proto.Schema()
    s.messages = {m: dict(t) for m, t in lay.messages.items()}
    s.enums = {e: dict(v) for e, v in lay.enums.items()}
    s.hash = lay.hash
    return s


# --------------------------------------------------------------------------- test-only wire tools

def _varint(v):
    v &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            return bytes(out)


def _key(no, wt):
    return _varint(no << 3 | wt)


def _scalar(t, v):
    """(wire type, payload) of one value."""
    if t == proto.T_FLOAT:
        return 5, struct.pack("<f", v)
    if t == proto.T_DOUBLE:
        return 1, struct.pack("<d", v)
    if t in (proto.T_FIXED32, proto.T_SFIXED32):
        return 5, struct.pack("<I" if t == proto.T_FIXED32 else "<i", v)
    if t in (proto.T_FIXED64, proto.T_SFIXED64):
        return 1, struct.pack("<Q" if t == proto.T_FIXED64 else "<q", v)
    if t in (proto.T_SINT32, proto.T_SINT64):
        return 0, _varint((v << 1) ^ (v >> 63))
    if t == proto.T_BOOL:
        return 0, _varint(1 if v else 0)
    return 0, _varint(v)


def _is_default(f, v):
    if f.type == proto.T_FLOAT or f.type == proto.T_DOUBLE:
        return v == 0.0 and not math.isnan(v)
    return v in (0, False, "", b"")


def encode(lay, mname, tree):
    """Proto3 bytes of `tree` (what the game sent: a key present was set), as protobuf writes them."""
    out = bytearray()
    for f in lay.messages[mname].values():
        if f.name not in tree:
            continue
        v = tree[f.name]
        if f.repeated:
            if not v:
                continue
            if f.type in (proto.T_MESSAGE, proto.T_STRING, proto.T_BYTES):
                for item in v:
                    data = encode(lay, f.type_name, item) if f.type == proto.T_MESSAGE else (
                        item.encode("utf-8") if isinstance(item, str) else item)
                    out += _key(f.number, 2) + _varint(len(data)) + data
            else:
                data = b"".join(_scalar(f.type, x)[1] for x in v)
                out += _key(f.number, 2) + _varint(len(data)) + data
            continue
        presence = f.optional or f.oneof is not None or f.type == proto.T_MESSAGE
        if not presence and _is_default(f, v):
            continue
        if f.type == proto.T_MESSAGE:
            data = encode(lay, f.type_name, v)
            out += _key(f.number, 2) + _varint(len(data)) + data
        elif f.type in (proto.T_STRING, proto.T_BYTES):
            data = v.encode("utf-8") if isinstance(v, str) else v
            out += _key(f.number, 2) + _varint(len(data)) + data
        else:
            wt, data = _scalar(f.type, v)
            out += _key(f.number, wt) + data
    return bytes(out)


def _f32_text(v):
    """The shortest text that reads back as the same float32, as the bridge's serde prints it."""
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Infinity" if v > 0 else "-Infinity"
    x = struct.unpack("<f", struct.pack("<f", v))[0]
    for digits in range(1, 10):
        s = "%.*g" % (digits, x)
        if struct.unpack("<f", struct.pack("<f", float(s)))[0] == x:
            return float(s)
    return x


def _printed_value(lay, f, v):
    if f.type == proto.T_MESSAGE:
        return printed(lay, f.type_name, v)
    if f.type == proto.T_ENUM:
        return lay.full_enums[f.type_name].get(v, v)
    if f.type == proto.T_FLOAT:
        return _f32_text(v)
    if f.type == proto.T_DOUBLE:
        return "NaN" if math.isnan(v) else ("Infinity" if v == math.inf else ("-Infinity" if v == -math.inf else v))
    if f.type == proto.T_BYTES:
        return base64.b64encode(v).decode("ascii")
    return v


DEFAULTS = {proto.T_BOOL: False, proto.T_STRING: "", proto.T_BYTES: b"", proto.T_FLOAT: 0.0, proto.T_DOUBLE: 0.0}


def printed(lay, mname, tree):
    """`tree` as the bridge prints it (wire.rs): every no-presence field, a default included; an
    `optional` / oneof field or a sub-message only when set; a repeated field always a list."""
    out = {}
    for f in lay.messages[mname].values():
        if f.repeated:
            out[f.name] = [_printed_value(lay, f, x) for x in tree.get(f.name, [])]
        elif f.name in tree:
            out[f.name] = _printed_value(lay, f, tree[f.name])
        elif not (f.optional or f.oneof is not None or f.type == proto.T_MESSAGE):
            out[f.name] = _printed_value(lay, f, DEFAULTS.get(f.type, 0))
    return out


def wire_json(obj):
    """Through JSON text and back, as the line crosses the pipe."""
    return json.loads(json.dumps(obj))


# --------------------------------------------------------------------------- generated frames

RANGES = {proto.T_INT64: (-(1 << 63), (1 << 63) - 1), proto.T_UINT64: (0, (1 << 64) - 1),
          proto.T_INT32: (-(1 << 31), (1 << 31) - 1), proto.T_UINT32: (0, (1 << 32) - 1),
          proto.T_FIXED64: (0, (1 << 64) - 1), proto.T_FIXED32: (0, (1 << 32) - 1),
          proto.T_SFIXED32: (-(1 << 31), (1 << 31) - 1), proto.T_SFIXED64: (-(1 << 63), (1 << 63) - 1),
          proto.T_SINT32: (-(1 << 31), (1 << 31) - 1), proto.T_SINT64: (-(1 << 63), (1 << 63) - 1)}


def _gen_value(rng, lay, f, depth):
    t = f.type
    if t == proto.T_MESSAGE:
        return gen(rng, lay, f.type_name, depth + 1)
    if t == proto.T_ENUM:
        known = sorted(lay.full_enums[f.type_name])
        return rng.choice(known + [0, 0, 77])               # 0 often; 77 an ordinal the layout does not know
    if t in (proto.T_FLOAT, proto.T_DOUBLE):
        return rng.choice([0.0, -0.0, float("nan"), float("inf"), 1e38 * 3 if t == proto.T_DOUBLE else 3.4e38,
                           rng.uniform(-1e6, 1e6), rng.random(), 0.1, 123.456789])
    if t == proto.T_BOOL:
        return rng.random() < 0.5
    if t == proto.T_STRING:
        return rng.choice(["", "Invented Ship", "é ünïcode ☃", "x" * 1500, "Bob\u2028Line"])
    if t == proto.T_BYTES:
        return rng.choice([b"", b"\x00\x01\xff", bytes(range(40))])
    lo, hi = RANGES[t]
    return rng.choice([0, 0, lo, hi, rng.randint(lo, hi), 1])


def gen(rng, lay, mname, depth=0):
    """A random message: each field set or not (a set no-presence field may hold its default)."""
    tree = {}
    if depth > 6:
        return tree
    oneofs = {}
    for f in lay.messages[mname].values():
        if rng.random() < 0.35:
            continue
        if f.oneof is not None and not f.optional:
            if f.oneof in oneofs:
                continue
            oneofs[f.oneof] = f.name
        if f.repeated:
            tree[f.name] = [_gen_value(rng, lay, f, depth) for _ in range(rng.choice([0, 1, 3]))]
        else:
            tree[f.name] = _gen_value(rng, lay, f, depth)
    return tree


def norm(x):
    if isinstance(x, float):
        return float("%.6g" % x) if math.isfinite(x) else repr(x)
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return x


class Agreement:
    """The two paths for one frame: (old decoder's build, sparse form's build)."""

    def both(self, lay, tree, seq):
        tree = dict(tree, header={"sequence": seq, "game_time_unix_ms": 1797612345678})
        data = encode(lay, lay.frame, tree)
        old = schema_of(lay).decode(lay.frame, data)
        new = lay.sparse(wire_json(printed(lay, lay.frame, tree)))
        r_old = readings_mod.Readings(schema_of(lay), lay.frame).build(old)
        r_new = readings_mod.Readings(lay, lay.frame).build(new)
        return old, new, r_old, r_new

    def check_frames(self, lay, count, seed):
        rng = random.Random(seed)
        compared = 0
        for i in range(count):
            tree = gen(rng, lay, lay.frame)
            old, new, r_old, r_new = self.both(lay, tree, 1000 + i)
            for key in ("readings", "withheld", "other", "events"):
                self.assertEqual(norm(r_new[key]), norm(r_old[key]), "frame %d, %s" % (i, key))
            self.assertEqual(norm(new), norm(old), "frame %d: the sparse form is the old tree" % i)
            compared += 1
        return compared


class Machine(Agreement, unittest.TestCase):
    """R-P2 over the invented layout: 200 varied frames, both paths."""

    def test_two_hundred_generated_frames_agree(self):
        self.assertEqual(self.check_frames(layout(), 200, seed=20261218), 200)

    def test_the_generator_covers_every_row_of_the_table(self):
        rng, lay = random.Random(20261218), layout()
        seen = set()
        for _ in range(200):
            tree = gen(rng, lay, lay.frame)
            ex = tree.get("extras", {})
            seen |= {k for k in ("oi", "os", "ca", "cb", "rf", "re", "rm", "by", "mixed") if k in ex}
            if ex.get("rf") == []:
                seen.add("empty repeated")
            if any(isinstance(v, float) and math.isnan(v) for v in ex.values()):
                seen.add("nan")
            if ex.get("mixed") == 77 or tree.get("vehicle", {}).get("state", {}).get("type") == 77:
                seen.add("unknown ordinal")
            if tree.get("vehicle", {}).get("state", {}).get("flight", {}).get("settings", {}).get("ifcs_coupled") == {}:
                seen.add("empty sub-message")
        for want in ("oi", "os", "ca", "cb", "rf", "re", "rm", "by", "mixed", "nan", "empty repeated",
                     "unknown ordinal", "empty sub-message"):
            self.assertIn(want, seen)


class Rows(Agreement, unittest.TestCase):
    """Plan 4.2's table row by row, the expected tree written by hand from its rules."""

    def setUp(self):
        self.lay = layout()

    def sp(self, obj, message=None):
        return self.lay.sparse(obj, message)

    def test_an_enum_by_its_full_name_gets_its_short_name(self):
        out = self.sp({"vehicle": {"state": {"flight": {"state": {"gear": "GEAR_STATE_DEPLOYED", "is_landed": False}}}}})
        self.assertEqual(out, {"vehicle": {"state": {"flight": {"state": {"gear": "DEPLOYED"}}}}})

    def test_a_nested_enums_prefix_is_its_simple_names(self):
        out = self.sp({"events": {"events": [{"type": "GAME_EVENT_TYPE_ACTOR_ENTER_SEAT"}, {"type": "GAME_EVENT_TYPE_UNSPECIFIED"}]}})
        self.assertEqual(out, {"events": {"events": [{"type": "ACTOR_ENTER_SEAT"}, {}]}})

    def test_an_enum_whose_values_do_not_all_carry_the_prefix_keeps_its_names(self):
        self.assertEqual(self.lay.enums[P + "Mixed"], {0: "MIXED_NONE", 1: "OTHER_ONE", -1: "MIXED_NEGATIVE"})
        self.assertEqual(self.sp({"mixed": "MIXED_NEGATIVE"}, P + "Extras"), {"mixed": "MIXED_NEGATIVE"})

    def test_a_name_without_the_prefix_or_an_unknown_ordinal_stays(self):
        self.assertEqual(self.sp({"gear": "SOMETHING_NEW"}, P + "FlightState"), {"gear": "SOMETHING_NEW"})
        self.assertEqual(self.sp({"gear": "GEAR_STATE_NEWER"}, P + "FlightState"), {"gear": "NEWER"})
        self.assertEqual(self.sp({"gear": 9}, P + "FlightState"), {"gear": 9})
        self.assertEqual(self.sp({"gear": 2}, P + "FlightState"), {"gear": "DEPLOYED"})

    def test_a_no_presence_default_is_absent(self):
        out = self.sp({"d": 0.0, "f": 0, "i64": 0, "b": False, "s": "", "by": "", "mixed": "MIXED_NONE",
                       "u32": 0, "si64": 0}, P + "Extras")
        self.assertEqual(out, {})
        self.assertEqual(self.sp({"type": "VEHICLE_TYPE_UNSPECIFIED", "name": "", "health": 0.0}, P + "VehicleState"), {})

    def test_an_optional_or_oneof_field_is_kept_at_zero(self):
        self.assertEqual(self.sp({"altitude": 0.0, "radar_altitude": 0.0}, P + "Instruments"), {"altitude": 0.0})
        self.assertEqual(self.sp({"oi": 0, "os": "", "ca": 0}, P + "Extras"), {"oi": 0, "os": "", "ca": 0})

    def test_a_float_is_rounded_to_float32_and_non_finite_words_are_none(self):
        out = self.sp({"f": 0.82, "d": 0.82, "rf": [0.1, "NaN", "-Infinity", 1e39]}, P + "Extras")
        self.assertEqual(out["f"], float("%.7g" % struct.unpack("<f", struct.pack("<f", 0.82))[0]))
        self.assertEqual(out["d"], 0.82)
        self.assertEqual(out["rf"][1:3], [None, None])
        self.assertIsNone(out["rf"][3], "an infinite float is None, as the old decoder gives")
        self.assertEqual(self.sp({"d": "Infinity"}, P + "Extras"), {"d": None})

    def test_a_string_is_cut(self):
        out = self.sp({"s": "y" * 5000, "rs": ["z" * 2000]}, P + "Extras")
        self.assertEqual((len(out["s"]), len(out["rs"][0])), (MAX_STRING, MAX_STRING))

    def test_a_present_sub_message_is_kept_also_empty(self):
        out = self.sp({"vehicle": {"state": {"flight": {"settings": {"ifcs_coupled": {"active": False, "enabled": False}}}}}})
        self.assertEqual(out, {"vehicle": {"state": {"flight": {"settings": {"ifcs_coupled": {}}}}}})
        self.assertIs(readings_mod.Readings(self.lay, self.lay.frame).build(out)["readings"]["coupled"], False)

    def test_a_repeated_field_absent_when_empty_items_kept(self):
        out = self.sp({"rf": [], "rm": [{"current": 0.0, "max": 0.0}, {"current": 2.0}], "re": ["GEAR_STATE_UNSPECIFIED"]},
                      P + "Extras")
        self.assertEqual(out, {"rm": [{}, {"current": 2.0}], "re": ["UNSPECIFIED"]})

    def test_an_unknown_key_and_a_wrong_shape_are_kept(self):
        self.assertEqual(self.sp({"novel": [1, {"a": 0}], "f": "abc", "rm": 5}, P + "Extras"),
                         {"novel": [1, {"a": 0}], "f": "abc", "rm": 5})
        self.assertEqual(self.sp([1, 2]), [1, 2])
        self.assertEqual(self.sp({"vehicle": "x"}), {"vehicle": "x"})

    def test_bytes_as_the_old_decoder_shows_them(self):
        self.assertEqual(self.sp({"by": base64.b64encode(b"\x01\x02").decode()}, P + "Extras"), {"by": "0102"})
        self.assertEqual(self.sp({"by": base64.b64encode(bytes(40)).decode()}, P + "Extras"), {"by": "<40 bytes>"})

    def test_depth_is_capped_and_nothing_raises(self):
        deep = {}
        node = deep
        for _ in range(5000):
            node["rm"] = [{}]
            node = node["rm"][0]
        self.lay.sparse({"extras": deep})
        self.lay.sparse(None)
        self.lay.sparse({"header": {"sequence": "x"}})

    def test_the_tree_handed_in_is_not_changed(self):
        tree = {"extras": {"f": 0.82, "rf": []}}
        before = copy.deepcopy(tree)
        self.lay.sparse(tree)
        self.assertEqual(tree, before)

    def test_hand_frames_agree_with_the_old_decoder(self):
        hand = [
            {"extras": {"oi": 0, "f": float("nan"), "mixed": 77, "rf": []}},
            {"vehicle": {"state": {"flight": {"instruments": {"altitude": 0.0, "speed": 212.5}}}}},
            {"vehicle": {"state": {"flight": {"settings": {"ifcs_coupled": {}}}}}},
            {"events": {"events": [{"type": 3}, {}]}, "actor": {"state": {"locomotion": 2, "uec_balance": 1250000}}},
            {"extras": {"rm": [{}, {"current": 1.5}], "re": [0, 2], "cb": {}}},
        ]
        for i, tree in enumerate(hand):
            old, new, r_old, r_new = self.both(self.lay, tree, 7 + i)
            self.assertEqual(norm(new), norm(old), i)
            for key in ("readings", "withheld", "other", "events"):
                self.assertEqual(norm(r_new[key]), norm(r_old[key]), (i, key))


class FromLine(unittest.TestCase):
    """`Layout.from_line` takes 4.2's shape and nothing else; it never raises."""

    def test_the_fixture_reads(self):
        lay = layout()
        self.assertEqual((lay.hash, lay.schema), ("0123456789abcdef", "sc.game.telemetry.v1"))
        f = lay.messages[P + "Instruments"][2]
        self.assertEqual((f.name, f.type, f.optional, f.oneof), ("altitude", proto.T_FLOAT, True, 0))
        self.assertEqual(lay.enums[P + "GearState"], {0: "UNSPECIFIED", 1: "RETRACTED", 2: "DEPLOYED"})
        missing = readings_mod.Readings(lay, lay.frame).missing
        for name in ("gear", "altitude_m", "coupled", "balance_auec", "speed_mps", "in_vehicle"):
            self.assertNotIn(name, missing)

    def bad(self, change):
        obj = layout_line()
        change(obj)
        self.assertIsNone(Layout.from_line(obj))

    def test_every_bad_shape_is_none(self):
        M = P + "Gauge"
        self.bad(lambda o: o.update(t="frame"))
        self.bad(lambda o: o.pop("hash"))
        self.bad(lambda o: o.update(frame=P + "Nope"))
        self.bad(lambda o: o.update(messages=[]))
        self.bad(lambda o: o["messages"][M][0].update(type="group"))
        self.bad(lambda o: o["messages"][M][0].update(type="complex"))
        self.bad(lambda o: o["messages"][M][0].update(number=0))
        self.bad(lambda o: o["messages"][M][0].update(number=True))
        self.bad(lambda o: o["messages"][M][0].update(repeated="no"))
        self.bad(lambda o: o["messages"][M][0].update(type_name=P + "Gauge"))     # a float with a type name
        self.bad(lambda o: o["messages"][M].append(dict(o["messages"][M][0])))    # a number twice
        self.bad(lambda o: o["messages"][P + "VehicleFrame"][0].update(type_name=P + "Missing"))
        self.bad(lambda o: o["enums"][P + "GearState"].update({"x": "GEAR_STATE_X"}))
        for bad in (None, 3, "x", [], {"t": "layout"}):
            self.assertIsNone(Layout.from_line(bad))

    def test_the_bounds(self):
        self.bad(lambda o: o["messages"].update({P + "M%d" % i: [] for i in range(600)}))
        self.bad(lambda o: o["messages"].update({P + "Big": [F("f%d" % i, i + 1, "int32") for i in range(300)]}))
        self.bad(lambda o: o["messages"][P + "Gauge"][0].update(name="n" * 70000))
        ok = layout_line()
        ok["messages"][P + "Wide"] = [F("f%d" % i, i + 1, "int32") for i in range(256)]
        self.assertIsNotNone(Layout.from_line(ok))


REPO = Path(lib.DASHBOARD).parent
BRIDGE = REPO / "scsdk" / "bin" / "scbridge.exe"


def real_layout_or_skip(case):
    if not BRIDGE.is_file():
        case.skipTest("scsdk/bin has no scbridge.exe (build it with tools/scsdk.py build)")
    try:
        r = subprocess.run([str(BRIDGE), "layout"], capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdin=subprocess.DEVNULL)
        lay = Layout.from_line(json.loads(r.stdout.split(b"\n", 1)[0].decode("utf-8")))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        lay = None
    if lay is None:
        case.skipTest("the bridge in scsdk/bin has no `layout` command yet (stage S2b)")
    return lay


class RealLayout(Agreement, unittest.TestCase):
    """R-P2 over the real layout of the pinned protos, when the bridge can print it."""

    def test_generated_frames_over_the_real_layout(self):
        lay = real_layout_or_skip(self)
        self.assertEqual(self.check_frames(lay, 60, seed=5), 60)
        self.assertEqual(lay.schema, "sc.game.telemetry.v1")


if __name__ == "__main__":
    unittest.main()
