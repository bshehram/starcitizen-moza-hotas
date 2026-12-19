"""moza.py's effect commands (plan T693 stage M2: R1, R2 with its raw half, R3, R4, R16, R19, R42)
against a stand-in DLL object. No test loads the real DLL or reaches a device.

moza.py ships with the units of plan sections 4.5 and 4.7 and of stage G-B (a magnitude's 100 % is
raw 32767, measured by `scale`; a saturation's 100 % is raw 32767, measured by `grip`, R122; a
coefficient's 1 % is 100 raw units, the convention; a period in ms), the raw ceilings of the user's
cap and of our spring's, and the gates UNITS_CONFIRMED (the record of the passed `scale` at 40 %) and
SPRING_CONFIRMED (the passed `grip` record, GRIP_RECORD). `Shipped` holds these against the pins of
scffb_testlib (tl.CAP, tl.SPRING_CAP). Every other class is about the conversion and the rules, which no
cap changes, and runs at a cap of 40 % (raw 13,107) and a spring cap of 16.67 % (raw 5,461), at which its
figures were worked out (`Effects.setUp`), whatever the shipped ones are. The tests of the field mapping set
UNITS_CONFIRMED to a made-up record at the present full scale and ceiling (`Effects.units`) so that
MozaBase sends; `Gate` and `SpringGate` test the two gates themselves."""
import ctypes
import math
import unittest
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence and sys.path, before anything from scffb)
from scffb import base, limits, moza
from test_moza_reads import FakeLib, Temp, obj

# Plan 4.7 W1 (the magnitude), 13.22.10 R122 (the saturation, measured by `grip`, stage G-B, Dec 14).
PLAN_SCALE = {"magnitude": 32767, "coefficient": 10000, "saturation": 32767}
# The passed `grip` record of K7 (Dec 14, 2:13 PM), as SPRING_CONFIRMED ships it (stage G-B, R122).
GRIP_RECORD = {"stamp": "20261214-141337", "unit": 32767, "ceiling": 8192}
SENDERS = ("Moza_DeviceCommandSend", "Moza_DeviceCommandSendSync", "Moza_ValueCreate")
# BenchBase's extra reads: name -> (id, value). The torque comes back as a double (T700's read).
EXTRA = {name: (1000 + i, 10 + i) for i, (_, name) in enumerate(moza.BENCH_PARAMETERS)}
EXTRA.update({"Main_Steer_TorqueOutX": (2095, -0.0076), "Main_Steer_TorqueOutY": (2096, 0.0014)})


class CommandLib(FakeLib):
    """FakeLib that also takes commands: records (command id, [values], synchronous) in `sent`,
    answers 603 with the index asked for (or `register_reply`), and returns `send_code`. It also
    knows BenchBase's extra parameters (EXTRA; `extra` None leaves them out)."""

    def __init__(self, extra=EXTRA, **kw):
        super().__init__(**kw)
        self.sent, self.keep = [], []
        self.send_code, self.register_reply = 0, None
        self.extra = dict(extra or {})

    def h_Moza_DeviceParameterGetIdByName(self, handle, name, pid):
        for k, (i, _) in self.extra.items():
            if k.encode() == name:
                obj(pid).value = i
                return 0
        return super().h_Moza_DeviceParameterGetIdByName(handle, name, pid)

    def h_Moza_DeviceParameterFetchSync(self, handle, pid, timeout, value):
        for i, v in self.extra.values():
            if i == pid.value:
                value = obj(value)
                if isinstance(v, float):
                    value.type, value.data.doubleValue = moza.VT_DOUBLE, v
                else:
                    value.type, value.data.intValue = moza.VT_INT, v
                return 0
        return super().h_Moza_DeviceParameterFetchSync(handle, pid, timeout, value)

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


def record(stamp="test-stamp", **change):
    """A UNITS_CONFIRMED record at the present full scale and raw ceiling, with `change` applied."""
    out = {"stamp": stamp, "full_scale": moza.FULL_SCALE["magnitude"],
           "raw_ceiling": moza.RAW_CEILING}
    out.update(change)
    return out


def spring_record(stamp="test-spring", **change):
    """A SPRING_CONFIRMED record at the present saturation scale and saturation ceiling, with
    `change` applied."""
    out = {"stamp": stamp, "unit": moza.FULL_SCALE["saturation"],
           "ceiling": moza.SATURATION_CEILING}
    out.update(change)
    return out


def shipped_units():
    """UNITS_CONFIRMED as moza.py's source writes it (the attribute is patched in every Effects)."""
    import ast
    text = (tl.PACKAGE / "moza.py").read_text(encoding="utf-8")
    line = [s for s in text.splitlines() if s.startswith("UNITS_CONFIRMED =")]
    assert len(line) == 1, line
    return ast.literal_eval(line[0].split("=", 1)[1].strip())


def ceilings_agree():
    """Plan 4.7 L and R2's last line (plan 4.11): the magnitude's raw ceiling is from 0 to 10 above
    what the cap converts to, and the spring cap is at most the cap and the most the saturation
    ceiling lets through (0.1 more is refused). W4's "40 % of the cap" is superseded: 25.0 on the
    user's word (Dec 13, about 6:21 PM)."""
    cap, spring = limits.HARD_CAP_PCT, limits.SPRING_CAP_PCT
    if not 0 <= moza.RAW_CEILING - int(round(cap / 100.0 * 32767)) <= 10 or spring > cap:
        return False
    try:
        if moza.raw("saturation", spring) > moza.SATURATION_CEILING:
            return False
    except base.Refused:
        return False
    try:
        moza.raw("saturation", spring + 0.1)
    except base.Refused:
        return True
    return False


def torque_reads(text):
    """[(the enclosing function, line, how)] of every torque read in a module's code (docstrings and
    comments do not count): a call of `torque` or `x.torque`, or a getattr of "torque"."""
    import ast
    found = []

    def walk(node, fn):
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn
            if isinstance(child, ast.Call):
                f = child.func
                if (isinstance(f, ast.Attribute) and f.attr == "torque") or \
                        (isinstance(f, ast.Name) and f.id == "torque"):
                    found.append((fn, child.lineno, "call"))
                elif isinstance(f, ast.Name) and f.id == "getattr" and len(child.args) >= 2 and \
                        isinstance(child.args[1], ast.Constant) and child.args[1].value == "torque":
                    found.append((fn, child.lineno, "getattr"))
            walk(child, inner)
    walk(ast.parse(text), None)
    return found


def trace_gated_calls(text, method):
    """For each call of `self.<method>(...)` in the module: True when an enclosing `if` tests both
    `self.trace` and "active" (R60), else False."""
    import ast
    out = []

    def walk(node, tests):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                node.func.attr == method:
            out.append(any("self.trace" in s and "'active'" in s.replace('"', "'") for s in tests))
        if isinstance(node, ast.If):
            walk(node.test, tests)
            for n in node.body:
                walk(n, tests + [ast.unparse(node.test)])
            for n in node.orelse:
                walk(n, tests)
            return
        for child in ast.iter_child_nodes(node):
            walk(child, tests)
    walk(ast.parse(text), [])
    return out


class Effects(Temp):
    units = "valid"     # UNITS_CONFIRMED for the test: "valid" is record(); None the gate shut
    caps = (40.0, 25.0 * 2 / 3)         # the cap and the spring's cap; None: as moza.py and limits.py ship

    def setUp(self):
        super().setUp()
        if self.caps is not None:
            self.addCleanup(tl.at_caps(*self.caps).close)
        self.lib = CommandLib()
        p = mock.patch.object(moza, "UNITS_CONFIRMED",
                              record() if self.units == "valid" else self.units)
        p.start()
        self.addCleanup(p.stop)

    def opened(self, cls=moza.MozaBase):
        """An open sending base, on a hold file of its own (a test may hold two bases open at once;
        two on one file refuse each other, plan 13.18 L1; test_hold.py tests the hold itself)."""
        self.holds = getattr(self, "holds", 0) + 1
        b = cls(self.manifest, self.tmp, self.loader, sleep=lambda s: None,
                hold_path=self.tmp / ("hold-%d.lock" % self.holds))
        b.open()
        self.addCleanup(b.close)            # the session's quiet() holds stdout until close
        self.mark = len(self.lib.calls)
        return b

    def new_calls(self):
        return self.lib.calls[self.mark:]

    def assert_refused(self, send, exc=base.Refused):
        before, sent = list(self.lib.calls), list(self.lib.sent)
        with self.assertRaises(exc):
            send()
        self.assertEqual(self.lib.calls, before)
        self.assertEqual(self.lib.sent, sent)


class Shipped(Effects):
    """The constants as moza.py ships them (plan section 4.5, section 5.4), at the shipped caps."""
    caps = None

    def test_moza_ships_with_the_plans_units_ceiling_and_gate(self):
        self.assertEqual(moza.FULL_SCALE, PLAN_SCALE)
        self.assertEqual(moza.PERIOD_RAW_PER_MS, 1)
        # The pins are scffb_testlib's (the user's two caps); a raw ceiling is a literal in moza.py
        # (R2's second key), and the message is the number it should be at these caps.
        self.assertEqual((limits.HARD_CAP_PCT, limits.SIZE_PCT), (tl.CAP, tl.SIZE))
        self.assertAlmostEqual(limits.SPRING_CAP_PCT, tl.SPRING_CAP, places=9)
        self.assertEqual((moza.RAW_CEILING, moza.SATURATION_CEILING),
                         (tl.raw_of(tl.CAP), tl.raw_of(tl.SPRING_CAP)))
        self.assertEqual(moza.SPRING_CONFIRMED, GRIP_RECORD)
        self.assertEqual(moza.COEFFICIENT_CEILING, 10000)
        self.assertEqual((moza.FULL_TORQUE, moza.TORQUE_RANGE), (0.8192, 1.694))
        # The lead's passed `scale` at 40 % (Dec 14, 6:32 PM): good for every ceiling up to 40 (T1046).
        self.assertEqual(shipped_units(), {"stamp": "20261214-183200", "full_scale": 32767, "raw_ceiling": 13107})

    def test_T823_the_shipped_gate_refuses_with_no_dll_call(self):
        # The gate shut (None, as T823 and T828 shipped it until each `scale` passed): MozaBase
        # sends nothing. Since 6:32 PM on Dec 14 the shipped record opens it (the test above).
        with mock.patch.object(moza, "UNITS_CONFIRMED", None), \
                mock.patch.object(moza, "SPRING_CONFIRMED", spring_record()):
            b = self.opened()
            self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 25, 200),
                                moza.UnitsUnconfirmed)
            self.assert_refused(lambda: b.spring(7, "x", 10, 2, 500), moza.UnitsUnconfirmed)
            self.assertEqual(self.new_calls(), [])
            self.assertFalse(b.started)

    def test_L_the_cap_the_spring_cap_and_the_raw_ceiling_agree(self):
        self.assertTrue(ceilings_agree())
        cap, spring = limits.HARD_CAP_PCT, limits.SPRING_CAP_PCT
        top = moza.raw("magnitude", cap)
        self.assertTrue(0 <= moza.RAW_CEILING - top <= 10, (top, moza.RAW_CEILING))
        self.assertEqual(moza.raw("magnitude", -cap), -top)
        with self.assertRaises(base.Refused):
            moza.raw("magnitude", cap + 0.1)
        self.assertLessEqual(spring, cap)
        self.assertLessEqual(moza.raw("saturation", spring), moza.SATURATION_CEILING)
        with self.assertRaises(base.Refused):
            moza.raw("saturation", spring + 0.1)               # the most the ceiling lets through
        for name, value in (("HARD_CAP_PCT", cap + 5), ("SPRING_CAP_PCT", spring + 0.1),
                            ("SPRING_CAP_PCT", spring + 5)):
            with mock.patch.object(limits, name, value):
                self.assertFalse(ceilings_agree(), (name, value))   # either one raised alone
        with mock.patch.object(limits, "SPRING_CAP_PCT", spring - 1):
            self.assertFalse(ceilings_agree())                 # under the most it lets through
        with mock.patch.object(moza, "RAW_CEILING", moza.RAW_CEILING + 11):
            self.assertFalse(ceilings_agree())
        with mock.patch.object(limits, "HARD_CAP_PCT", spring - 1), \
                mock.patch.object(moza, "RAW_CEILING", int(round((spring - 1) / 100.0 * 32767))):
            self.assertFalse(ceilings_agree())                 # the spring cap above the cap

    def test_P10_the_cap_raised_alone_raises_no_force(self):
        cap = limits.HARD_CAP_PCT + 5
        with mock.patch.object(limits, "HARD_CAP_PCT", cap):
            for cls in (moza.MozaBase, moza.BenchBase):
                b = self.opened(cls)
                self.assert_refused(lambda: b.periodic(1, "sine", "y", cap, 25, 200))
                if cls is moza.BenchBase:
                    self.assert_refused(lambda: b.constant(2, "y", -cap, 300))
                self.assertEqual(self.new_calls(), [])

    def test_units_confirmed_ships_as_none_or_a_record(self):
        value = shipped_units()
        self.assertTrue(value is None or (isinstance(value, dict) and value.get("stamp")
                                          and value.get("full_scale") == 32767
                                          and type(value.get("raw_ceiling")) is int
                                          # under the ceiling, the service is closed until `bench
                                          # --step scale` has passed at it (T1046; BENCH.md)
                                          and value["raw_ceiling"] >= moza.RAW_CEILING), value)

    def test_every_force_send_is_refused_while_a_scale_is_none(self):
        with mock.patch.dict(moza.FULL_SCALE, {k: None for k in PLAN_SCALE}), \
                mock.patch.object(moza, "PERIOD_RAW_PER_MS", None):
            b = self.opened(moza.BenchBase)
            for send in (lambda: b.periodic(1, "sine", "y", 5, 25, 200),
                         lambda: b.spring(7, "x", 50, 2, 500),
                         lambda: b.constant(2, "y", 10, 300),
                         lambda: b.damper(3, "y", 50, 2, 500)):
                with self.assertRaises(moza.ScaleUnset) as cm:
                    send()
                self.assertIn("full scale not set", str(cm.exception))
            self.assertEqual(self.new_calls(), [])
            self.assertFalse(b.started)

    def test_each_scale_alone_none_refuses(self):
        for missing, send in (("magnitude", lambda b: b.periodic(1, "sine", "y", 5, 25, 200)),
                              ("period", lambda b: b.periodic(1, "sine", "y", 5, 25, 200)),
                              ("coefficient", lambda b: b.spring(7, "x", 50, 2, 500)),
                              ("saturation", lambda b: b.spring(7, "x", 50, 2, 500))):
            scales, period = dict(PLAN_SCALE), 1
            if missing == "period":
                period = None
            else:
                scales[missing] = None
            with mock.patch.dict(moza.FULL_SCALE, scales), \
                    mock.patch.object(moza, "PERIOD_RAW_PER_MS", period):
                self.lib = CommandLib()
                b = self.opened(moza.BenchBase)     # MozaBase's gate refuses a None scale first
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


class RawCeiling(Effects):
    """R2's raw half (plan sections 4.5 U2, 4.7 W3): the integer that would be sent is checked against
    its field's ceiling (RAW_CEILING a magnitude, SATURATION_CEILING a saturation, 10000 a
    coefficient), whatever FULL_SCALE holds."""

    def test_the_cap_arrives_as_the_raw_ceiling(self):
        # The cap arrives from 0 to 10 under the raw ceiling (40 % is raw 13,107, the ceiling 13,107;
        # 50 % was raw 16,384, 75 % raw 24,575 under 24,576), the spring cap as the saturation
        # ceiling itself.
        cap, spring = limits.HARD_CAP_PCT, limits.SPRING_CAP_PCT
        top = int(round(cap / 100.0 * 32767))
        self.assertTrue(0 <= moza.RAW_CEILING - top <= 10)
        b = self.opened(moza.BenchBase)
        b.periodic(1, "sine", "y", cap, 25, 200)
        b.constant(2, "x", -cap, 300)
        b.spring(7, "y", 100, spring, 500)
        sent = {s[0]: s[1] for s in self.lib.sent}
        self.assertEqual(sent[606][1], top)
        self.assertEqual(sent[604][1], -top)
        self.assertEqual(sent[607][3:7], [10000, 10000, 5461, 5461])   # 2/3 of a quarter (T823)
        self.assertEqual(moza.SATURATION_CEILING, 5461)

    def test_a_larger_magnitude_scale_cannot_raise_the_force(self):
        # With a full scale of 65535 the raw ceiling is reached at half the cap's percent: the largest
        # percent whose raw value is still inside it (37.5 % at 24,576: raw 24,576), and 0.1 above it.
        edge = math.floor(moza.RAW_CEILING / 65535.0 * 1000) / 10.0
        cap = limits.HARD_CAP_PCT
        self.assertLess(edge + 0.1, cap)            # refused by the raw ceiling, not by the cap
        with mock.patch.dict(moza.FULL_SCALE, {"magnitude": 65535}):
            b = self.opened(moza.BenchBase)
            for pct in (cap, round(edge + 0.1, 1)):     # raw 32,768 and 16,450 at the cap of 50
                self.assert_refused(lambda: b.periodic(1, "sine", "y", pct, 25, 200))
                self.assert_refused(lambda: b.constant(2, "y", pct, 300))
                self.assert_refused(lambda: b.constant(2, "y", -pct, 300))
            self.assertEqual(self.lib.sent, [])
            b.periodic(1, "sine", "y", edge, 25, 200)
            b.constant(2, "y", -edge, 300)
            sent = {s[0]: s[1] for s in self.lib.sent}
            expected = int(round(edge / 100.0 * 65535))
            self.assertLessEqual(expected, moza.RAW_CEILING)
            self.assertEqual(sent[606][1], expected)
            self.assertEqual(sent[604][1], -expected)

    def test_a_saturation_scale_of_65535_cannot_raise_the_force(self):
        # Since stage G-B the scale is 32767, and since T823 the ceiling 5,461 (R122); a larger scale
        # still cannot raise the raw force: the ceiling does not follow FULL_SCALE (raw 5,505 at 8.4 %).
        with mock.patch.dict(moza.FULL_SCALE, {"saturation": 65535}):
            b = self.opened(moza.BenchBase)
            for pct in (limits.SPRING_CAP_PCT, 8.4):
                self.assert_refused(lambda: b.spring(7, "y", 50, pct, 500))
                self.assert_refused(lambda: b.damper(8, "y", 50, pct, 500))
            self.assertEqual(self.lib.sent, [])
            b.spring(7, "y", 50, 8.333, 500)
            sent = {s[0]: s[1] for s in self.lib.sent}
            self.assertEqual(sent[607][5:7], [5461, 5461])

    def test_no_coefficient_arrives_above_10000(self):
        b = self.opened(moza.BenchBase)
        b.spring(7, "y", 100, 10, 500)
        self.assertEqual([s[1][3:5] for s in self.lib.sent if s[0] == 607], [[10000, 10000]])
        with mock.patch.dict(moza.FULL_SCALE, {"coefficient": 32767}):
            self.assert_refused(lambda: b.spring(7, "y", 100, 10, 500))
            self.assert_refused(lambda: b.damper(8, "y", 31, 10, 500))
            b.spring(7, "y", 30, 10, 500)
        coefficients = [v for s in self.lib.sent if s[0] == 607 for v in s[1][3:5]]
        self.assertEqual(coefficients[-2:], [9830, 9830])
        self.assertLessEqual(max(coefficients), 10000)

    def test_P9_each_field_is_held_to_its_own_ceiling(self):
        with mock.patch.object(moza, "RAW_CEILING", 1000):
            self.assertEqual(moza.raw("magnitude", 3.0), 983)
            with self.assertRaises(base.Refused):
                moza.raw("magnitude", 3.1)                   # raw 1,016
            self.assertEqual(moza.raw("saturation", 16.0), 5243)     # 16 % of 32767 (R122)
            self.assertEqual(moza.raw("coefficient", 100), 10000)
        with mock.patch.object(moza, "RAW_CEILING", 9000):
            self.assertEqual(moza.raw("magnitude", 16.7), 5472)
            with self.assertRaises(base.Refused):
                moza.raw("saturation", 16.7)                 # raw 5,472, over 5,461
            with self.assertRaises(base.Refused):
                moza.raw("saturation", -16.7)
        with mock.patch.object(moza, "SATURATION_CEILING", 1000):
            self.assertEqual(moza.raw("magnitude", 25.0), 8192)
            self.assertEqual(moza.raw("saturation", 3.05), 999)
            with self.assertRaises(base.Refused):
                moza.raw("saturation", 3.06)                 # raw 1,003


class Gate(Effects):
    """R42, R45 (plan sections 4.5 U3, 4.7 W5): MozaBase sends no effect unless UNITS_CONFIRMED is
    the record of a passed scale step at the present full scale and raw ceiling; BenchBase is not
    held by it."""
    units = None

    def test_mozabase_refuses_periodic_and_spring_with_no_dll_call(self):
        b = self.opened()
        self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 25, 200), moza.UnitsUnconfirmed)
        self.assert_refused(lambda: b.spring(7, "x", 50, 10, 500), moza.UnitsUnconfirmed)
        self.assertEqual(self.new_calls(), [])
        self.assertFalse(b.started)

    def test_mozabase_sends_once_set(self):
        b = self.opened()
        with mock.patch.object(moza, "UNITS_CONFIRMED", record("20261213-150000")), \
                mock.patch.object(moza, "SPRING_CONFIRMED", spring_record()):
            b.periodic(1, "sine", "y", 5, 25, 200)
            b.spring(7, "x", 50, 10, 500)
        self.assertEqual([s[0] for s in self.lib.sent if s[0] in (606, 607)], [606, 607])

    def test_P11_anything_but_a_record_at_this_ceiling_refuses(self):
        b = self.opened()
        for units in ("20261213-150000: found 32767", {"stamp": "s"}, record(""), record("  "),
                      record(None), record(raw_ceiling=2500), record(raw_ceiling=None),
                      record(full_scale=10000), record(full_scale=True),
                      record(raw_ceiling=float("nan")), ["s", 32767, 8192],
                      # T1046: the record's ceiling a whole number (no bool, no float), never under ours
                      record(raw_ceiling=moza.RAW_CEILING - 1), record(raw_ceiling=True),
                      record(raw_ceiling=float(moza.RAW_CEILING))):
            with mock.patch.object(moza, "UNITS_CONFIRMED", units):
                self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 25, 200),
                                    moza.UnitsUnconfirmed)
                self.assert_refused(lambda: b.spring(7, "x", 50, 10, 500), moza.UnitsUnconfirmed)
        self.assertEqual(self.new_calls(), [])
        with mock.patch.object(moza, "UNITS_CONFIRMED", record()), \
                mock.patch.object(moza, "RAW_CEILING", moza.RAW_CEILING + 1):   # raised since
            self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 25, 200),
                                moza.UnitsUnconfirmed)

    def test_T1046_a_record_at_the_ceiling_or_above_it_sends(self):
        """The lead's ruling (b) of task T1046, as the spring's gate (R122): the passed ladder sent every
        size up to its own ceiling, so a lower ceiling sends nothing the bench has not. Break: the
        gate back on an equal ceiling (the second and the third then refuse)."""
        b = self.opened()
        for ceiling in (moza.RAW_CEILING, moza.RAW_CEILING + 1, 24576):
            with mock.patch.object(moza, "UNITS_CONFIRMED", record(raw_ceiling=ceiling)):
                sent = len(self.lib.sent)
                b.periodic(1, "sine", "y", 5, 25, 200)
                self.assertGreater(len(self.lib.sent), sent, ceiling)

    def test_benchbase_sends_either_way(self):
        for units in (None, "20261213-150000: found 10000", record()):
            self.lib = CommandLib()
            with mock.patch.object(moza, "UNITS_CONFIRMED", units):
                b = self.opened(moza.BenchBase)
                b.periodic(1, "sine", "y", 5, 25, 200)
                b.spring(7, "x", 50, 10, 500)
                b.constant(2, "y", 5, 300)
                b.damper(3, "y", 50, 10, 500)
            self.assertEqual([s[0] for s in self.lib.sent if s[0] in (604, 606, 607)],
                             [606, 607, 604, 607], units)


class Torque(Effects):
    """torque(): SDK parameters 95 and 96 by MOZA's names, read (never written); MozaBase's since
    plan 4.6 A, with the ids looked up at the first call (BenchBase's at its open)."""

    def test_reads_the_two_parameters_as_numbers(self):
        b = self.opened(moza.BenchBase)
        self.assertEqual(b.torque_xy(), (-0.0076, 0.0014))
        self.assertEqual(b.torque(), {"x": -0.0076, "y": 0.0014})      # plan 13.6's shape
        self.assertEqual(set(self.new_calls()), {"Moza_DeviceParameterFetchSync"})
        self.assertEqual(self.lib.sent, [])

    def test_mozabase_reads_it_too_looking_the_ids_up_once(self):
        b = self.opened()
        self.assertEqual(b.torque(), {"x": -0.0076, "y": 0.0014})
        self.assertEqual(b.torque_xy(), (-0.0076, 0.0014))
        calls = self.new_calls()
        self.assertEqual(calls.count("Moza_DeviceParameterGetIdByName"), 2)
        self.assertEqual(set(calls), {"Moza_DeviceParameterGetIdByName",
                                      "Moza_DeviceParameterFetchSync"})
        self.assertEqual(self.lib.sent, [])

    def test_the_service_reads_it_only_through_the_governor_under_trace(self):
        # Plan 13 R60 (the lead's ruling, Dec 13): the service reads the torque only with --trace,
        # while active, through Governor.torque(); nothing else of the service reads it.
        reads = {name: torque_reads((tl.PACKAGE / name).read_text(encoding="utf-8"))
                 for name in ("service.py", "governor.py", "sources.py", "effects.py", "base.py")}
        for name in ("sources.py", "effects.py"):
            self.assertNotIn("torque(", (tl.PACKAGE / name).read_text(encoding="utf-8"), name)
        self.assertEqual(reads["sources.py"] + reads["effects.py"] + reads["base.py"], [])
        self.assertTrue(all(fn == "torque" for fn, _, _ in reads["governor.py"]), reads)
        self.assertTrue(all(fn == "_read_torque" for fn, _, _ in reads["service.py"]), reads)
        calls = trace_gated_calls((tl.PACKAGE / "service.py").read_text(encoding="utf-8"),
                                  "_read_torque")
        self.assertTrue(calls and all(calls), calls)    # every call under `self.trace` and "active"

    def test_the_torque_rule_can_fail(self):
        self.assertEqual(torque_reads("def f(b):\n    return b.torque()\n"), [("f", 2, "call")])
        self.assertEqual(torque_reads("def g(b):\n    r = getattr(b, 'torque', None)\n"),
                         [("g", 2, "getattr")])
        self.assertEqual(torque_reads('def torque(self):\n    """b.torque() in words"""\n'), [])
        self.assertEqual(trace_gated_calls("def t(self):\n    if self.trace:\n        self.r(1)\n"
                                           "    self.r(2)\n", "r"), [False, False])
        self.assertEqual(trace_gated_calls("def t(self):\n    if self.trace and s == 'active':\n"
                                           "        self.r(1)\n", "r"), [True])

    def test_not_listed_is_a_fault(self):
        self.lib = CommandLib(extra={})
        b = self.opened(moza.BenchBase)
        with self.assertRaises(base.BaseFault):
            b.torque_xy()
        self.assertIsNone(b.torque())                   # plan 13.6: None when it cannot be read
        self.assertEqual(self.new_calls(), [])
        b.close()
        with self.assertRaises(base.BaseUnavailable):
            b.torque()

    def test_benchbase_info_reads_the_bench_parameters_and_mozabase_does_not(self):
        info = self.opened(moza.BenchBase).info()
        for key, name in moza.BENCH_PARAMETERS:
            self.assertEqual(info[key], EXTRA[name][1])
        plain = self.opened().info()
        self.assertFalse(set(k for k, _ in moza.BENCH_PARAMETERS) & set(plain))
        self.assertNotIn("torque_x", info)


class SpringGate(Effects):
    """R61 (plan 13.7), G8 and R122 (plan 13.22.4, 13.22.10): MozaBase sends no spring unless
    SPRING_CONFIRMED is the record of a passed `grip` step at the present saturation scale whose
    `ceiling`, a whole number, is at least the present SATURATION_CEILING; BenchBase is not held by
    it (the bench measures the unit). UNITS_CONFIRMED is valid here, so only the spring's gate is in
    play."""

    def test_ships_with_the_grip_record(self):
        import ast
        text = (tl.PACKAGE / "moza.py").read_text(encoding="utf-8")
        line = [s for s in text.splitlines() if s.startswith("SPRING_CONFIRMED =")]
        self.assertEqual(len(line), 1)
        value = ast.literal_eval(line[0].split("=", 1)[1].strip())
        self.assertEqual(value, GRIP_RECORD)
        self.assertEqual(value["unit"], moza.FULL_SCALE["saturation"])
        self.assertLessEqual(moza.SATURATION_CEILING, value["ceiling"])

    def test_R122_another_unit_a_lower_ceiling_or_none_refuses_with_no_dll_call(self):
        b = self.opened()
        cap, top = limits.SPRING_CAP_PCT, moza.SATURATION_CEILING
        for spring in (None, "20261214-141337: found 32767", {"stamp": "s"}, ["s", 32767, 8192],
                       spring_record(""), spring_record("  "), spring_record(None),
                       spring_record(unit=10000), spring_record(unit=65535),      # another unit
                       spring_record(unit=None), spring_record(unit=True),
                       spring_record(unit="32767"),
                       spring_record(ceiling=top - 1), spring_record(ceiling=2500),  # a lower one
                       spring_record(ceiling=0), spring_record(ceiling=-top),
                       {"stamp": "s", "unit": moza.FULL_SCALE["saturation"]},     # no ceiling
                       spring_record(ceiling=None), spring_record(ceiling=str(top)),
                       spring_record(ceiling=float(top)),                       # not a whole number
                       spring_record(ceiling=float("inf")), spring_record(ceiling=float("nan"))):
            with mock.patch.object(moza, "SPRING_CONFIRMED", spring):
                self.assert_refused(lambda: b.spring(7, "y", 100, cap, 500), moza.SpringUnconfirmed)
                self.assert_refused(lambda: b.spring(8, "x", 50, 1, 500), moza.SpringUnconfirmed)
        with mock.patch.object(moza, "SATURATION_CEILING", 1), \
                mock.patch.object(moza, "SPRING_CONFIRMED", spring_record(ceiling=True)):
            self.assert_refused(lambda: b.spring(7, "y", 50, 10, 500), moza.SpringUnconfirmed)
        # A ceiling raised since, past the record's own (8,192 since T823's 5,461 left room under it).
        with mock.patch.object(moza, "SATURATION_CEILING", GRIP_RECORD["ceiling"] + 1):
            self.assert_refused(lambda: b.spring(7, "y", 100, cap, 500), moza.SpringUnconfirmed)
        with mock.patch.dict(moza.FULL_SCALE, {"saturation": 65535}):    # a unit changed since
            self.assert_refused(lambda: b.spring(7, "y", 100, 10, 500), moza.SpringUnconfirmed)
        self.assertEqual(self.new_calls(), [])
        self.assertFalse(b.started)
        self.assertTrue(issubclass(moza.SpringUnconfirmed, base.Refused))
        self.assertIs(moza.SpringUnconfirmed.not_a_fault, True)     # the governor skips it (T734)
        self.assertFalse(getattr(moza.UnitsUnconfirmed, "not_a_fault", False))
        with mock.patch.object(moza, "SPRING_CONFIRMED", None):
            b.periodic(1, "sine", "y", 5, 25, 200)      # the other effects are not held by it
        self.assertEqual([s[0] for s in self.lib.sent if s[0] in (606, 607)], [606])

    def test_R122_the_record_sends_the_spring_cap_at_the_raw_ceiling(self):
        b = self.opened()
        cap = limits.SPRING_CAP_PCT
        b.spring(7, "y", 100, cap, 500)                 # as shipped: GRIP_RECORD
        with mock.patch.object(moza, "SPRING_CONFIRMED", spring_record(ceiling=16384)):
            b.spring(8, "x", 50, 10, 500)               # a record above the ceiling holds too
        sent = [s[1] for s in self.lib.sent if s[0] == 607]
        self.assertEqual([v[:7] for v in sent], [[7, 0, 0, 10000, 10000, 5461, 5461],
                                                 [8, 0, 0, 5000, 5000, 3277, 3277]])
        self.assertEqual(sent[0][5], moza.SATURATION_CEILING)     # 2/3 of a quarter: 5,461 (T823)
        self.assertEqual(moza.raw("saturation", cap), moza.SATURATION_CEILING)

    def test_benchbase_sends_either_way(self):
        for spring in (None, spring_record(unit=65535), spring_record(ceiling=2500),
                       {"stamp": "s", "unit": moza.FULL_SCALE["saturation"]}, spring_record()):
            self.lib = CommandLib()
            with mock.patch.object(moza, "SPRING_CONFIRMED", spring):
                self.opened(moza.BenchBase).spring(7, "x", 50, 10, 500)
            self.assertEqual([s[0] for s in self.lib.sent if s[0] == 607], [607], spring)


class Refusals(Effects):
    """R2, R3 and the rest of check_command: refused before any DLL call."""

    def test_R2_magnitude_and_saturation(self):
        b = self.opened(moza.BenchBase)
        cap, spring = limits.HARD_CAP_PCT, limits.SPRING_CAP_PCT
        for bad in (cap + 0.01, math.nan, math.inf, -1, "5", None, True):
            self.assert_refused(lambda: b.periodic(1, "sine", "y", bad, 25, 200))
            self.assert_refused(lambda: b.spring(7, "y", 50, bad, 500))
            self.assert_refused(lambda: b.damper(7, "y", 50, bad, 500))
            if bad != -1:
                self.assert_refused(lambda: b.constant(2, "y", bad, 300))
        for bad in (spring + 0.01, cap):                   # a saturation: over its raw ceiling
            self.assert_refused(lambda: b.spring(7, "y", 50, bad, 500))
            self.assert_refused(lambda: b.damper(7, "y", 50, bad, 500))
        self.assert_refused(lambda: b.constant(2, "y", -(cap + 0.01), 300))
        self.assert_refused(lambda: b.constant(2, "y", -math.inf, 300))
        self.assertEqual(self.lib.sent, [])
        b.periodic(1, "sine", "y", cap, 25, 200)           # the cap itself passes
        b.constant(2, "y", -cap, 300)
        b.spring(7, "y", 50, spring, 500)                  # and the spring cap as a saturation
        self.assertLessEqual({604, 606, 607}, {s[0] for s in self.lib.sent})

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
        self.assert_refused(lambda: b.periodic(max(limits.SLOTS) + 1, "sine", "y", 5, 25, 200))
        self.assert_refused(lambda: b.periodic(1, "sine", "z", 5, 25, 200))
        self.assert_refused(lambda: b.periodic(1, "triangle", "y", 5, 25, 200))
        self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 9, 200))
        self.assert_refused(lambda: b.periodic(1, "sine", "y", 5, 201, 200))
        self.assert_refused(lambda: b.spring(7, "y", 101, 10, 500))
        self.assert_refused(lambda: b.spring(7, "y", -1, 10, 500))
        self.assert_refused(lambda: b.damper(3, "y", 101, 10, 500))
        self.assert_refused(lambda: b.constant(2, "z", 5, 300))
        self.assert_refused(lambda: b.stop(max(limits.SLOTS) + 1))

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

    def test_effects_on_a_closed_base_are_refused_with_no_call(self):
        """A base never opened holds no hold: `_send` refuses first (plan 13.18 L3); `stop` with
        a slot still says the base is not open."""
        b = moza.BenchBase(self.manifest, self.tmp, self.loader)
        with self.assertRaisesRegex(base.Refused, "^no hold"):
            b.periodic(1, "sine", "y", 5, 25, 200)
        with self.assertRaisesRegex(base.Refused, "^no hold"):
            b.stop_all()
        with self.assertRaises(base.BaseUnavailable):
            b.stop(1)
        self.assertEqual(self.lib.calls, [])


class Mapping(Effects):
    """Our units to MOZA's fields, field by field (a magnitude's 32767 = 100 %, a coefficient's and
    a saturation's 10000; the axis fields of U7)."""

    def test_first_effect_starts_the_session_and_registers_its_slot(self):
        b = self.opened()
        b.periodic(3, "square", "y", 12.5, 50, 300)
        self.assertEqual(self.lib.sent, [
            (610, [2], True), (610, [1], True),             # guide section 4: reset, then start
            (603, [3, 3], True),                            # type 3 Square, index 3
            (606, [3, 4096, 0, 0, 50, 300, 7, 0, 0], False),    # 12.5 % of 32767
            (609, [3, 1], False)])                          # start
        self.assertTrue(b.started)

    def test_a_refresh_updates_and_starts_again_without_registering(self):
        b = self.opened()
        b.periodic(1, "sine", "x", 5, 25, 500)
        n = len(self.lib.sent)
        b.periodic(1, "sine", "x", 6, 25, 500)
        self.assertEqual(self.lib.sent[n:], [(606, [1, 1966, 0, 0, 25, 500, 7, 9000, 9000], False),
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
        # Saturations at the measured unit (R122): 10 % of 32767 is raw 3,277, 15 % raw 4,915.
        self.assertIn((607, [7, 0, 0, 5000, 5000, 3277, 3277, 0, 500, 7, 9000, 9000], False),
                      self.lib.sent)
        b.damper(8, "y", 100, 15, 400)
        self.assertIn((603, [9, 8], True), self.lib.sent)
        self.assertIn((607, [8, 0, 0, 10000, 10000, 4915, 4915, 0, 400, 7, 0, 0], False),
                      self.lib.sent)

    def test_constant_fields_and_direction(self):
        b = self.opened(moza.BenchBase)
        b.constant(4, "y", -10, 300)
        self.assertIn((603, [1, 4], True), self.lib.sent)
        self.assertIn((604, [4, -3277, 300, 0, 1, 1, 0, 0], False), self.lib.sent)
        b.constant(4, "x", 25, 300)
        self.assertIn((604, [4, 8192, 300, 1, 1, 1, 9000, 9000], False), self.lib.sent)

    def test_close_itself_sends_stop_all_once_before_the_device_closes(self):
        """Review T1057 F5: with an effect playing and no stop of the caller's, what ends it at the
        service's end is close()'s own stop-all."""
        b = self.opened()
        b.periodic(1, "sine", "y", 5, 25, 200)
        sent, calls = len(self.lib.sent), len(self.lib.calls)
        b.close()
        self.assertEqual(self.lib.sent[sent:], [(610, [3], True)])
        names = self.lib.calls[calls:]
        self.assertEqual(names[-2:], ["Moza_DeviceClose", "Moza_Shutdown"])
        self.assertTrue(names[:-2], "the stop-all's call comes before the device's close")
        self.assertNotIn("Moza_DeviceClose", names[:-2])
        b.close()                                           # idempotent: no second one
        self.assertEqual(len(self.lib.sent), sent + 1)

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
        self.assertEqual(moza.raw("magnitude", 12.345), 4045)
        self.assertEqual(moza.raw("magnitude", -25), -8192)
        self.assertEqual(moza.raw("saturation", 12.345), 4045)      # the scale 32767 (R122)
        self.assertEqual(moza.raw_period(25), 25)



class RawSpring(Effects):
    """R120 (plan 13.22.4 G7): BenchBase.spring_raw, the bench's raw spring, held to its own ceilings
    before any DLL call; MozaBase has none, and raw()'s ceilings do not move."""

    def test_R120_each_ceiling_passes_and_one_more_is_refused(self):
        """Ruling T831 BL1: the bench's saturation ceiling is 8,192 (16,384 until T833); the
        literals sent at it and refused one above, with no DLL call."""
        b = self.opened(moza.BenchBase)
        for c, s in ((32768, 2500), (100, 8193)):
            self.assert_refused(lambda: b.spring_raw(7, "y", c, s, 500))
        self.assertEqual(self.lib.sent, [])
        b.spring_raw(7, "x", 32767, 8192, 500)
        sent = [v for cid, v, _ in self.lib.sent if cid == moza.CMD_CONDITION]
        self.assertEqual(sent, [[7, 0, 0, 32767, 32767, 8192, 8192, 0, 500,
                                 *moza.AXIS_FIELDS["x"]]])
        self.assertEqual((moza.BENCH_COEFFICIENT_CEILING, moza.BENCH_SATURATION_CEILING),
                         (32767, 8192))

    def test_BL1_the_benchs_saturation_ceiling_is_grips_cap_under_the_hard_ceiling(self):
        """Ruling T831 BL1: the ceiling is GRIP_CAP_PCT's raw at the measured unit (a true quarter),
        and its share of torque is at most the hard ceiling."""
        from scffb import bench
        unit = moza.FULL_SCALE["saturation"]
        self.assertEqual(moza.BENCH_SATURATION_CEILING, round(bench.GRIP_CAP_PCT / 100 * unit))
        self.assertLessEqual(moza.BENCH_SATURATION_CEILING * 100 / unit, limits.HARD_CAP_PCT)

    def test_R120_bools_floats_negatives_and_bad_fields_are_refused(self):
        b = self.opened(moza.BenchBase)
        for args in ((7, "y", True, 2500, 500), (7, "y", 100, 2500.0, 500), (7, "y", 100.0, 2500, 500),
                     (7, "y", -1, 2500, 500), (7, "y", 100, -1, 500), (14, "y", 100, 2500, 500),
                     (7, "z", 100, 2500, 500), (7, "y", 100, 2500, limits.MAX_LIFE_MS + 1),
                     (7, "y", 100, 2500, 0)):
            self.assert_refused(lambda: b.spring_raw(*args))
        self.assertEqual(self.lib.sent, [])

    def test_R120_the_raw_path_is_the_benchs_alone(self):
        self.assertFalse(hasattr(moza.MozaBase, "spring_raw"))
        # R120 kept `raw()`'s ceilings at 10,000 and 2,500 through stage G-A; stage G-B moved the
        # saturation's to 8,192 after the passed `grip` (R122), and T823 to 5,461 with the 50 %
        # ceiling. The bench's own stay above them.
        self.assertEqual((moza.COEFFICIENT_CEILING, moza.SATURATION_CEILING), (10000, 5461))
        self.assertLess(moza.SATURATION_CEILING, moza.BENCH_SATURATION_CEILING)
        with self.assertRaises(base.Refused):
            moza.raw("saturation", 16.7)
        with self.assertRaises(base.Refused):
            moza.raw("coefficient", 100.01)
        for path in sorted(tl.PACKAGE.glob("*.py")):
            if path.name not in ("bench.py", "moza.py"):
                self.assertNotIn("spring_raw", path.read_text(encoding="utf-8"), path.name)


class RawSpringCenter(Effects):
    """R131 (plan 13.23, OF2): BenchBase.spring_raw's `center`, the raw centerPointOffset, held to
    plus or minus BENCH_CENTER_MAX before any DLL call; left out, the fields are those of before."""

    def test_R131_the_fields_sent_for_each_center(self):
        b = self.opened(moza.BenchBase)
        b.spring_raw(7, "y", 1000, 2500, 300)
        for center in (0, 32767, -32767):
            b.spring_raw(7, "y", 1000, 2500, 300, center=center)
        sent = [v for cid, v, _ in self.lib.sent if cid == moza.CMD_CONDITION]
        self.assertEqual(sent, [[7, 0, c, 1000, 1000, 2500, 2500, 0, 300, *moza.AXIS_FIELDS["y"]]
                                for c in (0, 0, 32767, -32767)])
        self.assertEqual(moza.BENCH_CENTER_MAX, 32767)

    def test_R131_a_center_out_of_range_a_bool_or_a_float_is_refused_unsent(self):
        b = self.opened(moza.BenchBase)
        for center in (32768, -32768, True, 1.0, None, "1"):
            self.assert_refused(lambda: b.spring_raw(7, "y", 1000, 2500, 300, center=center))
        self.assertEqual(self.lib.sent, [])

    def test_R131_the_service_has_no_center(self):
        import inspect
        self.assertNotIn("center", inspect.signature(moza.MozaBase._condition).parameters)
        self.assertNotIn("center", inspect.signature(moza.MozaBase.spring).parameters)
        b = self.opened(moza.BenchBase)
        b.damper(3, "x", 50, 10, 300)
        sent = [v for cid, v, _ in self.lib.sent if cid == moza.CMD_CONDITION]
        self.assertEqual(sent[0][2], 0)


class RawDamper(Effects):
    """The lead's ruling A2 on stage G-B (R52, R62): BenchBase.damper_raw, the bench's raw damper
    for its hands-off `damper` step. MOZA's Damper type with the raws as given, whatever
    FULL_SCALE["saturation"] holds; spring_raw's refusals before any DLL call; MozaBase has none."""

    def test_A2_the_damper_type_and_the_raws_as_given_whatever_the_scale(self):
        for scale in (10000, 32767):
            with self.subTest(scale=scale), mock.patch.dict(moza.FULL_SCALE, {"saturation": scale}):
                b = self.opened(moza.BenchBase)
                n = len(self.lib.sent)
                b.damper_raw(8, "y", 10000, 1000, 400)
                b.damper_raw(8, "x", 32767, 8192, 500)      # the bench's ceilings (BL1, T831)
                self.assertEqual(
                    [s for s in self.lib.sent[n:] if s[0] in (moza.CMD_NEW, moza.CMD_CONDITION)],
                    [(moza.CMD_NEW, [9, 8], True),                       # MOZA's Damper, type 9
                     (moza.CMD_CONDITION, [8, 0, 0, 10000, 10000, 1000, 1000, 0, 400,
                                           *moza.AXIS_FIELDS["y"]], False),
                     (moza.CMD_CONDITION, [8, 0, 0, 32767, 32767, 8192, 8192, 0, 500,
                                           *moza.AXIS_FIELDS["x"]], False)])
                m = len(self.lib.sent)
                self.assert_refused(lambda: b.damper_raw(8, "x", 32767, 8193, 500))
                self.assertEqual(self.lib.sent[m:], [])                  # no DLL call one above
                b.close()

    def test_A2_spring_raws_refusals_before_any_dll_call(self):
        b = self.opened(moza.BenchBase)
        for args in ((7, "y", True, 1000, 500), (7, "y", 100, True, 500), (7, "y", 100, 1000.0, 500),
                     (7, "y", 100.0, 1000, 500), (7, "y", None, 1000, 500), (7, "y", 100, "1000", 500),
                     (7, "y", -1, 1000, 500), (7, "y", 100, -1, 500),
                     (7, "y", moza.BENCH_COEFFICIENT_CEILING + 1, 1000, 500),
                     (7, "y", 100, moza.BENCH_SATURATION_CEILING + 1, 500), (14, "y", 100, 1000, 500),
                     (7, "z", 100, 1000, 500), (7, "y", 100, 1000, limits.MAX_LIFE_MS + 1),
                     (7, "y", 100, 1000, 0)):
            with self.subTest(args=args):
                self.assert_refused(lambda: b.damper_raw(*args))
        self.assertEqual(self.lib.sent, [])

    def test_A2_the_raw_damper_is_the_benchs_alone(self):
        self.assertFalse(hasattr(moza.MozaBase, "damper_raw"))
        for path in sorted(tl.PACKAGE.glob("*.py")):
            if path.name not in ("bench.py", "moza.py"):
                self.assertNotIn("damper_raw", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
