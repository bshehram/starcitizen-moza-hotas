"""Stage R2: the session recorder's rig part (`scdash/riginput.py` with a sink; T220's DESIGN.md §4.3,
§4.4, its "The sink, exactly" table the contract every line here is checked against).

Over the fakes of tests/test_riginput.py (`World`, `Fn`, `Steps`, `Script`, `Live`, imported, the file
itself untouched), with the three functions the recording adds to hid.dll (`RecWorld`) written out
again here from their documented prototypes, so that the backend's own table is checked against them.
Two parts:

- **The old tests again, with a sink** (`With*` classes): test_riginput.py's reader and HID classes
  subclassed, every reader made with a recorder sink that checks each line as it comes, every
  `HidBackend` recording, and every `take()` checked: its `seq` is a `btn` line's with `v` 1, the same
  device and button. Their own assertions are what the reader gave without a sink, so `take()` and the
  backend's `buttons()` are shown unchanged. Two tests whose premise a sink changes on purpose (a
  release is an edge with a sink, so it has a look: DESIGN §4.4 point 7) are replaced by versions
  that say so.
- **The recording itself:** every button both ways in report order, the stamps, the settle window's
  `held` line, a device with no span, the axis spans, the bounds, the contract, the one finder, the
  no-sink path, the foreground word, a sink that raises.

No test here reaches a real device: the run sets the tests' fence, and every backend is a stand-in or
an `HidBackend` over the fakes."""
import json
import unittest
from unittest import mock

import scdash_testlib as lib  # noqa: F401 - the fence, the paths
import ctypes
import ctypes.wintypes as wt
import test_riginput as tr
from scdash import riginput as ri

MTQ, AB6 = ri.MTQ, ri.AB6
m = tr.m
SETTLE = tr.SETTLE
GAME, OTHER = tr.GAME, tr.OTHER
P = ctypes.POINTER
SUCCESS = tr.SUCCESS
NOT_FOUND = -1072627708                          # HIDP_STATUS_USAGE_NOT_FOUND
WORD = {MTQ: "MTQ", AB6: "AB6"}

# HidP_GetValueCaps, HidP_SetUsageValue and HidP_GetUsageValue as hidpi.h declares them [ref: Microsoft
# Learn, read for the stage]: report type, then (page, link collection, usage, value or its pointer),
# the preparsed data, the report and its length.
REC_SIGNATURES = {
    "HidP_GetValueCaps": (ctypes.c_long, [ctypes.c_int, P(ri._HIDP_VALUE_CAPS), P(wt.USHORT), ctypes.c_void_p]),
    "HidP_SetUsageValue": (ctypes.c_long, [ctypes.c_int, wt.USHORT, wt.USHORT, wt.USHORT, wt.ULONG, ctypes.c_void_p,
                                           ctypes.c_char_p, wt.ULONG]),
    "HidP_GetUsageValue": (ctypes.c_long, [ctypes.c_int, wt.USHORT, wt.USHORT, wt.USHORT, P(wt.ULONG),
                                           ctypes.c_void_p, ctypes.c_char_p, wt.ULONG]),
}
USAGE = {v: k for k, v in ri.AXIS_NAMES.items()}
# (usage, link collection, first byte, bytes, logical min, logical max[, options]): eight 16-bit axes in
# bytes 1 to 16, before the buttons (bytes 17 to 32). The old tests' `report(axis=i)` writes byte 1, so
# it moves X. SL1's maximum as a descriptor writes 65535 in two bytes: -1.
DEFAULT_AXES = ((0x30, 0, 1, 2, 0, 65535), (0x31, 0, 3, 2, 0, 65535), (0x32, 0, 5, 2, 0, 65535),
                (0x33, 0, 7, 2, 0, 65535), (0x34, 0, 9, 2, 0, 65535), (0x35, 0, 11, 2, 0, 65535),
                (0x36, 0, 13, 2, 0, 65535), (0x37, 0, 15, 2, 0, -1))
JUNK = bytes([18]) + bytes([0xFF] * 33)          # an AB6 force-feedback report (id 18), every byte set


class RecWorld(tr.World):
    """test_riginput's World with the recording's three value functions; a device's axes are its
    `axes` (DEFAULT_AXES when it has none). Options of an axis: `set` "none" (setting it changes no
    byte) or "error"; `at` (the byte setting it writes, when not its own)."""

    def __init__(self, devices=(), **kw):
        super().__init__(devices, **kw)
        self.value_reads = 0
        hid = self.dlls["hid"]
        for name in REC_SIGNATURES:
            object.__setattr__(hid, name, tr.Fn(self, "hid", name, getattr(self, name)))

    @staticmethod
    def axes_of(dev):
        return getattr(dev, "axes", DEFAULT_AXES)

    def _axis(self, dev, usage, link):
        for a in self.axes_of(dev):
            if a[0] == usage and a[1] == link:
                return a
        return None

    def HidP_GetCaps(self, pp, ref):
        st = super().HidP_GetCaps(pp, ref)
        dev, _ = self._dev_of(pp)
        ref._obj.NumberInputValueCaps = len(self.axes_of(dev))
        return st

    def HidP_GetValueCaps(self, kind, arr, nref, pp):
        dev, _ = self._dev_of(pp)
        if kind != 0:
            self.fault("value caps of a report other than input")
        axes = self.axes_of(dev)
        n = min(nref._obj.value, len(axes))
        for i, a in enumerate(axes[:n]):
            c = arr[i]
            c.UsagePage, c.ReportID, c.IsRange, c.UsageMin, c.UsageMax = 1, 1, 0, a[0], a[0]
            c.LinkCollection, c.BitSize, c.ReportCount, c.LogicalMin, c.LogicalMax = a[1], a[3] * 8, 1, a[4], a[5]
        nref._obj.value = n
        return SUCCESS

    def HidP_SetUsageValue(self, kind, page, link, usage, value, pp, buf, length):
        dev, _ = self._dev_of(pp)
        if (kind, page) != (0, 1) or len(buf.raw) != length:
            self.fault("HidP_SetUsageValue asked for something else")
        a = self._axis(dev, usage, link)
        opt = (a[6] if len(a) > 6 else {}) if a is not None else {}
        if a is None or opt.get("set") == "error":
            return NOT_FOUND
        raw = bytearray(buf.raw)
        if opt.get("set") != "none":
            off = opt.get("at", a[2])
            raw[off:off + a[3]] = (value & ((1 << a[3] * 8) - 1)).to_bytes(a[3], "little")
        ctypes.memmove(buf, bytes(raw), len(raw))
        return SUCCESS

    def HidP_GetUsageValue(self, kind, page, link, usage, vref, pp, report, length):
        dev, _ = self._dev_of(pp)
        self.value_reads += 1
        if (kind, page) != (0, 1) or len(report) != length:
            self.fault("HidP_GetUsageValue asked for something else")
        a = self._axis(dev, usage, link)
        if a is None or getattr(dev, "value_fails", False):
            return NOT_FOUND
        vref._obj.value = int.from_bytes(report[a[2]:a[2] + a[3]], "little")
        return SUCCESS


def rep(dev, *buttons, rid=1, **axes):
    """A report with these buttons held and these axes (by name) at these raw values."""
    r = bytearray(dev.report(*buttons, rid=rid))
    for name, v in axes.items():
        a = [x for x in RecWorld.axes_of(dev) if x[0] == USAGE[name]][0]
        r[a[2]:a[2] + a[3]] = int(v).to_bytes(a[3], "little")
    return bytes(r)


def ab6_as_read():
    """The AB6 with its buttons where its own preparsed data put them [seen 2026-12-03, riginput's
    `_learn_span`]: usage 1 at bit 4 of byte 17, so the run of 128 bits takes 17 bytes and ends at bit
    3 of byte 33 (the other tests' fakes, and the MTQ, start theirs on a byte)."""
    d = tr.ab6_dev()
    d.places = {b: (17 + (b + 3) // 8, 1 << ((b + 3) % 8)) for b in range(1, 129)}
    return d


def beside_the_run(report):
    """An ab6_as_read() report with the four bits before its run and the four after it set: no button."""
    r = bytearray(report)
    r[17] |= 0x0F
    r[33] |= 0xF0
    return bytes(r)


# ---------------------------------------------------------------------------- the sink and its contract

def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def line_problems(kind, ns, f):
    """Every way a sink call breaks DESIGN §4.4's table ("The sink, exactly"): the kind, the stamp,
    and each kind's exact keys and value types."""
    out = []
    if not _int(ns) or ns < 0:
        out.append("mono_ns not an int")
    if not isinstance(f, dict):
        return out + ["fields not a dict"]
    if f.get("d") not in ("MTQ", "AB6"):
        out.append("d not a device word")
    keys = set(f)

    def need(want, **types):
        if keys != set(want):
            out.append("%s keys %s" % (kind, sorted(keys)))
        for k, ok in types.items():
            if k in f and not ok(f[k]):
                out.append("%s %s=%r" % (kind, k, f[k]))

    bit = lambda v: v in (0, 1) and _int(v)                       # noqa: E731
    if kind in ("found", "lost"):
        need({"d"})
    elif kind == "held":
        need({"d", "b"}, b=lambda v: isinstance(v, list) and all(_int(x) and x >= 1 for x in v) and v == sorted(v))
    elif kind == "btn":
        need({"d", "b", "v", "seq", "fg", "est", "gap"}, b=lambda v: _int(v) and v >= 1, v=bit,
             seq=lambda v: _int(v) and v >= 1, fg=lambda v: v in ri.FG_WORDS, est=bit, gap=bit)
    elif kind == "axis":
        if f.get("s") == 1:
            need({"d", "a", "s", "fg"}, a=lambda v: v in ri.AXIS_NAMES.values(), s=_int,
                 fg=lambda v: v in ri.FG_WORDS)
        else:
            need({"d", "a", "s", "pos"}, a=lambda v: v in ri.AXIS_NAMES.values(), s=lambda v: v == 0 and _int(v),
                 pos=lambda v: v is None or (isinstance(v, float) and 0.0 <= v <= 1.0))
    elif kind == "rigstat":
        need({"d", "polls", "full", "reports", "maxgap", "p95"}, polls=_int, full=_int, reports=_int, maxgap=_int,
             p95=_int)
    elif kind == "mute":
        if f.get("s") == 1:
            need({"d", "b", "s"}, b=_int, s=_int)
        else:
            need({"d", "b", "s", "n"}, b=_int, s=lambda v: v == 0 and _int(v), n=_int)
    elif kind == "drop":
        need({"d", "n", "why"}, n=lambda v: _int(v) and v > 0, why=lambda v: v == "rate")
    else:
        out.append("an unknown kind " + repr(kind))
    return out


class Rec:
    """A recorder sink: each call checked as it comes (the reader swallows a sink's exception, so a
    problem is kept, not raised), the lines kept in order."""

    def __init__(self):
        self.lines = []
        self.bad = []

    def __call__(self, kind, mono_ns, fields):
        self.bad.extend(line_problems(kind, mono_ns, fields))
        self.lines.append((kind, mono_ns, fields))

    def of(self, kind, **match):
        return [f for k, _, f in self.lines if k == kind and all(f.get(a) == b for a, b in match.items())]

    def btn(self, d=None):
        return [(f["d"], f["b"], f["v"]) for f in self.of("btn") if d is None or f["d"] == d]


def classify(pid):
    return {GAME: "game", OTHER: "other", None: "none"}.get(pid, "unknown")


READERS = []


class SinkReader(ri.RigReader):
    """A RigReader made with a recorder sink unless one is given; its `take()` checks every edge's seq
    against the sink's `btn` lines (`bad`) before handing on what the caller asked for."""

    def __init__(self, *a, **kw):
        kw.setdefault("sink", Rec())
        kw.setdefault("classify", classify)
        super().__init__(*a, **kw)
        READERS.append(self)

    def take(self, with_seq=False):
        out = super().take(with_seq=True)
        sink = self._sink
        if isinstance(sink, Rec):
            press = {(f["d"], f["b"], f["seq"]) for f in sink.of("btn", v=1)}
            for e in out:
                if len(e) == 4 and (WORD[e[0]], e[1], e[3]) not in press:   # (a test may queue other shapes itself)
                    sink.bad.append("take() edge %s %d seq %d has no btn line with v 1" % (e[0], e[1], e[3]))
        return out if with_seq else [e[:3] for e in out]

    def status(self):
        """The old tests compare status() whole: the recording's own block (NoSpan checks it) left out."""
        out = super().status()
        out.pop("record", None)
        return out


class RecHid(ri.HidBackend):
    """An HidBackend recording from its making (as the reader with a sink makes it)."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.record_all()


class WithASink:
    """Mixed in before one of test_riginput's classes: every reader gets a sink, every HidBackend
    records, the fakes have the value functions; after each test, no line broke the contract."""

    def setUp(self):
        READERS.clear()
        for p in (mock.patch.object(ri, "RigReader", SinkReader), mock.patch.object(ri, "HidBackend", RecHid),
                  mock.patch.object(tr, "World", RecWorld), mock.patch.dict(tr.SIGNATURES["hid"], REC_SIGNATURES)):
            p.start()
            self.addCleanup(p.stop)
        super().setUp()

    def tearDown(self):
        for r in READERS:
            if isinstance(r._sink, Rec):
                self.assertEqual(r._sink.bad, [], "every line by the contract, every take() edge numbered")
        READERS.clear()
        super().tearDown()


# ---------------------------------------------------------------------------- the old tests, with a sink

class WithASinkTheEdges(WithASink, tr.TheEdges):
    pass


class WithASinkTheBaseline(WithASink, tr.TheBaseline):
    pass


class WithASinkTheNewInterface(WithASink, tr.TheNewInterface):
    pass


class WithASinkTheForegroundLook(WithASink, tr.TheForegroundLook):
    def test_the_edges_of_one_poll_share_one_look(self):
        """Replaced: the same frames, and with a sink the toggle's release at the next poll is an edge
        too (DESIGN §4.4 point 7), so it has a look of its own; the first poll's edges still share one."""
        sc = tr.Script(tr.frames((SETTLE, {MTQ: m(19), AB6: 0}), (1, {MTQ: (m(18), m(17)), AB6: m(4)}),
                                 (3, {MTQ: m(17), AB6: 0})), fg=lambda i: GAME)
        r = sc.run()
        self.assertEqual(r.take(), [(MTQ, 18, GAME), (MTQ, 17, GAME), (AB6, 4, GAME)])
        self.assertEqual(sc.looked_at, [SETTLE, SETTLE + 1])
        self.assertEqual(r._sink.btn(), [("MTQ", 18, 1), ("MTQ", 19, 0), ("MTQ", 17, 1), ("MTQ", 18, 0),
                                         ("AB6", 4, 1), ("AB6", 4, 0)])

    def test_no_look_at_a_poll_without_an_edge(self):
        """Replaced: with a sink a release and a press of a button not watched are edges (DESIGN §4.4
        point 7), so the same frames have a look at exactly those two polls, and none at any other."""
        sc = tr.Script(tr.frames((3, {MTQ: ri.NOT_YET, AB6: ri.NOT_YET}), (3, {MTQ: m(19), AB6: m(4)}),
                                 (SETTLE, {MTQ: m(20), AB6: m(4, 24)}),
                                 (5, {MTQ: m(20, 22, 23, 1, 2), AB6: m(4, 24, 5)}),
                                 (5, {MTQ: 0, AB6: 0}), (1, {MTQ: None}), (tr.polls(12), {MTQ: m(21)})),
                       fg=lambda i: GAME)
        r = sc.run()
        self.assertEqual(r.take(), [])
        self.assertEqual(sc.looked_at, [6 + SETTLE, 11 + SETTLE], "a look at the press and at the release only")
        self.assertEqual(r._sink.btn(), [("MTQ", b, 1) for b in (1, 2, 22, 23)] + [("AB6", 5, 1)]
                         + [("MTQ", b, 0) for b in (1, 2, 20, 22, 23)] + [("AB6", b, 0) for b in (4, 5, 24)])


class WithASinkTheThread(WithASink, tr.TheThread):
    pass


class WithASinkFinding(WithASink, tr.Finding):
    pass


class WithASinkReading(WithASink, tr.Reading):
    pass


class WithASinkInOrder(WithASink, tr.InOrder):
    pass


class WithASinkTheLookOverFakes(WithASink, tr.TheLookOverFakes):
    def test_no_call_without_an_edge(self):
        """Replaced: with a sink the knob let go between two detents is a release, an edge (DESIGN
        §4.4 point 7): one look, at that poll; none in the settle window and none after."""
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        r = self.knob_run(w, mtq, {3: 20, SETTLE + 4: None})
        self.assertEqual(r.take(), [])
        self.assertEqual([c for c in w.calls if c in ("GetForegroundWindow", "GetWindowThreadProcessId")],
                         ["GetForegroundWindow", "GetWindowThreadProcessId"])
        self.assertEqual(r._sink.btn(), [("MTQ", 20, 0)])
        self.assertEqual(r._sink.of("btn")[0]["fg"], "game")


class WithASinkReleasing(WithASink, tr.Releasing):
    pass


class WithASinkTheSeam(WithASink, tr.TheSeam):
    pass


# ---------------------------------------------------------------------------- the recording itself

class RecCase(tr.FakesCase):
    """Over RecWorld; `drive` drives a reader in this thread over an HidBackend on the fakes."""

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(tr.SIGNATURES["hid"], REC_SIGNATURES)
        p.start()
        self.addCleanup(p.stop)

    def world(self, *devices, **kw):
        w = RecWorld(devices, **kw)
        self.worlds.append(w)
        return w

    def drive(self, w, n, each, sink=True, classify=classify, **kw):
        """`each(i)` feeds the reports poll i reads (tr.Steps calls it before poll i); the reader, its sink (a Rec, or None)
        and the backend it made."""
        made = []

        def factory():
            made.append(w.backend())
            return made[-1]

        rec = Rec() if sink is True else sink
        steps = tr.Steps(n, each)
        r = steps.run(factory, sink=rec, classify=classify if rec is not None else None, **kw)
        if isinstance(rec, Rec):
            self.assertEqual(rec.bad, [], "every line by the contract")
        return r, rec, made[0] if made else None

    def both(self, make, n, each_of):
        """The same scenario without a sink and with one: (take() without, take() with seq, the sink)."""
        outs = []
        for sink in (None, True):
            devs = make()
            w = self.world(*devs)
            r, rec, _ = self.drive(w, n, each_of(w, *devs), sink=sink)
            outs.append((r.take(with_seq=True), rec))
            self.assertBalanced(w)
        (plain, _), (seqd, rec) = outs
        return plain, seqd, rec


def poll_ns(i):
    """The reader's stamp of poll i under tr.Steps' clock (1000 s, then one period a poll)."""
    return int(round((1000.0 + i / ri.POLL_HZ) * 1e9))


class EveryButton(RecCase):
    """Done-when 2: every button's press and release in report order; a press and its release in one
    batch both found; `est` and `gap` (DESIGN §4.3); two devices' edges ordered by their stamps. The
    timing tests use the fake's ring (as the class driver does): a read left pending at a poll takes
    the first report that comes, the queue keeps the newest 32, and the poll's new read takes those."""

    def test_presses_and_releases_in_report_order_across_a_batch(self):
        mtq = tr.mtq_dev()
        mtq.ring = True
        w = self.world(mtq)
        at = SETTLE + 3

        def each(i):
            if i == at:      # after the pending read's report, 32: 5 down at 3, 60 at 10, 5 up at 12, 128 at 20, up at 30
                b = ([rep(mtq, 22)] * 3 + [rep(mtq, 22, 5)] * 7 + [rep(mtq, 22, 5, 60)] * 2 + [rep(mtq, 22, 60)] * 8
                     + [rep(mtq, 22, 60, 128)] * 10 + [rep(mtq, 22)] * 2)
                w.feed(mtq, rep(mtq, 22), *b)
            else:
                w.feed(mtq, *[rep(mtq, 22)] * 3)

        r, rec, _ = self.drive(w, SETTLE + 6, each)
        lines = rec.of("btn")
        self.assertEqual([(f["b"], f["v"]) for f in lines],
                         [(5, 1), (60, 1), (5, 0), (128, 1), (60, 0), (128, 0)], "report order, both edges")
        self.assertEqual([f["seq"] for f in lines], list(range(1, 7)), "numbered once, in order")
        self.assertTrue(all(f["est"] == 1 and f["gap"] == 0 and f["fg"] == "game" for f in lines))
        stamps = [t for k, t, _ in rec.lines if k == "btn"]
        self.assertEqual(stamps, [poll_ns(at) - (31 - i) * 1_000_000 for i in (3, 10, 12, 20, 30, 30)])
        self.assertEqual(r.take(), [], "none of them watched")

    def test_a_press_and_its_release_inside_one_batch(self):
        ab6 = tr.ab6_dev()
        w = self.world(ab6)

        def each(i):
            w.feed(ab6, *([rep(ab6)] * 4 + [rep(ab6, 9)] * 2 + [rep(ab6)] * 4 if i == SETTLE + 2 else [rep(ab6)] * 3))

        _r, rec, _ = self.drive(w, SETTLE + 5, each)
        self.assertEqual(rec.btn(), [("AB6", 9, 1), ("AB6", 9, 0)])

    def test_every_ab6_button_from_its_run_inside_a_byte(self):
        """T232 item 2: the AB6 as it reads (`ab6_as_read`: usage 1 at bit 4 of byte 17, a run of 17
        bytes with a shift of 4): each of its 128 buttons pressed, then released, by number."""
        ab6 = ab6_as_read()
        w = self.world(ab6)
        first = SETTLE + 2

        def each(i):
            k = i - first                     # poll first + 2j presses button j + 1, the next releases it
            w.feed(ab6, rep(ab6, k // 2 + 1) if 0 <= k < 256 and k % 2 == 0 else rep(ab6))

        _r, rec, _ = self.drive(w, first + 258, each)
        self.assertEqual(rec.btn(), [("AB6", b, v) for b in range(1, 129) for v in (1, 0)])

    def test_the_ab6_s_presses_and_releases_in_report_order_across_a_batch(self):
        """The same over one batch: 4 and 5 sit either side of a byte's edge in the AB6's run, 128 at its
        last bit (bit 3 of byte 33); the bits beside the run (`beside_the_run`) give nothing."""
        ab6 = ab6_as_read()
        w = self.world(ab6)
        at = SETTLE + 3

        def each(i):
            if i == at:
                b = ([rep(ab6)] * 3 + [rep(ab6, 4)] * 2 + [rep(ab6, 4, 5)] * 2 + [rep(ab6, 5)]
                     + [rep(ab6, 5, 128)] + [beside_the_run(rep(ab6, 128))] + [rep(ab6)])
                w.feed(ab6, *b)
            else:
                w.feed(ab6, *[rep(ab6)] * 3)

        _r, rec, _ = self.drive(w, SETTLE + 6, each)
        self.assertEqual([(f["b"], f["v"]) for f in rec.of("btn")],
                         [(4, 1), (5, 1), (4, 0), (128, 1), (5, 0), (128, 0)])

    def test_the_stamps_est_and_gap(self):
        """A full batch (32): a change at its first report is `gap` 1 (it may lie in what the queue
        dropped), a change later in it `gap` 0; a read left pending at the last poll is anchored there
        plus a report period."""
        mtq = tr.mtq_dev()
        mtq.ring = True
        w = self.world(mtq)
        full, pend, later = SETTLE + 3, SETTLE + 6, SETTLE + 9

        def each(i):
            if i == full:                                            # 40: the pending read's one, the newest 32 kept
                w.feed(mtq, *[rep(mtq, 22)] * 8 + [rep(mtq, 22, 7)] * 32)
            elif i == pend - 1:
                pass                                                 # nothing queued: poll `pend`'s read stays pending
            elif i == pend:                                          # the pending read's report: 8 down
                w.feed(mtq, rep(mtq, 22, 7, 8), rep(mtq, 22, 7, 8))
            elif i == later:                                         # 9 down at the 6th of a full batch
                w.feed(mtq, *[rep(mtq, 22, 7, 8)] * 6 + [rep(mtq, 22, 7, 8, 9)] * 27)
            else:
                held = (22,) + ((7,) if i > full else ()) + ((8,) if i > pend else ()) + ((9,) if i > later else ())
                w.feed(mtq, *[rep(mtq, *held)] * 3)

        _r, rec, _b = self.drive(w, later + 4, each)
        got = {(f["b"], f["v"]): (t, f) for k, t, f in rec.lines if k == "btn"}
        self.assertEqual(sorted(got), [(7, 1), (8, 1), (9, 1)])
        t7, f7 = got[(7, 1)]
        self.assertEqual((f7["est"], f7["gap"]), (1, 1), "at a full batch's first report")
        self.assertEqual(t7, poll_ns(full) - 31 * 1_000_000)
        t8, f8 = got[(8, 1)]
        self.assertEqual((f8["est"], f8["gap"]), (1, 0))
        self.assertEqual(t8, poll_ns(pend - 1) + 1_000_000, "the pending read's first report: the last poll + 1 ms")
        t9, f9 = got[(9, 1)]
        self.assertEqual((f9["est"], f9["gap"]), (1, 0), "later in a full batch")
        self.assertEqual(t9, poll_ns(later) - 26 * 1_000_000)

    def test_two_devices_edges_ordered_by_their_stamps(self):
        mtq, ab6 = tr.mtq_dev(), tr.ab6_dev()
        mtq.ring = ab6.ring = True
        w = self.world(mtq, ab6)
        at = SETTLE + 3

        def each(i):
            if i == at:                                                 # after the pending read's report:
                w.feed(mtq, *[rep(mtq)] * 26 + [rep(mtq, 40)] * 7)     # MTQ 40 at report 25 of 32
                w.feed(ab6, *[rep(ab6)] * 4 + [rep(ab6, 9)] * 29)      # AB6 9 at report 3 of 32
            else:
                w.feed(mtq, *[rep(mtq, 40) if i > at else rep(mtq)] * 2)
                w.feed(ab6, *[rep(ab6, 9) if i > at else rep(ab6)] * 2)

        _r, rec, _ = self.drive(w, SETTLE + 6, each)
        lines = [(t, f["d"], f["seq"]) for k, t, f in rec.lines if k == "btn"]
        self.assertEqual([d for _, d, _ in lines], ["MTQ", "AB6"], "MTQ first within the poll, by seq")
        self.assertEqual([d for _, d, _ in sorted(lines)], ["AB6", "MTQ"], "the AB6's press came first, by t")
        self.assertEqual(lines[1][0], poll_ns(at) - round(28 * 1_036_000))


class BothWays(RecCase):
    """Done-when 3: every scenario with and without a sink gives the same take(); each take() edge's
    seq is a btn line's with v 1, same device and button."""

    REST = (22, 26, 28, 30, 43, 49)

    def check(self, name, make, n, each_of, want=None):
        plain, seqd, rec = self.both(make, n, each_of)
        self.assertEqual([e[:3] for e in plain], [e[:3] for e in seqd], name + ": take() the same both ways")
        if want is not None:
            self.assertEqual(tr.pairs([e[:3] for e in seqd]), want, name)
        press = {(f["d"], f["b"], f["seq"]) for f in rec.of("btn", v=1)}
        for d, b, _p, s in seqd:
            self.assertIn((WORD[d], b, s), press, name + ": the seq of a btn line with v 1")
        self.assertEqual([e[3] for e in plain], list(range(1, len(plain) + 1)), name + ": without, watched only")
        return rec

    def knob(self, sequence, per=4):
        def each_of(w, mtq):
            def each(i):
                if i == SETTLE + 5:
                    w.feed(mtq, *[rep(mtq, d, *self.REST) for d in sequence for _ in range(per)])
                else:
                    w.feed(mtq, *[rep(mtq, 19 if i < SETTLE + 5 else sequence[-1], *self.REST)] * 3)
            return each
        return each_of

    def test_knob_turns(self):
        self.check("19-18-17 in one batch (review T188)", lambda: [tr.mtq_dev()], SETTLE + 12, self.knob([19, 18, 17]),
                   [(MTQ, 18), (MTQ, 17)])
        self.check("19-20-21", lambda: [tr.mtq_dev()], SETTLE + 12, self.knob([19, 20, 21]), [(MTQ, 20), (MTQ, 21)])

        def slow(w, mtq):
            def each(i):
                d = 19 + min(2, max(0, (i - SETTLE) // 5)) if i > SETTLE else 19
                w.feed(mtq, *[rep(mtq, d, *self.REST)] * 3)
            return each
        self.check("a detent a quarter second", lambda: [tr.mtq_dev()], SETTLE + 20, slow, [(MTQ, 20), (MTQ, 21)])

    def taps(self, batch, ring=False):
        def make():
            d = tr.ab6_dev()
            d.ring = ring
            return [d]

        def each_of(w, ab6):
            def each(i):
                w.feed(ab6, *(batch(ab6) if i == SETTLE + 5 else [rep(ab6)] * 3))
            return each
        return make, each_of

    def test_quick_and_double_taps_and_force_feedback_between(self):
        def runs(d, *parts):
            out = []
            for n, held in parts:
                out += [rep(d, *held)] * n
            return out
        make, each_of = self.taps(lambda d: runs(d, (3, ()), (2, (4,)), (3, ())))
        self.check("a quick tap", make, SETTLE + 10, each_of, [(AB6, 4)])
        make, each_of = self.taps(lambda d: runs(d, (3, ()), (4, (4,)), (3, ()), (4, (4,)), (3, ())))
        self.check("a double tap", make, SETTLE + 10, each_of, [(AB6, 4), (AB6, 4)])
        make, each_of = self.taps(lambda d: [rep(d), rep(d, 24), JUNK, rep(d), JUNK, rep(d, 4), JUNK, rep(d)])
        rec = self.check("force feedback (id 18) between the button reports", make, SETTLE + 10, each_of,
                         [(AB6, 24), (AB6, 4)])
        self.assertEqual(rec.btn(), [("AB6", 24, 1), ("AB6", 24, 0), ("AB6", 4, 1), ("AB6", 4, 0)])
        make, each_of = self.taps(lambda d: [JUNK, rep(d, 4, 9), JUNK, JUNK, rep(d, 9), JUNK] * 3)
        self.check("force feedback, taps of 4 with 9 held", make, SETTLE + 10, each_of, [(AB6, 4)] * 3)
        make, each_of = self.taps(lambda d: runs(d, (6, ()), (5, (4,)), (39, ())), ring=True)
        self.check("a tap in what a full queue dropped", make, SETTLE + 10, each_of, [])

    def test_the_ab6_s_run_starting_inside_a_byte(self):
        """Buttons 1 and 128 (the run's two ends), 4 and 24 (watched) by their own numbers, the bits
        beside the run no button, force feedback between; take() the same both ways."""
        def each_of(w, ab6):
            def each(i):
                if i == SETTLE + 5:
                    w.feed(ab6, rep(ab6), rep(ab6, 1), JUNK, rep(ab6, 1, 24), rep(ab6, 24, 128), JUNK,
                           beside_the_run(rep(ab6, 128)), rep(ab6, 4), beside_the_run(rep(ab6, 4)), rep(ab6))
                else:
                    w.feed(ab6, *[rep(ab6)] * 3)
            return each
        rec = self.check("the AB6's run", lambda: [ab6_as_read()], SETTLE + 10, each_of, [(AB6, 24), (AB6, 4)])
        self.assertEqual(rec.btn(), [("AB6", 1, 1), ("AB6", 24, 1), ("AB6", 1, 0), ("AB6", 128, 1), ("AB6", 24, 0),
                                     ("AB6", 4, 1), ("AB6", 128, 0), ("AB6", 4, 0)])

    def lost(self, back):
        def each_of(w, mtq):
            drop = SETTLE + 3

            def each(i):
                if i < drop:
                    w.feed(mtq, rep(mtq, 17, 22))
                elif i == drop:
                    w.feed(mtq, rep(mtq, 17, 22))
                    mtq.mode = "fail"
                elif back and i >= tr.polls(10) + SETTLE + 5:
                    w.feed(mtq, rep(mtq, 21, 22))
                elif back:
                    mtq.mode = "now"
                    w.feed(mtq, rep(mtq, 20, 22))
            return each
        return each_of

    def test_a_reacquire_and_a_lost_device(self):
        rec = self.check("a reacquire", lambda: [tr.mtq_dev()], tr.polls(10) + SETTLE + 10, self.lost(True),
                         [(MTQ, 21)])
        self.assertEqual([k for k, _, _ in rec.lines if k in ("found", "lost", "held")],
                         ["found", "held", "lost", "found", "held"])
        rec = self.check("a lost device", lambda: [tr.mtq_dev()], SETTLE + 20, self.lost(False), [])
        self.assertEqual([k for k, _, _ in rec.lines if k in ("found", "lost", "held")], ["found", "held", "lost"])

    def test_both_devices_one_poll(self):
        def make():
            return [tr.mtq_dev(), tr.ab6_dev()]

        def each_of(w, mtq, ab6):
            def each(i):
                if i == SETTLE + 4:
                    w.feed(mtq, *[rep(mtq, 19, 22)] * 2 + [rep(mtq, 18, 22)] * 2 + [rep(mtq, 17, 22)] * 2)
                    w.feed(ab6, rep(ab6), rep(ab6, 4), JUNK, rep(ab6))
                else:
                    w.feed(mtq, *[rep(mtq, 19 if i < SETTLE + 4 else 17, 22)] * 2)
                    w.feed(ab6, rep(ab6), JUNK)
            return each
        self.check("knob and toggle in one poll", make, SETTLE + 8, each_of, [(MTQ, 18), (MTQ, 17), (AB6, 4)])


class Held(RecCase):
    """Done-when 4: at the first state, the MTQ holding 17, 22, 26, 28, 30, 43, 49: no edge, one held
    line with those seven after SETTLE_SECONDS; again after a reacquire. No edge of any button in the
    settle window, watched or not."""

    HELD = (17, 22, 26, 28, 30, 43, 49)

    def test_the_held_line_and_the_window_for_every_button(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        drop, back = SETTLE + 6, tr.polls(10)

        def each(i):
            if 2 <= i <= 4:
                w.feed(mtq, rep(mtq, 5, *self.HELD), rep(mtq, *self.HELD))   # 5 tapped in the window: no edge
            elif i < drop:
                w.feed(mtq, rep(mtq, *self.HELD))
            elif i == drop:
                w.feed(mtq, rep(mtq, *self.HELD))
                mtq.mode = "fail"
            else:
                mtq.mode = "now"
                w.feed(mtq, rep(mtq, *self.HELD))

        r, rec, _ = self.drive(w, back + SETTLE + 6, each)
        self.assertEqual([k for k, _, _ in rec.lines if k != "rigstat"], ["found", "held", "lost", "found", "held"])
        self.assertEqual([f["b"] for f in rec.of("held")], [list(self.HELD)] * 2)
        self.assertEqual(rec.of("btn"), [], "no edge for a button held, none in the window")
        self.assertEqual(r.take(), [])
        held_at = [t for k, t, _ in rec.lines if k == "held"]
        window = tr.polls(ri.SETTLE_SECONDS)                       # from the first state, at poll 1
        self.assertIn(held_at[0], (poll_ns(1 + window), poll_ns(2 + window)), "at the first poll past the window")

    def test_a_press_just_after_the_window_is_an_edge(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)

        def each(i):
            w.feed(mtq, rep(mtq, *self.HELD, *((5,) if i >= SETTLE + 1 else ())))

        _r, rec, _ = self.drive(w, SETTLE + 4, each)
        self.assertEqual(rec.btn(), [("MTQ", 5, 1)])
        self.assertLess([k for k, _, _ in rec.lines].index("held"), [k for k, _, _ in rec.lines].index("btn"))

    def test_the_ab6_held_and_a_press_after_the_window_from_its_run_inside_a_byte(self):
        """T232 item 2 over the AB6 as it reads (`ab6_as_read`): its levers and buttons held at the first
        state make one held line and no edge; a press of 5 and of 128 after the window are edges by
        number, and 4 and 24 released are too."""
        ab6 = ab6_as_read()
        w = self.world(ab6)
        held = (1, 4, 24, 58, 61)

        def each(i):
            now = held if i < SETTLE + 2 else (1, 5, 58, 61, 128)
            w.feed(ab6, rep(ab6, *now))

        _r, rec, _ = self.drive(w, SETTLE + 5, each)
        self.assertEqual([f["b"] for f in rec.of("held")], [list(held)])
        self.assertEqual(sorted(rec.btn()), [("AB6", 4, 0), ("AB6", 5, 1), ("AB6", 24, 0), ("AB6", 128, 1)])


class TheAB6sRun(RecCase):
    """A run of 128 bits that starts inside a byte, as the AB6's does (`ab6_as_read`): learned as 17
    bytes and a shift of 4, so the AB6 records all its buttons (DESIGN §4.4 point 1 asked for 16 bytes on
    a byte, under which it would record none); an axis in the run's seventeenth byte is left out."""

    def test_the_run_is_learned_with_its_shift(self):
        ab6 = ab6_as_read()
        ab6.axes = DEFAULT_AXES[:7] + ((0x37, 0, 15, 1, 0, 255, {"at": 33}),)   # SL1 written in byte 33
        w = self.world(ab6)
        b = w.backend()
        b.record_all()
        b.find([AB6])
        self.assertEqual(b.errors, 0, "nothing in the learning raised (a raise there is swallowed and counted)")
        self.assertEqual(b._held[AB6].span, (17, 34, 4))
        self.assertEqual(b.recorded(tr.AB6_PATH), ("all buttons", 7, None))
        self.assertEqual([a[0] for a in b._held[AB6].axes], ["X", "Y", "Z", "RX", "RY", "RZ", "SL0"])
        b.close()
        self.assertBalanced(w)


class TheOrder(RecCase):
    """T232 item 5: a poll's lines go to the sink before `take()` gets its edges, so the `btn` line is
    in the recorder's queue before the service takes the edge (and writes its `rule` line). The cost:
    the sink and `classify` delay the edge by their own time, so R3's must stay cheap (DOCS.md)."""

    def test_a_btn_line_is_out_before_its_take_edge(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        order = []

        class Sink(Rec):
            def __call__(self, kind, mono_ns, fields):
                if kind == "btn":
                    order.append(("btn", fields["b"]))
                Rec.__call__(self, kind, mono_ns, fields)

        def each(i):
            w.feed(mtq, rep(mtq, 22, *((18,) if i >= SETTLE + 2 else ())))

        r, rec, _ = self.drive(w, SETTLE + 4, each, sink=Sink(), on_press=lambda: order.append(("take",)))
        self.assertEqual(order, [("btn", 18), ("take",)])
        self.assertEqual(tr.pairs(r.take()), [(MTQ, 18)])


class NoSpan(RecCase):
    """Done-when 5: a button field that is not one run of 128 bits in report id 1 records no buttons
    (said in status) and take() is unchanged; an axis with no single place is left out."""

    def scenarios(self):
        def split():                                         # usages 65 to 128 in another order
            d = tr.mtq_dev()
            for b in range(65, 129):
                d.places[b] = (25 + (128 - b) // 8, d.places[b][1])
            return d

        def short():
            return tr.mtq_dev(bcaps=((9, 1, 1, 64),))       # only 64 buttons in the caps

        def other_id():
            return tr.mtq_dev(bcaps=((9, 2, 1, 128),))      # every button in report id 2
        return (("not one span", split, 1, 8), ("not 1 to 128", short, 1, 8), ("report id 2", other_id, 2, 0))

    def test_no_buttons_and_take_unchanged(self):
        for name, make, rid, _axes in self.scenarios():
            def each_of(w, mtq, rid=rid):
                def each(i):
                    d = 19 if i < SETTLE + 4 else (20 if i < SETTLE + 8 else 21)
                    w.feed(mtq, *[rep(mtq, d, 22, 60 if i % 2 else 61, rid=rid)] * 3)
                return each
            plain, seqd, rec = self.both(lambda make=make: [make()], SETTLE + 12, each_of)
            self.assertEqual([e[:3] for e in plain], [e[:3] for e in seqd], name)
            self.assertEqual(tr.pairs([e[:3] for e in seqd]), [(MTQ, 20), (MTQ, 21)], name)
            self.assertEqual(rec.of("btn"), [], name + ": no buttons recorded")
            self.assertEqual(rec.of("held"), [], name)
            self.assertEqual([e[3] for e in seqd], [1, 2], name + ": still numbered")

    WHY = {"not one span": "the buttons are not one run of 128 bits in report id 1",
           "not 1 to 128": "the buttons 1 to 128 are not all in report id 1",
           "report id 2": "the buttons are not in report id 1"}

    def test_status_says_no_buttons_and_why(self):
        for name, make, rid, axes in self.scenarios():
            w = self.world(make())
            said = []
            r, _rec, _b = self.drive(w, 3, lambda i: None, say=lambda *a: said.append(a))
            self.assertEqual(r.status()["record"], {MTQ: {"buttons": "no buttons", "axes": axes, "why": self.WHY[name]},
                                                    AB6: None, "errors": 0}, name)
            self.assertEqual(said, [], name + ": a layout is not a fault")
        w = self.world(tr.mtq_dev())
        r, rec, _ = self.drive(w, 3, lambda i: None)
        self.assertEqual(r.status()["record"], {MTQ: {"buttons": "all buttons", "axes": 8, "why": None}, AB6: None,
                                                "errors": 0})
        self.assertNotIn("record", ri.RigReader().status(), "no sink: status as before")

    def test_a_fault_while_learning_is_counted_named_and_said_once(self):
        """T232 item 3: a raise in the learning (as the span's old two-name unpack did) reads "no
        buttons" like a layout, so status names it, counts it, and the log gets it once."""
        def broken(self, api, dev):
            raise ValueError("too many values to unpack")

        for patch in (mock.patch.object(ri.HidBackend, "_learn_span", broken),
                      mock.patch.object(ri.HidBackend, "_learn_axes", broken)):
            with patch:
                mtq = tr.mtq_dev()
                w = self.world(mtq)
                drop, back = SETTLE + 2, tr.polls(10)
                said = []

                def each(i):
                    mtq.mode = "fail" if i == drop else "now"
                    w.feed(mtq, rep(mtq, 22))

                r, rec, b = self.drive(w, back + 4, each, say=lambda *a: said.append(a))
                why = ri.LEARN_FAULT + " (ValueError)"
                self.assertEqual(r.status()["record"][MTQ], {"buttons": "no buttons", "axes": 0, "why": why})
                self.assertEqual(r.status()["record"]["errors"], 2, "counted at each acquire")
                self.assertEqual([k for k, _, _ in rec.lines if k in ("found", "lost")], ["found", "lost", "found"])
                self.assertEqual(said, [("rig reader: %s records no buttons: %s", "MTQ", why)], "said once")
                self.assertEqual(rec.of("btn"), [])

    def test_an_axis_with_no_single_place_is_left_out(self):
        mtq = tr.mtq_dev()
        mtq.axes = ((0x30, 0, 1, 2, 0, 65535), (0x30, 0, 3, 2, 0, 65535),          # X twice
                    (0x32, 0, 5, 2, 0, 65535, {"set": "none"}),                   # sets nothing
                    (0x33, 0, 7, 2, 0, 65535, {"set": "error"}),
                    (0x34, 0, 9, 2, 0, 65535, {"at": 20}),                        # lands in the buttons
                    (0x35, 0, 11, 2, 0, 65535),                                   # the one good one
                    (0x36, 0, 13, 2, 7, 7))                                       # no range
        w = self.world(mtq)
        b = w.backend()
        b.record_all()
        b.find([MTQ])
        self.assertEqual(b.recorded(tr.MTQ_PATH), ("all buttons", 1, None))
        self.assertEqual([a[0] for a in b._held[MTQ].axes], ["RZ"])
        b.close()
        self.assertBalanced(w)


class TheRecordedWords(RecCase):
    """T254 finding 3: what status() says for a backend whose recorded() is of the older form (two
    names, no why), says nothing, or raises."""

    def status_with(self, recorded):
        with mock.patch.object(ri.HidBackend, "recorded", recorded):
            w = self.world(tr.mtq_dev())
            r, _rec, _b = self.drive(w, 3, lambda i: None)
        return r.status()["record"]

    def test_a_backend_of_the_older_form_has_no_why(self):
        self.assertEqual(self.status_with(lambda self, key: ("all buttons", 8)),
                         {MTQ: {"buttons": "all buttons", "axes": 8, "why": None}, AB6: None, "errors": 0})

    def test_a_backend_that_tells_nothing_records_no_buttons_and_says_not_told(self):
        not_told = {"buttons": "no buttons", "axes": 0, "why": "not told"}
        for name, told in (("nothing", lambda self, key: None), ("four names", lambda self, key: ("a", 1, None, 2)),
                           ("a list", lambda self, key: ["all buttons", 8, None])):
            self.assertEqual(self.status_with(told), {MTQ: not_told, AB6: None, "errors": 0}, name)

        def raises(self, key):
            raise ValueError("recorded() failed")
        self.assertEqual(self.status_with(raises), {MTQ: not_told, AB6: None, "errors": 1}, "a raise is counted")


class TheSayOnce(RecCase):
    """T254 finding 3: RigReader.say_once says each kind once, at most 50 kinds, and a `say` that
    raises changes nothing: the reader's thread goes on (its loop has no except of its own)."""

    def test_each_kind_once_and_at_most_fifty(self):
        said = []
        r = ri.RigReader(sink=lambda *a: None, say=lambda *a: said.append(a))
        for i in range(60):
            r.say_once(("k", i), "fault %s", i)
            r.say_once(("k", i), "fault %s again", i)
        self.assertEqual(said, [("fault %s", i) for i in range(50)])
        ri.RigReader(sink=lambda *a: None).say_once("k", "no say: nothing")      # no say given: no raise

    def test_a_say_that_raises_is_swallowed(self):
        calls = []

        def say(fmt, *args):
            calls.append(fmt)
            raise OSError("the log is gone")
        r = ri.RigReader(sink=lambda *a: None, say=say)
        self.assertIsNone(r.say_once("k", "x"))
        self.assertIsNone(r.say_once("k", "x"))
        self.assertEqual(calls, ["x"], "tried once, never again")

    def test_a_learning_fault_with_a_say_that_raises_leaves_the_reader_running(self):
        def broken(self, api, dev):
            raise ValueError("too many values to unpack")

        def say(fmt, *args):
            raise OSError("the log is gone")

        def make():
            return [tr.mtq_dev()]

        def each_of(w, mtq):
            def each(i):
                d = 19 if i < SETTLE + 3 else 20
                w.feed(mtq, *[rep(mtq, d, 22)] * 3)
            return each
        outs = []
        for sink in (None, True):
            with mock.patch.object(ri.HidBackend, "_learn_span", broken):
                devs = make()
                w = self.world(*devs)
                r, rec, _ = self.drive(w, SETTLE + 10, each_of(w, *devs), sink=sink, say=say)
            outs.append((r.take(), r.polls))
            self.assertBalanced(w)
        self.assertEqual(outs[0], outs[1], "the same edges and polls with a raising say")
        self.assertEqual(tr.pairs(outs[1][0]), [(MTQ, 20)])
        self.assertEqual(r.status()["record"][MTQ]["why"], ri.LEARN_FAULT + " (ValueError)")
        self.assertEqual(r.status()["record"]["errors"], 1)


class AxisSpans(RecCase):
    """Done-when 6: a span starts at the first change, ends after AXIS_QUIET_SECONDS of none, `pos`
    read once at its end; no value while it moves."""

    def test_a_span_and_its_end(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        start, moving = SETTLE + 4, 30                     # 30 polls (1.5 s) of throttle movement
        reads = []

        def each(i):                                       # fed in each(i), read at poll i
            v = 1000 + 300 * min(moving, i - start + 1) if i >= start else 1000
            if i == start + moving + 5:
                reads.append(w.value_reads)
            w.feed(mtq, *[rep(mtq, 22, RY=v)] * 3)

        _r, rec, _ = self.drive(w, start + moving + 40, each)
        spans = [(f["a"], f["s"], t) for k, t, f in rec.lines if k == "axis"]
        self.assertEqual([(a, s) for a, s, _ in spans], [("RY", 1), ("RY", 0)])
        self.assertEqual(spans[0][2], poll_ns(start), "at the first change")
        quiet = start + moving - 1 + tr.polls(ri.AXIS_QUIET_SECONDS)      # the last change read at start + moving - 1
        self.assertIn(spans[1][2], (poll_ns(quiet), poll_ns(quiet + 1)), "1.0 s after the last change")
        end = rec.of("axis", s=0)[0]
        self.assertEqual(end["pos"], round((1000 + 300 * moving) / 65535, 3))
        self.assertEqual(rec.of("axis", s=1)[0]["fg"], "game")
        self.assertEqual(reads, [0], "no value read while it moved")
        self.assertEqual(w.value_reads, 1, "one read, at the end")

    def test_a_value_that_cannot_be_read_ends_its_span_with_null(self):
        """T232 item 4: one form for a failed read on both sides: `pos` null (the writer keeps it as
        null and counts no fault: test_recorder.TheLines.test_an_axis_end_with_no_value_is_null)."""
        mtq = tr.mtq_dev()
        mtq.value_fails = True
        w = self.world(mtq)
        start = SETTLE + 4
        _r, rec, b = self.drive(w, start + 40, lambda i: w.feed(mtq, rep(mtq, 22, RY=1000 + 300 * (i >= start))))
        end = rec.of("axis", s=0)
        self.assertEqual(len(end), 1)
        self.assertIn("pos", end[0])
        self.assertIsNone(end[0]["pos"])
        self.assertEqual(b.errors, 1, "the failed read counted by the backend")

    def test_axes_inside_the_settle_window_start_nothing(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        _r, rec, _ = self.drive(w, SETTLE + 30, lambda i: w.feed(mtq, rep(mtq, X=100 * min(i, 5))))
        self.assertEqual(rec.of("axis"), [])

    def test_a_signed_axis_and_one_written_short(self):
        mtq = tr.mtq_dev()
        mtq.axes = ((0x30, 0, 1, 2, -32768, 32767), (0x37, 0, 3, 2, 0, -1))
        w = self.world(mtq)
        b = w.backend()
        b.record_all()
        b.find([MTQ])
        w.feed(mtq, rep(mtq, X=0xFFFF, SL1=0x8000))           # X -1 of -32768..32767; SL1 32768 of 0..65535
        b.buttons(tr.MTQ_PATH)
        self.assertEqual(b.axis_value(tr.MTQ_PATH, "X"), round(32767 / 65535, 3))
        self.assertEqual(b.axis_value(tr.MTQ_PATH, "SL1"), round(32768 / 65535, 3))
        self.assertIsNone(b.axis_value(tr.MTQ_PATH, "Y"))
        b.close()


class Bounds(RecCase):
    """Done-when 7: a chattering button muted and unmuted, the others recorded, take() whole; an
    encoder spun at 20 clicks a second never muted; over 100 a second on a device, a drop line."""

    def test_a_chattering_button_is_muted_then_unmuted(self):
        """4 (watched) and 58 toggled at every report for 2 s, 640 edges a second each: both muted, 5
        recorded meanwhile, every rising edge of 4 still in take(); 5 s after their last edge both
        unmuted with the count not written, and 58 recorded again. Every numbered edge is written,
        muted or dropped."""
        ab6 = tr.ab6_dev()
        w = self.world(ab6)
        chat0, chat1 = SETTLE + 2, SETTLE + 2 + 40
        other, again = chat1 + 30, chat1 + tr.polls(ri.MUTE_QUIET) + 5
        fed = {"rises": 0}
        taken = []
        held = {}

        def each(i):
            if chat0 <= i < chat1:
                batch = [rep(ab6, 4, 58) if j % 2 else rep(ab6) for j in range(32)]
                fed["rises"] += 16
            else:
                batch = [rep(ab6, *((5,) if i >= other else ()), *((58,) if i >= again else ()))] * 3
            w.feed(ab6, *batch)

        steps = tr.Steps(again + 10, each)
        r = ri.RigReader(backend_factory=w.backend, clock=steps.clock, sleep=steps.sleep, sink=Rec(),
                         classify=classify, on_press=lambda: taken.extend(held["r"].take(with_seq=True)))
        held["r"] = r
        r._run(r._gen, steps.stop)
        rec = r._sink
        self.assertEqual(rec.bad, [])
        self.assertEqual(len([e for e in taken if e[1] == 4]), fed["rises"], "every watched rising edge to take()")
        self.assertEqual([(f["b"], f["s"]) for f in rec.of("mute")], [(4, 1), (58, 1), (4, 0), (58, 0)])
        self.assertLessEqual(len(rec.of("btn", b=58)), ri.MUTE_EDGES + 1, "at most 120 of 58's edges, then its last")
        self.assertIn(("AB6", 5, 1), rec.btn(), "another button recorded while 58 is muted")
        order = [(k, f.get("b"), f.get("s", f.get("v"))) for k, _, f in rec.lines if k in ("mute", "btn")]
        self.assertGreater(order.index(("btn", 58, 1), order.index(("mute", 58, 0))), order.index(("mute", 58, 0)),
                           "58 recorded again after its unmute")
        last = chat1                                          # the chatter's last edge, read at this poll
        unmute = [t for k, t, f in rec.lines if k == "mute" and f["b"] == 58 and f["s"] == 0][0]
        self.assertIn(unmute, (poll_ns(last + tr.polls(ri.MUTE_QUIET)), poll_ns(last + tr.polls(ri.MUTE_QUIET) + 1)))
        not_written = sum(f["n"] for f in rec.of("mute", s=0)) + sum(f["n"] for f in rec.of("drop"))
        self.assertEqual(len(rec.of("btn")) + not_written, r._seq, "every numbered edge written, muted or dropped")
        self.assertTrue(rec.of("drop", why="rate"), "the device's bound too, in the chatter's first second")

    def test_an_encoder_spun_at_20_clicks_a_second_is_never_muted(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        spin0, spin1 = SETTLE + 2, SETTLE + 2 + tr.polls(10)

        def each(i):
            if spin0 <= i < spin1:                          # one click a poll: 12 down for 5 of the reports
                w.feed(mtq, *[rep(mtq, 22)] * 10 + [rep(mtq, 12, 22)] * 5 + [rep(mtq, 22)] * 17)
            else:
                w.feed(mtq, *[rep(mtq, 22)] * 3)

        _r, rec, _ = self.drive(w, spin1 + 5, each)
        self.assertEqual(rec.of("mute"), [])
        self.assertEqual(rec.of("drop"), [])
        self.assertEqual(len(rec.of("btn", b=12)), 2 * tr.polls(10), "every edge of 200 clicks written")

    def test_over_100_a_second_on_a_device_is_a_drop_line(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        on0, on1 = SETTLE + 2, SETTLE + 2 + tr.polls(3)
        bs = (1, 2, 3, 5, 6, 7, 8, 9)                        # 8 buttons, each toggled every poll: 160 a second

        def each(i):
            held = bs if (on0 <= i < on1 and i % 2) else ()
            w.feed(mtq, *[rep(mtq, 22, *held)] * 3)

        r, rec, _ = self.drive(w, on1 + 25, each)
        self.assertEqual(rec.of("mute"), [], "no button over its own bound")
        drops = rec.of("drop", d="MTQ")
        self.assertTrue(drops and all(f["why"] == "rate" for f in drops))
        self.assertGreaterEqual(r._seq, 8 * (on1 - on0 - 1))
        self.assertEqual(len(rec.of("btn")) + sum(f["n"] for f in drops), r._seq, "each edge written or counted")
        self.assertLessEqual(len(rec.of("btn")), ri.RECORD_BTN_RATE * 4, "100 a second at most, over 3 s")
        self.assertGreaterEqual(sum(f["n"] for f in drops), r._seq - ri.RECORD_BTN_RATE * 4)


class TheContract(RecCase):
    """Done-when 8: the sink called with exactly the kinds and fields of DESIGN §4.4's table; every
    kind of the table comes up in one run, every line checked key by key."""

    def test_every_kind_every_key(self):
        mtq, ab6 = tr.mtq_dev(), tr.ab6_dev()
        w = self.world(mtq, ab6)
        n = tr.polls(25)

        def each(i):         # 5 down from SETTLE + 3, RY moved at SETTLE + 20, 58 chattering, the AB6 lost at 20 s
            w.feed(mtq, *[rep(mtq, 22, *((5,) if i >= SETTLE + 3 else ()), RY=40000 if i >= SETTLE + 20 else 0)] * 3)
            if SETTLE + 5 <= i < SETTLE + 15:
                w.feed(ab6, *[rep(ab6, 58) if j % 2 else rep(ab6) for j in range(32)])
            else:
                w.feed(ab6, rep(ab6))
            if i == tr.polls(20):
                ab6.mode = "fail"

        _r, rec, _ = self.drive(w, n, each)
        kinds = {k for k, _, _ in rec.lines}
        self.assertEqual(kinds, {"found", "lost", "held", "btn", "axis", "rigstat", "mute", "drop"})
        for k, ns, f in rec.lines:
            self.assertEqual(line_problems(k, ns, f), [], (k, f))
            self.assertTrue(isinstance(f, dict) and all(isinstance(v, (int, float, str, list)) for v in f.values()))

    def test_the_checker_refuses_what_the_table_does_not_allow(self):
        good = ("btn", 5, {"d": "MTQ", "b": 4, "v": 1, "seq": 9, "fg": "game", "est": 1, "gap": 0})
        self.assertEqual(line_problems(*good), [])
        for kind, ns, f in (("btn", 5, dict(good[2], fg=4242)), ("btn", 5, dict(good[2], pid=4242)),
                            ("btn", 5.0, good[2]), ("btn", 5, dict(good[2], v=True)), ("held", 5, {"d": "MTQ", "b": [5, 2]}),
                            ("axis", 5, {"d": "MTQ", "a": "RY", "s": 0, "pos": 1}), ("drop", 5, {"d": "AB6", "n": 3}),
                            ("rule", 5, {"d": "MTQ"}), ("found", 5, {"d": "mtq"})):
            self.assertNotEqual(line_problems(kind, ns, f), [], (kind, f))

    def test_the_structure_and_the_signatures(self):
        self.assertEqual(ctypes.sizeof(ri._HIDP_VALUE_CAPS), 72)
        self.assertEqual(ri._HIDP_VALUE_CAPS.LogicalMin.offset, 40)
        self.assertEqual(ri._HIDP_VALUE_CAPS.UsageMin.offset, 56)
        self.assertEqual(ri._RECORD_SIGNATURES["hid"], REC_SIGNATURES)
        for table in ri._SIGNATURES.values():
            self.assertFalse(set(table) & set(REC_SIGNATURES), "the recording's functions kept apart")
        never = ("WriteFile", "HidD_GetInputReport", "HidD_SetOutputReport", "HidD_SetFeature", "HidD_GetFeature",
                 "HidD_SetNumInputBuffers", "HidD_FlushQueue", "DeviceIoControl")
        names = {n for t in ri._SIGNATURES.values() for n in t} | set(ri._RECORD_SIGNATURES["hid"])
        self.assertFalse(names & set(never))


class OneFinder(RecCase):
    """With a sink take()'s watched edges come from the finder that makes the btn lines."""

    class Disagree:
        """buttons() says the knob rests on 19 throughout; changes() says 18 was pressed at one poll."""
        fenced = False

        def __init__(self, at):
            self.at, self.i = at, 0

        def find(self, names):
            return {n: (1 if n == MTQ else None) for n in names}

        def buttons(self, key):
            self.i += 1
            return m(19)

        def changes(self, key):
            return ([(18, 1, 0, 0)] if self.i == self.at else []), (), 3, 0

        def release(self, key):
            pass

        def close(self):
            pass

    def test_take_follows_the_sinks_finder(self):
        be = self.Disagree(SETTLE + 4)
        steps = tr.Steps(SETTLE + 8)
        r = steps.run(lambda: be, sink=Rec(), classify=classify)
        seqd = r.take(with_seq=True)
        self.assertEqual([e[:2] for e in seqd], [(MTQ, 18)])
        self.assertEqual(r._sink.of("btn")[0]["seq"], seqd[0][3])

    def test_the_backend_s_watched_steps_come_from_the_span(self):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        b = w.backend()
        b.record_all()
        b.find([MTQ])
        dev = b._held[MTQ]
        self.assertIsNotNone(dev.span)
        dev.tables = {off: [0] * 256 for off in dev.tables}          # the tables, if used, would see nothing
        b.buttons(tr.MTQ_PATH)
        w.feed(mtq, rep(mtq, 19, 22))
        self.assertEqual(b.buttons(tr.MTQ_PATH), m(19, 22))
        w.feed(mtq, rep(mtq, 19, 22), rep(mtq, 18, 22), rep(mtq, 18, 22), rep(mtq, 17, 22))
        self.assertEqual(b.buttons(tr.MTQ_PATH), (m(18, 22), m(17, 22)))
        self.assertEqual(b.changes(tr.MTQ_PATH)[0], [(18, 1, -2, 0), (19, 0, -2, 0), (17, 1, -4, 0), (18, 0, -4, 0)])
        self.assertEqual(b.span_batches, b.batches)
        b.close()


class TheNoSinkPath(RecCase):
    """No sink: no span finder, no axis work, no recording functions, no extra look; the edges
    numbered, the watched rising ones only."""

    def test_nothing_of_the_recording_runs(self):
        mtq, ab6 = tr.mtq_dev(), tr.ab6_dev()
        w = self.world(mtq, ab6)

        def each(i):
            w.feed(mtq, *[rep(mtq, 19 if i < SETTLE + 6 else 20, 22, *((5,) if i % 3 else ()), X=50 * i)] * 3)
            w.feed(ab6, rep(ab6, *((58,) if i % 2 else ())), JUNK)

        r, rec, b = self.drive(w, SETTLE + 12, each, sink=None)
        self.assertIsNone(rec)
        self.assertEqual(r.take(with_seq=True), [(MTQ, 20, GAME, 1)])
        self.assertEqual((b.span_batches, b._record, b._rec_signed), (0, False, False))
        self.assertFalse(set(w.calls) & set(REC_SIGNATURES), "not even looked up")
        self.assertEqual(w.calls.count("HidP_SetUsages"), 2 * (5 + 2), "the watched places, twice a device")
        self.assertEqual(w.calls.count("GetForegroundWindow"), 1, "a look at the watched edge's poll only")
        self.assertEqual(r.record_errors, 0)
        self.assertNotIn("record", r.status())

    def test_the_numbers_go_on_across_starts(self):
        scs = [tr.Script(tr.frames((SETTLE, {MTQ: tr.REST}), (3, {MTQ: m(18)}), (3, {MTQ: m(19)}))),
               tr.Script(tr.frames((SETTLE, {MTQ: tr.REST}), (3, {MTQ: m(20)})))]
        r = ri.RigReader(backend_factory=lambda: scs[0], clock=lambda: scs[0].clock(), sleep=lambda d: scs[0].sleep(d))
        r._run(r._gen, scs[0].stop)
        self.assertEqual(r.take(with_seq=True), [(MTQ, 18, None, 1), (MTQ, 19, None, 2)])
        scs.pop(0)
        r._run(r._gen, scs[0].stop)
        self.assertEqual(r.take(with_seq=True), [(MTQ, 20, None, 3)], "one reader's numbers never start again")


class TheForegroundWord(RecCase):
    """fg is a word from classify, never a process id; classify raising or giving anything else is
    "unknown", counted; with no classify, "unknown"."""

    def run_with(self, cls, fg=GAME):
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        w.fg_pid = fg

        def each(i):
            w.feed(mtq, *[rep(mtq, 22, *((7,) if i >= SETTLE + 2 else ()), RY=10 * i if i > SETTLE + 3 else 0)] * 3)

        return self.drive(w, SETTLE + 6, each, classify=cls)

    def test_the_words(self):
        for cls, fg, want, errors in ((classify, GAME, "game", 0), (classify, OTHER, "other", 0),
                                      (None, GAME, "unknown", 0), (lambda pid: pid, GAME, "unknown", 0),
                                      (lambda pid: 1 / 0, GAME, "unknown", 2), (lambda pid: "GAME", GAME, "unknown", 0),
                                      (lambda pid: ["game"], GAME, "unknown", 0)):
            r, rec, _ = self.run_with(cls, fg)
            fgs = {f["fg"] for f in rec.of("btn")} | {f["fg"] for f in rec.of("axis", s=1)}
            self.assertEqual(fgs, {want}, (want, fg))
            self.assertEqual(r.record_errors, errors, want)
            text = json.dumps([f for _, _, f in rec.lines])
            self.assertNotIn(str(fg), text, "no process id in any field")
            self.assertEqual([e[2] for e in r.take()], [], "7 is not watched")

    def test_classify_gets_the_look_and_none_without_a_window(self):
        seen = []
        mtq = tr.mtq_dev()
        w = self.world(mtq)
        w.fg_hwnd = 0

        def each(i):
            w.feed(mtq, rep(mtq, 22, *((7,) if i >= SETTLE + 2 else ())))

        _r, rec, _ = self.drive(w, SETTLE + 4, each, classify=lambda pid: seen.append(pid) or classify(pid))
        self.assertEqual(seen, [None])
        self.assertEqual(rec.of("btn")[0]["fg"], "none")


class ASinkThatRaises(RecCase):
    def test_the_thread_goes_on_and_take_is_whole(self):
        def boom(kind, ns, fields):
            raise OSError("the recorder failed")

        def make():
            return [tr.mtq_dev()]

        def each_of(w, mtq):
            def each(i):
                d = 19 if i < SETTLE + 3 else 20
                w.feed(mtq, *[rep(mtq, d, 22, *((5,) if i % 2 else ()))] * 3)
            return each
        outs = []
        for sink in (None, boom):
            devs = make()
            w = self.world(*devs)
            r, _rec, _ = self.drive(w, SETTLE + 10, each_of(w, *devs), sink=sink)
            outs.append((r.take(), r.polls, r.errors, r.record_errors))
        self.assertEqual(outs[0][:2], outs[1][:2], "the same edges, the same polls")
        self.assertEqual(outs[0][2:], (0, 0))
        self.assertGreater(outs[1][3], 5)
        self.assertEqual(outs[1][2], outs[1][3])


if __name__ == "__main__":
    unittest.main()
