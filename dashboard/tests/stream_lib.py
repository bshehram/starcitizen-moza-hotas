"""The stream for the tests since stage S7 (plan T1009): an invented layout with the field names and
numbers of build 4.10.201's, frames printed as CIG's bridge prints them, and a stand-in bridge a test
instance runs. Nothing here opens a connection: the tests' reader is `telemetry_sdk.SdkReader` over a
child process that prints lines, as the real one is. Every value is invented.

- `make_schema(with_shields=False)`: a `SchemaLayout` (`telemetry_layout.Layout` with `decode()`); built by
  `fdesc`, `mdesc`, `_enum`, `file_desc`, `types_proto`, `schema_from`, which a test may patch to add fields.
- `encode(schema, type, obj)`: the frame as the bridge prints it, as JSON text in bytes; `obj` a dict by field
  name with enums by their short names; an unknown name raises. `schema.decode(type, data)`: its sparse form.
- `printed`, `wire_json`: the printed form alone (proto3 JSON, prost-reflect's rules,
  `scsdk/bridge/src/wire.rs`): every field without presence, a default included; an `optional` or oneof
  field or a sub-message only when set; a repeated field always a list.
- `Bridge(folder)`: `played_bridge.py` as the program a fenced instance looks for (service.FENCED_BRIDGE),
  with the build.json its check wants, and the control file that says what it prints.
"""
import base64
import hashlib
import io
import json
import math
import os
import struct
import sys
import time
import zipfile
from pathlib import Path

import scdash_testlib as lib  # noqa: F401 - puts dashboard/ on sys.path

from scdash import telemetry_layout as T
from scdash import telemetry_sdk as sdk

PKG = "sc.game.telemetry.v1"
RESPONSE = PKG + ".TelemetryStreamResponse"
CANARY = "canary-walnut-harbor"             # an invented passphrase


class SchemaLayout(T.Layout):
    def decode(self, type_name, data):
        return self.sparse(json.loads(data), type_name)


# --------------------------------------------------------------------------- the invented layout

def fdesc(name, number, ftype, type_name="", repeated=False, optional=None):
    """A field as the layout line has it; `optional` given (any number) means proto3's `optional`."""
    return {"name": name, "number": number, "type": T.TYPE_NAMES[ftype], "type_name": type_name and PKG + "." + type_name,
            "repeated": repeated, "optional": optional is not None and ftype != T.T_MESSAGE, "oneof": None}


def mdesc(name, fields, nested=(), enums=(), oneofs=()):
    return {"name": name, "fields": list(fields), "enums": list(enums)}


def _enum(name, prefix, values):
    return (name, {str(i): prefix + v for i, v in enumerate(values)})


def file_desc(name, messages=(), enums=()):
    return {"name": name, "messages": list(messages), "enums": list(enums)}


def schema_from(files):
    """A SchemaLayout from what `file_desc` gave."""
    line = {"t": "layout", "schema": PKG, "frame": RESPONSE, "contract": PKG + ".ContractDetails",
            "messages": {}, "enums": {}}
    for f in files:
        line["enums"].update({PKG + "." + n: v for n, v in f["enums"]})
        for m in f["messages"]:
            line["messages"][PKG + "." + m["name"]] = m["fields"]
            line["enums"].update({"%s.%s.%s" % (PKG, m["name"], n): v for n, v in m["enums"]})
    line["messages"].setdefault(line["contract"], [])
    line["hash"] = hashlib.sha256(json.dumps(line, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    got = SchemaLayout.from_line(line)
    assert got is not None, "the invented layout is not a layout"
    got.line = line
    return got


def types_proto(with_shields=False):
    """A subset of build 4.10.201's types.proto, same names and numbers; `with_shields` adds
    a 5.0-style field (VehicleState 10 shields) for the "new patch" tests."""
    F = fdesc
    msgs = [
        mdesc("Availability", [F("enabled", 1, T.T_BOOL), F("active", 2, T.T_BOOL)]),
        mdesc("Gauge", [F("current", 1, T.T_FLOAT), F("max", 2, T.T_FLOAT)]),
        mdesc("VehicleFlightSettings", [
            F("ifcs_coupled", 1, T.T_MESSAGE, "Availability"),
            F("ifcs_esp", 2, T.T_MESSAGE, "Availability"),
            F("ifcs_g_safe", 4, T.T_MESSAGE, "Availability"),
            F("ifcs_speed_limiter", 7, T.T_MESSAGE, "Availability"),
            F("flight_light_amplification", 19, T.T_BOOL)]),
        mdesc("VehicleFlightState", [
            F("is_landed", 1, T.T_BOOL),
            F("gear", 2, T.T_ENUM, "VehicleComponentDeploymentState", optional=0),
            F("vtol", 3, T.T_ENUM, "VehicleComponentDeploymentState", optional=1)],
            oneofs=("_gear", "_vtol")),
        mdesc("VehicleFlight", [F("state", 1, T.T_MESSAGE, "VehicleFlightState"),
                                F("settings", 2, T.T_MESSAGE, "VehicleFlightSettings"),
                                F("instruments", 3, T.T_MESSAGE, "VehicleFlightInstruments")]),
        mdesc("VehicleFlightInstruments", [
            F("speed", 1, T.T_FLOAT), F("hydrogen_fuel", 2, T.T_FLOAT),
            F("quantum_fuel", 3, T.T_FLOAT),
            F("g_meter", 4, T.T_MESSAGE, "Gauge", optional=0),
            F("altitude", 6, T.T_FLOAT), F("heading", 10, T.T_FLOAT)], oneofs=("_g_meter",)),
        mdesc("VehiclePowerState", [F(n, i + 1, T.T_BOOL) for i, n in enumerate(
            ("powerplants", "engines", "weapons", "coolers", "life_support",
             "gravity_generators", "sensors", "shield_generators", "shield_emitters"))]),
        mdesc("VehicleAnnunciator",
              [F(n, i + 1, T.T_ENUM, "VehicleAnnunciator.AnnunciatorState") for i, n in enumerate(
                  ("pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr", "prox", "hit", "misl"))],
              enums=[_enum("AnnunciatorState", "ANNUNCIATOR_STATE_",
                           ("UNSPECIFIED", "NOMINAL", "OFF", "MINOR_FLASHING", "MINOR_ON",
                            "MAJOR_FLASHING", "MAJOR_ON"))]),
        mdesc("VehicleState", [
            F("name", 1, T.T_STRING), F("class_name", 2, T.T_STRING),
            F("manufacturer", 3, T.T_STRING), F("type", 4, T.T_ENUM, "VehicleType"),
            F("lights_enabled", 5, T.T_BOOL),
            F("annunciators", 7, T.T_MESSAGE, "VehicleAnnunciator", optional=0),
            F("flight", 8, T.T_MESSAGE, "VehicleFlight", optional=1),
            F("power", 9, T.T_MESSAGE, "VehiclePowerState", optional=2)]
            + ([F("shields", 10, T.T_MESSAGE, "VehicleShields", optional=3)] if with_shields else []),
            oneofs=("_annunciators", "_flight", "_power") + (("_shields",) if with_shields else ())),
        mdesc("VehicleFrame", [F("state", 2, T.T_MESSAGE, "VehicleState")]),
        mdesc("Countermeasures", [
            F("type", 1, T.T_ENUM, "Countermeasures.CountermeasureType"),
            F("amount", 2, T.T_UINT32)],
            enums=[_enum("CountermeasureType", "COUNTERMEASURE_TYPE_", ("UNSPECIFIED", "DECOY", "NOISE"))]),
        mdesc("WeaponsFrame", [F("preset_index", 2, T.T_UINT32), F("preset_name", 3, T.T_STRING),
                               F("countermeasures", 5, T.T_MESSAGE, "Countermeasures", repeated=True)]),
        mdesc("GameEvent", [F("type", 1, T.T_ENUM, "GameEvent.GameEventType")],
              enums=[_enum("GameEventType", "GAME_EVENT_TYPE_",
                           ("UNSPECIFIED", "ACTOR_SPAWN", "ACTOR_DEAD", "ACTOR_ENTER_SEAT",
                            "ACTOR_LEAVE_SEAT", "ACTOR_RESPAWN", "ACTOR_DOWNED"))]),
        mdesc("EventsFrame", [F("events", 1, T.T_MESSAGE, "GameEvent", repeated=True)]),
        mdesc("ActorState", [F("locomotion", 1, T.T_ENUM, "ActorLocomotionState"),
                             F("seat_name", 3, T.T_STRING), F("uec_balance", 4, T.T_INT64)]),
        mdesc("ActorVitals", [F("health", 1, T.T_MESSAGE, "Gauge"),
                              F("readings", 11, T.T_FLOAT, repeated=True)]),
        mdesc("ActorFrame", [F("vitals", 1, T.T_MESSAGE, "ActorVitals"),
                             F("state", 2, T.T_MESSAGE, "ActorState")]),
    ]
    if with_shields:
        msgs.append(mdesc("VehicleShields", [F("level", 1, T.T_FLOAT),
                                             F("faces", 2, T.T_FLOAT, repeated=True)]))
    enums = [
        _enum("VehicleComponentDeploymentState", "VEHICLE_COMPONENT_DEPLOYMENT_STATE_",
              ("UNSPECIFIED", "RETRACTED", "DEPLOYING", "DEPLOYED", "RETRACTING")),
        _enum("VehicleType", "VEHICLE_TYPE_", ("UNSPECIFIED", "SPACESHIP", "GROUND", "GRAVLEV", "BOAT")),
        _enum("ActorLocomotionState", "ACTOR_LOCOMOTION_STATE_", ("UNSPECIFIED", "ON_FOOT", "EVA", "SEATED")),
    ]
    return file_desc("sc/game/telemetry/v1/types.proto", msgs, enums)


def api_proto():
    """The response message of build 4.10.201's api.proto."""
    F = fdesc
    return file_desc("sc/game/telemetry/v1/api.proto", [mdesc("TelemetryStreamResponse", [
        F("vehicle", 3, T.T_MESSAGE, "VehicleFrame"),
        F("weapons", 4, T.T_MESSAGE, "WeaponsFrame"),
        F("events", 5, T.T_MESSAGE, "EventsFrame"),
        F("actor", 6, T.T_MESSAGE, "ActorFrame")])])


def blobs(with_shields=False):
    return [api_proto(), types_proto(with_shields)]


def make_schema(**kw):
    return schema_from(blobs(**kw))


def snapshot(schema, n=0, balance=123456, event=None, seated=True, extra_vehicle=None):
    """A synthetic snapshot like the stream's: invented values that change with `n`. The idea
    of a frame builder from CSR tests/tlm_helpers.py lines 227-234 (`actor_frame`); built here
    through the generic encoder."""
    obj = {"actor": {"state": {"locomotion": "SEATED" if seated else "ON_FOOT",
                               "uec_balance": balance},
                     "vitals": {"health": {"current": 100.0, "max": 100.0}}}}
    if seated:
        vehicle = {
            "name": "TEST_Ship_1000", "class_name": "TEST_Ship", "type": "SPACESHIP",
            "annunciators": {"pwr": "NOMINAL", "qdrv": "OFF", "prox": "MAJOR_ON"},
            "flight": {"state": {"gear": "RETRACTED", "vtol": "DEPLOYED"},
                       "settings": {"ifcs_coupled": {"enabled": True, "active": n % 2 == 0},
                                    "ifcs_g_safe": {"enabled": True}},
                       "instruments": {"speed": 100.0 + n, "hydrogen_fuel": 0.75,
                                       "g_meter": {"current": 1.5, "max": 9.0},
                                       "altitude": 3.4028234663852886e38, "heading": 90.0}},
            "power": {"powerplants": True, "engines": True, "shield_generators": True}}
        vehicle.update(extra_vehicle or {})
        obj["vehicle"] = {"state": vehicle}
        obj["weapons"] = {"preset_name": "Default",
                          "countermeasures": [{"type": "DECOY", "amount": 24},
                                              {"type": "NOISE", "amount": 6}]}
    if event:
        obj["events"] = {"events": [{"type": event}]}
    return encode(schema, RESPONSE, obj)


# --------------------------------------------------------------------------- frames as the bridge prints them

def _f32_text(v):
    """The shortest text that reads back as the same float32, as the bridge's serde prints it."""
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Infinity" if v > 0 else "-Infinity"
    x = struct.unpack("<f", struct.pack("<f", v))[0]
    for digits in range(1, 10):
        s = "%.*g" % (digits, x)
        try:
            if struct.unpack("<f", struct.pack("<f", float(s)))[0] == x:
                return float(s)
        except OverflowError:                        # the largest float32 (FLT_MAX), rounded up
            pass
    return x


def _printed_value(lay, f, v):
    if f.type == T.T_MESSAGE:
        return printed(lay, f.type_name, v)
    if f.type == T.T_ENUM:
        if isinstance(v, str) and v not in lay.full_enums[f.type_name].values():   # a short name, as the readings have it
            v = next(k for k, n in lay.enums[f.type_name].items() if n == v)
        return lay.full_enums[f.type_name].get(v, v)
    if f.type == T.T_FLOAT:
        return _f32_text(v)
    if f.type == T.T_DOUBLE:
        return "NaN" if math.isnan(v) else ("Infinity" if v == math.inf else ("-Infinity" if v == -math.inf else v))
    if f.type == T.T_BYTES:
        return base64.b64encode(v).decode("ascii")
    return v


DEFAULTS = {T.T_BOOL: False, T.T_STRING: "", T.T_BYTES: b"", T.T_FLOAT: 0.0, T.T_DOUBLE: 0.0}


def printed(lay, mname, tree):
    """`tree` as the bridge prints it (wire.rs): every no-presence field, a default included; an
    `optional` / oneof field or a sub-message only when set; a repeated field always a list."""
    out = {}
    for f in lay.messages[mname].values():
        if f.repeated:
            out[f.name] = [_printed_value(lay, f, x) for x in tree.get(f.name, [])]
        elif f.name in tree:
            out[f.name] = _printed_value(lay, f, tree[f.name])
        elif not (f.optional or f.oneof is not None or f.type == T.T_MESSAGE):
            out[f.name] = _printed_value(lay, f, DEFAULTS.get(f.type, 0))
    return out


def wire_json(obj):
    """Through JSON text and back, as the line crosses the pipe."""
    return json.loads(json.dumps(obj))


def _known(schema, type_name, obj):
    table = {f.name: f for f in schema.messages[type_name].values()}
    for name, value in obj.items():
        f = table[name]                              # a name the layout lacks is the test's mistake
        if f.type == T.T_MESSAGE:
            for v in value if f.repeated else [value]:
                _known(schema, f.type_name, v)


def encode(schema, type_name, obj):
    _known(schema, type_name, obj)
    return json.dumps(printed(schema, type_name, obj)).encode("utf-8")


# --------------------------------------------------------------------------- the stand-in bridge

class Bridge:
    """`played_bridge.py` as a program at `<folder>/<name>`, with a build.json beside it that passes
    `telemetry_sdk.check_program` (its own hash, the repo's pin), and its control file (in the folder
    `control`, or beside the program; its record of events is there too). `set(...)` says what it prints
    from now on: `layout` (the line), `frames` (a list, cycled at `rate` a second), `hold` (connected and
    silent), `open` (False: disconnected, and connected again once True)."""

    def __init__(self, folder, name, layout, rate=15.0, control=None):
        from pip._vendor.distlib.scripts import ScriptMaker
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.program = self.folder / name
        control = Path(control or self.folder)
        control.mkdir(parents=True, exist_ok=True)
        self.control = control / "played_bridge.json"
        self.record = control / "played_bridge.json.record"
        self._state = {"layout": layout, "frames": [], "rate": rate, "hold": False, "open": True}
        self.set()
        source = Path(__file__).with_name("played_bridge.py")
        if os.name == "nt":                          # pip's own launcher: an .exe that runs this Python on the script
            maker = ScriptMaker(str(source.parent), str(self.folder))
            maker.executable = sys.executable
            launcher = maker._get_launcher("t")
            zipped = _zip_main("import runpy, sys\nsys.argv[1:1] = [%r]\nrunpy.run_path(%r, run_name='__main__')\n"
                               % (str(self.control), str(source)))
            self.program.write_bytes(launcher + b'#!"' + sys.executable.encode("utf-8") + b'" -I\r\n' + zipped)
        else:
            self.program.write_text('#!/bin/sh\nexec "%s" "%s" "%s" "$@"\n' % (sys.executable, source, self.control))
            self.program.chmod(0o755)
        manifest = json.loads(Path(sdk.DEFAULT_MANIFEST).read_text(encoding="utf-8"))
        (self.folder / "build.json").write_text(json.dumps({
            "sha256": hashlib.sha256(self.program.read_bytes()).hexdigest(),
            "sdk_commit": manifest["sdk"]["commit"]}), encoding="utf-8")

    def set(self, **kw):
        self._state.update(kw)
        tmp = self.control.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._state), encoding="utf-8")
        for _ in range(200):                         # the bridge may hold the old file open for a moment
            try:
                os.replace(tmp, self.control)
                return
            except PermissionError:
                time.sleep(0.01)
        os.replace(tmp, self.control)

    def events(self, kind):
        try:
            lines = self.record.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        return [e for e in map(json.loads, lines) if e["event"] == kind]


def _zip_main(source):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("__main__.py", source)
    return out.getvalue()
