"""The readings table: proto3 defaults, the quirk rules, countermeasure counts, and the generic
tree that keeps every field the table does not use. Synthetic snapshots only.

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES). The rest of this file is this
project's own.
"""
import json
import re
import unittest
from unittest import mock

import scdash_testlib  # noqa: F401
import stream_lib as fake

from scdash import telemetry_layout as proto
from scdash import telemetry_readings as rd


class ReadingsTest(unittest.TestCase):
    def setUp(self):
        self.schema = fake.make_schema()
        self.r = rd.Readings(self.schema, fake.RESPONSE)

    def build(self, obj):
        return self.r.build(self.schema.decode(fake.RESPONSE, fake.encode(self.schema, fake.RESPONSE, obj)))

    def test_table_names_are_unique_and_documented(self):
        names = []
        for e in rd.TABLE:
            names += list(e.params[2].values()) if e.kind == "count" else [e.name]
            self.assertTrue(e.unit, e.name)
            self.assertNotIn("verified", e.note.lower().replace("unverified", ""), e.name)
        self.assertEqual(len(names), len(set(names)))
        # the user's checks: the countermeasure counts (2026-12-01, T135) and 12 readings of the ship
        # band in stage 5 (2026-12-02); not QT fuel, which never showed, nor MAIN
        # (test_readouts.CHECKED lists what stage 5 did not check)
        self.assertEqual(sorted(n for n, v in self.r.info.items() if v["verified"] is not False),
                         ["balance_auec", "coupled", "decoys", "fuel_hydrogen_frac", "gear", "light_amplification",
                          "lights_on", "noise", "power_engines", "power_shield_emitters", "power_shield_generators",
                          "power_weapons", "speed_mps", "vtol"])
        self.assertIs(self.r.info["fuel_quantum_frac"]["verified"], False, "QT fuel was never compared with the cockpit")
        self.assertTrue(rd.VERIFIED <= set(names), "VERIFIED names only the table's readings")

    def test_defaults_and_absence(self):
        out = self.build({"vehicle": {"state": {"flight": {"instruments": {}, "state": {}},
                                                "power": {}}}})["readings"]
        self.assertEqual(out["speed_mps"], 0.0)               # message there, field not sent
        self.assertIsInstance(out["speed_mps"], float)
        self.assertFalse(out["power_engines"])
        self.assertFalse(out["landed"])
        self.assertNotIn("gear", out)                         # proto3 optional: absent stays absent
        self.assertNotIn("g_force", out)                      # optional message not sent
        self.assertNotIn("warn_pwr", out)                     # annunciators not sent at all
        self.assertNotIn("balance_auec", out)                 # actor not sent at all
        self.assertTrue(out["in_vehicle"])
        self.assertIsNone(out["vehicle_class"])               # "" means none
        self.assertIsNone(out["vehicle_type"])                # UNSPECIFIED means none
        empty = self.r.build({})
        self.assertEqual(empty["readings"], {"in_vehicle": False})

    def test_quirk_rules(self):
        inst = {"altitude": 3.4028234663852886e38, "hydrogen_fuel": 0.0, "quantum_fuel": 0.0,
                "speed": 12.5, "heading": 1.0}
        out = self.build({"vehicle": {"state": {"flight": {"instruments": inst,
                                                           "state": {"vtol": "DEPLOYED"}}}}})
        r = out["readings"]
        self.assertIsNone(r["altitude_m"])
        self.assertIsNone(r["fuel_hydrogen_frac"])
        self.assertIsNone(r["fuel_quantum_frac"])
        self.assertEqual(r["speed_mps"], 12.5)
        self.assertNotIn("vtol", r)
        self.assertEqual(out["withheld"], {"vtol": "DEPLOYED"})
        # a fuel at 0: an empty tank only while the engines' power is on (T1054); the quantum fuel only when sent
        for engines, h2 in ((True, 0.0), (False, None)):
            for sent, qt in (({"quantum_fuel": 0.0}, h2), ({}, None), ({"quantum_fuel": 0.5}, 0.5)):
                r = self.r.build({"vehicle": {"state": {"flight": {"instruments": sent},       # as decoded: a 0 that was sent
                                                        "power": {"engines": engines}}}})["readings"]
                self.assertEqual((r["fuel_hydrogen_frac"], r["fuel_quantum_frac"]), (h2, qt), (engines, sent))
        out = self.build({"vehicle": {"state": {"flight": {"instruments": {"hydrogen_fuel": 3.0}}}}})
        self.assertIsNone(out["readings"]["fuel_hydrogen_frac"])   # not a fraction
        out = self.build({"vehicle": {"state": {"flight": {"instruments": {"hydrogen_fuel": 0.25}}}}})
        self.assertEqual(out["readings"]["fuel_hydrogen_frac"], 0.25)

    def test_countermeasures(self):
        out = self.build({"weapons": {"countermeasures": [
            {"type": "DECOY", "amount": 10}, {"type": "DECOY", "amount": 2},
            {"type": "NOISE"}, {"type": "UNSPECIFIED", "amount": 99}]}})["readings"]
        self.assertEqual((out["decoys"], out["noise"]), (12, 0))
        out = self.build({"weapons": {"preset_name": "x"}})["readings"]
        self.assertNotIn("decoys", out)                       # none listed: unknown, not zero

    # From CSR tests/test_tlm_recording.py lines 24-43 (flatten and frame_events tests): the idea.
    def test_other_keeps_what_the_table_does_not_use(self):
        out = self.build({"vehicle": {"state": {"flight": {"settings": {
            "ifcs_coupled": {"enabled": True, "active": False}}}}}, "actor": {"vitals": {"readings": [1.5]}},
            "events": {"events": [{"type": "ACTOR_DEAD"}]}})
        self.assertEqual((out["readings"]["coupled"], out["readings"]["coupled_available"]), (False, True))
        self.assertEqual(out["other"], {"actor": {"vitals": {"readings": [1.5]}}})
        self.assertEqual(out["events"], ["ACTOR_DEAD"])
        self.assertEqual(out["source"], "telemetry")
        flat = rd.flatten(out["other"])
        self.assertEqual(flat, {"actor.vitals.readings": [1.5]})
        json.dumps(out)

    def test_a_field_the_table_does_not_know_lands_in_other(self):
        schema = fake.make_schema(with_shields=True)
        r = rd.Readings(schema, fake.RESPONSE, table=[e for e in rd.TABLE if not e.field.startswith("vehicle.state.shields")])
        msg = fake.snapshot(schema, extra_vehicle={"shields": {"level": 0.5}})
        out = r.build(schema.decode(fake.RESPONSE, msg))
        self.assertEqual(rd.flatten(out["other"])["vehicle.state.shields.level"], 0.5)

    def test_fields_missing_from_the_build_are_listed(self):
        self.assertIn("shield_level", self.r.missing)
        self.assertIn("master_mode", self.r.missing)
        self.assertNotIn("speed_mps", self.r.missing)

    def test_events_of_odd_shapes(self):
        self.assertEqual(rd.events_of({}), [])
        many = {"events": {"events": [{"type": "ACTOR_DEAD"}] * 100}}
        self.assertEqual(len(rd.events_of(many)), rd.MAX_EVENTS_PER_SNAPSHOT)
        self.assertEqual(rd.events_of({"events": {"events": [{"type": 9}, "x", {}]}}), [9, "UNSPECIFIED"])
        self.assertEqual(rd.events_of({"events": "x"}), [])
        self.assertEqual(rd.events_of(None), [])


# --------------------------------------------------------------------------- private fields (plan T981, R14)

F = fake.fdesc                     # the descriptor builders of the fake stream's module (stage A2's file)
PLAYER, CONTRACT, SHARD_ID, SHARD_NAME = "TestPilot", "contract-0001", "shard-test-0001", "shard-test"
PRIVATE_VALUES = (PLAYER, CONTRACT, SHARD_ID, SHARD_NAME)


def five_oh_schema(repeated_contract=False):
    """A small 5.0-shaped layout: the four private fields and a neighbor of each, with the names
    and numbers of PTU build 13461600's descriptors [PTU build, provisional]. `repeated_contract`
    makes the tracked contract a repeated field, as a later layout might."""
    contract = (F("tracked_contract", 7, proto.T_MESSAGE, "ActorContract", repeated=True) if repeated_contract
                else F("tracked_contract", 7, proto.T_MESSAGE, "ActorContract", optional=0))
    msgs = [
        fake.mdesc("ContractDetails", [F("contract_id", 1, proto.T_STRING), F("title", 2, proto.T_STRING)]),
        fake.mdesc("ActorContract", [F("revision", 1, proto.T_UINT32),
                                     F("details", 2, proto.T_MESSAGE, "ContractDetails", optional=0)],
                   oneofs=("_details",)),
        fake.mdesc("ActorState", [F("seat_name", 3, proto.T_STRING), F("uec_balance", 4, proto.T_INT64), contract,
                                  F("crime_stat", 8, proto.T_UINT32), F("player_name", 9, proto.T_STRING)],
                   oneofs=() if repeated_contract else ("_tracked_contract",)),
        fake.mdesc("ActorFrame", [F("state", 2, proto.T_MESSAGE, "ActorState")]),
        fake.mdesc("GameDebugInfo", [F("fps", 1, proto.T_FLOAT), F("shard_id", 10, proto.T_STRING, optional=0),
                                     F("shard_name", 11, proto.T_STRING, optional=1)],
                   oneofs=("_shard_id", "_shard_name")),
        fake.mdesc("GameFrame", [F("menu_open", 2, proto.T_BOOL),
                                 F("debug", 5, proto.T_MESSAGE, "GameDebugInfo", optional=0)], oneofs=("_debug",)),
        fake.mdesc("TelemetryStreamResponse", [F("actor", 6, proto.T_MESSAGE, "ActorFrame"),
                                               F("game", 9, proto.T_MESSAGE, "GameFrame")]),
    ]
    name = "sc/game/telemetry/v1/types.proto"
    return fake.schema_from([fake.file_desc(name, msgs)])


def five_oh_message(contract=None):
    return {"actor": {"state": {"seat_name": "TEST_Seat", "uec_balance": 4321, "crime_stat": 2,
                                "player_name": PLAYER,
                                "tracked_contract": contract if contract is not None else {
                                    "revision": 3, "details": {"contract_id": CONTRACT, "title": "TEST_Contract"}}}},
            "game": {"menu_open": True, "debug": {"fps": 60.0, "shard_id": SHARD_ID, "shard_name": SHARD_NAME}}}


class PrivatePathsTest(unittest.TestCase):
    def decode(self, schema, obj):
        decoded = schema.decode(fake.RESPONSE, fake.encode(schema, fake.RESPONSE, obj))
        raw = json.dumps(decoded)
        for v in PRIVATE_VALUES:
            if v in json.dumps(obj):
                self.assertIn(v, raw)                       # the decoder hands it over: the test is not empty
        return decoded

    def assertNoPrivateValue(self, snapshot):
        text = json.dumps(snapshot)
        for v in PRIVATE_VALUES:
            self.assertNotIn(v, text)
            self.assertNotIn(v.encode("utf-8").hex(), text)  # nor as the hex of a raw field
        flat = rd.flatten(snapshot["other"])
        for p in rd.PRIVATE_PATHS:
            names = [re.sub(r"\[\d+\]", "", k) for k in flat]    # a list's items as one name
            self.assertFalse([k for k in names if k == p or k.startswith(p + ".")], p)

    def test_the_four_paths_and_no_table_entry_names_one(self):
        self.assertEqual(rd.PRIVATE_PATHS, ("actor.state.player_name",
                                            "actor.state.tracked_contract.details.contract_id",
                                            "game.debug.shard_id", "game.debug.shard_name"))
        self.assertFalse([e.name for e in rd.TABLE if e.field in rd.PRIVATE_PATHS])

    def test_none_of_the_four_leaves_build_on_a_5_0_layout(self):
        schema = five_oh_schema()
        r = rd.Readings(schema, fake.RESPONSE)
        decoded = self.decode(schema, five_oh_message())
        before = json.dumps(decoded, sort_keys=True)
        out = r.build(decoded)
        self.assertNoPrivateValue(out)
        flat = rd.flatten(out["other"])                     # a neighbor of each is still there
        self.assertEqual(out["readings"]["crime_stat"], 2)  # a reading since stage B1, so not in `other`
        self.assertEqual(flat["actor.state.tracked_contract.details.title"], "TEST_Contract")
        self.assertEqual(flat["actor.state.tracked_contract.revision"], 3)
        self.assertEqual(out["readings"]["debug_fps"], 60.0)   # as crime_stat
        self.assertIs(out["readings"]["menu_open"], True)    # as crime_stat
        self.assertEqual((out["readings"]["balance_auec"], out["readings"]["seat"]), (4321, "TEST_Seat"))
        self.assertEqual(json.dumps(decoded, sort_keys=True), before)   # the decoded tree is not changed
        for p in rd.PRIVATE_PATHS:                          # the layout declares all four
            self.assertIsNotNone(r._resolve(p), p)

    def test_a_message_of_private_fields_alone_leaves_no_empty_message(self):
        schema = five_oh_schema()
        obj = {"actor": {"state": {"player_name": PLAYER, "tracked_contract": {"details": {"contract_id": CONTRACT}}}},
               "game": {"debug": {"shard_id": SHARD_ID, "shard_name": SHARD_NAME}}}
        out = rd.Readings(schema, fake.RESPONSE).build(self.decode(schema, obj))
        self.assertEqual(out["other"], {})
        self.assertNoPrivateValue(out)

    def test_through_a_repeated_field(self):
        schema = five_oh_schema(repeated_contract=True)
        contracts = [{"revision": 1, "details": {"contract_id": CONTRACT, "title": "TEST_One"}},
                     {"details": {"contract_id": "contract-0002"}}]
        decoded = self.decode(schema, five_oh_message(contract=contracts))
        before = json.dumps(decoded, sort_keys=True)
        out = rd.Readings(schema, fake.RESPONSE).build(decoded)
        self.assertNoPrivateValue(out)
        self.assertNotIn("contract-0002", json.dumps(out))
        self.assertEqual(out["other"]["actor"]["state"]["tracked_contract"],
                         [{"revision": 1, "details": {"title": "TEST_One"}}, {}])   # items keep their places
        self.assertEqual(json.dumps(decoded, sort_keys=True), before)

    def test_a_table_entry_naming_one_is_never_a_reading(self):
        schema = five_oh_schema()
        table = [rd._e("handle", "actor.state.player_name", "text"),
                 rd._e("shard", "game.debug.shard_name", "text", ("withhold",)),
                 rd._e("balance_auec", "actor.state.uec_balance", "aUEC")]
        r = rd.Readings(schema, fake.RESPONSE, table=table)
        self.assertEqual(sorted(r.info), ["balance_auec"])
        self.assertEqual(r.missing, [])
        out = r.build(self.decode(schema, five_oh_message()))
        self.assertEqual((out["readings"], out["withheld"]), ({"balance_auec": 4321}, {}))
        self.assertNoPrivateValue(out)


# A 4.10 message, every kind of field of the fake 4.10 layout; MAIN_SNAPSHOT is what build() gave for it on
# main at 74c5453, before the private paths (computed from that commit's telemetry_readings.py). A change of
# the table changes its readings: compute it again from the commit before the change, never from the change.
# Stage EM (plan T1049, 2026-12-19) moved four fields of it out of `other` by hand, with the values the
# message above gives them: `coupled_available`, `esp_available`, `health_max`, `weapon_preset_index`.
RICH_4_10 = {
    "actor": {"state": {"locomotion": "SEATED", "seat_name": "TEST_Seat", "uec_balance": 4321},
              "vitals": {"health": {"current": 80.0, "max": 100.0}, "readings": [1.5, 2.5]}},
    "vehicle": {"state": {"name": "TEST_Ship_1000", "class_name": "TEST_Ship", "manufacturer": "TEST_Maker",
                          "type": "SPACESHIP", "lights_enabled": True, "annunciators": {"pwr": "NOMINAL", "qdrv": "OFF"},
                          "flight": {"state": {"is_landed": False, "gear": "RETRACTED", "vtol": "DEPLOYED"},
                                     "settings": {"ifcs_coupled": {"enabled": True, "active": True},
                                                  "ifcs_esp": {"enabled": True, "active": False},
                                                  "flight_light_amplification": True},
                                     "instruments": {"speed": 101.0, "hydrogen_fuel": 0.5,
                                                     "g_meter": {"current": 1.5, "max": 9.0},
                                                     "altitude": 1200.0, "heading": 90.0}},
                          "power": {"powerplants": True, "engines": True, "coolers": True}}},
    "weapons": {"preset_index": 2, "preset_name": "TEST_Preset",
                "countermeasures": [{"type": "DECOY", "amount": 24}, {"type": "NOISE", "amount": 6}]},
    "events": {"events": [{"type": "ACTOR_ENTER_SEAT"}]}}

MAIN_SNAPSHOT = {
    "events": ["ACTOR_ENTER_SEAT"],
    "other": {"actor": {"vitals": {"readings": [1.5, 2.5]}}},
    "readings": {
        "altitude_m": 1200.0, "balance_auec": 4321, "coupled": True, "decoys": 24, "esp": False,
        "fuel_hydrogen_frac": 0.5, "fuel_quantum_frac": None, "g_force": 1.5, "g_limit": 9.0, "gear": "RETRACTED",
        "heading_deg": 90.0, "health": 80.0, "in_vehicle": True, "landed": False, "light_amplification": True,
        "lights_on": True, "locomotion": "SEATED", "noise": 6, "power_coolers": True, "power_engines": True,
        "power_gravity_generators": False, "power_life_support": False, "power_powerplants": True,
        "power_sensors": False, "power_shield_emitters": False, "power_shield_generators": False,
        "power_weapons": False, "seat": "TEST_Seat", "speed_mps": 101.0, "vehicle_class": "TEST_Ship",
        "vehicle_entity": "TEST_Ship_1000", "vehicle_manufacturer": "TEST_Maker", "vehicle_type": "SPACESHIP",
        "warn_cool": None, "warn_hit": None, "warn_misl": None, "warn_prox": None, "warn_pwr": "NOMINAL",
        "warn_qdrv": "OFF", "warn_radr": None, "warn_shld": None, "warn_thr": None, "warn_wpn": None,
        "weapon_preset": "TEST_Preset",
        "coupled_available": True, "esp_available": True, "health_max": 100.0, "weapon_preset_index": 2},
    "source": "telemetry",
    "withheld": {"vtol": "DEPLOYED"}}


class FourTenUnchangedTest(unittest.TestCase):
    def setUp(self):
        self.schema = fake.make_schema()
        self.r = rd.Readings(self.schema, fake.RESPONSE)

    def decoded(self, msg):
        return self.schema.decode(fake.RESPONSE, msg)

    def test_the_4_10_layout_declares_none_of_the_four(self):
        for p in rd.PRIVATE_PATHS:
            self.assertIsNone(self.r._resolve(p), p)

    def test_a_4_10_message_builds_as_on_main(self):
        out = self.r.build(self.decoded(fake.encode(self.schema, fake.RESPONSE, RICH_4_10)))
        self.assertEqual(out, MAIN_SNAPSHOT)

    def test_the_drop_changes_no_4_10_snapshot(self):
        msgs = [fake.encode(self.schema, fake.RESPONSE, RICH_4_10), fake.snapshot(self.schema),
                fake.snapshot(self.schema, n=1, event="ACTOR_DEAD"), fake.snapshot(self.schema, seated=False)]
        for msg in msgs:
            got = self.r.build(self.decoded(msg))
            with mock.patch.object(rd, "_PRIVATE", ()):
                plain = self.r.build(self.decoded(msg))
            self.assertEqual(got, plain)
            self.assertEqual(bool(got["other"]), msg is msgs[0], "the first has a field no entry names")


if __name__ == "__main__":
    unittest.main()
