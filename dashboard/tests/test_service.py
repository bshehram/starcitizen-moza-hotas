"""The service, in process: atomic writes, the settings, session
summaries (on a quit, on a crash, on a new session in the same file, never twice), a restart
mid-session arriving at the same state, the clock kept out of the state, state.json at most every
10 seconds and only on change, unmapped.json, the bounded service log, errors carried over, and
the whole life cycle with the web server.

Every test has its own data folder, log and port; none touches dashboard/data/ or the real log."""
import json
import os
import re
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, service, timeline, winutil
from scdash.names import LocationNames
from scdash.records import parse_ts
from scdash.service import Service


class Probe:
    def __init__(self, running=True):
        self.on = running
        self.calls = 0

    def running(self):
        self.calls += 1
        return self.on


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def anchor(self):
        return {"rate": 1.0, "real": 0, "virtual": 0}


class Mono:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def settings(**kw):
    s = {k: (dict(v) if isinstance(v, dict) else v) for k, v in config.DEFAULTS.items()}
    s.update(process_check_seconds=0.001, port=0)
    s.update(kw)
    return s


class Case(unittest.TestCase):
    def setUp(self):
        self.inst = h.Instance()
        self.services = []

    def tearDown(self):
        for svc in self.services:
            svc.close()
        self.inst.cleanup()

    def make(self, running=True, names=lib.NAMES, clock=None, **kw):
        svc = Service(self.inst.data, self.inst.log, settings(**kw), probe=Probe(running), names=names,
                      clock=clock or Clock(time.time()))
        self.services.append(svc)
        return svc

    def drain(self, svc, turns=50):
        for _ in range(turns):
            if not svc.tick():
                break

    def summaries(self):
        d = Path(self.inst.data) / "sessions"
        return sorted(p.name for p in d.glob("*.json")) if d.is_dir() else []


# ---------------------------------------------------------------------------- files

class AtomicWrite(unittest.TestCase):
    def test_write_replace_and_no_leftovers(self):
        with lib.TempDir() as d:
            p = d / "x" / "f.json"
            service.write_json(p, {"a": 1})
            service.write_json(p, {"a": 2})
            self.assertEqual(service.read_json(p), {"a": 2})
            self.assertEqual(sorted(os.listdir(p.parent)), ["f.json"])

    def test_a_failed_write_leaves_the_old_file_whole(self):
        with lib.TempDir() as d:
            p = d / "f.json"
            service.write_json(p, {"old": True})
            with mock.patch.object(service.os, "replace", side_effect=OSError("disk gone")):
                with self.assertRaises(OSError):
                    service.write_json(p, {"new": True})
            self.assertEqual(service.read_json(p), {"old": True})
            self.assertEqual(os.listdir(d), ["f.json"], "the temporary file is removed")

    def test_a_reader_holding_the_file_only_delays_the_rename(self):
        with lib.TempDir() as d:
            p = d / "f.json"
            service.write_json(p, {"n": 1})
            calls = {"n": 0}
            real = os.replace

            def flaky(a, b):
                calls["n"] += 1
                if calls["n"] < 3:
                    raise PermissionError("in use")
                return real(a, b)
            with mock.patch.object(service.os, "replace", side_effect=flaky):
                service.write_json(p, {"n": 2})
            self.assertEqual(service.read_json(p), {"n": 2})

    def test_read_json_of_garbage_is_none(self):
        with lib.TempDir() as d:
            (d / "bad.json").write_text("{not json", encoding="utf-8")
            self.assertIsNone(service.read_json(d / "bad.json"))
            self.assertIsNone(service.read_json(d / "missing.json"))

    def test_lock_names_follow_the_data_folder(self):
        with lib.TempDir() as d:
            a, b = service.lock_name(d / "a"), service.lock_name(d / "b")
            self.assertNotEqual(a, b)
            self.assertEqual(a, service.lock_name(d / "a"))
            self.assertNotEqual(a, service.lock_name(config.DATA_DIR))

    def test_summary_names_sort_by_time(self):
        a = service.summary_name({"start": "2026-02-02T01:00:00.000Z", "build": "1", "session": "x"})
        b = service.summary_name({"start": "2026-11-26T23:11:20.067Z", "build": "13220821", "session": "y"})
        self.assertEqual(b, "2026-11-26T23-11-20Z_13220821.json")
        self.assertLess(a, b)
        self.assertTrue(service.summary_name({"start": None, "build": None, "session": "z"}).startswith("session-"))


class Settings(unittest.TestCase):
    def test_defaults_file_and_overrides(self):
        with lib.TempDir() as d:
            s, notes = config.load_settings(d)
            self.assertEqual(s["port"], config.PORT)
            self.assertEqual(notes, [])
            (d / "config.json").write_text(json.dumps({
                "_about": "a comment", "port": 50001, "poll_seconds": "fast", "nonsense": 1,
                "terminal": {"enabled": True}, "max_pages": True}), encoding="utf-8")
            s, notes = config.load_settings(d, {"port": 50002, "live": None})
            self.assertEqual(s["port"], 50002)
            self.assertEqual(s["poll_seconds"], config.DEFAULTS["poll_seconds"])
            self.assertEqual(s["max_pages"], config.DEFAULTS["max_pages"])
            self.assertTrue(s["terminal"]["enabled"])
            self.assertEqual(len(notes), 3, notes)
            (d / "config.json").write_text("[1, 2", encoding="utf-8")
            s, notes = config.load_settings(d)
            self.assertEqual(s["port"], config.PORT)
            self.assertEqual(len(notes), 1)

    def test_bad_ports_are_ignored(self):
        with lib.TempDir() as d:
            for bad in (0, 70000, -5, 1.5):
                (d / "config.json").write_text(json.dumps({"port": bad}), encoding="utf-8")
                s, notes = config.load_settings(d)
                self.assertEqual(s["port"], config.PORT, bad)

    def test_example_documents_every_key(self):
        ex = json.loads(config.EXAMPLE_CONFIG.read_text(encoding="utf-8"))
        keys = {k for k in ex if not k.startswith("_")}
        self.assertEqual(keys, set(config.DEFAULTS))
        for k, v in config.DEFAULTS.items():
            self.assertIn("_" + k, ex, "no explanation for %r" % k)
            self.assertEqual(ex[k], v, k)
        with lib.TempDir() as d:
            (d / "config.json").write_text(config.EXAMPLE_CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
            s, notes = config.load_settings(d)
            self.assertEqual(notes, [])
            self.assertEqual(s, config.DEFAULTS)


# ---------------------------------------------------------------------------- summaries

class Summaries(Case):
    def test_no_game_reads_the_last_log_once_and_writes_its_summary_once(self):
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        svc.start_reading()
        self.assertEqual(self.summaries(), ["2026-11-26T23-11-20Z_13220821.json"])
        sm = service.read_json(self.inst.data / "sessions" / self.summaries()[0])
        self.assertEqual(sm["ended"]["how"], "quit")
        first = (self.inst.data / "sessions" / self.summaries()[0]).stat().st_mtime_ns
        payload = json.loads(svc.hub.latest)
        self.assertFalse(payload["service"]["game_running"])
        self.assertIsNotNone(payload["clock"]["session_end"])
        # a restart with no game: the same summary is not written again
        svc2 = self.make(running=False)
        svc2.start_reading()
        self.assertEqual(len(self.summaries()), 1)
        self.assertEqual((self.inst.data / "sessions" / self.summaries()[0]).stat().st_mtime_ns, first)
        self.assertEqual(svc2.summaries_written, 0)

    def test_crash_the_process_goes_away_without_a_quit_line(self):
        self.inst.write_log(h.without_quit(h.log_bytes()))
        svc = self.make(running=True)
        svc.start_reading()
        self.drain(svc)
        self.assertEqual(self.summaries(), [], "a running game has no summary")
        svc.probe.on = False                      # the game crashed: no quit line, the process is gone
        svc._next_probe = 0.0                     # look now (Windows' monotonic clock moves in 15 ms steps)
        svc.tick()
        self.assertEqual(len(self.summaries()), 1)
        sm = service.read_json(self.inst.data / "sessions" / self.summaries()[0])
        self.assertEqual(sm["ended"]["how"], "no quit line (crash or kill)")
        self.assertIsNotNone(sm["end"])
        svc.tick()
        svc.tick()
        self.assertEqual(svc.summaries_written, 1)
        # a later start (no game) does not write it again
        svc2 = self.make(running=False)
        svc2.start_reading()
        self.assertEqual(len(self.summaries()), 1)

    def test_a_session_with_no_login_line_is_warned_of_once(self):
        """T1083: 5.0 changed the line, and for a day nothing said so."""
        whole = lib.sample_bytes("courier.log")
        no_login = b"".join(x for x in whole.splitlines(keepends=True) if b"User Login Success" not in x)
        self.assertLess(len(no_login), len(whole))
        for data, want in ((whole, 0), (no_login, 1)):
            self.inst.write_log(data)
            svc = self.make(running=True)
            with mock.patch.object(svc.log, "warning") as warn:
                svc.start_reading()
                self.drain(svc)
                for _ in range(5):
                    svc.tick()
                    svc._read(1 << 20)
            said = [c for c in warn.call_args_list if service.HANDLE_MISSING in c.args]
            self.assertEqual(len(said), want)
            svc.close()

    def test_a_new_session_in_the_same_file_ends_the_old_one(self):
        self.inst.write_log(h.log_bytes(0.5))
        svc = self.make(running=True)
        svc.start_reading()
        self.drain(svc)
        self.inst.write_log(lib.sample_bytes("courier.log"))       # the game relaunched: new first line
        self.drain(svc)
        names = self.summaries()
        self.assertEqual(len(names), 1)
        sm = service.read_json(self.inst.data / "sessions" / names[0])
        self.assertEqual(sm["session"], "Build(13220821) 26 Nov 26 (15 11 12)")
        self.assertEqual(sm["ended"]["how"], "no quit line (crash or kill)")
        self.assertEqual(svc.reader.state.session["id"], "Build(13220821) 21 Nov 26 (05 19 29)")

    def test_old_summaries_are_pruned(self):
        svc = self.make(running=False, sessions_keep=2)
        for i in range(4):
            svc.write_summary({"session": "s%d" % i, "build": "1", "start": "2026-11-0%dT00:00:00.000Z" % (i + 1),
                               "ended": {"how": "quit"}}, "test")
        self.assertEqual(self.summaries(), ["2026-11-03T00-00-00Z_1.json", "2026-11-04T00-00-00Z_1.json"])

    def test_running_or_empty_sessions_are_not_written(self):
        svc = self.make(running=False)
        self.assertFalse(svc.write_summary({"session": "x", "ended": {"how": "running"}}, "test"))
        self.assertFalse(svc.write_summary({"session": None, "ended": {"how": "quit"}}, "test"))
        self.assertEqual(self.summaries(), [])


# ---------------------------------------------------------------------------- restart, clock

class Restart(Case):
    def test_restart_mid_session_arrives_at_the_same_state(self):
        part1 = h.log_bytes(0.45)
        whole = h.log_bytes(1.0)
        self.inst.write_log(part1)
        live = self.make(running=True)          # watched live: part 1, then the rest as it was written
        live.start_reading()
        self.drain(live)
        first = json.loads(live.hub.latest)["state"]
        self.inst.write_log(whole[len(part1):], "ab")
        self.drain(live)
        restarted = self.make(running=True)     # started again later: reads the log from the top
        restarted.start_reading()
        self.drain(restarted)
        a = json.loads(live.hub.latest)["state"]
        b = json.loads(restarted.hub.latest)["state"]
        self.assertNotEqual(first, a)
        self.assertEqual(a, b)
        self.assertEqual(self.summaries(), [], "the game still runs: no summary")

    def test_hangar_stuck_comes_from_the_service_clock(self):
        data = h.log_bytes()
        at = data.find(b"Your place: 2")
        cut = data.find(b"\n", at) + 1
        self.inst.write_log(data[:cut])
        joined = parse_ts("2026-11-26T23:17:10.584")
        clock = Clock(joined + 100)
        svc = self.make(running=True, clock=clock)
        svc.start_reading()
        self.drain(svc)
        self.assertFalse(json.loads(svc.hub.latest)["flags"]["hangar_stuck"])
        self.assertIsNotNone(svc.reader.state.hangar["queue"], "the queue is open in this cut")
        state_before = svc.reader.state.to_dict()
        clock.t = joined + 401                  # past twice the 200 s estimate
        svc.tick()
        self.assertTrue(json.loads(svc.hub.latest)["flags"]["hangar_stuck"])
        self.assertEqual(svc.reader.state.to_dict(), state_before, "the clock never changes the state")


class StateFile(Case):
    def test_saved_at_most_every_10_seconds_and_only_on_change(self):
        part1 = h.log_bytes(0.3)
        self.inst.write_log(part1)
        svc = self.make(running=True, state_save_seconds=10.0)
        mono = svc.mono = Mono(1000.0)
        svc.start_reading()
        self.drain(svc)
        saved = lambda: service.read_json(self.inst.data / "state.json")   # noqa: E731
        self.assertIsNotNone(saved(), "the first state is saved")
        events0 = saved()["state"]["session"]["events"]
        self.inst.write_log(h.log_bytes(0.6)[len(part1):], "ab")
        mono.t = 1003.0
        self.drain(svc)
        self.assertEqual(saved()["state"]["session"]["events"], events0, "not again within 10 s")
        mono.t = 1010.5
        svc.tick()
        events1 = saved()["state"]["session"]["events"]
        self.assertGreater(events1, events0)
        stamp = (self.inst.data / "state.json").stat().st_mtime_ns
        mono.t = 1030.0
        svc.tick()
        svc.tick()
        self.assertEqual((self.inst.data / "state.json").stat().st_mtime_ns, stamp, "no change, no write")
        self.assertEqual(saved()["user"], {})
        self.assertNotIn("me", saved()["state"], "the saved state is the public one")

    def test_published_state_is_the_public_one(self):
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        svc.start_reading()
        text = svc.hub.latest
        self.assertNotIn("Pilot_Example", text, "the sample's handle")
        self.assertNotIn('"me"', text)
        self.assertNotIn(svc.token or "no-token", text)

    def test_unmapped_codes_are_recorded_once(self):
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False, names=LocationNames({}))
        svc.start_reading()
        um = service.read_json(self.inst.data / "unmapped.json")
        codes = set(um["locations"])
        self.assertIn("Stanton4_NewBabbage", codes)
        svc2 = self.make(running=False, names=LocationNames({}))
        svc2.start_reading()
        self.assertEqual(set(service.read_json(self.inst.data / "unmapped.json")["locations"]), codes)


class Robust(Case):
    def test_service_log_is_bounded(self):
        svc = self.make(running=False, log_max_bytes=4000, log_backups=1)
        for i in range(2000):
            svc.log.info("line %d %s", i, "x" * 60)
        svc.close()
        files = sorted(p.name for p in self.inst.data.glob("service.log*"))
        self.assertEqual(files, ["service.log", "service.log.1"])
        for f in files:
            self.assertLess((self.inst.data / f).stat().st_size, 4200)

    def test_a_failing_probe_is_logged_and_assumed_running(self):
        self.inst.write_log(h.without_quit(h.log_bytes()))
        svc = self.make(running=True)

        def boom():
            raise OSError("snapshot failed")
        svc.probe.running = boom
        svc.start_reading()
        svc._next_probe = 0.0
        svc.tick()
        self.assertTrue(svc.game_running, "never end a session on a guess")
        self.assertGreaterEqual(svc.errors, 1)
        self.assertEqual(self.summaries(), [])

    def test_the_loop_survives_errors(self):
        self.inst.write_log(h.log_bytes(0.5))
        svc = self.make(running=True, poll_seconds=0.05)
        real = svc.reader.poll
        fails = {"n": 0}

        def flaky(budget=None):
            if fails["n"] < 3:
                fails["n"] += 1
                raise RuntimeError("poll broke")
            return real(budget)
        svc.reader.poll = flaky
        t = threading.Thread(target=svc.run)
        t.start()
        try:
            port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
            self.assertTrue(port)
            self.assertTrue(h.wait_until(lambda: (h.state(port) or {}).get("state", {}).get("session", {}).get("events"), 10))
            self.assertEqual(svc.errors, 3)
            self.assertEqual(len([ln for ln in svc.paths.log.read_text(encoding="utf-8").splitlines()
                                  if "error in the main loop" in ln]), 1, "a repeated error is logged once")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertFalse(t.is_alive())


class LifeCycle(Case):
    def test_run_serves_then_shuts_down_cleanly(self):
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        t = threading.Thread(target=svc.run)
        t.start()
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            self.assertTrue(service.valid_run(run))
            kind, health = service.probe_health(run["port"])
            self.assertEqual(kind, "scdash")
            self.assertEqual(health, {"program": "scdash", "pid": os.getpid(), "started": run["started"]})
            self.assertNotIn(run["token"], json.dumps(health))
            info = service.instance_info(svc.paths)
            self.assertTrue(info["healthy"])
            self.assertTrue(h.wait_until(lambda: (h.state(run["port"]) or {}).get("state"), 5))
            st = h.status(run["port"])
            self.assertEqual(st["log"]["status"], "idle")
            self.assertIn("private_ws", st["memory"])
            status, _ =service.http_call(run["port"], "POST", "/api/shutdown", body={}, token="wrong")
            self.assertEqual(status, 403)
            self.assertTrue(t.is_alive(), "a wrong token stops nothing")
            self.assertTrue(service.ask_to_stop(info, "test"))
            t.join(15)
            self.assertFalse(t.is_alive())
            self.assertFalse(svc.paths.run.exists(), "run.json removed on a clean stop")
            self.assertFalse(svc.paths.lock().held_elsewhere())
            self.assertIn("stopped", svc.paths.log.read_text(encoding="utf-8"))
        finally:
            svc.request_stop()
            t.join(15)

    def test_a_second_instance_for_the_same_folder_refuses(self):
        self.inst.write_log(h.log_bytes())
        a = self.make(running=False)
        t = threading.Thread(target=a.run)
        t.start()
        try:
            h.wait_until(lambda: service.read_json(a.paths.run), 10)
            b = self.make(running=False)
            self.assertEqual(b.run(), service.EXIT_RUNNING)
            self.assertEqual(b.refusal, ("lock",))
        finally:
            a.request_stop()
            t.join(15)

    def test_background_start_after_stop_exits_at_once(self):
        service.write_json(service.Paths(self.inst.data).stopped, {"stopped": "now"})
        svc = Service(self.inst.data, self.inst.log, settings(), probe=Probe(False), names=lib.NAMES,
                      background=True)
        self.services.append(svc)
        self.assertEqual(svc.run(), service.EXIT_OK)
        self.assertEqual(svc.refusal, ("stopped",))
        self.assertFalse(svc.paths.run.exists())


# ---------------------------------------------------------------------------- review round 1

FIRST = b'<2026-11-26T23:11:20.067Z> BackupNameAttachment=" Build(13220821) 26 Nov 26 (15 11 12)"  -- used by backup system\n'
HOSTILE = "‮evil‬\x1b[31mRED\x1b[0m\x07bell⁦x⁩\x85c1\x00nul"
UNSAFE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f؜‎‏‪-‮⁦-⁩]")


def hostile_log():
    lines = [FIRST,
             ('<2026-11-26T23:11:27.074Z> - Connected joystick0: MOZA AB6 FFB Base %s  {1002346E-0000-0000-0000-504944564944}\n'
              % HOSTILE).encode("utf-8"),
             ('<2026-11-26T23:13:41.588Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  '
              'CARGO %s RUN: " [15] to queue. New queue size: 1, MissionId: [e0000002-0000-4000-8000-000000000002], '
              'ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]\n' % HOSTILE).encode("utf-8"),
             ('<2026-11-26T23:13:42.588Z> [Notice] <SHUDEvent_OnNotification> Added notification "New Objective: '
              'Deliver %s now: " [16] to queue. New queue size: 2, MissionId: [e0000002-0000-4000-8000-000000000002], '
              'ObjectiveId: [x] [Team_CoreGameplayFeatures][Missions][Comms]\n' % HOSTILE).encode("utf-8")]
    return b"".join(lines)


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from strings(v)


class HostileText(Case):
    def test_no_control_or_bidi_character_leaves_the_state(self):
        self.inst.write_log(hostile_log())
        svc = self.make(running=False)
        svc.start_reading()
        st = svc.reader.state
        self.assertTrue(any("evil" in x["text"] for x in st.to_dict()["feed"]), "the hostile text did arrive")
        for d in (st.to_dict(), st.to_dict(private=True), svc.reader.summary(complete=True),
                  json.loads(svc.hub.latest)):
            bad = [x for x in strings(d) if UNSAFE.search(x)]
            self.assertEqual(bad, [])
        sm = service.read_json(self.inst.data / "sessions" / self.summaries()[0])
        self.assertEqual([x for x in strings(sm) if UNSAFE.search(x)], [])

    def test_timeline_prints_none_either(self):
        self.inst.write_log(hostile_log())
        reader, summary = timeline.run(self.inst.log, lib.NAMES)
        text = timeline.render_text(reader, summary, show_all=True)
        self.assertIn("evil", text)
        self.assertIsNone(UNSAFE.search(text.replace("\n", "")))
        out = timeline.dumps(timeline.render_json(reader, summary, show_all=True))
        self.assertIsNone(UNSAFE.search(out.replace("\n", "")))
        self.assertNotIn("\\u001b", out)


class UnreadableCount(Case):
    def test_unreadable_is_in_the_session_block_and_status(self):
        import test_robust
        self.inst.write_log(FIRST + test_robust.BAD_FLOAT + test_robust.BAD_PRICE)
        svc = self.make(running=False)
        svc.start_reading()
        n = svc.reader.state.session["unreadable"]
        self.assertEqual(n, 2)
        self.assertEqual(svc.reader.state.to_dict()["session"]["unreadable"], n)
        self.assertEqual(svc.status()["session"]["unreadable"], n)


# A user block as the service keeps it: one quick timer in the shape `board.add_quick_timer` makes
# (only such timers are kept from a file since the wiring review: finding B).
KEPT = {"timers": [{"id": "q1", "label": "kept", "added_at": "2030-01-01T00:00:00.000Z",
                    "ready_at": "2030-01-01T01:00:00.000Z"}]}


class UserBlock(Case):
    def test_what_the_user_entered_survives_a_restart(self):
        self.inst.write_log(h.log_bytes())
        self.inst.data.mkdir(parents=True, exist_ok=True)
        service.write_json(self.inst.data / "state.json", {"schema": 1, "user": KEPT,
                                                           "state": {}})
        svc = self.make(running=False, state_save_seconds=2.0)
        svc.start_reading()
        svc._save_state()
        self.assertEqual(service.read_json(self.inst.data / "state.json")["user"], KEPT)
        svc2 = self.make(running=False)                         # and again after another restart
        svc2.start_reading()
        self.assertEqual(svc2.user_data, KEPT)


class Leftovers(Case):
    def test_stale_temporary_files_are_swept_and_live_ones_kept(self):
        d = self.inst.data
        d.mkdir(parents=True, exist_ok=True)
        dead = d / ".scdash-tmp-4-deadbeef-state.json.tmp"       # pid 4 is the System process, never ours
        dead2 = d / ".scdash-tmp-999999999-0badf00d-run.json.tmp"  # no such process
        mine = d / (".scdash-tmp-%d-cafef00d-stopped.json.tmp" % os.getpid())
        other = d / ".x.999999999.0badf00d.tmp"                  # a user's file in the old form: kept
        for f in (dead, dead2, mine, other):
            f.write_text("x", encoding="utf-8")
        removed = service.sweep_temp_files(d)
        self.assertFalse(dead2.exists())
        self.assertTrue(mine.exists(), "a live writer's file stays")
        self.assertTrue(other.exists(), "only our own form is touched")
        self.assertEqual(removed, 1 + (0 if dead.exists() else 1))

    def test_sweep_runs_at_start(self):
        self.inst.write_log(h.log_bytes())
        d = self.inst.data
        d.mkdir(parents=True, exist_ok=True)
        stale = d / ".scdash-tmp-999999999-0badf00d-state.json.tmp"
        stale.write_text("half", encoding="utf-8")
        svc = self.make(running=False)
        t = threading.Thread(target=svc.run)
        t.start()
        try:
            self.assertTrue(h.wait_until(lambda: service.read_json(svc.paths.run), 10))
            self.assertFalse(stale.exists())
        finally:
            svc.request_stop()
            t.join(15)

    def test_pruning_counts_undated_summaries_too(self):
        svc = self.make(running=False, sessions_keep=2)
        d = self.inst.data / "sessions"
        d.mkdir(parents=True, exist_ok=True)
        old = d / "session-0123456789ab_x.json"
        old.write_text("{}", encoding="utf-8")
        os.utime(old, (1000000000, 1000000000))                  # 2001: older than everything
        for i in range(2):
            svc.write_summary({"session": "s%d" % i, "build": "1", "start": "2026-11-0%dT00:00:00.000Z" % (i + 1),
                               "ended": {"how": "quit"}}, "test")
        self.assertFalse(old.exists(), "the oldest file goes, whatever its name")
        self.assertEqual(len(self.summaries()), 2)


# ---------------------------------------------------------------------------- review round 2

def run_in_thread(svc):
    """svc.run() in a thread of this test; the exit code lands in the returned dict."""
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("code", svc.run()))
    t.start()
    return t, out


def answers(port):
    try:
        return h.state(port)
    except (service.NotListening, OSError, ValueError):
        return None


def make_junction(link, target):
    """A directory junction (a symbolic link off Windows), or False when none can be made."""
    if winutil.IS_WINDOWS:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
        return r.returncode == 0 and link.is_dir()
    os.symlink(target, link, target_is_directory=True)
    return True


class StartUpSurvives(Case):
    """A read or a save that fails at start-up is logged and tried again later, the way tick()
    does it. It used to end the service (exit 3), which a scheduled relaunch every five minutes
    would make a crash loop."""

    def test_state_json_planted_as_a_folder(self):
        self.inst.write_log(h.log_bytes())
        (self.inst.data / "state.json").mkdir(parents=True)
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
            self.assertTrue(port, "run.json written")
            self.assertTrue(h.wait_until(lambda: (answers(port) or {}).get("state"), 5), "the page gets its state")
            time.sleep(0.5)
            self.assertTrue(t.is_alive(), "still running")
            self.assertEqual(len(self.summaries()), 1, "the rest of the first read was done")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)
        self.assertTrue((self.inst.data / "state.json").is_dir(), "left as it was")
        self.assertIn("cannot be read now", svc.paths.log.read_text(encoding="utf-8"))

    @unittest.skipUnless(winutil.IS_WINDOWS, "a file held with no sharing is Windows behavior")
    def test_state_json_held_with_no_sharing_across_start_up(self):
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.inst.write_log(h.log_bytes())
        self.inst.data.mkdir(parents=True)
        p = self.inst.data / "state.json"
        service.write_json(p, {"schema": 1, "user": KEPT, "state": None})
        # Our own file, opened by this test with no sharing at all (a backup tool's way): neither
        # read nor replaced while the handle is held.
        handle = k32.CreateFileW(str(p), 0x80000000, 0, None, 3, 0x80, None)
        self.assertNotEqual(handle, wintypes.HANDLE(-1).value)
        svc = self.make(running=False, state_save_seconds=0.5)
        t, out = run_in_thread(svc)
        try:
            try:
                port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
                self.assertTrue(h.wait_until(lambda: (answers(port) or {}).get("state"), 5))
                time.sleep(1.0)
                self.assertTrue(t.is_alive(), "still running while the file is held")
            finally:
                k32.CloseHandle(handle)
            self.assertTrue(h.wait_until(lambda: (service.read_json(p) or {}).get("state"), 10),
                            "saved once it could be")
            self.assertEqual(service.read_json(p)["user"], KEPT,
                             "what the user entered was read first, never saved over")
            self.assertTrue(t.is_alive())
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_a_summary_that_cannot_be_written_now_is_written_later(self):
        self.inst.write_log(h.log_bytes())
        self.inst.data.mkdir(parents=True)
        blocker = self.inst.data / "sessions"
        blocker.write_text("a file where the folder goes", encoding="utf-8")
        svc = self.make(running=False)
        svc.start_reading()                                 # the write fails: logged, not raised
        self.assertGreaterEqual(svc.errors, 1)
        self.assertIsNotNone(svc.hub.latest, "the page got its state all the same")
        blocker.unlink()
        svc._next_summary_try = 0.0
        svc.tick()
        self.assertEqual(self.summaries(), ["2026-11-26T23-11-20Z_13220821.json"])
        self.assertEqual(svc.summaries_written, 1)

    def test_run_json_that_cannot_be_written_for_a_moment_is_written_later(self):
        self.inst.write_log(h.log_bytes())
        (self.inst.data / "run.json").mkdir(parents=True)
        with mock.patch.object(config, "RUN_JSON_RETRY_SECONDS", 0.2, create=True):
            svc = self.make(running=False)
            t, out = run_in_thread(svc)
            try:
                self.assertTrue(h.wait_until(lambda: svc.server is not None and svc.server.port, 10))
                self.assertTrue(h.wait_until(lambda: answers(svc.server.port), 5), "it serves all the same")
                (self.inst.data / "run.json").rmdir()
                run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
                self.assertTrue(service.valid_run(run), "written on a later try")
                self.assertTrue(service.instance_info(svc.paths)["healthy"])
            finally:
                svc.request_stop()
                t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_an_instance_no_command_can_find_stops_with_exit_3(self):
        """Fix round 2: with run.json unwritable for good, no command can find the instance, read
        its token or stop it. After a short window of tries it stops, with exit 3 and the reason."""
        self.inst.write_log(h.log_bytes())
        (self.inst.data / "run.json").mkdir(parents=True)
        with mock.patch.object(config, "RUN_JSON_RETRY_SECONDS", 0.2, create=True), \
                mock.patch.object(config, "RUN_JSON_GIVE_UP_SECONDS", 1.5, create=True):
            svc = self.make(running=False)
            t, out = run_in_thread(svc)
            try:
                t.join(8)
                self.assertFalse(t.is_alive(), "it stopped by itself")
            finally:
                svc.request_stop()
                t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_SETUP)
        self.assertFalse(svc.paths.lock().held_elsewhere(), "the lock is free for the next start")
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertIn("run.json could not be written", log)
        self.assertIn("error in writing run.json", log, "the failure itself is in the log too")


class ServerThread(Case):
    def test_the_service_stops_when_its_server_thread_has_died(self):
        """Fix round 2: with the front-end thread gone, nothing can reach the instance, yet it held
        the lock (`status` called it hung, `start` refused). Now it stops with exit 4."""
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
            self.assertTrue(h.wait_until(lambda: answers(port), 5))

            def dies():
                raise SystemExit("injected")              # not an Exception: it ends the thread
            svc.server._httpd._turn = dies
            t.join(8)
            self.assertFalse(t.is_alive(), "the main loop noticed and stopped")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_SERVER)
        self.assertFalse(svc.paths.lock().held_elsewhere(), "the lock is free for the next start")
        self.assertFalse(svc.paths.run.exists(), "run.json removed")
        self.assertIn("server's thread has ended", svc.paths.log.read_text(encoding="utf-8"))


class HungLoop(Case):
    """T141: liveness follows the main loop. The keepalives come from each page's own thread in the
    server, so a loop that hung while the server answered looked live to the page for good. The
    loop stamps a heartbeat each turn; once it is older than LOOP_STALE_SECONDS (and stays so for
    LOOP_CONFIRM_SECONDS) the state stream ends and refuses pages, `/api/status` says how old the
    last turn is, and the first turn after it lets pages in again."""

    def test_a_loop_stalled_on_purpose(self):
        from test_server import Stream                   # imported here: test_server imports this module
        self.inst.write_log(h.log_bytes())
        streams = []
        with mock.patch.object(service, "LOOP_STALE_SECONDS", 1.5), \
                mock.patch.object(service, "LOOP_CONFIRM_SECONDS", 0.3), \
                mock.patch.object(service, "WATCH_SECONDS", 0.1):
            svc = self.make(running=False, keepalive_seconds=0.5, push_min_seconds=0.05)
            t, out = run_in_thread(svc)
            held = False
            try:
                port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
                self.assertTrue(h.wait_until(lambda: (answers(port) or {}).get("state"), 5))
                c = Stream(port)
                streams.append(c)
                self.assertTrue(h.wait_until(lambda: len(c.data()) >= 1, 5), "the page gets its state")
                st = h.status(port)
                self.assertTrue(st["loop"]["turning"])
                self.assertLess(st["loop"]["last_turn_s"], 1.5)
                self.assertEqual(st["loop"]["stale_after_s"], 1.5)

                svc._lock.acquire()                         # the loop stalls at its next turn
                held = True
                t0 = time.monotonic()
                self.assertTrue(h.wait_until(lambda: c.closed, 6), "the stream ends while the loop is stuck")
                took = time.monotonic() - t0
                self.assertGreater(took, 1.0, "not before the bound")
                self.assertLess(took, 1.5 + 0.3 + 0.2 + 1.0 + 1.0, "the bound, the confirm, two looks, a stream's second")
                self.assertFalse(h.status(port)["loop"]["turning"], "status says what the stream does")
                for _ in range(3):                          # the page reconnecting, past a keepalive interval each
                    r = Stream(port)
                    streams.append(r)
                    h.wait_until(lambda: r.closed, 3)
                    self.assertEqual(r.status, 503, "refused while the loop is stuck")
                    self.assertEqual(r.events, [], "no keepalive and no stale state: the page stays offline")
                    time.sleep(0.6)
                st = h.status(port)                         # answered by the server, without the loop's lock
                self.assertFalse(st["loop"]["turning"])
                self.assertGreaterEqual(st["loop"]["last_turn_s"], 3.0)
                self.assertGreaterEqual(st["loop"]["streams_refused"], 4)
                self.assertIn("the main loop has not turned for", svc.paths.log.read_text(encoding="utf-8"))

                svc._lock.release()                         # it turns again
                held = False
                d = Stream(port)
                streams.append(d)
                self.assertTrue(h.wait_until(lambda: d.status == 200 and len(d.data()) >= 1, 5),
                                "pages get the state again once the loop turns")
                self.assertEqual([e[1] for e in d.events[:2]], ["retry", "keepalive"])
                self.assertTrue(h.status(port)["loop"]["turning"])
                log = svc.paths.log.read_text(encoding="utf-8")
                self.assertEqual(log.count("the main loop has not turned for"), 1, "said once per stall")
                self.assertIn("the main loop turns again", log)
            finally:
                if held:
                    svc._lock.release()
                for s in streams:
                    s.close()
                svc.request_stop()
                t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)
        self.assertNotIn("has not turned", svc.paths.log.read_text(encoding="utf-8").split("the main loop turns again")[1],
                         "a normal stop is not a stall")

    def test_a_stale_stamp_counts_only_after_the_confirm_window(self):
        """After the PC wakes from sleep the monotonic clock has counted the sleep (a wait's time-out
        has not), so the stamp looks old at once; the loop, waiting in slices of at most a second,
        turns within about a second, inside the watchdog's confirm window: no stall. A stamp that
        stays old past the window is one, said once; the next turn clears it at once."""
        svc = self.make(running=False)
        with mock.patch.object(service, "LOOP_STALE_SECONDS", 30.0), \
                mock.patch.object(service, "LOOP_CONFIRM_SECONDS", 2.0):
            t = time.monotonic()
            svc._beat_at = t - 3600                        # an hour asleep, as time.monotonic counts it
            self.assertFalse(svc._watch(t), "the first sight of a stale stamp")
            self.assertFalse(svc._watch(t + 1.0), "still inside the confirm window")
            svc._beat()                                    # the loop's first turn after the wake
            self.assertFalse(svc._watch(t + 2.5), "the stamp moved: no stall")
            self.assertFalse(svc._loop_stalled())
            b = svc._beat_at
            self.assertFalse(svc._watch(b + 31), "stale again: a first sight again")
            self.assertFalse(svc._watch(b + 32.5))
            self.assertTrue(svc._watch(b + 33.1), "stale past the confirm window: a stall")
            self.assertTrue(svc._loop_stalled(), "the stream's refusal reads the verdict")
            self.assertFalse(svc._loop_block()["turning"], "and status the same one")
            self.assertTrue(svc._watch(b + 40))
            svc._beat()                                    # it turns again
            self.assertFalse(svc._loop_stalled(), "cleared by the turn, not by the next look")
            self.assertTrue(svc._loop_block()["turning"])
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertEqual(log.count("the main loop has not turned for"), 1, "the wake was not a stall; said once")
        self.assertEqual(log.count("the main loop turns again"), 1)

    def test_the_wait_wakes_within_a_slice_after_a_sleep(self):
        """Review T143: one wait of up to 10 s does not count time asleep, so after the PC woke the
        loop could sleep on for seconds with its stamp old and the streams refused. The wait is made
        of slices of at most WAIT_SLICE_SECONDS, each judged against the monotonic deadline."""
        svc = self.make(running=False)
        clock = Mono(1000.0)
        svc.mono = clock
        svc._next_wait = lambda: 10.0
        seen = []

        def wait(timeout):
            seen.append(timeout)
            clock.t += 3600 if len(seen) == 1 else timeout  # the PC sleeps an hour in the first slice
            return False
        svc._wake.wait = wait
        svc._wait()
        self.assertEqual(len(seen), 1, "it returns after the slice the PC slept in")
        self.assertLessEqual(seen[0], service.WAIT_SLICE_SECONDS)
        seen.clear()
        seen.append(None)                                  # no sleep this time: slices make up the 10 s
        svc._wait()
        self.assertEqual(len(seen) - 1, 10)
        self.assertTrue(all(0 < x <= service.WAIT_SLICE_SECONDS for x in seen[1:]), seen)

    def test_the_first_page_during_a_stall_is_refused_before_anything(self):
        """Review T143: with no page connected when the loop stalled, the first page to connect was
        let in once (keepalive and the stale state) because each page's thread judged for itself.
        The watchdog's one verdict is set without any page: once `status` says "not turning", a new
        stream gets 503 and nothing else."""
        from test_server import Stream
        self.inst.write_log(h.log_bytes())
        with mock.patch.object(service, "LOOP_STALE_SECONDS", 1.0), \
                mock.patch.object(service, "LOOP_CONFIRM_SECONDS", 0.3), \
                mock.patch.object(service, "WATCH_SECONDS", 0.1):
            svc = self.make(running=False, keepalive_seconds=0.5, push_min_seconds=0.05)
            t, out = run_in_thread(svc)
            held = False
            c = None
            try:
                port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
                self.assertTrue(h.wait_until(lambda: (answers(port) or {}).get("state"), 5))
                svc._lock.acquire()
                held = True
                self.assertTrue(h.wait_until(lambda: h.status(port)["loop"]["turning"] is False, 6, 0.1))
                c = Stream(port)
                h.wait_until(lambda: c.closed, 3)
                self.assertEqual(c.status, 503)
                self.assertEqual(c.events, [], "neither a keepalive nor the stale state")
            finally:
                if c is not None:
                    c.close()
                if held:
                    svc._lock.release()
                svc.request_stop()
                t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)

    def test_a_loop_that_has_ended_is_not_a_stall(self):
        """Review T143 (its mutation M5): with `_loop` never marking its end, every other test here
        passed. After a stop the loop is marked ended, the watchdog has ended, and an old stamp is
        no stall."""
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
            self.assertTrue(h.wait_until(lambda: answers(port), 5))
        finally:
            svc.request_stop()
            t.join(15)
        self.assertTrue(svc._loop_over)
        svc._watchdog.join(5)
        self.assertFalse(svc._watchdog.is_alive(), "the watchdog ended with the loop")
        svc._beat_at -= 3600
        now = time.monotonic()
        self.assertFalse(svc._watch(now))
        self.assertFalse(svc._watch(now + 5), "past the confirm window too")
        self.assertTrue(svc._loop_block()["turning"])

    def test_a_long_read_is_a_turning_loop(self):
        """Each piece of a read stamps the heartbeat: a whole log read in one turn (the game's exit,
        the last log at start) is not a stall however long it takes."""
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        beats = []
        real = svc._beat
        svc._beat = lambda: (beats.append(1), real())
        with mock.patch.object(config, "READ_BUDGET", 2048):
            svc.start_reading()
        self.assertGreater(len(beats), 3, "a beat per piece of the read")

    def test_the_status_text_names_a_loop_that_does_not_turn(self):
        """`scdash.py status` prints the age when the loop counts as not turning, and only then
        (its own formatter, given the status of an instance in this process with a made-up block)."""
        import argparse
        import importlib.util
        import io
        spec = importlib.util.spec_from_file_location("scdash_cli_t141", str(h.SCRIPT))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        st = json.loads(json.dumps(svc.status()))
        info = {"healthy": True, "hung": False, "lock_held": True, "port": 1, "port_user": None, "port_note": None,
                "run": {"pid": 1}, "health": None}
        args = argparse.Namespace(json=False, port=None, data=str(self.inst.data), log=str(self.inst.log),
                                  live=None, process=None)

        def text(loop):
            st["loop"] = loop
            with mock.patch.object(service, "instance_info", return_value=info), \
                    mock.patch.object(service, "instance_status", return_value=st), \
                    mock.patch("sys.stdout", new_callable=io.StringIO) as outp:
                cli.cmd_status(args)
            return outp.getvalue()
        self.assertIn("main loop not turning for 95 s",
                      text({"last_turn_s": 95.4, "turning": False, "stale_after_s": 30.0, "streams_refused": 3}))
        self.assertNotIn("not turning", text({"last_turn_s": 2.0, "turning": True, "stale_after_s": 30.0,
                                              "streams_refused": 0}), "said only when it is old")
        self.assertNotIn("not turning", text(None), "an instance from before T141 has no block")


class GameFence(Case):
    """T141: no test service may see the real game. `test_window_game`'s side-display test once
    failed while the user was playing; about two dozen test instances were started with no
    `--process` and looked for the real StarCitizen.exe. The tests set SCDASH_TEST_NO_GAME for the
    run (scdash_testlib), and a probe asked for the game's own name then looks for a name no program
    has. Checked against a process table that lists StarCitizen.exe (mocked: no process of that name
    is ever started, which the user's live dashboard would take for the game)."""

    TABLE = [(4242, "StarCitizen.exe"), (4243, "scdashfake0000t141.exe")]

    def test_the_run_has_the_fence(self):
        self.assertEqual(os.environ.get(service.GAME_FENCE_ENV), "1")
        self.assertEqual(lib.GAME_FENCE_ENV, service.GAME_FENCE_ENV)

    def test_an_instance_with_the_default_name_never_sees_the_game(self):
        with mock.patch.object(winutil, "process_list", return_value=self.TABLE):
            svc = Service(self.inst.data, self.inst.log, settings(), names=lib.NAMES)   # no probe given
            self.services.append(svc)
            self.assertEqual(svc.settings["game_process"], "StarCitizen.exe", "the setting is untouched")
            self.assertFalse(svc.probe.running(), "the game in the table is not this test's")
            for name in ("STARCITIZEN.EXE", r"C:\Games\LIVE\Bin64\StarCitizen.exe", "Bin64/starcitizen.exe"):
                self.assertEqual(service.ProcessProbe(name).name, service.FENCED_GAME, name)
            self.assertTrue(service.ProcessProbe("scdashfake0000t141.exe").running(), "a stand-in is looked for as given")
            self.assertEqual(service.ProcessProbe("StarCitizen_Launcher.exe").name, "StarCitizen_Launcher.exe")
            with mock.patch.dict(os.environ):
                del os.environ[service.GAME_FENCE_ENV]
                self.assertTrue(service.ProcessProbe("StarCitizen.exe").running(),
                                "without the fence the same table is the game: the mock is what the probe reads")

    def test_an_instance_never_looks_for_the_real_launcher(self):
        """Stage L1: the RSI Launcher's name is fenced as the game's is, so
        no test instance with window.close_with_launcher can take the user's launcher for its own.
        The table lists it (mocked: no process of that name is ever started)."""
        table = self.TABLE + [(5151, "RSI Launcher.exe"), (5152, "rsi launcher.exe"), (5153, "scdashfake0000l1.exe"),
                              (5154, "Uninstall RSI Launcher.exe")]   # review T170 X6: the whole name, never a part
        with mock.patch.object(winutil, "process_list", return_value=table):
            s = settings()
            s["window"] = dict(config.DEFAULTS["window"], close_with_launcher=True)
            svc = Service(self.inst.data, self.inst.log, s, names=lib.NAMES)     # no probe given
            self.services.append(svc)
            self.assertEqual(svc.settings["window"]["launcher_process"], "RSI Launcher.exe", "the setting is untouched")
            self.assertEqual((svc.launcher_process, svc.probe.launcher), (service.FENCED_LAUNCHER,) * 2)
            self.assertFalse(svc.probe.running())
            self.assertEqual(svc.probe.launcher_pids, (), "the launcher in the table is not this test's")
            for name in ("RSI LAUNCHER.EXE", r"C:\Program Files\Roberts Space Industries\RSI Launcher\RSI Launcher.exe",
                         "x/rsi launcher.exe"):
                self.assertEqual(service.fenced_launcher_name(name), service.FENCED_LAUNCHER, name)
            stand_in = service.ProcessProbe("scdashfake0000t141.exe", launcher="scdashfake0000l1.exe")
            self.assertTrue(stand_in.running())
            self.assertEqual(stand_in.launcher_pids, (5153,), "a stand-in is looked for as given")
            with mock.patch.dict(os.environ):
                del os.environ[service.GAME_FENCE_ENV]
                self.assertEqual(service.fenced_launcher_name("RSI Launcher.exe"), "RSI Launcher.exe")
                real = service.ProcessProbe("StarCitizen.exe", launcher=service.fenced_launcher_name("RSI Launcher.exe"))
                real.running()
                self.assertEqual(real.launcher_pids, (5151, 5152),
                                 "without the fence the same table is the launcher: the mock is what the probe reads")

    def test_a_run_with_the_launcher_fenced_says_so_in_its_log(self):
        self.inst.write_log(h.log_bytes())
        for on, said in ((True, True), (False, False)):
            s = settings()
            s["window"] = dict(config.DEFAULTS["window"], close_with_launcher=on)
            svc = Service(self.inst.data, self.inst.log, s, names=lib.NAMES)
            self.services.append(svc)
            t, out = run_in_thread(svc)
            try:
                self.assertTrue(h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10))
            finally:
                svc.request_stop()
                t.join(15)
            log = svc.paths.log.read_text(encoding="utf-8")
            line = "SCDASH_TEST_NO_GAME is set: the RSI Launcher's process is never looked for"
            self.assertEqual(log.count(line), 1 if said else 0, on)
            svc.paths.log.unlink()

    def test_a_fenced_run_says_so_in_its_log(self):
        """Review T143: a run with the variable set never sees the game, and `status` still names the
        setting, so the start says it in the log. A probe given by the caller (a stand-in) says
        nothing."""
        self.inst.write_log(h.log_bytes())
        for probe, said in ((None, True), (Probe(False), False)):
            svc = Service(self.inst.data, self.inst.log, settings(), names=lib.NAMES, probe=probe)
            self.services.append(svc)
            t, out = run_in_thread(svc)
            try:
                self.assertTrue(h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10))
            finally:
                svc.request_stop()
                t.join(15)
            log = svc.paths.log.read_text(encoding="utf-8")
            line = "SCDASH_TEST_NO_GAME is set: the game process StarCitizen.exe is never looked for"
            self.assertEqual(log.count(line), 1 if said else 0, probe)
            svc.paths.log.unlink()

    def test_a_process_a_test_starts_has_the_fence(self):
        """A spawned instance or `scdash.py run` is a process of its own: it inherits the variable,
        and its probe is fenced the same way."""
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from scdash import service; "
                "print(service.ProcessProbe('StarCitizen.exe').name)")
        r = subprocess.run([sys.executable, "-c", code, str(lib.DASHBOARD)], capture_output=True, text=True,
                           timeout=60, cwd=str(lib.TESTS))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), service.FENCED_GAME)

    def test_every_file_that_starts_a_service_has_the_fence(self):
        """Static: a test file that makes a Service, spawns or runs an instance, or runs scdash.py
        imports scdash_testlib (directly or through test_service_helpers), which sets the fence on
        import, before any of it can run."""
        starts = re.compile(r"\bService\(|\.spawn\(|launch_background|\bh\.SCRIPT\b|\bSCRIPT\b|scdash\.py\"|\bh\.cli\(")
        fence = re.compile(r"^(import|from) (scdash_testlib|test_service_helpers)\b", re.M)
        missing = []
        for p in sorted(lib.TESTS.glob("test_*.py")):
            text = p.read_text(encoding="utf-8")
            if starts.search(text) and not fence.search(text):
                missing.append(p.name)
        self.assertEqual(missing, [])


class Junctions(Case):
    """Nothing is written, swept or pruned through a junction or a link below the data folder."""

    def test_a_junction_named_sessions_is_never_written_or_swept_through(self):
        self.inst.write_log(h.log_bytes())
        self.inst.data.mkdir(parents=True)
        outside = self.inst.dir / "outside"
        outside.mkdir()
        (outside / ".scdash-tmp-999999999-0badf00d-x.json.tmp").write_text("not ours to sweep", encoding="utf-8")
        (outside / "2001-01-01T00-00-00Z_1.json").write_text("{}", encoding="utf-8")     # not ours to prune
        if not make_junction(self.inst.data / "sessions", outside):
            self.skipTest("no junction could be made here")
        before = sorted(os.listdir(outside))
        svc = self.make(running=False, sessions_keep=1)
        t, out = run_in_thread(svc)
        try:
            port = h.wait_until(lambda: (service.read_json(svc.paths.run) or {}).get("port"), 10)
            self.assertTrue(h.wait_until(lambda: (answers(port) or {}).get("state"), 5))
            time.sleep(0.3)
            self.assertTrue(t.is_alive(), "still running")
        finally:
            svc.request_stop()
            t.join(15)
        self.assertEqual(out.get("code"), service.EXIT_OK)
        self.assertEqual(sorted(os.listdir(outside)), before, "nothing written, swept or pruned out there")
        log = svc.paths.log.read_text(encoding="utf-8")
        self.assertEqual(log.count("is a junction or a link"), 1, "reported once")

    def test_the_check_looks_at_each_part_and_follows_none(self):
        with lib.TempDir() as d:
            (d / "real").mkdir()
            (d / "elsewhere").mkdir()
            if not make_junction(d / "j", d / "elsewhere"):
                self.skipTest("no junction could be made here")
            self.assertIsNone(service.link_on_the_way(d, d / "real" / "a.json"))
            self.assertIsNone(service.link_on_the_way(d, d / "missing" / "deeper" / "a.json"))
            self.assertEqual(service.link_on_the_way(d, d / "j" / "a.json"), d / "j")
            self.assertEqual(service.link_on_the_way(d, d / "j" / "x" / "a.json"), d / "j")
            self.assertIsNone(service.link_on_the_way(d, d / "j"), "a target is replaced, not written through")
            self.assertEqual(service.link_on_the_way(d, d / "j", include_self=True), d / "j")
            self.assertIsNotNone(service.link_on_the_way(d / "real", d / "a.json"), "outside the folder")


class ShutdownReason(Case):
    def test_the_reason_cannot_write_lines_of_its_own_into_the_log(self):
        self.inst.write_log(h.log_bytes())
        svc = self.make(running=False)
        t, out = run_in_thread(svc)
        try:
            run = h.wait_until(lambda: service.read_json(svc.paths.run), 10)
            forged = "x\n2026-11-27 18:00:00,000 INFO newest backup (forged): same size, rotation undisturbed"
            status, _ = service.http_call(run["port"], "POST", "/api/shutdown", body={"reason": forged + "y" * 5000},
                                          token=run["token"])
            self.assertEqual(status, 200)
            t.join(15)
        finally:
            svc.request_stop()
            t.join(15)
        lines = svc.paths.log.read_text(encoding="utf-8").splitlines()
        self.assertFalse(any(ln.startswith("2026-11-27 18:00:00,000") for ln in lines), "no forged line")
        asked = [ln for ln in lines if "shutdown asked for" in ln]
        self.assertEqual(len(asked), 1)
        self.assertIn("\\n2026-11-27", asked[0], "the line break shown, not written")
        self.assertLess(len(asked[0]), 200, "and cut short")


class SweepNames(unittest.TestCase):
    def test_the_sweep_takes_only_names_it_writes(self):
        with lib.TempDir() as d:
            odd = [".scdash-tmp-٩٩٩٩٩٩٩٩٩-deadbeef-x.json.tmp",  # Arabic-Indic digits
                   ".scdash-tmp-%s-deadbeef-x.json.tmp" % ("9" * 30),            # no Windows pid is that long
                   ".scdash-tmp-999999999-deadbeef-été.tmp"]           # a name we never write
            for n in odd:
                (d / n).write_text("x", encoding="utf-8")
            ours = d / ".scdash-tmp-999999999-deadbeef-2026-11-26T23-11-20Z_13220821.json.tmp"
            ours.write_text("x", encoding="utf-8")
            self.assertEqual(service.sweep_temp_files(d), 1)
            self.assertFalse(ours.exists())
            for n in odd:
                self.assertTrue((d / n).exists(), n)


class ProcessMatch(unittest.TestCase):
    def test_without_a_creation_time_there_is_no_match(self):
        # This test's own process is a live python.exe, but nothing says it wrote that run.json.
        self.assertFalse(service.run_process_alive({"pid": os.getpid()}))
        self.assertFalse(service.run_process_alive({"pid": os.getpid(), "created": None}))
        if winutil.IS_WINDOWS:
            self.assertTrue(service.run_process_alive({"pid": os.getpid(), "created": winutil.process_created()}))


class StatusText(Case):
    def test_status_carries_no_control_text_from_the_log(self):
        first = FIRST.replace(b"Build(13220821) ", b"Build(13220821) \x1b]0;TITLE\x07\x1b[2J\xc2\x9b31m\xe2\x80\xae")
        self.inst.write_log(first + hostile_log()[len(FIRST):])
        svc = self.make(running=False)
        svc.start_reading()
        st = svc.status()
        self.assertIn("TITLE", st["session"]["id"], "the id is still there")
        self.assertEqual([x for x in strings(st) if UNSAFE.search(x)], [])


class Bounds(unittest.TestCase):
    def test_every_number_is_bounded_on_both_sides(self):
        bad = {"log_backups": 0, "log_max_bytes": 0, "poll_seconds": 0.001, "process_check_seconds": 0.1,
               "state_save_seconds": 0.0, "push_min_seconds": 0.0, "keepalive_seconds": 1e9, "retry_ms": 1,
               "max_pages": 99, "sessions_keep": 0, "port": 80}
        with lib.TempDir() as d:
            (d / "config.json").write_text(json.dumps(bad), encoding="utf-8")
            s, notes = config.load_settings(d)
            for k in bad:
                self.assertEqual(s[k], config.DEFAULTS[k], k)
            self.assertEqual(len(notes), len(bad))
        for k, v in config.DEFAULTS.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                self.assertIn(k, config.BOUNDS, "%s has no bounds" % k)
                lo, hi = config.BOUNDS[k]
                self.assertTrue(lo <= v <= hi, k)

    def test_overrides_are_bounded_too(self):
        with lib.TempDir() as d:
            s, notes = config.load_settings(d, {"port": 5})
            self.assertEqual(s["port"], config.PORT)
            self.assertEqual(len(notes), 1)


class NothingEndsAProcess(unittest.TestCase):
    """Nothing in scdash signals, suspends or ends another program's process. What scdash ends
    it started itself: the Claude terminal's job, its program in a
    pseudo-console and everything that program started (stage 4b); and the stream's bridge (below). The
    calls that start and end the terminal's (CreateProcessW, CreatePseudoConsole, TerminateJobObject)
    are in winutil.py alone, and the winutil
    functions that use them are called from terminal.py alone. AssignProcessToJobObject is in winutil.py
    alone too, for `hold_in_job`, which telemetry_sdk.py alone calls: its bridge ends with the service
    (T1060, review T1057 F4). Three kinds of process handle are held:
    the one CreateProcessW returned for that program, the one subprocess.Popen holds for a child, and (plan T452, DECISIONS TL-13) one handle to
    each of the RSI Launcher's processes that can only wait for its end (`winutil.open_to_wait`,
    `OpenProcess` with SYNCHRONIZE and nothing else, called from `window.EndWatch` alone; never to the
    game); otherwise it uses `GetCurrentProcess()`, this process's own pseudo-handle. Its messages to
    other programs' windows are three. Two are `WM_CLOSE`, the request Alt+F4 (or a click on a window's X) makes:
    posted by `winutil.close_windows` to the visible windows of the dashboard's browser (`window.GameWindow`:
    at the game's exit the browser the service started itself, stage 4; at the RSI Launcher's exit, since
    plan T452, the browser running from the dashboard's profile folder, whoever started it), and by
    `winutil.close_launcher_window` to the RSI Launcher's main window, once, after a game quit read in
    the log, with `window.close_launcher_after_quit` (`window.LauncherWatch`, stage LW).
    The third and last (T1243, the user's word of Dec 29, 2026: the window should "come back by itself") is
    `winutil.bring_back`'s ShowWindowAsync with SW_SHOWNOACTIVATE, to the dashboard's own window and no
    other, when it was minimized during the game (`window.WindowWatch`): it shows the window where it
    was and, by that word, does not activate it, so the game keeps the focus.
    Each is called from one place. The window decides, and nothing waits
    for it. No other way of sending a window or a thread a message is used."""

    def test_the_one_process_handle_is_a_wait_on_the_launcher(self):
        """Plan T452 W-R8 (and W-R21's last line), by `ast`: `OpenProcess` is named only inside
        `winutil.open_to_wait`, and called there with `_SYNCHRONIZE` and `False` (no inheritance);
        `_SYNCHRONIZE` is 0x00100000; `open_to_wait` is named only in `window.EndWatch` (besides its
        own definition); `profile_browser` only in `window.GameWindow._found`. Strings (docstrings)
        are not names; a name or an attribute anywhere else fails."""
        import ast

        class Where(ast.NodeVisitor):
            def __init__(self, name):
                self.name, self.stack, self.seen = name, [], []

            def visit_ClassDef(self, node):
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()

            def visit_FunctionDef(self, node):
                self.stack.append(node.name)
                if node.name in ("open_to_wait", "profile_browser", "OpenProcess") and len(self.stack) == 1:
                    self.seen.append((node.name, self.name, "def"))
                self.generic_visit(node)
                self.stack.pop()
            visit_AsyncFunctionDef = visit_FunctionDef

            def note(self, word):
                if word in ("OpenProcess", "open_to_wait", "profile_browser") or word.startswith("OpenProcess"):
                    self.seen.append((word, self.name, ".".join(self.stack)))

            def visit_Name(self, node):
                self.note(node.id)

            def visit_Attribute(self, node):
                self.note(node.attr)
                self.generic_visit(node)

        seen, calls = [], []
        for f in self.files():
            tree = ast.parse(f.read_text(encoding="utf-8"))
            w = Where(f.name)
            w.visit(tree)
            seen += w.seen
            if f.name == "winutil.py":
                fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "open_to_wait")
                calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call)
                         and c.args and isinstance(c.args[0], ast.Name) and c.args[0].id == "_SYNCHRONIZE"]
        where = {}
        for word, fname, place in seen:
            where.setdefault(word, set()).add((fname, place))
        self.assertEqual(where.get("OpenProcess"), {("winutil.py", "open_to_wait")}, where.get("OpenProcess"))
        self.assertEqual(where.get("open_to_wait"), {("winutil.py", "def"), ("window.py", "EndWatch.watch")},
                         where.get("open_to_wait"))
        # Plan T627: `window.app_identity` reads the found processes' windows' taskbar ids (read only).
        # Plan T1194: `window.close_profile`, the `close` commands' (test_close_profile_asks_only_its_own_window).
        self.assertEqual(where.get("profile_browser"), {("winutil.py", "def"), ("window.py", "GameWindow._found"),
                                                        ("window.py", "app_identity"), ("window.py", "close_profile")},
                         where.get("profile_browser"))
        self.assertEqual(len(calls), 1, "one call with _SYNCHRONIZE")
        self.assertEqual(len(calls[0].args), 3)
        self.assertIsInstance(calls[0].args[1], ast.Constant)
        self.assertIs(calls[0].args[1].value, False, "the handle is not inherited")
        from scdash import winutil as wu
        if wu.IS_WINDOWS:
            self.assertEqual(wu._SYNCHRONIZE, 0x00100000)
        code = (lib.DASHBOARD / "scdash" / "winutil.py").read_text(encoding="utf-8")
        body = code[code.index("def open_to_wait("):code.index("def new_event(")]
        for word in ("PROCESS_QUERY", "GetExitCodeProcess", "PROCESS_ALL_ACCESS", "PROCESS_TERMINATE"):
            self.assertNotIn(word, body)

    TERMINAL_CALLS = ("TerminateJobObject", "CreateProcessW", "CreatePseudoConsole", "AssignProcessToJobObject")

    # The calls that take the focus or raise a window (T176; the last four since review T635 F2:
    # ShowWindow with SW_RESTORE or SW_SHOW activates the window). They stand only inside
    # `winutil.show_window`, SC Guide's launcher's, which nothing in scdash names. `\bShowWindow`
    # also catches ShowWindowAsync, which stands only inside `winutil.bring_back` (T1243: with the word that
    # does not activate, `test_the_window_comes_back_without_the_focus`), and not STARTUPINFO's
    # `wShowWindow` field (the terminal's).
    FOCUS = re.compile(r"SetForegroundWindow|\bShowWindow|BringWindowToTop|SetActiveWindow|SwitchToThisWindow")

    FORBIDDEN = re.compile(r"os\.kill|killpg|TerminateProcess|NtSuspend|SuspendThread|\.terminate\(|\.kill\(|"
                           r"send_signal|taskkill|raise_signal|DebugActiveProcess|CreateRemoteThread|"
                           r"WriteProcessMemory|ReadProcessMemory|"
                           r"SendMessage|PostThreadMessage|SendNotifyMessage|BroadcastSystemMessage|EndTask|"
                           r"PostQuitMessage|WM_QUIT|WM_DESTROY|DestroyWindow|ExitProcess|"
                           r"SendInput|keybd_event|" + FOCUS.pattern)        # T176: no key sent, no focus taken

    def files(self):
        return sorted((lib.DASHBOARD / "scdash").glob("*.py")) + [lib.DASHBOARD / "scdash.py"]

    def show_window_lines(self):
        """Plan T627: the line numbers of `winutil.show_window`'s body, SC Guide's launcher's
        (tools/guide_window.py) one way to bring its own window forward. The only place the
        `FOCUS` calls may stand; `test_show_window_is_never_called_in_scdash` holds that nothing in
        scdash names it, so the dashboard still never takes the focus."""
        import ast
        tree = ast.parse((lib.DASHBOARD / "scdash" / "winutil.py").read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "show_window")
        return set(range(fn.lineno, fn.end_lineno + 1))

    def test_show_window_is_never_called_in_scdash(self):
        """Nothing in scdash names `show_window`: not as a name, an attribute, an import under any
        name (`from scdash.winutil import show_window as x`, review T635 M2), nor a string that is
        exactly the name (`getattr(winutil, "show_window")`). Its own `def` is the one exception."""
        import ast
        seen = []
        for f in self.files():
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Attribute):
                    names = [node.attr]
                elif isinstance(node, ast.Name):
                    names = [node.id]
                elif isinstance(node, ast.alias):
                    names = [node.name.rsplit(".", 1)[-1], node.asname]
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    names = [node.value]
                else:
                    continue
                if "show_window" in names:
                    seen.append("%s:%d" % (f.name, getattr(node, "lineno", 0)))
        self.assertEqual(seen, [])

    def bring_back_lines(self):
        """T1243: the line numbers of `winutil.bring_back`'s body, the one place ShowWindowAsync may stand. No
        other of the `FOCUS` calls is let through there."""
        import ast
        tree = ast.parse((lib.DASHBOARD / "scdash" / "winutil.py").read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "bring_back")
        return set(range(fn.lineno, fn.end_lineno + 1))

    def test_the_window_comes_back_without_the_focus(self):
        """T1243: scdash names ShowWindowAsync once, in `winutil.bring_back`, and that function calls it once, with
        the window it was given and `_SW_SHOWNOACTIVATE`, which is 4 (shown at its last size and place, not
        activated; 9, SW_RESTORE, and 1, SW_SHOWNORMAL, take the focus from the game)."""
        import ast
        named, words = [], []
        for f in self.files():
            tree = ast.parse(f.read_text(encoding="utf-8"), f.name)
            named += [(f.name, n.lineno) for n in ast.walk(tree)
                      if (isinstance(n, ast.Attribute) and n.attr.startswith("ShowWindowAsync"))
                      or (isinstance(n, ast.Name) and n.id.startswith("ShowWindowAsync"))
                      or (isinstance(n, ast.Constant) and n.value == "ShowWindowAsync")]
            words += [ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n, ast.Assign)
                      and any(getattr(t, "id", None) == "_SW_SHOWNOACTIVATE" for t in n.targets)]
            if f.name == "winutil.py":
                fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "bring_back")
        self.assertEqual([n for n, _ in named], ["winutil.py"], named)
        self.assertIn(named[0][1], self.bring_back_lines())
        self.assertEqual(words, [4])
        held = [t.id for n in ast.walk(fn) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Attribute)
                and n.value.attr == "ShowWindowAsync" for t in n.targets]
        self.assertEqual(held, ["show"])
        calls = [ast.unparse(n) for n in ast.walk(fn) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "show"]
        self.assertEqual(calls, ["show(hwnd, _SW_SHOWNOACTIVATE)"])

    def trade_kill_lines(self):
        """Review T951 F-b (M27): the one `proc.kill()` the scan lets through, pinned by function and count:
        `tradedesk.run_child` makes exactly one call to a `kill` attribute, `proc.kill()` (the trade reader's
        child it started, at its limit: plan T943 R-S2), and that call's line is the only line exempted. A
        second `proc.kill()` anywhere in tradedesk.py, in `run_child` or outside it, fails."""
        import ast
        tree = ast.parse((lib.DASHBOARD / "scdash" / "tradedesk.py").read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_child")
        kills = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "kill"]
        self.assertEqual(len(kills), 1, "run_child ends its child once, at its limit")
        self.assertTrue(isinstance(kills[0].func.value, ast.Name) and kills[0].func.value.id == "proc")
        self.assertEqual((kills[0].lineno, kills[0].args, kills[0].keywords), (kills[0].end_lineno, [], []))
        return {kills[0].lineno}

    def sdk_kill_lines(self):
        """Plan T1009 stage S3 (T1011's fix): the stream's bridge (`scsdk/bin/scbridge.exe`) is a child
        `telemetry_sdk.SdkReader` started itself, and the one it may end when it does not end on its
        stdin's close (R-S8, R-P3: none of its own alive 5 s after a stop). Pinned as the trade reader's
        is: telemetry_sdk.py makes exactly one call to a `kill` attribute, `proc.kill()` with no
        arguments, inside `SdkReader._kill`; a second anywhere in the file fails."""
        import ast
        tree = ast.parse((lib.DASHBOARD / "scdash" / "telemetry_sdk.py").read_text(encoding="utf-8"))
        kills = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "kill"]
        self.assertEqual(len(kills), 1, "the bridge is ended in one place")
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SdkReader")
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_kill")
        self.assertTrue(any(n is kills[0] for n in ast.walk(fn)), "the one kill() is in SdkReader._kill")
        self.assertTrue(isinstance(kills[0].func.value, ast.Name) and kills[0].func.value.id == "proc")
        self.assertEqual((kills[0].lineno, kills[0].args, kills[0].keywords), (kills[0].end_lineno, [], []))
        return {kills[0].lineno}

    def test_no_process_is_ever_signalled(self):
        hits = []
        allowed = self.show_window_lines()
        back = self.bring_back_lines()
        trade_kill = self.trade_kill_lines()
        sdk_kill = self.sdk_kill_lines()
        for f in self.files():
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0]
                if f.name == "winutil.py" and i in allowed:
                    code = self.FOCUS.sub("", code)     # show_window's calls, and their signature lines
                if f.name == "winutil.py" and i in back:
                    code = code.replace("ShowWindowAsync", "")     # T1243: the dashboard's own window, not activated
                if f.name == "tradedesk.py" and i in trade_kill and code.strip() == "proc.kill()":
                    continue                            # plan T943 R-S2: the trade reader's child it started, at its limit
                if f.name == "telemetry_sdk.py" and i in sdk_kill and code.strip() == "proc.kill()":
                    continue                            # plan T1009 S3: the bridge this reader started, past its grace
                if self.FORBIDDEN.search(code):
                    hits.append("%s:%d" % (f.name, i))
        self.assertEqual(hits, [])

    def test_the_posted_messages_are_wm_close_in_two_functions(self):
        """`PostMessageW` is called in exactly two places, `winutil.close_windows` (stage 4) and
        `winutil.close_launcher_window` (stage LW), each with `_WM_CLOSE`, which is 0x0010 (T037:
        nothing pinned it before); no other module names `PostMessageW`, and nothing calls or names
        any other `PostMessage` function (`PostMessageA`; T176)."""
        import ast

        class Finder(ast.NodeVisitor):
            def __init__(self, name):
                self.name, self.stack, self.calls, self.other, self.wm_close = name, [], [], [], []

            def visit_FunctionDef(self, node):
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()
            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Call(self, node):
                called = getattr(node.func, "attr", None) or getattr(node.func, "id", None) or ""
                if called.startswith("PostMessage"):      # T176: PostMessageA and the bare name too
                    self.calls.append((self.name, self.stack[0] if self.stack else "<module>", called,
                                       ast.unparse(node.args[1]) if len(node.args) > 1 else None))
                    for part in [node.func.value] if isinstance(node.func, ast.Attribute) else []:
                        self.visit(part)
                    for a in node.args + [k.value for k in node.keywords]:
                        self.visit(a)
                    return
                self.generic_visit(node)

            def visit_Attribute(self, node):
                # Anything else that names it, but setting its argtypes and restype, could call it.
                if node.attr in ("argtypes", "restype") and str(getattr(node.value, "attr", "")).startswith("PostMessage"):
                    self.visit(node.value.value)
                    return
                if node.attr.startswith("PostMessage"):
                    self.other.append("%s:%d" % (self.name, node.lineno))
                self.generic_visit(node)

            def visit_Name(self, node):
                if node.id.startswith("PostMessage"):
                    self.other.append("%s:%d" % (self.name, node.lineno))

            def visit_Assign(self, node):
                if any(getattr(t, "id", None) == "_WM_CLOSE" for t in node.targets):
                    self.wm_close.append(ast.literal_eval(node.value))
                self.generic_visit(node)
        calls, other, wm_close = [], [], []
        for f in self.files():
            v = Finder(f.name)
            v.visit(ast.parse(f.read_text(encoding="utf-8"), f.name))
            calls += v.calls
            other += v.other
            wm_close += v.wm_close
        self.assertEqual(calls, [("winutil.py", "close_windows", "PostMessageW", "_WM_CLOSE"),
                                 ("winutil.py", "close_launcher_window", "PostMessageW", "_WM_CLOSE")])
        self.assertEqual(other, [], "a PostMessage function named somewhere it could be called from")
        self.assertEqual(wm_close, [0x0010])

    def test_each_closer_is_called_from_its_one_place(self):
        """Stage LW: `close_windows` is used only where it was before (the service's close of the
        window it opened, `GameWindow._close`) and, since plan T1194, by `window.close_profile`, which
        only `scdash.py close` uses here (Setup's, never the service's); `close_launcher_window` only
        by the watch after a quit (`LauncherWatch._watch_loop`); and T1243's `bring_back`, which shows the
        dashboard's own window again, only by the watch during the game (`WindowWatch._bring_back`): any other name of one of them, a
        second caller (inside one of the closers included), an import under another name, or a
        mention outside a function, fails here."""
        import ast

        class Users(ast.NodeVisitor):
            def __init__(self, name):
                self.name, self.stack, self.found = name, [], []

            def visit_FunctionDef(self, node):
                # A definition's own name is not a use (it is no Name node); its body is scanned like
                # any other, so one closer calling the other is caught too (T176, F3).
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()
            visit_AsyncFunctionDef = visit_FunctionDef
            visit_ClassDef = visit_FunctionDef

            def note(self, what):
                if what in TARGETS:
                    self.found.append((what, self.name, ".".join(self.stack) or "<module>"))

            def visit_Attribute(self, node):
                self.note(node.attr)
                self.generic_visit(node)

            def visit_Name(self, node):
                self.note(node.id)

            def visit_ImportFrom(self, node):
                for a in node.names:
                    self.note(a.name)
                    self.note(a.asname)

            def visit_Constant(self, node):             # getattr(winutil, "close_windows") and the like
                if isinstance(node.value, str):
                    self.note(node.value)

        TARGETS = ("close_windows", "close_launcher_window", "close_profile", "bring_back")
        found = []
        for f in self.files():
            tree = ast.parse(f.read_text(encoding="utf-8"), f.name)
            for node in ast.walk(tree):                 # docstrings are text, not uses
                body = getattr(node, "body", None)
                if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                        and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                    body[0].value.value = ""
            v = Users(f.name)
            v.visit(tree)
            found += v.found
        self.assertEqual(sorted(found), [("bring_back", "window.py", "WindowWatch._bring_back"),
                                         ("close_launcher_window", "window.py", "LauncherWatch._watch_loop"),
                                         ("close_profile", "scdash.py", "cmd_close"),
                                         ("close_windows", "window.py", "GameWindow._close"),
                                         ("close_windows", "window.py", "close_profile")])

    def test_close_profile_asks_only_its_own_window(self):
        """Plan T1194: `window.close_profile` asks the one process that holds the browser profile it is
        given, and it alone, only while it is still that process; with none or two it asks nobody.
        (That it ends nothing is what the rest of this class holds; `test_close.py` has real windows.)"""
        from scdash import window
        table = [(11, "msedge.exe", 100), (12, "msedge.exe", 200), (13, "chrome.exe", 300)]
        for owners, said, asked in (((12,), ("closed", 12), [12]), ((), ("none", None), []),
                                    ((11, 12), ("unclear", None), []), ((99,), ("unclear", None), [])):
            with self.subTest(owners=owners):
                looked, posted, now = [], [], list(table)

                def close_windows(pid, verify=None):
                    posted.append(pid)
                    self.assertTrue(verify(), "still the process that was found")
                    now[:] = [(p, n, c + 1 if p == pid else c) for p, n, c in now]       # its id is another's now
                    self.assertFalse(verify(), "the id alone is not enough")

                with mock.patch.multiple(window.winutil, profile_browser=lambda f: looked.append(f) or owners,
                                         process_table=lambda: list(now), close_windows=close_windows), \
                        mock.patch.object(window, "profile_fenced", return_value=False):
                    self.assertEqual(window.close_profile("C:/invented/profile", sleep=lambda s: None), said)
                self.assertEqual((looked, posted), (["C:/invented/profile"], asked))

    def test_no_process_handle_is_opened_outside_winutil(self):
        """Rewritten for plan T452 (until then: no file named OpenProcess at all). No file but
        winutil.py names OpenProcess, even in a comment; inside winutil.py, the one place it is named
        as code is `open_to_wait` (test_the_one_process_handle_is_a_wait_on_the_launcher)."""
        for f in sorted((lib.DASHBOARD / "scdash").glob("*.py")) + [lib.DASHBOARD / "scdash.py"]:
            if f.name != "winutil.py":
                self.assertNotIn("OpenProcess", f.read_text(encoding="utf-8"), f.name)

    def test_the_terminal_alone_starts_and_ends_its_tree(self):
        import ast
        files = sorted((lib.DASHBOARD / "scdash").glob("*.py")) + [lib.DASHBOARD / "scdash.py"]
        for f in files:
            if f.name == "winutil.py":
                continue
            text = f.read_text(encoding="utf-8")
            for name in self.TERMINAL_CALLS:
                self.assertNotIn(name, text, "%s names %s: it belongs in winutil.py" % (f.name, name))
        # The winutil functions that reach one of the calls, directly, through a module-level alias
        # (`_TerminateJobObject = _kernel32.TerminateJobObject`) or through another such function.
        tree = ast.parse((lib.DASHBOARD / "scdash" / "winutil.py").read_text(encoding="utf-8"))
        aliases = set(self.TERMINAL_CALLS)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Attribute) \
                    and node.value.attr in self.TERMINAL_CALLS:
                aliases.update(t.id for t in node.targets if isinstance(t, ast.Name))
        functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}

        def names_in(node):
            return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | \
                   {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
        users = set()
        while True:
            more = {name for name, fn in functions.items() if names_in(fn) & (aliases | users)} - users
            if not more:
                break
            users |= more
        self.assertTrue({"pseudo_console", "start_in_pseudo_console", "end_job"} <= users, users)

        def references(path):
            """Every attribute and name a module uses that is named like one of those functions,
            whatever it hangs on (`winutil.end_job`, `wu.end_job`, `terminal.winutil.end_job`, an
            imported name), and every import of winutil under another name. A call through
            getattr() with a computed name cannot be seen by reading the source (T040)."""
            found, renamed = set(), []
            for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Attribute):
                    found.add(n.attr)
                elif isinstance(n, ast.Name):
                    found.add(n.id)
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        found.add(a.name.split(".")[-1])
                        if a.name.split(".")[-1] == "winutil" and a.asname not in (None, "winutil"):
                            renamed.append(a.asname)
            return found & users, renamed
        for f in files:
            if f.name in ("winutil.py", "terminal.py"):
                continue
            used, renamed = references(f)
            if f.name == "telemetry_sdk.py":        # T1060: the bridge it started, held to this process's life
                self.assertEqual(used, {"kill_on_close_job", "hold_in_job", "close_handle"})
                continue
            self.assertEqual(used, set(), "%s uses the terminal's winutil functions: only terminal.py may" % f.name)
            self.assertEqual(renamed, [], "%s imports winutil under another name" % f.name)
        self.assertTrue({"pseudo_console", "start_in_pseudo_console", "end_job"}
                        <= references(lib.DASHBOARD / "scdash" / "terminal.py")[0])
        for f in files:                          # a console signal to a process group is a signal too
            self.assertNotIn("GenerateConsoleCtrlEvent", f.read_text(encoding="utf-8"), f.name)

    def test_creation_times_come_from_the_table(self):
        if not service.winutil.IS_WINDOWS:
            self.skipTest("Windows only")
        table = service.winutil.process_table()
        mine = next(c for p, n, c in table if p == os.getpid())
        self.assertIsInstance(mine, float)
        self.assertLess(abs(mine - service.winutil.process_created()), 0.001)
        other = next((p, c) for p, n, c in table if p != os.getpid() and c)
        self.assertEqual(service.winutil.process_created(other[0], table), other[1])


if __name__ == "__main__":
    unittest.main()
