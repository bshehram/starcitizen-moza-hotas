"""The trace's files (T767): one file per game launch, opened when the service sees the game start
(the log's `game running`) and closed at `game gone` and at the service's end, none while the game
is closed; and the trace folder trimmed (`service.trim_traces`) at the start and at each open: by
the UTC date in the name (TRACE_DAYS), then the oldest first to TRACE_MAX_BYTES, never the file
open now, never a file not named as a trace, a file that cannot be removed skipped. Everything runs
on the stepped clock and stand-in sources of `test_service.harness`, in temporary folders."""
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import scffb_testlib as tl
import fixtures as fx

from scffb import flight, limits, model, service  # noqa: E402
from test_service import GAME_TABLE, harness, log_text, read, steps  # functions only

NO_GAME = [(200, "MOZADeviceService.exe")]
WALL0 = 1.8e9 + 1000.0                  # the harness's wall clock at its start


def stamp(wall):
    return datetime.fromtimestamp(wall, timezone.utc).strftime("%Y%m%d-%H%M%S")


def name_at(wall, days=0, hms="120000"):
    day = datetime.fromtimestamp(wall, timezone.utc) - timedelta(days=days)
    return "trace-%s-%s.jsonl" % (day.strftime("%Y%m%d"), hms)


def put(folder, name, size=10):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "wb") as fh:
        fh.write(b"x" * size)


def traces(tmp):
    folder = os.path.join(tmp, "trace")
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def lines(tmp, name):
    return [json.loads(x) for x in read(os.path.join(tmp, "trace", name)).splitlines()]


def step_until(h, cond, limit_s=30.0):
    """Step until `cond()` holds after a step; the clock at that step, or None within `limit_s`."""
    end = h.clock() + limit_s
    while h.clock() < end:
        h.svc.step()
        at = h.clock()
        h.clock.step(limits.TICK_S)
        if cond():
            return at
    return None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="scffb-trace-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def harness(self, tmp, **kw):
        """`test_service.harness`, with the trace file closed at the test's end (an open file
        would keep the temporary folder from being removed on Windows)."""
        h = harness(tmp, **kw)
        self.addCleanup(h.svc._close_trace)
        return h

    def launch(self, h):
        """The game starts: a fresh snapshot (a new game, a new stream), stepped until the service
        has seen it. The clock at the step that saw it."""
        h.reader.snap = fx.snapshot(boost_engaged=True)
        h.table[0] = list(GAME_TABLE)
        at = step_until(h, lambda: h.svc.game.running, limits.IDLE_S + 2.0)
        self.assertIsNotNone(at, "the game was not seen")
        return at

    def gone(self, h):
        h.table[0] = list(NO_GAME)
        at = step_until(h, lambda: not h.svc.game.running, limits.IDLE_S + 2.0)
        self.assertIsNotNone(at, "the game's end was not seen")
        return at


class PerLaunch(Base):
    def test_no_trace_file_while_the_game_is_closed(self):
        h = self.harness(self.tmp, table=NO_GAME, trace=True)
        self.assertEqual(traces(self.tmp), [])                  # none made at the start
        steps(h, 25.0)
        self.assertEqual(h.svc.state, "idle")
        self.assertIsNone(h.svc._trace_fh)
        self.assertEqual(traces(self.tmp), [])
        h.svc.shutdown()
        self.assertEqual(traces(self.tmp), [])

    def test_a_new_file_at_each_game_start_closed_when_the_game_is_gone(self):
        h = self.harness(self.tmp, table=NO_GAME, trace=True)
        steps(h, 5.0)
        made, sizes = [], {}
        for launch in range(2):
            at = self.launch(h)
            fh = h.svc._trace_fh
            self.assertIsNotNone(fh)
            name = "trace-%s.jsonl" % stamp(1.8e9 + at)         # the UTC time the game was seen
            self.assertEqual(traces(self.tmp), sorted(made + [name]))
            made.append(name)
            steps(h, 1.0)
            h.reader.snap = fx.snapshot(boost_engaged=False)
            steps(h, 1.0)
            self.assertEqual(h.svc.state, "active")
            self.gone(h)
            self.assertTrue(fh.closed, "launch %d: the file is still open at game gone" % launch)
            self.assertIsNone(h.svc._trace_fh)
            size = os.path.getsize(os.path.join(self.tmp, "trace", name))
            steps(h, 25.0)                                      # closed: nothing more is written
            self.assertEqual(os.path.getsize(os.path.join(self.tmp, "trace", name)), size)
            self.assertEqual(traces(self.tmp), sorted(made))
            sizes[name] = size
        # each launch's file holds that launch only, and the first is untouched by the second
        first, second = (lines(self.tmp, n) for n in made)
        self.assertEqual(os.path.getsize(os.path.join(self.tmp, "trace", made[0])), sizes[made[0]])
        for got in (first, second):
            self.assertEqual(len([x for x in got if "inputs" in x]), 2)     # one per new snapshot
            self.assertGreater(len([x for x in got if "stick" in x]), 10)
        self.assertLess(max(x["t"] for x in first), min(x["t"] for x in second))
        text = log_text(self.tmp)
        self.assertEqual(text.count("game running"), 2)
        self.assertEqual(text.count("game gone"), 2)

    def test_the_file_is_closed_at_the_end(self):
        h = self.harness(self.tmp, trace=True)                       # the game runs from the start
        steps(h, 1.0)
        fh = h.svc._trace_fh
        self.assertIsNotNone(fh)
        self.assertFalse(fh.closed)
        h.svc.shutdown()
        self.assertTrue(fh.closed)
        self.assertIsNone(h.svc._trace_fh)
        self.assertEqual(len(traces(self.tmp)), 1)

    def test_the_file_is_closed_when_run_ends(self):
        h = self.harness(self.tmp, trace=True)
        opened = []
        real = h.svc._open_trace

        def spy():
            real()
            opened.append(h.svc._trace_fh)
        h.svc._open_trace = spy
        h.svc.run(max_steps=20)                                  # run's end path: shutdown
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed)
        self.assertIsNone(h.svc._trace_fh)

    def test_without_trace_no_file_at_a_game_start(self):
        h = self.harness(self.tmp, table=NO_GAME, trace=False)
        self.launch(h)
        steps(h, 1.0)
        self.assertEqual(h.svc.state, "active")
        self.assertEqual(traces(self.tmp), [])

    def test_a_file_that_cannot_be_opened_leaves_the_launch_untraced_and_the_loop_going(self):
        put(self.tmp, "trace", 3)                               # a file where the folder goes
        h = self.harness(self.tmp, table=NO_GAME, trace=True)
        self.launch(h)
        steps(h, 1.0)
        self.assertEqual(h.svc.state, "active")
        self.assertIsNone(h.svc._trace_fh)
        self.assertIn("trace open failed", log_text(self.tmp))
        self.assertEqual(os.path.getsize(os.path.join(self.tmp, "trace")), 3)
        self.gone(h)
        h.svc.shutdown()


class TrimInService(Base):
    def test_trimmed_at_the_start_with_or_without_trace(self):
        for trace in (True, False):
            tmp = tempfile.mkdtemp(dir=self.tmp)
            folder = os.path.join(tmp, "trace")
            old, kept = name_at(WALL0, 30), name_at(WALL0, 13)
            put(folder, old)
            put(folder, kept)
            put(folder, "notes.txt")
            self.harness(tmp, table=NO_GAME, trace=trace)       # start() trims
            self.assertEqual(sorted(os.listdir(folder)), sorted([kept, "notes.txt"]), trace)
            self.assertIn("trace trimmed removed=1", log_text(tmp))

    def test_trimmed_at_each_game_start_never_the_new_file(self):
        h = self.harness(self.tmp, table=NO_GAME, trace=True)
        folder = os.path.join(self.tmp, "trace")
        put(folder, name_at(WALL0, 20))                         # put while the service runs
        put(folder, name_at(WALL0, 2))
        at = self.launch(h)
        new = "trace-%s.jsonl" % stamp(1.8e9 + at)
        self.assertEqual(traces(self.tmp), sorted([name_at(WALL0, 2), new]))
        self.gone(h)
        # with every file too old and no room at all, the open one still stays
        with mock.patch.object(service, "TRACE_DAYS", 0), \
                mock.patch.object(service, "TRACE_MAX_BYTES", 0):
            at = self.launch(h)
        newer = "trace-%s.jsonl" % stamp(1.8e9 + at)
        self.assertEqual(traces(self.tmp), [newer])
        self.assertIsNotNone(h.svc._trace_fh)
        steps(h, 1.0)
        self.assertGreater(len(lines(self.tmp, newer)), 0)


class TrimTraces(Base):
    def setUp(self):
        super().setUp()
        self.folder = os.path.join(self.tmp, "trace")
        os.makedirs(self.folder)

    def left(self):
        return sorted(os.listdir(self.folder))

    def test_by_age_the_date_in_the_name(self):
        names = {n: name_at(WALL0, n) for n in (0, 3, 13, 14, 30)}
        for name in names.values():
            put(self.folder, name)
        self.assertEqual(service.trim_traces(self.folder, WALL0), 2)
        self.assertEqual(self.left(), sorted(names[n] for n in (0, 3, 13)))

    def test_by_size_the_oldest_first(self):
        names = [name_at(WALL0, n) for n in (4, 3, 2, 1)]
        early, late = name_at(WALL0, 0, "010000"), name_at(WALL0, 0, "230000")
        for name in names + [early, late]:
            put(self.folder, name, 100)
        with mock.patch.object(service, "TRACE_MAX_BYTES", 250):
            self.assertEqual(service.trim_traces(self.folder, WALL0), 4)
        self.assertEqual(self.left(), sorted([early, late]))
        with mock.patch.object(service, "TRACE_MAX_BYTES", 150):    # the same day: by the time
            self.assertEqual(service.trim_traces(self.folder, WALL0), 1)
        self.assertEqual(self.left(), [late])

    def test_the_constants(self):
        self.assertEqual(service.TRACE_DAYS, 14)
        self.assertEqual(service.TRACE_MAX_BYTES, 500 * 1024 * 1024)

    def test_never_the_open_file_counted_in_the_total(self):
        keep = name_at(WALL0, 30)                               # too old and the largest
        put(self.folder, keep, 1000)
        others = [name_at(WALL0, n) for n in (3, 2, 1)]
        for name in others:
            put(self.folder, name, 10)
        with mock.patch.object(service, "TRACE_MAX_BYTES", 500):
            self.assertEqual(service.trim_traces(self.folder, WALL0,
                                                 keep=os.path.join(self.folder, keep)), 3)
        self.assertEqual(self.left(), [keep])
        # under the cap with the open file counted: the others stay
        for name in others:
            put(self.folder, name, 10)
        with mock.patch.object(service, "TRACE_MAX_BYTES", 1030):
            self.assertEqual(service.trim_traces(self.folder, WALL0,
                                                 keep=os.path.join(self.folder, keep)), 0)
        with mock.patch.object(service, "TRACE_MAX_BYTES", 1029):
            self.assertEqual(service.trim_traces(self.folder, WALL0,
                                                 keep=os.path.join(self.folder, keep)), 1)
        self.assertEqual(self.left(), sorted([keep] + others[1:]))

    def test_nothing_not_named_as_a_trace(self):
        old = datetime.fromtimestamp(WALL0, timezone.utc) - timedelta(days=60)
        day = old.strftime("%Y%m%d")
        strangers = ["trace-%s-120000.json" % day, "trace-%s-120000.jsonl.tmp" % day,
                     "TRACE-%s-110000.jsonl" % day, "trace-%s.jsonl" % day,
                     "trace-%s-1200.jsonl" % day, "trace-20261399-120000.jsonl",
                     "xtrace-%s-120000.jsonl" % day, "effects-%s.jsonl" % day, "notes.txt"]
        for name in strangers:
            put(self.folder, name, 100)
        folder_named = name_at(WALL0, 60, "130000")             # a folder with a trace's name
        os.makedirs(os.path.join(self.folder, folder_named))
        trace = name_at(WALL0, 60)
        put(self.folder, trace, 100)
        with mock.patch.object(service, "TRACE_MAX_BYTES", 0):
            self.assertEqual(service.trim_traces(self.folder, WALL0), 1)
        left = self.left()
        self.assertNotIn(trace, left)
        for name in strangers + [folder_named]:
            self.assertTrue(any(n.lower() == name.lower() for n in left), name)

    def test_a_file_that_cannot_be_removed_is_skipped(self):
        names = [name_at(WALL0, n) for n in (4, 3, 2, 1)]
        for name in names:
            put(self.folder, name, 100)
        stuck_old = name_at(WALL0, 40)
        put(self.folder, stuck_old, 100)
        stuck = {names[0], stuck_old}
        real = os.unlink

        def unlink(path, *a, **kw):
            if os.path.basename(str(path)) in stuck:
                raise PermissionError("stand-in")
            return real(path, *a, **kw)
        with mock.patch.object(service.os, "unlink", unlink), \
                mock.patch.object(service, "TRACE_MAX_BYTES", 350):
            removed = service.trim_traces(self.folder, WALL0)
        # the old stuck file stays and counts (500 in all); names[0] is stuck, [1] and [2] go
        self.assertEqual(removed, 2)
        self.assertEqual(self.left(), sorted([stuck_old, names[0], names[3]]))

    def test_a_missing_or_unreadable_folder_trims_nothing(self):
        self.assertEqual(service.trim_traces(os.path.join(self.tmp, "none"), WALL0), 0)
        put(self.tmp, "file", 1)
        self.assertEqual(service.trim_traces(os.path.join(self.tmp, "file"), WALL0), 0)
        with mock.patch.object(service.Path, "iterdir", side_effect=PermissionError("x")):
            self.assertEqual(service.trim_traces(self.folder, WALL0), 0)


class Reading(Base):
    def test_an_old_trace_still_reads_and_is_not_trimmed_young(self):
        """A trace of the per-service-start time, in the line format before section 13.6."""
        folder = os.path.join(self.tmp, "trace")
        os.makedirs(folder)
        old_name = name_at(WALL0, 3, "020141")
        old_fields = model.FIELDS[:model.FIELDS.index("g_limit")]
        reader, flags = model.Model(), service.make_flags(knob=17, front=True)
        with open(os.path.join(folder, old_name), "w", encoding="utf-8") as fh:
            for t, snap in fx.boost():
                obj = json.loads(service.trace_line(reader.read(snap, t), "active", "", flags))
                obj = {"t": obj["t"], "inputs": {f: obj["inputs"][f] for f in old_fields},
                       "state": "active", "why": "", "flags": obj["flags"]}
                fh.write(json.dumps(obj) + "\n")
        h = self.harness(self.tmp, table=NO_GAME, trace=True)
        self.assertEqual(traces(self.tmp), [old_name])
        first = lines(self.tmp, old_name)[0]
        inputs = service.inputs_from_trace(first)
        self.assertIsNotNone(inputs)
        self.assertEqual(inputs.seq, first["inputs"]["seq"])
        self.assertTrue(service.replay(os.path.join(folder, old_name)))
        # a launch's file: the newest, the one `flight` reads by default, and it replays
        at = self.launch(h)
        steps(h, 1.0)
        self.gone(h)
        new = "trace-%s.jsonl" % stamp(1.8e9 + at)
        self.assertEqual(flight.newest_trace(self.tmp).name, new)
        self.assertEqual(flight.trace_start(os.path.join(folder, new)),
                         datetime.strptime(stamp(1.8e9 + at), "%Y%m%d-%H%M%S")
                         .replace(tzinfo=timezone.utc))
        self.assertIsNotNone(service.inputs_from_trace(
            [x for x in lines(self.tmp, new) if "inputs" in x][0]))
        self.assertIsInstance(service.replay(os.path.join(folder, new)), list)


if __name__ == "__main__":
    unittest.main()
