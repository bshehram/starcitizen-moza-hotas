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
                                                   None, None, ()))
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


class ChangesBackend(Backend):
    """The stand-in with riginput's `changes(key)`, recording on (T730). `next_found` {device name:
    what the next `buttons(key)` call finds: a list of (button, 1 or 0, pos, gap), None (the device
    records no buttons), or an exception class, raised by `changes`}; nothing given is no change.
    `changes(key)` answers (found, moved, reports, full) about the last `buttons(key)` call, as the
    real one does; `whole` {device name: an answer given as it is instead}. `calls` lists both
    calls in order."""

    def __init__(self, masks, found=None, **kw):
        super().__init__(masks, **kw)
        self.next_found = {} if found is None else found
        self.whole = {}
        self.last_found = {}
        self.calls = []

    def buttons(self, key):
        name = key[4:]
        self.calls.append(("buttons", name))
        self.last_found[name] = self.next_found.pop(name, [])
        return super().buttons(key)

    def changes(self, key):
        name = key[4:]
        self.calls.append(("changes", name))
        if name in self.whole:
            return self.whole[name]
        found = self.last_found.get(name, [])
        if isinstance(found, type) and issubclass(found, Exception):
            raise found("stand-in")
        return found, (), 1, 0


def tap(button, pos=0):
    """A press and its release wholly inside one read, as `changes()` lists them."""
    return [(button, 1, pos + 1, 0), (button, 0, pos, 0)]


# Brief T730 and plan 13.10.5 (M15): the tool buttons, and every button an effect of 13.4 reads.
AB6_TOOL_BUTTONS = (1, 2, 6, 7, 8, 9, 10, 11, 12, 13, 14, 20, 22, 23, 24)
MTQ_TOOL_BUTTONS = (1, 2, 3)


class EveryPress(unittest.TestCase):
    """T730: every press of every button reaches RigNow's presses, a tap wholly inside one read
    included, from the backend's `changes()`; the masks when it gives none; `ab6_changes` and
    `mtq_changes` hand on the presses and releases in order."""

    def rig(self, masks, found=None, plain=False):
        clock = tl.Clock(0.0)
        backend = Backend(masks) if plain else ChangesBackend(masks, found)
        rig = sources.Rig(lambda: backend, clock=clock)
        rig.read()                                             # the first read: nothing counts
        return rig, backend, clock

    def assertPressesAreTheChanges(self, now):
        for pressed, changes in ((now.ab6_pressed, now.ab6_changes),
                                 (now.mtq_pressed, now.mtq_changes)):
            if changes is None:
                self.assertIsNone(pressed)
            else:
                self.assertEqual(pressed, tuple(b for b, down in changes if down))

    def test_T730_a_tap_of_ab6_1_and_of_mtq_1_wholly_inside_one_read_is_a_press(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        backend.next_found = {"ab6": tap(1), "mtq": tap(1, pos=4)}
        now = rig.read().now                                   # the masks show no change at all
        self.assertEqual((now.ab6_held, now.ab6_pressed), (frozenset(), (1,)))
        self.assertEqual((now.mtq_held, now.mtq_pressed), (frozenset({17}), (1,)))
        self.assertEqual((now.ab6_changes, now.mtq_changes), (((1, 1), (1, 0)), ((1, 1), (1, 0))))
        self.assertEqual(rig.read_from, {"ab6": sources.CHANGES, "mtq": sources.CHANGES})
        self.assertPressesAreTheChanges(now)
        now = rig.read().now                                   # nothing new: no press again
        self.assertEqual((now.ab6_pressed, now.mtq_pressed, now.ab6_changes), ((), (), ()))

    def test_T730_the_masks_alone_lose_that_tap(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)}, plain=True)
        now = rig.read().now                                   # what E1 gave: the tap is lost
        self.assertEqual((now.ab6_pressed, now.mtq_pressed, now.ab6_changes), ((), (), ()))
        self.assertEqual(rig.read_from, {"ab6": sources.MASKS, "mtq": sources.MASKS})

    def test_T730_every_tool_button_and_every_effect_button(self):
        for device, buttons, other in (("ab6", AB6_TOOL_BUTTONS + (4, 49, 62, 128), "mtq"),
                                       ("mtq", MTQ_TOOL_BUTTONS + (25, 65, 128), "ab6")):
            for button in buttons:
                rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
                backend.next_found = {device: tap(button)}
                now = rig.read().now
                self.assertEqual(getattr(now, device + "_pressed"), (button,), (device, button))
                self.assertEqual(getattr(now, device + "_changes"), ((button, 1), (button, 0)))
                self.assertEqual(getattr(now, other + "_pressed"), (), (device, button))

    def test_T730_presses_and_releases_in_report_order(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        backend.masks["ab6"] = bit(1)
        backend.next_found = {"ab6": [(8, 1, 9, 0), (1, 1, 7, 0), (8, 0, 5, 0), (1, 0, 4, 0),
                                      (1, 1, 2, 0), (24, 1, 1, 0), (24, 0, 0, 0)],
                              "mtq": [(2, 1, 3, 1), (3, 1, 3, 1), (2, 0, 1, 0), (3, 0, 0, 0)]}
        now = rig.read().now
        self.assertEqual((now.ab6_held, now.ab6_pressed), (frozenset({1}), (8, 1, 1, 24)))
        self.assertEqual(now.ab6_changes, ((8, 1), (1, 1), (8, 0), (1, 0), (1, 1), (24, 1),
                                           (24, 0)))
        self.assertEqual((now.mtq_pressed, now.mtq_changes),
                         ((2, 3), ((2, 1), (3, 1), (2, 0), (3, 0))))
        self.assertPressesAreTheChanges(now)

    def test_T730_a_hold_s_release_and_a_new_press_inside_one_read(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        backend.masks["ab6"] = bit(1)
        backend.next_found = {"ab6": [(1, 1, 0, 0)]}
        self.assertEqual(rig.read().now.ab6_pressed, (1,))
        for _ in range(6):                                     # held: no change
            self.assertEqual(rig.read().now.ab6_changes, ())
        backend.next_found = {"ab6": [(1, 0, 3, 0), (1, 1, 1, 0)]}
        now = rig.read().now                                   # the newest mask still holds 1
        self.assertEqual((now.ab6_held, now.ab6_pressed, now.ab6_changes),
                         (frozenset({1}), (1,), ((1, 0), (1, 1))))

    def test_T730_no_press_at_the_first_read_or_after_the_device_was_not_readable(self):
        riginput = sources._riginput()
        clock = tl.Clock(0.0)
        backend = ChangesBackend({"ab6": 0, "mtq": bit(17)}, {"ab6": tap(1), "mtq": tap(2)})
        rig = sources.Rig(lambda: backend, clock=clock)
        now = rig.read().now
        self.assertEqual((now.ab6_pressed, now.ab6_changes, now.mtq_pressed, now.mtq_changes),
                         ((), (), (), ()))
        for gone in (riginput.NOT_YET, None):
            backend.masks["ab6"] = gone
            now = rig.read().now
            self.assertEqual((now.ab6_held, now.ab6_pressed, now.ab6_changes), (None, None, None))
            self.assertNotIn("ab6", rig.read_from)
            clock.step(limits.RETRY_S + 0.1)
            backend.masks["ab6"] = 0
            backend.next_found = {"ab6": tap(1)}
            self.assertEqual(rig.read().now.ab6_changes, (), gone)    # found again: a first read
            backend.next_found = {"ab6": tap(1)}
            self.assertEqual(rig.read().now.ab6_pressed, (1,), gone)

    def test_T730_changes_asked_right_after_buttons_and_only_of_a_readable_device(self):
        riginput = sources._riginput()
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        backend.calls.clear()
        rig.read()
        self.assertEqual(backend.calls, [("buttons", "mtq"), ("changes", "mtq"),
                                         ("buttons", "ab6"), ("changes", "ab6")])
        backend.masks["ab6"] = riginput.NOT_YET
        backend.calls.clear()
        rig.read()
        self.assertEqual(backend.calls, [("buttons", "mtq"), ("changes", "mtq"),
                                         ("buttons", "ab6")])

    def test_T730_the_masks_speak_when_changes_gives_nothing_usable(self):
        bad_found = (None, RuntimeError, "x", [(0, 1, 0, 0)], [(129, 1, 0, 0)], [(True, 1, 0, 0)],
                     [("1", 1, 0, 0)], [(1, 2, 0, 0)], [(1, True, 0, 0)], [(1,)], [None],
                     [(1, 1, 0, 0), (2, -1, 0, 0)], [(1.0, 1, 0, 0)])
        bad_whole = (None, (), ([],), ([], (), 1), ([], (), 1, 0, 9), [[], (), 1, 0], "x")
        cases = [("found", f) for f in bad_found] + [("whole", w) for w in bad_whole]
        for kind, bad in cases:
            rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
            errors = rig.errors
            backend.masks["ab6"] = (bit(2), 0, bit(9))         # a watched-style tuple of masks
            if kind == "found":
                backend.next_found = {"ab6": bad}
            else:
                backend.whole["ab6"] = bad
            now = rig.read().now
            self.assertEqual((now.ab6_pressed, now.ab6_changes),
                             ((2, 9), ((2, 1), (2, 0), (9, 1))), (kind, bad))
            self.assertEqual(rig.read_from["ab6"], sources.MASKS, (kind, bad))
            self.assertEqual(rig.read_from["mtq"], sources.CHANGES, (kind, bad))
            self.assertEqual(rig.errors - errors, 1 if bad is RuntimeError else 0, (kind, bad))
            self.assertPressesAreTheChanges(now)
            backend.masks["ab6"] = bit(9)                      # the next read: changes() again
            backend.whole.clear()
            backend.next_found = {"ab6": tap(1)}
            self.assertEqual(rig.read().now.ab6_pressed, (1,), (kind, bad))
            self.assertEqual(rig.read_from["ab6"], sources.CHANGES, (kind, bad))

    def test_T730_a_list_change_and_extra_items_are_taken(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        backend.next_found = {"ab6": ([12, 1, 0, 0], (12, 0))}
        now = rig.read().now
        self.assertEqual((now.ab6_pressed, now.ab6_changes), ((12,), ((12, 1), (12, 0))))

    def test_T730_masks_give_their_changes_in_order_lowest_button_first_in_a_mask(self):
        rig, backend, _c = self.rig({"ab6": bit(3), "mtq": bit(17)}, plain=True)
        backend.masks["ab6"] = (bit(1, 2), bit(2, 5), bit(5))
        now = rig.read().now
        self.assertEqual(now.ab6_changes, ((1, 1), (2, 1), (3, 0), (1, 0), (5, 1), (2, 0)))
        self.assertEqual(now.ab6_pressed, (1, 2, 5))
        self.assertPressesAreTheChanges(now)

    def test_T730_the_seven_fields_keep_their_places_and_the_two_new_default_to_none(self):
        self.assertEqual(sources.RigNow._fields,
                         ("ab6_held", "ab6_pressed", "mtq_held", "mtq_pressed", "stick", "flaps",
                          "speedbrake", "ab6_changes", "mtq_changes"))
        old = sources.RigNow(frozenset({1}), (1,), frozenset({17}), (), None, 0.2, 0.0)
        self.assertEqual((old.ab6_changes, old.mtq_changes), (None, None))
        self.assertEqual(old[:7], (frozenset({1}), (1,), frozenset({17}), (), None, 0.2, 0.0))
        self.assertEqual(old._replace(ab6_pressed=()).ab6_changes, None)

    def test_T730_close_forgets_where_the_reads_came_from(self):
        rig, backend, _c = self.rig({"ab6": 0, "mtq": bit(17)})
        self.assertEqual(set(rig.read_from), {"ab6", "mtq"})
        rig.close()
        self.assertEqual(rig.read_from, {})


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


# ------------------------------------------------------------------ the game's side (plan T981 A5)

class Side:
    """A stand-in GameSide: `port`, and candidates whose `reveal` is counted (it must stay 0)."""

    def __init__(self, port, owner):
        self.port = port
        self.candidates = [("profile", owner.secret)]


class Revealed:
    def __init__(self):
        self.calls = 0

    def reveal(self):
        self.calls += 1
        return "never"


class Auth:
    """auth(): Side(port) each call, counted; `raises` makes it raise."""

    def __init__(self, port=None, raises=False):
        self.port, self.raises, self.calls = port, raises, 0
        self.secret = Revealed()

    def __call__(self):
        self.calls += 1
        if self.raises:
            raise OSError("stand-in")
        return Side(self.port, self)


class RealReader:
    """Stands in for TelemetryReader's class: records its keyword arguments."""
    made = []

    def __init__(self, **kw):
        self.kw = kw
        self.ports = []
        RealReader.made.append(self)

    def start(self):
        pass

    def set_port(self, port):
        self.ports.append(port)


def unfenced(auth):
    """Patches for a 'real' reader outside the fence: the class above, `game_auth` giving `auth`."""
    fake = type("T", (), {"TelemetryReader": RealReader, "DEFAULT_PORT": 2942})
    return (mock.patch.object(sources, "fenced", lambda: False),
            mock.patch.object(sources, "_telemetry", lambda: fake),
            mock.patch.object(sources, "game_auth", lambda: auth))


class PortRule(unittest.TestCase):
    def make(self, port, auth):
        RealReader.made.clear()
        a, b, c = unfenced(auth)
        with a, b, c:
            s = sources.Stream(tempfile.gettempdir(), port, lambda: False)
        return s, RealReader.made[-1]

    def test_the_settings_port_first(self):
        auth = Auth(3100)
        _s, reader = self.make(3000, auth)
        self.assertEqual(reader.kw["default_port"], 3000)
        self.assertIs(reader.kw["auth"], auth)              # handed on, the same callable
        self.assertEqual(auth.secret.calls, 0)

    def test_else_the_game_sides_port(self):
        auth = Auth(3100)
        _s, reader = self.make(None, auth)
        self.assertEqual(reader.kw["default_port"], 3100)
        self.assertEqual(auth.calls, 1)                     # asked once, when the stream is made
        self.assertEqual(auth.secret.calls, 0)

    def test_else_2942(self):
        for auth in (None, Auth(None), Auth(raises=True), Auth(80), Auth(70000), Auth(True), Auth("3100"),
                     Auth(3100.0)):
            with self.subTest(port=getattr(auth, "port", None)):
                _s, reader = self.make(None, auth)
                self.assertEqual(reader.kw["default_port"], 2942)
                self.assertIs(reader.kw["auth"], auth)

    def test_the_game_side_is_asked_again_when_the_settings_are_read_not_every_tick(self):
        auth = Auth(3100)
        s, reader = self.make(None, auth)
        for _ in range(50):
            s.why()
        self.assertEqual(auth.calls, 1)                     # neither why() nor a tick asks it
        auth.port = 3200
        s.set_port(None)                                    # the settings read again, still null
        self.assertEqual((auth.calls, reader.ports), (2, [3200]))
        s.set_port(None)                                    # the same port: the reader is not told
        self.assertEqual((auth.calls, reader.ports), (3, [3200]))
        s.set_port(3000)
        self.assertEqual(reader.ports, [3200, 3000])
        auth.port = None
        s.set_port(None)
        self.assertEqual(reader.ports, [3200, 3000, 2942])
        self.assertEqual(auth.secret.calls, 0)

    def test_a_stand_in_reader_without_auth_keeps_todays_ports(self):
        reader = Reader({"readings": {}})
        s = sources.Stream("unused", None, lambda: True, reader=reader)
        s.set_port(None)
        s.set_port(3001)
        s.set_port(None)
        self.assertEqual(reader.ports, [3001, 2942])


class GameAuth(unittest.TestCase):
    def test_refused_under_the_fence(self):
        with self.assertRaises(sources.Fenced):
            sources.game_auth()

    def test_none_without_a_live_folder_else_the_reader_of_live_and_the_dashboards_data(self):
        from scdash import config, telemetry_auth
        with mock.patch.object(sources, "fenced", lambda: False), \
                mock.patch.object(config, "live_folder", lambda settings=None: None):
            self.assertIsNone(sources.game_auth())
        seen = []
        with mock.patch.object(sources, "fenced", lambda: False), \
                mock.patch.object(config, "live_folder", lambda settings=None: "LIVE-STAND-IN"), \
                mock.patch.object(telemetry_auth, "read_game_side",
                                  lambda live, data=None, environ=None: seen.append((live, data)) or "side"):
            auth = sources.game_auth()
            self.assertEqual(seen, [])                      # making it reads nothing
            self.assertEqual(auth(), "side")
        self.assertEqual(seen, [("LIVE-STAND-IN", config.DATA_DIR)])


class StatusReader(Reader):
    def __init__(self, answer):
        super().__init__(None, None)
        self.answer, self.asked = answer, 0

    def status(self):
        self.asked += 1
        if isinstance(self.answer, type) and issubclass(self.answer, BaseException):
            raise self.answer("stand-in")
        return self.answer


class Why(unittest.TestCase):
    def why(self, answer):
        reader = StatusReader(answer)
        s = sources.Stream("unused", None, lambda: True, reader=reader)
        got = s.why()
        self.assertEqual(reader.asked, 1)                   # one status() call, never more
        return got

    def test_the_two_words(self):
        self.assertEqual(self.why({"state": "refused", "reason": "x"}), "refused")
        self.assertEqual(self.why({"state": "off in game"}), "off in game")
        self.assertEqual(sources.STREAM_WHYS, ("refused", "off in game"))

    def test_none_for_every_other_state(self):
        for state in ("stopped", "starting", "idle", "loading", "no-schema", "waiting", "connected",
                      "streaming", "", "Refused", "off", None, 5, ["refused"], ("off in game",)):
            with self.subTest(state=state):
                self.assertIsNone(self.why({"state": state}))
        self.assertIsNone(self.why({}))

    def test_none_when_status_raises_or_gives_no_dict(self):
        for answer in (OSError, ValueError, KeyError, None, [], "refused", ["refused"], 7):
            with self.subTest(answer=answer):
                self.assertIsNone(self.why(answer))

    def test_none_for_a_reader_with_no_status(self):
        s = sources.Stream("unused", None, lambda: True, reader=Reader(None, None))
        self.assertIsNone(s.why())


# ------------------------------------------------- which reader: stream_source (plan T1009 stage S4b)

class Made:
    """Every stand-in reader and comparer made, in order: (kind, object)."""
    log = []


class OldReader:
    """Stands in for TelemetryReader's class (outside the fence)."""

    def __init__(self, **kw):
        self.kw, self.ports, self.started, self.stopped = kw, [], 0, 0
        self.snap, self.state = {"readings": {"old": 1}, "other": {"header": {"sequence": 7}}}, "streaming"
        Made.log.append(("TelemetryReader", self))

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def set_port(self, port):
        self.ports.append(port)

    def latest(self):
        return self.snap, 0.05

    def status(self):
        return {"state": self.state}


class SdkStandIn(OldReader):
    """Stands in for telemetry_sdk.SdkReader's class: records `live` and its keyword arguments."""

    def __init__(self, live, **kw):
        super().__init__(**kw)
        Made.log[-1] = ("SdkReader", self)
        self.live, self.snap, self.state = live, {"readings": {"sdk": 1}}, "idle"
        self.frames = {}

    def at(self, sequence):
        return self.frames.get(sequence)

    def status(self):
        return {"state": self.state, "frames": len(self.frames), "gap_total": 0}


class ComparerStandIn:
    def __init__(self, primary, shadow, clock=None, out_dir=None):
        self.primary, self.shadow, self.clock, self.out_dir = primary, shadow, clock, out_dir
        self.steps, self.raises = 0, None
        self.paired, self.same, self.differ, self.missed, self.no_bridge = 5, 4, 1, 2, 0
        self.diff_paths = ["readings.speed", 7]
        Made.log.append(("Comparer", self))

    def step(self):
        self.steps += 1
        if self.raises:
            raise self.raises("stand-in")

    def summary(self):
        if self.raises:
            raise self.raises("stand-in")
        return "stream compare: paired=5"


def refuse(*args, **kw):
    raise AssertionError("called in sdk mode (R-P7)")


class SwitchesSide:
    """read_switches(live): a GameSide-like answer with `port` and no candidates, counted."""

    def __init__(self, port):
        self.port, self.calls = port, []

    def __call__(self, live, environ=None):
        self.calls.append(live)
        return type("Side", (), {"port": self.port, "candidates": []})()


class StreamSource(unittest.TestCase):
    """`Stream(source=...)`: each source makes the readers named in the plan and no other, counted
    through stand-ins; outside the fence for the real classes' places (none of them real)."""

    def setUp(self):
        Made.log.clear()
        self.tmp = tempfile.mkdtemp(prefix="scffb-src-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.switches = SwitchesSide(3100)
        self.auth_calls = []
        from scdash import telemetry, telemetry_auth
        fake_old = type("T", (), {"TelemetryReader": OldReader, "DEFAULT_PORT": 2942})
        fake_sdk = type("S", (), {"SdkReader": SdkStandIn, "Comparer": ComparerStandIn})
        self.live = "LIVE-STAND-IN"
        for patch in (mock.patch.object(sources, "fenced", lambda: False),
                      mock.patch.object(sources, "_telemetry", lambda: fake_old),
                      mock.patch.object(sources, "_telemetry_sdk", lambda: fake_sdk),
                      mock.patch.object(sources, "_live_folder", lambda: self.live),
                      mock.patch.object(sources, "game_auth",
                                        lambda: self.auth_calls.append(1) or Auth(3200)),
                      # R-P7: in sdk mode neither of these may be reached; the switches-only read is
                      # stage S4a's `read_switches` (a stand-in here: created if S4a is not on disk)
                      mock.patch.object(telemetry_auth, "read_game_side", refuse),
                      mock.patch.object(telemetry, "TelemetryReader", refuse),
                      mock.patch.object(telemetry_auth, "read_switches", self.switches, create=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def kinds(self):
        return [k for k, _ in Made.log]

    def test_own_makes_todays_reader_alone(self):
        s = sources.Stream(self.tmp, None, lambda: True)
        self.assertEqual(self.kinds(), ["TelemetryReader"])
        old = Made.log[0][1]
        self.assertEqual(old.kw["default_port"], 3200)          # the game side's, as on main
        self.assertEqual((self.auth_calls, self.switches.calls), ([1], []))
        self.assertEqual(s.source, "own")
        self.assertEqual(s.latest(), (old.snap, 0.05))
        self.assertIsNone(s.compare())
        self.assertIsNone(s.summary())
        s.close()
        self.assertEqual(old.stopped, 1)

    def test_sdk_makes_one_sdk_reader_and_never_reads_the_passphrase_side(self):
        running = lambda: True                                  # noqa: E731
        s = sources.Stream(self.tmp, None, running, source="sdk")
        self.assertEqual(self.kinds(), ["SdkReader"])
        r = Made.log[0][1]
        self.assertEqual(r.live, "LIVE-STAND-IN")
        self.assertEqual(r.kw, {"game_running": running, "default_port": 3100, "fields": False})
        self.assertEqual(r.started, 1)
        self.assertEqual(self.auth_calls, [])                   # no game_auth, so no read_game_side
        self.assertEqual(self.switches.calls, ["LIVE-STAND-IN"])
        self.assertEqual(s.latest(), (r.snap, 0.05))            # the SDK reader feeds latest()
        self.assertIsNone(s.compare())
        s.close()
        self.assertEqual(r.stopped, 1)

    def test_sdk_port_rule_the_settings_port_then_the_switches_port_then_2942(self):
        s = sources.Stream(self.tmp, 3000, lambda: True, source="sdk")
        r = Made.log[-1][1]
        self.assertEqual(r.kw["default_port"], 3000)
        self.assertEqual(self.switches.calls, [])               # the settings' port: the side not asked
        self.switches.port = 3300
        s.set_port(None)                                         # the settings read again, now null
        self.assertEqual((r.ports, self.switches.calls), ([3300], ["LIVE-STAND-IN"]))
        for _ in range(20):
            s.latest()
            s.why()
        self.assertEqual(len(self.switches.calls), 1)            # never per tick
        self.switches.port = 80                                  # not a game port: the default
        s.set_port(None)
        self.assertEqual(r.ports, [3300, 2942])
        self.assertEqual(self.auth_calls, [])

    def test_sdk_without_a_live_folder_has_no_reader_and_says_no_bridge(self):
        self.live = None
        s = sources.Stream(self.tmp, None, lambda: True, source="sdk")
        self.assertEqual(self.kinds(), [])
        self.assertEqual(s.latest(), (None, None))               # no stream: nothing older plays
        self.assertEqual(s.why(), "no bridge")
        self.assertEqual(self.switches.calls, [])
        s.set_port(3001)
        s.close()

    def test_sdk_why_passes_the_bridge_words_on(self):
        s = sources.Stream(self.tmp, None, lambda: True, source="sdk")
        r = Made.log[0][1]
        for state, want in (("no bridge", "no bridge"), ("refused", "refused"),
                            ("off in game", "off in game"), ("idle", None), ("waiting", None),
                            ("streaming", None), ("No bridge", None)):
            r.state = state
            self.assertEqual(s.why(), want, state)
        self.assertEqual(sources.WHY_WORDS, ("refused", "off in game", "no bridge"))
        self.assertEqual(sources.STREAM_WHYS, ("refused", "off in game"))   # unchanged (R-S10)

    def test_both_makes_the_old_reader_an_sdk_reader_and_a_comparer(self):
        clock = tl.Clock(100.0)
        running = lambda: True                                  # noqa: E731
        s = sources.Stream(self.tmp, None, running, source="both", clock=clock)
        self.assertEqual(self.kinds(), ["TelemetryReader", "SdkReader", "Comparer"])
        old, sdk, cmp_ = (o for _, o in Made.log)
        self.assertEqual(old.kw["default_port"], 3200)
        self.assertEqual(sdk.kw, {"game_running": running, "default_port": 3200, "fields": False})
        self.assertEqual((old.started, sdk.started), (1, 1))
        self.assertEqual(self.switches.calls, [])                # `both`'s port rule is main's
        self.assertIs(cmp_.primary, old)
        self.assertIs(cmp_.shadow, sdk)
        self.assertIs(cmp_.clock, clock)
        self.assertEqual(os.path.normcase(str(cmp_.out_dir)),
                         os.path.normcase(os.path.join(self.tmp, "compare")))   # our own data folder
        sdk.state = "no bridge"
        self.assertIsNone(s.why())                               # the feeding reader's word only
        s.set_port(3001)
        self.assertEqual((old.ports, sdk.ports), ([3001], [3001]))
        s.close()
        self.assertEqual((old.stopped, sdk.stopped), (1, 1))

    def test_both_latest_is_the_old_readers_and_steps_the_comparer_once_a_second(self):
        clock = tl.Clock(100.0)
        s = sources.Stream(self.tmp, None, lambda: True, source="both", clock=clock)
        old, _sdk, cmp_ = (o for _, o in Made.log)
        for _ in range(10):
            self.assertEqual(s.latest(), (old.snap, 0.05))
            clock.step(0.25)
        self.assertEqual(cmp_.steps, 3)                          # at 100.0, 101.0 and 102.0
        cmp_.raises = ValueError
        clock.step(1.0)
        self.assertEqual(s.latest(), (old.snap, 0.05))           # a step that raises is counted only
        self.assertEqual(s.compare()["errors"], 1)
        self.assertIsNone(s.summary())                           # a summary that raises: None, counted
        self.assertEqual(s.compare(), {"paired": 5, "same": 4, "differ": 1, "missed": 2,
                                       "no_bridge": 0, "diff_paths": ["readings.speed"], "errors": 2})
        cmp_.raises = None
        self.assertEqual(s.summary(), "stream compare: paired=5")

    def test_both_without_a_live_folder_compares_against_no_bridge(self):
        self.live = None
        s = sources.Stream(self.tmp, None, lambda: True, source="both")
        self.assertEqual(self.kinds(), ["TelemetryReader", "Comparer"])
        shadow = Made.log[1][1].shadow
        self.assertIsInstance(shadow, sources.NoBridge)
        self.assertEqual(shadow.status()["state"], "no bridge")
        s.close()

    def test_a_shadow_that_cannot_be_made_stops_the_old_reader(self):
        class Boom(Exception):
            pass

        def boom(*a, **kw):
            raise Boom()
        with mock.patch.object(SdkStandIn, "__init__", boom):
            with self.assertRaises(Boom):
                sources.Stream(self.tmp, None, lambda: True, source="both")
        old = Made.log[0][1]
        self.assertEqual((old.started, old.stopped), (1, 1))

    def test_an_unknown_source_is_refused_before_anything_is_made(self):
        for word in ("SDK", "", None, "own ", 1):
            with self.subTest(word=word), self.assertRaises(ValueError):
                sources.Stream(self.tmp, None, lambda: True, source=word)
        self.assertEqual(self.kinds(), [])


class StreamSourceFence(unittest.TestCase):
    def test_R19_a_real_sdk_reader_is_refused_under_the_fence(self):
        with self.assertRaises(sources.Fenced):
            sources.Stream(tempfile.gettempdir(), None, lambda: False, source="sdk")
        old = Reader({"readings": {}})
        with self.assertRaises(sources.Fenced):                  # `both` with no shadow stand-in
            sources.Stream(tempfile.gettempdir(), None, lambda: False, reader=old, source="both")
        self.assertEqual(old.started, 0)                         # refused before anything started

    def test_stand_ins_pass_the_fence_in_each_source(self):
        for source in ("own", "both", "sdk"):
            with self.subTest(source=source):
                r, sh = Reader({"readings": {}}), StatusReader({"state": "idle"})
                s = sources.Stream("unused", None, lambda: True, reader=r, source=source, shadow=sh)
                self.assertEqual(r.started, 1)
                self.assertEqual(sh.started, 1 if source == "both" else 0)
                s.close()
                self.assertEqual((r.stopped, sh.stopped), (1, 1 if source == "both" else 0))


AUDIT_SOURCE = textwrap.dedent(r"""
    import json, os, sys, time
    ffb, dashboard, data, tmp, source = sys.argv[1:6]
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
        elif event in ("socket.connect", "subprocess.Popen"):
            hits.append(event)
    sys.addaudithook(hook)
    os.environ.pop("SCFFB_TEST", None)
    sys.path[:0] = [ffb, dashboard]
    from scdash import telemetry_auth
    called = []
    telemetry_auth.read_game_side = lambda *a, **kw: called.append("read_game_side")
    from scffb import sources
    s = sources.Stream(tmp, None, lambda: False, source=source)    # the gate shut: no bridge started
    time.sleep(0.5)
    kinds = [type(r).__name__ for r in (s._reader, s._shadow) if r is not None]
    s.close()
    for r in (s._reader, s._shadow):
        if r is not None and hasattr(r, "join"):
            r.join(5)
    print(json.dumps({"hits": hits, "called": called, "kinds": kinds,
                      "modules": sorted(m for m in sys.modules if m.startswith("scdash")),
                      "moza": "scffb.moza" in sys.modules}))
""")


class FreshProcessSource(unittest.TestCase):
    def test_R20_R_P7_sdk_and_both_write_nothing_of_the_dashboard_and_start_nothing(self):
        """The real readers in a child process, the game gate shut: no write under dashboard/data,
        no socket, no process started; `sdk` makes one SdkReader (or a NoBridge where no LIVE
        folder is known), never calls read_game_side and imports no old reader's transport."""
        for source in ("sdk", "both"):
            with self.subTest(source=source):
                tmp = tempfile.mkdtemp(prefix="scffb-src-")
                self.addCleanup(shutil.rmtree, tmp, True)
                out = subprocess.run([sys.executable, "-c", AUDIT_SOURCE, str(tl.FFB), str(DASHBOARD),
                                      str(DASHBOARD / "data"), tmp, source], capture_output=True,
                                     text=True, timeout=60, env=dict(os.environ))
                self.assertEqual(out.returncode, 0, out.stderr[-2000:])
                result = json.loads(out.stdout.strip().splitlines()[-1])
                self.assertEqual(result["hits"], [])
                self.assertFalse(result["moza"])
                if "SdkReader" in result["kinds"] or source == "both":   # a NoBridge needs no module
                    self.assertIn("scdash.telemetry_sdk", result["modules"])
                if source == "sdk":
                    self.assertIn(result["kinds"], (["SdkReader"], ["NoBridge"]))
                    self.assertEqual(result["called"], [])
                    self.assertNotIn("scdash.telemetry", result["modules"])
                else:
                    self.assertEqual(result["kinds"][0], "TelemetryReader")
                    self.assertIn(result["kinds"][1], ("SdkReader", "NoBridge"))


class Shadow(StatusReader):
    """`both`'s SDK reader stand-in for the real Comparer: frames by sequence, `at()`."""

    def __init__(self):
        super().__init__({"state": "streaming", "frames": 0, "gap_total": 0})
        self.frames = {}

    def at(self, sequence):
        return self.frames.get(sequence)


class RealComparer(unittest.TestCase):
    """The dashboard's own Comparer, stepped through Stream.latest() under the fence."""

    def test_both_pairs_by_sequence_and_writes_the_summary(self):
        tmp = tempfile.mkdtemp(prefix="scffb-cmp-")
        self.addCleanup(shutil.rmtree, tmp, True)
        clock = tl.Clock(50.0)
        old = Reader(None)
        shadow = Shadow()
        s = sources.Stream(tmp, None, lambda: True, reader=old, shadow=shadow, source="both",
                           clock=clock)
        for seq in range(1, 6):
            snap = {"readings": {"speed": seq}, "withheld": [], "other": {"header": {"sequence": seq}},
                    "schema": "x"}
            old.snap = snap
            shadow.frames[seq] = dict(snap, schema="y") if seq != 4 else dict(snap, readings={"speed": 0})
            shadow.answer = {"state": "streaming", "frames": seq, "gap_total": 0}
            self.assertEqual(s.latest(), (snap, 0.02))            # the old reader's, untouched
            clock.step(1.0)
        s.latest()
        got = s.compare()
        self.assertEqual({k: got[k] for k in ("paired", "same", "differ", "missed", "errors")},
                         {"paired": 5, "same": 4, "differ": 1, "missed": 0, "errors": 0})
        self.assertEqual(got["diff_paths"], ["readings.speed"])
        self.assertTrue(s.summary().startswith("stream compare: paired=5 same=4 differ=1 missed=0 "))
        self.assertEqual(len(os.listdir(os.path.join(tmp, "compare"))), 1)   # under our data folder
        s.close()


if __name__ == "__main__":
    unittest.main()
