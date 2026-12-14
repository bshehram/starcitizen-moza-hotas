"""The actions list's start-up step: the record and its rule, the child and its exit codes, its time limit and the service's
wait, the step's own publish, the switch, links on the way, what the service reads from the list,
a replay, `status`.

No test here starts the real builder: the step runs a copy of tests/actions_standin.py, which reads
no game file, and the "game folder" is a temporary one with two small files in it. Every test has
its own folders and a free port; none touches dashboard/data, port 47826 or the real Data.p4k."""
import contextlib
import getpass
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import actions, config, server, service, winutil
from test_service import Case, NothingEndsAProcess, Probe, make_junction, run_in_thread, settings

VERSION = "4.10.201.48085"


def a_list(version=VERSION, generated="2026-11-28", game_read=True, meta=None):
    """A list as far as the service reads one (`_meta`), in the builder's shape."""
    m = {"schema": 1, "generated": generated, "game_read": game_read,
         "build": {"version": version, "branch": "sc-alpha-4.10.0", "change": "1", "date": "Wed Nov 18 2026"}}
    if meta is not None:
        m = meta
    return (json.dumps({"_meta": m, "scopes": [], "groups": []}, indent=1) + "\n").encode("utf-8")


def bump(path, size=False):
    """Change a file's time by a second, or its size by a byte."""
    if size:
        with open(path, "ab") as f:
            f.write(b" ")
        return
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


class StepFiles(Case):
    """A data folder (the Case's), a game folder with a fake archive and build file, a profile, a
    rig file, a copy of the stand-in as the builder, and the stand-in's plan."""

    def setUp(self):
        super().setUp()
        d = self.inst.dir
        self.live = d / "live"
        self.live.mkdir()
        (self.live / "Data.p4k").write_bytes(b"not an archive: the stand-in reads no game file")
        (self.live / "build_manifest.id").write_bytes(b'{"Data": {"Version": "%s"}}' % VERSION.encode())
        self.profile = d / "profile.xml.txt"          # never an .xml name (the game lists .xml profiles)
        self.profile.write_text("<ActionMaps/>\n", encoding="utf-8")
        self.rig = d / "rig.json"
        self.rig.write_text("{}\n", encoding="utf-8")
        # stage K4: the saved profile (absent until a test writes it; never an .xml name) and the hand table
        self.saved = d / "saved-actionmaps.xml.txt"
        self.lists = d / "keys.hand.json"
        self.lists.write_text("{}\n", encoding="utf-8")
        self.builder = d / "standin.py"
        shutil.copyfile(h.ACTIONS_STANDIN, self.builder)
        self.planfile = d / "standin-plan.json"
        self.callsfile = d / "calls.jsonl"
        self.sources = d / "lists"
        self.sources.mkdir()
        self.listfile = actions.list_path(self.inst.data)
        self.recordfile = actions.record_path(self.inst.data)
        env = mock.patch.dict(os.environ, {"SCDASH_STANDIN": str(self.planfile)})
        env.start()
        self.addCleanup(env.stop)
        self.blocks, self.errors, self.steps = [], [], []
        self.handler = ListHandler()
        self.log = logging.getLogger("test-actions-%x" % id(self))
        self.log.propagate = False
        self.log.setLevel(logging.DEBUG)
        self.log.addHandler(self.handler)
        self.plan()

    def tearDown(self):
        # The services first (a step's late line then finds the service stopping, and logs no
        # failure to a closed log), then the children the tests made the steps start.
        for svc, t in getattr(self, "running", ()):
            svc.request_stop()
            t.join(30)
        for s in self.steps:
            if s.child is not None:
                h.end_popen(s.child)
        for svc in self.services:
            a = getattr(svc, "_actions", None)
            if a is not None and a.child is not None:
                h.end_popen(a.child)
        self.log.removeHandler(self.handler)
        super().tearDown()

    def plan(self, **kw):
        p = {"calls": str(self.callsfile)}
        p.update(kw)
        self.planfile.write_text(json.dumps(p), encoding="utf-8")

    n_given = 0

    def give(self, data):
        """A file for the stand-in to copy to --out."""
        self.n_given += 1
        p = self.sources / ("list%d.json" % self.n_given)
        p.write_bytes(data)
        return str(p)

    def linked(self, path):
        return service.link_on_the_way(self.inst.data, path, include_self=True) is not None

    def error(self, where):
        self.errors.append((where, traceback.format_exc()))

    def step(self, build_seconds=20, grace=2, stopping=None, ready=None):
        s = actions.Step(self.inst.data, self.live, self.builder, self.log, publish=self.blocks.append,
                         linked=self.linked, write=service.write_json, error=self.error,
                         ready=ready or (lambda: True), stopping=stopping or (lambda: False),
                         profile=self.profile, rig=self.rig, build_seconds=build_seconds, grace=grace,
                         saved=self.saved, lists=self.lists)
        self.steps.append(s)
        return s

    def run_step(self, **kw):
        s = self.step(**kw)
        s.start()
        s.thread.join(30)
        self.assertFalse(s.thread.is_alive(), "the step ended")
        self.assertEqual(self.errors, [])
        return s

    def calls(self, phase="start"):
        try:
            lines = self.callsfile.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        return [c for c in map(json.loads, lines) if c["phase"] == phase]

    def record(self):
        return service.read_json(self.recordfile)

    def built(self, data=None):
        """One build that leaves a current record: `built`, with every input."""
        self.plan(copy=self.give(data or a_list()))
        s = self.run_step()
        self.assertEqual(s.block["state"], "ready", s.block)
        self.assertEqual(self.record()["result"], "built")
        self.assertIn("inputs", self.record())
        return s

    def stats(self):
        out = {k: [os.stat(p).st_size, os.stat(p).st_mtime_ns] for k, p in
               (("manifest", self.live / "build_manifest.id"), ("archive", self.live / "Data.p4k"),
                ("profile", self.profile), ("rig", self.rig), ("builder", self.builder), ("lists", self.lists))}
        out["saved"] = [os.stat(self.saved).st_size, os.stat(self.saved).st_mtime_ns] if self.saved.exists() else None
        return out


# ---------------------------------------------------------------------------- the rule (15, 16, 23)

class Keep(StepFiles):
    def test_15_a_current_record_starts_no_child(self):
        self.built()
        n = len(self.calls())
        s = self.run_step()
        self.assertEqual(len(self.calls()), n, "no child")
        self.assertIsNone(s.child)
        self.assertEqual(s.block, {"state": "ready", "rev": 0, "has_list": True, "build": VERSION,
                                   "generated": "2026-11-28", "reason": None})
        self.assertEqual(s.outcome["result"], "built", "status shows the record's result")
        self.assertEqual([b["state"] for b in self.blocks[-2:]], ["checking", "ready"], "never building")
        self.assertTrue(self.blocks[-2]["has_list"], "the first block says a list is there")
        self.assertTrue(any("no build" in ln for ln in self.handler.lines))


class Build(StepFiles):
    """Anything but a current record: exactly one child."""

    def cases(self):
        rec = lambda: self.recordfile                                    # noqa: E731
        lst = lambda: self.listfile                                      # noqa: E731

        def edit(**kw):
            def do():
                r = self.record()
                for k, v in kw.items():
                    if k == "list_game_read":
                        r["list"]["game_read"] = v
                    else:
                        r[k] = v
                service.write_json(rec(), r)
            return do
        return [
            ("no record", lambda: rec().unlink()),
            ("no list", lambda: lst().unlink()),
            ("the profile's size", lambda: bump(self.profile, size=True)),
            ("the rig file's time", lambda: bump(self.rig)),
            ("the builder's time", lambda: bump(self.builder)),
            ("the archive's size", lambda: bump(self.live / "Data.p4k", size=True)),
            ("the archive's time", lambda: bump(self.live / "Data.p4k")),
            ("the build file's time", lambda: bump(self.live / "build_manifest.id")),
            ("the build file gone", lambda: (self.live / "build_manifest.id").unlink()),
            ("the list's size", lambda: bump(lst(), size=True)),
            ("the list's time", lambda: bump(lst())),
            ("a record of kept-game", edit(result="kept-game")),
            ("a record of failed", edit(result="failed")),
            ("a record whose list was not read from the game", edit(list_game_read=False)),
        ]

    def test_16_each_change_starts_exactly_one_child(self):
        for name, change in self.cases():
            with self.subTest(name):
                shutil.rmtree(self.listfile.parent, ignore_errors=True)
                (self.live / "build_manifest.id").write_bytes(b'{"Data": {"Version": "%s"}}' % VERSION.encode())
                self.built()
                n = len(self.calls())
                change()
                s = self.run_step()
                self.assertEqual(len(self.calls()), n + 1, "one child")
                self.assertIn(s.block["state"], ("ready", "failed"))

    def test_23_a_damaged_record_is_treated_as_absent(self):
        bad = [b"{not json", b"[1, 2]", json.dumps({"schema": 2, "result": "built"}).encode(),
               json.dumps({"schema": True, "result": "built"}).encode(), b"\xff\xfe", b"{" * 5000 + b"}" * 5000,
               b" " * (actions.RECORD_MAX + 10)]
        for raw in bad:
            with self.subTest(raw=raw[:30]):
                self.built()
                r = self.record()
                if raw.startswith(b"{\"schema\": 2"):
                    r["schema"] = 2
                    raw = json.dumps(r).encode()
                self.recordfile.write_bytes(raw)
                n = len(self.calls())
                s = self.run_step()
                self.assertEqual(len(self.calls()), n + 1)
                self.assertEqual(s.block["state"], "ready")
                self.assertEqual(self.record()["result"], "built", "written anew")
        good = self.record()
        for field, value in (("result", "bogus"), ("code", "0"), ("took_ms", -1), ("inputs", {"profile": [1, 2]})):
            with self.subTest(field=field):
                r = json.loads(json.dumps(good))
                r[field] = value
                service.write_json(self.recordfile, r)
                self.assertIsNone(actions.read_record(self.recordfile), "%s of the wrong kind" % field)
        r = json.loads(json.dumps(good))
        r["list"]["size"] = "big"
        service.write_json(self.recordfile, r)
        self.assertIsNone(actions.read_record(self.recordfile), "a field of the wrong type")
        service.write_json(self.recordfile, good)
        self.assertEqual(actions.read_record(self.recordfile), good)


# ---------------------------------------------------------------------------- results (17, 18)

class Results(StepFiles):
    def test_17_built_records_the_list_and_the_inputs_before_the_child(self):
        stats = self.stats()
        s = self.built()
        rec = self.record()
        st = os.stat(self.listfile)
        self.assertEqual(s.block, {"state": "ready", "rev": 1, "has_list": True, "build": VERSION,
                                   "generated": "2026-11-28", "reason": None})
        self.assertEqual(rec["code"], 0)
        self.assertEqual((rec["list"]["size"], rec["list"]["mtime_ns"]), (st.st_size, st.st_mtime_ns))
        self.assertEqual(rec["list"]["build"], VERSION)
        self.assertTrue(rec["list"]["game_read"])
        self.assertEqual(rec["inputs"], stats)
        self.assertIsInstance(rec["took_ms"], int)
        self.assertEqual([b["state"] for b in self.blocks], ["checking", "building", "ready"])
        self.assertEqual(s.child.returncode, 0)
        self.assertEqual(self.calls()[0]["argv"], ["actions", "--p4k", str(self.live / "Data.p4k"), "--mapping",
                                                    str(self.profile), "--rig", str(self.rig), "--out",
                                                    str(self.listfile), "--lists", str(self.lists), "--saved",
                                                    str(self.saved), "--time-limit", "20"])

    def test_17_kept_game_keeps_the_inputs_of_the_last_built(self):
        self.built()
        before = self.record()["inputs"]
        bump(self.profile)
        self.plan(copy=self.give(a_list(game_read=False, generated="2026-11-29")))
        s = self.run_step()
        rec = self.record()
        self.assertEqual(s.block["state"], "ready")
        self.assertEqual(s.block["generated"], "2026-11-29")
        self.assertEqual(s.block["rev"], 1)
        self.assertEqual(rec["result"], "kept-game")
        self.assertEqual(rec["inputs"], before, "not the profile as it is now")
        self.assertFalse(rec["list"]["game_read"])
        n = len(self.calls())
        self.run_step()
        self.assertEqual(len(self.calls()), n + 1, "the next start builds again")

    def test_17_kept_game_with_no_built_before_records_no_inputs(self):
        self.plan(copy=self.give(a_list(game_read=False)))
        s = self.run_step()
        self.assertEqual(s.block["state"], "ready")
        self.assertEqual(self.record()["result"], "kept-game")
        self.assertNotIn("inputs", self.record())

    def test_17_a_list_left_alone_by_the_builder_is_ready(self):
        """The builder leaves a list that would not change alone (exit 0, same bytes, same time)."""
        self.built()
        bump(self.rig)
        self.plan()                                   # exit 0, writes nothing
        s = self.run_step()
        self.assertEqual(s.block["state"], "ready")
        self.assertEqual(s.block["rev"], 0, "the list was not replaced")
        self.assertEqual(self.record()["result"], "built")

    def test_18_every_failure_keeps_the_list_and_the_inputs(self):
        cases = [(11, "no-game"), (12, "no-zstd"), (13, "no-rig"), (14, "no-profile"), (15, "busy"), (16, "error"),
                 (17, "timeout"), (1, "error"), (2, "error"), (9, "error"), (10, "error"), (255, "error")]
        self.built()
        old = self.listfile.read_bytes()
        inputs = self.record()["inputs"]
        for code, reason in cases:
            with self.subTest(code=code):
                bump(self.rig)
                self.plan(code=code)
                s = self.run_step()
                self.assertEqual(s.block["state"], "failed")
                self.assertEqual(s.block["reason"], reason)
                self.assertTrue(s.block["has_list"])
                self.assertEqual(s.block["build"], VERSION, "the last good list's build")
                self.assertEqual(self.listfile.read_bytes(), old)
                rec = self.record()
                self.assertEqual(rec["result"], "failed")
                self.assertEqual(rec["code"], code)
                self.assertEqual(rec["inputs"], inputs, "the last built's, so the next start builds")
                self.assertEqual(s.child.returncode, code)

    def test_18_exit_0_without_a_list_is_an_error(self):
        self.plan()
        s = self.run_step()
        self.assertFalse(self.blocks[0]["has_list"], "no list at the start")
        self.assertEqual((s.block["state"], s.block["reason"], s.block["has_list"]), ("failed", "error", False))
        self.assertEqual(self.record()["result"], "failed")
        self.assertIsNone(self.record()["list"])

    def test_18_no_list_and_no_game(self):
        self.plan(code=11)
        s = self.run_step()
        self.assertEqual((s.block["state"], s.block["reason"], s.block["has_list"]), ("failed", "no-game", False))

    def test_no_builder_starts_no_child(self):
        self.builder.unlink()
        s = self.run_step()
        self.assertEqual((s.block["state"], s.block["reason"]), ("failed", "no-builder"))
        self.assertIsNone(s.child)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.record()["result"], "failed")

    def test_no_live_folder_is_no_game_without_a_child(self):
        s = actions.Step(self.inst.data, None, self.builder, self.log, publish=self.blocks.append,
                         linked=self.linked, write=service.write_json, error=self.error, ready=lambda: True,
                         stopping=lambda: False, profile=self.profile, rig=self.rig)
        s.start()
        s.thread.join(10)
        self.assertEqual((s.block["state"], s.block["reason"]), ("failed", "no-game"))
        self.assertIsNone(s.child)

    def test_the_run_never_runs_twice(self):
        self.plan(copy=self.give(a_list()))
        s = self.run_step()
        s.run_once()
        s.start()
        self.assertEqual(len(self.calls()), 1)


# ---------------------------------------------------------------------------- the time limit (19)

class TimeLimit(StepFiles):
    def test_19_a_child_that_honors_its_limit_ends_itself(self):
        self.plan(sleep=30, honor_limit=True, copy=self.give(a_list()))
        t0 = time.monotonic()
        s = self.run_step(build_seconds=1, grace=5)
        self.assertLess(time.monotonic() - t0, 5.5)
        self.assertEqual((s.block["state"], s.block["reason"]), ("failed", "timeout"))
        self.assertEqual(s.child.returncode, 17, "it ended itself")
        self.assertEqual(self.record()["code"], 17)
        self.assertFalse(self.listfile.exists(), "nothing half-written")
        self.assertEqual(self.calls()[0]["argv"][-2:], ["--time-limit", "1"])

    def test_19_a_child_that_ignores_it_is_no_longer_waited_for(self):
        self.plan(sleep=60, honor_limit=False)
        t0 = time.monotonic()
        s = self.run_step(build_seconds=0.5, grace=0.5)
        waited = time.monotonic() - t0
        self.assertLess(waited, 4.0)
        self.assertGreaterEqual(waited, 0.9)
        self.assertEqual((s.block["state"], s.block["reason"]), ("failed", "timeout"))
        self.assertIsNone(s.child.poll(), "the step did not end it")
        self.assertIsNone(self.record()["code"])
        self.assertTrue(any("pid %d" % s.child.pid in ln for ln in self.handler.lines), "the pid is logged")
        h.end_popen(s.child)                          # the test ends what it made the step start
        self.assertTrue(h.wait_until(lambda: s.child.stdout.closed and s.child.stderr.closed, 5),
                        "the pipes are closed once the child's ends are")
        for tail in s.tails:
            tail.join(5)
            self.assertFalse(tail.is_alive())


# ---------------------------------------------------------------------------- what the service reads (34)

class ListFacts(StepFiles):
    def test_34_what_is_taken_from_the_list(self):
        big = a_list()[:-2] + b', "pad": "' + b"x" * (config.MAX_RIG_FILE_BYTES + 10) + b'"}\n'
        cases = [
            ("over 1 MiB", big, ("failed", "error")),
            ("not JSON", b"{this is not json", ("failed", "error")),
            ("_meta a list", a_list(meta=[1, 2]), ("failed", "error")),
            ("version a number", a_list(meta={"build": {"version": 4}, "generated": "x", "game_read": True}),
             ("failed", "error")),
            ("game_read a string", a_list(meta={"build": {"version": "v"}, "generated": "x", "game_read": "yes"}),
             ("failed", "error")),
            ("deep", b"[" * 100000 + b"]" * 100000, ("failed", "error")),
        ]
        for name, data, want in cases:
            with self.subTest(name):
                shutil.rmtree(self.listfile.parent, ignore_errors=True)
                self.plan(copy=self.give(data))
                s = self.run_step()
                self.assertEqual((s.block["state"], s.block["reason"]), want)
                service.json_text({"actions": s.block})          # the message can always be written
        shutil.rmtree(self.listfile.parent, ignore_errors=True)
        self.plan(copy=self.give(a_list(version="4" * 2000 + "\u202e\x07", generated="\ud800" * 3)))
        s = self.run_step()
        self.assertEqual(s.block["state"], "ready")
        self.assertEqual(s.block["build"], "4" * 40, "cut to 40")
        text = service.json_text({"actions": s.block})
        json.loads(text)
        self.assertNotIn("\ud800", text)

    def test_the_route_rule_decides_has_list(self):
        self.listfile.parent.mkdir(parents=True)
        self.listfile.write_bytes(a_list())
        self.assertIsNotNone(actions.served_signature(self.listfile))
        hard = self.listfile.with_name("other.json")
        os.link(self.listfile, hard)
        self.assertIsNone(actions.served_signature(self.listfile), "a file with two names is not served")
        self.assertIsNone(actions.read_served(self.listfile))


# ---------------------------------------------------------------------------- the service (20, 21, 22, 31, 33, 37)

class ServiceFiles(StepFiles):
    """The step inside a real Service, run in this process on a free port, with the stand-in."""

    def up(self, running=False, script=True, **kw):
        self.inst.write_log(h.log_bytes())
        env = {h.ACTIONS_ENV: str(self.builder) if script else "off"}
        kw.setdefault("live", str(self.live))
        with mock.patch.dict(os.environ, env):
            svc = self.make(running=running, **kw)
        if svc._actions is not None:
            svc._actions.profile, svc._actions.rig = self.profile, self.rig
            svc._actions.build_seconds, svc._actions.grace = 20, 2
        return svc

    def go(self, svc):
        t, out = run_in_thread(svc)
        self.running = getattr(self, "running", []) + [(svc, t)]     # halted first in tearDown
        port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 15)
        self.assertTrue(port)
        return t, port

    def halt(self, svc, t):
        svc.request_stop()
        t.join(30)

    def message(self, port):
        st = h.state(port)
        return st or {}

    def block(self, port):
        return (self.message(port).get("service") or {}).get("actions")

    def service_log(self):
        try:
            return (self.inst.data / "service.log").read_text(encoding="utf-8")
        except OSError:
            return ""

class ServiceStep(ServiceFiles):
    def test_20_a_stop_does_not_wait_for_the_child_and_records_nothing(self):
        self.plan(sleep=8, copy=self.give(a_list()))
        svc = self.up()
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: len(self.calls()) == 1, 15), "the child started")
        t0 = time.monotonic()
        svc.request_stop()
        t.join(15)
        self.assertFalse(t.is_alive())
        self.assertLess(time.monotonic() - t0, 5.0, "the stop did not wait for the child")
        child = svc._actions.child
        self.assertIsNone(child.poll(), "the child was left alone")
        h.end_popen(child)
        svc._actions.thread.join(10)
        self.assertFalse(self.recordfile.exists(), "nothing recorded")

    def test_21_the_step_waits_for_the_first_read(self):
        self.plan(copy=self.give(a_list()))
        gate = threading.Event()
        real = service.Service.start_reading

        def held(svc_self):
            gate.wait(20)
            return real(svc_self)
        svc = self.up()
        with mock.patch.object(service.Service, "start_reading", held):
            t, port = self.go(svc)
            time.sleep(1.0)
            self.assertEqual(self.calls(), [], "no child before the first read")
            self.assertFalse(svc._first_read_done)
            gate.set()
            self.assertTrue(h.wait_until(lambda: len(self.calls()) == 1, 15))

    def test_21_or_after_its_wait(self):
        self.plan(copy=self.give(a_list()))
        gate = threading.Event()
        self.addCleanup(gate.set)
        real = service.Service.start_reading

        def held(svc_self):
            gate.wait(30)
            return real(svc_self)
        svc = self.up()
        svc._actions.first_read_wait = 1.5
        with mock.patch.object(service.Service, "start_reading", held):
            t0 = time.monotonic()
            t, port = self.go(svc)
            self.assertTrue(h.wait_until(lambda: len(self.calls()) == 1, 15))
            self.assertGreaterEqual(time.monotonic() - t0, 1.4)
            self.assertFalse(svc._first_read_done, "the first read is still held")
            self.assertTrue(h.wait_until(lambda: svc._actions.block["state"] == "ready", 15))
            self.assertIsNone(h.state(port), "nothing went out before the first read")
            gate.set()
            self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "ready", 15),
                            "the loop's first message carries it")

    def test_21_the_routes_answer_while_a_slow_child_runs(self):
        self.plan(sleep=6, copy=self.give(a_list()))
        svc = self.up()
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "building", 15))
        for path in ("/api/health", "/api/state", "/api/status", "/rig/rig.json"):
            t0 = time.monotonic()
            st, _ = service.http_call(port, "GET", path)
            self.assertEqual(st, 200, path)
            self.assertLess(time.monotonic() - t0, 2.0, path)
        # "building" is sent just before the child is started: wait for its Popen to return.
        self.assertTrue(h.wait_until(lambda: svc._actions.child is not None, 10))
        self.assertIsNone(svc._actions.child.poll(), "still running meanwhile")

    def test_22_no_path_and_no_child_text_reach_the_page(self):
        user = getpass.getuser()
        self.plan(copy=self.give(a_list()), stderr="secret %s at %s" % (user, self.inst.dir),
                  stdout="C:\\Users\\%s\\AppData" % user)
        svc = self.up()
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "ready", 15))
        st, raw = service.http_call(port, "GET", "/api/state")
        text = raw.decode("utf-8")
        for needle in (user, str(self.inst.dir), "secret", "AppData", str(self.builder.name)):
            self.assertNotIn(needle, text)
        block = json.loads(text)["service"]["actions"]
        self.assertEqual(set(block), {"state", "rev", "has_list", "build", "generated", "reason"})
        st, raw = service.http_call(port, "GET", "/api/status")
        status = json.loads(raw.decode("utf-8"))["actions"]
        for needle in (user, "secret", "AppData"):
            self.assertNotIn(needle, json.dumps(status))
        self.assertIn("secret", self.service_log(), "the child's lines go to the service's log")

    def test_31_the_step_publishes_its_own_result(self):
        self.plan(sleep=1.5, copy=self.give(a_list()))
        svc = self.up(process_check_seconds=30.0)
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: self.calls("end"), 15))
        end = self.calls("end")[0]["t"]
        self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "ready", 5))
        self.assertLess(time.time() - end, 2.0, "within 2 s of the child's end, the loop's turn 30 s away")

    def test_31_nothing_goes_out_from_the_step_while_catching_up(self):
        self.plan(sleep=1.5, copy=self.give(a_list()))
        svc = self.up(process_check_seconds=30.0)
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "building", 15))
        with svc._lock:
            svc._busy_since = svc.mono()              # as if the reader were catching up on a large log
        self.assertTrue(h.wait_until(lambda: svc._actions.block["state"] == "ready", 15))
        time.sleep(0.5)
        self.assertEqual(self.block(port)["state"], "building", "the step sent nothing")
        self.assertTrue(svc._dirty, "the loop's next message carries it")

    def test_33_a_junction_or_a_link_on_the_way(self):
        target = self.inst.dir / "elsewhere"
        target.mkdir()
        for where in ("folder", "list"):
            with self.subTest(where):
                shutil.rmtree(self.inst.data, ignore_errors=True)
                self.inst.data.mkdir()
                if where == "folder":
                    if not make_junction(self.inst.data / "rig", target):
                        self.skipTest("no junction could be made")
                else:
                    (self.inst.data / "rig").mkdir()
                    if not make_junction(self.listfile, target):
                        self.skipTest("no junction could be made")
                svc = self.up()
                bad = svc.paths.data / "rig"
                if where == "list":
                    bad = bad / actions.LIST_NAME
                t, port = self.go(svc)
                self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "failed", 15))
                self.assertEqual(self.block(port)["reason"], "error")
                self.assertEqual(self.calls(), [], "no child")
                self.halt(svc, t)
                lines = [ln for ln in self.service_log().splitlines() if "junction" in ln]
                self.assertEqual(len(lines), 1, lines)
                self.assertIn(str(bad), lines[0])
                self.assertEqual(os.listdir(target), [], "nothing written through it")
                bad.rmdir()                           # the junction itself, not what it points at

    def test_37_status_carries_the_block_and_the_record(self):
        self.plan(copy=self.give(a_list()))
        svc = self.up()
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "ready", 15))
        st = h.status(port)["actions"]
        self.assertEqual(st["state"], "ready")
        self.assertEqual((st["result"], st["code"]), ("built", 0))
        self.assertIsInstance(st["took_ms"], int)
        for v in st.values():
            self.assertFalse(isinstance(v, str) and ("/" in v or "\\" in v), "no path: %r" % v)

    def test_the_whole_life_with_the_route(self):
        """A build, the route serving the new list with no restart, a second start keeping it."""
        self.plan(copy=self.give(a_list()))
        svc = self.up()
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: (self.block(port) or {}).get("state") == "ready", 15))
        st, raw = service.http_call(port, "GET", "/rig/actions.json")
        self.assertEqual((st, raw), (200, self.listfile.read_bytes()))
        self.assertEqual(self.block(port)["rev"], 1)
        self.halt(svc, t)
        svc2 = self.up()
        t2, port2 = self.go(svc2)
        self.assertTrue(h.wait_until(lambda: (self.block(port2) or {}).get("state") == "ready", 15))
        self.assertEqual(len(self.calls()), 1, "the second start ran no child")
        self.assertIn("no build", self.service_log())


# ---------------------------------------------------------------------------- the switch (32) and a replay (35)

class Switch(ServiceFiles):
    def test_32_the_values(self):
        self.assertEqual(actions.switch({}), ("builder", config.REPO_ROOT / "tools" / "gamedata.py"))
        self.assertEqual(actions.switch({actions.ENV: "  "})[0], "builder")
        self.assertEqual(actions.switch({actions.ENV: "off"}), ("off", None))
        self.assertEqual(actions.switch({actions.ENV: " OFF "}), ("off", None))
        self.assertEqual(actions.switch({actions.ENV: str(self.builder)}), ("script", self.builder))

    def test_32_the_helpers_set_off(self):
        self.assertEqual(os.environ[actions.ENV], "off", "importing test_service_helpers sets it")
        with mock.patch.object(h.subprocess, "run") as run:
            h.cli("status")
        self.assertEqual(run.call_args.kwargs["env"][actions.ENV], "off")
        with mock.patch.object(h.subprocess, "Popen", side_effect=RuntimeError("not started")) as popen:
            with self.assertRaises(RuntimeError):
                self.inst.spawn()
        self.assertEqual(popen.call_args.kwargs["env"][actions.ENV], "off")

    def test_32_off_makes_no_stat_no_child_no_block_and_the_route_serves(self):
        with mock.patch.object(actions, "signature", side_effect=AssertionError("a stat")), \
                mock.patch.object(actions, "served_signature", side_effect=AssertionError("a stat")), \
                mock.patch.object(actions, "read_record", side_effect=AssertionError("a read")):
            svc = self.up(script=False)
            self.assertIsNone(svc._actions)
            t, port = self.go(svc)
            self.assertTrue(h.wait_until(lambda: h.state(port), 15))
            self.assertNotIn("actions", h.state(port)["service"])
            self.assertIsNone(h.status(port)["actions"])
            self.assertEqual(service.http_call(port, "GET", "/rig/actions.json")[0], 404)
            self.listfile.parent.mkdir(parents=True, exist_ok=True)
            self.listfile.write_bytes(a_list())
            st, raw = service.http_call(port, "GET", "/rig/actions.json")
        self.assertEqual((st, raw), (200, a_list()), "a list put there by hand")
        self.assertEqual(self.calls(), [])

    def test_32_a_path_runs_that_script(self):
        self.plan(copy=self.give(a_list()))
        svc = self.up()
        self.assertEqual(svc._actions.builder, self.builder)
        t, port = self.go(svc)
        self.assertTrue(h.wait_until(lambda: len(self.calls()) == 1, 15))

    def test_35_a_replay_runs_no_step_and_serves_the_default_list(self):
        default = self.inst.dir / "default-data"
        (default / "rig").mkdir(parents=True)
        (default / "rig" / "actions.json").write_bytes(a_list(generated="2026-11-27"))
        for value, served in (("", True), ("off", False), (str(self.builder), False)):
            with self.subTest(value=value):
                self.inst.write_log(h.log_bytes())
                with mock.patch.object(config, "DATA_DIR", default), \
                        mock.patch.dict(os.environ, {actions.ENV: value}), \
                        mock.patch.object(actions.subprocess, "Popen", side_effect=AssertionError("a child")):
                    svc = service.Service(self.inst.data, self.inst.log, settings(), mode="replay", probe=Probe(False),
                                          names=lib.NAMES)
                    self.services.append(svc)
                    self.assertIsNone(svc._actions, "no step")
                    t, out = run_in_thread(svc)
                    port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 15)
                    self.assertTrue(h.wait_until(lambda: h.state(port), 15))
                    block = h.state(port)["service"].get("actions")
                    st, raw = service.http_call(port, "GET", "/rig/actions.json")
                    svc.request_stop()
                    t.join(15)
                if served:
                    self.assertEqual(block, {"state": "ready", "rev": 0, "has_list": True, "build": VERSION,
                                             "generated": "2026-11-27", "reason": None})
                    self.assertEqual((st, raw), (200, a_list(generated="2026-11-27")))
                else:
                    self.assertIsNone(block)
                    self.assertEqual(st, 404)
                self.assertFalse(actions.list_path(self.inst.data).exists(), "nothing written in the replay's folder")


@contextlib.contextmanager
def stdin_a_pipe():
    """This process's standard input made a pipe for a while (Windows): a child started without
    stdin=DEVNULL would inherit it, and the stand-in would report "pipe"."""
    if not winutil.IS_WINDOWS:
        yield
        return
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetStdHandle.restype = wintypes.HANDLE
    k.GetStdHandle.argtypes = [wintypes.DWORD]
    k.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
    std_input = 0xFFFFFFF6                               # STD_INPUT_HANDLE, (DWORD)-10
    old = k.GetStdHandle(std_input)
    r, w = os.pipe()
    k.SetStdHandle(std_input, msvcrt.get_osfhandle(r))
    try:
        yield
    finally:
        k.SetStdHandle(std_input, old)
        os.close(r)
        os.close(w)


class TheReviewsGaps(StepFiles):
    """The review T047's findings 1 and 2: a record's texts, the inputs taken before the child, how
    the child is started, and the builder's last line in the log."""

    def test_a_record_whose_texts_the_page_must_not_get_is_damaged(self):
        bad = [("build", "4.10\n2026-11-28 ERROR forged"), ("build", "4.10\x1b[2J"), ("build", "‮4.10"),
               ("build", "4.10\ud800"), ("generated", "2026-11-28\r\nforged"), ("generated", "⁦2026")]
        for field, value in bad:
            with self.subTest(field=field, value=repr(value)):
                self.built()
                r = self.record()
                r["list"][field] = value
                self.recordfile.write_text(json.dumps(r), encoding="utf-8")    # escaped, as JSON writes it
                self.assertIsNone(actions.read_record(self.recordfile))
                n = len(self.calls())
                self.handler.lines.clear()
                s = self.run_step()
                self.assertEqual(len(self.calls()), n + 1, "damaged: one build")
                self.assertEqual((s.block["build"], s.block["generated"]), (VERSION, "2026-11-28"))
                for ln in self.handler.lines:
                    self.assertNotRegex(ln, "forged|[\x00-\x1f‮⁦\ud800]", "a clean log line")
        self.assertEqual(actions.read_record(self.recordfile)["list"]["build"], VERSION, "what the step writes reads back")

    def test_17_a_file_changed_during_the_build_makes_the_next_start_build(self):
        self.plan(sleep=1.5, copy=self.give(a_list()))
        s = self.step()
        s.start()
        self.assertTrue(h.wait_until(lambda: len(self.calls()) == 1, 15), "the child started")
        before = self.stats()["profile"]
        bump(self.profile)                            # while the stand-in sleeps
        s.thread.join(30)
        rec = self.record()
        self.assertEqual(rec["result"], "built")
        self.assertEqual(rec["inputs"]["profile"], before, "the stats taken before the child")
        self.assertNotEqual(rec["inputs"]["profile"], self.stats()["profile"])
        self.run_step()
        self.assertEqual(len(self.calls()), 2, "the next start builds again")
        self.run_step()
        self.assertEqual(len(self.calls()), 2, "and the one after keeps it")

    def test_the_child_is_started_as_section_5_5_says(self):
        """Seen from the child: below-normal priority, no console window, the NUL device as its
        input although this process's own input is a pipe, and the repo root as its folder
        although this process is elsewhere."""
        self.plan(copy=self.give(a_list()))
        elsewhere = self.inst.dir / "elsewhere"
        elsewhere.mkdir()
        here = os.getcwd()
        with stdin_a_pipe():
            os.chdir(elsewhere)
            try:
                self.run_step()
            finally:
                os.chdir(here)
        how = self.calls()[0]["how"]
        self.assertEqual(os.path.normcase(how["cwd"]), os.path.normcase(str(config.REPO_ROOT)))
        if winutil.IS_WINDOWS:
            self.assertEqual(how["priority"], 0x4000, "BELOW_NORMAL_PRIORITY_CLASS")
            self.assertFalse(how["console_window"])
            self.assertEqual(how["stdin"], "nul")

    def test_the_arguments_popen_is_given(self):
        """No process is started here (a stand-in Popen refuses), so a missing CREATE_NO_WINDOW can
        be caught without a console window ever being opened."""
        seen = {}

        def refuse(cmd, **kw):
            seen.update(kw, cmd=cmd)
            raise OSError("not started by this test")
        self.plan(copy=self.give(a_list()))
        with mock.patch.object(actions.subprocess, "Popen", refuse):
            s = self.step()
            s.start()
            s.thread.join(15)
        self.assertEqual((s.block["state"], s.block["reason"]), ("failed", "error"))
        self.assertEqual(len(self.errors), 1, "logged as an error")
        self.errors.clear()
        self.assertIs(seen["stdin"], subprocess.DEVNULL)
        self.assertIs(seen["stdout"], subprocess.PIPE)
        self.assertIs(seen["stderr"], subprocess.PIPE)
        self.assertEqual(seen["cwd"], str(config.REPO_ROOT))
        self.assertFalse(seen.get("shell"))
        self.assertEqual(seen["cmd"][0], sys.executable)
        if winutil.IS_WINDOWS:
            self.assertTrue(seen["creationflags"] & subprocess.CREATE_NO_WINDOW)
            self.assertTrue(seen["creationflags"] & subprocess.BELOW_NORMAL_PRIORITY_CLASS)

    def test_the_builders_last_line_reaches_the_log(self):
        """The line the user's timings are read from ("done in ... s, peak ... MB"), written here by a
        grandchild after the stand-in has exited: it is in the log only when the pipe's last bytes
        are waited for."""
        self.plan(copy=self.give(a_list()), late_stdout="done in 0.01 s, peak 1 MB", late_after=0.5)
        self.run_step()
        built = [ln for ln in self.handler.lines if ln.startswith("actions list: built")]
        self.assertEqual(len(built), 1, self.handler.lines)
        self.assertIn("done in 0.01 s, peak 1 MB", built[0])


class TheSwitchInEveryTestFile(unittest.TestCase):
    """The review T047's finding 5: no test runs the real builder through a service, because every
    test file that starts one leaves SCDASH_ACTIONS at "off" once imported (through
    test_service_helpers, directly or not)."""

    CALLS = {"Service", "spawn", "cli", "run_in_thread", "launch_background"}
    COMMANDS = {"run", "start", "replay", "open"}

    @classmethod
    def starts_a_service(cls, source):
        """Read from the code, not its words (a docstring that names launch_background() starts
        nothing): a call of one of CALLS, or a command line that names scdash.py (or SCRIPT) with a
        command that starts a service (`timeline` starts none)."""
        import ast
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call):
                f = node.func
                if (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)) in cls.CALLS:
                    return True
            elif isinstance(node, (ast.List, ast.Tuple)):
                names, texts = set(), set()
                for e in ast.walk(node):
                    if isinstance(e, ast.Name):
                        names.add(e.id)
                    elif isinstance(e, ast.Attribute):
                        names.add(e.attr)
                    elif isinstance(e, ast.Constant) and isinstance(e.value, str):
                        texts.add(e.value)
                if ("SCRIPT" in names or any(t.endswith("scdash.py") for t in texts)) and texts & cls.COMMANDS:
                    return True
        return False

    def test_every_test_file_that_starts_a_service_sets_off(self):
        yes = self.starts_a_service
        self.assertTrue(yes("svc = service.Service(d, log)"))
        self.assertTrue(yes('cmd = [sys.executable, str(h.SCRIPT), "replay"]'))
        self.assertFalse(yes('subprocess.run([sys.executable, "dashboard/scdash.py", "timeline"])'))
        self.assertFalse(yes('"""Started the way service.launch_background() starts the service."""'))
        files = [p for p in sorted(lib.TESTS.glob("test_*.py")) if yes(p.read_text(encoding="utf-8"))]
        names = {p.stem for p in files}
        self.assertLessEqual({"test_cli", "test_replay", "test_service", "test_wiring", "test_server", "test_open",
                              "test_page_browser", "test_actions_step"}, names)
        env = dict(os.environ)
        env.pop(actions.ENV, None)
        code = "import importlib, os, sys; importlib.import_module(sys.argv[1]); print(os.environ.get(%r))" % actions.ENV
        for p in files:
            with self.subTest(p.name):
                r = subprocess.run([sys.executable, "-c", code, p.stem], cwd=str(lib.TESTS), env=env,
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stderr[-500:])
                self.assertEqual(r.stdout.strip().splitlines()[-1:], ["off"], "%s leaves the switch unset" % p.name)


class NothingEnds(unittest.TestCase):
    def test_36_the_step_is_among_the_files_scanned_and_ends_nothing(self):
        path = lib.DASHBOARD / "scdash" / "actions.py"
        self.assertIn(path, sorted((lib.DASHBOARD / "scdash").glob("*.py")))
        text = path.read_text(encoding="utf-8")
        hits = [i for i, ln in enumerate(text.splitlines(), 1) if NothingEndsAProcess.FORBIDDEN.search(ln.split("#")[0])]
        self.assertEqual(hits, [])
        self.assertNotIn("OpenProcess", text)
        self.assertNotIn("Job", re.sub(r"#.*", "", text), "no job object either")


if __name__ == "__main__":
    unittest.main()
