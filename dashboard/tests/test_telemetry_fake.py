"""Test helpers for the telemetry reader: synthetic descriptors, a minimal protobuf encoder, and
a fake HTTP/2 gRPC server that plays the game's side over a real socket on 127.0.0.1.

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES): the varint encoder, the
descriptor builders, the fake server's one-plan-per-connection design, its response and trailer
blocks and `free_port` come from CSR's tests/tlm_helpers.py (commit ba6dad0). The generic
encoder `encode`, the server's failure modes and the request decoder are this project's own.

Everything here is synthetic. The message layout copies the field names and numbers that build
4.10.201's program file declares (read 2026-11-27), so the tests look like the real stream; the
values are invented. The few self-tests at the bottom check the helpers themselves.

**No test may connect to the real game's port.** The game can be running while the suite runs,
so importing this module wraps GrpcStream.connect with a check that refuses port 2942 in this
test process.
"""
import random
import socket
import struct
import threading
import time
import unittest

import scdash_testlib  # noqa: F401  (puts dashboard/ on sys.path)

from scdash import telemetry_h2 as h2
from scdash import telemetry_proto as proto

PKG = "sc.game.telemetry.v1"
GAME_PORT = 2942


def _guarded_connect(self, _real=h2.GrpcStream.connect):
    if self.port == GAME_PORT:
        raise AssertionError("a test tried to connect to the game's telemetry port")
    return _real(self)


if not getattr(h2.GrpcStream.connect, "_test_guard", False):
    _guarded_connect._test_guard = True
    h2.GrpcStream.connect = _guarded_connect

# --------------------------------------------------------------------------- protobuf encoding


# From CSR tests/tlm_helpers.py lines 16-27 (`enc_varint`), unchanged.
def vint(n):
    if n < 0:
        n += 1 << 64
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


# From CSR tests/tlm_helpers.py lines 30-37 (`enc_field`). Changed: split into key, ld and vi.
def key(no, wt):
    return vint((no << 3) | wt)


def ld(no, payload):
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    return key(no, 2) + vint(len(payload)) + payload


def vi(no, value):
    return key(no, 0) + vint(value)


# --------------------------------------------------------------------------- descriptors

T = proto


# From CSR tests/tlm_helpers.py lines 53-84 (`_field`, `_msg`, `_enum`, `_file`): descriptor
# builders. Changed: proto3 optional and oneofs, nested types, oneof declarations, dependencies,
# the syntax field, and a service builder (`sdesc`, after the service made inline in CSR's
# make_descriptor, lines 136-138).
def fdesc(name, number, ftype, type_name="", repeated=False, optional=None):
    b = ld(1, name) + vi(3, number) + vi(4, 3 if repeated else 1) + vi(5, ftype)
    if type_name:
        b += ld(6, "." + PKG + "." + type_name)
    if optional is not None:
        b += vi(9, optional) + vi(17, 1)
    return b


def mdesc(name, fields, nested=(), enums=(), oneofs=()):
    b = ld(1, name)
    for f in fields:
        b += ld(2, f)
    for n in nested:
        b += ld(3, n)
    for e in enums:
        b += ld(4, e)
    for o in oneofs:
        b += ld(8, ld(1, o))
    return b


def edesc(name, values):
    b = ld(1, name)
    for vname, num in values:
        b += ld(2, ld(1, vname) + vi(2, num))
    return b


def sdesc(name, methods):
    b = ld(1, name)
    for mname, inp, out, server_streaming in methods:
        m = ld(1, mname) + ld(2, "." + PKG + "." + inp) + ld(3, "." + PKG + "." + out)
        if server_streaming:
            m += vi(6, 1)
        b += ld(2, m)
    return b


def file_desc(name, messages=(), enums=(), services=(), deps=()):
    b = ld(1, name) + ld(2, PKG)
    for d in deps:
        b += ld(3, d)
    for m in messages:
        b += ld(4, m)
    for e in enums:
        b += ld(5, e)
    for s in services:
        b += ld(6, s)
    return b + ld(12, "proto3")


def _enum(name, prefix, values):
    return edesc(name, [(prefix + v, i) for i, v in enumerate(values)])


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


def api_proto(other_methods=False, streaming=True):
    """api.proto. `other_methods` adds the two action methods CSR's notes give for a 5.0 test
    build (TriggerGameAction, ListTriggerableActions), as "a server that offers other methods"."""
    F = fdesc
    msgs = [mdesc("TelemetryStreamRequest", []),
            mdesc("TelemetryStreamResponse", [
                F("vehicle", 3, T.T_MESSAGE, "VehicleFrame"),
                F("weapons", 4, T.T_MESSAGE, "WeaponsFrame"),
                F("events", 5, T.T_MESSAGE, "EventsFrame"),
                F("actor", 6, T.T_MESSAGE, "ActorFrame")])]
    methods = [("TelemetryStream", "TelemetryStreamRequest", "TelemetryStreamResponse", streaming)]
    if other_methods:
        msgs += [mdesc("TriggerGameActionRequest", [F("action_name", 1, T.T_STRING)]),
                 mdesc("TriggerGameActionResponse", [F("message", 2, T.T_STRING)])]
        methods += [("TriggerGameAction", "TriggerGameActionRequest", "TriggerGameActionResponse", False),
                    ("ListTriggerableActions", "TelemetryStreamRequest", "TriggerGameActionResponse", False)]
    return file_desc("sc/game/telemetry/v1/api.proto", msgs,
                     services=[sdesc("GameTelemetryService", methods)],
                     deps=["sc/game/telemetry/v1/types.proto"])


def blobs(with_shields=False, other_methods=False, streaming=True):
    return [("sc/game/telemetry/v1/api.proto", api_proto(other_methods, streaming)),
            ("sc/game/telemetry/v1/types.proto", types_proto(with_shields))]


def make_schema(**kw):
    return proto.Schema.from_blobs(blobs(**kw))


RESPONSE = PKG + ".TelemetryStreamResponse"


def encode(schema, type_name, obj):
    """The protobuf bytes of `obj` (a dict by field name) as message `type_name`."""
    table = {f.name: f for f in schema.messages[type_name].values()}
    out = bytearray()
    for name, value in obj.items():
        f = table[name]
        values = value if f.repeated else [value]
        if f.repeated and f.type not in proto.LEN_TYPES:
            packed = b"".join(_scalar(schema, f, v) for v in values)
            out += key(f.number, 2) + vint(len(packed)) + packed
            continue
        for v in values:
            if f.type == proto.T_MESSAGE:
                out += ld(f.number, encode(schema, f.type_name, v))
            elif f.type in (proto.T_STRING, proto.T_BYTES):
                out += ld(f.number, v)
            elif f.type in proto.FIXED32_TYPES:
                out += key(f.number, 5) + _scalar(schema, f, v)
            elif f.type in proto.FIXED64_TYPES:
                out += key(f.number, 1) + _scalar(schema, f, v)
            else:
                out += key(f.number, 0) + _scalar(schema, f, v)
    return bytes(out)


def _scalar(schema, f, v):
    if f.type == proto.T_FLOAT:
        return struct.pack("<f", v)
    if f.type == proto.T_DOUBLE:
        return struct.pack("<d", v)
    if f.type == proto.T_ENUM and isinstance(v, str):
        v = next(k for k, n in schema.enums[f.type_name].items() if n == v)
    if f.type == proto.T_BOOL:
        v = int(bool(v))
    return vint(v)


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


# --------------------------------------------------------------------------- the fake server

# A few HPACK static-table entries [RFC 7541 Appendix A], enough to read the client's request.
STATIC = {1: (":authority", ""), 2: (":method", "GET"), 3: (":method", "POST"), 4: (":path", "/"),
          5: (":path", "/index.html"), 6: (":scheme", "http"), 7: (":scheme", "https"),
          8: (":status", "200"), 23: ("authorization", ""), 31: ("content-type", ""),
          58: ("user-agent", "")}
PATHS_SEEN = []          # every :path any fake server was ever asked for, across all tests


def hpack_decode(block):
    """[(name, value)] of a header block that uses no Huffman coding and no dynamic table."""
    out, i = [], 0

    def integer(prefix):
        nonlocal i
        cap = (1 << prefix) - 1
        v = block[i] & cap
        i += 1
        if v < cap:
            return v
        m = 0
        while True:
            b = block[i]
            i += 1
            v += (b & 0x7F) << m
            m += 7
            if b < 0x80:
                return v

    def string():
        nonlocal i
        huff = block[i] & 0x80
        ln = integer(7)
        s = block[i:i + ln]
        i += ln
        return "<huffman>" if huff else s.decode("ascii", "replace")

    while i < len(block):
        b = block[i]
        if b & 0x80:
            out.append(STATIC.get(integer(7), ("<dynamic>", "")))
            continue
        prefix = 6 if b & 0x40 else 4
        idx = integer(prefix)
        name = STATIC.get(idx, ("<dynamic>", ""))[0] if idx else string()
        out.append((name, string()))
    return out


# From CSR sc_telemetry.py lines 330-331 (`_frame`), unchanged, without the length check that
# telemetry_h2.frame has (the fake must be able to send oversized frames).
def frame(ftype, flags, sid, payload=b""):
    return struct.pack(">I", len(payload))[1:] + bytes([ftype, flags]) + struct.pack(">I", sid) + payload


# From CSR tests/tlm_helpers.py lines 214 and 298: a gRPC message's 5-byte prefix.
def grpc_message(msg):
    return b"\x00" + struct.pack(">I", len(msg)) + msg


def data_frames(msg):
    """One gRPC message as DATA frames of at most 16 KB, as an HTTP/2 server must send it."""
    g = grpc_message(msg)
    return b"".join(frame(h2.DATA, 0, 1, g[i:i + h2.MAX_FRAME]) for i in range(0, len(g), h2.MAX_FRAME))


# From CSR tests/tlm_helpers.py line 212: the response headers start with b"\x88" (:status 200).
# Changed: content-type added.
RESPONSE_HEADERS = b"\x88" + b"\x0f\x10" + bytes([16]) + b"application/grpc"
# From CSR tests/tlm_helpers.py lines 218-219: a trailer block with a plain grpc-status.
# Changed: status 12 (unimplemented), and a grpc-message of text the client must not keep.
TRAILERS = (b"\x00" + bytes([11]) + b"grpc-status" + bytes([2]) + b"12"
            + b"\x00" + bytes([12]) + b"grpc-message" + bytes([40]) + b"EVIL TEXT FROM THE SERVER " + b"x" * 14)

# The 5.0 server's own words for a refused passphrase [PTU build 13461600, provisional: read from
# the program file's strings by T979]. Which grpc-status goes with each is not in the strings.
WRONG_PASSPHRASE = "Missing or wrong telemetry passphrase. Send 'authorization: Bearer <passphrase>'."
TOO_MANY_WRONG = "Too many wrong telemetry passphrases. Retry after one second."
NO_PASSPHRASE_YET = "Game telemetry has no passphrase yet. Retry later."


def trailers(status=None, message="", only=True):
    """A trailer block in the form a gRPC C++ server writes it [seen 2026-12-18 from grpcio
    1.86.1 in stage A2's evidence run, plan T981]: a trailers-only answer (`only`) starts with
    :status 200 (indexed) and the content type (a literal with incremental indexing, new name);
    then grpc-status (left out when None) and grpc-message, each a literal without indexing,
    new name, no Huffman, the message's spaces kept. Plain trailers, after the response
    headers, carry only the last two."""
    m = message.encode("ascii") if isinstance(message, str) else bytes(message)
    out = b"\x88\x40\x0ccontent-type\x10application/grpc" if only else b""
    if status is not None:
        s = str(status).encode("ascii")
        out += b"\x00\x0bgrpc-status" + h2.hpack_int(len(s), 7, 0) + s
    return out + b"\x00\x0cgrpc-message" + h2.hpack_int(len(m), 7, 0) + m


class FakeServer:
    """The game's side of the stream on 127.0.0.1:<free port>. Each accepted connection plays
    the next mode in `modes` (the last one repeats). From CSR tests/tlm_helpers.py lines 245-311
    (`StreamServer`): one plan per connection with the last repeating, the accept loop with a
    0.2 s timeout and a thread per connection. Changed: the modes below, the request read and
    recorded, the client's frames drained and recorded, shutdown in order. This project's own
    (stage 6b-B, for a stream a test plays to a service): `port` (bind that port, to come back on
    the same one after `close()`), `play()` and `hold()`.

    blast    headers, then `messages` (cycled) back to back, as fast as the socket takes them

    normal   headers, then `messages` (cycled) at `rate` a second until closed; `play()` swaps
             the list while it runs, and with an empty list, or while `hold(True)`, the
             connection stays open and nothing is sent until there is something to send
    cut      headers, one message, half of the next, then the socket is closed
    garbage  random bytes after the request
    oversized  a gRPC message whose length is one over the client's cap
    silent   headers, then nothing (the socket stays open)
    drip     headers, then a message one byte at a time, too slowly ever to finish
    trickle  headers, then a large message one byte per send, as fast as it goes
    trailers a trailers-only answer (grpc-status 12, unimplemented)
    pingflood  a burst of pings
    goaway   a GOAWAY frame
    bigframe a frame longer than 16 KB
    push     a PUSH_PROMISE frame
    nodheaders  DATA before any HEADERS
    compressed  a gRPC message flagged as compressed
    refuse   the connection is closed at once

    The passphrase (5.0 builds, plan T981 stage A2): with `passphrase` set, a request whose
    header block lacks exactly one field `authorization: Bearer <passphrase>` gets a
    trailers-only answer with `refuse_status` (None leaves the number out) and `refuse_message`,
    whatever its mode, and the connection is closed. `set_passphrase()` changes it mid-run and
    `drop()` ends the open streams (both: the game's Regenerate). Per request the server records
    `auth_fields` (how many authorization fields), `bearers` (the text after "Bearer " of the one
    field, else None) and `header_blocks` (the raw HEADERS payload); `refused` counts refusals.
    The texts tests give it are invented. `window_updates` records each WINDOW_UPDATE the client
    sent, as (connection index, stream id, increment) (review T992 finding 3).
    """

    def __init__(self, messages=(), rate=18.0, modes=("normal",), max_message=h2.MAX_MESSAGE,
                 record_global=True, port=0, passphrase=None, refuse_status=16,
                 refuse_message=WRONG_PASSPHRASE):
        self.passphrase = passphrase
        self.refuse_status = refuse_status
        self.refuse_message = refuse_message
        self.auth_fields = []
        self.bearers = []
        self.header_blocks = []
        self.refused = 0
        self._drop_gen = 0
        self._drop_end = None
        self.record_global = record_global
        self.messages = list(messages)   # replaced whole by play(), never changed in place
        self.held = False                # hold(True): every connection open and silent
        self.rate = rate
        self.modes = list(modes)
        self.max_message = max_message
        self.paths = []
        self.client_frames = []          # (connection index, frame type, flags, stream id)
        self.window_updates = []         # (connection index, stream id, increment) per WINDOW_UPDATE
        self.connections = 0
        self.sent = 0
        self._stop = threading.Event()
        self._threads = []
        self._conns = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.sock.bind(("127.0.0.1", port))
        except OSError:
            self.sock.close()
            raise
        self.sock.listen(8)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._accept = threading.Thread(target=self._accept_loop, daemon=True)
        self._accept.start()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def play(self, messages):
        """From now on the normal mode cycles `messages` (on every open connection too). Safe while
        it runs: the list is replaced whole, and each send reads it once. An empty list sends
        nothing and keeps the connection open."""
        self.messages = list(messages)

    def hold(self, on=True):
        """True: every connection stays open and nothing more is sent, until hold(False)."""
        self.held = bool(on)

    def set_passphrase(self, text):
        """From the next request on, the server wants `text` (None: no passphrase at all). Open
        streams go on until drop()."""
        self.passphrase = text

    def drop(self, status=None, message=""):
        """End the open streams. With `status` None every open connection is closed at once;
        with a number, each stream in the normal mode ends with plain trailers carrying it and
        `message` (within one send interval), then its connection is closed, and connections in
        other modes are not touched."""
        self._drop_end = None if status is None else (status, message)
        self._drop_gen += 1
        if status is None:
            for c in list(self._conns):
                try:
                    c.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def _authorized(self, auth):
        want = self.passphrase
        return want is None or auth == ["Bearer " + want]

    def close(self):
        self._stop.set()
        try:
            self.sock.close()            # no new connections first, then end the open ones
        except OSError:
            pass
        self._accept.join(2)
        for c in list(self._conns):
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass
        for t in self._threads:
            t.join(2)

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            idx = self.connections
            self.connections += 1
            mode = self.modes[min(idx, len(self.modes) - 1)]
            self._conns.append(conn)
            t = threading.Thread(target=self._serve, args=(conn, idx, mode), daemon=True)
            self._threads.append(t)
            t.start()

    def _recv_exact(self, conn, n):
        buf = b""
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("client closed")
            buf += chunk
        return buf

    def _read_frame(self, conn, idx):
        hdr = self._recv_exact(conn, 9)
        ln = int.from_bytes(hdr[:3], "big")
        payload = self._recv_exact(conn, ln) if ln else b""
        sid = int.from_bytes(hdr[5:9], "big") & 0x7FFFFFFF
        self.client_frames.append((idx, hdr[3], hdr[4], sid))
        if hdr[3] == h2.WINDOW_UPDATE and ln == 4:
            self.window_updates.append((idx, sid, int.from_bytes(payload, "big")))
        return hdr[3], hdr[4], sid, payload

    def _drain(self, conn, idx):
        try:
            while not self._stop.is_set():
                self._read_frame(conn, idx)
        except (OSError, ConnectionError):
            pass

    def _serve(self, conn, idx, mode):
        try:
            conn.settimeout(5)
            if mode == "refuse":
                conn.close()
                return
            if self._recv_exact(conn, 24) != h2.PREFACE:
                conn.close()
                return
            done = False
            auth = []
            while not done:
                ftype, flags, sid, payload = self._read_frame(conn, idx)
                if ftype == h2.HEADERS:
                    self.header_blocks.append(payload)
                    for name, value in hpack_decode(payload):
                        if name == ":path":
                            self.paths.append(value)
                            if self.record_global:
                                PATHS_SEEN.append(value)
                        elif name == "authorization":
                            auth.append(value)
                    self.auth_fields.append(len(auth))
                    self.bearers.append(auth[0][7:] if len(auth) == 1 and auth[0].startswith("Bearer ")
                                        else None)
                if ftype == h2.DATA and flags & h2.F_END_STREAM:
                    done = True
            conn.settimeout(None)
            threading.Thread(target=self._drain, args=(conn, idx), daemon=True).start()
            conn.sendall(frame(h2.SETTINGS, 0, 0) + frame(h2.SETTINGS, h2.F_ACK, 0))
            if not self._authorized(auth):
                self.refused += 1
                conn.sendall(frame(h2.HEADERS, h2.F_END_HEADERS | h2.F_END_STREAM, 1,
                                   trailers(self.refuse_status, self.refuse_message)))
                time.sleep(0.3)
                return
            getattr(self, "_mode_" + mode)(conn)
        except (OSError, ConnectionError):
            pass
        finally:
            if mode not in ("silent",):
                try:
                    conn.close()
                except OSError:
                    pass

    def _headers(self, conn):
        conn.sendall(frame(h2.HEADERS, h2.F_END_HEADERS, 1, RESPONSE_HEADERS))

    def _mode_normal(self, conn):
        self._headers(conn)
        gen = self._drop_gen
        gap = 1.0 / self.rate
        nxt = time.monotonic()
        k = 0
        while not self._stop.is_set():
            if self._drop_gen != gen:                # drop(): end this stream
                end = self._drop_end
                if end is not None:
                    conn.sendall(frame(h2.HEADERS, h2.F_END_HEADERS | h2.F_END_STREAM, 1,
                                       trailers(end[0], end[1], only=False)))
                    self._stop.wait(0.3)
                return
            msgs = self.messages                     # read once: play() may replace it meanwhile
            if msgs and not self.held:
                conn.sendall(data_frames(msgs[k % len(msgs)]))
                self.sent += 1
                k += 1
            nxt += gap
            delay = nxt - time.monotonic()
            if delay > 0:
                self._stop.wait(delay)

    def _mode_cut(self, conn):
        self._headers(conn)
        conn.sendall(frame(h2.DATA, 0, 1, grpc_message(self.messages[0])))
        self.sent += 1
        whole = grpc_message(self.messages[0])
        conn.sendall(frame(h2.DATA, 0, 1, whole[:len(whole) // 2]))
        time.sleep(0.1)
        conn.shutdown(socket.SHUT_RDWR)

    def _mode_garbage(self, conn):
        rnd = random.Random(7)
        conn.sendall(bytes(rnd.getrandbits(8) for _ in range(4096)))
        time.sleep(0.3)

    def _mode_oversized(self, conn):
        self._headers(conn)
        conn.sendall(frame(h2.DATA, 0, 1, b"\x00" + struct.pack(">I", self.max_message + 1) + b"x" * 100))
        time.sleep(0.5)

    def _mode_silent(self, conn):
        self._headers(conn)
        self._stop.wait(30)

    def _mode_drip(self, conn):
        self._headers(conn)
        data = frame(h2.DATA, 0, 1, grpc_message(self.messages[0]))
        for b in data[:-1]:
            if self._stop.is_set():
                return
            conn.sendall(bytes([b]))
            self._stop.wait(0.15)

    def _mode_trickle(self, conn):
        # Valid 16 KB DATA frames of one endless gRPC message, sent a byte at a time.
        self._headers(conn)
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        data = frame(h2.DATA, 0, 1, bytes(1) + struct.pack(">I", 200_000) + bytes(15_995))
        more = frame(h2.DATA, 0, 1, bytes(16_000))
        k = 0
        while not self._stop.is_set():
            conn.sendall(data[k:k + 1])
            k += 1
            if k == len(data):
                data, k = more, 0

    def _mode_trailers(self, conn):
        conn.sendall(frame(h2.HEADERS, h2.F_END_HEADERS | h2.F_END_STREAM, 1, TRAILERS))
        time.sleep(0.3)

    def _mode_blast(self, conn):
        self._headers(conn)
        data = b"".join(data_frames(m) for m in self.messages)
        while not self._stop.is_set():
            conn.sendall(data)
            self.sent += len(self.messages)

    def _mode_pingflood(self, conn):
        conn.sendall(b"".join(frame(h2.PING, 0, 0, struct.pack(">Q", i)) for i in range(200)))
        time.sleep(0.5)

    def _mode_goaway(self, conn):
        self._headers(conn)
        conn.sendall(frame(h2.GOAWAY, 0, 0, struct.pack(">II", 1, 0)))
        time.sleep(0.3)

    def _mode_bigframe(self, conn):
        self._headers(conn)
        conn.sendall(struct.pack(">I", 20000)[1:] + bytes([h2.DATA, 0]) + struct.pack(">I", 1) + b"\0" * 20000)
        time.sleep(0.3)

    def _mode_push(self, conn):
        self._headers(conn)
        conn.sendall(frame(h2.PUSH_PROMISE, h2.F_END_HEADERS, 1, struct.pack(">I", 2) + b"\x88"))
        time.sleep(0.3)

    def _mode_nodheaders(self, conn):
        conn.sendall(frame(h2.DATA, 0, 1, grpc_message(self.messages[0])))
        time.sleep(0.3)

    def _mode_compressed(self, conn):
        self._headers(conn)
        m = self.messages[0]
        conn.sendall(frame(h2.DATA, 0, 1, b"\x01" + struct.pack(">I", len(m)) + m))
        time.sleep(0.3)


# From CSR tests/tlm_helpers.py lines 237-242 (`free_port`). Changed: a docstring.
def free_port():
    """A port with nothing listening on it (bound, then closed)."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Bearer:
    """A stand-in for stage A1's Secret: the one method GrpcStream uses. Tests give it invented
    texts only."""

    def __init__(self, text):
        self._text = text

    def reveal(self):
        return self._text

    def __repr__(self):
        return "Bearer(...)"


CANARY = "canary-walnut-harbor"             # an invented passphrase
INVENTED = "walnut harbor says no"         # invented server text


def end_of(port, bearer=None, polls=40):
    """(messages, the StreamClosed the stream ended with, or None) for one stream to the fake."""
    s = h2.GrpcStream(port, read_timeout=0.1, bearer=bearer)
    got = []
    try:
        for _ in range(polls):
            got += s.poll()
            if len(got) >= 2:
                break
    except h2.StreamClosed as e:
        return got, e
    finally:
        s.close()
    return got, None


def anywhere(e):
    """Everything an exception carries, as text."""
    return repr((str(e), repr(e), e.args, sorted((k, repr(v)) for k, v in vars(e).items())))


def assert_text_nowhere(test, e, message):
    """`message`, its first and its last 12 characters are in nothing `e` carries."""
    text = anywhere(e)
    for part in (message, message[:12], message[-12:]):
        test.assertNotIn(part, text)


# --------------------------------------------------------------------------- self-tests

class HelperTest(unittest.TestCase):
    def test_encoder_round_trips_through_the_decoder(self):
        schema = make_schema()
        msg = snapshot(schema, n=4, event="ACTOR_ENTER_SEAT")
        d = schema.decode(RESPONSE, msg)
        self.assertEqual(d["vehicle"]["state"]["class_name"], "TEST_Ship")
        self.assertEqual(d["events"]["events"], [{"type": "ACTOR_ENTER_SEAT"}])
        self.assertEqual(d["actor"]["state"]["uec_balance"], 123456)

    def test_hpack_decoder_reads_the_clients_request(self):
        names = dict(hpack_decode(h2.request_headers(2942)))
        self.assertEqual(names[":path"], h2.STREAM_PATH)
        self.assertEqual(names[":method"], "POST")
        self.assertEqual(names[":authority"], "127.0.0.1:2942")

    def test_trailers_are_in_grpcios_form(self):
        # The bytes grpcio 1.86.1 sent for an abort with UNAUTHENTICATED and this message (stage
        # A2's evidence run, 2026-12-18).
        seen = bytes.fromhex(
            "88 40 0c 63 6f 6e 74 65 6e 74 2d 74 79 70 65 10 61 70 70 6c 69 63 61 74 69 6f 6e 2f"
            " 67 72 70 63 00 0b 67 72 70 63 2d 73 74 61 74 75 73 02 31 36 00 0c 67 72 70 63 2d 6d"
            " 65 73 73 61 67 65 26 4d 69 73 73 69 6e 67 20 6f 72 20 77 72 6f 6e 67 20 74 65 6c 65"
            " 6d 65 74 72 79 20 70 61 73 73 70 68 72 61 73 65 2e")
        self.assertEqual(trailers(16, "Missing or wrong telemetry passphrase."), seen)
        self.assertEqual(dict(hpack_decode(trailers(8, TOO_MANY_WRONG, only=False))),
                         {"grpc-status": "8", "grpc-message": TOO_MANY_WRONG})


class EndClassTest(unittest.TestCase):
    """Plan T981 section 5.3: an end that comes as trailers is classified by fixed phrases
    first, then the number; only our word and the number leave telemetry_h2."""

    ROWS = (                                         # (grpc-status or None, message, klass)
        (8, TOO_MANY_WRONG, "slow down"),
        (3, TOO_MANY_WRONG, "slow down"),            # a phrase with a number outside the table
        (16, TOO_MANY_WRONG, "slow down"),           # the phrase wins over the number
        (14, NO_PASSPHRASE_YET, "not ready"),
        (2, NO_PASSPHRASE_YET, "not ready"),
        (None, NO_PASSPHRASE_YET, "not ready"),      # no readable number at all
        (16, WRONG_PASSPHRASE, "passphrase"),
        (7, WRONG_PASSPHRASE, "passphrase"),
        (8, WRONG_PASSPHRASE, "passphrase"),         # the phrase wins over 8
        (99, WRONG_PASSPHRASE, "passphrase"),
        (8, INVENTED, "slow down"),                  # numbers with invented text
        (16, INVENTED, "passphrase"),
        (7, INVENTED, "passphrase"),
        (12, INVENTED, "not served"),
        (14, INVENTED, "not ready"),
        (2, INVENTED, None),
        (0, INVENTED, None),
        (None, INVENTED, None),
    )

    def test_each_row_of_the_table(self):
        for status, message, klass in self.ROWS:
            with self.subTest(status=status, message=message[:16]):
                s = h2.GrpcStream(free_port(), connect=False)
                try:
                    s._frame_in(h2.HEADERS, h2.F_END_HEADERS | h2.F_END_STREAM, 1,
                                trailers(status, message), [])
                    with self.assertRaises(h2.StreamClosed) as cm:
                        s.poll()
                finally:
                    s.close()
                e = cm.exception
                self.assertIs(type(e), h2.StreamClosed)
                self.assertEqual((e.status, e.klass), (status, klass))
                self.assertEqual(e.reason, "ended by the game (no readable grpc-status)" if status is None
                                 else "ended by the game (grpc-status %d)" % status)
                self.assertIn(e.klass, h2.END_CLASSES + (None,))
                assert_text_nowhere(self, e, message)

    def test_plain_trailers_after_messages(self):
        # A stream that ran and then ended with trailers: the messages first, then the end.
        s = h2.GrpcStream(free_port(), connect=False)
        try:
            msgs = []
            s._frame_in(h2.HEADERS, h2.F_END_HEADERS, 1, RESPONSE_HEADERS, msgs)
            s._frame_in(h2.DATA, 0, 1, grpc_message(b"one"), msgs)
            s._frame_in(h2.HEADERS, h2.F_END_HEADERS | h2.F_END_STREAM, 1,
                        trailers(12, INVENTED, only=False), msgs)
            self.assertEqual(msgs, [b"one"])
            with self.assertRaises(h2.StreamClosed) as cm:
                s.poll()
        finally:
            s.close()
        self.assertEqual((cm.exception.status, cm.exception.klass), (12, "not served"))
        assert_text_nowhere(self, cm.exception, INVENTED)

    def test_other_ends_carry_no_status_or_class(self):
        for ftype, payload in ((h2.GOAWAY, struct.pack(">II", 1, 16)), (h2.RST_STREAM, struct.pack(">I", 8))):
            s = h2.GrpcStream(free_port(), connect=False)
            try:
                s._frame_in(ftype, 0, 1 if ftype == h2.RST_STREAM else 0, payload, [])
                with self.assertRaises(h2.StreamClosed) as cm:
                    s.poll()
            finally:
                s.close()
            self.assertEqual((cm.exception.status, cm.exception.klass), (None, None))
        for cls in (h2.StreamClosed, h2.ProtocolError, h2.SendRefused):
            e = cls("x")
            self.assertEqual((e.reason, e.status, e.klass, e.args), ("x", None, None, ("x",)))


class PassphraseFakeTest(unittest.TestCase):
    """The fake game side wants a passphrase, refuses, changes it and drops streams."""

    def test_the_fake_wants_the_exact_field(self):
        with FakeServer([b"hello"], passphrase=CANARY, refuse_status=16, record_global=False) as srv:
            got, e = end_of(srv.port)
            self.assertEqual((got, e.status, e.klass), ([], 16, "passphrase"))
            got, e = end_of(srv.port, Bearer("canary-walnut-harbour"))
            self.assertEqual((got, e.status, e.klass), ([], 16, "passphrase"))
            assert_text_nowhere(self, e, WRONG_PASSPHRASE)
            got, e = end_of(srv.port, Bearer(CANARY))
            self.assertEqual(got[:2], [b"hello", b"hello"])
        self.assertEqual(srv.refused, 2)
        self.assertEqual(srv.auth_fields, [0, 1, 1])
        self.assertEqual(srv.bearers, [None, "canary-walnut-harbour", CANARY])
        self.assertEqual(srv.paths, [h2.STREAM_PATH] * 3)

    def test_the_status_and_message_are_the_tests_choice(self):
        with FakeServer([b"hello"], passphrase=CANARY, refuse_status=None,
                        refuse_message=NO_PASSPHRASE_YET, record_global=False) as srv:
            got, e = end_of(srv.port, Bearer("canary-other"))
        self.assertEqual((got, e.status, e.klass), ([], None, "not ready"))

    def test_a_new_passphrase_and_a_dropped_stream(self):
        new = "canary-walnut-harbor-two"
        with FakeServer([b"hello"], passphrase=CANARY, record_global=False) as srv:
            s = h2.GrpcStream(srv.port, read_timeout=0.1, bearer=Bearer(CANARY))
            try:
                got = []
                for _ in range(40):
                    got += s.poll()
                    if got:
                        break
                self.assertTrue(got)
                srv.set_passphrase(new)
                srv.drop()
                with self.assertRaises(h2.StreamClosed) as cm:
                    for _ in range(100):
                        s.poll()
                self.assertEqual((cm.exception.status, cm.exception.klass), (None, None))
            finally:
                s.close()
            got, e = end_of(srv.port, Bearer(CANARY))
            self.assertEqual((got, e.klass), ([], "passphrase"))
            got, e = end_of(srv.port, Bearer(new))
            self.assertTrue(got)
            # A drop that ends the stream with trailers the test chooses.
            s = h2.GrpcStream(srv.port, read_timeout=0.1, bearer=Bearer(new))
            try:
                got = []
                for _ in range(40):
                    got += s.poll()
                    if got:
                        break
                srv.drop(16, WRONG_PASSPHRASE)
                with self.assertRaises(h2.StreamClosed) as cm:
                    for _ in range(100):
                        s.poll()
            finally:
                s.close()
        self.assertEqual((cm.exception.status, cm.exception.klass), (16, "passphrase"))
        self.assertEqual(srv.bearers, [CANARY, CANARY, new, new])
        self.assertEqual(srv.refused, 1)


class OutgoingCheckTest(unittest.TestCase):
    """Review T992 findings 2 and 3, on the one way out (`GrpcStream._check_outgoing`): the
    bearer is checked again as the request is sent, and a WINDOW_UPDATE carries exactly the
    window the reader owes the game, so neither can carry a passphrase's bytes. Most of these
    call the check itself on a stream that never connects; two use the fake."""

    START = (h2.PREFACE + h2.frame(h2.SETTINGS, 0, 0, h2._SETTINGS)
             + h2.frame(h2.WINDOW_UPDATE, 0, 0, struct.pack(">I", h2.WINDOW - 65535)))

    @staticmethod
    def wu(sid, increment):
        """A WINDOW_UPDATE on `sid` with `increment`, 4 given bytes or a number."""
        if not isinstance(increment, bytes):
            increment = struct.pack(">I", increment)
        return h2.frame(h2.WINDOW_UPDATE, 0, sid, increment)

    def sent(self, bearer=None):
        """A stream whose check has passed the start as connect() writes it, with no socket
        connected: nothing is owed on either stream id."""
        s = h2.GrpcStream(free_port(), connect=False, bearer=bearer)
        self.addCleanup(s.close)
        field = b"" if bearer is None else h2._bearer_field(bearer.reveal())
        s._check_outgoing(self.START
                          + h2.frame(h2.HEADERS, h2.F_END_HEADERS, 1, h2.request_headers(s.port) + field)
                          + h2.frame(h2.DATA, h2.F_END_STREAM, 1, h2._EMPTY_REQUEST))
        return s

    def test_a_bearer_spoiled_after_construction_is_refused_at_connect(self):
        # Finding 2: the check's own test of the stored text, not the constructor's. A valid
        # bearer passes construction, the stored text is then replaced, and connect() is refused
        # with nothing sent; the exception carries none of the text.
        spoiled = ("bad\n" + CANARY, " " + CANARY, CANARY + " ", "", "w" * 129, CANARY + "\x7f",
                   CANARY + "\r\nx-other: 1")
        with FakeServer([b"hello"], passphrase=CANARY, record_global=False) as srv:
            for text in spoiled:
                with self.subTest(text=repr(text[:5])):
                    s = h2.GrpcStream(srv.port, read_timeout=0.1, connect=False, bearer=Bearer(CANARY))
                    s._GrpcStream__bearer = text
                    try:
                        with self.assertRaises(h2.SendRefused) as cm:
                            s.connect()
                    finally:
                        s.close()
                    e = cm.exception
                    self.assertEqual((type(e), e.reason, e.args),
                                     (h2.SendRefused, "bad passphrase", ("bad passphrase",)))
                    self.assertIsNone(e.__context__)
                    for part in (CANARY, "walnut", "w" * 20, "x-other"):
                        self.assertNotIn(part, anywhere(e))
            time.sleep(0.2)
        self.assertEqual((srv.header_blocks, srv.auth_fields, srv.bearers, srv.paths), ([], [], [], []))
        self.assertEqual(srv.client_frames, [])

    def test_an_update_built_from_the_passphrase_is_refused(self):
        # Finding 3: a bound alone (up to WINDOW) let two characters through. Nothing is owed
        # right after the request, so every update is refused, whatever its bytes.
        pp = CANARY.encode("ascii")
        s = self.sent(Bearer(CANARY))
        for sid in (0, 1):
            for inc in (pp[:4], b"\0" + pp[:3], b"\0\0" + pp[:2], b"\0\0\0" + pp[:1], 1):
                with self.subTest(sid=sid, inc=inc):
                    with self.assertRaises(h2.SendRefused) as cm:
                        s._check_outgoing(self.wu(sid, inc))
                    self.assertEqual(cm.exception.reason, "a bad window update")
        # The game's DATA (here on stream 3, which the reader counts and otherwise ignores) runs
        # up 40,000 bytes owed: more than two of the passphrase's characters read as a number,
        # less than the reader's top-up point. "At most what is owed" would let those through;
        # only the exact count passes.
        owed = 40000
        s._data(0, 3, b"\0" * owed, [])
        for chars in (pp[:2], pp[1:3], pp[-2:]):
            self.assertLess(int.from_bytes(chars, "big"), owed)
        for sid in (0, 1):
            for inc in (b"\0\0" + pp[:2], b"\0\0" + pp[1:3], b"\0\0" + pp[-2:], owed - 1, owed + 1, 0):
                with self.subTest(sid=sid, inc=inc, owed=owed):
                    with self.assertRaises(h2.SendRefused):
                        s._check_outgoing(self.wu(sid, inc))
            # The right number in the wrong frame: a flag, 3 or 5 bytes that still read as the
            # owed count, 5 that do not, the reserved bit set on the stream id.
            for bad in (h2.frame(h2.WINDOW_UPDATE, 1, sid, struct.pack(">I", owed)),
                        h2.frame(h2.WINDOW_UPDATE, 0, sid, struct.pack(">I", owed)[1:]),
                        h2.frame(h2.WINDOW_UPDATE, 0, sid, b"\0" + struct.pack(">I", owed)),
                        h2.frame(h2.WINDOW_UPDATE, 0, sid, struct.pack(">I", owed) + b"\0"),
                        h2.frame(h2.WINDOW_UPDATE, 0, sid | 0x80000000, struct.pack(">I", owed))):
                with self.subTest(sid=sid, frame=bad[:9].hex()):
                    with self.assertRaises(h2.SendRefused):
                        s._check_outgoing(bad)
        with self.assertRaises(h2.SendRefused):              # no window is kept for stream 3
            s._check_outgoing(self.wu(3, owed))
        # What is owed passes, once per stream id; then nothing is owed again.
        for sid in (0, 1):
            s._check_outgoing(self.wu(sid, owed))
            with self.assertRaises(h2.SendRefused):
                s._check_outgoing(self.wu(sid, owed))

    def test_the_start_pays_the_connection_once(self):
        # Before the request the connection alone is owed what the window offered adds to
        # HTTP/2's 65,535; the stream gets its window from SETTINGS and is owed nothing.
        head = h2.PREFACE + h2.frame(h2.SETTINGS, 0, 0, h2._SETTINGS)
        for wrong in (self.wu(0, h2.WINDOW - 65535 - 1), self.wu(0, h2.WINDOW - 65535 + 1),
                      self.wu(1, h2.WINDOW - 65535), self.wu(0, h2.WINDOW)):
            with self.subTest(frame=wrong.hex()):
                s = h2.GrpcStream(free_port(), connect=False)
                try:
                    with self.assertRaises(h2.SendRefused):
                        s._check_outgoing(head + wrong)
                finally:
                    s.close()
        s = h2.GrpcStream(free_port(), connect=False)
        self.addCleanup(s.close)
        s._check_outgoing(head + self.wu(0, h2.WINDOW - 65535))
        with self.assertRaises(h2.SendRefused):
            s._check_outgoing(self.wu(0, h2.WINDOW - 65535))

    def test_the_owed_window_counts_every_data_byte_padding_included(self):
        # RFC 9113 6.9.1: flow control counts the whole DATA payload, padding included, and so
        # does what the reader owes. DATA on stream 1 after the response headers, as the game
        # sends it.
        s = self.sent()
        msgs = []
        s._frame_in(h2.HEADERS, h2.F_END_HEADERS, 1, RESPONSE_HEADERS, msgs)
        pad, body, plain = 9, grpc_message(b"one"), grpc_message(b"two")
        s._frame_in(h2.DATA, h2.F_PADDED, 1, bytes([pad]) + body + b"\0" * pad, msgs)
        s._frame_in(h2.DATA, 0, 1, plain, msgs)
        self.assertEqual(msgs, [b"one", b"two"])
        owed = 1 + len(body) + pad + len(plain)
        for sid in (0, 1):
            with self.assertRaises(h2.SendRefused):
                s._check_outgoing(self.wu(sid, owed - pad - 1))
            s._check_outgoing(self.wu(sid, owed))

    def test_the_readers_own_updates_still_go_out(self):
        # The top-ups the reader sends as it reads pass the check, through the fake: the first
        # update raises the connection's window to WINDOW, and each top-up pays the connection
        # and the stream the same count, at least half the window and less than half plus a
        # frame. The last pair may be cut by the close, so only whole pairs are read.
        big = b"x" * 30000
        with FakeServer([big], rate=50.0, passphrase=CANARY, record_global=False) as srv:
            s = h2.GrpcStream(srv.port, read_timeout=0.1, bearer=Bearer(CANARY))
            try:
                got = []
                for _ in range(200):
                    got += s.poll()
                    if len(got) >= 16:
                        break
            finally:
                s.close()
            time.sleep(0.2)
        self.assertGreaterEqual(len(got), 16)
        wus = [(sid, inc) for _, sid, inc in srv.window_updates]
        self.assertEqual(wus[0], (0, h2.WINDOW - 65535))
        tops = wus[1:]
        self.assertGreaterEqual(len(tops), 4)
        for k in range(0, len(tops) - 1, 2):
            (s0, i0), (s1, i1) = tops[k], tops[k + 1]
            self.assertEqual((s0, s1, i0), (0, 1, i1))
            self.assertGreaterEqual(i0, h2.WINDOW // 2)
            self.assertLess(i0, h2.WINDOW // 2 + h2.MAX_FRAME)


if __name__ == "__main__":
    unittest.main()
