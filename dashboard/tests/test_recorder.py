"""The session recorder's writer (scdash/recorder.py, stage R1 of T220's design) and its setting
(config.record_setting). Every test uses a temporary data folder; nothing here reads a device, the
game or the live data folder. The names of the classes follow the brief's "done when" list: the
lines (3), the folder (4), the bounds (5), the privacy (6), the threads (2, 7), the setting (8)."""
import json
import os
import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
from scdash import config, recorder
from scdash.recorder import Recorder

WALL = 1796336479.123                    # 2026-12-03 22:21:19.123 UTC
WALL_MS = 1796336479123
MONO = 5_000_000_000
NAME = "run-2026-12-03T22-21-19-123Z.jsonl"
CANARY = "CANARY"


class Log:
    """A logger that keeps what it is told."""

    def __init__(self):
        self.lines = []
        self._lock = threading.Lock()

    def _add(self, level, msg, *args):
        with self._lock:
            self.lines.append((level, msg % args if args else msg))

    def debug(self, msg, *args):
        self._add("DEBUG", msg, *args)

    def info(self, msg, *args):
        self._add("INFO", msg, *args)

    def warning(self, msg, *args):
        self._add("WARNING", msg, *args)

    def error(self, msg, *args):
        self._add("ERROR", msg, *args)

    def count(self, piece):
        with self._lock:
            return sum(1 for _, m in self.lines if piece in m)


class Clock:
    """A wall clock and a monotonic clock that only the test moves."""

    def __init__(self, wall=WALL, mono=MONO):
        self.wall, self.mono = wall, mono

    def time(self):
        return self.wall

    def mono_ns(self):
        return self.mono


def wait_until(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def read_lines(path):
    return [json.loads(x) for x in Path(path).read_bytes().split(b"\n") if x]


def junction(target, link):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


class Case(unittest.TestCase):
    def setUp(self):
        td = lib.TempDir()
        self.root = td.__enter__()
        self.addCleanup(td.__exit__, None, None, None)
        self.data = self.root / "data"
        self.data.mkdir()
        self.folder = self.data / "record"
        p = mock.patch.object(recorder, "RECORD_WRITE_SECONDS", 0.02)
        p.start()
        self.addCleanup(p.stop)
        self.log = Log()
        self.clock = Clock()

    def make(self, real_clock=False):
        if real_clock:
            r = Recorder(self.data, self.log)
        else:
            r = Recorder(self.data, self.log, clock=self.clock.time, mono_ns=self.clock.mono_ns)
        self.addCleanup(self.finish, r)
        return r

    def finish(self, r):
        r.stop()
        self.assertTrue(r.join(10), "the writer did not end")

    def done(self, r):
        """Close, stop and join: every line on disk."""
        r.close("test over")
        self.finish(r)

    def names(self):
        if not self.folder.is_dir():
            return []
        return sorted((n for n in os.listdir(self.folder) if recorder.name_key(n) is not None), key=recorder.name_key)

    def lines(self, name=NAME):
        return read_lines(self.folder / name)

    def at(self, ms):
        return MONO + ms * 1_000_000


# ---------------------------------------------------------------------------- 3: the lines

class TheLines(Case):
    def test_the_name_head_and_end(self):
        r = self.make()
        r.open("game appeared", {"rig": "on", "tel": "on"})
        self.done(r)
        self.assertEqual(recorder.recording_name(WALL_MS), NAME)
        self.assertEqual(self.names(), [NAME])
        lines = self.lines()
        tz = recorder.utc_offset(WALL_MS)
        self.assertRegex(tz, r"^[+-]\d\d:\d\d$")
        self.assertEqual(lines[0], {"t": WALL_MS, "m": 0, "k": "head", "v": 1, "why": "game appeared",
                                    "rig": "on", "tel": "on", "tz": tz})
        size_before_end = len(b"".join(x + b"\n" for x in (self.folder / NAME).read_bytes().split(b"\n")[:1]))
        self.assertEqual(lines[1], {"t": WALL_MS, "m": 0, "k": "end", "why": "test over", "lines": 1,
                                    "bytes": size_before_end, "dropped": 0})
        self.assertEqual(len(lines), 2)
        self.assertTrue((self.folder / NAME).read_bytes().endswith(b"\n"))

    def test_every_kind_as_the_design_writes_it(self):
        """DESIGN §4.2's example lines (its values), each given to emit() with its m: t is the
        anchor's wall time plus m."""
        kinds = [
            ("log", 1879, {"what": "session", "first": "2026-12-03T15:41:20.512Z", "change": 13220821}),
            ("found", 6077, {"d": "MTQ"}),
            ("held", 6577, {"d": "MTQ", "b": [17, 22, 26, 28, 30, 43, 49]}),
            ("btn", 54289, {"d": "MTQ", "b": 18, "v": 1, "seq": 42, "fg": "game", "est": 1, "gap": 0}),
            ("btn", 54467, {"d": "MTQ", "b": 18, "v": 0, "seq": 43, "fg": "game", "est": 1, "gap": 0}),
            ("rule", 54517, {"seq": 42, "take": "in", "op": ["SCN", "MSL"], "master": "SCM"}),
            ("reset", 54527, {"why": "seat"}),
            ("axis", 70977, {"d": "MTQ", "a": "RY", "s": 1, "fg": "game"}),
            ("axis", 73177, {"d": "MTQ", "a": "RY", "s": 0, "pos": 0.43}),
            ("rigstat", 80877, {"d": "AB6", "polls": 200, "full": 198, "reports": 6400, "maxgap": 31, "p95": 61}),
            ("mute", 81877, {"d": "AB6", "b": 58, "s": 1}),
            ("mute", 100877, {"d": "AB6", "b": 58, "s": 0, "n": 2210}),
            ("drop", 101000, {"d": "AB6", "n": 7, "why": "rate"}),
            ("lost", 101500, {"d": "AB6"}),
            ("svc", 120877, {"what": "window opened"}),
            ("svc", 130877, {"what": "keys", "n": 12, "non_ascii": 2, "astral": 1}),
            ("master", 131000, {"seq": 50, "from": "SCM", "to": "NAV"}),
        ]
        r = self.make()
        r.open("game appeared", {})
        for kind, m, fields in kinds:
            r.emit(kind, self.at(m), dict(fields))
        self.done(r)
        lines = self.lines()
        body = lines[1:-1]
        self.assertEqual(len(body), len(kinds))
        for line, (kind, m, fields) in zip(body, kinds):
            want = {"t": WALL_MS + m, "m": m, "k": kind}
            want.update(fields)
            self.assertEqual(line, want, kind)
            self.assertEqual(list(line)[:3], ["t", "m", "k"])
        self.assertEqual(lines[-1]["k"], "end")
        self.assertEqual(lines[-1]["dropped"], 7, "a rate drop's count is the recording's")
        self.assertEqual(r.status()["errors"], 0)

    def test_a_sync_with_a_wall_step_rebases_the_lines_after_it(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("svc", self.at(1000), {"what": "before"})
        self.assertTrue(wait_until(lambda: r.status()["lines"] >= 2))
        self.clock.wall += 61.0 + 3600.0                          # a minute and a second later, and the
        self.clock.mono += 61 * 1_000_000_000                     # PC's clock set an hour ahead
        self.assertTrue(wait_until(lambda: any(x["k"] == "sync" for x in self.lines())), "no sync line")
        r.emit("svc", self.clock.mono + 1_000_000_000, {"what": "after"})
        self.done(r)
        lines = self.lines()
        before = next(x for x in lines if x.get("what") == "before")
        sync = next(x for x in lines if x["k"] == "sync")
        after = next(x for x in lines if x.get("what") == "after")
        self.assertEqual(before, {"t": WALL_MS + 1000, "m": 1000, "k": "svc", "what": "before"})
        self.assertEqual(sync, {"t": WALL_MS + 61000 + 3600000, "m": 61000, "k": "sync"})
        self.assertEqual(after["m"], 62000)
        self.assertEqual(after["t"], sync["t"] + 1000, "the line after the sync takes its wall time")
        self.assertLess(lines.index(before), lines.index(sync))
        self.assertLess(lines.index(sync), lines.index(after))

    def test_one_sync_a_minute_and_none_before(self):
        r = self.make()
        r.open("game appeared", {})
        self.clock.mono += 59 * 1_000_000_000
        time.sleep(0.2)                                           # ten beats
        self.clock.mono += 2 * 1_000_000_000
        self.assertTrue(wait_until(lambda: any(x["k"] == "sync" for x in self.lines())))
        time.sleep(0.2)
        self.done(r)
        self.assertEqual(sum(1 for x in self.lines() if x["k"] == "sync"), 1)

    def test_tel_lines_hold_what_changed_and_a_keyframe(self):
        r = self.make()
        r.open("game appeared", {})
        base = {"locomotion": "SEATED", "crew_role": "PILOT", "in_vehicle": True, "vehicle_class": "DRAK_Golem",
                "gear": "DEPLOYED", "lights_on": True, "speed_mps": 0.0, "warn_qdrv": "OFF",
                "power_powerplants": True, "decoys": 48, "fuel_hydrogen_frac": 0.99123}
        steps = [
            (0, dict(base)),
            (1000, dict(base)),                                           # nothing changed: no line
            (2000, dict(base, gear="RETRACTING")),
            (3000, dict(base, gear="RETRACTING", speed_mps=0.4)),         # from 0: a line
            (4000, dict(base, gear="RETRACTING", speed_mps=1.3)),         # 0.9 from 0.4: none
            (5000, dict(base, gear="RETRACTING", speed_mps=1.42)),        # 1.0 from 0.4 (as rounded): a line
            (6000, dict(base, gear="RETRACTING", speed_mps=0.0)),         # to 0: a line
            (7000, {k: v for k, v in dict(base, gear="RETRACTING").items() if k != "decoys"}),
            (8000, None),
            (9000, None),                                                 # still none: no line
            (10000, dict(base)),
            (310001, dict(base)),                                         # 300 s since the last whole one
        ]
        for m, r_ in steps:
            r.emit("tel", self.at(m), {"r": r_})
        self.done(r)
        tel = [x for x in self.lines() if x["k"] == "tel"]
        kept = dict(base, fuel_hydrogen_frac=0.991)
        self.assertEqual([(x["m"], x.get("full"), x["r"]) for x in tel], [
            (0, 1, kept),
            (2000, None, {"gear": "RETRACTING"}),
            (3000, None, {"speed_mps": 0.4}),
            (5000, None, {"speed_mps": 1.4}),
            (6000, None, {"speed_mps": 0.0}),
            (7000, None, {"decoys": None}),
            (8000, None, None),
            (10000, 1, kept),
            (310001, 1, kept),
        ])

    def test_the_first_tel_line_is_whole_even_with_no_readings(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(5), {"r": None})
        r.emit("tel", self.at(6), {"r": {"gear": "DEPLOYED"}})
        self.done(r)
        tel = [x for x in self.lines() if x["k"] == "tel"]
        self.assertEqual([(x.get("full"), x["r"]) for x in tel], [(1, None), (1, {"gear": "DEPLOYED"})])

    def test_page_lines_merge_their_keys_and_diff_an_object_by_its_keys(self):
        r = self.make()
        r.open("game appeared", {})
        first = {"view": "mining", "auto": "mining", "picked": False, "mode": "SCM/MSL", "stale": False,
                 "band": {"fuel": "99%", "gear": "Down", "vtol": None, "power": [1, 1, 1, 1]},
                 "alerts": ["Attention:warn"]}
        r.emit("page", self.at(10), dict(first))
        r.emit("page", self.at(20), {"clients": 1})
        r.emit("page", self.at(30), dict(first, mode="SCM/GUN"))
        r.emit("page", self.at(40), dict(first, mode="SCM/GUN", band={"fuel": "98%", "gear": "Down",
                                                                         "power": [1, 0, 1, 1]}))
        r.emit("page", self.at(50), dict(first, mode="SCM/GUN", band={"fuel": "98%", "gear": "Down",
                                                                         "power": [1, 0, 1, 1]}))
        r.emit("page", self.at(60), dict(first, band=None, mode=None))
        r.emit("page", self.at(310060), {"clients": 0})
        self.done(r)
        page = [x for x in self.lines() if x["k"] == "page"]
        strip = [{k: v for k, v in x.items() if k not in ("t", "m", "k")} for x in page]
        self.assertEqual(strip[0], dict(first, full=1))
        self.assertEqual(strip[1:6], [
            {"clients": 1},
            {"mode": "SCM/GUN"},
            {"band": {"fuel": "98%", "power": [1, 0, 1, 1], "vtol": None}},
            {"band": None, "mode": None},
            dict(first, band=None, mode=None, clients=0, full=1),
        ])
        self.assertEqual(len(page), 6, "an emit that changed nothing writes nothing")

    def test_fields_of_a_shape_their_kind_does_not_take_are_dropped_and_counted(self):
        r = self.make()
        r.open("game appeared", {"rig": "on", "path": "C:\\" "Users\\someone\\x"})   # split: the scan's rule
        r.emit("btn", self.at(1), {"d": "MTQ", "b": 18, "v": 1, "seq": 1, "fg": 4242, "est": 0, "gap": 0, "pid": 4242})
        r.emit("btn", self.at(2), {"d": "XYZ", "b": 400, "v": 2, "seq": -1, "fg": "game", "est": True, "gap": 0})
        r.emit("held", self.at(3), {"d": "AB6", "b": [24, 4, 4]})
        r.emit("held", self.at(4), {"d": "AB6", "b": [24, 4]})
        r.emit("axis", self.at(5), {"d": "AB6", "a": "X", "s": 0, "pos": float("nan")})
        r.emit("svc", self.at(6), {"what": "window opened", "title": "a\nb", "Bad": 1, "deep": {"x": 1}})
        r.emit("nonsense", self.at(7), {"what": "x"})
        r.emit("svc", "not a time", {"what": "x"})
        r.emit("svc", self.at(8), "not a dict")
        self.done(r)
        lines = self.lines()
        self.assertEqual(lines[0], {"t": WALL_MS, "m": 0, "k": "head", "v": 1, "why": "game appeared", "rig": "on",
                                    "tz": recorder.utc_offset(WALL_MS)})
        body = [{k: v for k, v in x.items() if k not in ("t", "m")} for x in lines[1:-1]]
        self.assertEqual(body, [
            {"k": "btn", "d": "MTQ", "b": 18, "v": 1, "seq": 1, "fg": "unknown", "est": 0, "gap": 0},
            {"k": "btn", "fg": "game", "gap": 0},
            {"k": "held", "d": "AB6"},
            {"k": "held", "d": "AB6", "b": [4, 24]},
            {"k": "axis", "d": "AB6", "a": "X", "s": 0},
            {"k": "svc", "what": "window opened"},
            {"k": "svc"},
        ])
        self.assertNotIn(b"4242", (self.folder / NAME).read_bytes())
        self.assertNotIn(b"Users", (self.folder / NAME).read_bytes())
        self.assertGreaterEqual(r.status()["refused"], 14)
        self.assertEqual(r.status()["errors"], 0, "a refused field is not a fault of the disk")

    def test_an_axis_end_with_no_value_is_null(self):
        """T232 item 4: riginput sends `pos` null for a value it could not read; the writer keeps it as
        null and counts nothing (the other side: test_riginput_record.AxisSpans)."""
        r = self.make()
        r.open("game appeared", {})
        r.emit("axis", self.at(1), {"d": "MTQ", "a": "RY", "s": 0, "pos": None})
        r.emit("axis", self.at(2), {"d": "MTQ", "a": "RY", "s": 0, "pos": -1.0})
        self.done(r)
        ax = [{k: v for k, v in x.items() if k not in ("t", "m")} for x in self.lines() if x["k"] == "axis"]
        self.assertEqual(ax, [{"k": "axis", "d": "MTQ", "a": "RY", "s": 0, "pos": None},
                              {"k": "axis", "d": "MTQ", "a": "RY", "s": 0}])
        self.assertEqual((r.status()["refused"], r.status()["errors"]), (1, 0), "-1.0 is refused, null is not")

    def test_refused_fields_and_disk_faults_are_counted_apart_and_each_said_once(self):
        """T232 item 10: a steady mismatch between an emitter and the writer shows in `refused` and once
        in the log; a failed write in `errors` and once in the log."""
        failing = []
        real = recorder._os_write

        def bad_write(fd, data):
            if failing:
                raise OSError(28, "No space left on device")
            return real(fd, data)

        with mock.patch.object(recorder, "_os_write", bad_write):
            r = self.make()
            r.open("game appeared", {})
            self.assertTrue(wait_until(lambda: r.status()["lines"] == 1))
            for i in range(3):
                r.emit("axis", self.at(i), {"d": "AB6", "a": "X", "s": 0, "pos": -1.0})
                r.emit("svc", self.at(i), {"what": "x", "Bad": 1})
            self.assertTrue(wait_until(lambda: r.status()["lines"] == 7))
            self.assertEqual((r.status()["refused"], r.status()["errors"]), (6, 0))
            self.assertEqual(self.log.count("refused a field of a line of kind axis"), 1)
            self.assertEqual(self.log.count("refused a field of a line of kind svc"), 1)
            failing.append(1)
            for n in (1, 2):
                r.emit("svc", self.at(10 + n), {"what": "y"})
                self.assertTrue(wait_until(lambda n=n: r.status()["errors"] == n), r.status())
            self.assertEqual(self.log.count("a write failed (OSError)"), 1)
            self.assertEqual(r.status()["refused"], 6)
            failing.clear()
            self.done(r)
        self.assertEqual(self.log.count("refused a field"), 2)

    def test_an_emit_of_no_known_kind_is_refused_and_said_once(self):
        """T254 finding 3: an emit whose kind is no word of EMIT_KINDS, or whose time is no int, is
        lost whole: counted in `refused` (and `dropped`), said once as kind "emit", never an error."""
        r = self.make()
        r.open("game appeared", {})
        r.emit("nonsense", self.at(1), {"what": "x"})
        r.emit(5, self.at(2), {"what": "x"})
        r.emit("svc", "not a time", {"what": "x"})
        r.emit("svc", True, {"what": "x"})
        r.emit("svc", self.at(3), {"what": "kept"})
        self.done(r)
        self.assertEqual([x["k"] for x in self.lines()], ["head", "svc", "end"])
        st = r.status()
        self.assertEqual((st["refused"], st["dropped"], st["errors"]), (4, 4, 0))
        self.assertEqual(self.log.count("refused a field of a line of kind emit"), 1)

    def test_an_emit_that_cannot_be_judged_is_lost_alone_counted_and_said_once(self):
        """T254 finding 3: a raise while judging an emit loses that emit only; it is an error (and a
        drop), and the log names its class once."""
        class Unreadable(dict):
            def items(self):
                raise RuntimeError("cannot be read")

        r = self.make()
        r.open("game appeared", {})
        r.emit("svc", self.at(1), Unreadable(what="x"))
        r.emit("svc", self.at(2), {"what": "between"})
        r.emit("svc", self.at(3), Unreadable(what="y"))
        r.emit("svc", self.at(4), {"what": "after"})
        self.done(r)
        self.assertEqual([x.get("what") for x in self.lines() if x["k"] == "svc"], ["between", "after"])
        st = r.status()
        self.assertEqual((st["errors"], st["dropped"], st["refused"]), (2, 2, 0))
        self.assertEqual(self.log.count("could not judge an emit (RuntimeError)"), 1)

    def test_a_recording_that_cannot_be_flushed_or_closed_is_counted_and_said_once(self):
        """T254 finding 3: a failed fsync and a failed close at the end of a recording each count an
        error and are said once, however many recordings meet them; the recording is still ended."""
        real_fsync, real_close = os.fsync, os.close
        made = []

        def the_recording(fd):                            # the open recording's own descriptor, nothing else
            rec = made[-1]._rec if made else None         # (the index's atomic write has its own)
            return rec is not None and fd == rec.fd

        def no_fsync(fd):
            if the_recording(fd):
                raise OSError(5, "Input/output error")
            return real_fsync(fd)

        def close_then_fail(fd):
            hit = the_recording(fd)
            real_close(fd)                                # the descriptor is freed: no leak from the test
            if hit:
                raise OSError(5, "Input/output error")

        for patched, fake, words in (("fsync", no_fsync, "could not be flushed (OSError)"),
                                     ("close", close_then_fail, "could not be closed (OSError)")):
            with self.subTest(patched):
                self.log = Log()
                r = self.make()
                made.append(r)
                with mock.patch.object(recorder.os, patched, fake):
                    for n in (1, 2):
                        r.open("game appeared", {})
                        self.assertTrue(wait_until(lambda: r.status()["open"]))
                        r.close("test over")
                        self.assertTrue(wait_until(lambda n=n: r.status()["errors"] == n), r.status())
                        self.clock.wall += 1.0
                    self.finish(r)
                self.assertEqual(self.log.count(words), 1)
                self.assertEqual(r.status()["errors"], 2)
                self.assertEqual(len(self.names()), 2 if patched == "fsync" else 4, "each recording ended")
                self.assertEqual(read_lines(r.status()["file"])[-1]["k"], "end")


# ---------------------------------------------------------------------------- 4: the folder

@unittest.skipUnless(os.name == "nt", "junctions are Windows'")
class TheFolder(Case):
    def target(self):
        t = self.root / "elsewhere"
        t.mkdir()
        return t

    def test_a_junction_at_the_folder_takes_nothing(self):
        target = self.target()
        junction(target, self.folder)
        r = self.make()
        r.open("game appeared", {})
        r.emit("svc", self.at(1), {"what": "x"})
        self.done(r)
        self.assertEqual(os.listdir(target), [])
        self.assertFalse(r.status()["open"])
        self.assertIsNone(r.status()["file"])
        self.assertEqual(self.log.count("junction"), 1)
        r2 = self.make()
        r2.open("again", {})
        self.done(r2)
        self.assertEqual(os.listdir(target), [])

    def test_a_junction_at_the_file_s_name_is_passed_over(self):
        target = self.target()
        self.folder.mkdir()
        junction(target, self.folder / NAME)
        r = self.make()
        r.open("game appeared", {})
        r.emit("svc", self.at(1), {"what": "x"})
        self.done(r)
        self.assertEqual(os.listdir(target), [])
        alt = NAME.replace(".jsonl", "-1.jsonl")
        self.assertEqual(self.lines(alt)[0]["k"], "head")
        self.assertEqual(self.lines(alt)[-1]["k"], "end")
        self.assertTrue(os.path.isdir(self.folder / NAME), "the junction is left as it was")

    def test_a_junction_at_the_index_is_not_written_through(self):
        target = self.target()
        self.folder.mkdir()
        junction(target, self.folder / recorder.INDEX)
        r = self.make()
        r.open("game appeared", {})
        self.done(r)
        self.assertEqual(os.listdir(target), [])
        self.assertEqual(self.lines()[-1]["k"], "end")
        self.assertEqual(self.log.count("index is not written"), 1)
        self.assertEqual([n for n in os.listdir(self.folder) if n.startswith(".scdash-tmp-")], [])

    def test_an_existing_file_of_the_name_is_left_and_the_next_name_taken(self):
        self.folder.mkdir()
        (self.folder / NAME).write_bytes(b"theirs")
        r = self.make()
        r.open("game appeared", {})
        self.done(r)
        self.assertEqual((self.folder / NAME).read_bytes(), b"theirs")
        self.assertEqual(self.lines(NAME.replace(".jsonl", "-1.jsonl"))[0]["k"], "head")

    def test_a_file_made_between_the_look_and_the_open_is_not_written(self):
        """O_EXCL: a name taken after the look (a race) is refused by the open itself."""
        self.folder.mkdir()
        real = recorder._os_open
        made = []

        def racing_open(path, flags, mode=0o777):
            if not made:
                made.append(path)
                Path(path).write_bytes(b"theirs")
            return real(path, flags, mode)

        with mock.patch.object(recorder, "_os_open", racing_open):
            r = self.make()
            r.open("game appeared", {})
            self.done(r)
        self.assertEqual(made, [str(self.folder / NAME)])
        self.assertEqual((self.folder / NAME).read_bytes(), b"theirs")
        self.assertEqual(self.lines(NAME.replace(".jsonl", "-1.jsonl"))[0]["k"], "head")

    def test_open_close_open_within_a_millisecond_makes_two_files(self):
        r = self.make()
        r.open("a", {})
        r.close("b")
        r.open("c", {})
        self.done(r)
        self.assertEqual(self.names(), [NAME, NAME.replace(".jsonl", "-1.jsonl")])
        for n in self.names():
            lines = self.lines(n)
            self.assertEqual((lines[0]["k"], lines[-1]["k"]), ("head", "end"), n)
        self.assertEqual(self.lines()[0]["why"], "a")
        self.assertEqual(self.lines()[-1]["why"], "b")

    def test_with_the_real_clocks_too(self):
        r = self.make(real_clock=True)
        for _ in range(3):
            r.open("a", {})
            r.close("b")
        self.finish(r)
        self.assertEqual(len(self.names()), 3)
        for n in self.names():
            self.assertEqual([x["k"] for x in self.lines(n)], ["head", "end"])

    def test_a_recording_can_be_read_while_it_is_written(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("svc", self.at(1), {"what": "x"})
        self.assertTrue(wait_until(lambda: r.status()["lines"] >= 2))
        with open(self.folder / NAME, "rb") as f:
            self.assertEqual([json.loads(x)["k"] for x in f.read().split(b"\n") if x], ["head", "svc"])
        self.assertTrue(r.status()["open"])
        self.assertEqual(r.status()["file"], str(self.folder / NAME))
        self.done(r)

    def test_the_index_lists_what_is_on_disk(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("log", self.at(5), {"what": "session", "first": "2026-12-03T22:21:20.512Z", "change": 1})
        self.clock.mono += 5_000_000
        r.close("tail over")
        self.clock.wall += 1
        r.open("game appeared", {})
        self.finish(r)
        index = json.loads((self.folder / recorder.INDEX).read_text(encoding="utf-8"))
        names = [e["name"] for e in index["recordings"]]
        self.assertEqual(names, self.names())
        first = index["recordings"][0]
        self.assertEqual({k: first[k] for k in ("name", "start", "end", "lines", "dropped", "why", "sessions")},
                         {"name": NAME, "start": WALL_MS, "end": WALL_MS + 5, "lines": 2, "dropped": 0,
                          "why": "tail over", "sessions": ["2026-12-03T22:21:20.512Z"]})
        self.assertEqual(first["bytes"], (self.folder / NAME).stat().st_size - len(json.dumps(
            self.lines()[-1], separators=(",", ":"))) - 1)
        self.assertEqual(index["recordings"][1]["why"], "service stopped")


# ---------------------------------------------------------------------------- 5: the bounds

class TheBounds(Case):
    def test_the_byte_bound_ends_the_recording(self):
        with mock.patch.object(recorder, "RECORD_MAX_BYTES", 4096):
            r = self.make()
            r.open("game appeared", {})
            for i in range(200):
                r.emit("svc", self.at(i), {"what": "line", "n": i})
            self.assertTrue(wait_until(lambda: not r.status()["open"]))
            r.emit("svc", self.at(500), {"what": "late"})
            self.done(r)
        size = (self.folder / NAME).stat().st_size
        self.assertLessEqual(size, 4096)
        self.assertGreater(size, 4096 - 2 * recorder.END_RESERVE)
        lines = self.lines()
        self.assertEqual((lines[-1]["k"], lines[-1]["why"]), ("end", "bound"))
        self.assertFalse(any(x.get("what") == "late" for x in lines))
        self.assertGreater(lines[-1]["dropped"], 0)
        self.assertGreater(r.status()["dropped"], 100)

    def test_the_line_bound_ends_the_recording(self):
        with mock.patch.object(recorder, "RECORD_MAX_LINES", 10):
            r = self.make()
            r.open("game appeared", {})
            for i in range(50):
                r.emit("svc", self.at(i), {"what": "line", "n": i})
            self.done(r)
        lines = self.lines()
        self.assertEqual(len(lines), 10)
        self.assertEqual((lines[-1]["k"], lines[-1]["why"], lines[-1]["lines"]), ("end", "bound", 9))

    def test_after_a_bound_the_next_open_records_again(self):
        with mock.patch.object(recorder, "RECORD_MAX_LINES", 5):
            r = self.make()
            r.open("game appeared", {})
            for i in range(20):
                r.emit("svc", self.at(i), {"what": "line", "n": i})
            self.assertTrue(wait_until(lambda: not r.status()["open"]))
            self.clock.wall += 10
            r.open("game appeared", {})
            r.emit("svc", self.at(30), {"what": "second"})
            self.done(r)
        second = self.lines(self.names()[1])
        self.assertEqual([x["k"] for x in second], ["head", "svc", "end"])

    def test_the_queue_bound_writes_a_drop_line(self):
        gate, entered = threading.Event(), threading.Event()
        armed = []
        real = recorder._os_write

        def held_write(fd, data):
            if armed:
                entered.set()
                gate.wait(30)
            return real(fd, data)

        self.addCleanup(gate.set)
        with mock.patch.object(recorder, "_os_write", held_write):
            r = self.make()
            r.open("game appeared", {})
            self.assertTrue(wait_until(lambda: r.status()["lines"] == 1))
            armed.append(1)
            r.emit("svc", self.at(1), {"what": "first"})
            self.assertTrue(entered.wait(5), "the writer never wrote")
            dropped = r.status()["dropped"]
            for i in range(recorder.RECORD_QUEUE + 1000):
                r.emit("svc", self.at(10 + i), {"what": "line", "n": i})
            self.assertEqual(r.status()["dropped"] - dropped, 1000)
            armed.clear()
            gate.set()
            self.done(r)
        lines = self.lines()
        drops = [x for x in lines if x["k"] == "drop"]
        self.assertEqual([(x["n"], x["why"]) for x in drops], [(1000, "queue full")])
        self.assertEqual(sum(1 for x in lines if x.get("what") == "line"), recorder.RECORD_QUEUE)
        self.assertEqual(lines[-1]["dropped"], 1000)
        # Where the first was lost: after the queued lines, before the close queued after them (the
        # recording they were meant for), at the last queued line's time.
        self.assertEqual([x["k"] for x in lines[-3:]], ["svc", "drop", "end"])
        self.assertEqual(lines[-2]["m"], lines[-3]["m"])
        self.assertEqual(lines[-3]["n"], recorder.RECORD_QUEUE - 1)

    def test_the_drop_line_when_nothing_is_queued_after_the_overflow(self):
        """T232 item 9: the common case, the writer catching up with no open or close queued after the
        lost emits: the drop line still comes, at the end of that batch, with the recording open."""
        gate, entered = threading.Event(), threading.Event()
        armed = []
        real = recorder._os_write

        def held_write(fd, data):
            if armed:
                entered.set()
                gate.wait(30)
            return real(fd, data)

        self.addCleanup(gate.set)
        with mock.patch.object(recorder, "_os_write", held_write):
            r = self.make()
            r.open("game appeared", {})
            self.assertTrue(wait_until(lambda: r.status()["lines"] == 1))
            armed.append(1)
            r.emit("svc", self.at(1), {"what": "first"})
            self.assertTrue(entered.wait(5), "the writer never wrote")
            for i in range(recorder.RECORD_QUEUE + 7):
                r.emit("svc", self.at(10 + i), {"what": "line", "n": i})
            armed.clear()
            gate.set()
            want = 2 + recorder.RECORD_QUEUE + 1                     # head, first, the queue, the drop line
            self.assertTrue(wait_until(lambda: r.status()["lines"] == want, 10), r.status())
            self.assertTrue(r.status()["open"])
            lines = self.lines()
            self.assertEqual([x["k"] for x in lines[-2:]], ["svc", "drop"])
            self.assertEqual((lines[-1]["n"], lines[-1]["why"]), (7, "queue full"))
            self.assertEqual(lines[-1]["m"], lines[-2]["m"], "at the last queued line's time")
            self.done(r)
        self.assertEqual(self.lines()[-1]["dropped"], 7)

    def test_three_failed_writes_close_the_recording(self):
        failing = []
        real = recorder._os_write

        def bad_write(fd, data):
            if failing:
                raise OSError(28, "No space left on device")
            return real(fd, data)

        with mock.patch.object(recorder, "_os_write", bad_write):
            r = self.make()
            r.open("game appeared", {})
            self.assertTrue(wait_until(lambda: r.status()["lines"] == 1))
            failing.append(1)
            n = 0
            end = time.monotonic() + 5
            while r.status()["open"] and time.monotonic() < end:
                r.emit("svc", self.at(n), {"what": "line", "n": n})
                n += 1
                time.sleep(0.03)
            self.assertFalse(r.status()["open"])
            self.assertTrue(wait_until(lambda: r._idle), "the emits queued before the close are run")
            self.assertEqual(self.log.count("writes in a row failed"), 1)
            self.assertGreaterEqual(r.status()["errors"], 3)
            before = r.status()["dropped"]
            r.emit("svc", self.at(9999), {"what": "after"})
            self.assertEqual(r.status()["dropped"], before + 1, "taken by no recording")
            failing.clear()
            self.clock.wall += 10
            r.open("game appeared", {})
            r.emit("svc", self.at(10000), {"what": "again"})
            self.done(r)
        self.assertEqual([x["k"] for x in self.lines()], ["head"], "no end line after the failures")
        self.assertEqual([x["k"] for x in self.lines(self.names()[1])], ["head", "svc", "end"])

    def old_file(self, name, size=10, age_days=0.0):
        self.folder.mkdir(exist_ok=True)
        p = self.folder / name
        p.write_bytes(b"x" * size)
        t = WALL - age_days * 86400
        os.utime(p, (t, t))
        return p

    def test_a_recording_older_than_thirty_days_goes(self):
        old = self.old_file("run-2026-10-01T10-00-00-000Z.jsonl", age_days=31)
        young = self.old_file("run-2026-11-20T10-00-00-000Z.jsonl", age_days=13)
        r = self.make()
        r.open("game appeared", {})
        self.done(r)
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())

    def test_more_than_two_hundred_recordings_the_oldest_go(self):
        made = []
        for i in range(205):
            made.append(self.old_file("run-2026-11-01T%02d-%02d-00-000Z.jsonl" % (i // 60, i % 60), age_days=1))
        r = self.make()
        r.open("game appeared", {})
        self.done(r)
        self.assertEqual(len(self.names()), recorder.RECORD_KEEP)
        self.assertEqual([p.exists() for p in made[:6]], [False] * 6)
        self.assertTrue(made[6].exists())
        self.assertIn(NAME, self.names())

    def test_over_the_total_the_oldest_go(self):
        made = [self.old_file("run-2026-11-0%dT10-00-00-000Z.jsonl" % (i + 1), size=300, age_days=1)
                for i in range(5)]
        with mock.patch.object(recorder, "RECORD_MAX_TOTAL", 1000):
            r = self.make()
            r.open("game appeared", {})
            self.assertTrue(wait_until(lambda: r.status()["lines"] == 1 and (self.folder / recorder.INDEX).exists()))
            head = (self.folder / NAME).stat().st_size
            self.assertLess(head, 100)                    # so two old ones must go (1,500 + head over 1,000)
            on_disk = sum((self.folder / n).stat().st_size for n in self.names())
            self.assertLessEqual(on_disk, 1000)
            self.done(r)
        self.assertEqual([p.exists() for p in made], [False, False, True, True, True])
        self.assertIn(NAME, self.names())

    def test_only_recordings_go_never_the_open_one_and_never_through_a_link(self):
        self.folder.mkdir()
        other = [self.folder / "notes.txt", self.folder / "run-bad.jsonl", self.folder / "run-2026-10-01.jsonl"]
        for p in other:
            p.write_bytes(b"keep")
            os.utime(p, (WALL - 90 * 86400,) * 2)
        target = self.root / "elsewhere"
        target.mkdir()
        (target / "precious").write_bytes(b"keep")
        if os.name == "nt":
            junction(target, self.folder / "run-2026-09-01T10-00-00-000Z.jsonl")
        old = self.old_file("run-2026-10-02T10-00-00-000Z.jsonl", age_days=60)
        removes = []
        real_remove = os.remove

        def remove(path, *a, **k):
            removes.append(os.path.basename(str(path)))
            return real_remove(path, *a, **k)

        # Windows refuses to remove a file this process holds open, so the open one would stay
        # whatever the rule: the names asked for show the rule itself.
        with mock.patch.object(recorder, "RECORD_KEEP", 0), mock.patch.object(os, "remove", remove):
            r = self.make()
            r.open("game appeared", {})
            self.done(r)
        self.assertEqual(removes, ["run-2026-10-02T10-00-00-000Z.jsonl"])
        for p in other:
            self.assertEqual(p.read_bytes(), b"keep")
        self.assertEqual((target / "precious").read_bytes(), b"keep")
        self.assertFalse(old.exists())
        self.assertEqual(self.names(), (["run-2026-09-01T10-00-00-000Z.jsonl"] if os.name == "nt" else []) + [NAME])
        self.assertEqual([x["k"] for x in self.lines()], ["head", "end"], "the open one is never removed")

    @unittest.skipUnless(os.name == "nt", "a file open for reading blocks its removal on Windows only")
    def test_a_file_held_by_a_reader_is_left_for_the_next_open(self):
        old = self.old_file("run-2026-10-01T10-00-00-000Z.jsonl", age_days=31)
        f = open(old, "rb")
        try:
            r = self.make()
            r.open("game appeared", {})
            r.close("x")
            self.assertTrue(wait_until(lambda: not r.status()["open"]))
            self.assertTrue(old.exists())
        finally:
            f.close()
        self.clock.wall += 10
        r.open("game appeared", {})
        self.done(r)
        self.assertFalse(old.exists())


# ---------------------------------------------------------------------------- 6: privacy

class ThePrivacy(Case):
    READINGS = {
        "vehicle_entity": "DRAK_Golem_CANARY_entity_123", "seat": "CANARY-seat", "vehicle_manufacturer": "CANARY maker",
        "weapon_preset": "CANARY preset", "other": {"x": {"y": "CANARY other"}}, "balance_auec": 7654321,
        "health": 87.5, "altitude_m": 1234.5, "heading_deg": 271.25, "g_force": 3.5,
        "vehicle_class": "DRAK_Golem", "gear": "DEPLOYED", "locomotion": "SEATED", "crew_role": "PILOT",
        "in_vehicle": True, "speed_mps": 12.34,
    }

    def recorded(self, preset="CANARY preset", extra=None):
        r = self.make()
        r.open("game appeared", {})
        fields = {"r": dict(self.READINGS, weapon_preset=preset)}
        fields.update(extra or {})
        r.emit("tel", self.at(1), fields)
        self.done(r)
        return r

    def test_no_text_field_and_the_numbers_as_values(self):
        # T539 (K1-R5's exception): the balance and the vitals and instruments are kept as values now;
        # the texts (entity, seat, manufacturer, preset, a text under `other` in `r`) still never are.
        r = self.recorded(extra={"other": {"z": "CANARY beside"}, "snapshot": "CANARY snap"})
        raw = (self.folder / NAME).read_bytes()
        for piece in (CANARY.encode(), b"entity", b"seat", b"manufacturer", b"other", b"1234.5", b"271.25"):
            self.assertNotIn(piece, raw)
        tel = next(x for x in self.lines() if x["k"] == "tel")
        self.assertEqual(set(tel["r"]), {"weapon_preset", "vehicle_class", "gear", "locomotion", "crew_role",
                                         "in_vehicle", "speed_mps", "balance_auec", "health", "altitude_m",
                                         "heading_deg", "g_force"})
        self.assertRegex(tel["r"]["weapon_preset"], r"^[0-9a-f]{8}$")
        self.assertEqual(tel["r"]["speed_mps"], 12.3)
        self.assertEqual((tel["r"]["balance_auec"], tel["r"]["health"], tel["r"]["altitude_m"],
                          tel["r"]["heading_deg"], tel["r"]["g_force"]), (7654321, 87.5, 1234, 271, 3.5))
        self.assertEqual(r.status()["refused"], 2, "the two keys beside r and o")

    def test_the_preset_s_hash_changes_with_each_open_and_the_salt_is_not_written(self):
        r = self.make()
        hashes = []
        for i in range(2):
            self.clock.wall += 10
            r.open("game appeared", {})
            r.emit("tel", self.at(1), {"r": {"weapon_preset": "CANARY preset"}})
            r.emit("tel", self.at(2), {"r": {"weapon_preset": "CANARY other preset"}})
            r.close("x")
        self.finish(r)
        for n in self.names():
            tel = [x for x in self.lines(n) if x["k"] == "tel"]
            self.assertEqual(len(tel), 2, "a new preset is a change")
            hashes.append(tel[0]["r"]["weapon_preset"])
            self.assertNotEqual(tel[0]["r"]["weapon_preset"], tel[1]["r"]["weapon_preset"])
            raw = (self.folder / n).read_bytes()
            self.assertNotIn(CANARY.encode(), raw)
        self.assertNotEqual(hashes[0], hashes[1])

    def test_a_class_name_that_is_not_a_class_is_a_question_mark(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(1), {"r": {"vehicle_class": "CANARY class!", "gear": "CANARY",
                                          "lights_on": "CANARY", "decoys": "CANARY", "fuel_hydrogen_frac": "x"}})
        self.done(r)
        tel = next(x for x in self.lines() if x["k"] == "tel")
        self.assertEqual(tel["r"], {"vehicle_class": "?"})

    def test_page_and_service_lines_keep_no_id_and_no_path(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("page", self.at(1), {"alerts": ["Attention:warn", "lost:CANARY_VEHICLE_99:1796336479123",
                                               "preflight:CANARY.log", "Dead:bad"],
                                    "ship": "Drake Golem\u202e", "where": "x" * 500})
        r.emit("svc", self.at(2), {"what": "setting", "key": "terminal.enabled", "value": True,
                                   "folder": "C:\\" "Users\\CANARY\\AppData"})   # split, as above
        self.done(r)
        raw = (self.folder / NAME).read_bytes()
        self.assertNotIn(CANARY.encode(), raw)
        page = next(x for x in self.lines() if x["k"] == "page")
        self.assertEqual(page["alerts"], ["Attention:warn", "Dead:bad"])
        self.assertEqual(page["ship"], "Drake Golem")
        self.assertEqual(len(page["where"]), recorder.PAGE_TEXT)

    def test_the_page_takes_only_its_projection_s_keys_and_the_balance_as_a_bool(self):
        """T232 item 8: DESIGN §4.6's keys only (PAGE_KEYS, BAND_KEYS), `balance` shown or not."""
        r = self.make()
        r.open("game appeared", {})
        r.emit("page", self.at(1), {"window_title": "CANARY - Mozilla Firefox", "balance": 7654321, "view": "mining",
                                    "band": {"fuel": "99%", "title": "CANARY"}, "mode": {"x": "CANARY"},
                                    "where": "E:/CANARY", "ship": "Drake Golem"})
        r.emit("page", self.at(2), {"balance": True, "band": {"fuel": "98%", "power": [1, 1, 0, 1]},
                                    "scan": [1700, 2000], "clients": 1})
        self.done(r)
        raw = (self.folder / NAME).read_bytes()
        for piece in (CANARY.encode(), b"7654321", b"window"):
            self.assertNotIn(piece, raw)
        page = [{k: v for k, v in x.items() if k not in ("t", "m", "k", "full")} for x in self.lines() if x["k"] == "page"]
        self.assertEqual(page, [{"view": "mining", "ship": "Drake Golem"},
                                {"balance": True, "band": {"fuel": "98%", "power": [1, 1, 0, 1]}, "scan": [1700, 2000],
                                 "clients": 1}])
        self.assertEqual(r.status()["refused"], 5, "the title, the figure, the band's other key, the mode object, the path")

    def test_words_and_page_texts_that_read_as_a_path_are_refused(self):
        """T232 item 8: a drive letter, `//`, `%NAME%`, `~/`, `/Users/`, `/home/` in a word (the service's
        kinds, the head) or a page text; ordinary words with `:` and `/` still pass."""
        paths = ["C:/" "Users/CANARY/AppData", "d:/CANARY", "x C:/CANARY", "//server/CANARY", "%USER" "PROFILE%",
                 "~/CANARY", "/" "Users/CANARY", "/home/CANARY", "Users/CANARY",
                 "/Documents and Settings/CANARY",   # only PATH_RE's "documents and settings" part refuses it (T256)
                 "CANARY\\Local"]                     # a backslash: WORD_RE's own rule (no path reads like it)
        fine = ["SCM/GUN", "terminal.enabled", "2026-12-03T15:41:20.512Z", "-08:00", "tail over", "a:b/c", "50% used"]
        r = self.make()
        r.open("game appeared", {"rig": "on", "folder": paths[0]})
        for i, p in enumerate(paths + fine):
            r.emit("svc", self.at(1 + i), {"what": "word", "v": p})
        r.emit("page", self.at(100), {"where": paths[1], "ship": "Drake Golem"})
        self.done(r)
        raw = (self.folder / NAME).read_bytes()
        self.assertNotIn(CANARY.encode(), raw)
        self.assertNotIn(b"PROFILE", raw)
        self.assertEqual([x["v"] for x in self.lines() if x["k"] == "svc" and "v" in x], fine)
        self.assertNotIn("folder", self.lines()[0])
        page = next(x for x in self.lines() if x["k"] == "page")
        self.assertEqual({k: v for k, v in page.items() if k not in ("t", "m", "k", "full")}, {"ship": "Drake Golem"})
        self.assertEqual(r.status()["refused"], len(paths) + 2)

    # Every form PATH_RE knows, as a page text or an alert's kind would carry it. `~` is outside
    # WORD_RE, so only a page text or an alert shows the `~/` part working (T254 finding 3).
    PAGE_PATHS = ["~/CANARY", "~\\CANARY", "x ~/CANARY", "/" "Users/CANARY", "\\" "Users\\CANARY", "/home/CANARY",
                  "/Documents and Settings/CANARY", "Documents and Settings\\CANARY", "%USER" "PROFILE%",
                  "//server/CANARY", "\\\\server\\CANARY", "e:/CANARY",
                  "home"]                             # PATH_RE's bare form (`|$`): review T257 point 1

    def test_every_path_form_in_a_page_text_is_refused(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("page", self.at(1), {"ship": "Drake Golem"})
        for i, p in enumerate(self.PAGE_PATHS):
            r.emit("page", self.at(2 + i), {"where": p})
        r.emit("page", self.at(100), {"where": "Port Tressler, ~ 2 km/s"})   # a `~` that is no home folder
        self.done(r)
        raw = (self.folder / NAME).read_bytes()
        self.assertNotIn(CANARY.encode(), raw)
        self.assertNotIn(b"PROFILE", raw)
        page = [{k: v for k, v in x.items() if k not in ("t", "m", "k", "full")} for x in self.lines() if x["k"] == "page"]
        self.assertEqual(page, [{"ship": "Drake Golem"}, {"where": "Port Tressler, ~ 2 km/s"}])
        self.assertEqual(r.status()["refused"], len(self.PAGE_PATHS))

    def test_an_alert_kind_that_reads_as_a_path_is_refused(self):
        """T254 finding 1: the kind part of a `kind:level` alert goes through PATH_RE like any page text
        (alerts.py's kinds are fixed words today, so this guards a later change)."""
        r = self.make()
        r.open("game appeared", {})
        alerts = [p + ":" + lv for p, lv in zip(self.PAGE_PATHS, ("bad", "warn", "ok") * len(self.PAGE_PATHS))
                  if ":" not in p]                    # a drive letter's colon fails ALERT_RE already
        self.assertEqual(len(alerts), len(self.PAGE_PATHS) - 1)
        r.emit("page", self.at(1), {"alerts": ["Attention:warn"] + alerts + ["server crash:bad"]})
        self.done(r)
        raw = (self.folder / NAME).read_bytes()
        self.assertNotIn(CANARY.encode(), raw)
        self.assertNotIn(b"PROFILE", raw)
        page = next(x for x in self.lines() if x["k"] == "page")
        self.assertEqual(page["alerts"], ["Attention:warn", "server crash:bad"])
        self.assertEqual(r.status()["refused"], len(alerts))

    def test_an_alert_kind_loses_its_bidi_characters(self):
        """Review T257 point 2: an alert's text goes through clean_text, so a direction mark in a kind
        never reaches the file."""
        r = self.make()
        r.open("game appeared", {})
        r.emit("page", self.at(1), {"alerts": ["La‮w:bad"]})
        self.done(r)
        page = next(x for x in self.lines() if x["k"] == "page")
        self.assertEqual(len(page["alerts"]), 1)
        self.assertNotIn("‮", page["alerts"][0])
        self.assertNotIn("‮".encode("utf-8"), (self.folder / NAME).read_bytes())

    def test_a_band_that_is_neither_an_object_nor_null_is_refused(self):
        """T254 finding 2: DESIGN §4.6's `band` is an object of BAND_KEYS or null; a plain text, a list,
        a number or a bool in its place is refused, not written."""
        r = self.make()
        r.open("game appeared", {})
        r.emit("page", self.at(1), {"band": "BANDTEXT_" + CANARY, "ship": "Drake Golem"})
        for i, bad in enumerate((["fuel", CANARY], 5, 0.5, True, False)):
            r.emit("page", self.at(2 + i), {"band": bad})
        r.emit("page", self.at(10), {"band": None})
        r.emit("page", self.at(11), {"band": {"fuel": "97%"}})
        self.done(r)
        raw = (self.folder / NAME).read_bytes()
        self.assertNotIn(CANARY.encode(), raw)
        page = [{k: v for k, v in x.items() if k not in ("t", "m", "k", "full")} for x in self.lines() if x["k"] == "page"]
        self.assertEqual(page, [{"ship": "Drake Golem"}, {"band": None}, {"band": {"fuel": "97%"}}])
        self.assertEqual(r.status()["refused"], 6)


# ---------------------------------------------------------------------------- 2 and 7: the threads

class TheThreads(Case):
    def test_no_call_waits_on_the_disk_and_the_stop_is_bounded(self):
        """Done when 2. os.open held on an event: 1,000 emits, an open and a close from two threads
        each return in under 1 ms; then stop() and join(RECORD_JOIN_SECONDS) return within 2.5 s and
        the writer is left behind, said once. The switch interval is lowered so that the two threads'
        turns at the interpreter lock do not count against a call; a round with a call over 1 ms (a
        PC under load) is run again, at most three rounds, and every call of every round must stay
        under 100 ms (a call that waited on the held open would take seconds)."""
        gate, entered = threading.Event(), threading.Event()
        real = recorder._os_open

        def held_open(*a, **k):
            entered.set()
            gate.wait(30)
            return real(*a, **k)

        self.addCleanup(gate.set)
        r = self.make(real_clock=True)
        r.open("warm", {})                    # the writer started (its start is not what is timed)
        r.close("warm")
        self.assertTrue(wait_until(lambda: r._idle and not r.status()["open"]))
        old = sys.getswitchinterval()
        sys.setswitchinterval(1e-4)
        self.addCleanup(sys.setswitchinterval, old)
        with mock.patch.object(recorder, "_os_open", held_open):
            t0 = time.perf_counter()
            r.open("held", {})
            first = time.perf_counter() - t0
            self.assertTrue(entered.wait(5), "the writer never opened")
            worst_round = None
            for _ in range(3):
                times, lock = [], threading.Lock()

                def worker(opens):
                    out = []
                    for i in range(500):
                        a = time.perf_counter()
                        r.emit("svc", time.monotonic_ns(), {"what": "x", "n": i})
                        out.append(time.perf_counter() - a)
                    a = time.perf_counter()
                    if opens:
                        r.open("again", {})
                    else:
                        r.close("again")
                    out.append(time.perf_counter() - a)
                    with lock:
                        times.extend(out)

                threads = [threading.Thread(target=worker, args=(x,)) for x in (True, False)]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join(10)
                    self.assertFalse(th.is_alive(), "a call waited on the held open")
                self.assertEqual(len(times), 1002)
                self.assertLess(max(times), 0.1)
                worst_round = max(times) if worst_round is None else min(worst_round, max(times))
                if max(times) < 0.001:
                    break
            self.assertLess(worst_round, 0.001)
            self.assertLess(first, 0.1)
            a = time.perf_counter()
            r.stop()
            ended = r.join(recorder.RECORD_JOIN_SECONDS)
            took = time.perf_counter() - a
            self.assertFalse(ended)
            self.assertLess(took, 2.5)
            self.assertGreaterEqual(took, recorder.RECORD_JOIN_SECONDS - 0.05)
            self.assertTrue(r._thread.is_alive(), "the writer is left behind")
            self.assertFalse(r.join(0.05))
            self.assertEqual(self.log.count("did not end within"), 1)
            gate.set()
            self.assertTrue(r.join(10))

    def test_no_wakeup_with_nothing_open(self):
        """Done when 7: with nothing open the writer waits with no timeout (an emit then is refused
        at the door and wakes nothing)."""
        r = self.make()
        self.assertIsNone(r._thread, "no thread before the first open")
        r.open("game appeared", {})
        r.close("tail over")
        self.assertTrue(wait_until(lambda: r._idle and not r.status()["open"]))
        before = r.status()["wakeups"]
        for i in range(10):
            r.emit("svc", self.at(i), {"what": "x"})
        time.sleep(5)
        self.assertEqual(r.status()["wakeups"], before)
        self.assertTrue(r._idle)

    def test_the_disk_is_touched_on_the_writer_thread_only(self):
        seen, lock = [], threading.Lock()

        def watch(fn, name):
            def wrapped(*a, **k):
                with lock:
                    seen.append((name, threading.current_thread().name))
                return fn(*a, **k)
            return wrapped

        patches = [mock.patch.object(os, n, watch(getattr(os, n), n))
                   for n in ("lstat", "stat", "mkdir", "listdir", "remove", "replace", "fsync", "fstat", "scandir")]
        patches.append(mock.patch.object(recorder, "_os_open", watch(recorder._os_open, "open")))
        patches.append(mock.patch.object(recorder, "_os_write", watch(recorder._os_write, "write")))
        r = self.make()
        for p in patches:
            p.start()
        try:
            r.open("game appeared", {})
            for i in range(100):
                r.emit("svc", self.at(i), {"what": "x"})
            r.close("tail over")
            self.clock.wall += 1
            r.open("again", {})
            r.stop()
            self.assertTrue(r.join(10))
        finally:
            for p in reversed(patches):
                p.stop()
        names = {n for n, _ in seen}
        self.assertTrue({"open", "write", "fsync", "mkdir", "lstat", "replace"} <= names, names)
        self.assertEqual({t for _, t in seen}, {"scdash-record"})

    def test_a_raising_sink_input_never_reaches_the_caller(self):
        r = self.make()
        r.open("game appeared", {})

        class Bad(dict):
            def items(self):
                raise RuntimeError("bad")

        r.emit("svc", self.at(1), Bad(what="x"))
        r.emit("svc", self.at(2), {"what": "after"})
        self.done(r)
        self.assertTrue(any(x.get("what") == "after" for x in self.lines(self.names()[-1])))

    def test_after_the_stop_nothing_is_taken(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("svc", self.at(1), {"what": "in"})
        r.stop()
        r.emit("svc", self.at(2), {"what": "out"})
        r.open("refused", {})
        self.assertTrue(r.join(10))
        lines = self.lines()
        self.assertEqual([x["k"] for x in lines], ["head", "svc", "end"])
        self.assertEqual(lines[-1]["why"], "service stopped")
        self.assertEqual(self.names(), [NAME])


# ---------------------------------------------------------------------------- 8: the setting

class TheSetting(unittest.TestCase):
    def judge(self, obj):
        with lib.TempDir() as d:
            if obj is not None:
                (d / config.CONFIG_NAME).write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
            s, notes = config.load_settings(d)
        return s["record"], notes

    def test_off_in_the_code_and_in_the_example(self):
        self.assertIs(config.DEFAULTS["record"]["enabled"], False)
        ex = json.loads(config.EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(ex["record"], {"enabled": False})
        self.assertIn("_record", ex)
        self.assertEqual(self.judge(None), ({"enabled": False}, []))

    def test_true_and_false_are_taken(self):
        self.assertEqual(self.judge({"record": {"enabled": True}}), ({"enabled": True}, []))
        self.assertEqual(self.judge({"record": {"enabled": False, "_why": "a comment"}}), ({"enabled": False}, []))
        self.assertEqual(self.judge({"record": {}}), ({"enabled": False}, []))

    def test_what_cannot_be_used_is_off_with_fixed_words(self):
        cases = {
            "not an object": ({"record": "CANARY"}, "record in config.json is not an object; a wrong value means off"),
            "a list": ({"record": [True]}, "record in config.json is not an object; a wrong value means off"),
            "another key": ({"record": {"enabled": True, "CANARY": 1}},
                            "record in config.json has a key other than enabled; a wrong value means off"),
            "a misspelling": ({"record": {"Enabled": True}},
                              "record in config.json has a key other than enabled; a wrong value means off"),
            "a text": ({"record": {"enabled": "true"}}, "record.enabled in config.json is not true or false; "
                                                         "a wrong value means off"),
            "a number": ({"record": {"enabled": 1}}, "record.enabled in config.json is not true or false; "
                                                      "a wrong value means off"),
            "null": ({"record": {"enabled": None}}, "record.enabled in config.json is not true or false; "
                                                     "a wrong value means off"),
        }
        for what, (obj, words) in cases.items():
            block, notes = self.judge(obj)
            self.assertEqual(block, {"enabled": False, "refused": words}, what)
            self.assertNotIn(CANARY, words)
            self.assertFalse(any("record" in n for n in notes), (what, notes))

    def test_a_damaged_or_unreadable_file_is_off(self):
        block, _ = self.judge("{not json CANARY")
        self.assertEqual(block, {"enabled": False, "refused": "config.json could not be read at the start "
                                                              "(not JSON); with the file unusable nothing is recorded"})
        with lib.TempDir() as d:
            (d / config.CONFIG_NAME).mkdir()                 # a folder in its place: it cannot be opened
            s, _ = config.load_settings(d)
        self.assertIs(s["record"]["enabled"], False)
        self.assertTrue(s["record"]["refused"].startswith("config.json could not be read at the start (could not "
                                                          "be opened"), s["record"])
        self.assertEqual(config.record_setting("unreadable", "could not be opened (PermissionError)"),
                         {"enabled": False, "refused": "config.json could not be read at the start (could not be "
                                                       "opened (PermissionError)); with the file unusable nothing "
                                                       "is recorded"})

    def test_judged_alone(self):
        with lib.TempDir() as d:
            (d / config.CONFIG_NAME).write_text(json.dumps({"record": "x", "port": 47999}), encoding="utf-8")
            s, notes = config.load_settings(d)
        self.assertEqual(s["port"], 47999, "the rest of the file is taken")
        self.assertIs(s["record"]["enabled"], False)
        self.assertEqual(notes, [])


# ---------------------------------------------------------------------------- T539: the values kept
# Every figure here is invented.

class TheValues(Case):
    """K1-R1 to K1-R3: every reading of PLAN §5.1's table as a value, each written again by its step."""

    def tel_lines(self, steps, name=NAME):
        r = self.make()
        r.open("game appeared", {})
        for m, fields in steps:
            r.emit("tel", self.at(m), fields)
        self.done(r)
        return [x for x in self.lines(name) if x["k"] == "tel"]

    def test_the_balance_is_a_whole_number_and_nothing_else(self):
        for bad in (True, 12.0, -1, (1 << 53) + 1, "12", None):
            self.assertNotIn("balance_auec", recorder.keep_readings({"balance_auec": bad}, b"s") if bad is not None
                             else {}, repr(bad))
        self.assertEqual(recorder.keep_readings({"balance_auec": 0}, b"s"), {"balance_auec": 0})
        self.assertEqual(recorder.keep_readings({"balance_auec": 1 << 53}, b"s"), {"balance_auec": 1 << 53})
        self.assertEqual(recorder.keep_readings({"balance_auec": None}, b"s"), {"balance_auec": None})
        tel = self.tel_lines([(0, {"r": {"balance_auec": 250000}}), (1000, {"r": {"balance_auec": 250000}}),
                              (2000, {"r": {"balance_auec": 250001}}), (3000, {"r": {"balance_auec": 12.5}})])
        self.assertEqual([x["r"] for x in tel], [{"balance_auec": 250000}, {"balance_auec": 250001},
                                                 {"balance_auec": None}])

    def test_every_name_of_the_table_in_its_shape(self):
        r = {"power_coolers": True, "power_life_support": False, "power_gravity_generators": True,
             "power_sensors": False, "health": 87.46, "hunger": 12.04, "thirst": 33.35, "oxygen_frac": 0.98765,
             "body_temperature_c": 36.94, "g_force": 1.234, "g_limit": 9.876, "altitude_m": 1234.6,
             "radar_altitude_m": 99.4, "vertical_speed_mps": -3.27, "heading_deg": 359.6, "hull_health": 0.12345}
        kept = recorder.keep_readings(r, b"s")
        self.assertEqual(kept, {"power_coolers": True, "power_life_support": False, "power_gravity_generators": True,
                                "power_sensors": False, "health": 87.5, "hunger": 12.0, "thirst": 33.4,
                                "oxygen_frac": 0.988, "body_temperature_c": 36.9, "g_force": 1.23, "g_limit": 9.88,
                                "altitude_m": 1235, "radar_altitude_m": 99, "vertical_speed_mps": -3.3,
                                "heading_deg": 360, "hull_health": 0.123})
        self.assertIs(type(kept["altitude_m"]), int)
        for bad in (float("nan"), float("inf"), 1e15, -2e15, True, "12", [1.0]):
            self.assertEqual(recorder.keep_readings({"health": bad, "power_sensors": 1}, b"s"), {}, repr(bad))
        self.assertEqual(recorder.keep_readings({"altitude_m": None}, b"s"), {"altitude_m": None})
        for k in ("seat", "vehicle_entity", "vehicle_manufacturer"):
            self.assertEqual(recorder.keep_readings({k: "x"}, b"s"), {}, k)

    def test_a_stepped_reading_moves_against_the_value_last_written(self):
        def tel(**kw):
            return {"r": kw}
        # altitude's step is 2 % of the value last written when that is more than 5 m: 20 m at 1000.
        steps = [(0, tel(health=50.0, heading_deg=358.0, altitude_m=1000.0, oxygen_frac=0.5)),
                 (1000, tel(health=50.6, heading_deg=1.0, altitude_m=1015.0, oxygen_frac=0.505)),   # all under
                 (2000, tel(health=51.0, heading_deg=3.0, altitude_m=1019.0, oxygen_frac=0.51)),    # 3 a step
                 (3000, tel(health=51.4, heading_deg=4.0, altitude_m=1030.0, oxygen_frac=0.515)),   # altitude
                 (4000, tel(health=52.0, heading_deg=8.0, altitude_m=1040.0, oxygen_frac=0.52)),    # vs written
                 (5000, tel(health=0.0, heading_deg=8.0, altitude_m=1040.0, oxygen_frac=0.52)),     # to 0
                 (6000, tel(health=0.2, heading_deg=8.0, altitude_m=None, oxygen_frac=0.52)),       # from 0, null
                 (7000, tel(health=0.2, heading_deg=8.0, altitude_m=1.0, oxygen_frac=0.52))]        # from null
        tel_ = self.tel_lines(steps)
        self.assertEqual([x["r"] for x in tel_], [
            {"health": 50.0, "heading_deg": 358, "altitude_m": 1000, "oxygen_frac": 0.5},
            {"health": 51.0, "heading_deg": 3, "oxygen_frac": 0.51},
            {"altitude_m": 1030},
            {"health": 52.0, "heading_deg": 8, "oxygen_frac": 0.52},
            {"health": 0.0},
            {"health": 0.2, "altitude_m": None},
            {"altitude_m": 1},
        ])

    def test_today_s_names_keep_today_s_rules(self):
        tel = self.tel_lines([(0, {"r": {"speed_mps": 0.4, "fuel_hydrogen_frac": 0.5}}),
                              (1000, {"r": {"speed_mps": 1.3, "fuel_hydrogen_frac": 0.5004}}),
                              (2000, {"r": {"speed_mps": 1.42, "fuel_hydrogen_frac": 0.501}})])
        self.assertEqual([x["r"] for x in tel], [{"speed_mps": 0.4, "fuel_hydrogen_frac": 0.5},
                                                 {"speed_mps": 1.4, "fuel_hydrogen_frac": 0.501}])


class TheOtherTree(Case):
    """K1-R4: keep_other's walk."""

    def test_numbers_and_flags_under_o_names_and_never_a_string(self):
        tree = {"actor": {"vitals": {"heart_rate": 72.456, "health": {"max": 100}}, "state": {"mode": "CANARY_WORD"},
                          "environment": {"breathable_atmosphere": True, "note": "CANARY text"}},
                "weapons": {"weapons": [{"name": "CANARY_W_123456789012", "is_powered": True, "ammo": 12},
                                        {"name": "x", "is_powered": False}],
                            "list_of_numbers": [1, 2, 3], "mixed": [{"a": 1}, 2], "empty": []},
                "CANARY Key": {"x": 1}, "Upper": 1, "9lead": 2, "ok_key": None, "big": 1 << 53,
                "huge_float": 1e15, "nan": float("nan"), "neg": -2.5e-7, "nested": {"bytes": b"CANARY"}}
        before = json.dumps(tree, default=repr, sort_keys=True)
        out = recorder.keep_other(tree)
        self.assertEqual(json.dumps(tree, default=repr, sort_keys=True), before, "the tree is only read")
        self.assertEqual(out, {"o.actor.vitals.heart_rate": 72.46, "o.actor.vitals.health.max": 100,
                               "o.actor.environment.breathable_atmosphere": True,
                               "o.weapons.weapons[0].is_powered": True, "o.weapons.weapons[0].ammo": 12,
                               "o.weapons.weapons[1].is_powered": False, "o.neg": -2.5e-07})
        self.assertNotIn(CANARY, json.dumps(out))

    def test_the_bounds(self):
        deep = {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": 1, "i": {"j": 2}}}}}}}}}
        self.assertEqual(recorder.keep_other(deep), {"o.a.b.c.d.e.f.g.h": 1}, "depth 8 kept, 9 not")
        long_key = "k" * 48
        self.assertEqual(recorder.keep_other({long_key: 1, "k" * 49: 2}), {"o." + long_key: 1})
        path = {"a" * 40: {"b" * 40: {"c" * 38: 1, "d" * 39: 2}}}            # 120 characters, and 121
        self.assertEqual(list(recorder.keep_other(path)), ["o." + "a" * 40 + "." + "b" * 40 + "." + "c" * 38])
        many = {"n%d" % i: i for i in range(300)}
        out = recorder.keep_other(many)
        self.assertEqual(len(out), recorder.OTHER_MAX_LEAVES)
        texts = dict({"s%d" % i: "x" for i in range(300)}, last=1)
        self.assertEqual(recorder.keep_other(texts), {}, "a string counts as a leaf looked at")
        wide = {"e%d" % i: {} for i in range(10000)}
        wide["zz"] = 1
        self.assertEqual(recorder.keep_other(wide), {}, "past OTHER_MAX_VISITS nothing more is looked at")
        for odd in (None, [], "x", 1, [{"a": 1}]):
            self.assertEqual(recorder.keep_other(odd), {})

    def test_a_tree_of_every_kind_at_every_depth_never_writes_a_string(self):
        def leaf(i):
            return ("CANARY%d" % i, i, i + 0.5, True, None, ["CANARY%d" % i], {"CANARY-%d" % i: "CANARY"})[i % 7]
        tree = node = {}
        for depth in range(12):
            node.update({"s": leaf(depth), "t": leaf(depth + 1), "l": [{"w": leaf(depth + 2)}, {"w": "CANARY"}]})
            node["n"] = {}
            node = node["n"]
        out = recorder.keep_other(tree)
        self.assertTrue(out)
        for k, v in out.items():
            self.assertTrue(k.startswith("o."))
            self.assertIn(type(v), (bool, int, float), k)
        self.assertNotIn(CANARY, json.dumps(out))

    def test_a_float_of_other_moves_by_its_share_and_an_int_or_a_flag_on_any_change(self):
        r = {"in_vehicle": True}

        def o(hr, p, f, n):
            return {"actor": {"vitals": {"heart_rate": hr}, "pressure": p}, "f": f, "n": n}
        steps = [(0, {"r": r, "o": o(70.0, 100.0, True, 3)}),
                 (1000, {"r": r, "o": o(79.0, 104.0, True, 3)}),     # under 10 and under 5 %: none
                 (2000, {"r": r, "o": o(80.0, 105.0, False, 3)}),    # 10 and 5 %, and the flag
                 (3000, {"r": r, "o": o(80.0, 105.0, False, 4)}),    # the int
                 (4000, {"r": r, "o": o(80.0, 0.0, False, 4)}),      # to 0
                 (5000, {"r": r})]                                   # the tree gone: each null
        tel = TheValues.tel_lines(self, steps)
        self.assertEqual([x["r"] for x in tel], [
            {"in_vehicle": True, "o.actor.vitals.heart_rate": 70.0, "o.actor.pressure": 100.0, "o.f": True, "o.n": 3},
            {"o.actor.vitals.heart_rate": 80.0, "o.actor.pressure": 105.0, "o.f": False},
            {"o.n": 4},
            {"o.actor.pressure": 0.0},
            {"o.actor.vitals.heart_rate": None, "o.actor.pressure": None, "o.f": None, "o.n": None},
        ])

    def test_o_beside_r_is_taken_and_o_of_another_shape_refused(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(0), {"r": {"in_vehicle": True}, "o": "CANARY"})
        r.emit("tel", self.at(1000), {"r": None, "o": {"a": 1}})
        self.done(r)
        tel = [x for x in self.lines() if x["k"] == "tel"]
        self.assertEqual([x["r"] for x in tel], [{"in_vehicle": True}, None])
        self.assertEqual(r.status()["refused"], 1)
        self.assertNotIn(CANARY, (self.folder / NAME).read_text(encoding="utf-8"))


class TheClosingState(Case):
    """K1-R8 to K1-R13: the writer keeps the closing state in last.json and closings.jsonl."""

    def last(self):
        return json.loads((self.folder / "last.json").read_text(encoding="utf-8"))

    def closings(self):
        p = self.folder / "closings.jsonl"
        return read_lines(p) if p.exists() else []

    def test_the_file_read_back_folds_to_last_json(self):
        from scdash import closing
        r = self.make()
        r.open("game appeared", {"rig": "on"})
        a = {"in_vehicle": True, "vehicle_class": "DRAK_Golem", "balance_auec": 250000, "health": 90.0,
             "fuel_hydrogen_frac": 0.8}
        r.emit("tel", self.at(0), {"r": a, "o": {"actor": {"vitals": {"heart_rate": 70.0}}}})
        r.emit("page", self.at(10), {"view": "travel", "where": "Levski", "ship": "Drake Golem", "state": "Flying",
                                     "balance": True, "clients": 1})
        r.emit("btn", self.at(20), {"d": "MTQ", "b": 18, "v": 1, "seq": 1, "fg": "game", "est": 1, "gap": 0})
        r.emit("log", self.at(30), {"what": "session", "first": "2026-12-03T22:20:00.000Z", "change": 1})
        r.emit("tel", self.at(1000), {"r": dict(a, balance_auec=249000)})       # o gone
        self.assertTrue(wait_until(lambda: r.status()["lines"] >= 6))
        self.clock.wall = WALL + 61
        self.clock.mono = self.at(61_000)                                      # a sync line
        self.assertTrue(wait_until(lambda: r.status()["lines"] >= 7))
        r.emit("tel", self.at(61_000), {"r": None})                            # a null r
        r.emit("tel", self.at(62_000), {"r": a})
        r.emit("tel", self.at(400_000), {"r": {k: v for k, v in a.items() if k != "health"}})   # full, drops health
        r.emit("svc", self.at(401_000), {"what": "game gone"})
        r.emit("page", self.at(402_000), {"state": "No game running", "where": None})          # the tail
        self.clock.mono = self.at(403_000)
        self.done(r)
        kinds = {x["k"] for x in self.lines()}
        self.assertTrue({"head", "tel", "page", "btn", "log", "sync", "svc", "end"} <= kinds, kinds)
        self.assertTrue(any(x["k"] == "tel" and x.get("full") and "health" not in x["r"] for x in self.lines()))
        lines = [json.loads(x) for x in (self.folder / NAME).read_bytes().split(b"\n") if x]
        folded = closing.fold(lines, name=NAME)
        last = self.last()
        self.assertEqual(folded.items(), last["items"])
        self.assertEqual(folded.recording(), last["recording"])
        self.assertEqual(last["recording"]["name"], NAME)
        self.assertEqual(last["items"]["balance_auec"]["v"], 250000)
        self.assertIsNotNone(last["recording"]["game_gone"])
        self.assertEqual(r.status()["closing_written"], last["written"])
        self.assertEqual(r.closing(), last)

    def test_last_json_at_game_gone_every_thirty_seconds_and_at_the_close(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(0), {"r": {"balance_auec": 1000}})
        self.assertTrue(wait_until(lambda: r.status()["lines"] >= 2))
        time.sleep(0.1)
        self.assertFalse((self.folder / "last.json").exists(), "not before 30 s")
        self.clock.mono = self.at(31_000)
        self.assertTrue(wait_until(lambda: (self.folder / "last.json").exists()), "30 s and changed")
        self.assertEqual(self.last()["items"]["balance_auec"]["v"], 1000)
        r.emit("tel", self.at(31_500), {"r": {"balance_auec": 2000}})
        r.emit("svc", self.at(32_000), {"what": "game gone"})
        self.assertTrue(wait_until(lambda: (self.folder / "last.json").exists()
                                   and self.last()["recording"]["game_gone"] is not None), "the beat after the mark")
        self.assertEqual(self.last()["items"]["balance_auec"]["v"], 2000)
        self.assertIsNone(self.last()["recording"]["end"])
        self.done(r)
        self.assertEqual(self.last()["recording"]["why"], "test over")
        self.assertEqual(len(self.closings()), 1)

    def test_a_recording_carries_the_items_before_it_forward(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(0), {"r": {"balance_auec": 1000, "health": 80.0}})
        r.close("game gone")
        self.clock.mono, self.clock.wall = self.at(5000), WALL + 5
        r.open("game appeared", {})
        r.emit("tel", self.at(6000), {"r": {"health": 70.0}})
        self.done(r)
        last = self.last()
        self.assertEqual(last["items"]["balance_auec"], {"v": 1000, "t": WALL_MS, "s": WALL_MS},
                         "never seen by the second: its old value and times")
        self.assertEqual(last["items"]["health"]["v"], 70.0)
        self.assertEqual(len(self.closings()), 2)
        self.assertNotIn("balance_auec", self.closings()[1]["items"], "a closing line holds its own items only")
        # A new recorder (a restart of the service) starts from last.json.
        r2 = self.make()
        self.clock.mono, self.clock.wall = self.at(9000), WALL + 9
        r2.open("game appeared", {})
        self.done(r2)
        self.assertEqual(self.last()["items"]["balance_auec"], {"v": 1000, "t": WALL_MS, "s": WALL_MS})

    def test_the_recording_the_service_died_in_gets_its_closing_line_at_the_next_open(self):
        self.folder.mkdir()
        died = {"v": 1, "written": WALL_MS - 5000,
                "recording": {"name": "run-2026-12-03T20-00-00-000Z.jsonl", "start": WALL_MS - 9000, "tz": "-08:00",
                              "game_gone": None, "end": None, "why": None},
                "items": {"balance_auec": {"v": 4242, "t": WALL_MS - 6000}, "old": {"v": 1, "t": WALL_MS - 99999}}}
        (self.folder / "last.json").write_text(json.dumps(died), encoding="utf-8")
        r = self.make()
        r.open("game appeared", {})
        self.done(r)
        lines = self.closings()
        self.assertEqual([x["recording"]["name"] for x in lines], [died["recording"]["name"], NAME])
        self.assertEqual(lines[0]["items"], {"balance_auec": {"v": 4242, "t": WALL_MS - 6000, "s": None}})
        self.assertEqual(self.last()["items"]["balance_auec"]["v"], 4242, "carried forward")

    def test_the_line_of_the_recording_the_service_died_in_is_appended_once(self):
        """Review K1 finding F5: a service that died again before last.json was written anew appended the
        line of the recording it first died in again at every start."""
        self.folder.mkdir()
        died = {"v": 1, "written": WALL_MS - 5000,
                "recording": {"name": "run-2026-12-03T20-00-00-000Z.jsonl", "start": WALL_MS - 9000, "tz": None,
                              "game_gone": None, "end": None, "why": None},
                "items": {"balance_auec": {"v": 4242, "t": WALL_MS - 6000}}}
        (self.folder / "last.json").write_text(json.dumps(died), encoding="utf-8")
        r1 = self.make()
        r1.open("game appeared", {})
        self.assertTrue(wait_until(lambda: len(self.closings()) == 1))
        with mock.patch.object(recorder.Recorder, "_end_closing", lambda self_, rec: None):
            self.finish(r1)                                  # dies: last.json is not written anew
        self.assertEqual(json.loads((self.folder / "last.json").read_text(encoding="utf-8")), died)
        self.clock.mono, self.clock.wall = self.at(5000), WALL + 5
        r2 = self.make()
        r2.open("game appeared", {})
        self.done(r2)
        names = [x["recording"]["name"] for x in self.closings()]
        self.assertEqual(names, [died["recording"]["name"], recorder.recording_name(WALL_MS + 5000)])
        # another recording that died is appended, as before
        died2 = dict(died, written=WALL_MS + 6000, recording=dict(died["recording"], name="run-2026-12-03T21-00-00-000Z.jsonl"))
        (self.folder / "last.json").write_text(json.dumps(died2), encoding="utf-8")
        self.clock.mono, self.clock.wall = self.at(9000), WALL + 9
        r3 = self.make()
        r3.open("game appeared", {})
        self.done(r3)
        self.assertEqual([x["recording"]["name"] for x in self.closings()][2:],
                         [died2["recording"]["name"], recorder.recording_name(WALL_MS + 9000)])

    def test_a_full_last_json_never_keeps_this_recordings_names_out(self):
        """Review K1 finding F1 (probe p_fold.py case_cap): with MAX_ITEMS names carried in last.json, a new
        recording's balance reached neither last.json nor `last`'s check, which then reported a false
        disagreement."""
        from scdash import closing, lastread
        self.folder.mkdir()
        base = {"o.x.n%04d" % i: {"v": i, "t": 1000} for i in range(closing.MAX_ITEMS)}
        (self.folder / "last.json").write_text(json.dumps({"v": 1, "written": 1000, "recording": None, "items": base}),
                                               encoding="utf-8")
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(0), {"r": {"health": 90.0, "balance_auec": 123}})
        self.done(r)
        last = self.last()
        self.assertEqual((last["items"]["balance_auec"]["v"], last["items"]["health"]["v"]), (123, 90.0))
        self.assertEqual(len(last["items"]), closing.MAX_ITEMS)
        doc = lastread.gather(self.data)
        self.assertEqual(doc["problems"], [])
        self.assertEqual(doc["items"]["balance_auec"]["v"], 123)

    def test_last_json_is_not_written_again_while_nothing_changed(self):
        """Mutant R12 of review K1: last.json written every RECORD_LAST_SECONDS even when the closing state
        had not changed."""
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(0), {"r": {"balance_auec": 1000}})
        r.emit("svc", self.at(1000), {"what": "game gone"})      # every item stops: nothing held moves with time
        self.assertTrue(wait_until(lambda: r.status()["closing_written"] is not None))
        first = r.status()["closing_written"]
        for s in (31, 62, 95, 130):
            self.clock.mono, self.clock.wall = self.at(s * 1000), WALL + s
            woke = r.status()["wakeups"]
            self.assertTrue(wait_until(lambda: r.status()["wakeups"] >= woke + 3))
        self.assertTrue(any(x["k"] == "sync" for x in self.lines()), "the beats ran")
        self.assertEqual(r.status()["closing_written"], first)
        self.assertEqual(self.last()["written"], first)
        r.emit("svc", self.at(130_500), {"what": "game appeared"})
        r.emit("tel", self.at(130_600), {"r": {"balance_auec": 2000}})
        self.clock.mono, self.clock.wall = self.at(161_000), WALL + 161
        self.assertTrue(wait_until(lambda: r.status()["closing_written"] != first), "a change is written at 30 s")
        self.done(r)

    def test_a_last_json_over_its_limit_is_not_read(self):
        """Mutant R21 of review K1: the first open read last.json whatever its size."""
        self.folder.mkdir()
        text = json.dumps({"v": 1, "written": 1, "recording": None, "items": {"balance_auec": {"v": 5, "t": 1}}})
        for limit, carried in ((len(text) - 1, False), (len(text), True)):
            (self.folder / "last.json").write_text(text, encoding="utf-8")
            self.clock.wall += 10
            with mock.patch.object(recorder, "LAST_MAX_BYTES", limit):
                r = self.make()
                r.open("game appeared", {})
                self.done(r)
            self.assertEqual("balance_auec" in self.last()["items"], carried, limit)

    def test_closings_is_cut_to_its_newest_half(self):
        self.folder.mkdir()
        old = b"".join(b'{"v":1,"n":%d,"pad":"%s"}\n' % (i, b"x" * 980) for i in range(10))
        (self.folder / "closings.jsonl").write_bytes(old)
        with mock.patch.object(recorder, "CLOSINGS_MAX_BYTES", len(old) + 100):
            r = self.make()
            r.open("game appeared", {})
            self.done(r)
        lines = self.closings()
        self.assertEqual([x.get("n") for x in lines], [5, 6, 7, 8, 9, None])

    def test_closings_never_ends_over_its_limit(self):
        """Review K1 finding F3: the file was cut only when already over the limit before an append, so it
        could end over the readers' limit by one line, and `last --list` then read none of it."""
        self.folder.mkdir()
        old = b"".join(b'{"v":1,"n":%d,"pad":"%s"}\n' % (i, b"x" * 980) for i in range(10))
        (self.folder / "closings.jsonl").write_bytes(old)
        limit = 3000
        with mock.patch.object(recorder, "CLOSINGS_MAX_BYTES", limit):
            for i in range(8):
                self.clock.mono, self.clock.wall = self.at(i * 10_000), WALL + i * 10
                r = self.make()
                r.open("game appeared", {})
                r.emit("tel", self.at(i * 10_000 + 1), {"r": {"balance_auec": 1000 + i, "health": 90.0}})
                self.done(r)
                size = (self.folder / "closings.jsonl").stat().st_size
                self.assertLessEqual(size, limit, i)
                if i == 0:
                    self.assertEqual([x.get("n") for x in self.closings()], [8, 9, None])
        self.assertEqual(self.closings()[-1]["items"]["balance_auec"]["v"], 1007)

    def test_a_closing_line_over_the_limit_alone_is_not_kept(self):
        with mock.patch.object(recorder, "CLOSINGS_MAX_BYTES", 50):
            r = self.make()
            r.open("game appeared", {})
            self.done(r)
        self.assertFalse((self.folder / "closings.jsonl").exists())
        self.assertTrue((self.folder / "last.json").exists())
        self.assertEqual(self.log.count("a closing line could not be kept (ValueError)"), 1)

    def test_no_closings_file_with_q2_s_answer_b(self):
        with mock.patch.object(recorder, "RECORD_CLOSINGS", False):
            r = self.make()
            r.open("game appeared", {})
            self.done(r)
        self.assertFalse((self.folder / "closings.jsonl").exists())
        self.assertTrue((self.folder / "last.json").exists())

    def test_a_failed_write_is_counted_said_once_and_closes_nothing(self):
        from scdash import service
        r = self.make()
        with mock.patch.object(service, "atomic_write", side_effect=OSError("CANARY disk")):
            r.open("game appeared", {})
            r.emit("tel", self.at(0), {"r": {"balance_auec": 987654321}})
            r.emit("svc", self.at(1000), {"what": "game gone"})
            self.assertTrue(wait_until(lambda: r.status()["errors"] >= 2))
            self.clock.mono = self.at(40_000)
            r.emit("tel", self.at(40_000), {"r": {"balance_auec": 5}})
            self.assertTrue(wait_until(lambda: r.status()["errors"] >= 3), "tried again at the next due moment")
            self.assertTrue(r.status()["open"], "the recording stays open")
        self.assertEqual(self.log.count("the closing state could not be written (OSError)"), 1)
        self.assertIsNone(r.status()["closing_written"])
        self.done(r)
        self.assertTrue((self.folder / "last.json").exists(), "written at the close once the disk works")
        self.assertEqual(self.lines()[-1]["k"], "end")

    def test_never_through_a_link(self):
        if sys.platform != "win32":
            self.skipTest("junctions are Windows'")
        self.folder.mkdir()
        target = self.root / "elsewhere"
        target.mkdir()
        junction(target, self.folder / "last.json")
        junction(target, self.folder / "closings.jsonl")
        r = self.make()
        r.open("game appeared", {})
        r.emit("tel", self.at(0), {"r": {"balance_auec": 1}})
        self.done(r)
        self.assertEqual(os.listdir(target), [])
        self.assertEqual(self.log.count("last.json is a junction or a link"), 1)
        self.assertEqual(self.log.count("closings.jsonl is a junction or a link"), 1)
        self.assertGreaterEqual(r.status()["errors"], 2)

    def test_no_value_in_status_or_the_log(self):
        from scdash import service
        r = self.make()
        with mock.patch.object(service, "atomic_write", side_effect=OSError("x")):
            r.open("game appeared", {})
            r.emit("tel", self.at(0), {"r": {"balance_auec": 987654321}})
            r.emit("svc", self.at(10), {"what": "game gone"})
            self.assertTrue(wait_until(lambda: r.status()["errors"] >= 2))
        self.done(r)
        self.assertNotIn("987654321", json.dumps(r.status()))
        self.assertNotIn("987654321", json.dumps(self.log.lines))

    def test_no_text_of_the_stream_reaches_any_file(self):
        r = self.make()
        r.open("game appeared", {})
        readings = {"seat": "CANARY seat", "vehicle_entity": "CANARY_entity_1", "vehicle_manufacturer": "CANARY m",
                    "weapon_preset": "CANARY preset", "vehicle_class": "CANARY class", "balance_auec": 1}
        other = {"actor": {"state": {"word": "CANARYWORD", "note": "a CANARY text"}},
                 "comms": {"messages": [{"text": "CANARY in a list", "n": 1}]},
                 "map": {"CANARY key": {"x": 1}, "canary_KEY": 2},
                 "weapons": {"weapons": [{"name": "CANARY_123456789012", "is_powered": True}]}}
        r.emit("tel", self.at(0), {"r": readings, "o": other})
        r.emit("svc", self.at(10), {"what": "game gone"})
        self.done(r)
        for name in (NAME, "last.json", "closings.jsonl"):
            raw = (self.folder / name).read_text(encoding="utf-8")
            self.assertNotIn(CANARY, raw.upper(), name)
        self.assertIn("o.weapons.weapons[0].is_powered", self.last()["items"])


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------- stage RC1: the eleven keys' rules

RC1_GOOD = {"held": 3, "pinned": True, "obj": [1, 4], "ended": "Complete", "tally": [2, 0, 1], "brief": True,
            "site": ["Indoors", "No people of the site's own"], "manifest": [3, 8, 2, 1], "trades": 4, "bought": True,
            "cards": 2}


def fullest():
    """Every key of the projection set, the band whole, 64 scan figures and 64 alerts, `site` at its
    bound: the largest `page` line the service can send."""
    band = {k: "x" for k in recorder.BAND_KEYS}
    band.update(dash=False, power=[1, 0, 1, 1, 0, 1, 1, 0])
    out = dict(RC1_GOOD, view="cargo", auto="cargo", rule="bought", picked=False, state="In game",
               where="W" * recorder.PAGE_TEXT, ship="Drake Golem", mode="SCM", master="SCM", op="GUN", stale=False,
               verified=True, balance=True, band=band, alerts=["k%d:warn" % i for i in range(recorder.PAGE_LIST)],
               clients=2, scan=["%d" % (1000 + i) for i in range(recorder.PAGE_LIST)],
               site=["Indoors"] * recorder.PAGE_SITE, held=recorder.PAGE_COUNT, run=True, guild=["generators", "yellow", True])
    assert set(out) == recorder.PAGE_KEYS
    return out


class ProjectionGate(Case):
    """Stage RC1: the writer refuses a value of another type or out of bounds in each of the
    eleven keys of ruling U126, counts it, and writes the line's other keys; the fullest projection is
    written whole."""

    BAD = [("a text for held", "held", "3"), ("12 for ended", "ended", 12),
           ("a title for ended", "ended", "CANARY CONTRACT TITLE"), ("a float for cards", "cards", 2.5),
           ("a list of five for tally", "tally", [1, 2, 3, 4, 5]), ("a number over 9999", "held", 10000),
           ("a number over 9999 in a list", "manifest", [1, 10000, 0, 0]), ("a bool for a count", "trades", True),
           ("a count for a bool", "pinned", 1), ("a text for a bool", "bought", "yes"),
           ("a nested list", "obj", [[1], 2]), ("a figure in site", "site", ["Indoors", 3]),
           ("nine site words", "site", ["w"] * 9), ("a path in site", "site", ["C:/" "Users/CANARY"]),
           ("an object for obj", "obj", {"done": 1}), ("an extra key title", "title", "CANARY CONTRACT TITLE")]

    def test_each_bad_value_is_a_fault_and_the_others_stand(self):
        for why, key, bad in self.BAD:
            with self.subTest(why):
                faults = [0]
                out = recorder._page(dict(RC1_GOOD, **{key: bad}), faults)
                self.assertEqual(faults[0], 1)
                self.assertNotIn(key, out)
                self.assertEqual(out, {k: v for k, v in RC1_GOOD.items() if k != key})

    def test_each_null_is_taken(self):
        faults = [0]
        self.assertEqual(recorder._page(dict.fromkeys(RC1_GOOD), faults), dict.fromkeys(RC1_GOOD))
        self.assertEqual(faults[0], 0)

    def test_a_bad_line_is_written_without_its_bad_value(self):
        r = self.make()
        r.open("game appeared", {})
        r.emit("page", self.at(1), dict(RC1_GOOD, view="cargo", ended="CANARY CONTRACT TITLE", title="CANARY CONTRACT TITLE"))
        self.done(r)
        self.assertNotIn(b"CANARY", (self.folder / NAME).read_bytes())
        page = [{k: v for k, v in x.items() if k not in ("t", "m", "k", "full")} for x in self.lines() if x["k"] == "page"]
        self.assertEqual(page, [dict({k: v for k, v in RC1_GOOD.items() if k != "ended"}, view="cargo")])
        self.assertEqual(r.status()["refused"], 2, "the title for ended, the key title")

    def test_the_fullest_projection_is_written_whole(self):
        """The bound: PAGE_FIELDS (40) counts an object's keys (the band, 11), not the line's 30 keys (28,
        part R's `run` and plan T1127's `guild`), so it did not move in RC1."""
        self.assertEqual((recorder.PAGE_FIELDS, len(recorder.BAND_KEYS), len(recorder.PAGE_KEYS)), (40, 11, 30))
        r = self.make()
        r.open("game appeared", {})
        r.emit("page", self.at(1), fullest())
        self.done(r)
        page = [{k: v for k, v in x.items() if k not in ("t", "m", "k", "full")} for x in self.lines() if x["k"] == "page"]
        self.assertEqual(page, [fullest()])
        self.assertEqual(r.status()["refused"], 0)