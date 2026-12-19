"""`telemetry_layout.Layout` (plan T1009 4.2, stage S3): the layout line as tables, and `sparse()`,
the bridge's printed frame in the old decoder's form.

R-P2 by machine: 200 frames generated over an invented layout (`FIXTURE`, in 4.2's shape: every type
protobuf has, `optional`, a oneof, repeated scalars, enums and messages, an enum whose values do
not all carry its prefix, NaN, unknown ordinals, empty sub-messages), printed as the bridge prints
them (`stream_lib.printed`) and put through `Layout.sparse` and `Readings.build()`. What each must
give was written down by the old decoder before stage S7 took it out (git tag `own-telemetry-reader`),
as hashes in `telemetry_sparse_golden.json`; the half of each that holds the readings was pinned again when
stage EM added readings (T1061; the file says which). The rows of 4.2's table follow one by one, their trees by
hand. Every value here is invented.
"""
import base64
import copy
import hashlib
import json
import math
import random
import struct
import subprocess
import sys
import unittest
from pathlib import Path

import scdash_testlib as lib  # noqa: F401 - puts dashboard/ on sys.path
from stream_lib import printed, wire_json

from scdash import telemetry_layout as proto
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


GOLDEN = Path(__file__).with_name("telemetry_sparse_golden.json")
PARTS = ("readings", "withheld", "other", "events")


def digest(x):
    """12 hex digits of a tree, its floats to 6 significant digits: what the golden file holds."""
    return hashlib.sha256(json.dumps(norm(x), sort_keys=True).encode()).hexdigest()[:12]


def through(lay, tree, seq):
    """(the sparse form, the readings' build) of one generated tree, as the bridge prints it."""
    tree = dict(tree, header={"sequence": seq, "game_time_unix_ms": 1797612345678})
    got = lay.sparse(wire_json(printed(lay, lay.frame, tree)))
    return got, readings_mod.Readings(lay, lay.frame).build(got)


class Machine(unittest.TestCase):
    """R-P2 over the invented layout: 200 varied frames give what the old decoder gave."""

    def test_two_hundred_generated_frames_agree(self):
        want = json.loads(GOLDEN.read_text(encoding="utf-8"))["frames"]
        rng, lay = random.Random(20261218), layout()
        self.assertEqual(len(want), 200)
        for i, line in enumerate(want):
            got, built = through(lay, gen(rng, lay, lay.frame), 1000 + i)
            self.assertEqual(digest(got), line[:12], "frame %d: the sparse form" % i)
            self.assertEqual(digest({k: built[k] for k in PARTS}), line[12:], "frame %d: the readings" % i)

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


class Rows(unittest.TestCase):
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


class RealLayout(unittest.TestCase):
    """R-P2 over the real layout of the pinned protos, when the bridge can print it."""

    def test_generated_frames_over_the_real_layout(self):
        lay = real_layout_or_skip(self)
        rng = random.Random(5)
        for i in range(60):
            got, built = through(lay, gen(rng, lay, lay.frame), 1000 + i)
            self.assertEqual(got["header"]["sequence"], 1000 + i)
            # of the header's two fields the sequence is a reading (stage EM), the time is not
            self.assertEqual(built["readings"]["frame_sequence"], 1000 + i, "frame %d built" % i)
            self.assertEqual(built["other"]["header"], {"game_time_unix_ms": 1797612345678}, "frame %d built" % i)
        self.assertEqual(lay.schema, "sc.game.telemetry.v1")


if __name__ == "__main__":
    unittest.main()
