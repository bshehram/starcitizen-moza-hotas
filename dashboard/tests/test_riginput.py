"""Stage M2: the rig's own buttons (`scdash/riginput.py`) and the operator rule
(`scdash/operatormode.py`), alone, without a service (design/modes/MODES.md §2, "The operator rule";
dashboard/CLAUDE.md, "The rig's inputs"). The service's side is tests/test_riginput_service.py.

**No test here reaches the real stick or throttle.** The run sets the tests' fence
(SCDASH_TEST_NO_GAME, tests/scdash_testlib.py), under which `riginput.default_backend()` gives the
fenced backend, which loads no DLL (`TheFence`); every other test hands the reader a stand-in
backend, and the one test of the winmm backend's own logic gives it a stand-in DLL. Where a test
could reach winmm by mistake, `ctypes.WinDLL` is replaced by a recorder that refuses."""
import ctypes
import os
import threading
import time
import unittest
from unittest import mock

import scdash_testlib as lib
from scdash import operatormode as om, riginput as ri, service

MTQ, AB6 = ri.MTQ, ri.AB6


def m(*buttons):
    """A dwButtons mask with these buttons held (bit n-1 is button n)."""
    out = 0
    for b in buttons:
        out |= 1 << (b - 1)
    return out


REST = m(17, 22, 26, 28, 30)                     # the MTQ at rest, as T171's probe read it


class Refuse:
    """Stands for ctypes.WinDLL: records the call and refuses, so nothing real is ever loaded."""

    def __init__(self):
        self.calls = []

    def __call__(self, *a, **kw):
        self.calls.append(a)
        raise OSError("a test may not load winmm")


# ---------------------------------------------------------------------------- the operator rule

STATES = [dict(om.EMPTY)] + [{"operator": o, "laser": None} for o in om.OPERATORS]
KNOB = {17: "GUN", 18: "MSL", 19: "SCN", 20: "MINE", 21: "SALV"}


class TheRule(unittest.TestCase):
    """Every event in every state, the laser left out (LASER_TRACKING False, the shipped value)."""

    def test_the_shipped_flags(self):
        self.assertIs(om.CHECKED, False)
        self.assertIs(om.LASER_TRACKING, False)
        self.assertIsNone(om.LASER_START)
        self.assertEqual(om.KNOB, KNOB)
        self.assertEqual((om.MISSILE_TOGGLE, om.LASER_TOGGLE), (4, 24))
        self.assertEqual((om.MTQ, om.AB6), (ri.MTQ, ri.AB6))

    def test_every_event_in_every_state(self):
        for state in STATES:
            op = state["operator"]
            for b, mode in KNOB.items():
                self.assertEqual(om.step(state, MTQ, b), {"operator": mode, "laser": None}, (state, b))
            want = {"GUN": "MSL", "MSL": "GUN"}.get(op)
            self.assertEqual(om.step(state, AB6, 4), {"operator": want, "laser": None}, state)
            self.assertEqual(om.step(state, AB6, 24), state, "the rocker center with no laser tracking")
            for device, b in ((AB6, 1), (AB6, 17), (MTQ, 4), (MTQ, 24), (MTQ, 22), (MTQ, 16), (MTQ, 26), ("x", 17)):
                self.assertEqual(om.step(state, device, b), state, (state, device, b))

    def test_mining_shows_no_laser_while_tracking_is_off(self):
        st = om.step(om.EMPTY, MTQ, 20)
        self.assertEqual(st, {"operator": "MINE", "laser": None})
        for _ in range(3):
            st = om.step(st, AB6, 24)
            self.assertEqual(st, {"operator": "MINE", "laser": None})
        with mock.patch.object(om, "LASER_START", "FRACTURE"):        # a start state alone switches nothing on
            self.assertEqual(om.step(om.EMPTY, MTQ, 20)["laser"], None)

    def test_step_is_pure(self):
        st = {"operator": "GUN", "laser": None}
        before = dict(st)
        new = om.step(st, AB6, 4)
        self.assertEqual(st, before)
        self.assertIsNot(new, st)

    def test_odd_models_are_read_as_unknown(self):
        for bad in (None, {}, {"operator": "gun"}, {"operator": 5, "laser": "FRACTURE"}, "GUN", []):
            self.assertEqual(om.step(bad, AB6, 4), {"operator": None, "laser": None}, bad)
        self.assertEqual(om.step({"operator": "GUN", "laser": "EXTRACT"}, AB6, 99), {"operator": "GUN", "laser": None},
                         "a laser outside Mining is dropped")


class TheLaserBehindItsFlag(unittest.TestCase):
    """The fracture and extract toggle, built and tested behind LASER_TRACKING (Q7)."""

    def setUp(self):
        p1 = mock.patch.object(om, "LASER_TRACKING", True)
        p2 = mock.patch.object(om, "LASER_START", "FRACTURE")
        p1.start(), p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def test_every_event_with_the_laser(self):
        states = STATES + [{"operator": "MINE", "laser": "FRACTURE"}, {"operator": "MINE", "laser": "EXTRACT"}]
        for state in states:
            op = state["operator"]
            for b, mode in KNOB.items():
                if mode != "MINE":
                    want = {"operator": mode, "laser": None}
                elif op == "MINE":
                    want = {"operator": "MINE", "laser": None}   # a repeat set in Mining: not known
                else:
                    want = {"operator": "MINE", "laser": "FRACTURE"}
                self.assertEqual(om.step(state, MTQ, b), want, (state, b))
            self.assertEqual(om.step(state, AB6, 4)["laser"], None)
            flip = {"FRACTURE": "EXTRACT", "EXTRACT": "FRACTURE"}.get(state["laser"])
            want24 = {"operator": "MINE", "laser": flip} if flip else state
            self.assertEqual(om.step(state, AB6, 24), want24, state)

    def test_a_round_trip(self):
        t = om.Tracker()
        seen = []
        for device, b in ((MTQ, 20), (AB6, 24), (AB6, 24), (AB6, 24), (MTQ, 19), (MTQ, 20)):
            t.press(device, b)
            seen.append(t.model["laser"])
        self.assertEqual(seen, ["FRACTURE", "EXTRACT", "FRACTURE", "EXTRACT", None, "FRACTURE"])

    def test_an_unset_start_keeps_the_laser_unknown(self):
        with mock.patch.object(om, "LASER_START", None):
            st = om.step(om.EMPTY, MTQ, 20)
            self.assertEqual(st, {"operator": "MINE", "laser": None})
            self.assertEqual(om.step(st, AB6, 24), st)


class TheTracker(unittest.TestCase):
    def test_press_and_reset_say_whether_the_model_changed(self):
        t = om.Tracker()
        self.assertEqual(t.model, om.EMPTY)
        self.assertFalse(t.reset())
        first = t.model
        self.assertTrue(t.press(MTQ, 17))
        self.assertEqual(t.model, {"operator": "GUN", "laser": None})
        self.assertEqual(first, om.EMPTY, "the model is replaced, never changed in place")
        self.assertFalse(t.press(MTQ, 17))
        self.assertFalse(t.press(AB6, 24))
        self.assertTrue(t.press(AB6, 4))
        self.assertEqual(t.model["operator"], "MSL")
        self.assertTrue(t.press(AB6, 4))
        self.assertEqual(t.model["operator"], "GUN")
        held = t.model
        self.assertTrue(t.reset())
        self.assertEqual(t.model, om.EMPTY)
        self.assertEqual(held, {"operator": "GUN", "laser": None})
        self.assertFalse(t.press(AB6, 4), "the toggle from unknown stays unknown")
        self.assertTrue(t.press(MTQ, 19))
        self.assertTrue(t.press(AB6, 4))
        self.assertEqual(t.model, om.EMPTY, "the toggle from scan: not known")


# ---------------------------------------------------------------------------- the reader, step by step

class Script:
    """A stand-in backend and clock for `RigReader._run` driven in this thread. `frames` is one dict
    per poll ({device: mask, or None for a failed read}; a device missing from a frame keeps its last
    mask); `present(i)` gives the devices `find()` finds at poll i. The fake `sleep` moves the clock
    and the frame on; after the last frame it sets the stop event. With `glitch`, the first read of a
    device that a `find()` gives and the one before did not is empty, as T171's probe saw winmm's
    first read in a process [seen 2026-12-02]."""

    def __init__(self, frames, present=lambda i: {MTQ: 0, AB6: 3}, hz=60.0, glitch=False):
        self.frames = frames
        self.present = present
        self.i = 0
        self.t = 1000.0
        self.finds = []
        self.reads = []
        self.masks = {MTQ: 0, AB6: 0}
        self.stop = threading.Event()
        self.period = 1.0 / hz
        self.glitch = glitch
        self.found_before = set()
        self.fresh = set()
        self.empty_reads = []

    def clock(self):
        return self.t

    def sleep(self, d):
        self.t += d
        self.i += 1
        if self.i >= len(self.frames):
            self.stop.set()

    def find(self):
        self.finds.append(self.i)
        got = self.present(self.i)
        now = {n for n in (MTQ, AB6) if got.get(n) is not None}
        if self.glitch:
            self.fresh |= now - self.found_before
        self.found_before = now
        return {MTQ: got.get(MTQ), AB6: got.get(AB6)}

    def buttons(self, jid):
        name = MTQ if jid == 0 else AB6
        frame = self.frames[min(self.i, len(self.frames) - 1)]
        if name in frame:
            self.masks[name] = frame[name]
        self.reads.append((self.i, name))
        if name in self.fresh and self.masks[name] is not None:
            self.fresh.discard(name)
            self.empty_reads.append((self.i, name))
            return 0
        return self.masks[name]

    def run(self, reader=None, **kw):
        r = reader or ri.RigReader(backend_factory=lambda: self, clock=self.clock, sleep=self.sleep, **kw)
        r._run(r._gen, self.stop)
        return r


SETTLE = int(ri.SETTLE_SECONDS * 60) + 2            # polls in the settle window, and two more


def frames(*parts):
    """Frames from (count, {device: mask}) parts."""
    out = []
    for n, f in parts:
        out.extend([f] * n)
    return out


class TheEdges(unittest.TestCase):
    def test_rising_edges_of_the_watched_buttons_only(self):
        sc = Script(frames(
            (SETTLE, {MTQ: REST, AB6: 0}),
            (5, {MTQ: m(22, 26, 28, 30)}),                       # the knob between detents: no edge
            (5, {MTQ: m(18, 22, 26, 28, 30)}),                   # detent 2: one edge
            (5, {MTQ: m(18, 23, 25, 27, 29)}),                   # the rocker and the toggles: not watched
            (5, {MTQ: m(19, 23, 25, 27, 29)}),                   # detent 3
            (5, {AB6: m(4)}), (5, {AB6: 0}),                     # the missile toggle, pressed and let go
            (5, {AB6: m(24, 5, 1)}), (5, {AB6: m(5)}),           # the rocker center (5 and 1 not watched)
            (5, {MTQ: m(17, 18, 19, 20, 21)}),                   # every detent at once (the new ones, in order)
            (3, {MTQ: 0, AB6: 0})))                              # everything let go: no edge
        r = sc.run()
        self.assertEqual(r.take(), [(MTQ, 18), (MTQ, 19), (AB6, 4), (AB6, 24), (MTQ, 17), (MTQ, 18), (MTQ, 20),
                                    (MTQ, 21)])
        self.assertEqual(r.take(), [], "taken once")

    def test_a_held_button_is_one_press(self):
        sc = Script(frames((SETTLE, {MTQ: REST}), (60, {MTQ: REST | m(18)}), (3, {MTQ: REST}),
                           (3, {MTQ: REST | m(18)})))
        self.assertEqual(sc.run().take(), [(MTQ, 18), (MTQ, 18)])

    def test_the_watched_lists(self):
        self.assertEqual(ri.WATCHED, {MTQ: (17, 18, 19, 20, 21), AB6: (4, 24)})
        self.assertEqual(dict(ri.DEVICES), {MTQ: (0x346E, 0x1101), AB6: (0x346E, 0x1002)})
        self.assertEqual(ri.POLL_HZ, 60.0)
        self.assertEqual(ri.LOOKUP_SECONDS, 10.0)
        self.assertEqual(ri.SETTLE_SECONDS, 0.5)


class TheBaseline(unittest.TestCase):
    def every_10_s(self, finds, n):
        """Looked up `n` times, about 10 s (600 polls; float steps make it 601 or 602) apart."""
        self.assertEqual(len(finds), n, finds)
        self.assertEqual(finds[0], 0)
        self.assertTrue(all(599 <= b - a <= 603 for a, b in zip(finds, finds[1:])), finds)

    def test_a_knob_resting_on_a_detent_is_never_a_press(self):
        for detent in (17, 18, 19, 20, 21):
            sc = Script(frames((SETTLE + 30, {MTQ: m(detent, 22, 26), AB6: m(4)})))
            self.assertEqual(sc.run().take(), [], detent)

    def test_the_first_read_may_be_empty(self):
        """T171's probe [seen 2026-12-02]: the first joyGetPosEx in a process gave success and no
        button, the held ones about 21 ms later. A baseline of one read made the resting knob a press;
        the settle window does not."""
        sc = Script(frames((1, {MTQ: 0, AB6: 0}), (2, {MTQ: REST}), (SETTLE + 20, {MTQ: REST})))
        r = sc.run()
        self.assertEqual(r.take(), [])

    def test_a_press_after_the_settle_window_counts(self):
        sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(20, 22, 26, 28, 30)})))
        self.assertEqual(sc.run().take(), [(MTQ, 20)])

    def test_a_new_baseline_at_every_reacquire(self):
        """Review T166, finding 4: a device lost and found again gives its held buttons as a new
        baseline, not presses. The AB6's read fails; the lookups 10 s and 20 s after the first find
        it gone, then present again with 4 held (a USB drop and reconnect): no press; then a real one."""
        gone = SETTLE + 10

        def present(i):
            return {MTQ: 0, AB6: None if gone <= i < gone + 700 else 3}

        sc = Script(frames(
            (SETTLE, {MTQ: REST, AB6: 0}),
            (10, {}),
            (1, {AB6: None}),                                      # the read fails: lost
            (1300, {AB6: m(4)}),                                    # found again at the lookup at 20 s, 4 held
            (3, {AB6: 0}), (3, {AB6: m(4)})), present=present)       # then a real press
        r = sc.run()
        self.assertEqual(r.take(), [(AB6, 4)])
        self.every_10_s(sc.finds, 3)
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})

    def test_a_failed_read_of_the_mtq_then_the_knob_moved(self):
        gone = SETTLE + 5

        def present(i):
            return {MTQ: None if gone <= i < gone + 650 else 0, AB6: 3}

        sc = Script(frames((SETTLE, {MTQ: REST}), (5, {}), (1, {MTQ: None}), (1300, {MTQ: m(21, 22, 26, 28, 30)})),
                    present=present)
        r = sc.run()
        self.assertEqual(r.take(), [], "detent 5 found held after the reacquire is a baseline")
        self.every_10_s(sc.finds, 3)
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})

    def test_a_reacquire_whose_first_read_is_empty(self):
        """Review T175 finding 3: the settle window after a reacquire, not only after the first
        acquire. The MTQ is lost, found again with the knob on detent 5, and its first read after the
        reacquire is empty (the probe's glitch): the empty read is not the baseline, so the resting
        knob is no press."""
        gone = SETTLE + 5

        def present(i):
            return {MTQ: None if gone <= i < gone + 650 else 0, AB6: 3}

        sc = Script(frames((SETTLE, {MTQ: REST}), (5, {}), (1, {MTQ: None}), (1300, {MTQ: m(21, 22, 26, 28, 30)})),
                    present=present, glitch=True)
        r = sc.run()
        self.assertEqual(r.take(), [], "detent 5 after an empty first read is still a baseline")
        self.every_10_s(sc.finds, 3)
        self.assertEqual([n for _, n in sc.empty_reads], [MTQ, AB6, MTQ],
                         "an empty first read at the start (both) and after the reacquire (the MTQ)")
        self.assertGreater(sc.empty_reads[-1][0], gone + 650, "the last one after the reacquire")
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: True})

    def test_lookups_while_one_is_missing_and_none_when_both_are_found(self):
        sc = Script(frames((3000, {MTQ: REST})), present=lambda i: {MTQ: 0})          # 50 s, no AB6
        sc.run()
        self.assertEqual(len(sc.finds), 5, sc.finds)                                    # at 0, 10, 20, 30, 40 s
        sc = Script(frames((3000, {MTQ: REST})))
        sc.run()
        self.assertEqual(sc.finds, [0], "both found: never looked up again")

    def test_a_device_is_found_by_its_ids_whatever_its_place(self):
        sc = Script(frames((SETTLE, {MTQ: REST}), (3, {MTQ: m(19)})), present=lambda i: {MTQ: 0, AB6: None})
        r = sc.run()
        self.assertEqual(r.take(), [(MTQ, 19)])
        self.assertEqual(r.status()["found"], {MTQ: True, AB6: False})


# ---------------------------------------------------------------------------- the winmm backend's own logic

class FakeWinmm:
    """A stand-in for winmm.dll: joystick ids with (wMid, wPid, name) and a buttons mask each."""

    def __init__(self, devices, num=16):
        self.devices = devices
        self.num = num
        self.calls = []

    def joyGetNumDevs(self):
        self.calls.append(("num",))
        return self.num

    def joyGetDevCapsW(self, jid, ref, size):
        self.calls.append(("caps", jid))
        d = self.devices.get(jid)
        if d is None:
            return 165
        caps = ref._obj
        caps.wMid, caps.wPid, caps.szPname = d[0], d[1], d[2]
        return 0

    def joyGetPosEx(self, jid, ref):
        self.calls.append(("pos", jid))
        d = self.devices.get(jid)
        if d is None or d[3] is None:
            return 167
        info = ref._obj
        assert info.dwFlags == 0x80 and info.dwSize == ctypes.sizeof(info)
        info.dwButtons = d[3]
        return 0


class WinmmLogic(unittest.TestCase):
    def backend(self, fake):
        b = ri.WinmmBackend()
        b._dll, b._info = fake, ri._JOYINFOEX()
        return b

    def test_found_by_ids_alone(self):
        fake = FakeWinmm({0: (0x1532, 0x02A6, "MOZA MTQ Throttle Panel", 0),        # the right name, wrong ids
                          2: (0x346E, 0x1002, "Joystick", m(4)),                     # the AB6 under another name
                          5: (0x346E, 0x1101, "Something", REST),                    # the MTQ, later in the list
                          9: (0x346E, 0x1101, "A second MTQ", 0)}, num=200)
        b = self.backend(fake)
        self.assertEqual(b.find(), {MTQ: 5, AB6: 2})
        self.assertEqual(max(c[1] for c in fake.calls if c[0] == "caps"), 15, "at most 16 ids")
        self.assertEqual(b.buttons(5), REST)
        self.assertEqual(b.buttons(2), m(4))
        self.assertIsNone(b.buttons(3), "a failed read is None")
        self.assertEqual(b.find(), {MTQ: 5, AB6: 2})

    def test_nothing_found(self):
        self.assertEqual(self.backend(FakeWinmm({})).find(), {MTQ: None, AB6: None})

    def test_making_one_loads_nothing(self):
        with mock.patch.object(ri.ctypes, "WinDLL", Refuse()) as refuse:
            ri.WinmmBackend()
            self.assertEqual(refuse.calls, [])


# ---------------------------------------------------------------------------- the thread

class Live:
    """A thread-safe stand-in backend for a real reader thread: `masks` set by the test."""

    fenced = False

    def __init__(self, ids=None):
        self.ids = ids if ids is not None else {MTQ: 0, AB6: 3}
        self.masks = {MTQ: REST, AB6: 0}
        self.reads = 0
        self.made = 0

    def find(self):
        return dict(self.ids)

    def buttons(self, jid):
        self.reads += 1
        return self.masks[MTQ if jid == 0 else AB6]


def until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def rig_threads():
    return [t for t in threading.enumerate() if t.name == "scdash-riginput" and t.is_alive()]


class TheThread(unittest.TestCase):
    def setUp(self):
        self.readers = []

    def tearDown(self):
        for r in self.readers:
            r.stop()
            r.join(2.0)

    def reader(self, backend, **kw):
        kw.setdefault("settle_seconds", 0.05)
        r = ri.RigReader(backend_factory=lambda: backend, **kw)
        self.readers.append(r)
        return r

    def test_start_reads_and_stop_ends_within_a_poll(self):
        be = Live()
        woke = threading.Event()
        r = self.reader(be, on_press=woke.set)
        self.assertEqual(r.status(), {"running": False, "looked": False, "found": {MTQ: False, AB6: False},
                                      "fenced": None})
        self.assertTrue(r.start())
        self.assertFalse(r.start(), "one thread at a time")
        self.assertTrue(until(lambda: r.status()["found"] == {MTQ: True, AB6: True}))
        self.assertEqual(r.status()["looked"], True)
        self.assertEqual(r.status()["fenced"], False)
        time.sleep(0.15)
        self.assertFalse(r.pending(), "the resting knob is no press")
        be.masks[MTQ] = m(20, 22, 26, 28, 30)
        self.assertTrue(until(woke.is_set, 2.0), "on_press called")
        self.assertEqual(r.take(), [(MTQ, 20)])
        t0 = time.monotonic()
        r.stop()
        self.assertLess(time.monotonic() - t0, 0.05, "stop never blocks")
        self.assertTrue(r.join(1.0), "ended within a second")
        self.assertEqual(rig_threads(), [])
        self.assertEqual(r.status(), {"running": False, "looked": False, "found": {MTQ: False, AB6: False},
                                      "fenced": False})

    def test_about_sixty_reads_a_second(self):
        be = Live()
        r = self.reader(be)
        r.start()
        time.sleep(0.2)
        n0, t0 = be.reads, time.monotonic()
        time.sleep(1.0)
        rate = (be.reads - n0) / (time.monotonic() - t0) / 2       # two devices a poll
        r.stop()
        self.assertTrue(45 <= rate <= 66, rate)

    def test_a_press_of_35_ms_is_seen_and_a_stop_drops_what_waits(self):
        be = Live()
        r = self.reader(be)
        r.start()
        time.sleep(0.2)
        for _ in range(5):
            be.masks[AB6] = m(4)
            time.sleep(0.035)
            be.masks[AB6] = 0
            time.sleep(0.1)
        self.assertEqual(r.take(), [(AB6, 4)] * 5)
        be.masks[AB6] = m(4)
        self.assertTrue(until(r.pending))
        r.stop()
        self.assertEqual(r.take(), [], "a stop drops the edges not yet taken")

    def test_an_old_thread_queues_nothing_after_a_restart(self):
        be = Live()
        r = self.reader(be)
        r.start()
        until(lambda: r.status()["found"][MTQ])
        old_gen = r._gen
        r.stop()
        r.start()
        r._queue(old_gen, [(MTQ, 17)])
        self.assertEqual(r.take(), [])

    def test_the_queue_is_bounded(self):
        r = ri.RigReader(backend_factory=Live)
        r._queue(r._gen, [(AB6, 4)] * (ri.MAX_PRESSES + 10))
        self.assertEqual(len(r.take()), ri.MAX_PRESSES)

    def test_a_backend_that_raises_is_nothing_found(self):
        class Broken:
            fenced = False

            def find(self):
                raise OSError("winmm missing")

            def buttons(self, jid):
                raise AssertionError("never read")

        r = self.reader(Broken())
        r.start()
        self.assertTrue(until(lambda: r.status()["looked"] or r.errors > 0))
        self.assertTrue(until(lambda: r.status()["looked"]))
        self.assertEqual(r.status()["found"], {MTQ: False, AB6: False})
        self.assertTrue(r.running(), "the thread goes on, looking again every 10 s")
        self.assertGreaterEqual(r.errors, 1)


# ---------------------------------------------------------------------------- the fence

class TheFence(unittest.TestCase):
    """No test can reach the real devices: under the run's variable the default backend is the
    fenced one, which finds nothing and loads nothing."""

    def test_the_run_has_the_fence(self):
        self.assertEqual(ri.FENCE_ENV, service.GAME_FENCE_ENV)
        self.assertEqual(ri.FENCE_ENV, lib.GAME_FENCE_ENV)
        self.assertEqual(os.environ.get(ri.FENCE_ENV), "1")
        self.assertTrue(ri.fenced())

    def test_a_reader_with_the_default_backend_loads_nothing(self):
        refuse = Refuse()
        with mock.patch.object(ri.ctypes, "WinDLL", refuse):
            self.assertIsInstance(ri.default_backend(), ri.FencedBackend)
            r = ri.RigReader(settle_seconds=0.05)                 # the default backend factory
            r.start()
            try:
                self.assertTrue(until(lambda: r.status()["looked"]))
                time.sleep(0.2)
                self.assertEqual(r.status(), {"running": True, "looked": True,
                                              "found": {MTQ: False, AB6: False}, "fenced": True})
            finally:
                r.stop()
                r.join(1.0)
        self.assertEqual(refuse.calls, [], "winmm was never loaded")

    def test_without_the_fence_the_default_is_winmm(self):
        refuse = Refuse()
        with mock.patch.object(ri.ctypes, "WinDLL", refuse), mock.patch.dict(os.environ):
            del os.environ[ri.FENCE_ENV]
            self.assertFalse(ri.fenced())
            b = ri.default_backend()
            self.assertIsInstance(b, ri.WinmmBackend)
            with self.assertRaises(OSError):
                b.find()                                          # it would load winmm: the recorder refuses
        self.assertEqual(len(refuse.calls), 1)


if __name__ == "__main__":
    unittest.main()
