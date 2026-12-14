"""The service's live inputs (stage B2a; R8, R9, R19, R20): the process look, the rig's HID
state and the stream, with stand-ins only; and, in a fresh process, what importing and starting
the dashboard's reader loads and writes."""
import json
import os
import subprocess
import sys
import tempfile
import shutil
import textwrap
import unittest
from unittest import mock

import scffb_testlib as tl

DASHBOARD = tl.FFB.parent / "dashboard"
if str(DASHBOARD) not in sys.path:
    sys.path.insert(0, str(DASHBOARD))

from scffb import limits, sources  # noqa: E402
from test_service import Backend, Reader, bit  # noqa: E402


class GameLook(unittest.TestCase):
    def test_game_device_service_and_pids(self):
        table = [(7, "starcitizen.EXE"), (8, "MOZADeviceService.exe"), (9, "StarCitizen.exe")]
        g = sources.Game(plist=lambda: table)
        self.assertTrue(g.look())
        self.assertEqual((g.running, g.cockpit, g.pids), (True, True, frozenset({7, 9})))
        self.assertTrue(g.is_running())

    def test_a_look_that_raises_is_no_game(self):
        g = sources.Game(plist=mock.Mock(side_effect=OSError("x")))
        self.assertFalse(g.look())
        self.assertEqual((g.cockpit, g.pids, g.error), (False, frozenset(), "OSError"))


class RigRead(unittest.TestCase):
    def rig(self, masks, fg=100):
        clock = tl.Clock(0.0)
        backend = Backend(masks, fg=fg)
        return sources.Rig(lambda: backend, clock=clock), backend, clock

    def test_R9_knob_is_the_set_of_held_detents(self):
        for mask, want in ((bit(17), {17}), (bit(17, 21), {17, 21}), (0, set()),
                           (bit(1, 16, 22, 30), set()), (bit(19, 40), {19})):
            rig, _b, _c = self.rig({"mtq": mask})
            state = rig.read()
            self.assertEqual(state.knob, frozenset(want))
            self.assertTrue(state.ready)

    def test_R9_the_newest_of_several_states(self):
        rig, _b, _c = self.rig({"mtq": (bit(17), bit(18), bit(20))})
        self.assertEqual(rig.read().knob, frozenset({20}))

    def test_R9_not_readable_and_looked_up_again_every_retry_s(self):
        riginput = sources._riginput()
        rig, backend, clock = self.rig({"mtq": riginput.NOT_YET})
        self.assertEqual(rig.read(), sources.RigState(None, None, False,
                                                      sources.RigNow(*(None,) * 7)))
        self.assertEqual(len(backend.found), 2)    # the MTQ held (NOT_YET keeps it), the AB6 not
        backend.found = [f for f in backend.found if f == ("mtq",)]
        backend.masks["mtq"] = None                                # lost: released, looked up later
        self.assertIsNone(rig.read().knob)
        self.assertEqual(backend.released, ["key-mtq"])
        backend.masks["mtq"] = bit(18)
        clock.step(limits.RETRY_S - 0.1)
        self.assertIsNone(rig.read().knob)
        self.assertEqual(backend.found.count(("mtq",)), 1)
        clock.step(0.2)
        self.assertEqual(rig.read().knob, frozenset({18}))
        self.assertEqual(backend.found.count(("mtq",)), 2)

    def test_a_factory_that_raises_is_tried_again_after_retry_s(self):
        clock = tl.Clock(0.0)
        factory = mock.Mock(side_effect=[OSError("x"), Backend({"mtq": bit(17)})])
        rig = sources.Rig(factory, clock=clock)
        self.assertFalse(rig.read().ready)
        clock.step(1.0)
        self.assertFalse(rig.read().ready)
        self.assertEqual(factory.call_count, 1)
        clock.step(limits.RETRY_S)
        self.assertTrue(rig.read().ready)

    def test_R8_switch_read_only_when_one_is_set(self):
        rig, backend, _c = self.rig({"mtq": bit(17), "ab6": bit(57)})
        self.assertIsNone(rig.read().switch)
        self.assertEqual(backend.found, [("mtq",), ("ab6",)])     # the AB6 always (plan 13.6)
        with mock.patch.object(limits, "SWITCH", ("AB6", 57)):
            rig, backend, _c = self.rig({"mtq": bit(17), "ab6": bit(57)})
            self.assertIs(rig.read().switch, True)
            backend.masks["ab6"] = 0
            self.assertIs(rig.read().switch, False)
            backend.masks["ab6"] = RuntimeError
            state = rig.read()
            self.assertIsNone(state.switch)
            self.assertFalse(state.ready)                          # the AB6 lost: looked up again

    def test_foreground_at_most_five_times_a_second(self):
        rig, backend, clock = self.rig({"mtq": bit(17)}, fg=42)
        rig.read()
        calls = []
        backend.foreground = lambda: (calls.append(clock()), 42)[1]
        for _ in range(100):
            self.assertEqual(rig.foreground(), 42)
            clock.step(0.01)
        self.assertEqual(len(calls), 5)
        backend.foreground = mock.Mock(side_effect=OSError("x"))
        clock.step(1.0)
        self.assertIsNone(rig.foreground())


class RigNowRead(unittest.TestCase):
    """Plan section 13.6's RigNow (R56), with a stand-in backend."""

    def rig(self, masks, axes=None):
        clock = tl.Clock(0.0)
        backend = Backend(masks, axes=axes)
        return sources.Rig(lambda: backend, clock=clock), backend, clock

    def test_R56_held_from_the_newest_mask_and_no_press_at_the_first_read(self):
        rig, _b, _c = self.rig({"ab6": bit(1, 6), "mtq": (bit(18), bit(17, 22))})
        now = rig.read().now
        self.assertEqual((now.ab6_held, now.ab6_pressed), (frozenset({1, 6}), ()))
        self.assertEqual((now.mtq_held, now.mtq_pressed), (frozenset({17, 22}), ()))

    def test_R56_a_press_and_release_inside_one_read_is_one_press(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        rig.read()
        backend.masks["ab6"] = (bit(2), 0)
        now = rig.read().now
        self.assertEqual((now.ab6_held, now.ab6_pressed), (frozenset(), (2,)))
        backend.masks["ab6"] = 0
        now = rig.read().now                                   # handed out as 0 again: no press
        self.assertEqual(now.ab6_pressed, ())

    def test_R56_a_tuple_of_three_masks_in_order(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        rig.read()
        backend.masks["ab6"] = (bit(1), 0, bit(1, 6))
        backend.masks["mtq"] = (bit(18), bit(19), bit(17))
        now = rig.read().now
        self.assertEqual((now.ab6_held, now.ab6_pressed), (frozenset({1, 6}), (1, 1, 6)))
        self.assertEqual((now.mtq_held, now.mtq_pressed), (frozenset({17}), (18, 19, 17)))

    def test_R56_the_same_mask_again_is_no_press_and_the_last_mask_counts_as_before(self):
        rig, backend, _c = self.rig({"ab6": (0, bit(2)), "mtq": bit(17)})
        self.assertEqual(rig.read().now.ab6_pressed, ())       # the first read: nothing counts
        for again in (bit(2), (bit(2),), (bit(2), bit(2))):
            backend.masks["ab6"] = again
            self.assertEqual(rig.read().now.ab6_pressed, (), again)
        backend.masks["ab6"] = (bit(1, 2), bit(1, 2, 3))        # 2 held from the read before
        self.assertEqual(rig.read().now.ab6_pressed, (1, 3))
        backend.masks["ab6"] = bit(1, 4, 9)                    # two rise in one mask: lowest first
        self.assertEqual(rig.read().now.ab6_pressed, (4, 9))

    def test_R56_a_device_not_readable_gives_none_and_found_later_counts_no_press(self):
        riginput = sources._riginput()
        for gone in (riginput.NOT_YET, None, RuntimeError, (), (bit(1), "x"), -1, True):
            rig, backend, clock = self.rig({"ab6": bit(1), "mtq": bit(17)},
                                           axes={("ab6", "X"): 0.5, ("ab6", "Y"): 0.5})
            rig.read()
            backend.masks["ab6"] = gone
            state = rig.read()
            now = state.now
            self.assertEqual((now.ab6_held, now.ab6_pressed, now.stick), (None, None, None), gone)
            self.assertTrue(state.ready, gone)                 # the AB6 is never `waiting: rig`
            self.assertEqual(now.mtq_held, frozenset({17}))
            backend.masks["ab6"] = bit(1, 2)                   # back, or found again later
            clock.step(limits.RETRY_S + 0.1)
            self.assertEqual(rig.read().now.ab6_pressed, (), gone)
            backend.masks["ab6"] = bit(1, 2, 3)
            self.assertEqual(rig.read().now.ab6_pressed, (3,), gone)

    def test_R56_the_ab6_missing_is_never_waiting_and_the_mtq_missing_is(self):
        rig, backend, clock = self.rig({"mtq": bit(17)})
        state = rig.read()
        self.assertTrue(state.ready)
        self.assertEqual(state.now, sources.RigNow(None, None, frozenset({17}), (), None, None,
                                                   None))
        rig, backend, clock = self.rig({"ab6": bit(1)})
        state = rig.read()
        self.assertFalse(state.ready)
        self.assertEqual((state.now.ab6_held, state.now.mtq_held), (frozenset({1}), None))

    def test_R56_the_stick_and_the_levers_through_axis_value(self):
        axes = {("ab6", "X"): 0.5012, ("ab6", "Y"): 0.4987, ("mtq", "SL0"): 0.21,
                ("mtq", "SL1"): 0}
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)}, axes=axes)
        now = rig.read().now
        self.assertEqual((now.stick, now.flaps, now.speedbrake), ((0.5012, 0.4987), 0.21, 0.0))
        self.assertEqual((backend.recording, backend.found_before_recording), (1, 0))
        for bad in (1.5, -0.1, float("nan"), True, "0.5", None, RuntimeError):
            axes[("ab6", "Y")] = bad
            self.assertEqual(rig.read().now.stick, (0.5012, None), bad)
        del Backend.axis_value                                 # a backend without it
        try:
            now = rig.read().now
        finally:
            Backend.axis_value = _axis_value
        self.assertEqual((now.stick, now.flaps, now.speedbrake), ((None, None), None, None))


_axis_value = Backend.axis_value


class StreamPassThrough(unittest.TestCase):
    def test_latest_port_and_close(self):
        reader = Reader({"readings": {}}, age=0.1)
        s = sources.Stream("unused", 3000, lambda: True, reader=reader)
        self.assertEqual(reader.started, 1)
        self.assertEqual(s.latest(), ({"readings": {}}, 0.1))
        s.set_port(3001)
        s.set_port(3001)
        s.set_port(None)
        self.assertEqual(reader.ports, [3001, 2942])
        s.close()
        self.assertEqual(reader.stopped, 1)


class Fence(unittest.TestCase):
    def test_R19_no_real_backend_reader_or_process_list_under_the_fence(self):
        with self.assertRaises(sources.Fenced):
            sources.default_backend()
        with self.assertRaises(sources.Fenced):
            sources.Stream(tempfile.gettempdir(), None, lambda: False)
        self.assertEqual(sources._process_list(), [])
        self.assertFalse(sources.Game().look())
        self.assertTrue(sources._riginput().default_backend().fenced)
        rig = sources.Rig(clock=tl.Clock(0.0))                     # the default factory refuses
        self.assertFalse(rig.read().ready)
        self.assertEqual(rig.errors, 1)


AUDIT = textwrap.dedent(r"""
    import json, os, sys, time
    ffb, dashboard, data, tmp = sys.argv[1:5]
    data = os.path.normcase(os.path.abspath(data))
    hits = []

    def under_data(path):
        try:
            p = os.path.normcase(os.path.abspath(os.fsdecode(path)))
        except Exception:
            return False
        return p == data or p.startswith(data + os.sep)

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            mode, flags = (args[1] or ""), (args[2] or 0)
            if under_data(args[0]) and (any(c in str(mode) for c in "wax+")
                                        or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)):
                hits.append(event)
        elif event in ("os.mkdir", "os.rename", "os.replace", "os.remove", "os.rmdir"):
            if args and under_data(args[0]):
                hits.append(event)
        elif event == "socket.connect":
            hits.append(event)
    sys.addaudithook(hook)
    os.environ.pop("SCFFB_TEST", None)
    sys.path[:0] = [ffb, dashboard]
    from scffb import sources
    if len(sys.argv) > 5:                      # the hook's own check: a write it must see
        open(os.path.join(sys.argv[3], "canary"), "w").close()
    s = sources.Stream(tmp, None, lambda: False)
    time.sleep(0.5)
    s.close()
    s._reader.join(5)
    print(json.dumps({"hits": hits,
                      "modules": sorted(m for m in sys.modules if m.startswith("scdash")),
                      "moza": "scffb.moza" in sys.modules}))
""")


class FreshProcess(unittest.TestCase):
    def test_R20_the_reader_by_import_loads_no_service_and_writes_nothing_of_the_dashboard(self):
        tmp = tempfile.mkdtemp(prefix="scffb-src-")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = dict(os.environ)
        out = subprocess.run([sys.executable, "-c", AUDIT, str(tl.FFB), str(DASHBOARD),
                              str(DASHBOARD / "data"), tmp], capture_output=True, text=True,
                             timeout=60, env=env)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        result = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(result["hits"], [])
        self.assertIn("scdash.telemetry", result["modules"])
        self.assertNotIn("scdash.service", result["modules"])
        self.assertNotIn("scdash.server", result["modules"])
        self.assertFalse(result["moza"])
        canary = subprocess.run([sys.executable, "-c", AUDIT, str(tl.FFB), str(DASHBOARD), tmp, tmp,
                                 "canary"], capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(json.loads(canary.stdout.strip().splitlines()[-1])["hits"], ["open"])


if __name__ == "__main__":
    unittest.main()
