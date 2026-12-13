"""moza.py's effect commands (plan T693 stage M2: R1, R2, R3, R4, R16, R19) against a stand-in DLL
object. No test loads the real DLL or reaches a device.

The full scales MOZA's documents do not state are None in moza.py, and every force send is then
refused before any DLL call (`ScaleUnset`): the first class tests that. The others set made-up
TEST scales (TEST_SCALE below, chosen to be easy to read, NOT MOZA's) to test the field mapping."""
import ctypes
import math
import unittest
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence and sys.path, before anything from scffb)
from scffb import base, limits, moza
from test_moza_reads import FakeLib, Temp, obj

TEST_SCALE = {"magnitude": 10000, "coefficient": 10000, "saturation": 10000}   # tests only
TEST_PERIOD_RAW_PER_MS = 1                                                       # tests only
SENDERS = ("Moza_DeviceCommandSend", "Moza_DeviceCommandSendSync", "Moza_ValueCreate")


class CommandLib(FakeLib):
    """FakeLib that also takes commands: records (command id, [values], synchronous) in `sent`,
    answers 603 with the index asked for (or `register_reply`), and returns `send_code`."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.sent, self.keep = [], []
        self.send_code, self.register_reply = 0, None

    def h_Moza_ValueCreate(self, vtype, value, size):
        value = obj(value)
        items = (moza.Value * max(size, 1))()
        self.keep.append(items)
        value.type = vtype
        value.data.buf.data = ctypes.addressof(items)
        value.data.buf.size = size
        return 1

    def _record(self, cid, args, sync):
        a = obj(args)
        items = ctypes.cast(a.data.buf.data, ctypes.POINTER(moza.Value))
        values = [items[i].data.intValue for i in range(a.data.buf.size)]
        self.sent.append((cid.value, values, sync))
        return values

    def h_Moza_DeviceCommandSend(self, handle, cid, args):
        self._record(cid, args, False)
        return self.send_code

    def h_Moza_DeviceCommandSendSync(self, handle, cid, args, timeout, reply):
        values = self._record(cid, args, True)
        if cid.value == moza.CMD_NEW:
            r = obj(reply)
            r.type = moza.VT_UINT
            r.data.uintValue = values[1] if self.register_reply is None else self.register_reply
        return self.send_code


class Effects(Temp):
    scales = None                       # None: as moza.py ships; else TEST_SCALE

    def setUp(self):
        super().setUp()
        self.lib = CommandLib()
        if self.scales is not None:
            for p in (mock.patch.dict(moza.FULL_SCALE, self.scales),
                      mock.patch.object(moza, "PERIOD_RAW_PER_MS", TEST_PERIOD_RAW_PER_MS)):
                p.start()
                self.addCleanup(p.stop)

    def opened(self, cls=moza.MozaBase):
        b = cls(self.manifest, self.tmp, self.loader, sleep=lambda s: None)
        b.open()
        self.addCleanup(b.close)            # the session's quiet() holds stdout until close
        self.mark = len(self.lib.calls)
        return b

    def new_calls(self):
        return self.lib.calls[self.mark:]


class UnsetScales(Effects):
    """As shipped: every full scale is None, so no force send reaches the DLL."""

    def test_moza_ships_with_every_full_scale_unset(self):
        self.assertEqual(moza.FULL_SCALE, {"magnitude": None, "coefficient": None,
                                           "saturation": None})
        self.assertIsNone(moza.PERIOD_RAW_PER_MS)

    def test_every_force_send_is_refused_with_no_dll_call(self):
        b = self.opened(moza.BenchBase)
        sends = (lambda: b.periodic(1, "sine", "y", 5, 25, 200),
                 lambda: b.spring(7, "x", 50, 10, 500),
                 lambda: b.constant(2, "y", 10, 300),
                 lambda: b.damper(3, "y", 50, 10, 500))
        for send in sends:
            with self.assertRaises(moza.ScaleUnset) as cm:
                send()
            self.assertIn("full scale not set", str(cm.exception))
            self.assertIsInstance(cm.exception, base.Refused)
        self.assertEqual(self.new_calls(), [])
        self.assertFalse(b.started)

    def test_each_scale_alone_unset_refuses(self):
        for missing, send in (("magnitude", lambda b: b.periodic(1, "sine", "y", 5, 25, 200)),
                              ("period", lambda b: b.periodic(1, "sine", "y", 5, 25, 200)),
                              ("coefficient", lambda b: b.spring(7, "x", 50, 10, 500)),
                              ("saturation", lambda b: b.spring(7, "x", 50, 10, 500))):
            scales = dict(TEST_SCALE)
            period = TEST_PERIOD_RAW_PER_MS
            if missing == "period":
                period = None
            else:
                scales[missing] = None
            with mock.patch.dict(moza.FULL_SCALE, scales), \
                    mock.patch.object(moza, "PERIOD_RAW_PER_MS", period):
                self.lib = CommandLib()
                b = self.opened()
                with self.assertRaises(moza.ScaleUnset) as cm:
                    send(b)
                self.assertIn(missing, str(cm.exception))
                self.assertEqual(self.new_calls(), [], missing)

    def test_stop_and_stop_all_need_no_scale(self):
        b = self.opened()
        b.stop_all()
        self.assertEqual(self.lib.sent, [(610, [3], True)])
        b.stop(1)                                   # no session started: nothing of ours plays
        self.assertEqual(len(self.lib.sent), 1)


class Refusals(Effects):
    """R2, R3 and the rest of check_command, with the scales set: refused before any DLL call."""
    scales = TEST_SCALE

    def assert_refused(self, send):
        before = list(self.lib.calls)
        with self.assertRaises(base.Refused):
            send()
        self.assertEqual(self.lib.calls, before)

    def test_R2_magnitude_and_saturation(self):
        b = self.opened(moza.BenchBase)
        for bad in (25.01, math.nan, math.inf, -1, "5", None, True):
            self.assert_refused(lambda: b.periodic(1, "sine", "y", bad, 25, 200))
            self.assert_refused(lambda: b.spring(7, "y", 50, bad, 500))
            self.assert_refused(lambda: b.damper(7, "y", 50, bad, 500))
            if bad != -1:
                self.assert_refused(lambda: b.constant(2, "y", bad, 300))
        self.assert_refused(lambda: b.constant(2, "y", -25.01, 300))
        self.assert_refused(lambda: b.constant(2, "y", -math.inf, 300))
        b.periodic(1, "sine", "y", 25.0, 25, 200)          # the cap itself passes
        b.constant(2, "y", -25.0, 300)
        self.assertTrue(self.lib.sent)

    def test_R3_duration(self):
        b = self.opened(moza.BenchBase)
        for bad in (0, -1, None, limits.MAX_LIFE_MS + 1, 0.5, math.nan):
            self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 25, bad))
            self.assert_refused(lambda: b.spring(7, "y", 50, 10, bad))
            self.assert_refused(lambda: b.constant(2, "y", 5, bad))
            self.assert_refused(lambda: b.damper(3, "y", 50, 10, bad))

    def test_slot_axis_wave_period_coefficient(self):
        b = self.opened(moza.BenchBase)
        self.assert_refused(lambda: b.periodic(0, "sine", "y", 5, 25, 200))
        self.assert_refused(lambda: b.periodic(9, "sine", "y", 5, 25, 200))
        self.assert_refused(lambda: b.periodic(1, "sine", "z", 5, 25, 200))
        self.assert_refused(lambda: b.periodic(1, "triangle", "y", 5, 25, 200))
        self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 9, 200))
        self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 201, 200))
        self.assert_refused(lambda: b.spring(7, "y", 101, 10, 500))
        self.assert_refused(lambda: b.spring(7, "y", -1, 10, 500))
        self.assert_refused(lambda: b.damper(3, "y", 101, 10, 500))
        self.assert_refused(lambda: b.constant(2, "z", 5, 300))
        self.assert_refused(lambda: b.stop(9))

    def test_only_the_effect_commands_can_be_sent(self):
        b = self.opened()
        for cid in (0, 86, 600, 605, 608, 611):
            with self.assertRaises(base.Refused):
                b.sdk.command(b.handle, cid, [1])
        self.assertEqual(self.new_calls(), [])

    def test_a_raw_value_outside_its_field_is_refused(self):
        with mock.patch.dict(moza.FULL_SCALE, {"magnitude": 200000}):
            b = self.opened()
            self.assert_refused(lambda: b.periodic(1, "sine", "y", 25, 25, 200))

    def test_effects_on_a_closed_base_are_unavailable_with_no_call(self):
        b = moza.BenchBase(self.manifest, self.tmp, self.loader)
        with self.assertRaises(base.BaseUnavailable):
            b.periodic(1, "sine", "y", 5, 25, 200)
        with self.assertRaises(base.BaseUnavailable):
            b.stop_all()
        self.assertEqual(self.lib.calls, [])


class Mapping(Effects):
    """Our units to MOZA's fields, field by field, with the TEST scales (10000 = 100 %)."""
    scales = TEST_SCALE

    def test_first_effect_starts_the_session_and_registers_its_slot(self):
        b = self.opened()
        b.periodic(3, "square", "y", 12.5, 50, 300)
        self.assertEqual(self.lib.sent, [
            (610, [2], True), (610, [1], True),             # guide section 4: reset, then start
            (603, [3, 3], True),                            # type 3 Square, index 3
            (606, [3, 1250, 0, 0, 50, 300, 2 | 4, 0, 0], False),
            (609, [3, 1], False)])                          # start
        self.assertTrue(b.started)

    def test_a_refresh_updates_and_starts_again_without_registering(self):
        b = self.opened()
        b.periodic(1, "sine", "x", 5, 25, 500)
        n = len(self.lib.sent)
        b.periodic(1, "sine", "x", 6, 25, 500)
        self.assertEqual(self.lib.sent[n:], [(606, [1, 600, 0, 0, 25, 500, 1 | 4, 0, 0], False),
                                             (609, [1, 1], False)])

    def test_a_slot_that_changes_type_is_freed_and_registered_again(self):
        b = self.opened(moza.BenchBase)
        b.periodic(2, "sine", "y", 5, 25, 200)
        n = len(self.lib.sent)
        b.constant(2, "y", 10, 300)
        self.assertEqual(self.lib.sent[n:n + 2], [(609, [2, 2], False), (603, [1, 2], True)])

    def test_spring_and_damper_fields(self):
        b = self.opened(moza.BenchBase)
        b.spring(7, "x", 50, 10, 500)
        self.assertIn((603, [8, 7], True), self.lib.sent)
        self.assertIn((607, [7, 0, 0, 5000, 5000, 1000, 1000, 0, 500, 1 | 4, 0, 0], False),
                      self.lib.sent)
        b.damper(8, "y", 100, 15, 400)
        self.assertIn((603, [9, 8], True), self.lib.sent)
        self.assertIn((607, [8, 0, 0, 10000, 10000, 1500, 1500, 0, 400, 2 | 4, 0, 0], False),
                      self.lib.sent)

    def test_constant_fields_and_direction(self):
        b = self.opened(moza.BenchBase)
        b.constant(4, "y", -10, 300)
        self.assertIn((603, [1, 4], True), self.lib.sent)
        self.assertIn((604, [4, -1000, 300, 0, 1, 1, 0, 0], False), self.lib.sent)
        b.constant(4, "x", 25, 300)
        self.assertIn((604, [4, 2500, 300, 1, 0, 1, 0, 0], False), self.lib.sent)

    def test_stop_stop_all_and_close(self):
        b = self.opened()
        b.periodic(1, "sine", "y", 5, 25, 200)
        n = len(self.lib.sent)
        b.stop(1)
        b.stop_all()
        self.assertEqual(self.lib.sent[n:], [(609, [1, 0], False), (610, [3], True)])
        b.close()
        b.close()                                           # idempotent
        self.assertEqual(self.lib.sent[-1], (610, [3], True))
        self.assertEqual(self.lib.calls[-2:], ["Moza_DeviceClose", "Moza_Shutdown"])

    def test_close_releases_even_when_stop_all_fails(self):
        b = self.opened()
        b.periodic(1, "sine", "y", 5, 25, 200)
        self.lib.send_code = 3
        b.close()
        self.assertEqual(self.lib.calls[-2:], ["Moza_DeviceClose", "Moza_Shutdown"])
        self.assertIsNone(b.handle)

    def test_sdk_errors(self):
        b = self.opened()
        self.lib.send_code = 8                              # not open
        with self.assertRaises(base.BaseUnavailable):
            b.periodic(1, "sine", "y", 5, 25, 200)
        self.lib.send_code = 3                              # invalid argument
        with self.assertRaises(base.BaseFault) as cm:
            b.stop_all()
        self.assertIn("invalid argument", str(cm.exception))
        self.assertNotIsInstance(cm.exception, base.BaseUnavailable)

    def test_a_failed_registration_is_a_fault_and_plays_nothing(self):
        b = self.opened()
        self.lib.register_reply = 0                         # the guide: 0 means failure
        with self.assertRaises(base.BaseFault):
            b.periodic(1, "sine", "y", 5, 25, 200)
        self.assertNotIn(606, [s[0] for s in self.lib.sent])

    def test_raw_rounds_and_follows_the_scale(self):
        self.assertEqual(moza.raw("magnitude", 12.345), 1234)
        self.assertEqual(moza.raw("magnitude", -25), -2500)
        self.assertEqual(moza.raw_period(25), 25)


if __name__ == "__main__":
    unittest.main()
