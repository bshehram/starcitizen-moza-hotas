"""Stage 6b-A: the telemetry stream's readouts (scdash/readouts.py), the log's announcement of the
stream (events.py, state.py), and what the board does with the model (rules.py, views.py,
board.py). dashboard/STATE.md, "`readouts`", is the contract these tests hold the code to.

Everything here is synthetic, except `RecordingsTest`, which reads the user's two real
recordings of 2026-11-27 when they are there (dashboard/data/telemetry, or the folder named by
SCDASH_CAPTURES) and is skipped when they are not. It never prints, compares or stores a value
from them beyond the seat, the jump flag and the coupled flag, so no balance can reach a test
log. Nothing in this file connects to anything: importing the fake also makes any connect to
the game's port 2942 fail for the whole test process.
"""
import json
import math
import os
import random
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_telemetry_fake as fake          # noqa: F401 - also refuses port 2942 in this process
from test_incremental import grown
from test_telemetry_proto import synthetic_exe

from scdash import board, config, events, operatormode, pipeline, rules, summary, timeline, views
from scdash import readouts as ro
from scdash import telemetry as tm
from scdash import telemetry_h2 as h2
from scdash import telemetry_proto as proto
from scdash import telemetry_readings as tr
from scdash.words import ship_class

NAMES = timeline.load_names()
MODEL_KEYS = {"seat", "eva", "balance", "stale", "seat_entries", "ship"}       # `eva` since T787
SHIP_KEYS = {"class", "type", "speed", "jump", "fuel", "qt_fuel", "gear", "vtol", "coupled", "lights", "lamp",
             "master", "master_field", "power", "decoys", "noise"}
POWER_KEYS = {"main", "weapons", "thrusters", "shields"}
BALANCE = 4321987                            # invented
# The readings the user has compared with the cockpit (telemetry_readings.VERIFIED): the countermeasure
# counts on 2026-12-01 in the Liberator, and 12 readings of the band in stage 5 on 2026-12-02 in the
# Golem OX (H2, speed, decoupled, gear, VTOL, lights, LAMP, the WPN / THR / SHD lamps, the balance).
# Not checked in stage 5: QT fuel (it never showed), MAIN, the speed's dash during a jump, H2's dash
# with the power off, the decoy and noise counts dropping, SHD going off in NAV. Written out here so
# that a reading dropped from VERIFIED, or one added that the user did not check, fails
# test_verified_follows_the_table.
CHECKED = frozenset({"decoys", "noise",
                     "fuel_hydrogen_frac", "speed_mps", "coupled", "gear", "vtol", "lights_on",
                     "light_amplification", "power_weapons", "power_engines",
                     "power_shield_generators", "power_shield_emitters", "balance_auec"})
# What readouts.USED holds that the user has not compared: QT fuel, the main power lamp, the seat
# and the vehicle's class, the jump rule's two flags, since stage M1 the master mode's
# quantum-drive light and 5.0's master mode field (`warn_shld` is not used: T166 F5), and since
# T761 the drive mark's G-safe (readouts.JUMP_MARK), and since T787 the vehicle's type (`ship.type`),
# and since stage B2 5.0's own word for the jump (readouts.JUMP_FIELD).
NOT_CHECKED = {"fuel_quantum_frac", "power_powerplants", "locomotion", "in_vehicle", "crew_role",
               "vehicle_class", "vehicle_type", "speed_limiter", "esp", "warn_qdrv", "master_mode", "g_safe",
               "qt_state"}


# --------------------------------------------------------------------------- synthetic stream

def _schema_with_role(master_mode=False):
    """The fake's schema (build 4.10.201's names and numbers) plus `actor.state.crew_role`,
    which the fake leaves out: the seat rule needs it. Built through the fake's own helpers.
    `master_mode` also declares a 5.0-style `vehicle.state.master_mode` message (`mode`,
    NAVIGATION, SCM or STEALTH [ref: CSR's 5.0 layout]; the field numbers are invented)."""
    real_m, real_f = fake.mdesc, fake.file_desc

    def mdesc(name, fields, *a, **k):
        if name == "ActorState":
            fields = list(fields) + [fake.fdesc("crew_role", 2, proto.T_ENUM, "ActorCrewRole")]
        if name == "VehicleState" and master_mode:
            fields = list(fields) + [fake.fdesc("master_mode", 12, proto.T_MESSAGE, "VehicleMasterMode",
                                                optional=len(k.get("oneofs", ())))]
            k = dict(k, oneofs=tuple(k.get("oneofs", ())) + ("_master_mode",))
        return real_m(name, fields, *a, **k)

    def file_desc(name, messages=(), enums=(), *a, **k):
        if name.endswith("types.proto"):
            enums = list(enums) + [fake._enum("ActorCrewRole", "ACTOR_CREW_ROLE_",
                                              ("UNSPECIFIED", "PILOT", "GUNNER", "CREW"))]
            if master_mode:
                messages = list(messages) + [real_m(
                    "VehicleMasterMode",
                    [fake.fdesc("mode", 1, proto.T_ENUM, "VehicleMasterMode.MasterMode"),
                     fake.fdesc("spooled", 2, proto.T_BOOL)],
                    enums=[fake._enum("MasterMode", "MASTER_MODE_",
                                      ("UNSPECIFIED", "NAVIGATION", "SCM", "STEALTH"))])]
        return real_f(name, messages, enums, *a, **k)

    with mock.patch.object(fake, "mdesc", mdesc), mock.patch.object(fake, "file_desc", file_desc):
        types = fake.types_proto()
    return proto.Schema.from_blobs([("sc/game/telemetry/v1/api.proto", fake.api_proto()),
                                    ("sc/game/telemetry/v1/types.proto", types)])


SCHEMA = _schema_with_role()
READINGS = tr.Readings(SCHEMA, fake.RESPONSE)


def snap(obj):
    """A snapshot as the reader's latest() hands it out, from a message built by field name."""
    raw = fake.encode(SCHEMA, fake.RESPONSE, obj)
    out = READINGS.build(SCHEMA.decode(fake.RESPONSE, raw))
    out.pop("events", None)
    out.update(schema=SCHEMA.hash, stale=False)
    return out


def actor(loco="ON_FOOT", balance=BALANCE, role=None):
    st = {"locomotion": loco, "uec_balance": balance}
    if role:
        st["crew_role"] = role
    return {"state": st, "vitals": {"health": {"current": 100.0, "max": 100.0}}}


POWER_ALL = ("powerplants", "engines", "weapons", "life_support", "sensors", "shield_generators",
             "shield_emitters")


def ship_msg(entity="TEST_Golem_1000", cls="DRAK_Golem", speed=0.0, fuel=None, gear="DEPLOYED",
             vtol="DEPLOYED", coupled=True, limiter=False, esp=True, power=(), cm=(48, 5),
             lights=None, lamp=None, qt=None, annun=None):
    """The vehicle and weapons parts. `coupled` False sends `ifcs_coupled` empty, as the game
    does when decoupled [seen 2026-11-27, recordings]. `lights`, `lamp` and `qt` (the quantum
    fuel) None send nothing, which proto3 reads as off, off and 0: as the recordings show the
    quantum fuel, never sent [seen 2026-11-27]. `annun`, the warning lights by short name
    ({"qdrv": "OFF", "shld": "NOMINAL"}); None sends no annunciator message at all."""
    instruments = {"speed": speed}
    if fuel is not None:
        instruments["hydrogen_fuel"] = fuel
    if qt is not None:
        instruments["quantum_fuel"] = qt
    state = {}
    if gear:
        state["gear"] = gear
    if vtol:
        state["vtol"] = vtol
    settings = {"ifcs_coupled": {"enabled": True, "active": True} if coupled else {},
                "ifcs_esp": {"enabled": True, "active": esp},
                "ifcs_speed_limiter": {"enabled": True, "active": limiter}}
    if lamp is not None:
        settings["flight_light_amplification"] = lamp
    vs = {"name": entity, "class_name": cls, "type": "SPACESHIP",
          "flight": {"state": state, "settings": settings, "instruments": instruments},
          "power": {p: True for p in power}}
    if lights is not None:
        vs["lights_enabled"] = lights
    if annun is not None:
        vs["annunciators"] = dict(annun)
    return {"vehicle": {"state": vs},
            "weapons": {"countermeasures": [{"type": "DECOY", "amount": cm[0]},
                                            {"type": "NOISE", "amount": cm[1]}]}}


def seated(role="PILOT", **kw):
    obj = {"actor": actor("SEATED", role=role)}
    obj.update(ship_msg(**kw))
    return obj


class StandIn:
    """What Readouts needs of a reader, with the snapshot and age set by the test."""

    def __init__(self):
        self.snap, self.age = None, None
        self.events = []
        self.calls = []
        self.connected = False

    def start(self):
        self.calls.append("start")

    def stop(self):
        self.calls.append("stop")

    def join(self, timeout=None):
        self.calls.append("join")
        return True

    def wake(self):
        self.calls.append("wake")

    def set_port(self, port):
        self.calls.append(("set_port", port))

    def latest(self, allow_stale=False):
        return self.snap, self.age

    def take_events(self):
        out, self.events = self.events, []
        return out

    def status(self):
        return {"source": "telemetry", "state": "streaming", "port": 2942, "snapshots": 12}


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


PORT = 50051                                 # a port a stand-in is told; nothing listens there


def held(reader=None, clock=None, on=True):
    clock = clock or Clock()
    r = ro.Readouts(None, None, reader=reader or StandIn(), clock=clock)
    if on:
        r.allow(True, port=PORT)
    return r, r._reader, clock


def model(seat="pilot", cls="DRAK_Golem", stale=False, balance=BALANCE, **ship):
    """A model as clean() makes it (the board's input)."""
    sh = {"class": cls, "type": "SPACESHIP", "speed": 187, "jump": False, "fuel": 0.9964, "qt_fuel": None, "gear": "up",
          "vtol": None, "coupled": True, "lights": True, "lamp": False, "master": "SCM", "master_field": False,
          "power": {"main": True, "weapons": True, "thrusters": True, "shields": False},
          "decoys": 48, "noise": 5}
    sh.update(ship)
    return {"seat": seat, "eva": None if seat is None else False, "balance": balance, "stale": stale,
            "seat_entries": 0, "ship": sh if seat in ("pilot", "seat") else None}


# --------------------------------------------------------------------------- 1. clean()

class CleanTest(unittest.TestCase):
    def check_shape(self, m):
        self.assertEqual(set(m), MODEL_KEYS)
        if m["ship"] is not None:
            self.assertEqual(set(m["ship"]), SHIP_KEYS)
            self.assertEqual(set(m["ship"]["power"]), POWER_KEYS)
        json.dumps(m, allow_nan=False)

    def test_each_seat(self):
        cases = [
            ({"actor": actor("ON_FOOT")}, "foot"),
            ({"actor": actor("EVA")}, "foot"),
            ({"actor": actor("SEATED")}, None),                          # the climb in, or a chair
            (seated("PILOT"), "pilot"),
            (seated("GUNNER"), "seat"),
            (seated("CREW"), "seat"),
            (seated(None), "seat"),                                      # crew_role not sent
            (dict(ship_msg(), actor=actor("ON_FOOT")), None),            # a vehicle part that lingered
            (dict(ship_msg(), actor=actor("EVA")), None),
        ]
        for obj, want in cases:
            with self.subTest(obj=json.dumps(obj["actor"]["state"]), vehicle="vehicle" in obj):
                m = ro.clean(snap(obj))
                self.check_shape(m)
                self.assertEqual(m["seat"], want)
                self.assertEqual(m["balance"], BALANCE)
                self.assertIs(m["stale"], False)
                self.assertNotIn("verified", m, "the view decides it, from what the band draws (stage M3)")
                self.assertEqual(m["ship"] is not None, want in ("pilot", "seat"))
        self.assertIsNone(ro.clean(snap({})))                            # nothing at all
        vonly = ro.clean(snap(ship_msg()))                               # a vehicle part alone
        self.check_shape(vonly)
        self.assertEqual((vonly["seat"], vonly["ship"], vonly["balance"]), (None, None, None))
        self.assertIsNone(ro.clean(snap({"actor": {"state": {}}}))["seat"])   # UNSPECIFIED

    def test_a_pilot_model(self):
        m = ro.clean(snap(seated(speed=186.6, fuel=0.9964, gear="RETRACTED", vtol="RETRACTED",
                                 power=("powerplants", "engines", "weapons", "shield_generators"))),
                     vtol_ok=True)
        self.assertEqual(m["ship"], {"class": "DRAK_Golem", "type": "SPACESHIP", "speed": 187, "jump": False, "fuel": 0.9964,
                                     "qt_fuel": None, "gear": "up", "vtol": "in", "coupled": True,
                                     "lights": False, "lamp": False,       # not sent: proto3's false
                                     "master": None,                       # no warning lights sent
                                     "master_field": False,                # 4.10's layout: no master_mode
                                     "power": {"main": True, "weapons": True, "thrusters": True,
                                               "shields": False},     # the emitters are off
                                     "decoys": 48, "noise": 5})
        self.assertIsNone(ro.clean(snap(seated(vtol="RETRACTED")))["ship"]["vtol"])   # not vtol_ok
        self.assertIsNone(ro.clean(snap(seated(vtol="RETRACTED")), vtol_ok=1)["ship"]["vtol"])

    def test_words_of_each_state(self):
        for gear, want in (("RETRACTED", "up"), ("DEPLOYED", "down"), ("RETRACTING", "moving"),
                           ("DEPLOYING", "moving"), (None, None)):
            self.assertEqual(ro.clean(snap(seated(gear=gear)))["ship"]["gear"], want, gear)
        for vtol, want in (("RETRACTED", "in"), ("DEPLOYED", "out"), ("RETRACTING", "moving"),
                           ("DEPLOYING", "moving"), (None, None)):
            self.assertEqual(ro.clean(snap(seated(vtol=vtol)), vtol_ok=True)["ship"]["vtol"], want, vtol)

    def test_lights_lamp_and_the_quantum_fuel(self):
        """T135 (2026-12-01): through the fake's encoding and the readings table, as the stream
        sends them. Lights and LAMP: True and False, and not sent is proto3's false. The quantum
        fuel: not sent (the recordings), 0, and a value too small to round above 0 give no
        reading; 0.42 and 1.0 do."""
        def ship(**kw):
            return ro.clean(snap(seated(**kw)))["ship"]
        for v, want in ((True, True), (False, False), (None, False)):
            self.assertIs(ship(lights=v)["lights"], want, v)
            self.assertIs(ship(lamp=v)["lamp"], want, v)
        self.assertEqual((ship(lights=True, lamp=False)["lights"], ship(lights=True, lamp=False)["lamp"]), (True, False))
        self.assertEqual((ship(lights=False, lamp=True)["lights"], ship(lights=False, lamp=True)["lamp"]), (False, True))
        for qt, want in ((None, None), (0.0, None), (0.00001, None), (0.42, 0.42), (1.0, 1.0), (0.0001, 0.0001),
                         (1.5, None), (-0.2, None)):
            self.assertEqual(ship(qt=qt)["qt_fuel"], want, qt)          # float32 on the wire, rounded to 4 places
        # a model built without the readings table's zero rule: 0 is still no reading
        r = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT"}
        for qt, want in ((0, None), (0.0, None), (0.00004, None), (0.00006, 0.0001), (0.42, 0.42), (True, None)):
            self.assertEqual(ro.clean({"readings": dict(r, fuel_quantum_frac=qt)})["ship"]["qt_fuel"], want, qt)
        # the hydrogen fuel keeps its 0 (the page draws "0%" for it): only the quantum fuel loses it
        self.assertEqual(ro.clean({"readings": dict(r, fuel_hydrogen_frac=0.0)})["ship"]["fuel"], 0.0)

    def test_hostile_values_give_none_and_never_raise(self):
        bad = ["187", "0.5", float("nan"), float("inf"), -float("inf"), -5, -0.25, 10 ** 30,
               [1, [2, [3, [4]]]], {"a": {"b": [1]}}, b"bytes", None, object(),
               "<b>x</b>\x00\x1b[31m‮⁦PILOT", "X" * 10240, "DRAK_Golem\n", "SEATED "]
        for v in bad + [True, False]:
            r = {n: v for n in ro.USED}
            r.update(in_vehicle=True, locomotion="SEATED", crew_role="PILOT")
            s = {"readings": r, "withheld": {"vtol": v}, "other": {"x": v}}
            with self.subTest(v=repr(v)[:40]):
                m = ro.clean(s, vtol_ok=True)
                self.check_shape(m)
                self.assertEqual(m["seat"], "pilot")
                self.assertIsNone(m["balance"])
                sh = m["ship"]
                for k in ("speed", "fuel", "qt_fuel", "gear", "vtol", "decoys", "noise"):
                    self.assertIsNone(sh[k], k)
                # Only a text with a class name's shape is kept ("187" has it), never shown as is.
                self.assertEqual(sh["class"], v if v == "187" else None)
                self.assertIs(sh["jump"], False)                # limiter and esp equal: no jump
                for k in ("coupled", "lights", "lamp"):
                    self.assertEqual(sh[k], v if isinstance(v, bool) else None, k)
                self.assertEqual(sh["power"], {k: v is True for k in POWER_KEYS})
                # `master_mode` is in the readings (a hostile value), so it alone decides: never known.
                self.assertIsNone(sh["master"])
                r2 = dict(r)
                del r2["master_mode"]                           # the rule, on the hostile light
                self.assertIsNone(ro.clean({"readings": r2})["ship"]["master"])
        # Numbers are not flags (review T136, F4: 1 and 0 passed for a bool unseen): coupled, lights, LAMP.
        for v in (1, 0, 1.0, 0.0, -1, 2):
            r = {"in_vehicle": True, "locomotion": "SEATED", "crew_role": "PILOT",
                 "coupled": v, "lights_on": v, "light_amplification": v}
            sh = ro.clean({"readings": r})["ship"]
            self.assertEqual((sh["coupled"], sh["lights"], sh["lamp"]), (None, None, None), repr(v))
        # Booleans are not numbers, and a NaN does not slip through as a number.
        r = {"balance_auec": True, "locomotion": "ON_FOOT"}
        self.assertIsNone(ro.clean({"readings": r})["balance"])
        # Shapes that are not a snapshot at all.
        for s in (None, 5, "x", [], {"readings": None}, {"readings": [1, 2]}, {"readings": "x"},
                  {"readings": {"in_vehicle": [True]}}, {"withheld": {}}):
            self.assertIsNone(ro.clean(s), repr(s))
        deep = []
        for _ in range(10000):
            deep = [deep]
        m = ro.clean({"readings": {"locomotion": "SEATED", "in_vehicle": True, "crew_role": deep,
                                   "gear": deep, "vehicle_class": deep}, "withheld": deep})
        self.assertEqual((m["seat"], m["ship"]["gear"], m["ship"]["class"]), ("seat", None, None))
        # A class name keeps only its shape: letters, digits and underscores, 1 to 64 of them.
        for cls, want in (("DRAK_Golem", "DRAK_Golem"), ("A" * 64, "A" * 64), ("A" * 65, None),
                          ("DRAK-Golem", None), ("DRAK Golem", None), ("", None), ("Gölem", None),
                          ("DRAK_Golem<script>", None), ("１２", None)):
            r = {"locomotion": "SEATED", "in_vehicle": True, "vehicle_class": cls}
            self.assertEqual(ro.clean({"readings": r})["ship"]["class"], want, cls)

    def test_ranges(self):
        def ship(**r):
            base = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT"}
            base.update(r)
            return ro.clean({"readings": base})["ship"]
        self.assertEqual(ship(speed_mps=0.4)["speed"], 0)
        self.assertEqual(ship(speed_mps=299792458)["speed"], 299792458)
        self.assertIsNone(ship(speed_mps=299792459)["speed"])
        self.assertIsNone(ship(speed_mps=-1.0)["speed"])
        self.assertEqual(ship(fuel_hydrogen_frac=1.0005)["fuel"], 1.0)    # the table's tolerance
        self.assertIsNone(ship(fuel_hydrogen_frac=1.01)["fuel"])
        self.assertIsNone(ship(fuel_hydrogen_frac=-0.001)["fuel"])
        self.assertEqual(ship(fuel_hydrogen_frac=0.123456)["fuel"], 0.1235)
        self.assertEqual(ship(decoys=9999, noise=0)["decoys"], 9999)
        self.assertIsNone(ship(decoys=10000)["decoys"])
        self.assertEqual(ship(noise=0)["noise"], 0)
        self.assertEqual(ro.clean({"readings": {"locomotion": "ON_FOOT", "balance_auec": 10 ** 15}})["balance"], 10 ** 15)
        self.assertIsNone(ro.clean({"readings": {"locomotion": "ON_FOOT", "balance_auec": 10 ** 15 + 1}})["balance"])
        self.assertIsNone(ro.clean({"readings": {"locomotion": "ON_FOOT", "balance_auec": -1}})["balance"])

    def test_other_changes_nothing(self):
        s = snap(seated(speed=50.0, fuel=0.5, power=POWER_ALL))
        want = ro.clean(s, vtol_ok=True)
        for other in ({"vehicle": {"state": {"pilot_name": "Someone_Else", "x": list(range(100))}}},
                      {"player": "<img src=x>", "seat": "foot", "ship": None, "balance": 1},
                      {"readings": {"in_vehicle": False}}, "x" * 100000, None, [1, 2, 3]):
            self.assertEqual(ro.clean(dict(s, other=other), vtol_ok=True), want)
        # Keys the model does not name, in readings or beside them, change nothing either.
        r = dict(s["readings"], pilot_name="Someone_Else", seat="Seat_Pilot_123", vehicle_manufacturer="X")
        self.assertEqual(ro.clean(dict(s, readings=r, extra={"a": 1}), vtol_ok=True), want)

    def test_verified_follows_the_table(self):
        # Since stage M3 `verified` is the view's, over the shown set (ShownSetTest); here, that
        # readouts.verified reads the table at each call, and the table's record.
        names = ro.shown(ro.clean(snap(seated(power=POWER_ALL))), balance=True)
        self.assertIn("power_powerplants", names)
        self.assertIs(ro.verified(names), False)
        with mock.patch.object(tr, "VERIFIED", frozenset(ro.USED)):
            self.assertIs(ro.verified(names), True)
        with mock.patch.object(tr, "VERIFIED", frozenset(set(ro.USED) - {"power_powerplants"})):
            self.assertIs(ro.verified(names), False, "one shown name unchecked keeps the ring")
        # The user's checks so far: the countermeasure counts (2026-12-01, the Liberator), and 12
        # readings of the band against the cockpit in stage 5 (2026-12-02, the Golem OX; CHECKED above
        # lists them and what was not checked).
        self.assertEqual(tr.VERIFIED, CHECKED, "exactly the readings the user compared with the cockpit")
        self.assertEqual(sorted(n for n, v in READINGS.info.items() if v["verified"] is True), sorted(CHECKED))
        self.assertTrue(all(v["verified"] is False for n, v in READINGS.info.items() if n not in CHECKED))
        self.assertTrue(CHECKED <= set(ro.USED), "every reading checked is one the model uses")
        # QT fuel never showed in stage 5 (the user: "i did not see gauge for QT"): not checked.
        self.assertIn("fuel_quantum_frac", ro.USED)
        self.assertNotIn("fuel_quantum_frac", tr.VERIFIED, "QT fuel was never compared with the cockpit")
        self.assertFalse(READINGS.info["fuel_quantum_frac"]["verified"])
        # What the model uses and the user has not compared: QT, the main power lamp, the readings
        # behind the seat and the jump rule, and the master mode's (USED stays the record of it).
        self.assertEqual(set(ro.USED) - tr.VERIFIED, NOT_CHECKED)
        # The shown set's parts are all readings the model uses, and cover it but for nothing.
        self.assertEqual(set(ro.BAND) | set(ro.MASTER_RULE) | set(ro.MASTER_FIELD) | set(ro.NEVER_SHOWN)
                         | {"balance_auec", "fuel_quantum_frac", "speed_mps", "speed_limiter", "esp", "g_safe", "vtol",
                            ro.JUMP_FIELD},
                         set(ro.USED))
        with mock.patch.object(tr, "VERIFIED", frozenset({"speed_mps"})):
            info = tr.Readings(SCHEMA, fake.RESPONSE).info
        self.assertIs(info["speed_mps"]["verified"], True)
        self.assertIs(info["fuel_hydrogen_frac"]["verified"], False)
        self.assertNotIn("crew_role", READINGS.missing)


class TypeAndEvaTest(unittest.TestCase):
    """T787 (plan T781 \u00a74.6, stage K3; KY-S5, KY-S7): the model's `ship.type`, from the stream's
    `vehicle_type`, and its `eva`, from `locomotion`. Neither changes the band: `vehicle_type` is
    in NEVER_SHOWN, and `seat` is "foot" on foot and in EVA as before."""

    def with_type(self, value):
        obj = seated()
        if value is None:
            del obj["vehicle"]["state"]["type"]
        else:
            obj["vehicle"]["state"]["type"] = value
        return snap(obj)

    def test_each_type_and_a_missing_one(self):
        for word in ("SPACESHIP", "GROUND", "GRAVLEV", "BOAT"):
            s = self.with_type(word)
            self.assertEqual(s["readings"]["vehicle_type"], word)
            m = ro.clean(s)
            self.assertEqual(m["ship"]["type"], word)
            self.assertEqual(m["seat"], "pilot")
        for value in (None, "UNSPECIFIED"):
            m = ro.clean(self.with_type(value))
            self.assertIsNone(m["ship"]["type"], value)
            self.assertEqual(m["seat"], "pilot")
        # a value the table does not know, or not a word, as it could reach clean() from a reader
        for bad in ("SUBMARINE", "ground", 3, True, None, ["GROUND"]):
            s = self.with_type("GROUND")
            s["readings"]["vehicle_type"] = bad
            self.assertIsNone(ro.clean(s)["ship"]["type"], bad)
        self.assertEqual(ro.VEHICLE_TYPES, ("SPACESHIP", "GROUND", "GRAVLEV", "BOAT"))

    def test_the_type_is_never_shown(self):
        self.assertIn("vehicle_type", ro.USED)
        self.assertIn("vehicle_type", ro.NEVER_SHOWN)
        m = ro.clean(self.with_type("GROUND"))
        for args in ({}, {"balance": True, "qt": True, "vtol": True, "master": True}):
            self.assertNotIn("vehicle_type", ro.shown(m, **args))

    def test_eva_for_each_locomotion_word_and_none(self):
        for word, eva, seat in (("EVA", True, "foot"), ("ON_FOOT", False, "foot")):
            m = ro.clean(snap({"actor": actor(word)}))
            self.assertIs(m["eva"], eva, word)
            self.assertEqual(m["seat"], seat, word)
        m = ro.clean(snap(seated()))
        self.assertIs(m["eva"], False, "SEATED")
        self.assertEqual(m["seat"], "pilot")
        m = ro.clean(snap({"actor": actor("SEATED")}))         # seated with no vehicle part (a chair)
        self.assertIs(m["eva"], False)
        self.assertIsNone(m["seat"])
        # a vehicle part that lingered (seat None, as in test_each_seat): `eva` still follows `locomotion`
        # (T799, review T795 finding 2, its mutant M29)
        for word, eva in (("EVA", True), ("ON_FOOT", False)):
            m = ro.clean(snap(dict(ship_msg(), actor=actor(word))))
            self.assertIs(m["eva"], eva, word)
            self.assertIsNone(m["seat"], word)
        # no locomotion reading: the balance alone, or a vehicle part alone
        s = snap({"actor": actor("ON_FOOT")})
        del s["readings"]["locomotion"]
        m = ro.clean(s)
        self.assertIsNone(m["eva"])
        self.assertIsNone(m["seat"])
        s = snap(seated())
        del s["readings"]["locomotion"]
        self.assertIsNone(ro.clean(s)["eva"])
        for bad in ("UNSPECIFIED", "eva", 1, True, ["EVA"]):
            s = snap({"actor": actor("EVA")})
            s["readings"]["locomotion"] = bad
            m = ro.clean(s)
            self.assertIsNone(m["eva"], bad)
            self.check_shape(m)

    check_shape = CleanTest.check_shape


# --------------------------------------------------------------------------- 2. a scripted stream

class ScriptedStreamTest(unittest.TestCase):
    """The order the first recording shows [seen 2026-11-27]: on foot, the seat taken with no
    vehicle part yet, the partial first vehicle message, power on, NAV mode, take-off, the
    quantum jump (speed frozen), the arrival, and decoupled (an empty message)."""

    def test_the_first_recordings_order(self):
        on = ("powerplants", "engines", "weapons", "life_support", "sensors")
        steps = [
            ("on foot", {"actor": actor("ON_FOOT")}, False,
             {"seat": "foot", "ship": None}),
            ("seat taken, no vehicle part", {"actor": actor("SEATED")}, False,
             {"seat": None, "ship": None}),
            ("first vehicle message, partial", seated(esp=False, cm=(0, 0)), False,
             {"seat": "pilot", "ship": {"class": "DRAK_Golem", "type": "SPACESHIP", "speed": 0, "jump": False, "fuel": None,
                                        "qt_fuel": None, "gear": "down", "vtol": None, "coupled": True,
                                        "lights": False, "lamp": False, "master": None, "master_field": False,
                                        "power": dict.fromkeys(POWER_KEYS, False), "decoys": 0, "noise": 0}}),
            ("power on", seated(fuel=1.0, vtol="RETRACTED", power=POWER_ALL), True,
             {"seat": "pilot", "ship": {"class": "DRAK_Golem", "type": "SPACESHIP", "speed": 0, "jump": False, "fuel": 1.0,
                                        "qt_fuel": None, "gear": "down", "vtol": "in", "coupled": True,
                                        "lights": False, "lamp": False, "master": None, "master_field": False,   # no lights sent
                                        "power": dict.fromkeys(POWER_KEYS, True), "decoys": 48, "noise": 5}}),
            ("NAV mode: shields off", seated(fuel=0.9990, vtol="RETRACTED", power=on), True,
             {"ship.power": {"main": True, "weapons": True, "thrusters": True, "shields": False}}),
            ("take-off, gear moving", seated(speed=12.6, fuel=0.9985, gear="RETRACTING", vtol="RETRACTED", power=on), True,
             {"ship.gear": "moving", "ship.speed": 13}),
            ("gear up", seated(speed=754.2, fuel=0.9970, gear="RETRACTED", vtol="RETRACTED", power=on), True,
             {"ship.gear": "up", "ship.speed": 754, "ship.jump": False}),
            # the quantum drive's light lit, as recording 1 has it (MasterModeTest's 281.75 s; T292)
            ("the jump: speed frozen", seated(speed=344.78, fuel=0.9966, gear="RETRACTED", vtol="RETRACTED",
                                              power=on, limiter=True, esp=False,
                                              annun=lights(qdrv="NOMINAL", thr="MAJOR_ON")), True,
             {"ship.jump": True, "ship.speed": None, "ship.fuel": 0.9966}),
            ("arrival", seated(speed=0.0, fuel=0.9966, gear="RETRACTED", vtol="RETRACTED", power=POWER_ALL), True,
             {"ship.jump": False, "ship.speed": 0, "ship.power": dict.fromkeys(POWER_KEYS, True)}),
            ("decoupled: the message sent empty", seated(speed=80.0, fuel=0.9964, gear="RETRACTED",
                                                         vtol="RETRACTED", power=POWER_ALL, coupled=False), True,
             {"ship.coupled": False, "ship.speed": 80}),
        ]
        for name, obj, vtol_ok, want in steps:
            with self.subTest(step=name):
                m = ro.clean(snap(obj), vtol_ok=vtol_ok)
                self.assertEqual(m["balance"], BALANCE)
                for k, v in want.items():
                    got = m
                    for part in k.split("."):
                        got = got[part]
                    self.assertEqual(got, v, k)


# --------------------------------------------------------------------------- 2b. the master mode

# The ten warning lights as recording 1 first sent them, seated, the power plant on, nothing else
# [seen 2026-11-27, recordings; .claude/scbot/notes/T164/capdiff.txt, t = 190.72 s].
LIGHTS_SEATED = {"pwr": "NOMINAL", "wpn": "OFF", "thr": "OFF", "shld": "OFF", "cool": "OFF",
                 "qdrv": "OFF", "radr": "OFF", "prox": "NOMINAL", "hit": "NOMINAL", "misl": "NOMINAL"}
LIT = ("NOMINAL", "MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")


def lights(**kw):
    out = dict(LIGHTS_SEATED)
    out.update(kw)
    return out


def with_master_mode(s, value):
    """A snapshot as a build that declares 5.0's `vehicle.state.master_mode.mode` would give it:
    the reading in the readings (the fake's layout is 4.10's, which has no such field)."""
    return dict(s, readings=dict(s["readings"], master_mode=value))


class MasterModeTest(unittest.TestCase):
    """Stage M1: `ship.master` by the design's rule as amended after review T166 (finding 5)."""

    def master(self, obj, mode=None, has_mode=False):
        s = snap(obj)
        if has_mode:
            s = with_master_mode(s, mode)
        m = ro.clean(s)
        self.assertEqual(set(m), MODEL_KEYS)
        return m["ship"]["master"] if m["ship"] is not None else "no ship"

    def test_every_row_of_the_rule(self):
        shields = ("powerplants", "shield_generators", "shield_emitters")
        cases = [
            ("all off: no power, every light OFF", dict(power=(), annun=lights(pwr="OFF", prox="OFF",
                                                                              hit="OFF", misl="OFF")), None),
            ("power plant only, not flight ready", dict(power=("powerplants",), annun=lights()), None),
            ("power plant, weapons and coolers: still not flight ready",
             dict(power=("powerplants", "weapons", "coolers", "life_support", "sensors"), annun=lights()), None),
            ("qdrv OFF, shields on", dict(power=shields, annun=lights(shld="NOMINAL")), "SCM"),
            ("qdrv OFF, shield generators alone", dict(power=("shield_generators",), annun=lights()), "SCM"),
            ("qdrv OFF, shield emitters alone", dict(power=("shield_emitters",), annun=lights()), "SCM"),
            ("qdrv OFF, engines only (the AB6 wing cut the shields)",
             dict(power=("powerplants", "engines"), annun=lights()), "SCM"),
            ("qdrv OFF, everything on", dict(power=POWER_ALL, annun=lights(shld="NOMINAL", thr="NOMINAL")), "SCM"),
            ("qdrv NOMINAL, shields off: NAV", dict(power=("powerplants", "engines", "weapons"),
                                                    annun=lights(qdrv="NOMINAL")), "NAV"),
            ("qdrv MAJOR_ON, shields off", dict(power=("powerplants", "engines"), annun=lights(qdrv="MAJOR_ON")), "NAV"),
            ("qdrv lit, the power plant alone", dict(power=("powerplants",), annun=lights(qdrv="NOMINAL")), "NAV"),
            ("qdrv lit, the engines alone", dict(power=("engines",), annun=lights(qdrv="NOMINAL")), "NAV"),
            # review T169, finding 5: NAV needs the engines or the power plant on
            ("qdrv lit, nothing powered (a fault light)", dict(power=(), annun=lights(qdrv="NOMINAL")), None),
            ("qdrv lit, weapons and coolers only", dict(power=("weapons", "coolers", "life_support", "sensors"),
                                                       annun=lights(qdrv="MAJOR_ON")), None),
            ("qdrv NOMINAL with the shields on (a quantum drive warning in SCM)",
             dict(power=POWER_ALL, annun=lights(qdrv="NOMINAL", shld="NOMINAL")), None),
            ("qdrv MAJOR_ON with the shield generators on", dict(power=("engines", "shield_generators"),
                                                               annun=lights(qdrv="MAJOR_ON")), None),
            ("qdrv MINOR_ON with the shield emitters on", dict(power=("engines", "shield_emitters"),
                                                             annun=lights(qdrv="MINOR_ON")), None),
            ("qdrv missing: no warning lights sent", dict(power=POWER_ALL, annun=None), None),
            ("qdrv not sent in the message (UNSPECIFIED)",
             dict(power=POWER_ALL, annun={k: v for k, v in lights().items() if k != "qdrv"}), None),
        ]
        for name, kw, want in cases:
            with self.subTest(case=name):
                self.assertEqual(self.master(seated(**kw)), want)
        for state in LIT:
            with self.subTest(qdrv=state):
                self.assertEqual(self.master(seated(power=("powerplants", "engines"), annun=lights(qdrv=state))), "NAV")
                self.assertIsNone(self.master(seated(power=POWER_ALL, annun=lights(qdrv=state))))
                self.assertIsNone(self.master(seated(power=(), annun=lights(qdrv=state))))
        # Each seat of a ship has it; no ship part, no master (the block's ship is null).
        self.assertEqual(self.master(seated("GUNNER", power=POWER_ALL, annun=lights())), "SCM")
        self.assertEqual(self.master(dict(ship_msg(power=POWER_ALL, annun=lights()), actor=actor("ON_FOOT"))),
                         "no ship")
        self.assertEqual(self.master({"actor": actor("SEATED")}), "no ship")

    def test_the_readings_alone(self):
        """The rule on readings as the table gives them, the cases the fake's encoder cannot send."""
        def m(**r):
            base = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT"}
            base.update(r)
            return ro.clean({"readings": base})["ship"]["master"]
        self.assertEqual(m(warn_qdrv="OFF", power_engines=True), "SCM")
        self.assertIsNone(m(warn_qdrv=None, power_engines=True))           # UNSPECIFIED, after the table
        self.assertIsNone(m(power_engines=True, power_shield_generators=True))   # no light at all
        # A light in no known lit state is not lit, the ship powered as NAV needs it.
        self.assertIsNone(m(warn_qdrv="UNSPECIFIED", power_engines=True, power_powerplants=True))
        self.assertIsNone(m(warn_qdrv="BLINKING_BLUE", power_engines=True, power_powerplants=True))
        self.assertIsNone(m(warn_qdrv=4, power_engines=True, power_powerplants=True))   # an enum number
        self.assertIsNone(m(warn_qdrv="off", power_engines=True))
        self.assertIsNone(m(warn_qdrv="NOMINAL ", power_engines=True))
        self.assertIsNone(m(warn_qdrv="OFF", power_engines=1, power_shield_generators="True"))   # not flags
        self.assertEqual(m(warn_qdrv="NOMINAL", power_engines=True, power_shield_generators=1,
                           power_shield_emitters="yes"), "NAV")
        self.assertIsNone(m(warn_qdrv="OFF", power_powerplants=True, power_weapons=True))
        # NAV needs the engines or the power plant, as flags (review T169, finding 5).
        self.assertEqual(m(warn_qdrv="NOMINAL", power_powerplants=True), "NAV")
        self.assertEqual(m(warn_qdrv="NOMINAL", power_engines=True), "NAV")
        self.assertIsNone(m(warn_qdrv="NOMINAL"))                            # no power message at all
        self.assertIsNone(m(warn_qdrv="NOMINAL", power_powerplants=1, power_engines="True"))
        self.assertIsNone(m(warn_qdrv="NOMINAL", power_weapons=True, power_coolers=True))

    def test_5_0s_own_field_decides_alone(self):
        rule_scm = seated(power=POWER_ALL, annun=lights(shld="NOMINAL"))         # the rule: SCM
        rule_nav = seated(power=("powerplants", "engines"), annun=lights(qdrv="NOMINAL"))   # the rule: NAV
        rule_none = seated(power=("powerplants",), annun=lights())               # the rule: not known
        for obj in (rule_scm, rule_nav, rule_none, seated(annun=None)):
            self.assertEqual(self.master(obj, "NAVIGATION", True), "NAV")
            self.assertEqual(self.master(obj, "SCM", True), "SCM")
            # Stage B2 (plan T1009 R-B4, T1029; until then each of these was None, never the rule's guess):
            # STEALTH is the field's own word; nothing sent (UNSPECIFIED is None after the table) or
            # anything else is absent, and the rule decides.
            self.assertEqual(self.master(obj, "STEALTH", True), "STEALTH")
            for v in (None, "NAV", "scm", "Navigation", 1, True, "", "SCM ", ["SCM"], {"mode": "SCM"}):
                self.assertEqual(self.master(obj, v, True), self.master(obj), repr(v))
        # 5.0 NAVIGATION over a quantum drive light that is OFF with the shields on.
        self.assertEqual(self.master(rule_scm, "NAVIGATION", True), "NAV")
        # On 4.10 the field is not declared: the name is not in the readings, and the rule decides.
        self.assertIn("master_mode", READINGS.missing)
        self.assertNotIn("master_mode", snap(rule_scm)["readings"])
        self.assertEqual(self.master(rule_scm), "SCM")
        self.assertEqual(self.master(rule_nav), "NAV")

    def test_5_0s_field_decides_only_for_a_snapshot_that_carries_it(self):
        """Review T169, finding 2: on a layout that declares `vehicle.state.master_mode`, the
        readings table drops the reading when a snapshot has no `master_mode` message, so that
        snapshot falls back to the rule; a message sent without its mode reads None, and decides."""
        schema = _schema_with_role(master_mode=True)
        readings = tr.Readings(schema, fake.RESPONSE)
        self.assertNotIn("master_mode", readings.missing)

        def master(obj, mm=None):
            obj = json.loads(json.dumps(obj))
            if mm is not None:
                obj["vehicle"]["state"]["master_mode"] = mm
            s = readings.build(schema.decode(fake.RESPONSE, fake.encode(schema, fake.RESPONSE, obj)))
            s.pop("events", None)
            return ro.clean(s)["ship"]["master"]
        rule_scm = seated(power=POWER_ALL, annun=lights(shld="NOMINAL"))
        rule_nav = seated(power=("powerplants", "engines"), annun=lights(qdrv="NOMINAL"))
        self.assertEqual(master(rule_scm), "SCM")                     # no message: the rule
        self.assertEqual(master(rule_nav), "NAV")
        self.assertEqual(master(rule_scm, {"mode": "NAVIGATION"}), "NAV")
        self.assertEqual(master(rule_nav, {"mode": "SCM"}), "SCM")
        # stage B2 (T1029): STEALTH is the field's word; the message without its mode is absent: the rule
        self.assertEqual(master(rule_scm, {"mode": "STEALTH"}), "STEALTH")
        self.assertEqual(master(rule_scm, {"spooled": True}), "SCM")
        self.assertEqual(master(rule_nav, {"spooled": True}), "NAV")

    def test_recording_1s_change_points_in_order(self):
        """Recording 1's change points (capdiff.txt, the Golem, 2026-11-27) as synthetic snapshots,
        each with what the snapshot then held; the times are capdiff.txt's, which counts from the
        recording's first message (0.094 s in). The light comes on 0.17 s before the shield power goes
        off (230.94 to 231.11 s): a quantum drive light with a shield flag on is not known, so the
        word is null for that moment between SCM and NAV."""
        plant = ("powerplants", "coolers")
        ready = plant + ("life_support", "sensors", "shield_emitters", "shield_generators", "weapons")
        flying = ready + ("engines",)
        nav = tuple(p for p in flying if not p.startswith("shield"))
        steps = [
            (0.00, {"actor": actor("ON_FOOT")}, "no ship"),
            (176.66, {"actor": actor("SEATED")}, "no ship"),
            (190.72, seated(power=plant, annun=lights()), None),
            (207.48, seated(power=plant, annun=lights(radr="NOMINAL", thr="MAJOR_ON")), None),
            (207.59, seated(power=plant, annun=lights(radr="NOMINAL", shld="MAJOR_ON")), None),
            (207.66, seated(power=ready, annun=lights(radr="NOMINAL", shld="MAJOR_ON", wpn="MAJOR_ON")), "SCM"),
            (209.51, seated(power=flying, annun=lights(radr="NOMINAL", shld="MAJOR_ON", wpn="NOMINAL")), "SCM"),
            (212.48, seated(power=flying, annun=lights(radr="NOMINAL", shld="NOMINAL", wpn="NOMINAL")), "SCM"),
            (230.94, seated(power=flying, annun=lights(radr="NOMINAL", qdrv="NOMINAL", wpn="NOMINAL")), None),
            (231.11, seated(power=nav, annun=lights(radr="NOMINAL", qdrv="NOMINAL", wpn="NOMINAL")), "NAV"),
            (281.75, seated(power=nav, limiter=True, esp=False,
                            annun=lights(radr="NOMINAL", qdrv="NOMINAL", wpn="NOMINAL", thr="MAJOR_ON")), "NAV"),
            (289.26, seated(power=nav, limiter=True, esp=False,
                            annun=lights(radr="NOMINAL", qdrv="NOMINAL", wpn="NOMINAL", thr="NOMINAL")), "NAV"),
            (428.88, seated(power=nav, annun=lights(radr="NOMINAL", qdrv="NOMINAL", wpn="NOMINAL", thr="NOMINAL")), "NAV"),
            (433.26, seated(power=flying, annun=lights(radr="NOMINAL", shld="MAJOR_ON", wpn="NOMINAL",
                                                       thr="NOMINAL")), "SCM"),
            (433.59, seated(power=flying, annun=lights(radr="NOMINAL", shld="NOMINAL", wpn="NOMINAL",
                                                       thr="NOMINAL")), "SCM"),
        ]
        got = []
        for t, obj, want in steps:
            with self.subTest(t=t):
                self.assertEqual(self.master(obj), want)
            got.append(self.master(obj))
        words = [w for w in got if w in ("SCM", "NAV")]
        changes = [w for i, w in enumerate(words) if i == 0 or w != words[i - 1]]
        self.assertEqual(changes, ["SCM", "NAV", "SCM"])
        self.assertEqual(next(t for (t, _, _), w in zip(steps, got) if w == "SCM"), 207.66)
        self.assertEqual(next(t for (t, _, _), w in zip(steps, got) if w == "NAV"), 231.11)
        self.assertEqual(steps[got.index("SCM", got.index("NAV"))][0], 433.26)


# --------------------------------------------------------------------------- 3. Readouts

class ReadoutsTest(unittest.TestCase):
    def test_the_settle_second(self):
        r, rd, clock = held()
        rd.snap, rd.age = snap({"actor": actor("SEATED")}), 0.0
        self.assertIsNone(r.sample()["seat"])
        rd.snap, rd.age = snap(seated(cm=(0, 0))), 0.0       # the vehicle part appears at 1000.0
        m = r.sample()
        self.assertEqual((m["seat"], m["ship"]), (None, None))
        clock.t += 0.5
        self.assertIsNone(r.sample()["ship"])
        clock.t += 0.25
        self.assertIsNone(r.sample()["ship"])
        clock.t += 0.25                                       # 1.0 s after it appeared
        rd.snap = snap(seated())
        m = r.sample()
        self.assertEqual((m["seat"], m["ship"]["decoys"]), ("pilot", 48))
        # An older snapshot's age counts: a part first seen 0.5 s old settles 0.5 s later.
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated()), 0.5
        self.assertIsNone(r.sample()["ship"])
        clock.t += 0.25
        self.assertIsNone(r.sample()["ship"])
        clock.t += 0.25
        rd.age = 0.0625
        self.assertEqual(r.sample()["seat"], "pilot")
        # The part stopping and coming back settles again.
        rd.snap = snap({"actor": actor("ON_FOOT")})
        self.assertEqual(r.sample()["seat"], "foot")
        clock.t += 5
        rd.snap = snap(seated())
        self.assertIsNone(r.sample()["ship"])
        clock.t += 1.0
        self.assertEqual(r.sample()["seat"], "pilot")
        # Another vehicle settles again too.
        rd.snap = snap(seated(entity="TEST_Golem_2000"))
        self.assertIsNone(r.sample()["ship"])

    def test_stale_for_hold_then_none(self):
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated()), 0.0
        r.sample()                                            # the settle second
        clock.t += 2
        fresh = r.sample()
        self.assertEqual((fresh["stale"], fresh["seat"]), (False, "pilot"))
        rd.snap = None
        for age in (3.1, 5.0, ro.HOLD_S):
            rd.age = age
            m = r.sample()
            self.assertIs(m["stale"], True, age)
            self.assertEqual(dict(m, stale=False), fresh)
        self.assertIs(fresh["stale"], False)                  # never changed in place
        rd.age = ro.HOLD_S + 0.01
        self.assertIsNone(r.sample())
        rd.age = 5.0                                          # a hold does not come back after it ended
        self.assertIsNone(r.sample())
        # Not connected: None at once.
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated()), 0.0
        r.sample()
        rd.snap, rd.age = None, None
        self.assertIsNone(r.sample())
        # A silent stream before any snapshot was sampled holds nothing.
        r, rd, clock = held()
        rd.snap, rd.age = None, 2.0
        self.assertIsNone(r.sample())

    def test_version_moves_only_with_the_model(self):
        r, rd, clock = held()
        self.assertEqual(r.version, 0)
        self.assertIsNone(r.sample())
        self.assertEqual(r.version, 0)
        rd.snap, rd.age = snap(seated(speed=187.0)), 0.0
        clock.t += 1
        r.sample()
        clock.t += 1
        m = r.sample()
        v = r.version
        self.assertEqual(m["ship"]["speed"], 187)
        for speed in (187.0, 187.4, 186.6):                   # rounds to the same number
            rd.snap = snap(seated(speed=speed))
            clock.t += 1
            self.assertIs(r.sample(), m)
            self.assertEqual(r.version, v)
        rd.snap = snap(seated(speed=188.0))
        clock.t += 1
        self.assertEqual(r.sample()["ship"]["speed"], 188)
        self.assertEqual(r.version, v + 1)
        self.assertIs(r.model, r.sample())
        self.assertEqual(r.version, v + 1)

    def test_the_gate(self):
        r, rd, clock = held(on=False)
        self.assertIs(r.allowed(), False)
        rd.snap, rd.age = snap(seated()), 0.0
        self.assertIsNone(r.sample())                         # closed: nothing reaches the page
        r.allow(True)                                         # no port announced: stays closed
        self.assertIs(r.allowed(), False)
        for on in (1, "yes", [True], None):                   # only True opens it
            r.allow(on, port=PORT)
            self.assertIs(r.allowed(), False, on)
        self.assertEqual(rd.calls, [("set_port", PORT)])      # the port is kept, the gate shut
        r.allow(True)                                         # the port from before is enough
        self.assertIs(r.allowed(), True)
        self.assertEqual(rd.calls, [("set_port", PORT), "wake"])
        r.allow(True)
        r.allow(True, port=PORT)
        self.assertEqual(rd.calls, [("set_port", PORT), "wake"])   # no edge, no new port: nothing
        for bad in (0, 70000, True, "2942", 2942.0, -1, None):
            r.allow(True, port=bad)
        self.assertEqual(rd.calls, [("set_port", PORT), "wake"])
        r.allow(False, port=2942)                              # a new port while closed: passed on
        self.assertIs(r.allowed(), False)
        self.assertEqual(rd.calls[-1], ("set_port", 2942))
        self.assertIsNone(r.sample())
        r.allow(True)
        self.assertEqual(rd.calls[-1], "wake")
        r.nudge()
        self.assertEqual(rd.calls[-2:], ["wake", "wake"])
        r.start()
        r.stop()
        self.assertTrue(r.join(1))
        self.assertEqual(rd.calls[-3:], ["start", "stop", "join"])

    def test_no_port_no_connection(self):
        """The held reader has no default port, and the gate needs one: a log that announced
        nothing leads to no connection at all (the T036 review: allow(True) went to 2942)."""
        made = []

        class Stub:                                           # stands in for the socket's client
            def __init__(self, port, *a, **k):
                made.append(port)

            def connect(self):
                raise OSError("stub: nothing connects in this test")

            def close(self):
                pass
        with lib.TempDir() as tmp, mock.patch.object(h2, "GrpcStream", Stub):
            exe = str(tmp / "StarCitizen.exe")
            lib.write(exe, synthetic_exe(fake.blobs()))
            r = ro.Readouts(exe, str(tmp / "schema.json"))
            self.assertIsNone(r._reader.default_port)
            self.assertIsNone(r._reader.status()["port"])
            r.start()
            try:
                r.allow(True)                                 # the game runs, nothing announced
                time.sleep(0.4)
                self.assertIs(r.allowed(), False)
                self.assertEqual(made, [])
                port = fake.free_port()
                r.allow(True, port=port)
                deadline = time.monotonic() + 5
                while not made and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertEqual(made[:1], [port])
                self.assertNotIn(2942, made)
            finally:
                r.stop()
                self.assertTrue(r.join(3))
            made.clear()
            rd = tm.TelemetryReader(schema=fake.make_schema(), game_running=lambda: True,
                                    default_port=None, retry_steps=((None, 0.05),))
            rd.start()
            try:
                time.sleep(0.4)
                st = rd.status()
                self.assertEqual((made, st["state"], st["reason"]), ([], "idle", "no port announced"))
            finally:
                rd.stop()
                self.assertTrue(rd.join(3))
        self.assertEqual(tm.TelemetryReader().default_port, tm.DEFAULT_PORT)   # unchanged for capture tools

    def test_the_stream_lost_forgets_the_vehicle(self):
        """The vehicle goes with the stream (its settle second comes again); since TM-17 (2026-12-04)
        the classes whose VTOL moved stay, so its row comes back without the VTOL moving again."""
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated(vtol="DEPLOYED")), 0.0
        r.sample()
        clock.t += 1
        self.assertIsNone(r.sample()["ship"]["vtol"])
        rd.snap, rd.age = snap(seated(vtol="RETRACTED")), 0.0   # a change within the stay (TM-19)
        clock.t += 1
        self.assertEqual(r.sample()["ship"]["vtol"], "in")
        rd.snap, rd.age = None, None                          # the connection ends
        clock.t += 1
        self.assertIsNone(r.sample())
        rd.snap, rd.age = snap(seated(vtol="DEPLOYED")), 0.0  # the same vehicle, a new connection
        clock.t += 1
        self.assertIsNone(r.sample()["ship"])                 # settles again
        clock.t += 1
        self.assertEqual(r.sample()["ship"]["vtol"], "out")   # its class's VTOL has moved (main: None)
        rd.snap, rd.age = None, None                          # lost again, then another class
        clock.t += 1
        self.assertIsNone(r.sample())
        rd.snap, rd.age = snap(seated(vtol="DEPLOYED", cls="ORIG_m80", entity="TEST_M80_1")), 0.0
        clock.t += 1
        self.assertIsNone(r.sample()["ship"])
        clock.t += 1
        self.assertIsNone(r.sample()["ship"]["vtol"])         # its VTOL has not moved: no row

    def test_the_gate_is_set_before_the_wake(self):
        seen = []

        class Peeking(StandIn):
            def wake(self):
                seen.append(r.allowed())

            def set_port(self, port):
                seen.append(("port", r.allowed()))

        r = ro.Readouts(None, None, reader=Peeking())
        r.allow(True, port=3000)
        self.assertEqual(seen, [("port", True), True])

    def test_vtol_only_after_it_has_moved(self):
        r, rd, clock = held()

        def at(**kw):
            rd.snap, rd.age = snap(seated(**kw)), 0.0
            clock.t += 1
            m = r.sample()
            return m["ship"]["vtol"] if m["ship"] else "hidden"
        self.assertEqual(at(vtol="DEPLOYED"), "hidden")        # the settle second
        self.assertIsNone(at(vtol="DEPLOYED"))                 # a parked ship, or one without VTOL
        self.assertEqual(at(vtol="RETRACTING"), "moving")
        self.assertEqual(at(vtol="RETRACTED"), "in")
        self.assertEqual(at(vtol="DEPLOYING"), "moving")
        self.assertEqual(at(vtol="DEPLOYED"), "out")           # stays shown once it has moved
        other = dict(entity="TEST_Other_2", cls="TEST_Other")  # another vehicle, of another class
        self.assertEqual(at(vtol="DEPLOYED", **other), "hidden")
        self.assertIsNone(at(vtol="DEPLOYED", **other))
        self.assertEqual(at(vtol="RETRACTED", **other), "in")
        rd.snap = snap({"actor": actor("ON_FOOT")})             # the vehicle part stops
        clock.t += 1
        self.assertEqual(r.sample()["seat"], "foot")
        third = dict(entity="TEST_Third_3", cls="TEST_Third")  # a class not seen moving (TM-17: the class decides)
        self.assertEqual(at(vtol="DEPLOYED", **third), "hidden")
        self.assertIsNone(at(vtol="DEPLOYED", **third))
        self.assertEqual(at(vtol=None, **third), None)          # UNSPECIFIED is no move
        self.assertIsNone(at(vtol="DEPLOYED", **third))
        with mock.patch.object(ro, "SHOW_VTOL", False):
            self.assertIsNone(at(vtol="RETRACTED", **third))
            self.assertIsNone(at(vtol="RETRACTED", **third))
        self.assertEqual(at(vtol="RETRACTED", **third), "in")

    # TM-17 (2026-12-04, the user's choice; T265 found the losses): every class whose VTOL the stream
    # has shown moving is remembered for the object's life (the service's run), so the row survives a
    # seat change; "moving" was any word other than DEPLOYED until TM-19 (2026-12-08), a change within
    # one stay since. Each test below fails on main at 13e3713, where the row went with the vehicle's
    # key, except the one for a vehicle without a class, which keeps that old rule.

    def _at(self, r, rd, clock, **kw):
        """One second in a seat (`seated`'s keywords): the model's VTOL word or None, and "hidden"
        while the ship part is not shown (the settle second)."""
        rd.snap, rd.age = snap(seated(**kw)), 0.0
        clock.t += 1
        m = r.sample()
        return m["ship"]["vtol"] if m["ship"] else "hidden"

    def _foot(self, r, rd, clock, seconds=3):
        rd.snap, rd.age = snap({"actor": actor("ON_FOOT")}), 0.0
        for _ in range(seconds):
            clock.t += 1
            self.assertEqual(r.sample()["seat"], "foot")

    def _golem_moved(self, r, rd, clock):
        """The Golem (the default `seated`) powered up: DEPLOYED, then RETRACTING to RETRACTED and
        out again, as recording 1 of 2026-11-27 shows [seen]; it ends with VTOL out."""
        for v, want in (("DEPLOYED", "hidden"), ("DEPLOYED", None), ("RETRACTING", "moving"),
                        ("RETRACTED", "in"), ("DEPLOYING", "moving"), ("DEPLOYED", "out")):
            self.assertEqual(self._at(r, rd, clock, vtol=v), want, v)

    def test_vtol_out_the_seat_left_and_taken_again_keeps_the_row(self):
        r, rd, clock = held()
        self._golem_moved(r, rd, clock)
        self._foot(r, rd, clock)
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "hidden")   # the settle second, as before
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "out")      # main: None until it moved again
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED", role="GUNNER"), "out")   # another seat of it
        self._foot(r, rd, clock, seconds=60)
        golem2 = dict(entity="TEST_Golem_2000")               # another Golem: the class is the key, not the entity
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED", **golem2), "hidden")
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED", **golem2), "out")
        self.assertEqual(list(r._vtol_classes), ["DRAK_Golem"])   # the class alone, as the band names it

    def test_a_message_without_the_vehicle_s_name_brings_the_row_back_with_the_class(self):
        r, rd, clock = held()
        self._golem_moved(r, rd, clock)
        for gone in (dict(entity=""), dict(entity="", cls="")):   # no name; neither name nor class
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED", **gone), "hidden", gone)   # a new key
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "hidden", gone)   # the name again
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "out", gone)      # main: None
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED", entity=""), "hidden")
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED", entity=""), "out")     # still nameless: the class

    def test_another_class_that_has_not_moved_shows_no_row(self):
        r, rd, clock = held()
        self._golem_moved(r, rd, clock)
        m80 = dict(cls="ORIG_m80", entity="TEST_M80_1")
        for _ in range(2):
            self._foot(r, rd, clock)
            self.assertEqual(self._at(r, rd, clock, **m80), "hidden")
            for _ in range(5):
                self.assertIsNone(self._at(r, rd, clock, **m80))
            self._foot(r, rd, clock)
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "hidden")
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "out")   # main: None
        self.assertEqual(self._at(r, rd, clock, **m80), "hidden")              # straight from one to the other
        self.assertIsNone(self._at(r, rd, clock, **m80))
        self.assertEqual(list(r._vtol_classes), ["DRAK_Golem"])

    def test_a_class_whose_vtol_never_moved_never_shows_one(self):
        """The Liberator (T265): its reading never left DEPLOYED, the likeliest reason its fixed VTOL
        thrusters [inferred]. No seat change, lost stream, other class or UNSPECIFIED reading gives it
        a row; the Golem's row comes back each time (main: None)."""
        r, rd, clock = held()
        lib_ = dict(cls="ANVL_Liberator", entity="TEST_Liberator_1")
        self._golem_moved(r, rd, clock)
        for round_ in range(3):
            self._foot(r, rd, clock)
            seen = [self._at(r, rd, clock, gear=g, vtol=v, **lib_)
                    for g, v in (("DEPLOYED", "DEPLOYED"), ("DEPLOYED", "DEPLOYED"), ("RETRACTING", "DEPLOYED"),
                                 ("RETRACTED", None), ("RETRACTED", "DEPLOYED"), ("DEPLOYING", "DEPLOYED"))]
            self.assertEqual(seen, ["hidden", None, None, None, None, None], round_)
            rd.snap, rd.age = None, None                      # the stream lost
            clock.t += 1
            self.assertIsNone(r.sample())
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "hidden")
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED"), "out", round_)
        self.assertNotIn("ANVL_Liberator", r._vtol_classes)

    # TM-19 (2026-12-08, the user's choice; T461 found the cause): the VTOL counts as moving only when its
    # word changes within one stay, between two words read past the settle second, and only such a
    # change remembers the class. The tests marked "main" fail on main at 8ac7522, where any word other
    # than DEPLOYED counted; the two after them hold on main and keep the rule from going too far.

    def test_a_class_whose_reading_starts_retracted_and_never_moves_shows_none(self):
        """The Liberator on 2026-12-07 (T461) [seen, four recordings]: a stay begun after a bed respawn
        reads RETRACTED with the power plant off, then on, then through a flight, never moving; on foot;
        a stay after a fresh retrieval reads DEPLOYED. No row after the settle second in either stay, and
        the class is not remembered (main: "in" all through the first stay, remembered, and "out" in the
        second, the "differed" of the recording's U1)."""
        r, rd, clock = held()
        lib_ = dict(cls="ANVL_Liberator", entity="TEST_Liberator_1")
        first = [self._at(r, rd, clock, vtol=v, power=p, gear=g, **lib_)
                 for v, p, g in (("RETRACTED", (), "DEPLOYED"), ("RETRACTED", (), "DEPLOYED"),
                                 ("RETRACTED", POWER_ALL, "DEPLOYED"), ("RETRACTED", POWER_ALL, "RETRACTING"),
                                 (None, POWER_ALL, "RETRACTED"), ("RETRACTED", POWER_ALL, "RETRACTED"),
                                 ("RETRACTED", POWER_ALL, "DEPLOYING"), ("RETRACTED", POWER_ALL, "DEPLOYED"))]
        self.assertEqual(first, ["hidden", None, None, None, None, None, None, None])
        self.assertNotIn("ANVL_Liberator", r._vtol_classes)
        self._foot(r, rd, clock)
        second = [self._at(r, rd, clock, vtol="DEPLOYED", power=p, **lib_) for p in ((), (), POWER_ALL, POWER_ALL)]
        self.assertEqual(second, ["hidden", None, None, None])
        self.assertEqual(r._vtol_classes, {})

    def test_a_word_read_in_the_settle_second_is_not_the_stay_s_first(self):
        """The settle second's message can be partial (SETTLE_S), so its VTOL word is not read: a stay
        whose first message reads DEPLOYED and every later one RETRACTED has no change (main: "in")."""
        r, rd, clock = held()
        lib_ = dict(cls="ANVL_Liberator", entity="TEST_Liberator_1")
        seen = [self._at(r, rd, clock, vtol=v, **lib_) for v in ("DEPLOYED", "RETRACTED", "RETRACTED", "RETRACTED")]
        self.assertEqual(seen, ["hidden", None, None, None])
        self.assertEqual(r._vtol_classes, {})

    def test_another_vehicle_s_word_is_not_this_stay_s(self):
        """Straight from one vehicle to another, no foot between: the new key starts a new stay and its
        own first word, so the last word of the vehicle before is no change (main: "in", then "out")."""
        r, rd, clock = held()
        one = dict(cls="ANVL_Liberator", entity="TEST_Liberator_1")
        two = dict(cls="ANVL_Liberator", entity="TEST_Liberator_2")
        seen = [self._at(r, rd, clock, vtol=v, **one) for v in ("RETRACTED", "RETRACTED", "RETRACTED")]
        seen += [self._at(r, rd, clock, vtol=v, **two) for v in ("DEPLOYED", "DEPLOYED", "DEPLOYED")]
        self.assertEqual(seen, ["hidden", None, None, "hidden", None, None])
        self.assertEqual(r._vtol_classes, {})

    def test_only_a_change_in_the_stay_shows_the_row_and_remembers_the_class(self):
        """A Golem sat in with its VTOL already in (the cost the user accepted, TM-19): no row while the
        reading stays RETRACTED, the class not remembered (main: "in", remembered); then the VTOL moves
        out within the stay: the row, and the class remembered."""
        r, rd, clock = held()
        seen = [self._at(r, rd, clock, vtol=v, power=POWER_ALL)
                for v in ("RETRACTED", "RETRACTED", "RETRACTED", None, "RETRACTED")]
        self.assertEqual(seen, ["hidden", None, None, None, None])
        self.assertEqual(r._vtol_classes, {})
        seen = [self._at(r, rd, clock, vtol=v, power=POWER_ALL) for v in ("DEPLOYING", "DEPLOYED", "DEPLOYED")]
        self.assertEqual(seen, ["moving", "out", "out"])
        self.assertEqual(list(r._vtol_classes), ["DRAK_Golem"])

    def test_a_power_on_change_shows_the_row_and_remembers_the_class(self):
        """The Golem powered up in the stay (DEPLOYED with the plant off, then on, then RETRACTING) [seen
        2026-11-27 and 2026-12-07, recordings]: the row from the change on, and the class remembered.
        Holds on main too."""
        r, rd, clock = held()
        seen = [self._at(r, rd, clock, vtol=v, power=p)
                for v, p in (("DEPLOYED", ()), ("DEPLOYED", ()), ("DEPLOYED", POWER_ALL), ("RETRACTING", POWER_ALL),
                             ("RETRACTED", POWER_ALL), ("RETRACTED", POWER_ALL))]
        self.assertEqual(seen, ["hidden", None, None, "moving", "in", "in"])
        self.assertEqual(list(r._vtol_classes), ["DRAK_Golem"])

    def test_a_class_remembered_shows_its_row_at_once_in_a_stay_that_never_changes(self):
        """A class whose VTOL changed in an earlier stay: a later stay of it, another Golem or the same,
        shows the row right after its settle second, whatever its one word (TM-17 kept). Holds on main
        too."""
        r, rd, clock = held()
        self._golem_moved(r, rd, clock)
        for entity, v, want in (("TEST_Golem_2000", "RETRACTED", "in"), ("TEST_Golem_1000", "DEPLOYED", "out"),
                                ("TEST_Golem_3000", "DEPLOYED", "out")):
            self._foot(r, rd, clock)
            seen = [self._at(r, rd, clock, vtol=v, entity=entity) for _ in range(3)]
            self.assertEqual(seen, ["hidden", want, want], entity)
        self.assertEqual(list(r._vtol_classes), ["DRAK_Golem"])

    def test_a_change_on_a_message_without_the_class_remembers_it_from_the_next(self):
        """The one message where the word changes names no class (the vehicle's name kept, so the same
        stay): the row from the change, and the class remembered once a later message names it, so the
        next stay draws the row at once (review T464-review F2, probe p8)."""
        r, rd, clock = held()
        seen = [self._at(r, rd, clock, vtol=v, **kw) for v, kw in
                (("DEPLOYED", {}), ("DEPLOYED", {}), ("RETRACTED", dict(cls="")), ("RETRACTED", {}))]
        self.assertEqual(seen, ["hidden", None, "in", "in"])
        self.assertEqual(list(r._vtol_classes), ["DRAK_Golem"])
        self._foot(r, rd, clock)
        self.assertEqual([self._at(r, rd, clock, vtol="DEPLOYED") for _ in range(2)], ["hidden", "out"])

    def test_each_change_in_a_stay_makes_its_class_the_newest(self):
        """The memory's order is by the newest change, so a second change in one stay refreshes the
        class's place (review T464-review F3, mutant X2: only a stay's first change did). Another class
        can be remembered between two changes of one stay only through a message naming it, so the test
        names one: TEST_Other, while the stay has moved (F2's path), then the Golem's second change."""
        r, rd, clock = held()
        seen = [self._at(r, rd, clock, vtol=v, **kw) for v, kw in
                (("DEPLOYED", {}), ("DEPLOYED", {}), ("RETRACTED", {}), ("RETRACTED", dict(cls="TEST_Other")))]
        self.assertEqual(seen, ["hidden", None, "in", "in"])
        self.assertEqual(list(r._vtol_classes), ["DRAK_Golem", "TEST_Other"])
        self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYING"), "moving")   # the second change
        self.assertEqual(list(r._vtol_classes), ["TEST_Other", "DRAK_Golem"])

    def test_a_vehicle_without_a_class_keeps_the_rule_of_its_seat(self):
        """Nothing to remember it by: its row once its VTOL moved since its part appeared, gone with
        the seat (the rule before TM-17). On main at 13e3713 its behavior part passes and its last
        line errors (main has no `_vtol_classes`)."""
        r, rd, clock = held()
        bare = dict(cls="", entity="TEST_Bare_1")
        seen = [self._at(r, rd, clock, vtol=v, **bare)
                for v in ("DEPLOYED", "DEPLOYED", "RETRACTING", "RETRACTED", "DEPLOYED")]
        self.assertEqual(seen, ["hidden", None, "moving", "in", "out"])
        self._foot(r, rd, clock)
        self.assertEqual([self._at(r, rd, clock, vtol="DEPLOYED", **bare) for _ in range(3)], ["hidden", None, None])
        self.assertEqual(r._vtol_classes, {})

    def test_only_a_class_shaped_name_is_remembered(self):
        """The memory's key is `_class`'s, the name the band names the ship by (review T271, F3): a name
        it refuses (65 characters; a character outside its set) is never kept, and that vehicle has
        the rule of a vehicle with no class; 64 characters of the set are kept."""
        r, rd, clock = held()
        c64 = "C" * 64
        for i, cls in enumerate(("C" * 65, "DRAK_Gölem", "DRAK Golem", "DRAK-Golem", c64)):
            ship = dict(cls=cls, entity="TEST_Shape_%d" % i)
            self._foot(r, rd, clock, seconds=1)
            self.assertEqual([self._at(r, rd, clock, vtol=v, **ship) for v in ("DEPLOYED", "DEPLOYED", "RETRACTED")],
                             ["hidden", None, "in"], cls)    # a change within the stay (TM-19)
            self._foot(r, rd, clock, seconds=1)
            want = "out" if cls == c64 else None              # main: None for c64 too
            self.assertEqual([self._at(r, rd, clock, vtol="DEPLOYED", **ship) for _ in range(2)], ["hidden", want], cls)
        self.assertEqual(list(r._vtol_classes), [c64])

    def test_the_memory_is_capped_the_oldest_out(self):
        self.assertEqual(ro.MAX_VTOL_CLASSES, 64)
        r, rd, clock = held()

        def ship(i):
            return dict(cls="TEST_Class_%d" % i, entity="TEST_Entity_%d" % i)

        def moved(i):                                         # a change within the stay (TM-19)
            self._foot(r, rd, clock, seconds=1)
            known = "TEST_Class_%d" % i in r._vtol_classes   # a class kept shows its row at once
            self.assertEqual([self._at(r, rd, clock, vtol=v, **ship(i)) for v in ("DEPLOYED", "DEPLOYED", "RETRACTED")],
                             ["hidden", "out" if known else None, "in"])

        def row(i):
            self._foot(r, rd, clock, seconds=1)
            self.assertEqual(self._at(r, rd, clock, vtol="DEPLOYED", **ship(i)), "hidden")
            return self._at(r, rd, clock, vtol="DEPLOYED", **ship(i))
        n = ro.MAX_VTOL_CLASSES
        for i in range(n):
            moved(i)
        self.assertEqual(len(r._vtol_classes), n)
        self.assertEqual(row(0), "out")                       # all 64 kept (main: None)
        self.assertEqual(row(n - 1), "out")
        moved(0)                                              # 0 moves again: the newest now
        moved(n)                                              # one more: 1, now the oldest, goes
        self.assertEqual(len(r._vtol_classes), n)
        self.assertNotIn("TEST_Class_1", r._vtol_classes)
        self.assertIsNone(row(1))                             # forgotten: as a class never seen moving
        for i in (0, 2, n - 1, n):
            self.assertEqual(row(i), "out", i)
        moved(n + 1)                                          # and the next: 2 goes
        self.assertIsNone(row(2))
        self.assertEqual(row(3), "out")

    def test_events_are_drained_and_counted(self):
        r, rd, clock = held()
        rd.events = [{"kind": "telemetry.ACTOR_ENTER_SEAT"}] * 3
        r.sample()
        self.assertEqual(rd.events, [])
        self.assertEqual(r.status()["events_seen"], 3)
        rd.events = "not a list"
        r.sample()
        self.assertEqual(r.status()["events_seen"], 3)

    def test_seat_entries_are_counted_in_the_model(self):
        """Stage M1 for M2 (review T166, finding 8): the ACTOR_ENTER_SEAT events, counted in the
        model's `seat_entries` over the object's life; the events themselves are kept nowhere."""
        def ev(name):
            return {"source": "telemetry", "kind": "telemetry." + str(name), "name": name, "t": 1.0}
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated(power=POWER_ALL, annun=lights())), 0.0
        self.assertEqual(r.sample()["seat_entries"], 0)
        v = r.version
        rd.events = [ev("ACTOR_ENTER_SEAT")]
        m = r.sample()
        self.assertEqual(m["seat_entries"], 1)
        self.assertEqual(r.version, v + 1, "a seat entry alone moves the model")
        rd.events = [ev("ACTOR_LEAVE_SEAT"), ev("ACTOR_ENTER_SEAT"), ev("ACTOR_SPAWN"), ev("ACTOR_ENTER_SEAT")]
        self.assertEqual(r.sample()["seat_entries"], 3)
        # Only the reader's own shape counts: the name, exactly.
        rd.events = [{"kind": "telemetry.ACTOR_ENTER_SEAT"}, ev("actor_enter_seat"), ev(3), "ACTOR_ENTER_SEAT",
                     None, ["ACTOR_ENTER_SEAT"], {"name": ["ACTOR_ENTER_SEAT"]}]
        self.assertEqual(r.sample()["seat_entries"], 3)
        rd.events = "ACTOR_ENTER_SEAT"                       # not a list: nothing counted
        self.assertEqual(r.sample()["seat_entries"], 3)
        self.assertEqual(r.status()["events_seen"], 12)
        # Counted while no model is handed out (the gate shut), and carried by the next model.
        r.allow(False)
        rd.events = [ev("ACTOR_ENTER_SEAT")]
        self.assertIsNone(r.sample())
        r.allow(True, port=PORT)
        self.assertEqual(r.sample()["seat_entries"], 4)
        # A stale model carries the count too.
        rd.snap, rd.age = None, 3.0
        rd.events = [ev("ACTOR_ENTER_SEAT")]
        m = r.sample()
        self.assertEqual((m["stale"], m["seat_entries"]), (True, 5))
        # Nothing of an event is in the model, the status or the board's payload.
        text = json.dumps([m, r.status()])
        self.assertNotIn("ACTOR", text)
        st = run_a_state(BOARDED)
        p = board.build(st, None, {}, st.session["last_t"] + 5, True, readouts=m)
        self.assertIsNotNone(p["readouts"])
        self.assertNotIn("seat_entries", json.dumps(p))

    def test_status_holds_no_reading_value(self):
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated(entity="ZQENTITY_Unique_778899", cls="ZQCLASS_Unique",
                                      speed=4321.0, fuel=0.4321, cm=(77, 66), vtol="RETRACTED")), 0.0
        rd.snap["readings"]["balance_auec"] = 987654321
        clock.t += 2
        r.sample()
        clock.t += 2
        m = r.sample()
        self.assertEqual(m["balance"], 987654321)
        text = json.dumps(r.status())
        for value in ("987654321", "987,654,321", "4321", "0.4321", "ZQCLASS", "ZQENTITY", "77", "66",
                      "DRAK", "Golem"):
            self.assertNotIn(value, text)
        st = r.status()
        self.assertEqual((st["allowed"], st["seat"], st["ship_shown"], st["stale"], st["version"]),
                         (True, "pilot", True, False, r.version))
        self.assertEqual((st["state"], st["port"]), ("streaming", 2942))   # the reader's own
        r.allow(False)
        r.sample()
        st = r.status()
        self.assertEqual((st["allowed"], st["seat"], st["ship_shown"]), (False, None, False))

    def test_a_real_reader_behind_a_closed_gate_reads_and_connects_nothing(self):
        with lib.TempDir() as tmp:
            exe = str(tmp / "StarCitizen.exe")
            cache = str(tmp / "data" / "telemetry" / "schema.json")
            lib.write(exe, synthetic_exe(fake.blobs()))
            calls = []
            real = proto.load_schema
            with mock.patch.object(proto, "load_schema", lambda *a, **k: (calls.append(a), real(*a, **k))[1]):
                r = ro.Readouts(exe, cache)
                self.assertIsInstance(r._reader, tm.TelemetryReader)
                # A port the log announced, with the gate closed: so the reader gets past "no port
                # announced", and only the gate check before the schema load stops it (the T048
                # review: without a port this test held whatever the gate did).
                port = fake.free_port()
                r.allow(False, port=port)
                self.assertIs(r._reader.game_running(), False)
                r.start()
                try:
                    deadline = time.monotonic() + 3
                    while r.status()["state"] != "idle" and time.monotonic() < deadline:
                        time.sleep(0.02)
                    time.sleep(0.2)
                    st = r.status()
                    self.assertEqual((st["state"], st["reason"], st["port"]), ("idle", "game not running", port))
                    self.assertEqual((st["connects"], st["refusals"], st["allowed"]), (0, 0, False))
                    self.assertEqual(calls, [])               # not even the program file
                    self.assertIsNone(r.sample())
                finally:
                    r.stop()
                    self.assertTrue(r.join(3))
            self.assertFalse(os.path.exists(cache))

    def test_the_cache_writer_is_passed_through(self):
        def writer(p, o):
            return True
        r = ro.Readouts("x.exe", "y.json", cache_write=writer)
        self.assertIs(r._reader.cache_write, writer)
        self.assertIsNone(ro.Readouts("x.exe", "y.json")._reader.cache_write)
        with lib.TempDir() as tmp:
            exe = str(tmp / "StarCitizen.exe")
            cache = str(tmp / "data" / "telemetry" / "schema.json")
            lib.write(exe, synthetic_exe(fake.blobs()))
            got = []
            schema, how = proto.load_schema(exe, cache, write=lambda p, o: got.append((p, o)) or True)
            self.assertEqual(how, "read")
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0][0], os.path.abspath(cache))
            self.assertEqual(got[0][1]["format"], proto.CACHE_FORMAT)
            self.assertEqual(proto.Schema.from_json(json.loads(json.dumps(got[0][1]["schema"]))).hash, schema.hash)
            self.assertFalse(os.path.exists(cache))           # its own write was not made
            self.assertFalse(os.path.exists(os.path.dirname(cache)))

            def boom(p, o):
                raise OSError("disk")
            for w in (boom, lambda p, o: False):
                schema2, how2 = proto.load_schema(exe, cache, write=w)
                self.assertEqual((how2, schema2.hash), ("read", schema.hash))
                self.assertFalse(os.path.exists(cache))
            self.assertEqual(proto.load_schema(exe, cache)[1], "read")   # without one: its own write
            self.assertTrue(os.path.exists(cache))
            self.assertEqual(proto.load_schema(exe, cache, write=boom)[1], "cache")


# --------------------------------------------------------------------------- 4. the recordings

def _captures():
    folder = Path(os.environ.get("SCDASH_CAPTURES") or (config.DATA_DIR / "telemetry"))
    return {p.name: p for p in folder.glob("capture-*.sctlm")} if folder.is_dir() else {}


class Replay(StandIn):
    """A reader that plays a capture back at the clock's time, as latest() would hand it out."""

    def __init__(self, path, clock):
        super().__init__()
        header, self.msgs = tm.read_capture(str(path))
        self.schema = tm.schema_of_capture(header)
        self.tname = self.schema.stream_response_type()
        self.readings = tr.Readings(self.schema, self.tname)
        self.clock = clock
        self.i = -1

    def latest(self, allow_stale=False):
        while self.i + 1 < len(self.msgs) and self.msgs[self.i + 1][0] <= self.clock.t:
            self.i += 1
        if self.i < 0:
            return None, None
        t, raw = self.msgs[self.i]
        age = self.clock.t - t
        if age > tm.STALE_S:
            return None, age
        out = self.readings.build(self.schema.decode_safe(self.tname, raw))
        out.pop("events", None)
        out.update(stale=False)
        return out, age


@unittest.skipUnless(len(_captures()) >= 2, "the user's two recordings are not here (dashboard/data/telemetry)")
class RecordingsTest(unittest.TestCase):
    """Sampled once a second, as the service will. Compares only the seat, the jump flag, the
    coupled flag and the master mode's word (stage M1): nothing else from the recordings is
    asserted on, so no value can be printed."""

    def run_capture(self, name):
        caps = _captures()
        if name not in caps:
            self.skipTest("%s is not here" % name)
        clock = Clock(0.0)
        rep = Replay(caps[name], clock)
        r = ro.Readouts(None, None, reader=rep, clock=clock)
        r.allow(True, port=PORT)
        out = {}
        end = int(rep.msgs[-1][0])
        for t in range(0, end + 1):
            clock.t = float(t)
            m = r.sample()
            snap_, _ = rep.latest()
            self.assertTrue(snap_ is None or ro.clean(snap_) is not None)     # no exception, a model
            sh = m["ship"] if m else None
            out[t] = (m["seat"] if m else None, sh["jump"] if sh else None, sh["coupled"] if sh else None,
                      sh["master"] if sh else None)
        return out

    def test_the_first_recording(self):
        out = self.run_capture("capture-20261128-013116.sctlm")
        self.assertEqual(out[10][0], "foot")
        first_pilot = min(t for t, v in out.items() if v[0] == "pilot")
        self.assertTrue(190 <= first_pilot <= 193, "the seat turned pilot at %d s" % first_pilot)
        for t, (seat, jump, _, _) in out.items():
            if 283 <= t <= 428:
                self.assertIs(jump, True, "no jump at %d s" % t)
            elif not 281 <= t <= 430:
                self.assertIsNot(jump, True, "a jump at %d s" % t)
        # The master mode (stage M1), on the capture's own clock (capdiff.txt counts from its first
        # message, 0.094 s in): not known until the shields power up at 207.75 s, SCM until the
        # quantum drive's light at 231.03 s (the shield power off at 231.20 s), NAV until 433.35 s,
        # SCM after. Sampled on whole seconds, so the 0.17 s with neither word is never sampled here.
        for t, (seat, _, _, master) in out.items():
            want = None if t <= 207 else "SCM" if t <= 231 else "NAV" if t <= 433 else "SCM"
            self.assertEqual(master, want, "the master mode at %d s" % t)

    def test_the_second_recording(self):
        out = self.run_capture("capture-20261128-020307.sctlm")
        # Its first message is at 0.02 s, so 1 s is the settle second: the ship part shows from 2 s.
        self.assertEqual(out[1], (None, None, None, None))
        # Seated in SCM from its start: the quantum drive's light OFF, the shields up.
        self.assertTrue(all(v[3] == "SCM" for t, v in out.items() if t >= 2))
        for t in range(2, 18):
            self.assertIs(out[t][2], True, "not coupled at %d s" % t)
        for t in list(range(20, 32)) + list(range(44, 51)):
            self.assertIs(out[t][2], False, "coupled at %d s" % t)
        self.assertTrue(all(v[0] == "pilot" for t, v in out.items() if t >= 2))


# --------------------------------------------------------------------------- 5. the log event

TS = "<2026-11-28T17:27:00.123Z>"
SVC = "[sc.game.telemetry.v1.GameTelemetryService]: "
REAL = TS + "    " + SVC + "127.0.0.1:2942 [Insecure]"
FIRST = '<2026-11-28T17:26:55.000Z> BackupNameAttachment=" Build(13220821) 28 Nov 26 (09 26 55)"  -- used by backup system'


def parse(lines):
    p = events.EventParser()
    p.begin(FIRST.encode())
    data = [x.encode("utf-8") for x in lines]
    offs, pos = [], 0
    for x in data:
        offs.append(pos)
        pos += len(x) + 1
    p.lines(data, offs)
    p.flush()
    return p.take()


def announced(lines):
    return [e.port for e in parse(lines) if e.kind == "stream_announced"]


class AnnouncementTest(unittest.TestCase):
    def test_the_real_line(self):
        self.assertEqual(announced([FIRST, REAL]), [2942])
        self.assertEqual(announced([FIRST, REAL + "\r"]), [2942])
        ev = next(e for e in parse([FIRST, REAL]) if e.kind == "stream_announced")
        self.assertEqual(events.event_from_dict(ev.to_dict()), ev)
        self.assertEqual(ev.to_dict()["port"], 2942)

    def test_accepted_shapes(self):
        for tail, port in (("127.0.0.1:2942", 2942), ("localhost:3000 [Insecure]", 3000),
                           ("0.0.0.0:2942 [Secure]", 2942), ("127.0.0.1:65535", 65535), ("127.0.0.1:1", 1)):
            self.assertEqual(announced([FIRST, TS + "    " + SVC + tail]), [port], tail)

    def test_refused(self):
        bad = [
            TS + "    " + SVC + "192.168.1.5:2942 [Insecure]",          # another host
            TS + "    " + SVC + "127.0.0.2:2942 [Insecure]",
            TS + "    " + SVC + "127.0.0.1:0 [Insecure]",               # port 0
            TS + "    " + SVC + "127.0.0.1:70000 [Insecure]",           # past 65535
            TS + "    " + SVC + "127.0.0.1:294299",
            TS + "    " + SVC + "127.0.0.1:2942 [Insecure] and more",   # text after the bracket
            TS + "    " + SVC + "127.0.0.1:2942 [Insecure] [Secure]",   # two bracketed words
            TS + "    " + SVC + "127.0.0.1:2942 [In secure]",
            TS + "    " + SVC + "127.0.0.1:2942 ",
            TS + "    " + SVC + "127.0.0.1:２９４２",                    # not ASCII digits
            TS + "    " + SVC + "127.0.0.1:2942 [Insecure]\n127.0.0.1:1",
            TS + " [Notice]    " + SVC + "127.0.0.1:2942 [Insecure]",   # the same text with a level part
            TS + " [Notice] " + SVC + "127.0.0.1:2942 [Insecure]",
            TS + " [Notice] <GRPC Server> " + SVC + "127.0.0.1:2942 [Insecure]",
            TS + " " + SVC + "127.0.0.1:2942 [Insecure]",               # no leading spaces
            TS + "  " + SVC + "127.0.0.1:2942 [Insecure]",
            SVC + "127.0.0.1:2942 [Insecure]",                          # no time prefix
        ]
        for line in bad:
            self.assertEqual(announced([FIRST, line]), [], line)
        # Inside a notice, and in the middle of a notice's continuation piece.
        notice = [TS + ' [Notice] <SHUDEvent_OnNotification> Added notification "Hello ' + SVC
                  + '127.0.0.1:4444 [Insecure]" [12] to queue. [Team_CoreGameplayFeatures][Missions][Comms]']
        self.assertEqual(announced([FIRST] + notice), [])
        piece = [TS + ' [Notice] <SHUDEvent_OnNotification> Added notification "Two lines',
                 TS + "  more words    " + SVC + '127.0.0.1:4444 [Insecure]" [13] to queue. [Team_x]']
        evs = parse([FIRST] + piece)
        self.assertEqual([e for e in evs if e.kind == "stream_announced"], [])
        self.assertTrue(any(e.kind != "session_start" for e in evs))      # the notice was read

    def state_of(self, lines):
        st = pipeline.LogReader("Game.log", lib.NAMES, opener=lib.MemoryLog(
            ("\n".join(lines) + "\n").encode()).opener)
        while st.poll() == "read":
            pass
        st.finish()
        return st.state

    BLOCK = [FIRST,
             "<2026-11-28T17:26:58.000Z> - Connected joystick0: MOZA AB6 FFB Base  {1002346E-0000-0000-0000-504944564944}",
             REAL,
             "<2026-11-28T17:27:30.000Z> [CSessionManager::OnClientSpawned] Spawned!",
             "<2026-11-28T17:28:00.000Z> [Notice] <Join PU> address[192.0.2.1] port[1] shard[pub_x_1] locationId[1] [Team_GameServices][GIM][Matchmaking]",
             "<2026-11-28T17:28:30.000Z> [CSessionManager::OnClientSpawned] Spawned!"]

    def test_the_state_slot(self):
        st = self.state_of(self.BLOCK)
        self.assertEqual(st.stream["port"], 2942)
        self.assertEqual(st.to_dict()["stream"], {"port": 2942, "t": "2026-11-28T17:27:00.123Z"})
        self.assertEqual(st.session["spawns"], 1)
        self.assertNotIn("stream_announced", [x["kind"] for x in st.to_dict()["feed"]])   # no feed line
        # The first one wins.
        later = TS.replace("27:00", "27:05") + "    " + SVC + "127.0.0.1:3000 [Insecure]"
        st = self.state_of(self.BLOCK[:3] + [later] + self.BLOCK[3:])
        self.assertEqual(st.stream["port"], 2942)
        # After the first spawn into the world it changes nothing.
        after = "<2026-11-28T17:29:00.000Z>    " + SVC + "127.0.0.1:3000 [Insecure]"
        st = self.state_of(self.BLOCK[:2] + self.BLOCK[3:] + [after])
        self.assertIsNone(st.stream)
        self.assertIsNone(st.to_dict()["stream"])
        st = self.state_of(self.BLOCK + [after])
        self.assertEqual(st.stream["port"], 2942)
        # A new session in the same file starts with none.
        second = FIRST.replace("09 26 55", "10 00 00").replace("17:26:55", "18:00:00")
        st = self.state_of(self.BLOCK + [second, "<2026-11-28T18:00:05.000Z> - Connected joystick0: MOZA AB6 FFB Base  {1002346E-0000-0000-0000-504944564944}"])
        self.assertIsNone(st.stream)
        self.assertIsNone(pipeline.LogReader("Game.log", lib.NAMES, opener=lib.MemoryLog(b"").opener).state.stream)

    def test_whole_and_in_random_pieces(self):
        lines = lib.sample_bytes("run_a.log").split(b"\n")
        at = next(i for i, x in enumerate(lines) if b"Connected joystick2" in x) + 1
        t = lines[at - 1][:26]
        data = b"\n".join(lines[:at] + [t + b"    " + SVC.encode() + b"127.0.0.1:2942 [Insecure]\r"] + lines[at:])
        with lib.TempDir() as tmp:
            path = tmp / "Game.log"
            lib.write(path, data)
            whole = pipeline.read_whole(path, lib.NAMES)
            want = json.dumps(whole.state.to_dict(private=True), sort_keys=True)
            self.assertEqual(whole.state.stream["port"], 2942)
            for seed, max_piece, read_piece in ((1, 9, 64), (2, 300, 1000), (3, 5000, 1 << 20)):
                got = grown(data, seed, max_piece, read_piece)
                self.assertEqual(json.dumps(got.state.to_dict(private=True), sort_keys=True), want, seed)
            self.assertEqual(grown(data, 5, 40, 100, path=tmp / "g.log").state.stream["port"], 2942)


# --------------------------------------------------------------------------- 6-9. the board

def run_a_state(upto=None, extra=()):
    """The state of samples/run_a.log read to the line holding `upto` (all of it when None),
    with `extra` lines after it."""
    lines = lib.sample_bytes("run_a.log").split(b"\n")
    if upto is not None:
        lines = lines[:next(i for i, x in enumerate(lines) if upto in x) + 1]
    data = b"\n".join(lines + [x.encode() for x in extra]) + b"\n"
    r = pipeline.LogReader("Game.log", NAMES, opener=lib.MemoryLog(data).opener)
    while r.poll() == "read":
        pass
    return r.state


SEAT_LEFT = b"releasing control token for 'DRAK_Golem_900000000014'"
BOARDED = b"Leaving Armistice Zone - Caution Advised"          # after boarding, before the seat line
LEFT_CHANNEL = ['<2026-11-27T00:05:40.000Z> [Notice] <SHUDEvent_OnNotification> Added notification '
                '"You have left the channel \'Drake Golem : Pilot_Example\'.',
                '<2026-11-27T00:05:40.000Z> : " [3] to queue. New queue size: 1, MissionId: '
                '[00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]']


def facts(state, m):
    return rules.choose(state, None, None, True, m)[1]


def ship_cell(state, m):
    p = board.build(state, None, {}, (state.session["last_t"] or 1.8e9) + 5, True, readouts=m)
    return p["strip"]["ship"]


class SeatRulesTest(unittest.TestCase):
    def test_seat_left_then_the_stream_says_pilot(self):
        st = run_a_state(SEAT_LEFT)
        self.assertIs(st.ship["seated"], False)
        self.assertIs(st.ship["aboard"], True)
        f = facts(st, None)
        self.assertEqual((f.on_foot, f.ship_job), (True, None))                # the log alone
        self.assertEqual(ship_cell(st, None), {"icon": "walk", "text": "On foot"})
        f = facts(st, model("pilot"))
        self.assertEqual((f.on_foot, f.ship_job, f.seat), (False, "mining", "pilot"))   # the job back
        self.assertEqual(ship_cell(st, model("pilot")), {"icon": "ship", "text": "Drake Golem"})
        self.assertEqual(facts(st, model("pilot", cls="drak_golem")).ship_job, "mining")   # case
        f = facts(st, model("seat"))                                            # a turret, a crew seat
        self.assertEqual((f.on_foot, f.ship_job), (False, "mining"))
        p = board.build(st, None, {}, st.session["last_t"] + 5, True, readouts=model("pilot"))
        self.assertEqual((p["view"]["rule"], p["view"]["name"]), ("ship", "mining"))
        # A stale model keeps its seat (stage 6b-A2; it was the log's answer before): the job
        # back, as with a fresh one. StaleSeatTest has the rest.
        f = facts(st, model("pilot", stale=True))
        self.assertEqual((f.on_foot, f.ship_job, f.seat), (False, "mining", "pilot"))
        self.assertEqual(ship_cell(st, model("pilot", stale=True)), {"icon": "ship", "text": "Drake Golem"})
        # A model with no seat: the log's answer.
        self.assertEqual(facts(st, model(None)).on_foot, True)
        for junk in ("x", 5, [], {"seat": "captain"}, {"seat": ["pilot"]}):
            self.assertEqual((facts(st, junk).on_foot, facts(st, junk).seat), (True, None), junk)

    def test_foot_while_the_log_says_boarded(self):
        st = run_a_state(BOARDED)
        self.assertIsNone(st.ship["seated"])
        self.assertEqual(facts(st, None).ship_job, "mining")
        self.assertEqual(ship_cell(st, None)["text"], "Drake Golem")
        f = facts(st, model("foot"))
        self.assertEqual((f.on_foot, f.ship_job), (True, None))
        self.assertEqual(ship_cell(st, model("foot")), {"icon": "walk", "text": "On foot"})
        self.assertIsNone(facts(st, model("foot", stale=True)).ship_job)    # stale: still on foot (6b-A2)

    def test_another_ship_class(self):
        other = "AEGS_Avenger_Titan"
        name = (lib_ref().ship(other) or {}).get("name") or ship_class(other)
        self.assertNotIn("Golem", name)
        # The log still holds the Golem's channel: the rules keep today's answer (seated in it).
        st = run_a_state(BOARDED)
        self.assertEqual(facts(st, model("pilot", cls=other)).ship_job, facts(st, None).ship_job)
        self.assertEqual(ship_cell(st, model("pilot", cls=other)), {"icon": "ship", "text": name})
        # The Golem's channel left: today's answer (not seated), and the stream's ship on the strip.
        st = run_a_state(SEAT_LEFT, LEFT_CHANNEL)
        self.assertIs(st.ship["aboard"], False)
        today = facts(st, None)
        f = facts(st, model("pilot", cls=other))
        self.assertEqual((f.on_foot, f.ship_job), (today.on_foot, today.ship_job))
        self.assertEqual((f.on_foot, f.ship_job), (True, None))
        self.assertEqual(ship_cell(st, model("pilot", cls=other)), {"icon": "ship", "text": name})
        # The same class as the log's ship, after its channel was left: back in the seat.
        f = facts(st, model("pilot"))
        self.assertEqual((f.on_foot, f.ship_job), (False, "mining"))
        # No usable class: never the log's ship for the rules; the log's name on the strip.
        f = facts(st, model("pilot", cls=None))
        self.assertEqual((f.on_foot, f.ship_job), (True, None))
        self.assertEqual(ship_cell(st, model("pilot", cls=None))["text"], views.SEAT_SHIP_WORD)
        self.assertEqual(ship_cell(State_empty(), model("pilot", cls="DRAK_Golem"))["text"],
                         (lib_ref().ship("DRAK_Golem") or {}).get("name") or ship_class("DRAK_Golem"))

    def test_the_class_shape_is_checked_twice_the_same_way(self):
        self.assertEqual((rules.CLASS_SHAPE.pattern, rules.CLASS_SHAPE.flags),
                         (ro.CLASS_RE.pattern, ro.CLASS_RE.flags))
        st = run_a_state(SEAT_LEFT, LEFT_CHANNEL)              # the log: not aboard any more
        self.assertEqual(facts(st, model("pilot")).ship_job, "mining")   # the class fits: back in
        for cls in ("DRAK Golem", "<b>", "A" * 65, "", 5, ["DRAK_Golem"]):
            f = facts(st, model("pilot", cls=cls))
            self.assertIsNone(f.stream_class, cls)
            self.assertEqual((f.on_foot, f.ship_job), (True, None))

    def test_same_ship(self):
        sh = {"class": "DRAK_Golem", "name": "Drake Golem"}
        self.assertTrue(rules.same_ship(sh, "DRAK_Golem"))
        self.assertTrue(rules.same_ship(sh, "drak_golem"))
        self.assertTrue(rules.same_ship({"class": None, "name": "Drake Golem"}, "DRAK_Golem"))
        self.assertFalse(rules.same_ship({"class": None, "name": "Drake Golem"}, "DRAK_Golem_OX"))
        self.assertFalse(rules.same_ship(sh, "AEGS_Avenger_Titan"))
        for cls in (None, "", 5):
            self.assertFalse(rules.same_ship(sh, cls))
        self.assertFalse(rules.same_ship({"class": None, "name": None}, "DRAK_Golem"))
        self.assertFalse(rules.same_ship(None, "DRAK_Golem"))


def lib_ref():
    from scdash import refdata
    return refdata.shared()


def State_empty():
    from scdash.state import State
    st = State(NAMES)
    st.reset("s")
    st.session["game"] = "in_game"
    return st


class PickTest(unittest.TestCase):
    def test_a_pick_made_with_the_model_is_kept_with_it(self):
        st = run_a_state(SEAT_LEFT)
        now = st.session["last_t"] + 5
        m = model("pilot")
        pk = board.pick(st, None, "cargo", True, now, readouts=m)
        p = board.build(st, None, {"view": pk}, now, True, readouts=m)
        self.assertEqual((p["view"]["name"], p["view"]["picked"], p["view"]["pick_dropped"]),
                         ("cargo", True, False))
        self.assertEqual(p["view"]["rule"], "ship")
        # The same pick under another model is another context: dropped.
        p = board.build(st, None, {"view": pk}, now, True, readouts=None)
        self.assertIs(p["view"]["pick_dropped"], True)
        pk = board.pick(st, None, "cargo", True, now)
        self.assertIs(board.build(st, None, {"view": pk}, now, True)["view"]["picked"], True)
        self.assertEqual(rules.pick(st, None, "cargo", True, None, m)["context"],
                         rules.choose(st, None, None, True, m)[0]["context"])


class StateUntouchedTest(unittest.TestCase):
    def test_a_thousand_builds_change_nothing(self):
        st = run_a_state()
        before = json.dumps(st.to_dict(private=True), sort_keys=True)
        sb = json.dumps(summary.build_summary(st, complete=True, last_line_t=st.session["last_t"]), sort_keys=True)
        rnd = random.Random(7)
        now = st.session["last_t"] + 5
        for i in range(1000):
            m = model(rnd.choice(["pilot", "seat", "foot", None]), cls=rnd.choice(["DRAK_Golem", "AEGS_Avenger_Titan", None]),
                      stale=rnd.random() < 0.2, speed=rnd.randint(0, 2000), fuel=rnd.random(),
                      balance=rnd.randint(0, 10 ** 9))
            p = board.build(st, None, {}, now + i, True, readouts=m if i % 7 else None)
            self.assertEqual(p["problems"], [])
        self.assertEqual(json.dumps(st.to_dict(private=True), sort_keys=True), before)
        self.assertEqual(json.dumps(summary.build_summary(st, complete=True, last_line_t=st.session["last_t"]),
                                    sort_keys=True), sb)
        self.assertNotIn("readouts", before)
        self.assertNotIn(str(BALANCE), before + sb)


class PayloadTest(unittest.TestCase):
    def payload(self, m, state=None, user=None):
        st = state or run_a_state(BOARDED)
        return board.build(st, None, user or {}, st.session["last_t"] + 5, True, readouts=m)

    def ro_of(self, m, state=None):
        return self.payload(m, state)["readouts"]

    def test_the_example(self):
        self.assertEqual(self.ro_of(model("pilot")), {
            "stale": False, "verified": False, "balance": "4,321,987",
            "ship": {"fuel": {"text": "99%", "fill": 0.9964, "tone": None},
                     "qt_fuel": None,
                     "speed": {"text": "187", "unit": "m/s"},
                     "gear": {"text": "Up", "tone": None},
                     "vtol": None,
                     "flight": {"text": "Coupled", "tone": None},
                     "lights": {"text": "On", "tone": None},
                     "lamp": {"text": "Off", "tone": None},
                     "mode": {"text": "SCM", "master": "SCM", "operator": None},
                     "power": [{"label": "Main", "on": True}, {"label": "Wpn", "on": True},
                               {"label": "Thr", "on": True}, {"label": "Shd", "on": False}],
                     "decoys": "48", "noise": "5"}})

    def test_the_mode(self):
        """Stage M1: `ship.mode`, always an object; its text a fixed word of views.MASTER_WORDS,
        never the model's value; `operator` null until stage M2."""
        def mode(master):
            return self.ro_of(model("pilot", master=master))["ship"]["mode"]
        self.assertEqual(mode("SCM"), {"text": "SCM", "master": "SCM", "operator": None})
        self.assertEqual(mode("NAV"), {"text": "NAV", "master": "NAV", "operator": None})
        self.assertEqual(mode("STEALTH"), {"text": "STEALTH", "master": "STEALTH", "operator": None})   # stage B2
        for v in (None, "NAVIGATION", "stealth", "scm", "SCM ", "", 1, True, ["SCM"], {"SCM": 1}):
            self.assertEqual(mode(v), {"text": None, "master": None, "operator": None}, repr(v))
        self.assertEqual(self.ro_of(model("seat", master="NAV"))["ship"]["mode"]["text"], "NAV")
        self.assertIsNone(self.ro_of(model("foot"))["ship"])          # no ship part, no mode
        self.assertEqual(self.ro_of(model("pilot", stale=True, master="NAV"))["ship"]["mode"]["text"], "NAV")
        sh = dict(model("pilot"))
        sh["ship"] = {k: v for k, v in sh["ship"].items() if k != "master"}
        self.assertEqual(self.ro_of(sh)["ship"]["mode"], {"text": None, "master": None, "operator": None})
        # The text is the table's own string object, not the model's.
        word = "".join(["S", "C", "M"])
        self.assertIsNot(word, views.MASTER_WORDS["SCM"])
        self.assertIs(views._mode(word)["text"], views.MASTER_WORDS["SCM"])
        self.assertIs(views._mode(word)["master"], views.MASTER_WORDS["SCM"])
        # From the stream to the page: the readings' rule, then the words.
        s = snap(seated(power=("powerplants", "engines"), annun=lights(qdrv="NOMINAL")))
        self.assertEqual(self.ro_of(ro.clean(s))["ship"]["mode"]["text"], "NAV")

    def test_no_mode_in_a_ground_vehicle(self):
        """Review T169, finding 1: a class the ships table calls a ground vehicle has no master mode,
        whatever the rule says; read as the strip reads the table. A class it does not know keeps
        the rule."""
        table = json.loads((Path(views.__file__).resolve().parent.parent / "reference" / "ships.json")
                           .read_text(encoding="utf-8"))["ships"]
        ground = sorted(c for c, v in table.items() if v.get("kind") == views.GROUND_KIND)
        self.assertIn("RSI_Ursa_Medivac", ground)                    # the fleet's Ursa
        self.assertGreater(len(ground), 10)
        none = {"text": None, "master": None, "operator": None}
        for cls in ground + ["rsi_ursa_medivac", "RSI_URSA_ROVER"]:  # the table's lookup ignores case
            for master in ("SCM", "NAV"):
                with self.subTest(cls=cls, master=master):
                    self.assertEqual(self.ro_of(model("pilot", cls=cls, master=master))["ship"]["mode"], none)
        self.assertEqual(self.ro_of(model("seat", cls="RSI_Ursa_Medivac"))["ship"]["mode"], none)
        for cls in ("DRAK_Golem", "ANVL_Liberator", "RSI_Ursa_Medivac_X9", "TEST_Unknown_Rover_1", None):
            with self.subTest(cls=cls):
                self.assertEqual(self.ro_of(model("pilot", cls=cls, master="NAV"))["ship"]["mode"]["text"], "NAV")
        # Only the mode goes: the rest of the band is drawn in a ground vehicle as before.
        sh = self.ro_of(model("pilot", cls="RSI_Ursa_Medivac"))["ship"]
        self.assertEqual(sh["gear"], {"text": "Up", "tone": None})
        self.assertEqual(sh["speed"], {"text": "187", "unit": "m/s"})

    def test_every_row(self):
        def sh(**kw):
            return self.ro_of(model("pilot", **kw))["ship"]
        self.assertEqual(self.ro_of(model("foot"))["ship"], None)
        self.assertEqual(self.ro_of(model("foot"))["balance"], "4,321,987")
        self.assertIsNone(self.ro_of(model("foot", balance=None))["balance"])
        self.assertIsNone(self.ro_of(None))
        self.assertIsNone(self.payload(None)["readouts"])
        self.assertIs(self.ro_of(model("pilot", stale=True))["stale"], True)
        # `verified` is the view's (ShownSetTest): a model's own key is not read
        self.assertIs(self.ro_of(dict(model("pilot"), verified=True))["verified"], False)
        with mock.patch.object(tr, "VERIFIED", frozenset(ro.USED)):
            self.assertIs(self.ro_of(model("pilot"))["verified"], True)
        self.assertEqual(self.ro_of(model("foot", balance=0))["balance"], "0")
        # fuel
        for fuel, text, tone in ((1.0, "100%", None), (0.9964, "99%", None), (0.2, "20%", None),
                                 (0.1999, "19%", "warn"), (0.10, "10%", "warn"), (0.0999, "9%", "bad"),
                                 (0.29, "29%", None), (0.57, "57%", None), (0.004, "1%", "bad"),
                                 (0.0001, "1%", "bad"), (0.0, "0%", "bad")):
            self.assertEqual(sh(fuel=fuel)["fuel"], {"text": text, "fill": fuel, "tone": tone}, fuel)
        self.assertEqual(sh(fuel=None)["fuel"], {"text": None, "fill": 0, "tone": None})
        self.assertEqual(sh(fuel=1.5)["fuel"], {"text": None, "fill": 0, "tone": None})
        # speed
        self.assertEqual(sh(speed=12345)["speed"], {"text": "12,345", "unit": "m/s"})
        self.assertEqual(sh(speed=0)["speed"], {"text": "0", "unit": "m/s"})
        self.assertEqual(sh(speed=None)["speed"], {"text": None, "unit": "m/s"})
        self.assertEqual(sh(speed=345, jump=True)["speed"], {"text": None, "unit": "m/s"})
        # gear and vtol
        for v, words in (("up", ("Up", None)), ("down", ("Down", None)), ("moving", ("Moving", "warn"))):
            self.assertEqual(sh(gear=v)["gear"], {"text": words[0], "tone": words[1]})
        for v, words in (("in", ("In", None)), ("out", ("Out", None)), ("moving", ("Moving", "warn"))):
            self.assertEqual(sh(vtol=v)["vtol"], {"text": words[0], "tone": words[1]})
        self.assertIsNone(sh(gear=None)["gear"])
        self.assertIsNone(sh(vtol=None)["vtol"])
        # flight
        self.assertEqual(sh(coupled=False)["flight"], {"text": "Decoupled", "tone": "warn"})
        self.assertIsNone(sh(coupled=None)["flight"])
        # lights and LAMP: "On" / "Off" with no tone, a bool only
        for k in ("lights", "lamp"):
            self.assertEqual(sh(**{k: True})[k], {"text": "On", "tone": None}, k)
            self.assertEqual(sh(**{k: False})[k], {"text": "Off", "tone": None}, k)
            for v in (None, 1, 0, "On", "true", [True]):
                self.assertIsNone(sh(**{k: v})[k], (k, v))
        # the quantum fuel: none unless above 0, then the hydrogen fuel's form (never "0%")
        for qt in (None, 0, 0.0, -0.1, float("nan"), True, "0.42", [0.42]):
            self.assertIsNone(sh(qt_fuel=qt)["qt_fuel"], repr(qt))
        for qt, text, tone in ((0.42, "42%", None), (1.0, "100%", None), (0.15, "15%", "warn"),
                               (0.08, "8%", "bad"), (0.0001, "1%", "bad")):
            self.assertEqual(sh(qt_fuel=qt)["qt_fuel"], {"text": text, "fill": qt, "tone": tone}, qt)
        self.assertEqual(sh(qt_fuel=1.5)["qt_fuel"], {"text": None, "fill": 0, "tone": None}, "out of range: a dash")
        # power: always four, a missing flag reads off
        self.assertEqual(sh(power={})["power"], [{"label": x, "on": False} for x in ("Main", "Wpn", "Thr", "Shd")])
        self.assertEqual(sh(power=None)["power"], [{"label": x, "on": False} for x in ("Main", "Wpn", "Thr", "Shd")])
        # counts
        self.assertEqual((sh(decoys=None)["decoys"], sh(noise=None)["noise"]), (None, None))
        self.assertEqual(sh(decoys=0)["decoys"], "0")

    def test_only_its_own_words(self):
        allowed = {"m/s", "Up", "Down", "Moving", "In", "Out", "Coupled", "Decoupled", "On", "Off", "Main",
                   "Wpn", "Thr", "Shd", "warn", "bad", "SCM", "NAV", "STEALTH"}
        import re
        figure = re.compile(r"\d{1,3}(,\d{3})*%?")
        rnd = random.Random(3)
        for _ in range(200):
            m = model(rnd.choice(["pilot", "seat", "foot"]), cls=rnd.choice(["DRAK_Golem", None]),
                      speed=rnd.randint(0, 10 ** 6), fuel=rnd.random(), gear=rnd.choice(["up", "down", "moving", None]),
                      vtol=rnd.choice(["in", "out", "moving", None]), coupled=rnd.choice([True, False, None]),
                      qt_fuel=rnd.choice([None, rnd.random()]), lights=rnd.choice([True, False, None]),
                      lamp=rnd.choice([True, False, None]),
                      master=rnd.choice(["SCM", "NAV", None, "NAVIGATION", "STEALTH"]),
                      decoys=rnd.randint(0, 9999), balance=rnd.randint(0, 10 ** 15))
            block = self.ro_of(m)
            for s in _strings(block):
                self.assertTrue(s in allowed or figure.fullmatch(s), s)

    def test_text_from_a_model_never_reaches_the_page(self):
        evil = "<img src=x onerror=alert(1)>‮Someone_Else"
        m = model("pilot", gear=evil, vtol=evil, coupled=evil, decoys=evil, fuel=evil, speed=evil,
                  balance=evil, power={"main": evil}, cls=evil, qt_fuel=evil, lights=evil, lamp=evil,
                  master=evil)
        text = json.dumps(self.payload(m))
        self.assertNotIn("img", text)
        self.assertNotIn("Someone_Else", text)

    def test_survives_the_scrubber_and_the_clip(self):
        st = run_a_state(BOARDED)
        m = model("pilot", speed=123456789, balance=999999999999999)
        rules_f = rules.choose(st, None, None, True, m)[1]
        ctx = views.Ctx(st, None, rules_f, st.session["last_t"] + 5)
        self.assertEqual(self.payload(m, st)["readouts"], views.readouts(ctx))
        self.assertEqual(self.payload(m, st)["readouts"]["balance"], "999,999,999,999,999")

    def test_a_failing_part_is_named(self):
        with mock.patch.object(views, "readouts", side_effect=KeyError("x")):
            p = self.payload(model("pilot"))
        self.assertIsNone(p["readouts"])
        self.assertIn("readouts: KeyError", p["problems"])
        with mock.patch.object(board, "_build", side_effect=KeyError("x")):
            p = self.payload(model("pilot"))
        self.assertIsNone(p["readouts"])
        self.assertIn("build: KeyError", p["problems"])

    def test_combat_figures(self):
        st = run_a_state(BOARDED)
        now = st.session["last_t"] + 5

        def combat(m):
            pk = board.pick(st, None, "combat", True, now, readouts=m)
            p = board.build(st, None, {"view": pk}, now, True, readouts=m)
            self.assertEqual(p["model"]["view"], "combat")
            return p["model"]["telemetry"]
        self.assertEqual(combat(model("pilot", decoys=31, noise=4)), {"decoys": "31", "noise": "4"})
        self.assertEqual(combat(model("pilot", decoys=None, noise=4)), {"decoys": None, "noise": "4"})
        self.assertIsNone(combat(model("pilot", stale=True)))
        self.assertIsNone(combat(model("foot")))
        self.assertIsNone(combat(None))
        self.assertIsNone(combat(model(None)))


GUN = {"operator": "GUN", "laser": None}


class ModeCellTest(unittest.TestCase):
    """Stage M3: the MODE cell's words (the design's wording table), from the
    model's master mode and stage M2's operator mode (`rig`, operatormode.Tracker's model)."""

    def mode(self, master="SCM", rig=None, cls="DRAK_Golem", seat="pilot"):
        st = run_a_state(BOARDED)
        p = board.build(st, None, {}, st.session["last_t"] + 5, True,
                        readouts=model(seat, cls=cls, master=master), rig=rig)
        return p["readouts"]["ship"]["mode"]

    def test_every_row_of_the_table(self):
        def op(o, laser=None):
            return {"operator": o, "laser": laser}
        rows = [("SCM", op("GUN"), "SCM/GUN", "SCM", "GUN"), ("SCM", op("MSL"), "SCM/MSL", "SCM", "MSL"),
                ("SCM", op("SCN"), "SCM/SCN", "SCM", "SCN"), ("NAV", op("GUN"), "NAV/GUN", "NAV", "GUN"),
                ("NAV", op("MSL"), "NAV/MSL", "NAV", "MSL"), ("NAV", op("SCN"), "NAV/SCN", "NAV", "SCN"),
                # Mining and Salvage stand alone, the master left out (the user's examples)
                ("SCM", op("MINE"), "MINING", None, "MINING"), ("NAV", op("MINE"), "MINING", None, "MINING"),
                (None, op("MINE"), "MINING", None, "MINING"),
                ("SCM", op("SALV"), "SALVAGE", None, "SALVAGE"), (None, op("SALV"), "SALVAGE", None, "SALVAGE"),
                # the master alone: after a seat change, before a press (or the rig not read)
                ("SCM", None, "SCM", "SCM", None), ("NAV", op(None), "NAV", "NAV", None),
                # the operator alone: not flight ready
                (None, op("GUN"), "GUN", None, "GUN"), (None, op("MSL"), "MSL", None, "MSL"),
                (None, op("SCN"), "SCN", None, "SCN"),
                # neither
                (None, None, None, None, None), (None, op(None), None, None, None)]
        for master, rig, text, m, o in rows:
            with self.subTest(master=master, rig=rig):
                self.assertEqual(self.mode(master, rig), {"text": text, "master": m, "operator": o})

    def test_mining_is_mining_until_the_laser_is_tracked(self):
        """Q7: MINING while operatormode.LASER_TRACKING is False, whatever laser the model carries;
        FRACTURE or EXTRACT only once it is True."""
        self.assertIs(operatormode.LASER_TRACKING, False, "shipped off until the user's report")
        for laser in ("FRACTURE", "EXTRACT", None, "fracture", 1):
            self.assertEqual(self.mode("SCM", {"operator": "MINE", "laser": laser})["text"], "MINING", laser)
        with mock.patch.object(operatormode, "LASER_TRACKING", True):
            for laser, text in (("FRACTURE", "FRACTURE"), ("EXTRACT", "EXTRACT"), (None, "MINING"),
                                ("fracture", "MINING"), ("FRACTURE ", "MINING"), (1, "MINING")):
                with self.subTest(laser=laser):
                    self.assertEqual(self.mode("NAV", {"operator": "MINE", "laser": laser}),
                                     {"text": text, "master": None, "operator": text})
            self.assertEqual(self.mode("SCM", {"operator": "GUN", "laser": "FRACTURE"})["text"], "SCM/GUN",
                             "a laser word only in Mining")
        with mock.patch.object(operatormode, "LASER_TRACKING", 1):
            self.assertEqual(self.mode("SCM", {"operator": "MINE", "laser": "EXTRACT"})["text"], "MINING")

    def test_a_ground_vehicle_keeps_the_operator_alone(self):
        self.assertEqual(self.mode("SCM", GUN, cls="RSI_Ursa_Medivac"), {"text": "GUN", "master": None, "operator": "GUN"})
        self.assertEqual(self.mode("SCM", None, cls="RSI_Ursa_Medivac"), {"text": None, "master": None, "operator": None})

    def test_only_fixed_words(self):
        """No text the rig's model or the stream carried is ever the cell's: hostile operator and
        laser values give the master alone (or nothing), and every text is one of views' own strings."""
        own = set(views.MASTER_WORDS.values()) | set(views.OPERATOR_WORDS.values()) | set(views.LASER_WORDS.values()) \
            | set(views.MODE_WORDS.values())
        evil = "<img src=x onerror=alert(1)>‮Someone_Else"
        for rig in ({"operator": evil}, {"operator": "gun"}, {"operator": "GUN "}, {"operator": ["GUN"]},
                    {"operator": {"GUN": 1}}, {"operator": 1}, {"operator": True}, {"operator": "MINE", "laser": evil},
                    "GUN", ["GUN"], 7, {"laser": "FRACTURE"}):
            for master in ("SCM", None):
                with self.subTest(rig=rig, master=master):
                    got = self.mode(master, rig)
                    want = {"text": "MINING", "master": None, "operator": "MINING"} if isinstance(rig, dict) and rig.get("operator") == "MINE" \
                        else {"text": master, "master": master, "operator": None}
                    self.assertEqual(got, want)
        with mock.patch.object(operatormode, "LASER_TRACKING", True):
            self.assertEqual(self.mode("SCM", {"operator": "MINE", "laser": evil})["text"], "MINING")
        rnd = random.Random(5)
        for _ in range(300):
            rig = rnd.choice([None, {"operator": rnd.choice([None, "GUN", "MSL", "SCN", "MINE", "SALV", "X"]),
                                     "laser": rnd.choice([None, "FRACTURE", "EXTRACT", "X"])}])
            with mock.patch.object(operatormode, "LASER_TRACKING", rnd.choice([True, False])):
                got = self.mode(rnd.choice(["SCM", "NAV", None, "STEALTH"]), rig)
            for v in got.values():
                self.assertTrue(v is None or v in own, v)
        # each text is the table's own string object, not one the model carried
        word = "".join(["G", "U", "N"])
        got = views._mode("SCM", {"operator": word})
        self.assertIs(got["text"], views.MODE_WORDS[("SCM", "GUN")])
        self.assertIs(got["operator"], views.OPERATOR_WORDS["GUN"])
        self.assertIs(views._mode(None, {"operator": word})["text"], views.OPERATOR_WORDS["GUN"])
        self.assertTrue(all(len(w) <= 24 for w in own), "every word within the page's RO_WORD_MAX")

    def test_the_context_has_no_rig_by_default(self):
        st = run_a_state(BOARDED)
        ctx = views.Ctx(st, None, rules.choose(st, None, None, True, model("pilot"))[1], st.session["last_t"] + 5)
        self.assertIsNone(ctx.rig)
        self.assertEqual(views.readouts(ctx)["ship"]["mode"]["text"], "SCM")


class ShownSetTest(unittest.TestCase):
    """Stage M3: the key ring follows what the band shows (the design's table): the
    names `readouts.shown` gives for the model as `views.readouts` draws it, and `verified` over
    them. Each test reads the shown set the way the payload's `verified` is made, through a spy
    on readouts.verified."""

    BASE = set(ro.BAND) | {"balance_auec", "speed_mps"}

    def read(self, m, rig=None, cls=None):
        """(block, the shown set, whether the operator part counted) for one model."""
        if cls is not None and isinstance(m, dict) and m.get("ship"):
            m = dict(m, ship=dict(m["ship"], **{"class": cls}))
        got = []
        real = ro.verified

        def spy(names, operator=False):
            got.append((tuple(names), operator))
            return real(names, operator)
        st = run_a_state(BOARDED)
        with mock.patch.object(ro, "verified", spy):
            p = board.build(st, None, {}, st.session["last_t"] + 5, True, readouts=m, rig=rig)
        if not got:
            return p["readouts"], None, None
        names, op = got[-1]
        self.assertEqual(len(names), len(set(names)), "each name once")
        self.assertEqual(list(names), [n for n in ro.USED if n in names], "in USED's order")
        return p["readouts"], set(names), op

    def test_no_ship(self):
        for m in (model("foot"), model("foot", balance=None), model(None), dict(model("pilot"), ship=None)):
            block, names, op = self.read(m)
            self.assertEqual((names, op), (set(), False), "no band, no ring: nothing counted")
            self.assertIs(block["verified"], True)
        self.assertEqual(self.read(None)[0], None)

    def test_seated_plain(self):
        block, names, op = self.read(model("pilot", master=None))
        self.assertEqual(names, self.BASE)
        self.assertIs(op, False)
        self.assertIn("power_powerplants", names, "MAIN is a lamp the band always draws")
        for n in ro.NEVER_SHOWN:
            self.assertNotIn(n, names)
        self.assertEqual(self.read(model("seat", master=None))[1], self.BASE, "any seat of a ship")
        self.assertEqual(self.read(model("pilot", master=None, balance=None))[1], self.BASE - {"balance_auec"},
                         "the balance only while it is drawn")
        # a value the band draws as a dash still counts: its cell is drawn
        self.assertEqual(self.read(model("pilot", master=None, fuel=None, gear=None, coupled=None, decoys=None,
                                         speed=None, lights=None, lamp=None, power=None))[1], self.BASE)

    def test_qt_only_while_its_row_is_drawn(self):
        self.assertIn("fuel_quantum_frac", self.read(model("pilot", master=None, qt_fuel=0.42))[1])
        self.assertIn("fuel_quantum_frac", self.read(model("pilot", master=None, qt_fuel=1.5))[1],
                      "an out-of-range value is a row with a dash: drawn")
        for qt in (None, 0, 0.0, -0.1, "0.42", True):
            with self.subTest(qt=qt):
                block, names, _ = self.read(model("pilot", master=None, qt_fuel=qt))
                self.assertIsNone(block["ship"]["qt_fuel"])
                self.assertNotIn("fuel_quantum_frac", names, "QT never holds the ring while its row is hidden")
        # from the stream: 4.10 sends no quantum fuel (or 0): never counted
        for qt in (None, 0.0):
            m = ro.clean(snap(seated(fuel=0.9, power=POWER_ALL, qt=qt)))
            self.assertNotIn("fuel_quantum_frac", self.read(m)[1])
        self.assertIn("fuel_quantum_frac", self.read(ro.clean(snap(seated(fuel=0.9, power=POWER_ALL, qt=0.5))))[1])

    def test_the_jump_rule_only_in_a_jump(self):
        rule = set(ro.JUMP_RULE)
        self.assertEqual(rule, {"speed_limiter", "esp", "warn_qdrv", "power_engines", "power_shield_generators",
                                "power_shield_emitters"})
        # T761: the drive's mark reads ESP and G-safe, and its readings count with the rule's
        self.assertEqual(ro.JUMP_MARK, ("esp", "g_safe"))
        rule |= set(ro.JUMP_MARK)
        # in a jump, and while not known (None: `views` draws the dash for both), the rule's readings
        for jump in (True, None):
            names = self.read(model("pilot", master=None, jump=jump, speed=None))[1]
            self.assertEqual(names, (self.BASE - {"speed_mps"}) | rule, "the dash comes from them (%s)" % jump)
        names = self.read(model("pilot", master=None, jump=False))[1]
        self.assertFalse(names & {"speed_limiter", "esp", "warn_qdrv", "g_safe"})
        self.assertIn("speed_mps", names)
        # from the stream (T292's rule: the pair, the quantum light lit, the engines on, the shields off)
        nav = ("powerplants", "engines", "weapons")
        m = ro.clean(snap(seated(speed=204.0, limiter=True, esp=False, power=nav, annun=lights(qdrv="NOMINAL"))))
        self.assertIs(m["ship"]["jump"], True)
        self.assertTrue(rule <= self.read(m)[1])
        self.assertNotIn("speed_mps", self.read(m)[1])
        m = ro.clean(snap(seated(speed=204.0, limiter=True, esp=True, power=nav, annun=lights(qdrv="NOMINAL"))))
        self.assertFalse(self.read(m)[1] & {"speed_limiter", "esp", "warn_qdrv"}, "the limiter alone is no jump")
        m = ro.clean(snap(seated(speed=204.0, limiter=True, esp=False, power=POWER_ALL, annun=lights())))
        self.assertIs(m["ship"]["jump"], False, "the old pair in SCM: no jump")
        self.assertIn("speed_mps", self.read(m)[1])

    def test_vtol_only_while_its_row_is_drawn(self):
        for v in ("in", "out", "moving"):
            self.assertIn("vtol", self.read(model("pilot", master=None, vtol=v))[1])
        for v in (None, "In", 1):
            with self.subTest(vtol=v):
                block, names, _ = self.read(model("pilot", master=None, vtol=v))
                self.assertIsNone(block["ship"]["vtol"])
                self.assertNotIn("vtol", names)
        # from the stream: the VTOL state is shown only once it has moved (vtol_ok)
        s = snap(seated(vtol="RETRACTED", power=POWER_ALL))
        self.assertNotIn("vtol", self.read(ro.clean(s))[1])
        self.assertIn("vtol", self.read(ro.clean(s, vtol_ok=True))[1])

    def test_the_mode_with_and_without_each_part(self):
        rule = set(ro.MASTER_RULE)
        # master drawn, the rule checked in a ship (T209, the user's flight of 2026-12-03): its word
        # counts as checked and adds no reading; the rule's readings that Pwr draws stay in BASE
        self.assertIs(ro.MASTER_RULE_CHECKED, True)
        block, names, op = self.read(model("pilot", master="SCM"))
        self.assertEqual((names, op), (self.BASE, False))
        self.assertEqual(self.read(model("pilot", master="NAV"))[1], self.BASE)
        self.assertTrue(rule - {"warn_qdrv"} <= self.BASE, "every rule reading but the light is a lamp of Pwr")
        # the rule not checked (as from stage M3 to T209): what the rule reads
        with mock.patch.object(ro, "MASTER_RULE_CHECKED", False):
            self.assertEqual(self.read(model("pilot", master="SCM"))[1:], (self.BASE | rule, False))
            self.assertEqual(self.read(model("pilot", master="NAV"))[1], self.BASE | rule)
        # 5.0's own reading decided: that name alone, whether or not the rule is checked
        for checked in (True, False):
            with mock.patch.object(ro, "MASTER_RULE_CHECKED", checked):
                names = self.read(model("pilot", master="NAV", master_field=True))[1]
                self.assertEqual(names, self.BASE | {"master_mode"}, checked)
                self.assertNotIn("warn_qdrv", names)
        # no master word: none of the master part (MAIN and the shield and engine lamps stay: Pwr)
        for kw in (dict(master=None), dict(master=None, master_field=True), dict(master="STEALTH")):
            self.assertEqual(self.read(model("pilot", **kw))[1], self.BASE, kw)
        # a ground vehicle: the model still carries the rule's word, the view draws none (review T169)
        block, names, _ = self.read(model("pilot", master="SCM"), cls="RSI_Ursa_Medivac")
        self.assertIsNone(block["ship"]["mode"]["master"])
        self.assertEqual(names, self.BASE, "the master part from the view's word, never the model's")
        # the operator part drawn: the rig's own check counts
        block, names, op = self.read(model("pilot", master="SCM"), rig=GUN)
        self.assertEqual((names, op), (self.BASE, True))
        with mock.patch.object(ro, "MASTER_RULE_CHECKED", False):
            self.assertEqual(self.read(model("pilot", master="SCM"), rig=GUN)[1:], (self.BASE | rule, True))
        self.assertEqual(self.read(model("pilot", master=None), rig=GUN)[1:], (self.BASE, True))
        # Mining and Salvage leave the master out: its readings are not counted then
        for checked in (True, False):
            with mock.patch.object(ro, "MASTER_RULE_CHECKED", checked):
                for o in ("MINE", "SALV"):
                    block, names, op = self.read(model("pilot", master="SCM"), rig={"operator": o, "laser": None})
                    self.assertEqual((block["ship"]["mode"]["master"], names, op), (None, self.BASE, True), o)
        # an operator the view does not draw does not count
        with mock.patch.object(ro, "MASTER_RULE_CHECKED", False):
            for rig in ({"operator": "X"}, {"operator": None}):
                self.assertEqual(self.read(model("pilot", master="SCM"), rig=rig)[1:], (self.BASE | rule, False), rig)
        for rig in ({"operator": "X"}, {"operator": None}):
            self.assertEqual(self.read(model("pilot", master="SCM"), rig=rig)[1:], (self.BASE, False), rig)

    def test_the_seat_and_class_readings_never(self):
        rnd = random.Random(11)
        for _ in range(300):
            m = model(rnd.choice(["pilot", "seat", "foot", None]), cls=rnd.choice(["DRAK_Golem", "RSI_Ursa_Medivac", None]),
                      jump=rnd.choice([True, False]), qt_fuel=rnd.choice([None, 0.5]), vtol=rnd.choice([None, "in"]),
                      master=rnd.choice(["SCM", "NAV", None]), master_field=rnd.choice([True, False]),
                      balance=rnd.choice([None, 5]), stale=rnd.choice([True, False]))
            rig = rnd.choice([None, GUN, {"operator": "MINE"}])
            names = self.read(m, rig)[1]
            self.assertFalse(names & set(ro.NEVER_SHOWN), names)
            self.assertTrue(names <= set(ro.USED))

    def test_a_stale_model_keeps_its_last_shown_set(self):
        fresh = model("pilot", master="NAV", qt_fuel=0.3, vtol="in", jump=True)
        self.assertEqual(self.read(dict(fresh, stale=True))[1], self.read(fresh)[1])
        # through Readouts: the held model is the last fresh one marked stale
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated(fuel=0.5, qt=0.4, power=("powerplants", "engines"), annun=lights(qdrv="NOMINAL"))), 0.0
        r.sample()
        clock.t += 2.0
        m = r.sample()
        self.assertEqual(m["ship"]["master"], "NAV")
        before = self.read(m)[1]
        self.assertIn("fuel_quantum_frac", before)
        rd.snap, rd.age = None, 3.0
        clock.t += 3.0
        s = r.sample()
        self.assertIs(s["stale"], True)
        self.assertEqual(self.read(s)[1], before)

    def test_today_unverified_only_main_and_the_mode(self):
        """Done-when 2 of M3's brief, under the flags of its time (neither rule checked in a ship
        until 2026-12-03: patched so here; today's flags are CheckedInFlightTest's): with today's
        VERIFIED, a fresh model without QT and with a mode is unverified only for MAIN and the mode's
        names; with a complete set (the test's own), `verified` is true, so the page draws no ring
        (`test_page_browser.ReadoutsInTheBrowser.test_the_key_goes_when_checked_and_fresh` holds the
        page to that)."""
        with mock.patch.object(ro, "MASTER_RULE_CHECKED", False), mock.patch.object(operatormode, "CHECKED", False):
            self._unverified_only_main_and_the_mode()

    def _unverified_only_main_and_the_mode(self):
        m = model("pilot", master="SCM", qt_fuel=None)
        block, names, op = self.read(m)
        self.assertEqual(names - tr.VERIFIED, {"power_powerplants", "warn_qdrv"})
        self.assertIs(block["verified"], False)
        block, names, op = self.read(m, rig=GUN)
        self.assertEqual((names - tr.VERIFIED, op), ({"power_powerplants", "warn_qdrv"}, True))
        # 5.0's field: MAIN and that name
        self.assertEqual(self.read(model("pilot", master="NAV", master_field=True))[1] - tr.VERIFIED,
                         {"power_powerplants", "master_mode"})
        # QT shown is QT unchecked too; without the mode, MAIN alone
        self.assertEqual(self.read(model("pilot", master="SCM", qt_fuel=0.5))[1] - tr.VERIFIED,
                         {"power_powerplants", "warn_qdrv", "fuel_quantum_frac"})
        self.assertEqual(self.read(model("pilot", master=None))[1] - tr.VERIFIED, {"power_powerplants"})
        # the test's own complete set: every shown name checked
        full = frozenset(tr.VERIFIED | {"power_powerplants", "warn_qdrv"})
        with mock.patch.object(tr, "VERIFIED", full):
            self.assertIs(self.read(m)[0]["verified"], True)
            self.assertIs(self.read(model("pilot", master="SCM", qt_fuel=0.5))[0]["verified"], False, "QT shown, unchecked")
            self.assertIs(self.read(model("pilot", master="SCM", qt_fuel=None, jump=True))[0]["verified"], False,
                          "in a jump the jump rule's two count, unchecked")
            # the operator part drawn: the rig's own check too
            self.assertIs(self.read(m, rig=GUN)[0]["verified"], False, "CHECKED False keeps the ring")
            with mock.patch.object(operatormode, "CHECKED", True):
                self.assertIs(self.read(m, rig=GUN)[0]["verified"], True)
            with mock.patch.object(operatormode, "CHECKED", 1):
                self.assertIs(self.read(m, rig=GUN)[0]["verified"], False, "True only")
        with mock.patch.object(tr, "VERIFIED", frozenset(tr.VERIFIED | {"power_powerplants"})):
            self.assertIs(self.read(model("pilot", master=None))[0]["verified"], True, "MAIN was the last one")
            self.assertIs(self.read(m)[0]["verified"], False, "the mode's names still unchecked")


class JumpRuleTest(unittest.TestCase):
    """T292: the ship part's `jump` (the speed's dash) from readings shaped like the session recordings
    of 2026-12-04 and 2026-12-05 (values invented in their shape; readouts.JUMP_RULE has what was seen).
    Each false case is one where the rule before T292, `speed_limiter` on and `esp` off alone, read a
    jump (`old` checks that the case's readings meet it); the jumps pass under both."""

    NAV = ("powerplants", "coolers", "engines", "weapons", "life_support", "sensors")

    @staticmethod
    def old(m_snap):
        r = m_snap["readings"]
        return r.get("speed_limiter") is True and r.get("esp") is False

    def band_speed(self, m):
        st = run_a_state(BOARDED)
        p = board.build(st, None, {}, st.session["last_t"] + 5, True, readouts=m)
        return p["readouts"]["ship"]["speed"]["text"]

    def check(self, obj, jump, speed, why, cls=None):
        s = snap(obj)
        self.assertIs(self.old(s), True, "%s: the old rule read a jump here" % why)
        m = ro.clean(s)
        self.assertIs(m["ship"]["jump"], jump, why)
        self.assertEqual(m["ship"]["speed"], speed, why)
        if cls:
            self.assertEqual(m["ship"]["class"], cls)
        self.assertEqual(self.band_speed(m), None if speed is None else "{:,}".format(speed), why)
        return m

    def test_unpowered_and_seated_is_no_jump(self):
        """The Golem, the pilot seated with the ship powered off for 239 s (Dec 4, about 5:58 PM): the
        pair held, the engines off and the quantum light OFF. The speed (0) is shown, not the dash."""
        self.check(seated(speed=0.0, power=(), limiter=True, esp=False, annun=lights(thr="OFF")),
                   False, 0, "powered off")
        # the power-up: the plant on first, the rest a second later (each of the 23 false spells)
        self.check(seated(speed=0.0, power=("powerplants",), limiter=True, esp=False, annun=lights()),
                   False, 0, "the plant alone")
        # a Liberator's power-up: the quantum light lit for 2 s with the engines still off (Dec 4, 8:05 PM)
        self.check(seated(cls="ANVL_Liberator", entity="TEST_Liberator_1", speed=0.0,
                          power=("powerplants", "weapons"), limiter=True, esp=False,
                          annun=lights(qdrv="NOMINAL")), False, 0, "the light lit, the engines off")

    def test_landing_in_scm_is_no_jump(self):
        """The Golem OX and the Liberator landing in SCM with the gear down (five spells, Dec 4 and 5):
        ESP off, the engines and the shields on, the quantum light OFF. The speed keeps showing."""
        self.check(seated(cls="DRAK_Golem_OX", entity="TEST_GolemOX_1", speed=3.9, gear="DEPLOYED",
                          power=POWER_ALL, limiter=True, esp=False, annun=lights(shld="NOMINAL", thr="NOMINAL")),
                   False, 4, "landing, gear down")
        # the quantum light alone does not make a jump in SCM: a shield flag on rules it out
        self.check(seated(speed=12.0, gear="DEPLOYED", power=POWER_ALL, limiter=True, esp=False,
                          annun=lights(qdrv="MINOR_ON", shld="NOMINAL")), False, 12, "a quantum light in SCM")

    def test_a_hop_on_the_quantum_key_is_a_jump(self):
        """A press of the quantum key in NAV with no route: the speed froze at 885.2 m/s for 17 s and the
        ship came out at 37 m/s (the Golem, Dec 4, 7:28 PM; a jump by inference, the log has no arrival
        line). Under both rules a jump: the dash."""
        nav = lights(qdrv="NOMINAL", thr="MAJOR_ON", radr="NOMINAL", wpn="NOMINAL")
        self.check(seated(speed=885.2, gear="RETRACTED", power=self.NAV, limiter=True, esp=False, annun=nav),
                   True, None, "the hop")
        # the second of spooling before the speed froze: still the dash (readouts.JUMP_RULE says so)
        self.check(seated(speed=963.3, gear="RETRACTED", power=self.NAV, limiter=True, esp=False, annun=nav),
                   True, None, "spooling")
        # NAV with the key not engaging: ESP on, so no jump under either rule
        m = ro.clean(snap(seated(speed=1009.6, gear="RETRACTED", power=self.NAV, limiter=True, esp=True, annun=nav)))
        self.assertIs(m["ship"]["jump"], False)
        self.assertEqual(self.band_speed(m), "1,010")

    def test_a_long_jump_is_a_jump(self):
        """The Liberator's two-leg route (Dec 5, 5:45 to 5:49 AM): the speed frozen at 0.0 for 210 s, the
        quantum light lit, the engines on, the shields off, the thruster light changing. A jump."""
        for thr in ("MAJOR_ON", "NOMINAL"):
            with self.subTest(thr=thr):
                self.check(seated(cls="ANVL_Liberator", entity="TEST_Liberator_1", speed=0.0, gear="RETRACTED",
                                  power=self.NAV, limiter=True, esp=False, annun=lights(qdrv="NOMINAL", thr=thr)),
                           True, None, "the long jump", cls="ANVL_Liberator")

    def readings(self, **kw):
        """A NAV jump's readings as the stream's reader holds them, with `kw` over them (None: not sent)."""
        r = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT", "vehicle_class": "DRAK_Golem",
             "speed_mps": 500.0, "speed_limiter": True, "esp": False, "warn_qdrv": "NOMINAL",
             "power_powerplants": True, "power_engines": True, "power_weapons": True,
             "power_shield_generators": False, "power_shield_emitters": False}
        r.update(kw)
        return {"readings": {k: v for k, v in r.items() if v is not _ABSENT}}

    def test_a_flag_not_sent(self):
        """With the pair holding, a flag the rule needs that is not sent (None, absent or of another type)
        makes `jump` not known (None): no speed in the model, the band's dash. A flag that rules a jump out
        decides even then, and a missing `speed_limiter` or `esp` is no jump, as before T292."""
        self.assertIs(ro.clean(self.readings())["ship"]["jump"], True)
        for name in ("warn_qdrv", "power_engines", "power_shield_generators", "power_shield_emitters"):
            for v in (None, _ABSENT, 1):
                with self.subTest(name=name, v=v):
                    m = ro.clean(self.readings(**{name: v}))
                    self.assertIsNone(m["ship"]["jump"])
                    self.assertIsNone(m["ship"]["speed"])
                    self.assertIsNone(self.band_speed(m))
        for kw in (dict(warn_qdrv=None, power_engines=False), dict(warn_qdrv="OFF", power_engines=None),
                   dict(power_engines=None, power_shield_emitters=True), dict(warn_qdrv="SOMETHING_NEW"),
                   dict(speed_limiter=None, warn_qdrv=None), dict(esp=None), dict(esp=_ABSENT),
                   dict(speed_limiter=False), dict(esp=True, power_engines=None),
                   dict(power_shield_generators=True)):           # the generators on, the emitters off (T316)
            with self.subTest(kw=kw):
                m = ro.clean(self.readings(**kw))
                self.assertIs(m["ship"]["jump"], False)
                self.assertEqual(m["ship"]["speed"], 500)
                self.assertEqual(self.band_speed(m), "500")
        # from the message path: a snapshot with no annunciator message has no quantum light
        m = ro.clean(snap(seated(speed=300.0, power=self.NAV, limiter=True, esp=False, annun=None)))
        self.assertIsNone(m["ship"]["jump"])
        self.assertIsNone(self.band_speed(m))

    def test_every_lit_light_word(self):
        for word in ro.QDRV_LIT:
            with self.subTest(word=word):
                self.assertIs(ro.clean(self.readings(warn_qdrv=word))["ship"]["jump"], True)


_ABSENT = object()


def nav(**kw):
    """A NAV snapshot's readings as the stream's reader holds them (T761): the jump rule's NAV with the
    engines on, ESP and G-safe on, `kw` over them (None: not sent; _ABSENT: left out). Values invented,
    in the recordings' shape."""
    r = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT", "vehicle_class": "DRAK_Golem",
         "vehicle_entity": "TEST_Golem_1", "speed_mps": 500.0, "speed_limiter": True, "esp": True,
         "g_safe": True, "warn_qdrv": "NOMINAL", "power_powerplants": True, "power_engines": True,
         "power_weapons": True, "power_shield_generators": False, "power_shield_emitters": False}
    r.update(kw)
    return {"readings": {k: v for k, v in r.items() if v is not _ABSENT}}


JUMPING = {"esp": False, "g_safe": False}          # the drive engaged: ESP and G-safe off together


class JumpMarkTest(unittest.TestCase):
    """T761: the drive's mark (readouts.JUMP_MARK, `JumpMark`). A spell of the jump rule is a jump only
    when its first snapshot has ESP read true at most JUMP_EDGE_S before and G-safe not read on, or no
    ESP read yet in the stay and G-safe off, or the vehicle of the last marked spell with ESP not read
    true since; else `jump` is False and the speed shows. Each case is one seen in the recordings
    (readouts.JUMP_MARK names them); the values are invented in their shape."""

    def setUp(self):
        self.r, self.reader, self.clock = held()

    def at(self, dt, snapshot, age=0.0):
        """The ship part after `dt` seconds with `snapshot` the reader's newest (None: no ship part)."""
        self.clock.t += dt
        self.reader.snap, self.reader.age = snapshot, age
        m = self.r.sample()
        return m["ship"] if isinstance(m, dict) else None

    def jump(self, dt, snapshot, age=0.0):
        return self.at(dt, snapshot, age)["jump"]

    def nav_flown(self, **kw):
        """Seated in NAV, ESP on, past the stay's settle second."""
        self.at(0.0, nav(**kw))
        self.assertIs(self.jump(1.0, nav(**kw)), False)

    def test_arena_commander_nav_is_no_jump(self):
        """Dec 13, 6:04 to 6:16 PM, the M80 in Arena Commander: ESP false for the whole flight, so NAV
        alone met the rule and the band showed the dash through three NAV stretches [seen]."""
        scm = dict(esp=False, warn_qdrv="OFF", power_shield_generators=True, power_shield_emitters=True)
        self.at(0.0, nav(**scm))
        self.assertIs(self.jump(1.0, nav(**scm)), False)
        for _ in range(3):
            sh = self.at(1.0, nav(esp=False))
            self.assertIs(sh["jump"], False, "the rule holds with no mark")
            self.assertEqual(sh["speed"], 500)
        # a boost in NAV turns G-safe off inside the spell: still no jump, the mark is the start's
        sh = self.at(1.0, nav(esp=False, g_safe=False, speed_mps=640.0))
        self.assertEqual((sh["jump"], sh["speed"]), (False, 640))
        # a reading the rule needs not sent: no mark, so not "not known" either, the speed
        sh = self.at(1.0, nav(esp=False, g_safe=False, power_shield_emitters=None))
        self.assertEqual((sh["jump"], sh["speed"]), (False, 500))
        # back to SCM and into NAV again, ESP still false: a new spell, still without a mark
        self.at(1.0, nav(**scm))
        self.assertIs(self.jump(1.0, nav(esp=False)), False)
        # the old rule alone (one snapshot, `clean`) reads a jump here: the mark is all that differs
        self.assertIs(ro.clean(nav(esp=False))["ship"]["jump"], True)

    def test_a_jump_from_the_drive_edge(self):
        """ESP on in NAV, then ESP and G-safe off with the rule holding: a jump, the dash, to its end."""
        self.nav_flown()
        sh = self.at(1.0, nav(**JUMPING))
        self.assertEqual((sh["jump"], sh["speed"]), (True, None))
        for dt, kw in ((60.0, JUMPING), (1.0, dict(esp=False, g_safe=True)),
                       (1.0, dict(esp=False, g_safe=True, power_shield_emitters=None))):
            # nothing after the start reads G-safe; a reading not sent is "not known", the dash still
            self.assertIs(self.jump(dt, nav(**kw)), None if "power_shield_emitters" in kw else True)
        sh = self.at(1.0, nav())
        self.assertEqual((sh["jump"], sh["speed"]), (False, 500), "ESP back on: the jump over")
        # the band draws the speed's dash in the jump, and the shown set counts the mark's readings
        self.nav_flown()
        self.clock.t += 1.0
        self.reader.snap = nav(**JUMPING)
        m = self.r.sample()
        self.assertTrue({"esp", "g_safe"} <= set(ro.shown(m)))
        self.assertNotIn("speed_mps", ro.shown(m))

    def test_the_edge_window(self):
        """ESP true at most JUMP_EDGE_S before the spell's first snapshot, each at its own time (the
        clock less the snapshot's age)."""
        self.assertEqual(ro.JUMP_EDGE_S, 2.5)
        for gap, age, want in ((ro.JUMP_EDGE_S, 0.0, True), (ro.JUMP_EDGE_S + 0.1, 0.0, False),
                               (1.0, 0.0, True), (3.4, 2.0, True), (4.6, 2.0, False)):
            with self.subTest(gap=gap, age=age):
                self.setUp()
                self.nav_flown()
                self.assertIs(self.jump(gap, nav(**JUMPING), age=age), want)

    def test_g_safe_on_at_the_start_is_no_jump(self):
        """Dec 8, 7:43 PM, the Golem OX: ESP off with G-safe on, then G-safe off 13 s later and the speed
        climbing past 540 m/s [seen]: no jump, the speed shown throughout."""
        self.nav_flown(speed_mps=0.0)
        sh = self.at(1.0, nav(esp=False, g_safe=True, speed_mps=0.0))
        self.assertEqual((sh["jump"], sh["speed"]), (False, 0))
        for dt, v in ((13.0, 69.4), (1.0, 146.2), (5.0, 543.2)):
            sh = self.at(dt, nav(esp=False, g_safe=False, speed_mps=v))
            self.assertEqual((sh["jump"], sh["speed"]), (False, round(v)))

    def test_g_safe_not_sent_keeps_the_edge(self):
        """A G-safe not sent (None, or the reading absent) does not rule the edge out."""
        for g in (None, _ABSENT):
            with self.subTest(g=g):
                self.setUp()
                self.nav_flown(g_safe=g)
                self.assertIs(self.jump(1.0, nav(esp=False, g_safe=g)), True)

    def test_no_history_in_the_stay(self):
        """The stay's first snapshots already in a jump (the pilot back in the seat, the stream or the
        service starting in one [seen]): a jump with G-safe off; with G-safe on or not sent, none."""
        for g, want in ((False, True), (True, False), (None, False)):
            with self.subTest(g=g):
                self.setUp()
                self.assertIsNone(self.at(0.0, nav(esp=False, g_safe=g)), "the settle second")
                self.assertIs(self.jump(1.0, nav(esp=False, g_safe=g)), want)
        # a first message without ESP (partial) is no ESP read: the next one, in a jump, has no history
        self.setUp()
        self.at(0.0, nav(esp=None, g_safe=False))
        self.assertIs(self.jump(1.0, nav(**JUMPING)), True)
        # ESP read false first in the stay (Arena Commander's SCM): history, so no mark from it
        self.setUp()
        self.at(0.0, nav(esp=False, warn_qdrv="OFF", power_shield_generators=True, power_shield_emitters=True))
        self.assertIs(self.jump(1.0, nav(**JUMPING)), False)
        # another vehicle's part straight after is a new stay, with no history of its own
        self.assertIsNone(self.at(1.0, nav(vehicle_entity="TEST_Golem_2", **JUMPING)),
                          "the new stay's settle second: no ship part")
        self.assertIs(self.jump(1.0, nav(vehicle_entity="TEST_Golem_2", **JUMPING)), True)

    def test_the_same_jump_again(self):
        """Dec 5, about 6:03 PM, the Golem: the engines read off for 2 s in the middle of a jump whose
        speed stayed frozen [seen]: after it the rule holds again with no edge, the same jump."""
        self.nav_flown()
        self.assertIs(self.jump(1.0, nav(speed_mps=733.9, **JUMPING)), True)
        self.assertIs(self.jump(1.0, nav(speed_mps=733.9, power_engines=False, **JUMPING)), False)
        self.assertIs(self.jump(2.0, nav(speed_mps=733.9, **JUMPING)), True, "ESP not read true since")
        # ESP read true ends it: a later spell with no edge is no jump
        self.assertIs(self.jump(1.0, nav()), False)
        self.assertIs(self.jump(1.0, nav(power_engines=False, **JUMPING)), False)
        self.assertIs(self.jump(4.0, nav(**JUMPING)), False, "ESP read true since the last jump")

    def test_the_pilot_back_in_the_seat(self):
        """The pilot stood up in the middle of a jump and sat back down in it [seen, twice]: the same
        vehicle with ESP not read true since is the same jump, also with G-safe not sent; another
        vehicle is not."""
        foot = {"readings": {"locomotion": "ON_FOOT", "in_vehicle": False, "balance_auec": BALANCE}}
        for entity, want in (("TEST_Golem_1", True), ("TEST_Golem_2", False)):
            with self.subTest(entity=entity):
                self.setUp()
                self.nav_flown()
                self.assertIs(self.jump(1.0, nav(**JUMPING)), True)
                self.assertIsNone(self.at(1.0, foot))
                self.assertIsNone(self.at(200.0, foot))
                back = nav(esp=False, g_safe=None, vehicle_entity=entity)
                self.assertIsNone(self.at(1.0, back), "the settle second")
                self.assertIs(self.jump(1.0, back), want)

    def test_the_mark_alone(self):
        """`JumpMark` on its own: odd readings never raise and mark nothing."""
        mk = ro.JumpMark()
        for r in ({}, {"esp": "x", "g_safe": 1}, {"speed_limiter": True, "esp": False}):
            self.assertIs(mk.step(r, 1.0), False)
        jumping = nav(**JUMPING)["readings"]
        self.assertIs(mk.step(nav()["readings"], 10.0, b"k"), False)
        self.assertIs(mk.step(jumping, 11.0, b"k"), True)
        mk.new_stay()
        self.assertIs(mk.step(jumping, 12.0, b"k"), True, "the same vehicle, ESP not read true since")
        self.assertIs(mk.step(jumping, 13.0, None), True, "the spell in hand keeps its mark")


class CheckedInFlightTest(unittest.TestCase):
    """T209: the MODE cell checked in a ship. The user's flight of 2026-12-03 (7:41 to 8:11 AM, the
    Golem on Daymar, the rig's reader on): "when i switched modes the dashboard updated", with the
    mode knob and the NAV key (relayed by the lead). So the operator rule (operatormode.CHECKED) and
    the master rule's word (readouts.MASTER_RULE_CHECKED) are checked; the rule's readings each stay
    as unchecked as they were (MAIN keeps the ring; `warn_qdrv` stays out of VERIFIED), and so does
    5.0's own reading. Read through the payload, as ShownSetTest reads it."""

    BASE = ShownSetTest.BASE
    read = ShownSetTest.read
    MAIN = frozenset(tr.VERIFIED | {"power_powerplants"})    # every other shown reading checked

    def test_the_flags_and_what_they_leave_unchecked(self):
        self.assertIs(operatormode.CHECKED, True)
        self.assertIs(ro.MASTER_RULE_CHECKED, True)
        # what is separately unchecked stays so: no reading went into VERIFIED with the flags
        self.assertEqual(tr.VERIFIED, CHECKED)
        for n in ("warn_qdrv", "power_powerplants", "master_mode", "fuel_quantum_frac", "speed_limiter", "esp"):
            self.assertNotIn(n, tr.VERIFIED, n)
            if n in READINGS.info:
                self.assertIs(READINGS.info[n]["verified"], False, n)
        self.assertIn("warn_qdrv", READINGS.info, "the light is a reading of this build")

    def test_scm_gun_and_nav_with_every_other_reading_checked_give_the_checked_key(self):
        """Done-when 1a: the MODE cell drawing SCM/GUN or NAV, every other shown reading checked
        (MAIN added to VERIFIED by the test alone): `verified` true, so the page draws no ring."""
        cases = [(model("pilot", master="SCM"), GUN, "SCM/GUN"),
                 (model("pilot", master="NAV"), None, "NAV"),
                 (model("pilot", master="NAV"), {"operator": "MSL", "laser": None}, "NAV/MSL"),
                 (model("pilot", master="SCM"), {"operator": "SCN", "laser": None}, "SCM/SCN"),
                 (model("pilot", master="SCM"), None, "SCM"),
                 (model("pilot", master=None), GUN, "GUN"),
                 (model("pilot", master="SCM"), {"operator": "MINE", "laser": None}, "MINING"),
                 (model("seat", master="NAV"), {"operator": "SALV", "laser": None}, "SALVAGE")]
        with mock.patch.object(tr, "VERIFIED", self.MAIN):
            for m, rig, text in cases:
                with self.subTest(text=text):
                    block, names, op = self.read(m, rig=rig)
                    self.assertEqual(block["ship"]["mode"]["text"], text)
                    self.assertEqual(names, self.BASE, "the mode adds no reading to the shown set")
                    self.assertIs(block["verified"], True)

    def test_an_unchecked_reading_shown_keeps_the_ring(self):
        """Done-when 1b: with today's VERIFIED, MAIN keeps the ring in every mode; and with MAIN
        checked by the test, any other unchecked reading the band shows keeps it too."""
        for master, rig in (("SCM", GUN), ("NAV", None), ("SCM", None), (None, GUN), ("NAV", {"operator": "MINE"})):
            with self.subTest(master=master, rig=rig):
                block, names, _ = self.read(model("pilot", master=master), rig=rig)
                self.assertEqual(names - tr.VERIFIED, {"power_powerplants"}, "MAIN alone, unchecked")
                self.assertIs(block["verified"], False)
        with mock.patch.object(tr, "VERIFIED", self.MAIN):
            for kw, why in ((dict(qt_fuel=0.5), "QT shown"), (dict(jump=True, speed=None), "the jump rule's two"),
                            (dict(master_field=True), "5.0's own reading is not covered by the rule's check")):
                with self.subTest(why=why):
                    self.assertIs(self.read(model("pilot", master="NAV", **kw), rig=GUN)[0]["verified"], False)

    def test_from_the_stream_scm_and_nav(self):
        """The same through `clean()`: the Golem's SCM and NAV as the rule reads them; the master
        word adds nothing but MAIN stays, the power plant being on in both."""
        scm = ro.clean(snap(seated(fuel=0.9, power=POWER_ALL, annun=lights(shld="NOMINAL", thr="NOMINAL"))))
        nav = ro.clean(snap(seated(fuel=0.9, power=("powerplants", "engines"), annun=lights(qdrv="NOMINAL"))))
        for m, master, rig, text in ((scm, "SCM", GUN, "SCM/GUN"), (nav, "NAV", None, "NAV")):
            with self.subTest(text=text):
                self.assertEqual(m["ship"]["master"], master)
                block, names, _ = self.read(m, rig=rig)
                self.assertEqual(block["ship"]["mode"]["text"], text)
                self.assertNotIn("warn_qdrv", names)
                self.assertEqual(names - tr.VERIFIED, {"power_powerplants"})
                self.assertIs(block["verified"], False)
                with mock.patch.object(tr, "VERIFIED", self.MAIN):
                    self.assertIs(self.read(m, rig=rig)[0]["verified"], True)
        # 5.0's field in the snapshot: its reading counts, unchecked
        m = ro.clean(with_master_mode(snap(seated(fuel=0.9, power=POWER_ALL, annun=lights())), "NAVIGATION"))
        with mock.patch.object(tr, "VERIFIED", self.MAIN):
            block, names, _ = self.read(m)
        self.assertEqual((block["ship"]["mode"]["text"], names - self.MAIN), ("NAV", {"master_mode"}))
        self.assertIs(block["verified"], False)

    @staticmethod
    def main_checked_before_the_toggle():
        """The guard's question (review T212, finding 2): MAIN compared with the cockpit while the
        missile toggle's flip is not reported right, so the ring would go for a MSL nobody checked."""
        return "power_powerplants" in tr.VERIFIED and operatormode.TOGGLE_REPORTED is not True

    def test_main_checked_waits_on_the_missile_toggle(self):
        """MAIN is all that keeps the ring up today. The day it goes into VERIFIED, this fails until
        the user has reported the missile toggle working (operatormode.TOGGLE_REPORTED True) or its
        presses get a check of their own, so an unchecked GUN / MSL flip never loses the ring
        unnoticed. On 2026-12-03 the user reported that at some point in many knob and toggle presses
        the MODE cell did not reflect the game, the case not pinned down (task T216)."""
        self.assertIs(operatormode.TOGGLE_REPORTED, False,
                      "the missile toggle is not settled: at some point the cell did not reflect the game (T216)")
        self.assertFalse(self.main_checked_before_the_toggle(),
                         "power_powerplants is in VERIFIED while the missile toggle is not settled: the ring "
                         "would go for a MSL the toggle set; settle it first, or split the operator check")
        # the guard can fail: MAIN checked, the toggle not settled
        with mock.patch.object(tr, "VERIFIED", self.MAIN):
            self.assertTrue(self.main_checked_before_the_toggle())
            with mock.patch.object(operatormode, "TOGGLE_REPORTED", True):
                self.assertFalse(self.main_checked_before_the_toggle())
            with mock.patch.object(operatormode, "TOGGLE_REPORTED", 1):
                self.assertTrue(self.main_checked_before_the_toggle(), "True only")

    def test_each_flag_off_brings_its_ring_back(self):
        """The mutations of T209's done-when 2, as patches: each flag back to False (or any value but
        True) keeps the ring where its part is drawn, and only there."""
        with mock.patch.object(tr, "VERIFIED", self.MAIN):
            for value in (False, 1, "True", None):
                with self.subTest(CHECKED=value), mock.patch.object(operatormode, "CHECKED", value):
                    self.assertIs(self.read(model("pilot", master="SCM"), rig=GUN)[0]["verified"], False, "SCM/GUN")
                    self.assertIs(self.read(model("pilot", master="NAV"))[0]["verified"], True, "NAV: no operator part")
                with self.subTest(MASTER_RULE_CHECKED=value), mock.patch.object(ro, "MASTER_RULE_CHECKED", value):
                    block, names, _ = self.read(model("pilot", master="NAV"))
                    self.assertIn("warn_qdrv", names)
                    self.assertIs(block["verified"], False, "NAV")
                    self.assertIs(self.read(model("pilot", master="SCM"), rig=GUN)[0]["verified"], False, "SCM/GUN")
                    self.assertIs(self.read(model("pilot", master=None), rig=GUN)[0]["verified"], True,
                                  "GUN: no master part")
                    self.assertIs(self.read(model("pilot", master="SCM"), rig={"operator": "MINE"})[0]["verified"], True,
                                  "MINING: the master left out")


class FixRoundTest(unittest.TestCase):
    """The T036 review's findings and the mutations no test caught, each pinned here."""

    def test_a_handle_shaped_class_never_reaches_the_page(self):
        # Classes that pass the shape check but are no class the table knows: a handle, say.
        states = {"boarded": run_a_state(BOARDED), "seat left": run_a_state(SEAT_LEFT),
                  "channel left": run_a_state(SEAT_LEFT, LEFT_CHANNEL), "no ship": State_empty()}
        for cls in ("Someone_Else", "Zxqv_Handle9"):
            self.assertIsNone(lib_ref().ship(cls))
            forms = {cls, cls.replace("_", " "), cls.lower(), cls.lower().replace("_", " ")}
            forms |= {w.lower() for w in cls.split("_")}
            for name, st in states.items():
                now = (st.session["last_t"] or 1.8e9) + 5
                for seat in ("pilot", "seat"):
                    with self.subTest(cls=cls, state=name, seat=seat):
                        m = model(seat, cls=cls)
                        base = json.dumps(board.build(st, None, {}, now, True), ensure_ascii=False).lower()
                        for user in ({}, {"view": board.pick(st, None, "combat", True, now, readouts=m)}):
                            p = board.build(st, None, user, now, True, readouts=m)
                            low = json.dumps(p, ensure_ascii=False).lower()
                            for form in forms:
                                self.assertEqual(low.count(form.lower()), base.count(form.lower()), form)
                            self.assertEqual(p["strip"]["ship"], {"icon": "ship", "text": views.SEAT_SHIP_WORD})

    def test_the_table_name_comes_first(self):
        other = "AEGS_Avenger_Titan"
        info = lib_ref().ship(other)
        self.assertTrue(info and info.get("name"))
        for st in (run_a_state(BOARDED), run_a_state(SEAT_LEFT), State_empty()):
            self.assertEqual(ship_cell(st, model("pilot", cls=other))["text"], info["name"])
        # The log's name when the table does not know the class but the log's record is it.
        st = run_a_state(SEAT_LEFT)
        st.ship["class"] = "ZZQ_Unlisted"
        self.assertIsNone(lib_ref().ship("ZZQ_Unlisted"))
        self.assertEqual(ship_cell(st, model("pilot", cls="ZZQ_Unlisted"))["text"], "Drake Golem")

    def test_a_seat_in_another_ship_after_the_seat_line(self):
        st = run_a_state(SEAT_LEFT)
        now = st.session["last_t"] + 5
        m = model("pilot", cls="AEGS_Avenger_Titan", decoys=31, noise=4)
        f = facts(st, m)
        self.assertEqual((f.on_foot, f.ship_job), (True, None))           # the log's line decides
        p = board.build(st, None, {}, now, True, readouts=m)
        self.assertNotEqual(p["view"]["rule"], "ship")
        self.assertNotEqual(p["view"]["name"], "mining")
        self.assertNotIn("Drake Golem", p["view"]["why"])
        pk = board.pick(st, None, "combat", True, now, readouts=m)
        combat = board.build(st, None, {"view": pk}, now, True, readouts=m)["model"]
        self.assertEqual((combat["view"], combat["on_foot"], combat["telemetry"]), ("combat", True, None))
        self.assertIsNone(combat["ship"])
        # In a seat of the log's own ship: back in it, its job and its figures.
        m = model("pilot", decoys=31, noise=4)
        self.assertEqual(facts(st, m).ship_job, "mining")
        pk = board.pick(st, None, "combat", True, now, readouts=m)
        self.assertEqual(board.build(st, None, {"view": pk}, now, True, readouts=m)["model"]["telemetry"],
                         {"decoys": "31", "noise": "4"})

    def test_a_ship_that_is_not_the_users(self):
        joined = ['<2026-11-27T00:06:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification '
                  '"You have joined channel \'Drake Golem : OtherPilot_9\'.',
                  '<2026-11-27T00:06:00.000Z> : " [4] to queue. New queue size: 1, MissionId: '
                  '[00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]']
        st = run_a_state(SEAT_LEFT, joined)
        self.assertIs(st.ship["own"], False)
        self.assertEqual(st.ship["name"], "Drake Golem")
        for seat in ("pilot", "seat"):
            f = facts(st, model(seat))
            self.assertEqual((f.on_foot, f.ship_job), (True, None), seat)

    def test_the_strip_follows_any_seat_of_a_vehicle(self):
        st = run_a_state(SEAT_LEFT)
        self.assertEqual(ship_cell(st, None), {"icon": "walk", "text": "On foot"})
        for seat in ("pilot", "seat"):
            self.assertEqual(ship_cell(st, model(seat)), {"icon": "ship", "text": "Drake Golem"}, seat)
        self.assertEqual(ship_cell(run_a_state(BOARDED), model("foot")), {"icon": "walk", "text": "On foot"})

    def test_the_reader_hands_the_cache_writer_to_load_schema(self):
        with lib.TempDir() as tmp:
            exe = str(tmp / "StarCitizen.exe")
            cache = str(tmp / "data" / "telemetry" / "schema.json")
            lib.write(exe, synthetic_exe(fake.blobs()))
            got = []
            rd = tm.TelemetryReader(exe_path=exe, cache_path=cache, port=fake.free_port(),
                                    connect_timeout=0.2, retry_steps=((None, 0.2),), game_running=lambda: True,
                                    cache_write=lambda path_, obj: got.append((path_, obj)) or True)
            rd.start()
            try:
                deadline = time.monotonic() + 5
                while rd.status()["schema_how"] != "read" and time.monotonic() < deadline:
                    time.sleep(0.02)
            finally:
                rd.stop()
                self.assertTrue(rd.join(3))
            self.assertEqual(rd.status()["schema_how"], "read")
            self.assertEqual([g[0] for g in got], [os.path.abspath(cache)])
            self.assertEqual(got[0][1]["format"], proto.CACHE_FORMAT)
            self.assertFalse(os.path.exists(cache))                  # the reader's own write not made
            self.assertFalse(os.path.exists(os.path.dirname(cache)))

    def test_the_announcement_window(self):
        st_of = AnnouncementTest.state_of
        block = AnnouncementTest.BLOCK
        front = ('<2026-11-28T17:27:20.000Z> [CSessionManager::RequestFrontEnd] Started - '
                 'RequestFrontEndReason="ProcessBootRequest"!')
        line = lambda ts: "<2026-11-28T%sZ>    " % ts + SVC + "127.0.0.1:3000 [Insecure]"   # noqa: E731
        full = [block[0], block[1], front, block[3], block[4], block[5]]   # menu spawn, join, world spawn
        self.assertEqual(st_of(self, full[:2] + [line("17:27:10.000")] + full[2:]).stream["port"], 3000)
        for at, ts in ((3, "17:27:25.000"),       # after the front end, before the menu's spawn
                       (4, "17:27:45.000"),       # between the menu's spawn and the server join
                       (5, "17:28:10.000"),       # between the join and the world's spawn
                       (6, "17:29:00.000")):      # in the world
            st = st_of(self, full[:at] + [line(ts)] + full[at:])
            self.assertIsNone(st.stream, ts)
        st = st_of(self, full[:at] + [line(ts)] + full[at:])
        self.assertEqual(st.session["game"], "in_game")

    def test_huge_numbers_drop_only_their_field(self):
        for big in (10 ** 400, -10 ** 400, 10 ** 30):
            r = {"locomotion": "SEATED", "in_vehicle": True, "crew_role": "PILOT", "balance_auec": 5,
                 "speed_mps": big, "fuel_hydrogen_frac": big, "decoys": 3, "coupled": True}
            m = ro.clean({"readings": r})
            self.assertEqual((m["seat"], m["balance"]), ("pilot", 5), big)
            self.assertEqual((m["ship"]["speed"], m["ship"]["fuel"], m["ship"]["decoys"]), (None, None, 3))
            r = dict(r, speed_mps=12.0, balance_auec=big, decoys=big)
            m = ro.clean({"readings": r})
            self.assertEqual((m["ship"]["speed"], m["balance"], m["ship"]["decoys"]), (12, None, None))
        sh = PayloadTest().ro_of(model("pilot", fuel=10 ** 400, speed=10 ** 400, balance=10 ** 400))
        self.assertEqual((sh["balance"], sh["ship"]["speed"]["text"], sh["ship"]["fuel"]["text"]),
                         (None, None, None))


# --------------------------------------------------------------------------- stage 6b-A2

MENU = ('<2026-11-27T00:06:30.000Z> [CSessionManager::RequestFrontEnd] Started - '
        'RequestFrontEndReason="OnLobbyPostGameUnload"!')          # back at the main menu


def without_readouts(payload):
    return {k: v for k, v in payload.items() if k != "readouts"}


def starting(state):
    """`state` as the log leaves it while the game starts: no session line read yet. Set by
    hand, as State_empty() sets "in_game": a log in that state holds no ship to test with."""
    state.session["game"] = "not_running"
    return state


class StaleSeatTest(unittest.TestCase):
    """Stage 6b-A2, part 2 (the Architect's decision in T045): a stale model keeps its seat for
    as long as its block stays on the page (`Readouts.sample()` ends it after HOLD_S), and a
    model counts only while the game runs and the log says the user is in the game world (the
    T036 review: F8, and the design point on stale models, probe p1 D)."""

    def test_the_seat_holds_while_the_model_is_stale(self):
        # The case the stream exists for: the log recorded leaving the seat, the stream put the
        # user back in it; then a few seconds of silence, then the stream again.
        st = run_a_state(SEAT_LEFT)
        now = st.session["last_t"] + 5
        fresh = model("pilot")
        pk = board.pick(st, None, "cargo", True, now, readouts=fresh)
        for i, m in enumerate((fresh, model("pilot", stale=True), fresh, model("pilot", stale=True), fresh)):
            f = facts(st, m)
            self.assertEqual((f.on_foot, f.ship_job, f.seat), (False, "mining", "pilot"), i)
            p = board.build(st, None, {}, now + i, True, readouts=m)
            self.assertEqual((p["view"]["rule"], p["view"]["name"]), ("ship", "mining"), i)
            self.assertEqual(p["strip"]["ship"], {"icon": "ship", "text": "Drake Golem"}, i)
            self.assertIs(p["readouts"]["stale"], m["stale"], i)
            p = board.build(st, None, {"view": pk}, now + i, True, readouts=m)
            self.assertEqual((p["view"]["name"], p["view"]["picked"], p["view"]["pick_dropped"]),
                             ("cargo", True, False), i)

    def test_through_the_readouts_the_seat_lasts_as_long_as_the_block(self):
        st = run_a_state(SEAT_LEFT)
        now = st.session["last_t"] + 5
        r, rd, clock = held()
        rd.snap, rd.age = snap(seated()), 0.0
        r.sample()                                   # the settle second: no ship part yet
        clock.t += 2.0
        m = r.sample()
        self.assertEqual((m["seat"], m["stale"], m["ship"]["class"]), ("pilot", False, "DRAK_Golem"))
        pk = board.pick(st, None, "cargo", True, now, readouts=m)

        def shown(m):
            p = board.build(st, None, {"view": pk}, now, True, readouts=m)
            return (p["view"]["rule"], p["view"]["name"], p["view"]["pick_dropped"], p["strip"]["ship"]["text"],
                    (p["readouts"] or {}).get("stale"))
        seated_ = ("ship", "cargo", False, "Drake Golem")
        self.assertEqual(shown(m), seated_ + (False,))
        for stale_run in range(2):
            rd.snap = None                           # connected but silent
            for age in (3.1, 6.0, ro.HOLD_S):
                rd.age = age
                clock.t += 1.0
                m = r.sample()
                self.assertIs(m["stale"], True, age)
                self.assertEqual(shown(m), seated_ + (True,), age)
            rd.snap, rd.age = snap(seated()), 0.0    # the stream speaks again: the same vehicle
            clock.t += 1.0
            m = r.sample()
            self.assertEqual(shown(m), seated_ + (False,), stale_run)
        # Silent past HOLD_S: the block goes, and the seat with it: the log's answer again.
        rd.snap, rd.age = None, ro.HOLD_S + 0.5
        clock.t += 1.0
        self.assertIsNone(r.sample())
        p = board.build(st, None, {"view": pk}, now, True, readouts=None)
        self.assertEqual((p["strip"]["ship"], p["view"]["pick_dropped"]), ({"icon": "walk", "text": "On foot"}, True))

    def test_combat_figures_still_need_a_fresh_model(self):
        st = run_a_state(SEAT_LEFT)
        now = st.session["last_t"] + 5
        for m, want in ((model("pilot", decoys=31, noise=4), {"decoys": "31", "noise": "4"}),
                        (model("pilot", stale=True, decoys=31, noise=4), None)):
            pk = board.pick(st, None, "combat", True, now, readouts=m)
            p = board.build(st, None, {"view": pk}, now, True, readouts=m)
            self.assertEqual((p["model"]["on_foot"], p["model"]["telemetry"]), (False, want), m["stale"])

    def test_a_stale_foot_model_keeps_the_user_on_foot(self):
        st = run_a_state(BOARDED)                    # the log: boarded, no seat line
        f = facts(st, None)
        self.assertEqual((f.on_foot, f.ship_job), (False, "mining"))
        for m in (model("foot"), model("foot", stale=True)):
            f = facts(st, m)
            self.assertEqual((f.on_foot, f.ship_job, f.seat), (True, None, "foot"), m["stale"])
            self.assertEqual(ship_cell(st, m), {"icon": "walk", "text": "On foot"}, m["stale"])
            p = board.build(st, None, {}, st.session["last_t"] + 5, True, readouts=m)
            self.assertEqual(p["view"]["mode"], "flight", m["stale"])     # not the Golem's mining

    def test_a_model_counts_only_in_the_game_world(self):
        cases = {"the menu after the seat line": (run_a_state(SEAT_LEFT, [MENU]), True, "menu"),
                 "the menu after boarding": (run_a_state(BOARDED, [MENU]), True, "menu"),
                 "no game, the seat line": (run_a_state(SEAT_LEFT), False, "in_game"),
                 "no game, boarded": (run_a_state(BOARDED), False, "in_game"),
                 # The process runs, the log is not in the world (the T048 review): the game
                 # quit (the whole log), and the game starting (no session line read yet).
                 "ended, the process still there": (run_a_state(), True, "ended"),
                 "starting": (starting(run_a_state(SEAT_LEFT)), True, "not_running")}
        models = (model("foot"), model("pilot"), model("pilot", cls="AEGS_Avenger_Titan"), model("seat"),
                  model("foot", stale=True), model("pilot", stale=True))
        for name, (st, running, game) in cases.items():
            self.assertEqual(st.session["game"], game, name)
            self.assertIn(st.ship["name"], ("Drake Golem", "Drake Golem OX"), name)
            now = st.session["last_t"] + 5
            f0 = rules.choose(st, None, None, running, None)[1]
            base = without_readouts(board.build(st, None, {}, now, running))
            for m in models:
                with self.subTest(case=name, seat=m["seat"], cls=(m["ship"] or {}).get("class"), stale=m["stale"]):
                    f = rules.choose(st, None, None, running, m)[1]
                    self.assertIsNone(f.seat)
                    self.assertEqual((f.on_foot, f.ship_job), (f0.on_foot, f0.ship_job))
                    p = board.build(st, None, {}, now, running, readouts=m)
                    self.assertEqual(p["strip"]["ship"], base["strip"]["ship"])
                    self.assertEqual(without_readouts(p), base)


class SecondSessionTest(unittest.TestCase):
    """Stage 6b-A2, part 3 (the T036 review's N7): a second session takes its own announcement,
    both ways a session can begin: the log emptied and started again (a new State), and a
    session's first line met inside the same file (`State.apply` resets itself)."""

    SECOND = [FIRST.replace("09 26 55", "10 00 00").replace("17:26:55", "18:00:00"),
              "<2026-11-28T18:00:03.000Z> - Connected joystick0: MOZA AB6 FFB Base  {1002346E-0000-0000-0000-504944564944}"]

    def ann(self, port):
        return "<2026-11-28T18:00:05.000Z>    " + SVC + "127.0.0.1:%d [Insecure]" % port

    def read(self, mem, reader=None):
        r = reader or pipeline.LogReader("Game.log", lib.NAMES, opener=mem.opener)
        for _ in range(3):
            r.poll()
        return r

    def test_a_session_line_inside_the_same_file(self):
        for tail, port in (([self.ann(3000)], 3000), ([self.ann(2942)], 2942), ([], None)):
            with self.subTest(port=port):
                mem = lib.MemoryLog(("\n".join(AnnouncementTest.BLOCK) + "\n").encode())
                r = self.read(mem)
                first, first_id = r.state, r.state.session["id"]
                self.assertEqual(first.stream["port"], 2942)
                mem.data += ("\n".join(self.SECOND + tail) + "\n").encode()
                self.read(mem, r)
                self.assertIs(r.state, first)                     # the same State, reset in apply()
                self.assertNotEqual(r.state.session["id"], first_id)
                if port is None:
                    self.assertIsNone(r.state.stream)
                else:
                    self.assertEqual(r.state.to_dict()["stream"], {"port": port, "t": "2026-11-28T18:00:05.000Z"})

    def test_the_log_emptied_and_started_again(self):
        for tail, port in (([self.ann(3000)], 3000), ([], None)):
            with self.subTest(port=port):
                mem = lib.MemoryLog(("\n".join(AnnouncementTest.BLOCK) + "\n").encode())
                r = self.read(mem)
                first = r.state
                self.assertEqual(first.stream["port"], 2942)
                mem.data = bytearray(("\n".join(self.SECOND + tail) + "\n").encode())
                self.read(mem, r)
                self.assertIsNot(r.state, first)                  # a new State
                self.assertIn("28 Nov 26 (10 00 00)", r.state.session["id"])
                if port is None:
                    self.assertIsNone(r.state.stream)
                else:
                    self.assertEqual(r.state.stream["port"], port)


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)



# ---------------------------------------------------------------------------- 5.0's server lines (plan T981 A4)

LOCAL = "Local services server "


def ts(minute, second=0):
    return "<2026-11-28T17:%02d:%02d.000Z>" % (minute, second)


class LocalServicesLinesTest(unittest.TestCase):
    """5.0's "Local services server ..." lines [PTU build 13461600, provisional]: their tag and
    prefix are not known, so the phrase is matched wherever a timed line holds it."""

    def test_each_accepted_line(self):
        for tail, port in (("is running on 127.0.0.1:2942", 2942),
                           ("listens on 0.0.0.0:2950: other computers on the network can read telemetry and "
                            "trigger game actions", 2950),
                           ("is running on 2942", 2942),
                           ("is running on localhost:3000", 3000),
                           ("is running on [::1]:1024", 1024),
                           ("listens on [::]:65535", 65535),
                           ("is running on 127.0.0.1:2942 [Team_GameServices][Telemetry]", 2942),
                           ("is running on 127.0.0.1:2942:", 2942)):
            for head in ("", "[Notice] <CLocalServicesServer::Start> ", "[Notice] ", "    ",
                         "[SPAM 3][Info] <Telemetry> some words: "):
                evs = [e for e in parse([FIRST, ts(27) + " " + head + LOCAL + tail]) if e.kind == "stream_announced"]
                self.assertEqual([(e.port, e.late_ok) for e in evs], [(port, True)], head + tail)

    def test_each_refused_line(self):
        for tail in ("is running on 192.168.1.20:2942",          # another host
                     "is running on 127.0.0.2:2942",
                     "is running on 127.0.0.1:1023",             # under 1024
                     "is running on 80",
                     "is running on 127.0.0.1:65536",            # over 65535
                     "is running on 127.0.0.1:294299",
                     "is running on port 2942",                  # words between the phrase and the address
                     "is running at last on 127.0.0.1:2942",
                     "is running on  127.0.0.1:2942",
                     "is running on 127.0.0.1:2942 ",            # a space and nothing
                     "is running on 127.0.0.1:2942 and more",    # words after, no colon
                     "is running on 127.0.0.1:２９４２",            # not ASCII digits
                     "is listening on 127.0.0.1:2942",
                     "starting"):
            evs = parse([FIRST, ts(27) + " " + LOCAL + tail])
            self.assertEqual([e for e in evs if e.kind in ("stream_announced", "stream_stopped")], [], tail)
        # Without a time prefix the line is no record at all.
        self.assertEqual(announced([FIRST, LOCAL + "is running on 127.0.0.1:2942"]), [])

    def test_stopped(self):
        for line in (LOCAL + "stopped", LOCAL + "stopped.", "[Notice] <X> " + LOCAL + "stopped [Team_x]"):
            self.assertEqual([e.kind for e in parse([FIRST, ts(27) + " " + line]) if e.kind != "session_start"],
                             ["stream_stopped"], line)
        self.assertEqual([e.kind for e in parse([FIRST, ts(27) + " " + LOCAL + "stoppedx"])], ["session_start"])

    def test_the_events_round_trip_and_an_old_dict_still_reads(self):
        late = next(e for e in parse([FIRST, ts(27) + " " + LOCAL + "is running on 2942"]) if e.kind == "stream_announced")
        self.assertEqual(events.event_from_dict(late.to_dict()), late)
        stop = next(e for e in parse([FIRST, ts(27) + " " + LOCAL + "stopped"]) if e.kind == "stream_stopped")
        self.assertEqual(events.event_from_dict(stop.to_dict()), stop)
        old = next(e for e in parse([FIRST, REAL]) if e.kind == "stream_announced")
        self.assertIs(old.late_ok, False, "4.10's line is not late_ok")
        d = old.to_dict()
        del d["late_ok"]                                        # a dict written before the field existed
        self.assertEqual(events.event_from_dict(d), old)

    def test_in_file_order_and_never_a_piece_of_a_waiting_notice(self):
        notice = ts(27) + ' [Notice] <SHUDEvent_OnNotification> Added notification "Two lines'
        lines = [FIRST, notice, ts(27, 1) + " " + LOCAL + "is running on 2950",
                 ts(27, 2) + "  closing\" [13] to queue. [Team_x]", REAL]
        evs = parse(lines)
        kinds = [e.kind for e in evs if e.kind != "session_start"]
        self.assertIn("stream_announced", kinds)
        self.assertEqual([e.port for e in evs if e.kind == "stream_announced"], [2950, 2942])
        offs = [e.offset for e in evs]
        self.assertEqual(offs, sorted(offs), "file order")

    def state_of(self, lines):
        return AnnouncementTest.state_of(self, lines)

    BLOCK = AnnouncementTest.BLOCK

    def test_a_late_announcement_is_taken_and_stopped_clears_it(self):
        late = ts(29) + " [Notice] <LocalServices> " + LOCAL + "is running on 127.0.0.1:3001"
        stop = ts(30) + " " + LOCAL + "stopped"
        again = ts(31) + " " + LOCAL + "listens on 0.0.0.0:3002: other computers on the network can read telemetry"
        base = self.BLOCK[:2] + self.BLOCK[3:]                  # no 4.10 line: past the start-up block
        st = self.state_of(base + [late])
        self.assertEqual(st.stream, {"port": 3001, "t": st.stream["t"]})
        self.assertEqual(st.to_dict()["stream"], {"port": 3001, "t": "2026-11-28T17:29:00.000Z"})
        self.assertNotIn("stream_announced", [x["kind"] for x in st.to_dict()["feed"]])
        st = self.state_of(base + [late, stop])
        self.assertIsNone(st.stream)
        self.assertNotIn("stream_stopped", [x["kind"] for x in st.to_dict()["feed"]], "no feed line")
        st = self.state_of(base + [late, stop, again])
        self.assertEqual(st.stream["port"], 3002, "the newest wins")
        # A stop clears 4.10's announcement too.
        st = self.state_of(self.BLOCK + [stop])
        self.assertIsNone(st.stream)

    def test_a_4_10_line_after_the_start_up_block_is_still_ignored(self):
        after = ts(29) + "    " + SVC + "127.0.0.1:3000 [Insecure]"
        st = self.state_of(self.BLOCK[:2] + self.BLOCK[3:] + [after])
        self.assertIsNone(st.stream)
        stop = ts(29, 30) + " " + LOCAL + "stopped"
        st = self.state_of(self.BLOCK + [stop, after])
        self.assertIsNone(st.stream, "a stop and then 4.10's line late: still ignored")

    def test_the_reader_finds_the_phrase_only_where_it_is(self):
        r = events.new_record_reader()
        self.assertIsInstance(r, events.LocalLinesReader)
        data = [x.encode() for x in (FIRST, ts(27) + " [Notice] <X> nothing here", REAL)]
        r.lines(data, [0, 100, 200])
        self.assertEqual([x.key for x in r.take()], ["BackupNameAttachment=", events.STREAM_PREFIX])


if __name__ == "__main__":
    unittest.main()
