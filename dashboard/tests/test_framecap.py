"""Tests of the frame capture (T619 stage F2, `scdash/framecap.py`).

No test opens a session with PresentMon's service: every capture runs on a fake source in a temporary
folder, with a fake wall clock and the module's poll and write periods made short. The proof against
a real presenting process is `dashboard/data/handoff/frames/prove_capture.py` (git-ignored, run by hand
with the game closed).

    python -m unittest discover -s dashboard/tests -p "test_framecap.py"
"""
import scdash_testlib  # noqa: F401  (the browser tripwire and the service fence)
import collections
import json
import logging
import math
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scdash import framecap  # noqa: E402

T0 = 1765510205             # the run's start (whole seconds, UTC)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class FakeSource:
    """A source driven by the test: `push` batches, `end` makes `frames` raise SourceEnded once the
    queue is empty, `fail` makes the next call raise, `block` makes every call wait on an event."""
    name = "fake"

    def __init__(self):
        self.queue = collections.deque()
        self.ended = False
        self.fail = None
        self.open_error = None
        self.block = None
        self.blocking = threading.Event()
        self.threads = set()
        self.closed = 0
        self.close_thread = None
        self.calls = 0

    def open(self, pid):
        self.threads.add(threading.get_ident())
        self.pid = pid
        if self.open_error is not None:
            raise self.open_error

    def frames(self):
        self.threads.add(threading.get_ident())
        self.calls += 1
        if self.block is not None:
            self.blocking.set()
            self.block.wait(30)
        if self.fail is not None:
            raise self.fail
        out = []
        while self.queue:
            out.extend(self.queue.popleft())
        if not out and self.ended:
            raise framecap.SourceEnded("gone")
        return out

    def close(self):
        self.closed += 1
        self.close_thread = threading.get_ident()

    def push(self, *frames):
        self.queue.append(list(frames))


def frame(start, ms=20.0, shown=True):
    return (start, ms, ms * 0.8, ms * 0.2, ms * 0.5, shown)


def fake_row(t, frames):
    """A row maker with the design's keys and a rule of its own (the real one is frames.second_row)."""
    shown = [f for f in frames if f[4]]
    return {"k": "s", "t": t, "n": len(frames), "ms": round(sum(f[0] for f in frames), 1),
            "max": round(max(f[0] for f in frames), 1), "gpu": 0.0,
            "cpu": round(sum(f[0] for f in shown), 1), "cap": 0.0, "drop": len(frames) - len(shown),
            "h": {"45": len(frames)}}


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return cond()


class Base(unittest.TestCase):
    FAST = {"POLL_S": 0.005, "WRITE_S": 0.02, "DRAIN_S": 0.05}

    def setUp(self):
        self.saved = {k: getattr(framecap, k) for k in list(self.FAST) + ["MAX_BYTES", "_os_write", "_os_open"]}
        for k, v in self.FAST.items():
            setattr(framecap, k, v)
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "frames"
        self.clock = Clock(T0 + 0.5)
        self.sources = []
        self.rows_seen = []

        def factory():
            s = FakeSource()
            self.sources.append(s)
            return s
        factory.name = "pmapi"
        self.factory = factory
        self.cap = framecap.FrameCapture(self.folder, None, self.row, factory, clock=self.clock)

    def tearDown(self):
        for s in self.sources:
            if s.block is not None:
                s.block.set()
        self.cap.stop("service stop")
        for k, v in self.saved.items():
            setattr(framecap, k, v)
        self.tmp.cleanup()

    def row(self, t, frames):
        self.rows_seen.append((t, list(frames), threading.get_ident()))
        return fake_row(t, frames)

    def started(self, head=None):
        self.assertTrue(self.cap.start(4242, head if head is not None else {}))
        self.assertTrue(wait_for(lambda: self.sources and self.sources[0].calls > 0))
        return self.sources[0]

    def lines(self):
        path = self.folder / self.cap.status()["run"]
        return [json.loads(x) for x in path.read_text(encoding="ascii").splitlines()]

    def raw(self):
        return (self.folder / self.cap.status()["run"]).read_bytes()


class TheRunFile(Base):
    def test_invented_frames_give_the_designs_four_kinds_exactly(self):
        head = {"settings": {"SysSpec": "3", "Upscaling": "2", "VSync": None},
                "picture": {"renderer": "Vulkan", "mode": "Borderless", "scale": 0.67},
                "rules": {"gpu": 0.9, "wait": 0.1}, "other": "left out"}
        src = self.started(head)
        self.cap.place("Stanton2_Orison", "Orison", False)
        src.push(frame(T0 + 1.1, 20.0), frame(T0 + 1.6, 30.0, shown=False))
        src.push(frame(T0 + 2.2, 25.0))
        src.push(frame(T0 + 3.0, 10.0))
        self.clock.now = T0 + 9.9
        self.cap.stop("game gone")
        expected = [
            '{"k":"head","v":1,"start":%d,"pid":4242,"source":"pmapi","settings":{"SysSpec":"3",'
            '"Upscaling":"2","VSync":null},"picture":{"renderer":"Vulkan","mode":"Borderless","scale":0.67},'
            '"rules":{"gpu":0.9,"wait":0.1}}' % T0,
            '{"k":"place","t":%d,"code":"Stanton2_Orison","name":"Orison","seat":false}' % T0,
            '{"k":"s","t":%d,"n":2,"ms":50.0,"max":30.0,"gpu":0.0,"cpu":20.0,"cap":0.0,"drop":1,"h":{"45":2}}' % (T0 + 1),
            '{"k":"s","t":%d,"n":1,"ms":25.0,"max":25.0,"gpu":0.0,"cpu":25.0,"cap":0.0,"drop":0,"h":{"45":1}}' % (T0 + 2),
            '{"k":"s","t":%d,"n":1,"ms":10.0,"max":10.0,"gpu":0.0,"cpu":10.0,"cap":0.0,"drop":0,"h":{"45":1}}' % (T0 + 3),
            '{"k":"end","t":%d,"why":"game gone","seconds":3,"frames":4}' % (T0 + 9),
        ]
        self.assertEqual(self.raw().decode("ascii"), "\n".join(expected) + "\n")
        self.assertEqual(self.cap.status()["run"], framecap.run_name(T0))
        self.assertEqual(self.cap.status()["run"], "run-2025-12-12T03-30-05Z.jsonl")
        st = self.cap.status()
        self.assertEqual((st["state"], st["rows"], st["words"], st["since"]), ("idle", 3, "game gone", T0 + 9))

    def test_the_row_maker_gets_five_values_and_seconds_by_their_start_not_their_arrival(self):
        src = self.started()
        src.push(frame(T0 + 3.5), frame(T0 + 1.2), frame(T0 + 2.9), frame(T0 + 1.9))   # one batch, out of order
        self.cap.stop("switched off")
        self.assertEqual([(t, len(f)) for t, f, _ in self.rows_seen], [(T0 + 1, 2), (T0 + 2, 1), (T0 + 3, 1)])
        self.assertTrue(all(len(x) == 5 for _, f, _ in self.rows_seen for x in f))
        self.assertEqual(self.rows_seen[0][1][0], (20.0, 16.0, 4.0, 10.0, True))
        self.assertEqual(self.lines()[-1]["why"], "switched off")

    def test_rows_of_finished_seconds_are_written_while_the_run_goes_on(self):
        src = self.started()
        src.push(frame(T0 + 1.5), frame(T0 + 2.5))
        time.sleep(0.1)
        self.assertEqual(len(self.lines()), 1)                         # second 1 not finished yet
        src.push(frame(T0 + 3.2))                                       # a frame 1 s after second 1 ended
        self.assertTrue(wait_for(lambda: len(self.lines()) == 2))
        self.assertEqual(self.lines()[1]["t"], T0 + 1)
        self.assertEqual(self.cap.status()["state"], "capturing")
        self.assertEqual(self.cap.status()["rows"], 1)

    def test_a_second_ends_by_the_wall_clock_when_frames_stop(self):
        src = self.started()
        src.push(frame(T0 + 1.5))
        time.sleep(0.1)
        self.assertEqual(len(self.lines()), 1)
        self.clock.now = T0 + 2 + framecap.HOLD_S + 0.1
        self.assertTrue(wait_for(lambda: len(self.lines()) == 2))

    def test_a_frame_for_a_second_already_written_is_dropped(self):
        src = self.started()
        src.push(frame(T0 + 1.5), frame(T0 + 3.5))
        self.assertTrue(wait_for(lambda: len(self.lines()) == 2))
        src.push(frame(T0 + 1.7), frame(T0 + 3.6))
        self.cap.stop("game gone")
        rows = [x for x in self.lines() if x["k"] == "s"]
        self.assertEqual([(r["t"], r["n"]) for r in rows], [(T0 + 1, 1), (T0 + 3, 2)])
        self.assertEqual(self.lines()[-1]["frames"], 3)

    def test_frames_that_cannot_be_used_are_dropped(self):
        src = self.started()
        src.push(frame(T0 + 1.5), (T0 + 1.6, 0.0, 0, 0, 0, True), (T0 + 1.7, float("nan"), 0, 0, 0, True),
                 (T0 + 1.8, 5.0, 1.0, float("inf"), 1.0, True), (T0 + 60, 5.0, 1, 1, 1, True), (1, 2), None,
                 (T0 + 1.9, True, 1, 1, 1, True))
        self.cap.stop("game gone")
        self.assertEqual([x["n"] for x in self.lines() if x["k"] == "s"], [1])

    def test_a_second_the_row_maker_refuses_is_left_out_and_the_run_goes_on(self):
        def row(t, frames):
            if t == T0 + 2:
                raise ValueError("frame time is not above 0")
            return fake_row(t, frames)
        self.cap._make_row = row
        src = self.started()
        src.push(frame(T0 + 1.5), frame(T0 + 2.5), frame(T0 + 3.5))
        self.cap.stop("game gone")
        self.assertEqual([x["t"] for x in self.lines() if x["k"] == "s"], [T0 + 1, T0 + 3])
        self.assertEqual(self.lines()[-1]["why"], "game gone")

    def test_a_head_value_that_is_not_json_is_written_as_null(self):
        self.started({"settings": {"a": float("nan")}, "picture": object(), "rules": {"gpu": 0.9}})
        head = self.lines()[0]
        self.assertEqual((head["settings"], head["picture"], head["rules"]), (None, None, {"gpu": 0.9}))

    def test_a_name_in_use_gets_a_number(self):
        self.folder.mkdir(parents=True)
        (self.folder / framecap.run_name(T0)).write_text("not ours")
        self.started()
        self.assertEqual(self.cap.status()["run"], "run-2025-12-12T03-30-05Z-1.jsonl")
        self.assertEqual((self.folder / framecap.run_name(T0)).read_text(), "not ours")

    def test_the_source_is_called_only_from_the_capture_thread(self):
        src = self.started()
        src.push(frame(T0 + 1.5))
        self.cap.place(None, None, None)
        self.cap.stop("game gone")
        self.assertEqual(len(src.threads), 1)
        self.assertNotIn(threading.get_ident(), src.threads)
        self.assertEqual(src.close_thread, next(iter(src.threads)))
        self.assertEqual(src.closed, 1)
        self.assertEqual(src.pid, 4242)


class Places(Base):
    def test_a_place_from_a_second_thread_lands_between_the_right_rows(self):
        src = self.started()
        src.push(*(frame(T0 + s + 0.4) for s in (1, 2, 3)))
        self.assertTrue(wait_for(lambda: len(self.lines()) == 2))      # row 1 written, 2 and 3 open
        self.clock.now = T0 + 4.2
        t = threading.Thread(target=self.cap.place, args=("Stanton1_Lorville", "Lorville", True))
        t.start()
        t.join()
        src.push(*(frame(T0 + s + 0.4) for s in (4, 5, 6)))
        self.cap.stop("game gone")
        kinds = [(x["k"], x["t"]) for x in self.lines()[1:-1]]
        self.assertEqual(kinds, [("s", T0 + 1), ("s", T0 + 2), ("s", T0 + 3), ("place", T0 + 4),
                                 ("s", T0 + 4), ("s", T0 + 5), ("s", T0 + 6)])
        place = self.lines()[4]
        self.assertEqual((place["code"], place["name"], place["seat"]), ("Stanton1_Lorville", "Lorville", True))

    def test_a_place_waits_for_the_rows_before_it_and_keeps_call_order(self):
        src = self.started()
        self.clock.now = T0 + 2.0
        self.cap.place("A", "a", 1)                                     # seat 1 is not a bool: null
        self.cap.place("B", "b", None)
        src.push(frame(T0 + 1.5), frame(T0 + 2.5))
        self.cap.stop("game gone")
        got = [(x["k"], x.get("code"), x["t"]) for x in self.lines()[1:-1]]
        self.assertEqual(got, [("s", None, T0 + 1), ("place", "A", T0 + 2), ("place", "B", T0 + 2), ("s", None, T0 + 2)])
        self.assertIsNone(self.lines()[2]["seat"])

    def test_place_before_start_and_after_the_end_does_nothing(self):
        self.cap.place("X", "x", True)
        self.started()
        self.cap.stop("game gone")
        self.cap.place("Y", "y", True)
        self.assertEqual([x["k"] for x in self.lines()], ["head", "end"])


class Ends(Base):
    def test_the_source_raising_ends_the_run(self):
        src = self.started()
        src.push(frame(T0 + 1.5))
        self.assertTrue(wait_for(lambda: not src.queue))
        src.fail = RuntimeError("pmConsumeFrames gave PM_STATUS_PIPE_ERROR")
        self.assertTrue(wait_for(lambda: self.cap.status()["state"] == "failed"))
        why = "source failed: RuntimeError: pmConsumeFrames gave PM_STATUS_PIPE_ERROR"
        self.assertEqual(self.lines()[-1], {"k": "end", "t": T0, "why": why, "seconds": 1, "frames": 1})
        self.assertEqual(self.cap.status()["words"], why)
        self.assertTrue(wait_for(lambda: src.closed == 1))
        time.sleep(0.05)
        self.assertEqual(len(self.sources), 1)                          # no restart by itself

    def test_an_unavailable_source_ends_the_run_and_says_why(self):
        def factory():
            s = FakeSource()
            s.open_error = framecap.SourceUnavailable("PresentMon is not installed (its SDK was not found)")
            self.sources.append(s)
            return s
        factory.name = "pmapi"
        self.cap._factory = factory
        self.assertTrue(self.cap.start(4242, {}))
        self.assertTrue(wait_for(lambda: self.cap.status()["state"] == "unavailable"))
        self.assertEqual(self.cap.status()["words"], "PresentMon is not installed (its SDK was not found)")
        self.assertEqual(self.lines()[-1]["why"], "source failed: PresentMon is not installed (its SDK was not found)")
        self.assertEqual(self.sources[0].closed, 1)

    def test_a_factory_that_raises_ends_the_run(self):
        def factory():
            raise OSError("no such DLL")
        self.cap._factory = factory
        self.assertTrue(self.cap.start(4242, {}))
        self.assertTrue(wait_for(lambda: self.cap.status()["state"] == "failed"))
        self.assertEqual(self.lines()[-1]["why"], "source failed: OSError: no such DLL")

    def test_three_failed_writes_in_a_row_end_the_run(self):
        src = self.started()
        def broken(fd, data):
            raise OSError("disk gone")
        framecap._os_write = broken
        src.push(frame(T0 + 1.5), frame(T0 + 3.5))
        self.assertTrue(wait_for(lambda: self.cap.status()["state"] == "failed"))
        self.assertEqual(self.cap.status()["words"], "write failed")
        framecap._os_write = os.write
        self.assertEqual([x["k"] for x in self.lines()], ["head"])      # the end line could not be written either

    def test_two_failed_writes_then_one_that_works_lose_and_double_nothing(self):
        src = self.started()
        fails = [2]
        def flaky(fd, data):
            if fails[0]:
                fails[0] -= 1
                raise OSError("busy")
            return os.write(fd, data[:7])                               # short writes too
        framecap._os_write = flaky
        src.push(frame(T0 + 1.5), frame(T0 + 2.5), frame(T0 + 4.5))
        self.assertTrue(wait_for(lambda: self.raw().count(b"\n") == 3))   # rows 1 and 2, on the third try
        self.assertEqual(fails[0], 0)
        self.cap.stop("game gone")
        framecap._os_write = os.write
        self.assertEqual([(x["k"], x["t"]) for x in self.lines()[1:]],
                         [("s", T0 + 1), ("s", T0 + 2), ("s", T0 + 4), ("end", T0)])
        self.assertEqual(self.lines()[-1]["why"], "game gone")

    def test_the_file_reaching_the_size_limit_ends_the_run(self):
        framecap.MAX_BYTES = 900
        src = self.started()
        src.push(*(frame(T0 + 1 + s + 0.5) for s in range(20)))
        self.assertTrue(wait_for(lambda: self.cap.status()["state"] == "failed"))
        data = self.raw()
        self.assertLessEqual(len(data), framecap.MAX_BYTES)
        self.assertEqual(self.lines()[-1]["why"], "size limit")
        self.assertEqual(self.cap.status()["words"], "size limit")
        self.assertEqual(self.lines()[-1]["seconds"], len(self.lines()) - 2)

    def test_the_source_ending_ends_the_run_by_itself(self):
        src = self.started()
        src.push(frame(T0 + 1.5))
        src.ended = True
        self.assertTrue(wait_for(lambda: self.cap.status()["state"] == "idle"))
        self.assertEqual(self.lines()[-1]["why"], "game gone")
        self.cap.stop("game gone")                                      # nothing more
        self.assertEqual(sum(1 for x in self.lines() if x["k"] == "end"), 1)

    def test_stop_returns_within_two_seconds_while_the_source_blocks(self):
        src = self.started()
        src.push(frame(T0 + 1.5), frame(T0 + 2.5))
        self.assertTrue(wait_for(lambda: not src.queue))
        src.block = threading.Event()
        self.assertTrue(src.blocking.wait(2))
        t0 = time.monotonic()
        self.cap.stop("service stop")
        took = time.monotonic() - t0
        self.assertLess(took, 2.0)
        self.assertGreater(took, framecap.STOP_WAIT_S - 0.1)            # it did wait for the thread
        self.assertEqual(self.lines()[-1], {"k": "end", "t": T0, "why": "service stop", "seconds": 2, "frames": 2})
        self.assertEqual(self.cap.status()["state"], "idle")
        self.assertEqual(src.closed, 0)                                 # not from this thread
        src.block.set()
        self.assertTrue(wait_for(lambda: src.closed == 1))
        self.assertNotEqual(src.close_thread, threading.get_ident())
        self.assertEqual(sum(1 for x in self.lines() if x["k"] == "end"), 1)

    def test_stop_twice_or_before_start_does_nothing(self):
        self.cap.stop("service stop")
        self.assertEqual(self.cap.status(), {"state": "idle", "since": None, "run": None, "rows": 0, "words": None})
        self.started()
        self.cap.stop("switched off")
        before = self.raw()
        self.cap.stop("service stop")
        self.assertEqual(self.raw(), before)
        self.assertEqual(self.lines()[-1]["why"], "switched off")

    def test_one_run_at_a_time_and_a_new_run_after_the_end(self):
        self.started()
        self.assertFalse(self.cap.start(4243, {}))
        self.assertEqual(self.cap.status()["state"], "capturing")
        self.cap.stop("game gone")
        self.clock.now = T0 + 100
        self.assertTrue(self.cap.start(4243, {}))
        self.assertEqual(self.cap.status()["run"], framecap.run_name(T0 + 100))
        self.assertEqual(self.cap.status()["since"], T0 + 100)
        self.assertFalse(self.cap.start(True, {}))
        self.assertFalse(self.cap.start(0, {}))

    def test_a_folder_that_cannot_be_made_fails_the_start(self):
        Path(self.tmp.name, "frames").write_text("a file in the folder's place")
        self.assertFalse(self.cap.start(4242, {}))
        st = self.cap.status()
        self.assertEqual(st["state"], "failed")
        self.assertIn("the run file could not be made", st["words"])


class Sweep(Base):
    def test_the_sweep_keeps_200_and_30_days_and_touches_nothing_else(self):
        self.folder.mkdir(parents=True)
        day = 86400
        names = []
        for i in range(205):                                            # i days old, the 31st on older
            name = framecap.run_name(T0 - i * day - 10)
            (self.folder / name).write_text("{}\n")
            os.utime(self.folder / name, (T0 - i * day - 10, T0 - i * day - 10))
            names.append(name)
        others = ["readings.jsonl", "notes.txt", "run-a.jsonl.bak", "Run-b.jsonl", "xrun-c.jsonl"]
        for name in others:
            (self.folder / name).write_text("keep")
            os.utime(self.folder / name, (0, 0))
        (self.folder / "run-dir.jsonl").mkdir()
        os.utime(self.folder / "run-dir.jsonl", (0, 0))
        self.started()
        self.cap.stop("game gone")
        left = sorted(p.name for p in self.folder.iterdir())
        runs = [n for n in left if n.startswith("run-") and n.endswith(".jsonl") and (self.folder / n).is_file()]
        self.assertEqual(sorted(runs), sorted([framecap.run_name(T0)] + names[:30]))   # 31 days and more removed
        for name in others + ["run-dir.jsonl"]:
            self.assertIn(name, left)

    def test_the_sweep_keeps_the_200_newest(self):
        self.folder.mkdir(parents=True)
        names = []
        for i in range(210):
            name = framecap.run_name(T0 - 1000 - i * 60)
            (self.folder / name).write_text("{}\n")
            os.utime(self.folder / name, (T0 - 1000 - i * 60,) * 2)
            names.append(name)
        (self.folder / "notes.txt").write_text("keep")
        self.started()
        self.cap.stop("game gone")
        runs = sorted(p.name for p in self.folder.iterdir() if framecap.is_run_name(p.name))
        self.assertEqual(len(runs), framecap.KEEP)
        self.assertEqual(runs, sorted([framecap.run_name(T0)] + names[:framecap.KEEP - 1]))
        self.assertTrue((self.folder / "notes.txt").exists())


class Recent(Base):
    """`recent()` (T658 stage S1, R9): the open run's rows from memory; the run file as it was."""

    def test_r9_recent_read_all_through_a_run_leaves_the_run_file_byte_for_byte(self):
        # The same frames as test_invented_frames_give_the_designs_four_kinds_exactly, whose expected
        # bytes were pinned before recent() existed; here a second thread reads recent() all the while.
        seen, done = [], threading.Event()

        def reader():
            while not done.is_set():
                seen.append(self.cap.recent())
                time.sleep(0.001)
        self.assertEqual(self.cap.recent(), [])
        head = {"settings": {"SysSpec": "3", "Upscaling": "2", "VSync": None},
                "picture": {"renderer": "Vulkan", "mode": "Borderless", "scale": 0.67},
                "rules": {"gpu": 0.9, "wait": 0.1}, "other": "left out"}
        th = threading.Thread(target=reader)
        th.start()
        try:
            src = self.started(head)
            self.cap.place("Stanton2_Orison", "Orison", False)
            src.push(frame(T0 + 1.1, 20.0), frame(T0 + 1.6, 30.0, shown=False))
            src.push(frame(T0 + 2.2, 25.0))
            src.push(frame(T0 + 3.0, 10.0))
            self.assertTrue(wait_for(lambda: len(self.cap.recent()) == 1))      # T0 + 1 is finished
            self.assertEqual(self.cap.recent(), [fake_row(T0 + 1, [f[1:] for f in (frame(T0 + 1.1, 20.0),
                                                                                    frame(T0 + 1.6, 30.0, shown=False))])])
            self.clock.now = T0 + 9.9
            self.cap.stop("game gone")
        finally:
            done.set()
            th.join()
        expected = [
            '{"k":"head","v":1,"start":%d,"pid":4242,"source":"pmapi","settings":{"SysSpec":"3",'
            '"Upscaling":"2","VSync":null},"picture":{"renderer":"Vulkan","mode":"Borderless","scale":0.67},'
            '"rules":{"gpu":0.9,"wait":0.1}}' % T0,
            '{"k":"place","t":%d,"code":"Stanton2_Orison","name":"Orison","seat":false}' % T0,
            '{"k":"s","t":%d,"n":2,"ms":50.0,"max":30.0,"gpu":0.0,"cpu":20.0,"cap":0.0,"drop":1,"h":{"45":2}}' % (T0 + 1),
            '{"k":"s","t":%d,"n":1,"ms":25.0,"max":25.0,"gpu":0.0,"cpu":25.0,"cap":0.0,"drop":0,"h":{"45":1}}' % (T0 + 2),
            '{"k":"s","t":%d,"n":1,"ms":10.0,"max":10.0,"gpu":0.0,"cpu":10.0,"cap":0.0,"drop":0,"h":{"45":1}}' % (T0 + 3),
            '{"k":"end","t":%d,"why":"game gone","seconds":3,"frames":4}' % (T0 + 9),
        ]
        self.assertEqual(self.raw().decode("ascii"), "\n".join(expected) + "\n")
        self.assertEqual(self.cap.status()["rows"], 3)
        self.assertEqual(self.cap.recent(), [])              # after the end
        self.assertTrue(any(seen))
        for got in seen:                                     # oldest first, each a prefix of the run's rows
            self.assertEqual([r["t"] for r in got], [T0 + 1, T0 + 2, T0 + 3][:len(got)])

    def test_r9_recent_holds_the_newest_300_newest_last_and_a_new_run_starts_empty(self):
        src = self.started()
        self.clock.now = T0 + 401                            # no frame is ahead of the wall clock
        for i in range(305):
            src.push(frame(T0 + 1 + i + 0.5))
        src.push(frame(T0 + 400.5))
        self.assertTrue(wait_for(lambda: self.cap.status()["rows"] == 305))
        got = self.cap.recent()
        self.assertEqual(len(got), framecap.RECENT_ROWS)
        self.assertEqual(framecap.RECENT_ROWS, 300)
        self.assertEqual([r["t"] for r in got], list(range(T0 + 6, T0 + 306)))
        got.clear()                                          # a copy: the ring is not touched
        self.assertEqual(len(self.cap.recent()), 300)
        self.cap.stop("game gone")
        self.assertEqual(self.cap.recent(), [])
        self.assertTrue(self.cap.start(4243, {}))
        self.assertEqual(self.cap.recent(), [])

    def test_r9_a_run_that_ends_by_itself_leaves_recent_empty(self):
        src = self.started()
        src.push(frame(T0 + 1.5), frame(T0 + 3.5))
        self.assertTrue(wait_for(lambda: len(self.cap.recent()) == 1))
        src.ended = True
        self.assertTrue(wait_for(lambda: self.cap.status()["state"] == "idle"))
        self.assertEqual(self.cap.recent(), [])


class WithTheRealRowMaker(Base):
    """The capture with `frames.second_row` (F1), as the service passes it: the tuples fit its fixed
    signature, and the rows are its rows. framecap.py itself does not import frames.py."""

    def test_the_rows_are_second_rows_own(self):
        try:
            import functools
            from scdash import frames
        except ImportError:
            self.skipTest("scdash/frames.py is not in this tree")
        self.cap._make_row = functools.partial(frames.second_row, refresh_ms=1000 / 120)
        src = self.started()
        one = [frame(T0 + 1 + i / 120, 1000 / 120) for i in range(6)]
        two = [frame(T0 + 2 + i / 50, 20.0, shown=i > 0) for i in range(6)]
        src.push(*one, *two)
        self.cap.stop("game gone")
        rows = [x for x in self.lines() if x["k"] == "s"]
        want = [frames.second_row(T0 + 1, [f[1:] for f in one], refresh_ms=1000 / 120),
                frames.second_row(T0 + 2, [f[1:] for f in two], refresh_ms=1000 / 120)]
        self.assertEqual(rows, want)
        self.assertEqual((rows[0]["cap"], rows[1]["drop"]), (50.0, 1))
        self.assertTrue(all(frames.row_ok(r) for r in rows))
        self.assertEqual(frames.places(frames.read_run(self.folder / self.cap.status()["run"])), [])


class PresentMonPart(unittest.TestCase):
    """PmApiSource's pure part and its words; nothing here loads the SDK."""

    def blob(self, qpc, frame, busy, wait, gpu, shown):
        return struct.pack("<Q5d", qpc, frame, busy, wait, gpu, shown)

    def test_blobs_are_decoded_at_their_offsets(self):
        offsets = [0, 8, 16, 24, 32, 40]
        buf = b"".join([self.blob(10_000_000, 0.2, 0.1, 0.1, 0.1, float("nan")),     # partial first row
                        self.blob(20_000_000, 16.6, 10.0, 6.6, 12.0, 16.7),
                        self.blob(30_000_000, float("nan"), 1, 1, 1, 1),
                        self.blob(40_000_000, 16.6, 10.0, 6.6, float("nan"), 1),
                        self.blob(50_000_000, 0.0, 0, 0, 0, 1),
                        self.blob(60_000_000, 8.3, 8.0, 0.3, 4.0, float("nan"))])
        got, skipped = framecap.decode_frames(buf, 6, 48, offsets, lambda q: 1000.0 + q / 1e7, skip=1)
        self.assertEqual(got, [(1002.0, 16.6, 10.0, 6.6, 12.0, True), (1006.0, 8.3, 8.0, 0.3, 4.0, False)])
        self.assertEqual(dict(skipped), {"first rows": 1, "bad numbers": 3})

    def test_offsets_other_than_packed_are_followed(self):
        buf = bytearray(64)
        offsets = [40, 0, 8, 16, 24, 32]
        struct.pack_into("<Q", buf, 40, 7)
        struct.pack_into("<5d", buf, 0, 5.0, 4.0, 1.0, 2.0, 3.0)
        got, _ = framecap.decode_frames(bytes(buf), 1, 64, offsets, float)
        self.assertEqual(got, [(7.0, 5.0, 4.0, 1.0, 2.0, True)])

    def test_the_layout_of_the_query_element_is_the_headers(self):
        if os.name != "nt":
            self.skipTest("ctypes structures are checked on Windows")
        E = framecap._structs()["ELEMENT"]
        import ctypes
        self.assertEqual(ctypes.sizeof(E), 32)
        self.assertEqual([getattr(E, f).offset for f in ("metric", "stat", "deviceId", "arrayIndex",
                                                         "dataOffset", "dataSize")], [0, 4, 8, 12, 16, 24])

    def test_missing_sdk_and_missing_service_are_said(self):
        if os.name != "nt":
            with self.assertRaises(framecap.SourceUnavailable):
                framecap.PmApiSource().open(1)
            return
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(framecap.SourceUnavailable) as e:
                framecap.PmApiSource(sdk_dir=tmp).open(1)
            self.assertEqual(str(e.exception), "PresentMon is not installed (its SDK was not found)")
            Path(tmp, framecap.LOADER_NAME).write_bytes(b"not a DLL")
            with self.assertRaises(framecap.SourceUnavailable) as e:
                framecap.PmApiSource(sdk_dir=tmp, service="NoSuchServiceT622").open(1)
            self.assertEqual(str(e.exception), "PresentMon's service is not installed")
        self.assertEqual(framecap.service_state("NoSuchServiceT622"), "missing")

    def test_close_before_open_does_nothing(self):
        s = framecap.PmApiSource()
        s.close()
        s.close()
        self.assertEqual(framecap.PmApiSource.name, "pmapi")


class Table:
    """A stand-in process table: `rows` as `winutil.process_table` gives them, counted; `fail` raises."""

    def __init__(self, rows):
        self.rows, self.calls, self.fail = list(rows), 0, False

    def __call__(self):
        self.calls += 1
        if self.fail:
            raise OSError("table unreadable")
        return list(self.rows)


class TheExitWatch(unittest.TestCase):
    """T624: the followed process's exit is read from the process table (no handle is opened, SV-6),
    at most once every EXIT_CHECK_S; PmApiSource ends the run EXIT_DRAIN_S after the look that found it
    gone, once a read brings no frames."""

    def watch(self, rows, every=1.0):
        mono, table = Clock(100.0), Table(rows)
        return framecap.ProcessWatch(42, table=table, mono=mono, every=every), mono, table

    def test_the_first_look_is_at_once_and_a_process_already_gone_is_seen(self):
        w, mono, table = self.watch([(7, "a.exe", 1.0)])
        self.assertEqual(table.calls, 1)
        self.assertTrue(w.gone())
        self.assertEqual(w.gone_at, 100.0)
        self.assertEqual(table.calls, 1, "no look after it is found gone")

    def test_looks_are_once_a_second_and_the_exit_is_the_first_look_without_it(self):
        w, mono, table = self.watch([(42, "game.exe", 5.0)])
        for t in (100.25, 100.5, 100.75):
            mono.now = t
            self.assertFalse(w.gone())
        self.assertEqual(table.calls, 1, "no look before EXIT_CHECK_S")
        mono.now = 101.0
        self.assertFalse(w.gone())
        self.assertEqual(table.calls, 2)
        table.rows = [(7, "a.exe", 1.0)]
        mono.now = 101.5
        self.assertFalse(w.gone(), "not looked at yet")
        mono.now = 102.0
        self.assertTrue(w.gone())
        self.assertEqual((w.gone_at, table.calls), (102.0, 3))
        self.assertEqual(framecap.EXIT_CHECK_S, 1.0)

    def test_the_id_given_to_a_new_process_is_an_exit(self):
        w, mono, table = self.watch([(42, "game.exe", 5.0)])
        table.rows = [(42, "other.exe", 9.0)]
        mono.now = 101.0
        self.assertTrue(w.gone())

    def test_a_look_that_fails_says_nothing(self):
        w, mono, table = self.watch([(42, "game.exe", 5.0)])
        table.fail = True
        for t in (101.0, 102.0, 103.0):
            mono.now = t
            self.assertFalse(w.gone())
        self.assertEqual(w.failed_looks, 3)
        table.fail, table.rows = False, []
        mono.now = 104.0
        self.assertTrue(w.gone())

    def test_a_first_look_that_fails_takes_the_creation_time_at_the_next(self):
        mono, table = Clock(100.0), Table([(42, "game.exe", 5.0)])
        table.fail = True
        w = framecap.ProcessWatch(42, table=table, mono=mono, every=1.0)
        table.fail = False
        mono.now = 101.0
        self.assertFalse(w.gone())
        table.rows = [(42, "game.exe", 6.0)]
        mono.now = 102.0
        self.assertTrue(w.gone())

    def test_the_source_drains_then_ends(self):
        mono, table = Clock(100.0), Table([(42, "game.exe", 5.0)])
        s = framecap.PmApiSource(mono=mono, table=table)
        self.assertFalse(s.ended(False), "nothing followed yet")
        s._watch = framecap.ProcessWatch(42, table=table, mono=mono)
        self.assertFalse(s.ended(False))
        table.rows = []
        mono.now = 101.0
        self.assertFalse(s.ended(False), "found gone now: the drain starts")
        self.assertEqual(s._watch.gone_at, 101.0)
        mono.now = 102.4
        self.assertFalse(s.ended(False))
        mono.now = 101.0 + framecap.PmApiSource.EXIT_DRAIN_S
        self.assertFalse(s.ended(True), "frames still coming")
        self.assertTrue(s.ended(False))
        self.assertEqual(framecap.PmApiSource.EXIT_DRAIN_S, 1.5)

    def test_the_default_table_is_winutils_and_this_process_is_in_it(self):
        w = framecap.ProcessWatch(os.getpid())
        self.assertFalse(w.gone())
        self.assertEqual(w.failed_looks, 0)
        self.assertTrue(framecap.ProcessWatch(0x7FFFFFF0).gone(), "an id no process has")

    def test_the_module_opens_no_process(self):
        """SV-6 by the text: no call that opens or waits on another process is named in framecap.py
        (NothingEndsAProcess scans every module for `OpenProcess`; this names the rest)."""
        text = Path(framecap.__file__).read_text(encoding="utf-8")
        for word in ("OpenProcess", "NtOpenProcess", "OpenThread", "DuplicateHandle", "WaitForSingleObject",
                     "WaitForMultipleObjects", "GetExitCodeProcess", "open_to_wait", "SYNCHRONIZE"):
            self.assertNotIn(word, text)


# ---------------------------------------------------------------------------- GPU memory (T684)


class MemSource(FakeSource):
    """A fake source that also has `memory_samples()`: `mem` is handed over at the next call; `mem_fail`
    makes the call raise."""

    def __init__(self):
        super().__init__()
        self.mem = collections.deque()
        self.mem_fail = None
        self.mem_calls = 0
        self.mem_threads = set()

    def memory_samples(self):
        self.mem_calls += 1
        self.mem_threads.add(threading.get_ident())
        if self.mem_fail is not None:
            raise self.mem_fail
        out = list(self.mem)
        self.mem.clear()
        return out

    def memory_words(self):
        return "invented words"


class MemBase(Base):
    def setUp(self):
        super().setUp()

        def factory():
            s = MemSource()
            s.mem_fail = getattr(self, "mem_fail", None)
            self.sources.append(s)
            return s
        factory.name = "pmapi"
        self.cap._factory = factory
        self.log = logging.getLogger("test_framecap.T684")
        self.cap._log = self.log


class GpuMemoryLines(MemBase):
    def test_one_vram_line_a_sample_written_before_the_row_of_its_second(self):
        src = self.started()
        self.cap.place("Stanton4_NewBabbage", "New Babbage", False)
        src.mem.extend([(T0, 8000, 10240), (T0 + 1, 8100, 10240), (T0 + 2, 9800, 10240), (T0 + 3, 9801, 10240)])
        src.push(frame(T0 + 1.1, 20.0), frame(T0 + 2.2, 25.0), frame(T0 + 3.0, 10.0))
        self.clock.now = T0 + 9.9
        self.cap.stop("game gone")
        got = [(x["k"], x["t"]) for x in self.lines()[1:-1]]
        self.assertEqual(got, [("place", T0), ("vram", T0), ("vram", T0 + 1), ("s", T0 + 1), ("vram", T0 + 2),
                               ("s", T0 + 2), ("vram", T0 + 3), ("s", T0 + 3)])
        self.assertIn(b'\n{"k":"vram","t":%d,"used":9800,"total":10240}\n' % (T0 + 2), self.raw())
        self.assertEqual(self.lines()[-1]["seconds"], 3)               # vram lines are not rows
        self.assertEqual(src.mem_threads, src.threads - {threading.get_ident()})

    def test_samples_that_cannot_be_used_are_dropped_and_counted(self):
        src = self.started()
        src.mem.extend([(T0 + 1, 8000, 10240), (T0 + 1, 8001, 10240), (T0, 1, 2), (T0 + 2, -1, 10240),
                        (T0 + 3, 8000, 0), (T0 + 4, True, 10240), (T0 + 5.0, 1, 2), (T0 + 6, 1), None,
                        (T0 + 7, 8200, 10240)])
        src.push(frame(T0 + 1.5), frame(T0 + 7.5))
        with self.assertLogs(self.log, "WARNING") as said:
            self.cap.stop("game gone")
        self.assertEqual([x["t"] for x in self.lines() if x["k"] == "vram"], [T0 + 1, T0 + 7])
        self.assertTrue(any("8 GPU memory samples were not usable" in m for m in said.output))

    def test_a_call_that_raises_is_said_once_and_the_run_goes_on_without_it(self):
        self.mem_fail = OSError("invented")
        with self.assertLogs(self.log, "WARNING") as said:
            src = self.started()
            src.push(frame(T0 + 1.5), frame(T0 + 2.5))
            time.sleep(0.1)
            self.cap.stop("game gone")
        self.assertEqual(src.mem_calls, 1)
        self.assertEqual([x["k"] for x in self.lines()], ["head", "s", "s", "end"])
        self.assertEqual(sum("GPU memory samples could not be read" in m for m in said.output), 1)
        self.assertTrue(any("no GPU memory was recorded (invented words)" in m for m in said.output))

    def test_a_source_without_the_call_writes_no_vram_line_and_says_nothing_of_it(self):
        self.cap._factory = self.factory                                # FakeSource: no memory_samples
        self.cap._log = self.log
        src = self.started()
        src.push(frame(T0 + 1.5))
        with self.assertLogs(self.log, "WARNING") as said:
            self.cap.stop("game gone")
        self.assertEqual([x["k"] for x in self.lines()], ["head", "s", "end"])
        self.assertFalse(any("GPU memory" in m for m in said.output))


class Reader:
    """A stand-in for the NVML reader: `values` are what `memory()` gives in turn (an exception is
    raised), `block` makes `memory()` wait on an event."""

    def __init__(self, values=(), block=None):
        self.values = collections.deque(values)
        self.block = block
        self.calls = self.shutdowns = 0

    def memory(self):
        self.calls += 1
        if self.block is not None:
            self.block.wait(30)
        v = self.values.popleft() if self.values else (8 << 30, 10 << 30)
        if isinstance(v, Exception):
            raise v
        return v

    def shutdown(self):
        self.shutdowns += 1


class Sampler(unittest.TestCase):
    def setUp(self):
        self.clock, self.mono = Clock(T0 + 0.06), Clock(100.0)
        self.readers = []

    def sampler(self, make=None):
        def factory():
            r = make() if make is not None else Reader()
            self.readers.append(r)
            return r
        return framecap.MemorySampler(factory, clock=self.clock, mono=self.mono)

    def test_one_sample_a_wall_second_in_whole_mib(self):
        s = self.sampler(lambda: Reader([(9800 << 20, 10 << 30), ((9800 << 20) + 400_000, 10 << 30)]))
        s.sample_once()
        s.sample_once()                                                 # the same second: no second read
        self.clock.now = T0 + 1.07
        s.sample_once()
        self.assertEqual(s.take(), [(T0, 9800, 10240), (T0 + 1, 9800, 10240)])
        self.assertEqual(s.take(), [])
        self.assertEqual((len(self.readers), self.readers[0].calls, s.words), (1, 2, None))

    def test_a_reader_that_cannot_be_had_is_tried_again_a_minute_later(self):
        tries = []

        def make():
            tries.append(1)
            if len(tries) == 1:
                raise OSError("nvml.dll could not be loaded")
            return Reader()
        s = self.sampler(make)
        s.sample_once()
        self.assertIn("could not be had (OSError: nvml.dll could not be loaded)", s.words)
        for i in range(1, 5):
            self.clock.now, self.mono.now = T0 + i + 0.05, 100.0 + i
            s.sample_once()
        self.assertEqual((len(tries), s.take()), (1, []))
        self.clock.now, self.mono.now = T0 + 61.05, 100.0 + framecap.MEM_RETRY_S
        s.sample_once()
        self.assertEqual((len(tries), s.take(), s.words), (2, [(T0 + 61, 8192, 10240)], None))

    def test_reads_that_give_nothing_let_the_reader_go_and_it_is_made_again_later(self):
        bad = [None, (1, 0), RuntimeError("driver gone"), (True, 5), (8 << 30, 10 << 30)]
        s = self.sampler(lambda: Reader(bad if not self.readers else []))
        for i in range(framecap.MEM_FAILS):
            self.clock.now = T0 + i + 0.05
            s.sample_once()
        self.assertEqual(self.readers[0].shutdowns, 1)
        self.assertIn("gave nothing 3 times in a row", s.words)
        self.clock.now, self.mono.now = T0 + 70.05, 100.0 + framecap.MEM_RETRY_S
        s.sample_once()
        self.assertEqual((len(self.readers), s.take()), (2, [(T0 + 70, 8192, 10240)]))

    def test_the_default_reader_is_the_stats_panels_nvml_and_nothing_is_read_before_the_thread(self):
        self.assertIs(framecap.MemorySampler()._factory, framecap.nvml_memory)
        self.assertEqual(framecap.MemorySampler().words, "no sample taken yet")

    def test_the_thread_samples_and_close_never_waits_for_a_call_in_hand(self):
        s = framecap.MemorySampler(lambda: self.readers.append(Reader()) or self.readers[-1])
        s.start()
        self.assertTrue(wait_for(lambda: s._samples, 3.0))
        s.close()
        self.assertTrue(s.join(3.0))
        self.assertEqual(self.readers[0].shutdowns, 1)
        gate = threading.Event()
        stuck = framecap.MemorySampler(lambda: self.readers.append(Reader(block=gate)) or self.readers[-1])
        stuck.start()
        self.assertTrue(wait_for(lambda: len(self.readers) == 2 and self.readers[1].calls == 1, 3.0))
        t0 = time.monotonic()
        stuck.close()
        self.assertLess(time.monotonic() - t0, 0.05)
        self.assertEqual(self.readers[1].shutdowns, 0)                  # not let go under a call in hand
        gate.set()
        self.assertTrue(stuck.join(3.0))
        self.assertEqual(self.readers[1].shutdowns, 1)


class PmApiSourceMemory(unittest.TestCase):
    """PmApiSource's GPU memory calls, with its sampler set by hand (`open` needs PresentMon)."""

    def test_samples_are_handed_over_and_close_ends_the_sampler(self):
        clock = Clock(T0 + 0.05)
        s = framecap.PmApiSource(memory=Reader)
        self.assertEqual((s.memory_samples(), s.memory_words()), ([], "the frame source was not opened"))
        s._mem = framecap.MemorySampler(Reader, clock=clock)
        s._mem.sample_once()
        self.assertEqual(s.memory_samples(), [(T0, 8192, 10240)])
        mem = s._mem
        s.close()
        self.assertTrue(mem._stop.is_set())
        self.assertEqual((s.memory_samples(), s.memory_words()), ([], "the frame source was closed"))


class GpuMemoryEndToEnd(MemBase):
    """A synthetic run through the capture and the real row maker, read back by `frames compare`: the
    readout's figures are pinned, and they go when the `vram` lines go."""

    def test_the_capture_records_one_sample_a_second_and_frames_compare_reads_them(self):
        from scdash import frames
        self.cap._make_row = frames.second_row
        src = self.started({"settings": {"SysSpec": "2"}})
        self.cap.place(None, None, False)
        for s in range(1, 101):
            src.mem.append((T0 + s, 9000 if s <= 80 else 9800, 10240))
            src.push(*[frame(T0 + s + i * 0.02, 300.0 if (s, i) == (90, 0) else 20.0) for i in range(50)])
        self.clock.now = T0 + 120.5
        self.cap.stop("game gone")
        lines = self.lines()
        self.assertEqual(sum(x["k"] == "vram" for x in lines), 100)
        self.assertEqual(sum(x["k"] == "s" for x in lines), 100)
        res, _ = frames.grouped(self.folder, ships={}, acts={})
        text = frames.render_groups(res)
        self.assertIn("GPU memory, after: one sample a second; the card's total 10.00 GB, near full at 95 % of it "
                      "(9.50 GB) or more", text)
        self.assertRegex(text, r"\n  on foot +100 s +9\.57 +8\.79 +20 s \(20 %\) +1 of 1\n")
        path = self.folder / self.cap.status()["run"]
        path.write_bytes(b"".join(x for x in path.read_bytes().splitlines(True) if b'"k":"vram"' not in x))
        res, _ = frames.grouped(self.folder, ships={}, acts={})
        text = frames.render_groups(res)
        self.assertIn("GPU memory: no samples in these runs", text)
        self.assertNotIn("9.57", text)


if __name__ == "__main__":
    unittest.main()
