"""`replay` (BUILD-HISTORY §6, §12 stage 2): a past log served at speed on a port and in a data folder of
its own, never touching the live instance or dashboard/data/.

A live instance here is a test instance (its own temporary folder and port), so the real one is
never involved either."""
import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, service
from test_service import make_junction

LIVE_FILES = ("run.json", "state.json", "service.log", "service.log.1", "unmapped.json", "stopped.json",
              "config.json", "sessions", "replay")
# What the live instance itself writes in dashboard/data/ while it runs (its saves, its log and
# the log's rotation, unmapped codes, a summary when a session ends).
LIVE_WRITES = ("state.json", "service.log", "service.log.1", "unmapped.json", "sessions")


def tearDownModule():
    h.assert_only_the_run_left()          # a missing clean-up fails here, not hidden by the job


def live_data_snapshot():
    """What a replay could write in dashboard/data/: presence and modification time of each.

    While the live instance runs (its lock for dashboard/data is held: a named mutex, nothing in
    the folder is opened), the files it writes itself are left out, or its own save during the
    test fails it (seen 2026-11-28, with the game running). `replay/`, `run.json`,
    `stopped.json` and `config.json` are compared either way, and a replay that used this folder
    would write `replay/source.log` before anything else."""
    live = service.Paths(config.DATA_DIR).lock().held_elsewhere()
    out = {}
    for name in LIVE_FILES:
        if live and name in LIVE_WRITES:
            continue
        p = config.DATA_DIR / name
        out[name] = p.stat().st_mtime_ns if p.exists() else None
        if p.is_dir():
            out[name + "/"] = sorted((q.name, q.stat().st_mtime_ns) for q in p.iterdir())
    return out


class Replay(unittest.TestCase):
    """Each clean-up is registered the moment its thing exists, so every one runs even when another
    fails (until T014 a tearDown that timed out on one replay's pipes never stopped the `start`ed
    instance); a killed run is covered by the run's job object (test_service_helpers)."""

    def setUp(self):
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)                   # registered first, so it runs last

    def replay(self, *args, capture=True):
        out = subprocess.PIPE if capture else subprocess.DEVNULL
        p = subprocess.Popen([sys.executable, str(h.SCRIPT), "replay"] + [str(a) for a in args], cwd=str(h.REPO),
                             stdout=out, stderr=out, text=True, encoding="utf-8", errors="replace")
        self.addCleanup(self.end_replay, p)
        return p

    @staticmethod
    def end_replay(p):
        """A replay is a child of the test: ended through its own handle, then its pipes closed."""
        h.end_popen(p)
        p.communicate(timeout=10)

    def test_replay_unfolds_and_leaves_the_live_side_alone(self):
        live_before = live_data_snapshot()
        # A "live" test instance, running beside the replay.
        self.inst.write_log(h.log_bytes())
        r = h.cli("start", *self.inst.args(process="nosuchgame.exe"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # `start` returns once the health check answers, which can be before the instance's first
        # read of the log is done and logged; its first message comes after those lines (with no
        # game). Counted earlier, its own start-up lines failed the count below (seen 2026-11-28).
        self.assertTrue(h.wait_until(lambda: h.state(self.inst.port), 15), "the instance's first message")
        live_run = service.read_json(self.inst.data / "run.json")
        live_log_lines = (self.inst.data / "service.log").read_text(encoding="utf-8").count("\n")

        data = self.inst.dir / "replay-data"
        port = h.free_port()
        p = self.replay(h.RUN_A, "--minutes", "0.12", "--port", port, "--data", data, "--exit-at-end")
        seen = []
        end = time.monotonic() + 30
        while p.poll() is None and time.monotonic() < end:
            try:
                st = h.state(port)
            except (service.NotListening, OSError, ValueError):
                st = None                               # not up yet, or shutting down
            if st:
                seen.append((st["state"]["session"]["events"], st["service"]["game_running"],
                             st["state"]["session"]["game"]))
            time.sleep(0.2)
        out, err = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 0, out + err)
        events = [s[0] for s in seen]
        self.assertGreaterEqual(len(set(events)), 3, "the session unfolds over several states: %s" % events)
        self.assertEqual(events, sorted(events), "events only grow")
        self.assertIn("in_game", [s[2] for s in seen])
        # its own data folder has the session's summary
        sessions = list((data / "sessions").glob("*.json"))
        self.assertEqual(len(sessions), 1)
        self.assertEqual(service.read_json(sessions[0])["ended"]["how"], "quit")
        self.assertFalse((data / "run.json").exists())
        # the live test instance did not notice
        info = service.instance_info(service.Paths(self.inst.data), self.inst.port)
        self.assertTrue(info["healthy"])
        self.assertEqual(service.read_json(self.inst.data / "run.json"), live_run)
        self.assertEqual((self.inst.data / "service.log").read_text(encoding="utf-8").count("\n"), live_log_lines)
        # and dashboard/data/ is as it was
        self.assertEqual(live_data_snapshot(), live_before)

    def test_the_board_follows_the_replay_and_a_plan_reaches_it(self):
        """Stage 3: `replay` drives the board too, on the replay's clock; `--plan` copies a plan
        into the replay's own folder (data/replay/plan.json), and without it there is none."""
        data = self.inst.dir / "replay-data"
        port = h.free_port()
        example = lib.DASHBOARD / "plan.example.json"
        p = self.replay(h.RUN_A, "--minutes", "0.12", "--port", port, "--data", data, "--plan", example,
                        "--exit-at-end")
        seen = []
        end = time.monotonic() + 30
        while p.poll() is None and time.monotonic() < end:
            try:
                st = h.state(port)
            except (service.NotListening, OSError, ValueError):
                st = None
            if st and st.get("board"):
                b = st["board"]
                seen.append((b["view"]["name"], b["plan"]["loaded"], b["plan"]["run"]))
            time.sleep(0.1)
        out, err = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 0, out + err)
        self.assertIn("with the plan plan.example.json", out)
        self.assertTrue(seen, "the stream carried a board")
        self.assertTrue(all(s[1] for s in seen), "the plan is in every board: %s" % seen[:3])
        self.assertTrue(all(s[2] for s in seen), "with its current run")
        views = [s[0] for s in seen]
        self.assertGreaterEqual(len(set(views)), 2, "the view follows the replay: %s" % views)
        self.assertEqual((data / "replay" / "plan.json").read_bytes(), example.read_bytes())
        # again in the same (kept) folder without --plan: the copy is gone, there is no plan
        p = self.replay(h.RUN_A, "--speed", "5000", "--port", h.free_port(), "--data", data, "--exit-at-end")
        out, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0, out + err)
        self.assertFalse((data / "replay" / "plan.json").exists())
        log = (data / "service.log").read_text(encoding="utf-8")
        self.assertIn("plan.json: there is no plan.json yet", log.split("mode replay")[-1])

    def test_a_plan_that_cannot_be_read_is_refused(self):
        r = h.cli("replay", h.RUN_A, "--port", h.free_port(), "--data", self.inst.dir / "rd",
                  "--plan", self.inst.dir / "no-such-plan.json", "--speed", "5000", "--exit-at-end")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot be read", r.stdout + r.stderr)

    def test_a_plan_over_the_size_bound_is_refused(self):
        big = self.inst.dir / "big-plan.json"
        big.write_bytes(b" " * ((1 << 20) + 1))
        r = h.cli("replay", h.RUN_A, "--port", h.free_port(), "--data", self.inst.dir / "rd", "--plan", big,
                  "--speed", "5000", "--exit-at-end")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("larger than", r.stdout + r.stderr)
        self.assertFalse((self.inst.dir / "rd" / "replay" / "plan.json").exists())

    def test_a_plan_is_never_copied_through_a_link(self):
        data = self.inst.dir / "replay-data"
        (data / "replay").mkdir(parents=True)
        outside = self.inst.dir / "outside"
        outside.mkdir()
        if not make_junction(data / "replay" / "plan.json", outside):
            self.skipTest("no junction could be made here")
        r = h.cli("replay", h.RUN_A, "--port", h.free_port(), "--data", data, "--speed", "5000", "--exit-at-end",
                  "--plan", lib.DASHBOARD / "plan.example.json")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("junction", r.stdout + r.stderr)
        self.assertEqual(os.listdir(outside), [])

    def test_page_while_replaying(self):
        data = self.inst.dir / "replay-data"
        port = h.free_port()
        p = self.replay(h.RUN_A, "--minutes", "1", "--port", port, "--data", data, "--terminal", capture=False)
        try:
            self.assertTrue(h.wait_until(lambda: service.probe_health(port)[0] == "scdash", 20))
            status, _, body = h.request(port, "GET", "/")
            self.assertEqual(status, 200)
            self.assertIn(b'data-mode="replay"', body)
            self.assertIn(b'data-terminal="on"', body)
            st = h.wait_until(lambda: h.state(port), 10)
            self.assertEqual(st["service"]["mode"], "replay")
            self.assertGreater(st["clock"]["rate"], 1)
            self.assertEqual(st["service"]["replay"]["source"], "run_a.log")
            run = service.read_json(data / "run.json")
            self.assertTrue(service.ask_to_stop({"port": port, "run": run}, "test"))
            p.wait(20)
            self.assertEqual(p.returncode, 0)
        finally:
            if p.poll() is None:
                p.kill()

    def test_the_source_log_is_not_held_open(self):
        src = self.inst.dir / "Game.log"                    # stands for the live log during play
        src.write_bytes(h.RUN_A.read_bytes())
        data = self.inst.dir / "replay-data"
        port = h.free_port()
        p = self.replay(src, "--minutes", "1", "--port", port, "--data", data, capture=False)
        try:
            self.assertTrue(h.wait_until(lambda: service.probe_health(port)[0] == "scdash", 20))
            self.assertTrue((data / "replay" / "source.log").exists(), "it feeds from its own copy")
            moved = src.with_name("Game-moved.log")
            src.rename(moved)                               # fails on Windows if anything holds it open
            moved.unlink()
            run = service.read_json(data / "run.json")
            self.assertTrue(service.ask_to_stop({"port": port, "run": run}, "test"))
            p.wait(20)
        finally:
            if p.poll() is None:
                p.kill()

    def test_temporary_folder_is_removed(self):
        port = h.free_port()
        p = self.replay(h.RUN_A, "--speed", "5000", "--port", port, "--exit-at-end")
        out, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0, out + err)
        m = re.search(r"data (.+?) \(temporary\)", out)
        self.assertIsNotNone(m, out)
        self.assertFalse(Path(m.group(1)).exists())

    def test_refuses_the_live_port_and_the_live_data_folder(self):
        r = h.cli("replay", h.RUN_A, "--port", config.PORT)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("live port", r.stdout + r.stderr)
        before = live_data_snapshot()
        r = h.cli("replay", h.RUN_A, "--port", h.free_port(), "--data", config.DATA_DIR)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("live data folder", r.stdout + r.stderr)
        r = h.cli("replay", h.RUN_A, "--port", h.free_port(), "--data", config.DATA_DIR / "sub")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(live_data_snapshot(), before)

    def test_refuses_to_write_through_a_junction(self):
        data = self.inst.dir / "replay-data"
        data.mkdir()
        outside = self.inst.dir / "outside"
        outside.mkdir()
        if not make_junction(data / "replay", outside):
            self.skipTest("no junction could be made here")
        r = h.cli("replay", h.RUN_A, "--port", h.free_port(), "--data", data, "--speed", "5000", "--exit-at-end")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("junction", r.stdout + r.stderr)
        self.assertEqual(os.listdir(outside), [], "nothing written through it")

    def test_not_a_session_log(self):
        with lib.TempDir() as d:
            p = d / "PSOCacheGen 1.log"
            p.write_bytes(lib.sample_bytes("run_a.log"))
            r = h.cli("replay", p, "--port", h.free_port())
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("shader-cache", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
