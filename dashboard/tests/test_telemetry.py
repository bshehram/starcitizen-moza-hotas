"""The telemetry reader against a fake game server over a real socket on 127.0.0.1 (stage 6):
a normal stream, and every failure ending in a clean retry or a clean stop, never an
exception out of the reader and never a busy loop. All data is synthetic.

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES): `wait_for`, and the ideas of
several tests, come from CSR's tests (commit ba6dad0), each marked where it sits. The rest of
this file is this project's own.

Every test is short: the game may be running on this PC while the suite runs.
"""
import json
import os
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_telemetry_fake as fake
import test_telemetry_proto as tp

from scdash import telemetry as tm
from scdash import telemetry_auth as ta
from scdash import telemetry_h2 as h2
from scdash import telemetry_proto as proto

FAST = ((5.0, 0.2), (None, 0.4))          # a quick retry ladder for tests


# From CSR tests/test_tlm_recorder.py lines 18-24 (`wait_for`). Changed: the monotonic clock
# and a step argument.
def wait_for(cond, timeout=5.0, step=0.02):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(step)
    return cond()


class ThreadErrors:
    """Collects exceptions raised in any thread while active."""

    def __enter__(self):
        self.errors = []
        self._old = threading.excepthook
        threading.excepthook = lambda args: self.errors.append(args.exc_value)
        return self

    def __exit__(self, *exc):
        threading.excepthook = self._old


class ReaderCase(unittest.TestCase):
    def setUp(self):
        self.schema = fake.make_schema()
        self.errs = ThreadErrors().__enter__()
        self.readers = []

    def tearDown(self):
        for r in self.readers:
            r.stop()
            self.assertTrue(r.join(5), "reader thread did not end")
        self.errs.__exit__()
        self.assertEqual(self.errs.errors, [], "an exception escaped a thread")

    def reader(self, port, **kw):
        kw.setdefault("retry_steps", FAST)
        kw.setdefault("read_timeout", 0.2)
        r = tm.TelemetryReader(schema=kw.pop("schema", self.schema), port=port, **kw)
        self.readers.append(r)
        return r

    def assertOnlyStreamPath(self, srv):
        self.assertTrue(srv.paths, "the server saw no request")
        self.assertEqual(set(srv.paths), {h2.STREAM_PATH})


class NormalStreamTest(ReaderCase):
    def test_readings_at_18_a_second(self):
        msgs = [fake.snapshot(self.schema, n=i) for i in range(18)]
        msgs[5] = fake.snapshot(self.schema, n=5, event="ACTOR_ENTER_SEAT")
        with fake.FakeServer(msgs, rate=18.0) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["snapshots"] >= 36, 5))
            snap, age = r.latest()
            self.assertIsNotNone(snap)
            self.assertLess(age, 1.0)
            rd = snap["readings"]
            self.assertEqual(rd["balance_auec"], 123456)
            self.assertEqual(rd["vehicle_class"], "TEST_Ship")
            self.assertTrue(rd["in_vehicle"])
            self.assertEqual(rd["locomotion"], "SEATED")
            self.assertEqual(rd["gear"], "RETRACTED")
            self.assertEqual(rd["fuel_hydrogen_frac"], 0.75)
            self.assertIsNone(rd["altitude_m"])               # FLT_MAX means none
            self.assertIsNone(rd["fuel_quantum_frac"])        # 0 means none
            self.assertEqual((rd["decoys"], rd["noise"]), (24, 6))
            self.assertTrue(rd["power_engines"])
            self.assertFalse(rd["power_weapons"])            # not sent = false
            self.assertEqual(rd["warn_prox"], "MAJOR_ON")
            self.assertIsNone(rd["warn_wpn"])                 # not sent: UNSPECIFIED, shown as none
            self.assertGreaterEqual(rd["speed_mps"], 100.0)
            self.assertNotIn("vtol", rd)
            self.assertEqual(snap["withheld"], {"vtol": "DEPLOYED"})
            self.assertEqual(snap["schema"], self.schema.hash)
            self.assertEqual((snap["source"], snap["stale"]), ("telemetry", False))
            # The same snapshot object while nothing newer arrived is fine; a newer one decodes.
            self.assertTrue(wait_for(lambda: r.latest()[0] is not snap, 2))
            events = r.take_events()
            self.assertTrue(events)
            for e in events:
                self.assertEqual((e["source"], e["kind"], e["name"]),
                                 ("telemetry", "telemetry.ACTOR_ENTER_SEAT", "ACTOR_ENTER_SEAT"))
            self.assertEqual(r.take_events(), [])
            st = r.status()
            self.assertEqual(st["state"], "streaming")
            self.assertTrue(st["connected"])
            self.assertEqual(st["decode_errors"], 0)
            self.assertGreater(st["bytes"], 36 * 100)
            self.assertEqual(st["connects"], 1)
            self.assertIn("shield_level", st["missing_readings"])
            r.stop()
            self.assertTrue(r.join(3))
            self.assertEqual(r.latest(), (None, None))       # live readings go with the stream
            self.assertEqual(r.status()["state"], "stopped")
            self.assertOnlyStreamPath(srv)

    def test_decodes_only_when_asked(self):
        calls = []
        real = self.schema.decode_safe
        self.schema.decode_safe = lambda *a: (calls.append(a[0]), real(*a))[1]
        msgs = [fake.snapshot(self.schema, n=i) for i in range(5)]
        with fake.FakeServer(msgs, rate=18.0) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["snapshots"] >= 18, 5))
            self.assertEqual(calls, [])                      # 18 snapshots, nothing decoded
            r.latest()
            self.assertEqual(len(calls), 1)
            # A hundred asks in a row decode at most once per snapshot that arrived meanwhile.
            a, sa = len(calls), r.status()["snapshots"]
            for _ in range(100):
                r.latest()
            b, sb = len(calls), r.status()["snapshots"]
            self.assertLessEqual(b - a, sb - sa + 1)

    def test_rate_is_about_what_the_server_sends(self):
        msgs = [fake.snapshot(self.schema, n=i) for i in range(4)]
        with fake.FakeServer(msgs, rate=18.0) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["snapshots"] > 0, 5))
            n0, t0 = r.status()["snapshots"], time.monotonic()
            time.sleep(2.0)
            rate = (r.status()["snapshots"] - n0) / (time.monotonic() - t0)
            self.assertGreater(rate, 14)
            self.assertLess(rate, 22)

    def test_a_new_patch_field_shows_without_code_changes(self):
        schema = fake.make_schema(with_shields=True)
        msgs = [fake.snapshot(schema, extra_vehicle={"shields": {"level": 0.5, "faces": [1.0, 0.25]}})]
        with fake.FakeServer(msgs) as srv:
            r = self.reader(srv.port, schema=schema)
            r.start()
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            snap, _ = r.latest()
            self.assertEqual(snap["readings"]["shield_level"], 0.5)
            self.assertEqual(snap["readings"]["shield_faces"], [1.0, 0.25])
            self.assertNotIn("shield_level", r.status()["missing_readings"])

    def test_on_foot_has_no_ship_readings(self):
        msgs = [fake.snapshot(self.schema, seated=False)]
        with fake.FakeServer(msgs) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            rd = r.latest()[0]["readings"]
            self.assertFalse(rd["in_vehicle"])
            self.assertNotIn("speed_mps", rd)
            self.assertNotIn("decoys", rd)
            self.assertEqual(rd["locomotion"], "ON_FOOT")


class FailureTest(ReaderCase):
    def _retries_cleanly(self, mode, reason_part, min_connects=2, protocol=False, **srv_kw):
        msgs = [fake.snapshot(self.schema)]
        with fake.FakeServer(msgs, modes=(mode,), **srv_kw) as srv:
            r = self.reader(srv.port, silent_s=0.6)
            c0 = time.process_time()
            r.start()
            ok = wait_for(lambda: srv.connections >= min_connects, 6)
            cpu = time.process_time() - c0
            st = r.status()
            self.assertTrue(ok, "no retry after %s: %s" % (mode, st))
            self.assertNotEqual(st["state"], "stopped")
            if protocol:
                self.assertGreaterEqual(st["protocol_errors"], 1)
            self.assertLess(cpu, 1.5, "busy loop? %.2f s of CPU" % cpu)
            self.assertTrue(wait_for(lambda: reason_part in r.status()["reason"]
                                     or reason_part in repr(r.status()), 4), r.status())
            if mode not in ("garbage", "refuse"):
                self.assertOnlyStreamPath(srv)
        return r

    # From CSR tests/test_tlm_recorder.py lines 131-150 (`test_off_after_refusals`): the idea.
    def test_refused_connection_retries_on_the_ladder(self):
        # Windows takes about 2 s to refuse a connection to a closed loopback port (it retries
        # the SYN), so the connect timeout is what bounds an attempt here.
        port = fake.free_port()
        r = self.reader(port, connect_timeout=0.3)
        c0 = time.process_time()
        r.start()
        self.assertTrue(wait_for(lambda: r.status()["refusals"] >= 2, 5))
        time.sleep(1.0)
        st = r.status()
        self.assertEqual(st["state"], "waiting")
        self.assertIn("no answer", st["reason"])
        # At most one try per 0.2 s delay plus 0.3 s timeout: never a tight loop.
        self.assertLessEqual(st["refusals"], 12)
        self.assertLess(time.process_time() - c0, 0.5)
        self.assertFalse(r.connected)
        self.assertEqual(r.latest(), (None, None))

    def test_stream_that_stops_mid_message(self):
        msgs = [fake.snapshot(self.schema, n=i) for i in range(3)]
        with fake.FakeServer(msgs, modes=("cut", "normal")) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: srv.connections >= 2 and r.latest()[0] is not None, 6))
            self.assertGreaterEqual(r.status()["connects"], 2)
            self.assertGreaterEqual(r.status()["reconnects"], 1)
            self.assertOnlyStreamPath(srv)

    def test_garbage_bytes(self):
        self._retries_cleanly("garbage", "", protocol=False)

    def test_oversized_message(self):
        self._retries_cleanly("oversized", "message too large", protocol=True)

    # From CSR tests/test_tlm_recorder.py lines 262-272 (`test_silent_past_limit_reconnects`): the idea.
    def test_silent_server_is_dropped_and_retried(self):
        r = self._retries_cleanly("silent", "silent")
        self.assertEqual(r.status()["snapshots"], 0)

    def test_server_dripping_bytes_counts_as_silent(self):
        self._retries_cleanly("drip", "silent")

    def test_server_trickling_bytes_cannot_spin_the_reader(self):
        self._retries_cleanly("trickle", "flood", protocol=True)

    def test_trailers_only_answer_keeps_only_the_status_code(self):
        r = self._retries_cleanly("trailers", "grpc-status 12")
        self.assertNotIn("EVIL", json.dumps(r.status()))

    def test_retry_waits_between_attempts(self):
        # A server that accepts and closes at once. With the real ladder (5 s first), 2 s give
        # one connection; with the test ladder (0.2 s), at most one per 0.2 s. A zero wait
        # made over a thousand in this time.
        with fake.FakeServer([fake.snapshot(self.schema)], modes=("refuse",)) as srv:
            r = self.reader(srv.port, retry_steps=tm.RETRY_STEPS)
            r.start()
            time.sleep(2.0)
            self.assertEqual(srv.connections, 1)
            r.stop()
            r.join(3)
        with fake.FakeServer([fake.snapshot(self.schema)], modes=("refuse",)) as srv:
            r = self.reader(srv.port)
            r.start()
            time.sleep(2.0)
            self.assertGreaterEqual(srv.connections, 2)
            self.assertLessEqual(srv.connections, 12)

    def test_status_carries_no_values(self):
        msgs = [fake.snapshot(self.schema, balance=987654321)]
        with fake.FakeServer(msgs) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            self.assertEqual(r.latest()[0]["readings"]["balance_auec"], 987654321)
            text = json.dumps(r.status())
            for private in ("987654321", "TEST_Ship"):
                self.assertNotIn(private, text)

    def test_ping_flood(self):
        self._retries_cleanly("pingflood", "flood", protocol=True)

    def test_goaway(self):
        self._retries_cleanly("goaway", "GOAWAY")

    def test_frame_over_16_kb(self):
        self._retries_cleanly("bigframe", "frame too large", protocol=True)

    def test_server_push(self):
        self._retries_cleanly("push", "push promise", protocol=True)

    def test_data_before_headers(self):
        self._retries_cleanly("nodheaders", "data before headers", protocol=True)

    def test_compressed_message(self):
        self._retries_cleanly("compressed", "compressed", protocol=True)

    def test_connection_closed_at_once(self):
        self._retries_cleanly("refuse", "")

    def test_server_that_offers_other_methods(self):
        schema = fake.make_schema(other_methods=True)
        self.assertEqual(len(schema.services[fake.PKG + ".GameTelemetryService"]), 3)
        with fake.FakeServer([fake.snapshot(schema)]) as srv:
            r = self.reader(srv.port, schema=schema)
            r.start()
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            r.stop()
            r.join(3)
            self.assertOnlyStreamPath(srv)

    # From CSR tests/test_tlm_recorder.py lines 183-194 (`test_no_schema`): the idea.
    def test_build_without_the_stream_method_never_connects(self):
        schema = fake.make_schema(streaming=False)
        with fake.FakeServer([fake.snapshot(schema)]) as srv:
            r = self.reader(srv.port, schema=schema)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["state"] == "no-schema", 3))
            time.sleep(0.5)
            self.assertEqual(srv.connections, 0)

    # From CSR tests/test_tlm_recorder.py lines 208-219 (`test_idle_when_game_not_running`): the idea.
    def test_game_not_running_means_no_connection(self):
        with fake.FakeServer([fake.snapshot(self.schema)]) as srv:
            r = self.reader(srv.port, game_running=lambda: False)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["state"] == "idle", 3))
            time.sleep(0.5)
            self.assertEqual(srv.connections, 0)

    # From CSR tests/test_tlm_recorder.py lines 220-238 (`test_loop_survives_errors`): the idea.
    def test_game_running_check_that_raises_is_ignored(self):
        def boom():
            raise RuntimeError("no process list")
        with fake.FakeServer([fake.snapshot(self.schema)]) as srv:
            r = self.reader(srv.port, game_running=boom)
            r.start()
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))


class Gate:
    """A `game_running` the test can close: one attribute read, as `Readouts.allowed` is."""

    def __init__(self, on=True):
        self.on = on

    def __call__(self):
        return self.on


def no_socket():
    """A stand-in for h2.GrpcStream that opens nothing: (the class, the ports it was made for).
    Its connect fails as a refused port does, so the reader goes on retrying."""
    made = []

    class Stream:
        def __init__(self, port, **kw):
            made.append(port)

        def connect(self):
            raise OSError("no socket in this test")

        def close(self):
            pass
    return Stream, made


class GateTest(ReaderCase):
    """Stage 6b-A2: the gate (`game_running`; `Readouts.allowed` in the service) is asked again
    after the schema load, right before the socket, and every GATE_S while connected (the T036
    review, F6: one attempt was made after the gate had closed in the load, and a connected
    reader read on for 8.1 s after it closed)."""

    def run_loading(self, during, gate):
        """A reader with no schema given, and a load_schema that runs `during(reader)` inside
        the load before it hands the fake's schema back (as a scan of the program file would);
        h2.GrpcStream replaced by `no_socket()`. Returns the reader, the load's `allow`
        arguments and the ports a stream was made for."""
        Stream, made = no_socket()
        calls, box = [], []

        def load(exe, cache, allow, **kw):
            calls.append(allow)
            during(box[0])
            return self.schema, "read"
        with lib.TempDir() as tmp:
            with mock.patch.object(proto, "load_schema", load), mock.patch.object(h2, "GrpcStream", Stream):
                r = self.reader(fake.free_port(), schema=None, exe_path=str(tmp / "StarCitizen.exe"),
                                cache_path=str(tmp / "schema.json"), game_running=gate)
                box.append(r)
                r.start()
                self.assertTrue(wait_for(lambda: calls and (made or r.status()["state"] == "idle"), 5),
                                r.status())
                time.sleep(0.5)
                st = r.status()                         # before the stop, which says "stopped"
                r.stop()
                self.assertTrue(r.join(3))              # inside the patch: the stand-ins to the end
        return st, calls, made

    def test_the_gate_closing_during_the_schema_load_makes_no_stream(self):
        gate = Gate()
        st, calls, made = self.run_loading(lambda rd: setattr(gate, "on", False), gate)
        self.assertEqual(calls, [True])                 # the load ran with the gate open
        self.assertEqual(made, [], "a stream was made after the gate closed")
        self.assertEqual((st["state"], st["reason"]), ("idle", "game not running"))
        self.assertEqual((st["connects"], st["refusals"]), (0, 0))

    def test_a_port_announced_during_the_schema_load_is_the_one_used(self):
        new = fake.free_port()
        st, calls, made = self.run_loading(lambda rd: rd.set_port(new), Gate())
        self.assertEqual(calls, [True])
        self.assertTrue(made, st)
        self.assertEqual(set(made), {new})
        self.assertEqual(st["port"], new)

    def test_a_closed_gate_ends_a_connection_within_about_a_second(self):
        self.closed_gate_ends_the_connection(("normal",))

    def test_a_closed_gate_ends_a_silent_connection_too(self):
        # Connected, the headers sent, then nothing (well inside SILENT_S): the gate is asked
        # on time whether messages come or not (the T048 review: no test had it).
        self.closed_gate_ends_the_connection(("silent",))

    def closed_gate_ends_the_connection(self, modes):
        gate = Gate()
        with fake.FakeServer([fake.snapshot(self.schema)], rate=18.0, modes=modes) as srv:
            # The real read timeout: the wait for a closed gate is GATE_S plus at most one poll.
            r = self.reader(srv.port, game_running=gate, read_timeout=tm.READ_TIMEOUT_S)
            r.start()
            if modes == ("silent",):
                self.assertTrue(wait_for(lambda: r.connected, 5), r.status())
                time.sleep(0.5)                           # past the connect, into the reads
                self.assertTrue(r.connected and r.latest()[0] is None, r.status())
            else:
                self.assertTrue(wait_for(lambda: r.connected and r.latest()[0] is not None, 5), r.status())
            seen = srv.connections
            gate.on = False
            t0 = time.monotonic()
            gone = wait_for(lambda: not r.connected, 2.5, step=0.01)
            self.assertTrue(gone, "still connected %.1f s after the gate closed" % (time.monotonic() - t0))
            self.assertEqual(r.status()["reason"], "game not running")
            self.assertEqual(r.latest(), (None, None))
            time.sleep(3.0)                               # the test ladder retries every 0.2 s
            self.assertEqual(srv.connections, seen, "connected again behind a closed gate")
            self.assertFalse(r.connected)
            self.assertEqual(r.status()["state"], "idle")


class CapsTest(ReaderCase):
    """Item by item, a hostile or broken server cannot make the reader use more than a few
    seconds of a core, more than a little memory, or block the caller."""

    def test_events_flood_is_capped(self):
        # 40 empty events per snapshot (under every cap), 50 snapshots a second: at most 16 a
        # snapshot and 64 a call come out, the rest are counted.
        msg = fake.ld(5, fake.ld(1, b"") * 40) + fake.snapshot(self.schema)
        with fake.FakeServer([msg], rate=50.0) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["snapshots"] >= 60, 5))
            t0 = time.perf_counter()
            events = r.take_events()
            took = time.perf_counter() - t0
            self.assertEqual(len(events), tm.MAX_EVENTS_PER_CALL)
            self.assertLess(took, 0.5)
            self.assertGreater(r.status()["events_dropped"], 0)
            self.assertLessEqual(len(r._events_raw), tm.EVENT_KEEP)

    def test_events_part_over_2_kb_drops_the_connection(self):
        msg = fake.ld(5, fake.ld(1, b"") * 1100) + fake.snapshot(self.schema)
        with fake.FakeServer([msg], rate=18.0) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: "events part too large" in r.status()["reason"]
                                     or srv.connections >= 2, 5), r.status())
            self.assertGreaterEqual(r.status()["protocol_errors"], 1)
            self.assertEqual(r.take_events(), [])

    def test_many_top_level_fields_drop_the_connection(self):
        msg = fake.vi(1, 1) * (tm.MAX_TOP_FIELDS + 1)
        with fake.FakeServer([msg], rate=18.0) as srv:
            r = self.reader(srv.port)
            c0 = time.process_time()
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["protocol_errors"] >= 1, 5), r.status())
            self.assertIn("too many top-level fields", r.status()["reason"])
            self.assertLess(time.process_time() - c0, 1.0)

    def test_field_flood_is_dropped_at_once(self):
        # The reviewer's flood: 30 KB messages of 2-byte top-level fields, back to back. The
        # first message breaks the top-level cap.
        msg = fake.vi(1, 1) * 15_000
        with fake.FakeServer([msg], modes=("blast",)) as srv:
            r = self.reader(srv.port)
            c0 = time.process_time()
            r.start()
            self.assertTrue(wait_for(lambda: "too many top-level fields" in r.status()["reason"], 5),
                            r.status())
            self.assertEqual(r.status()["snapshots"], 0)
            r.stop()
            r.join(3)
            self.assertLess(time.process_time() - c0, 2.0)

    def test_nested_field_flood_trips_the_byte_cap(self):
        # The same 2-byte fields inside one top-level field: every cap but bytes a second holds.
        msg = fake.ld(6, fake.vi(1, 1) * 15_000)
        with fake.FakeServer([msg], modes=("blast",)) as srv:
            r = self.reader(srv.port)
            c0, w0 = time.process_time(), time.monotonic()
            r.start()
            self.assertTrue(wait_for(lambda: "flood" in r.status()["reason"], 5), r.status())
            self.assertLess(time.monotonic() - w0, 3.0)
            r.stop()
            r.join(3)
            self.assertLess(time.process_time() - c0, 2.0)
            t0 = time.perf_counter()
            r.latest()                           # nothing kept after the drop: nothing to decode
            self.assertLess(time.perf_counter() - t0, 0.05)

    def test_message_rate_cap(self):
        # Tiny snapshots back to back: far over 100 a second.
        with fake.FakeServer([fake.snapshot(self.schema, seated=False)], modes=("blast",)) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: "flood" in r.status()["reason"], 5), r.status())

    def test_message_over_32_kb(self):
        msgs = [fake.vi(1, 1) * 17_000]          # 34 KB
        with fake.FakeServer(msgs, rate=5.0) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(lambda: "message too large" in r.status()["reason"], 5), r.status())

    def test_a_snapshot_that_fails_to_decode_is_not_retried(self):
        # Well-formed at the top level, broken inside: kept as newest, fails in latest().
        bad = fake.ld(3, b"\xff\xff\xff")
        calls = []
        real = self.schema.decode_safe
        self.schema.decode_safe = lambda *a: (calls.append(a[0]), real(*a))[1]
        with fake.FakeServer([bad], rate=0.2) as srv:            # one message, then 5 s quiet
            r = self.reader(srv.port, stale_s=10)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["snapshots"] >= 1, 5))
            for _ in range(50):
                self.assertIsNone(r.latest()[0])
            self.assertEqual(len(calls), 1)
            self.assertEqual(r.status()["decode_errors"], 1)

    def test_latest_goes_stale_while_connected_but_silent(self):
        # From CSR tests/test_tlm_recorder.py lines 239-272 (the silent-stream tests): the idea.
        with fake.FakeServer([fake.snapshot(self.schema)], rate=0.2) as srv:   # one, then 5 s quiet
            r = self.reader(srv.port, stale_s=0.3, silent_s=30)
            r.start()
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            self.assertTrue(r.connected)
            self.assertTrue(wait_for(lambda: r.latest()[0] is None, 2))
            snap, age = r.latest()
            self.assertIsNone(snap)
            self.assertGreater(age, 0.3)
            old, _ = r.latest(allow_stale=True)
            self.assertTrue(old["stale"])
            self.assertTrue(r.connected)


class LifecycleTest(ReaderCase):
    def test_stop_at_any_moment(self):
        msgs = [fake.snapshot(self.schema, n=i) for i in range(5)]
        with fake.FakeServer(msgs) as srv:
            for delay in (0.0, 0.001, 0.01, 0.05, 0.1, 0.3):
                r = self.reader(srv.port)
                r.start()
                time.sleep(delay)
                t0 = time.monotonic()
                r.stop()
                self.assertLess(time.monotonic() - t0, 0.1, "stop() blocked")
                r.stop()                         # twice is fine
                self.assertTrue(r.join(3))
                self.assertFalse(r.connected)

    def test_stop_ends_a_connect_in_progress(self):
        # A refused loopback connect takes about 2 s on Windows; stop() must not wait for it.
        r = self.reader(fake.free_port(), connect_timeout=5.0)
        r.start()
        self.assertTrue(wait_for(lambda: r._connecting is not None, 3))
        t0 = time.monotonic()
        r.stop()
        self.assertTrue(r.join(1.0))
        self.assertLess(time.monotonic() - t0, 1.0)

    # From CSR tests/test_tlm_recorder.py lines 396-406 (`test_start_after_stop_runs`): the idea.
    def test_start_twice_and_restart_after_stop(self):
        with fake.FakeServer([fake.snapshot(self.schema)]) as srv:
            r = self.reader(srv.port)
            r.start()
            r.start()                            # no second thread
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            self.assertEqual(sum(t.name == "scdash-telemetry" and t.is_alive()
                                 for t in threading.enumerate()), 1)
            r.stop()
            t0 = time.monotonic()
            r.start()                            # right after stop: must not block
            self.assertLess(time.monotonic() - t0, 0.1)
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            self.assertOnlyStreamPath(srv)

    def test_stop_before_start_and_status_when_never_started(self):
        r = self.reader(fake.free_port())
        r.stop()
        self.assertEqual(r.status()["state"], "stopped")
        self.assertEqual(r.latest(), (None, None))
        self.assertEqual(r.take_events(), [])

    def test_set_port_wakes_the_reader(self):
        with fake.FakeServer([fake.snapshot(self.schema)]) as srv:
            r = self.reader(fake.free_port(), retry_steps=((None, 30.0),), connect_timeout=0.3)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["refusals"] >= 1, 3))
            r.set_port(srv.port)                 # would otherwise wait 30 s
            self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
            self.assertEqual(r.status()["port"], srv.port)

    def test_bad_ports_are_ignored(self):
        r = self.reader(None)
        for bad in (0, 70000, -1, "2942", True, None, 2942.0):
            r.set_port(bad)
        self.assertEqual(r.status()["port"], tm.DEFAULT_PORT)


class CaptureTest(ReaderCase):
    def test_capture_writes_every_message_and_replays(self):
        msgs = [fake.snapshot(self.schema, n=i) for i in range(6)]
        with fake.FakeServer(msgs, rate=30.0) as srv, lib.TempDir() as tmp:
            res = tm.capture(seconds=1.0, port=srv.port, out_dir=tmp, schema=self.schema,
                             read_timeout=0.2)
            self.assertEqual(res["reason"], "time")
            self.assertGreaterEqual(res["messages"], 20)
            self.assertTrue(res["path"].startswith(str(tmp)))
            header, records = tm.read_capture(res["path"])
            self.assertEqual(len(records), res["messages"])
            self.assertEqual(header["path"], h2.STREAM_PATH)
            self.assertEqual(records[0][1], msgs[0])
            schema = tm.schema_of_capture(header)
            self.assertEqual(schema.hash, self.schema.hash)
            self.assertOnlyStreamPath(srv)
            # The recording replays through the reader without the game.
            with fake.FakeServer([m for _, m in records], rate=18.0) as srv2:
                r = self.reader(srv2.port, schema=schema)
                r.start()
                self.assertTrue(wait_for(lambda: r.latest()[0] is not None, 5))
                self.assertEqual(r.latest()[0]["readings"]["vehicle_class"], "TEST_Ship")

    def test_capture_refuses_a_bad_port(self):
        with lib.TempDir() as tmp:
            for bad in (True, False, None, "2942", 0, -1, 70000, 2942.0):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    tm.capture(seconds=0.1, port=bad, out_dir=tmp, schema=self.schema)
            self.assertEqual(list(tmp.iterdir()), [])

    def test_capture_with_no_stream(self):
        with lib.TempDir() as tmp:
            res = tm.capture(seconds=0.5, port=fake.free_port(), out_dir=tmp, schema=self.schema)
            self.assertEqual(list(tmp.iterdir()), [])
            self.assertIsNone(res["path"])
            self.assertIn("no answer", res["reason"])

    def test_capture_size_limit(self):
        msgs = [fake.snapshot(self.schema)]
        with fake.FakeServer(msgs, rate=50.0) as srv, lib.TempDir() as tmp:
            res = tm.capture(seconds=5.0, port=srv.port, out_dir=tmp, schema=self.schema,
                             max_bytes=12000, read_timeout=0.2)
            self.assertEqual(res["reason"], "size limit")
            self.assertLessEqual(res["bytes"], 12000)
            self.assertGreater(res["messages"], 0)
            res = tm.capture(seconds=5.0, port=srv.port, out_dir=tmp, schema=self.schema,
                             max_bytes=100, read_timeout=0.2)
            self.assertEqual((res["reason"], res["path"]), ("size limit", None))

    def test_read_capture_refuses_other_files(self):
        with lib.TempDir() as tmp:
            p = tmp / "x.sctlm"
            lib.write(p, b"not a capture")
            with self.assertRaises(ValueError):
                tm.read_capture(p)

# --------------------------------------------------------------------------- 5.0's passphrase
# Plan T981 stage A3: the reader asks `auth` before each attempt, sends a passphrase through
# telemetry_h2's bearer, and turns the game's answers into the states and waits of the plan's
# section 5.4. Every text is invented; no real profile is read and no real port is used.

CANARY = "canary-walnut-harbor"           # must appear in no status, reason, file or repr
WRONG_A = "wrong-otter-lantern"
WRONG_B = "wrong-heron-quarry"
REGENERATED = "regen-maple-comet"
NO_STAMP = {"profile": None, "user.cfg": None, "file": None}
STAMP_1 = {"profile": (1_700_000_000_000_000_000, 8000), "user.cfg": None, "file": None}
STAMP_2 = {"profile": (1_700_000_100_000_000_000, 8040), "user.cfg": None, "file": None}
# Today's values (the reader before stage A3, run against this fake's trailers-only answer on
# 2026-12-18), for the keys `status()` had then.
TODAY_MISSING = ["crew_role", "oxygen_frac", "hunger", "thirst", "body_temperature_c", "doors_open",
                 "doors_locked", "boost_engaged", "boost_reserves_frac", "boost_critical",
                 "radar_altitude_m", "vertical_speed_mps", "shield_level", "shield_faces", "hull_health",
                 "master_mode", "master_mode_spooled",
                 # stage B1 (plan T1009 5.3): 5.0's fields the table names since, absent from 4.10's layout
                 "qt_state", "qt_spool_frac", "qt_calibration_frac", "qt_eta_s", "qt_distance_m", "qt_destination",
                 "operator_mode", "crime_stat", "armistice", "jurisdiction", "game_state", "menu_open",
                 "debug_fps", "debug_frame_ms", "debug_main_ms", "debug_render_ms", "debug_gpu_ms",
                 "debug_vram_used_mb", "debug_vram_budget_mb", "debug_ping_ms", "debug_loss_pct", "debug_server_fps"]
TODAY_FIRST_FRAMES = [(h2.SETTINGS, 0, 0), (h2.WINDOW_UPDATE, 0, 0), (h2.HEADERS, h2.F_END_HEADERS, 1),
                      (h2.DATA, h2.F_END_STREAM, 1)]
NEW_KEYS = {"auth", "auth_source", "end_status", "end_class", "refused", "layout", "game_side"}


class FakeClock:
    """The reader's clock and its wait (`waiter`). Time moves only when the reader waits, by
    exactly the wait, and never past `limit`: a wait that would pass it parks (really waits)
    until the limit is raised or the event is set, so a test looks at the reader at a known
    moment."""

    def __init__(self, start=1000.0):
        self.now = start
        self.limit = start
        self.parked = threading.Event()
        self._cond = threading.Condition()

    def __call__(self):
        return self.now

    def wait(self, event, seconds):
        with self._cond:
            while self.now + seconds > self.limit + 1e-9 and not event.is_set():
                self.parked.set()
                self._cond.wait(0.02)
            self.parked.clear()
            if event.is_set():
                return True
            self.now += seconds
        time.sleep(0.001)
        return event.is_set()

    def release(self, limit):
        with self._cond:
            self.parked.clear()
            self.limit = limit
            self._cond.notify_all()

    def run_to(self, limit, timeout=30):
        """Let time run to `limit`, and wait (really) until the reader parks there."""
        self.release(limit)
        return wait_for(self.parked.is_set, timeout)


class FakeAuth:
    """auth() for the reader: the GameSide it is set to, and the fake time of every call."""

    def __init__(self, clock, *cands, stamp=None):
        self.clock = clock
        self.calls = []
        self.set(*cands, stamp=stamp)

    def set(self, *cands, stamp=None):
        self.side = ta.GameSide([(s, ta.Secret(t)) for s, t in cands], True, None, None, None, None,
                                "read", dict(stamp or NO_STAMP))

    def __call__(self):
        self.calls.append(self.clock())
        return self.side


class PassphraseTest(ReaderCase):
    """Each test ends (tearDown) with the canary check of done-when 8: the canary is in no
    `status()` taken while the test ran, no reason, no `repr` of the reader or of its
    attributes, and no file under the test's data folder."""

    def setUp(self):
        super().setUp()
        self.clock = FakeClock()
        self.tmp = lib.TempDir()
        self.data = self.tmp.__enter__()
        self.samples = []
        self._sampling = threading.Event()
        self._sampler = threading.Thread(target=self._sample, daemon=True)
        self._sampler.start()

    def _sample(self):
        while not self._sampling.wait(0.005):
            for r in list(self.readers):
                self.samples.append(json.dumps(r.status()))

    def tearDown(self):
        try:
            super().tearDown()
        finally:
            self._sampling.set()
            self._sampler.join(5)
            try:
                texts = self.samples + [json.dumps(r.status()) for r in self.readers]
                texts += [repr(r) for r in self.readers] + [repr(vars(r)) for r in self.readers]
                self.assertTrue(self.samples or not self.readers)
                for text in texts:
                    self.assertNotIn(CANARY, text)
                for f in self.data.rglob("*"):
                    if f.is_file():
                        self.assertNotIn(CANARY.encode("ascii"), f.read_bytes(), f)
            finally:
                self.tmp.__exit__(None, None, None)

    def reader(self, port, **kw):
        kw.setdefault("retry_steps", tm.RETRY_STEPS)
        return super().reader(port, clock=self.clock, waiter=self.clock.wait,
                              cache_path=self.data / "telemetry" / "schema.json", **kw)

    def connect_times(self):
        """The fake time of every connection the reader opens, in order."""
        real = h2.GrpcStream.connect
        times = []

        def connect(stream):
            times.append(self.clock.now)
            return real(stream)
        patch = mock.patch.object(h2.GrpcStream, "connect", connect)
        patch.start()
        self.addCleanup(patch.stop)
        return times

    def snaps(self):
        return [fake.snapshot(self.schema, n=i) for i in range(3)]

    # 1
    def test_without_auth_the_request_and_status_are_todays(self):
        times = self.connect_times()
        with fake.FakeServer(self.snaps(), modes=("trailers",), record_global=False) as srv:
            r = self.reader(srv.port)
            r.start()
            self.assertTrue(wait_for(self.clock.parked.is_set, 5))
            st = r.status()
            today = {"source": "telemetry", "state": "waiting", "reason": "ended by the game (grpc-status 12)",
                     "port": srv.port, "bytes": 98, "snapshots": 0, "decode_errors": 0, "protocol_errors": 0,
                     "connects": 1, "reconnects": 0, "refusals": 0, "events": 0, "events_dropped": 0,
                     "schema": self.schema.hash, "schema_how": "given", "missing_readings": TODAY_MISSING,
                     "connected": False, "age": None}
            self.assertEqual(set(st), set(today) | NEW_KEYS)
            self.assertEqual({k: st[k] for k in today}, today)
            self.assertEqual({k: st[k] for k in NEW_KEYS},
                             {"auth": "none", "auth_source": None, "end_status": 12, "end_class": "not served",
                              "refused": 0, "layout": "old", "game_side": None})
            # Today's ladder, not the 60 s of "not served": with no auth nothing is classified.
            self.assertTrue(self.clock.run_to(1012))
            self.assertEqual(times, [1000.0, 1005.0, 1010.0])
            self.assertEqual(srv.header_blocks, [h2.request_headers(srv.port)] * 3)
            self.assertEqual(srv.auth_fields, [0, 0, 0])
            self.assertEqual([f[1:] for f in srv.client_frames if f[0] == 0][:4], TODAY_FIRST_FRAMES)
        # With auth and nothing found, against a 4.10 game side (no passphrase): the same bytes.
        with fake.FakeServer(self.snaps(), record_global=False) as srv:
            auth = FakeAuth(self.clock)
            r = self.reader(srv.port, auth=auth)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            self.assertEqual(srv.header_blocks, [h2.request_headers(srv.port)])
            self.assertEqual(srv.auth_fields, [0])
            self.assertEqual([f[1:] for f in srv.client_frames if f[0] == 0][:4], TODAY_FIRST_FRAMES)
            st = r.status()
            self.assertEqual((st["auth"], st["auth_source"], st["refused"]), ("none", None, 0))
            self.assertEqual(st["game_side"], {"enabled": True, "port": None, "external": None,
                                               "triggers": None, "debug": None, "profile": "read"})
            self.assertEqual(len(auth.calls), 1)

    # 2
    def test_the_right_passphrase_from_the_profile_streams(self):
        with fake.FakeServer(self.snaps(), passphrase=CANARY, record_global=False) as srv:
            r = self.reader(srv.port, auth=FakeAuth(self.clock, ("profile", CANARY), stamp=STAMP_1))
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            st = r.status()
            self.assertEqual((st["auth"], st["auth_source"], st["refused"], st["reason"]),
                             ("sent", "profile", 0, ""))
            self.assertEqual((srv.bearers, srv.auth_fields, srv.refused), ([CANARY], [1], 0))
            self.assertIsNotNone(r.latest()[0])

    # 3
    def test_a_wrong_first_candidate_then_the_right_second(self):
        times = self.connect_times()
        with fake.FakeServer(self.snaps(), passphrase=CANARY, record_global=False) as srv:
            r = self.reader(srv.port, auth=FakeAuth(self.clock, ("profile", WRONG_A), ("user.cfg", CANARY),
                                                    stamp=STAMP_1))
            r.start()
            self.assertTrue(wait_for(self.clock.parked.is_set, 5))
            st = r.status()
            self.assertEqual((st["state"], st["reason"], st["refused"], st["end_status"], st["end_class"]),
                             ("refused", "the game refused the passphrase from profile", 1, 16, "passphrase"))
            self.clock.release(1100)
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            st = r.status()
            self.assertEqual(times, [1000.0, 1002.0])
            self.assertEqual(srv.bearers, [WRONG_A, CANARY])
            self.assertEqual((st["auth"], st["auth_source"], st["refused"]), ("sent", "user.cfg", 1))

    # 4
    def test_everything_wrong_and_no_file_changing_is_not_hammered(self):
        times = self.connect_times()
        with fake.FakeServer(self.snaps(), passphrase=CANARY, record_global=False) as srv:
            auth = FakeAuth(self.clock, ("profile", WRONG_A), ("user.cfg", WRONG_B), stamp=STAMP_1)
            r = self.reader(srv.port, auth=auth)
            r.start()
            self.assertTrue(self.clock.run_to(1300))
            st = r.status()
            self.assertEqual(st["state"], "refused")
            self.assertIn(st["reason"], ("the game refused the passphrase from profile",
                                         "the game refused the passphrase from user.cfg"))
            self.assertEqual(len(times), len(srv.bearers))
            self.assertEqual(srv.connections, len(times), "a socket opened while everything was refused")
            self.assertEqual(st["refused"], len(times))
            for text in (WRONG_A, WRONG_B):
                at = [t for t, b in zip(times, srv.bearers) if b == text]
                self.assertTrue(4 <= len(at) <= 6, (text, at))
                gaps = [b - a for a, b in zip(at, at[1:])]
                self.assertTrue(all(g >= 60.0 for g in gaps), (text, gaps))
            self.assertEqual(set(srv.bearers), {WRONG_A, WRONG_B}, "no attempt without a header")
            gaps = [b - a for a, b in zip(auth.calls, auth.calls[1:])]
            self.assertLessEqual(max(gaps), 5.0 + 1e-9)
            self.assertGreaterEqual(len(auth.calls), 59)
            self.assertLessEqual(len(auth.calls), 75)
            # wake() ends the wait at once, but a refused text is still not sent again.
            n, calls = len(times), len(auth.calls)
            r.wake()
            self.assertTrue(wait_for(lambda: len(auth.calls) > calls and self.clock.parked.is_set(), 5))
            self.assertEqual(len(times), n)

    # 5
    def test_none_found_against_a_game_that_wants_one_then_the_file_appears(self):
        times = self.connect_times()
        with fake.FakeServer(self.snaps(), passphrase=CANARY, record_global=False) as srv:
            auth = FakeAuth(self.clock)
            r = self.reader(srv.port, auth=auth)
            r.start()
            self.assertTrue(self.clock.run_to(1030))
            st = r.status()
            self.assertEqual((st["state"], st["reason"], st["auth"], st["auth_source"], st["refused"]),
                             ("refused", "the game wants a passphrase and none was found", "none", None, 1))
            self.assertEqual((times, srv.bearers), ([1000.0], [None]))
            appeared = self.clock.now
            auth.set(("file", CANARY), stamp={"profile": None, "user.cfg": None, "file": (1, 21)})
            self.clock.release(1100)
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            self.assertEqual(len(times), 2)
            self.assertLessEqual(times[1] - appeared, 5.0)
            st = r.status()
            self.assertEqual((st["auth"], st["auth_source"]), ("sent", "file"))

    def test_a_changed_source_file_lifts_a_refusal_at_once(self):
        # The same text, refused, then the game takes it and the profile is written again: the
        # stamp changed, so it is sent again at the next turn, not 60 s after the refusal.
        times = self.connect_times()
        with fake.FakeServer(self.snaps(), passphrase=CANARY, record_global=False) as srv:
            auth = FakeAuth(self.clock, ("profile", WRONG_A), stamp=STAMP_1)
            r = self.reader(srv.port, auth=auth)
            r.start()
            self.assertTrue(self.clock.run_to(1020))
            self.assertEqual((r.status()["state"], times), ("refused", [1000.0]))
            srv.set_passphrase(WRONG_A)
            auth.set(("profile", WRONG_A), stamp=STAMP_2)
            self.clock.release(1100)
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            self.assertEqual(times, [1000.0, 1025.0])
            self.assertEqual(srv.bearers, [WRONG_A, WRONG_A])

    # 6
    def test_a_regenerated_passphrase_comes_back_without_a_restart(self):
        times = self.connect_times()
        with fake.FakeServer(self.snaps(), passphrase=CANARY, record_global=False) as srv:
            auth = FakeAuth(self.clock, ("profile", CANARY), stamp=STAMP_1)
            r = self.reader(srv.port, auth=auth)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            thread = r._thread
            srv.set_passphrase(REGENERATED)
            srv.drop()
            self.assertTrue(self.clock.run_to(1020))
            st = r.status()
            self.assertEqual((st["state"], st["reason"], st["end_class"], st["refused"]),
                             ("refused", "the game refused the passphrase from profile", "passphrase", 1))
            self.assertEqual(len(times), 2, "the old text sent once, then held")
            auth.set(("profile", REGENERATED), stamp=STAMP_2)
            self.clock.release(1100)
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            self.assertIs(r._thread, thread)
            self.assertEqual(srv.bearers, [CANARY, CANARY, REGENERATED])
            self.assertEqual(r.status()["auth_source"], "profile")

    # 7
    def answered(self, limit, **srv_kw):
        times = self.connect_times()
        srv = fake.FakeServer(self.snaps(), passphrase=WRONG_B, record_global=False, **srv_kw)
        self.addCleanup(srv.close)
        r = self.reader(srv.port, auth=FakeAuth(self.clock, ("profile", CANARY), stamp=STAMP_1))
        r.start()
        self.assertTrue(wait_for(self.clock.parked.is_set, 5))
        first = r.status()
        if limit:
            self.assertTrue(self.clock.run_to(limit))
        return r, first, times

    def test_slow_down_waits_ten_seconds_whatever_wakes_it(self):
        r, st, times = self.answered(0, refuse_status=8, refuse_message=fake.TOO_MANY_WRONG)
        self.assertEqual((st["state"], st["reason"], st["end_status"], st["end_class"], st["refused"]),
                         ("refused", "the game asked to slow down", 8, "slow down", 0))
        r.wake()                               # the wait ends, the hold does not
        self.assertTrue(self.clock.run_to(1035))
        self.assertEqual(times, [1000.0, 1010.0, 1020.0, 1030.0])

    def test_not_ready_waits_five_seconds(self):
        r, st, times = self.answered(1012, refuse_status=None, refuse_message=fake.NO_PASSPHRASE_YET)
        self.assertEqual((st["state"], st["reason"], st["end_status"], st["end_class"]),
                         ("waiting", "the game has no passphrase yet", None, "not ready"))
        self.assertEqual(times, [1000.0, 1005.0, 1010.0])

    def test_not_served_is_off_in_game_for_sixty_seconds(self):
        r, st, times = self.answered(1130, refuse_status=12, refuse_message="")
        self.assertEqual((st["state"], st["reason"], st["end_status"], st["end_class"]),
                         ("off in game", "the game's server answers and its telemetry service is off",
                          12, "not served"))
        self.assertEqual(times, [1000.0, 1060.0, 1120.0])

    def test_an_auth_that_raises_is_nothing_found_and_the_thread_lives(self):
        def broken():
            raise OSError("no such file: " + CANARY)
        with fake.FakeServer(self.snaps(), record_global=False) as srv:
            r = self.reader(srv.port, auth=broken)
            r.start()
            self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
            st = r.status()
            self.assertEqual((st["auth"], st["auth_source"], st["game_side"]), ("none", None, None))
            self.assertEqual(srv.auth_fields, [0])

    # 8 (and the canary check of every test above, in tearDown)
    def test_capture_takes_auth_and_keeps_no_passphrase(self):
        out = self.data / "telemetry"
        with fake.FakeServer(self.snaps(), rate=30.0, passphrase=CANARY, record_global=False) as srv, \
                mock.patch.object(tm, "NEXT_CANDIDATE_S", 0.05):
            good = tm.capture(seconds=0.8, port=srv.port, out_dir=out, schema=self.schema, read_timeout=0.2,
                              auth=FakeAuth(self.clock, ("profile", WRONG_A), ("file", CANARY)))
            refused = tm.capture(seconds=0.5, port=srv.port, out_dir=out, schema=self.schema, read_timeout=0.2,
                                 auth=FakeAuth(self.clock, ("profile", WRONG_A), ("user.cfg", WRONG_B)))
            none = tm.capture(seconds=0.5, port=srv.port, out_dir=out, schema=self.schema, read_timeout=0.2,
                              auth=FakeAuth(self.clock))
            self.assertEqual(srv.bearers, [WRONG_A, CANARY, WRONG_A, WRONG_B, None])
        self.assertEqual(good["reason"], "time")
        self.assertGreater(good["messages"], 5)
        header, records = tm.read_capture(good["path"])
        self.assertEqual(len(records), good["messages"])
        self.assertEqual(records[0][1], self.snaps()[0])
        self.assertEqual((refused["path"], refused["reason"]),
                         (None, "the game refused the passphrase from user.cfg"))
        self.assertEqual((none["path"], none["reason"]), (None, "the game wants a passphrase and none was found"))
        self.assertEqual([p.name for p in out.iterdir()], [Path(good["path"]).name])
        for res in (good, refused, none):
            self.assertNotIn(CANARY, json.dumps(res))


class LayoutOfAnotherBuildTest(unittest.TestCase):
    """The point stage A6 raised (plan T981): a 5.0 stream read with 4.10's layout would put the
    fields 4.10 does not declare in `other` by number, beyond the private-path filter. A cached
    layout that is not known to be the program file's ("stale-cache") is never used to connect,
    nor is a layout kept once its program file is gone."""

    def setUp(self):
        self.tmp = lib.TempDir()
        self.dir = self.tmp.__enter__()
        self.exe = str(self.dir / "StarCitizen.exe")
        self.cache = str(self.dir / "data" / "telemetry" / "schema.json")
        lib.write(self.exe, tp.synthetic_exe(fake.blobs()))
        self.assertEqual(proto.load_schema(self.exe, self.cache)[1], "read")

    def tearDown(self):
        self.tmp.__exit__(None, None, None)

    def run_reader(self, srv, until):
        r = tm.TelemetryReader(exe_path=self.exe, cache_path=self.cache, port=srv.port, read_timeout=0.2,
                               retry_steps=((None, 0.05),), game_running=lambda: True)
        r.start()
        try:
            self.assertTrue(wait_for(lambda: until(r.status()), 5), r.status())
            return r.status()
        finally:
            r.stop()
            r.join(3)

    def test_a_program_file_of_another_build_with_no_descriptors_is_not_read_with_the_cache(self):
        lib.write(self.exe, bytes(300_000))         # another build whose scan gives nothing
        self.assertEqual(proto.load_schema(self.exe, self.cache)[1], "stale-cache")
        with fake.FakeServer([fake.snapshot(fake.make_schema())], record_global=False) as srv:
            st = self.run_reader(srv, lambda s: s["state"] == "no-schema")
            time.sleep(0.3)
            self.assertEqual(srv.connections, 0)
        self.assertEqual((st["schema"], st["schema_how"], st["layout"]), ("", "stale-cache", None))
        self.assertEqual(st["reason"], "the cached layout is not known to be this program file's")

    def test_a_layout_is_not_kept_once_its_program_file_is_gone(self):
        with fake.FakeServer([fake.snapshot(fake.make_schema())], record_global=False) as srv:
            r = tm.TelemetryReader(exe_path=self.exe, cache_path=self.cache, port=srv.port, read_timeout=0.2,
                                   retry_steps=((None, 0.05),), game_running=lambda: True)
            r.start()
            try:
                self.assertTrue(wait_for(lambda: r.status()["schema_how"] == "cache", 5), r.status())
                self.assertTrue(wait_for(lambda: r.status()["state"] == "streaming", 5), r.status())
                os.remove(self.exe)
                srv.drop()                          # the next attempt asks for the layout again
                self.assertTrue(wait_for(lambda: r.status()["state"] == "no-schema", 5), r.status())
                n = srv.connections
                time.sleep(0.4)
                self.assertEqual(srv.connections, n)
                self.assertEqual(r.status()["schema_how"], "stale-cache")
            finally:
                r.stop()
                r.join(3)


class PortFromLogTest(unittest.TestCase):
    # The port now comes from the log's `stream_announced` event: tests/test_readouts.py.

    def test_retry_ladder(self):
        self.assertEqual(tm.retry_delay(0), 5.0)
        self.assertEqual(tm.retry_delay(59), 5.0)
        self.assertEqual(tm.retry_delay(60), 10.0)
        self.assertEqual(tm.retry_delay(179), 10.0)
        self.assertEqual(tm.retry_delay(180), 60.0)
        self.assertEqual(tm.retry_delay(10_000), 60.0)


if __name__ == "__main__":
    unittest.main()
