"""`open` and `shortcut` (stage 4), and the opener they
share with the service (`window.open_window`).

No test starts a real browser or shows a window: every `open` is given a stand-in "browser" (a
small script behind a .cmd file, named with --browser) that records the command line it was
started with. By default it exits at once; `behave()` makes it act like the window's browser: it
holds the profile's lock file (opened delete-on-close, as Chromium does), connects one page to the
service's event stream, and stays until the test releases it. Every instance has a temporary data
folder, a free port and a log of its own, and is stopped through its shutdown endpoint
(test_service_helpers.Instance); the window's profile folder is a temporary one too, so the user's
own dashboard window is never looked at. Every `open` passes --main, so the tests do not depend
on how many displays are connected; the second display's placement is tested on made-up display
lists. No message box is ever shown (`winutil.message_box` is patched wherever one could be)."""
import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, service, window, winutil
from test_server import Stream

FAST = {"process_check_seconds": 2.0, "poll_seconds": 0.25, "state_save_seconds": 2.0}
LAND = "--window-size=%d,%d" % (1920 + window.FRAME[0], 1080 + window.FRAME[1])
PORT_ = "--window-size=%d,%d" % (1080 + window.FRAME[0], 1920 + window.FRAME[1])

FAKE_BROWSER = r'''
import ctypes, json, os, socket, sys, time, urllib.parse
here = os.path.dirname(os.path.abspath(__file__))
try:
    with open(os.path.join(here, "behave.json"), encoding="utf-8") as f:
        behave = json.load(f)
except OSError:
    behave = {}
out = os.path.join(here, "calls")
os.makedirs(out, exist_ok=True)
below = None
if os.name == "nt":
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.GetPriorityClass.argtypes = [ctypes.c_void_p]
    below = k.GetPriorityClass(k.GetCurrentProcess()) == 0x4000
name = "%d-%d.json" % (time.time_ns(), os.getpid())
with open(os.path.join(out, name + ".part"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(), "below_normal": below, "pid": os.getpid()}, f)
os.replace(os.path.join(out, name + ".part"), os.path.join(out, name))
if not behave:
    with open(os.path.join(out, name + ".exited"), "w") as f:
        f.write("1")
    sys.exit(0)
opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
lock = sock = None
try:
    if behave.get("lockfile") and opts.get("user-data-dir"):
        prof = opts["user-data-dir"]
        os.makedirs(prof, exist_ok=True)
        flags = os.O_CREAT | os.O_RDWR | os.O_TRUNC | getattr(os, "O_TEMPORARY", 0)
        lock = os.open(os.path.join(prof, "lockfile" if os.name == "nt" else "SingletonLock"), flags)
    if behave.get("page") and opts.get("app"):
        port = urllib.parse.urlsplit(opts["app"]).port      # stage 4b-C: the address may end in #t=<ticket>
        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        sock.sendall(("GET /api/stream HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n\r\n" % port).encode())
    end = time.monotonic() + float(behave.get("linger", 30))
    release = os.path.join(here, "release")
    while time.monotonic() < end and not os.path.exists(release):
        time.sleep(0.1)
finally:
    if sock is not None:
        sock.close()
    if lock is not None:
        os.close(lock)
    with open(os.path.join(out, name + ".exited"), "w") as f:
        f.write("1")
'''


class FakeBrowser:
    """A stand-in browser: records each command line it is started with; exits at once, or, after
    `behave()`, holds the profile's lock file and a page until `release()`."""

    def __init__(self, folder):
        self.dir = Path(folder) / "fakebrowser"
        self.dir.mkdir(parents=True)
        script = self.dir / "fakebrowser.py"
        script.write_text(FAKE_BROWSER, encoding="utf-8")
        if winutil.IS_WINDOWS:
            self.program = self.dir / "fakebrowser.cmd"
            self.program.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, script), encoding="ascii")
        else:
            self.program = self.dir / "fakebrowser"
            self.program.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script))
            os.chmod(self.program, 0o755)

    def behave(self, lockfile=True, page=True, linger=30.0):
        (self.dir / "behave.json").write_text(json.dumps({"lockfile": lockfile, "page": page, "linger": linger}),
                                              encoding="utf-8")

    def calls(self):
        folder = self.dir / "calls"
        if not folder.is_dir():
            return []
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]

    def wait_calls(self, n, seconds=15.0):
        h.wait_until(lambda: len(self.calls()) >= n, seconds, 0.1)
        return self.calls()

    def release(self, seconds=15.0):
        """End every stand-in still running (they watch for this file) and wait until each has."""
        (self.dir / "release").write_text("1", encoding="utf-8")
        folder = self.dir / "calls"
        ok = h.wait_until(lambda: not folder.is_dir() or
                          len(list(folder.glob("*.exited"))) >= len(list(folder.glob("*.json"))), seconds, 0.1)
        if not ok:
            raise AssertionError("a stand-in browser did not end")


def work_area_allows(size):
    """Does the primary display's work area hold a window of this size (scaled units)?"""
    mons = winutil.monitors()
    prim = next((m for m in mons if m["primary"]), None)
    if prim is None:
        return True
    l, t, r, b = prim["work"]
    s = prim["scale"]
    return (r - l) / s >= size[0] and (b - t) / s >= size[1]


def open_env(extra=None):
    e = dict(os.environ)
    e.pop(config.LIVE_ENV, None)
    e.update(extra or {})
    return e


class OpenCase(unittest.TestCase):
    def setUp(self):
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)                # runs last, even when setUp or a test fails
        self.inst.data.mkdir(parents=True)
        self.profile = self.inst.dir / "profile"
        self.write_config(profile=str(self.profile))
        self.fake = FakeBrowser(self.inst.dir)
        self.addCleanup(self.fake.release)
        self.streams = []
        self.addCleanup(self.close_streams)
        self.inst.write_log(h.log_bytes())

    def close_streams(self):
        for s in self.streams:
            s.close()

    def write_config(self, extra=None, **window_settings):
        cfg = dict(FAST, port=self.inst.port)
        cfg.update(extra or {})
        if window_settings:
            cfg["window"] = window_settings
        service.write_json(self.inst.data / "config.json", cfg)

    def open_cmd(self, *extra, browser=True, port=True):
        args = ["--data", self.inst.data, "--log", self.inst.log, "--process", "nosuchgame_%d.exe" % os.getpid()]
        if port:
            args += ["--port", self.inst.port]
        cmd = [sys.executable, str(h.SCRIPT), "open"] + [str(a) for a in args]
        if browser:
            cmd += ["--browser", str(self.fake.program)]
        return cmd + ["--main"] + [str(a) for a in extra]

    def open(self, *extra, env=None, timeout=90, browser=True, port=True):
        return subprocess.run(self.open_cmd(*extra, browser=browser, port=port), cwd=str(h.REPO), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout, env=open_env(env))

    def start(self, *extra):
        r = h.cli("start", *self.inst.args(*extra, process="nosuchgame_%d.exe" % os.getpid()))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.first_message()
        return self.info()["run"]["pid"]

    def first_message(self):
        """Wait for the instance's first message. `start` returns once it is healthy (run.json
        written), which is before the service logs "listening on" and reads the log (the race
        T014 fixed in test_cli)."""
        def answers():
            try:
                return h.state(self.inst.port) is not None
            except (service.NotListening, OSError, ValueError):
                return False
        self.assertTrue(h.wait_until(answers, 15, 0.1), "the instance never sent its first message")

    def info(self, port=None):
        return service.instance_info(service.Paths(self.inst.data), port or self.inst.port)

    def hold_profile(self, mtime=None):
        """What the window's own browser leaves while it runs: the profile's lock file."""
        self.profile.mkdir(parents=True, exist_ok=True)
        lf = self.profile / ("lockfile" if winutil.IS_WINDOWS else "SingletonLock")   # Chromium's name
        lf.write_bytes(b"")
        if mtime is not None:
            os.utime(lf, (mtime, mtime))

    def connect_page(self):
        s = Stream(self.inst.port)
        self.streams.append(s)
        self.assertTrue(h.wait_until(lambda: (h.status(self.inst.port) or {}).get("pages") == len(self.streams), 10))
        return s

    def service_log(self):
        p = self.inst.data / "service.log"
        return p.read_text(encoding="utf-8") if p.exists() else ""


class Opening(OpenCase):
    def test_a_stopped_service_is_started_and_the_window_opened(self):
        lad = self.inst.dir / "localappdata"
        self.write_config()                                  # no profile setting: the default one
        self.assertFalse(self.info()["healthy"])
        r = self.open(env={"LOCALAPPDATA": str(lad)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Started: pid", r.stdout)
        self.assertTrue(self.info()["healthy"], "open started the service")
        calls = self.fake.wait_calls(1)
        self.assertEqual(len(calls), 1, r.stdout)
        argv = calls[0]["argv"]
        self.assertEqual(argv[0], "--user-data-dir=%s" % (lad / "scdash" / "browser"))
        if winutil.IS_WINDOWS:                               # T649: the moved default is seeded, then opened
            self.assertEqual(window.headless_module().seed_ok(lad / "scdash" / "browser"),
                             (True, "the two keys hold the seed"))
        # Stage S4: every window carries a ticket now (changed on purpose: the address before it is the same).
        self.assertEqual(argv[1].split("#t=", 1)[0], "--app=http://127.0.0.1:%d/" % self.inst.port)
        for switch in window.QUIET:
            self.assertIn(switch, argv)
        self.assertNotIn("--start-fullscreen", argv)
        self.assertFalse([a for a in argv if a.startswith("--kiosk")])
        if work_area_allows((1936, 1119)):
            self.assertIn(LAND, argv)
        pos = [a for a in argv if a.startswith("--window-position=")]
        self.assertEqual(len(pos), 1, argv)
        x, y = (int(v) for v in pos[0].split("=", 1)[1].split(","))
        self.assertTrue(x >= 0 and y >= 0, pos)
        if winutil.IS_WINDOWS:
            self.assertTrue(calls[0]["below_normal"], "the browser starts below normal priority")
        self.assertEqual(os.path.normcase(calls[0]["cwd"]), os.path.normcase(str(Path.home())),
                         "the browser's working folder is the home folder, not the repo")
        self.assertIn("Opened the dashboard window", r.stdout)
        self.assertIn("INFO open: started fakebrowser.cmd" if winutil.IS_WINDOWS else "INFO open: started",
                      self.service_log())

    def test_a_running_service_is_not_started_twice_and_portrait_is_taller(self):
        pid = self.start()
        r = self.open("--portrait")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Already running: pid %d" % pid, r.stdout)
        self.assertEqual(self.info()["run"]["pid"], pid)
        self.first_message()
        self.assertEqual(self.service_log().count("listening on"), 1)
        argv = self.fake.wait_calls(1)[0]["argv"]
        self.assertEqual(argv[0], "--user-data-dir=%s" % self.profile)
        if work_area_allows((1096, 1959)):
            self.assertIn(PORT_, argv)
        self.assertNotIn(LAND, argv)

    def open_here(self, *extra):
        """`open` in this process against the real instance (its /api/status, its port), with the
        stand-in browser started for real and the displays given (this PC's 4K main screen alone),
        so what it checks does not depend on the screens of the PC the tests run on (review T124,
        F5). Its own data folder, port and log, never the defaults; no message box."""
        cli = load_cli()
        args = ["open", "--data", str(self.inst.data), "--log", str(self.inst.log), "--process",
                "nosuchgame_%d.exe" % os.getpid(), "--port", str(self.inst.port), "--browser", str(self.fake.program),
                "--main"] + list(extra)
        buf = io.StringIO()
        with mock.patch.object(winutil, "monitors", return_value=FOUR_K), mock.patch.object(cli, "HAS_CONSOLE", True), \
                mock.patch.object(winutil, "message_box") as box, contextlib.redirect_stdout(buf):
            code = cli.main(args)
        self.assertEqual(box.call_count, 0)
        return code, buf.getvalue()

    def test_a_forced_portrait_layout_opens_a_portrait_window(self):
        """T059: the setting read from the running instance (its /api/status), end to end."""
        self.write_config({"page": {"orientation": "portrait"}}, profile=str(self.profile))
        self.start()
        self.assertEqual((h.status(self.inst.port) or {}).get("page", {}).get("orientation"), "portrait")
        code, out = self.open_here()
        self.assertEqual(code, 0, out)
        argv = self.fake.wait_calls(1)[0]["argv"]
        self.assertEqual([a for a in argv if a.startswith("--window-")], PORT_AT)
        self.assertIn("The window is portrait because the Layout setting is Portrait.", out)

    def test_a_flag_against_the_layout_says_the_page_is_drawn_smaller(self):
        self.write_config({"page": {"orientation": "landscape"}}, profile=str(self.profile))
        self.start()
        code, out = self.open_here("--portrait")
        self.assertEqual(code, 0, out)
        argv = self.fake.wait_calls(1)[0]["argv"]
        self.assertEqual([a for a in argv if a.startswith("--window-")], PORT_AT)
        self.assertIn("The Layout setting is Landscape, so the page is drawn smaller in this portrait window: "
                      "about 56 % of full size. Without --portrait the window would be landscape.", out)

    def test_a_second_open_with_the_window_open_opens_nothing(self):
        self.start()
        self.hold_profile()
        self.connect_page()
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("already open", r.stdout)
        time.sleep(1.0)
        self.assertEqual(self.fake.calls(), [], "no browser started")

    def test_a_page_in_another_browser_does_not_stop_the_window(self):
        """A connected page while the window's own browser is not running is a tab elsewhere."""
        self.start()
        self.connect_page()
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 page already connected", r.stdout)
        self.assertEqual(len(self.fake.wait_calls(1)), 1)

    def test_max_pages_connected_is_said(self):
        self.write_config({"max_pages": 1}, profile=str(self.profile))
        self.start()
        self.connect_page()
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("the most the service serves (max_pages 1)", r.stdout)

    def test_a_window_open_from_before_the_start_is_given_time_to_reconnect(self):
        self.hold_profile()

        def page_comes_back():
            if h.wait_until(lambda: self.info()["healthy"], 20, 0.1):
                time.sleep(1.5)                              # the page's own retry
                self.streams.append(Stream(self.inst.port))
        t = threading.Thread(target=page_comes_back, daemon=True)
        t.start()
        r = self.open()
        t.join(30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Started: pid", r.stdout)
        self.assertIn("already open", r.stdout)
        time.sleep(1.0)
        self.assertEqual(self.fake.calls(), [])

    def test_a_window_that_does_not_reconnect_is_opened_after_the_wait(self):
        self.hold_profile()
        t0 = time.monotonic()
        r = self.open()
        took = time.monotonic() - t0
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("waiting up to %d s" % (window.reconnect_wait(config.DEFAULTS["retry_ms"]) + 0.999), r.stdout)
        self.assertGreater(took, window.reconnect_wait(config.DEFAULTS["retry_ms"]) - 1)
        self.assertEqual(len(self.fake.wait_calls(1)), 1)

    def test_the_wait_for_a_page_does_not_depend_on_the_services_age(self):
        """T019 probe E: the old code waited only while the service was younger than 8 s, so an
        `open` while the first window was still loading started a second one at once."""
        self.write_config({"retry_ms": 500}, profile=str(self.profile))
        self.start()
        self.assertTrue(h.wait_until(lambda: ((h.status(self.inst.port) or {}).get("uptime_s") or 0) > 9, 20, 0.25))
        self.hold_profile()
        t0 = time.monotonic()
        r = self.open()
        took = time.monotonic() - t0
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("waiting up to 7 s", r.stdout)
        self.assertGreater(took, window.reconnect_wait(500) - 0.5, r.stdout)
        self.assertEqual(len(self.fake.wait_calls(1)), 1)

    def test_a_lock_file_from_before_the_windows_start_does_not_block(self):
        """T019 probe G: a lock file a power cut left, and any tab connected, read as "already
        open" for good."""
        # When Windows started: the System process's creation time (read here as the code reads it).
        boot = next((c for pid, _n, c in winutil.process_table() if pid == 4), None)
        if boot is None:
            self.skipTest("no Windows start time here")
        self.start()
        self.hold_profile(mtime=boot - 3600)
        self.connect_page()
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 page already connected", r.stdout)
        self.assertEqual(len(self.fake.wait_calls(1)), 1)

    def test_two_opens_at_once_start_the_browser_once(self):
        """T019 probe F: two `open` at the same moment started the browser twice."""
        self.fake.behave(lockfile=True, page=True, linger=60)
        self.start()
        procs = [subprocess.Popen(self.open_cmd(), cwd=str(h.REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace", env=open_env()) for _ in range(2)]
        outs = []
        for p in procs:
            try:
                outs.append(p.communicate(timeout=90)[0])
            finally:
                h.end_popen(p)
        self.assertEqual([p.returncode for p in procs], [0, 0], outs)
        time.sleep(1.0)
        self.assertEqual(len(self.fake.calls()), 1, outs)
        self.assertEqual(sum("already open" in o for o in outs), 1, outs)

    def test_open_does_not_wait_for_the_browser_to_end(self):
        self.fake.behave(lockfile=True, page=True, linger=60)
        self.start()
        t0 = time.monotonic()
        r = self.open()
        took = time.monotonic() - t0
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(took, 30, "open waited for the browser")
        self.assertEqual(len(self.fake.wait_calls(1)), 1)
        self.assertEqual(list((self.fake.dir / "calls").glob("*.exited")), [], "the stand-in is still running")

    def test_a_browser_that_is_not_there_is_a_plain_failure(self):
        missing = self.inst.dir / "nowhere" / "browser.exe"
        cmd = [sys.executable, str(h.SCRIPT), "open"] + [str(a) for a in self.inst.args()] + ["--browser", str(missing)]
        r = subprocess.run(cmd, cwd=str(h.REPO), capture_output=True, text=True, encoding="utf-8", timeout=60,
                           env=open_env())
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("was not found", r.stdout)
        self.assertFalse(self.info()["healthy"], "no service is started when there is nothing to show it in")
        self.assertIn("ERROR open: The browser", self.service_log())

    def test_a_nul_in_the_browser_setting_is_not_found_not_a_crash(self):
        self.write_config(profile=str(self.profile), browser="a\u0000b")
        r = self.open(browser=False)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("was not found", r.stdout)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_the_window_browser_setting_is_used(self):
        self.write_config(profile=str(self.profile), browser=str(self.fake.program))
        self.start()
        r = subprocess.run([sys.executable, str(h.SCRIPT), "open", "--data", str(self.inst.data),
                            "--port", str(self.inst.port), "--main"],
                           cwd=str(h.REPO), capture_output=True, text=True, encoding="utf-8", timeout=60, env=open_env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.fake.wait_calls(1)), 1)

    def test_the_browser_option_wins_over_the_setting(self):
        self.write_config(profile=str(self.profile), browser=str(self.inst.dir / "nowhere" / "setting.exe"))
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.fake.wait_calls(1)), 1)

    def test_the_url_takes_the_running_instances_port_not_the_settings(self):
        other = h.free_port()
        self.write_config({"port": other}, profile=str(self.profile))
        self.start()                                         # with --port: the instance's own port
        self.assertNotEqual(other, self.inst.port)
        r = self.open(port=False)                            # the settings say `other`
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        argv = self.fake.wait_calls(1)[0]["argv"]
        # Stage S4: every window carries a ticket now (changed on purpose: the address before it is the same).
        self.assertEqual(argv[1].split("#t=", 1)[0], "--app=http://127.0.0.1:%d/" % self.inst.port)

    def test_a_stop_marker_is_removed_when_open_starts_the_service(self):
        (self.inst.data / "stopped.json").write_text("{}", encoding="utf-8")
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Removed the stop marker", r.stdout)
        self.assertFalse((self.inst.data / "stopped.json").exists())
        self.assertTrue(self.info()["healthy"])

    def test_nothing_opens_when_the_service_cannot_start(self):
        """A foreign program on the port: `open` stops there, and says why once."""
        with ForeignServer(self.inst.port):
            r = self.open()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("is taken by another program"), 1, r.stdout)
        self.assertIn("nothing to show", r.stdout)
        time.sleep(1.0)
        self.assertEqual(self.fake.calls(), [])
        self.assertIn("ERROR open: The dashboard service is not running", self.service_log())
        self.assertIn("is taken by another program", self.service_log().split("ERROR open:")[-1])


class Refusals(OpenCase):
    def test_a_relative_profile_is_refused_before_anything_starts(self):
        self.write_config(profile="browser")
        r = self.open()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(window.PROFILE_SETTING, r.stdout)
        self.assertIn("not a full path", r.stdout)
        self.assertFalse(self.info()["healthy"], "no service was started")
        self.assertFalse((h.REPO / "browser").exists())
        self.assertEqual(self.fake.calls(), [])

    def test_a_profile_inside_the_live_folder_given_to_open_is_refused(self):
        """T037 (mutation N31): the LIVE folder `open` was given (--live) is the one the profile
        is checked against, not only the one found from the repo."""
        live = self.inst.dir / "OTHER-LIVE"
        live.mkdir()
        self.write_config(profile=str(live / "browser"))
        r = self.open("--live", live)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("inside the game's folder", r.stdout)
        self.assertFalse(self.info()["healthy"], "no service was started")
        self.assertFalse((live / "browser").exists())
        self.assertEqual(self.fake.calls(), [])

    @unittest.skipUnless(winutil.IS_WINDOWS, "cmd.exe")
    def test_a_batch_browser_with_an_ampersand_in_an_argument_is_refused(self):
        """T019 probe I: cmd.exe parses a batch file's arguments again, and an `&` in the profile
        path ran a second command."""
        prof = self.inst.dir / "a&rem x" / "profile"
        self.write_config(profile=str(prof))
        self.start()
        r = self.open()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("batch file", r.stdout)
        time.sleep(1.0)
        self.assertEqual(self.fake.calls(), [], "the stand-in was not started")


PYTHON_EXE = str(Path(sys.executable).with_name("python.exe")) if winutil.IS_WINDOWS else sys.executable
TERMINAL_ON = {"terminal": {"enabled": True, "program": PYTHON_EXE, "brief": None, "autostart": False}}


class TicketThroughOpen(OpenCase):
    """Stage 4b-C, the brief's test 8: `open` hands the window a one-time ticket in its address
    when the instance's terminal is on, writes its hash to ticket.json in the instance's private
    folder, and nothing else of the dashboard's keeps it. (No program starts: `autostart` is off
    and no page reads the terminal.)"""

    def ticket_json(self):
        return service.PrivateFiles(self.inst.data).folder() / "ticket.json"

    def everything_written(self, r):
        """What `open` printed, and every file under the instance's folder (data/ included)."""
        blobs = {"stdout": r.stdout.encode(), "stderr": r.stderr.encode()}
        for p in self.inst.dir.rglob("*"):
            if p.is_file() and "fakebrowser" not in p.parts:
                blobs[str(p.relative_to(self.inst.dir))] = p.read_bytes()
        return blobs

    def test_with_the_terminal_on_the_address_carries_a_ticket_open_alone_keeps_its_hash(self):
        self.write_config(TERMINAL_ON, profile=str(self.profile))
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        argv = self.fake.wait_calls(1)[0]["argv"]
        m = re.fullmatch(r"--app=http://127\.0\.0\.1:%d/#t=([A-Za-z0-9_-]{43})" % self.inst.port, argv[1])
        self.assertTrue(m, argv[1][:40])
        ticket = m.group(1)
        rec = json.loads(self.ticket_json().read_text(encoding="utf-8"))
        self.assertEqual(rec["sha256"], hashlib.sha256(ticket.encode()).hexdigest())
        self.assertLess(abs(rec["made"] - time.time()), 60)
        for where, blob in self.everything_written(r).items():
            if ticket.encode() in blob:
                self.fail("the ticket is in %s" % where)
        self.assertIn("INFO open: started", self.service_log())
        # The address's ticket is the window's way in, once.
        run = self.info()["run"]
        hd = {"Origin": "http://127.0.0.1:%d" % self.inst.port, "Sec-Fetch-Site": "same-origin",
              "Content-Type": "application/json", "X-SCDash-Token": run["token"]}
        st, hdr, _ = h.request(self.inst.port, "POST", "/api/terminal/enter", hd, {"ticket": ticket})
        self.assertEqual(st, 200)
        self.assertTrue(hdr["set-cookie"].startswith("scdash_term_%d=" % self.inst.port))
        self.assertFalse(self.ticket_json().exists())
        self.assertEqual(h.request(self.inst.port, "POST", "/api/terminal/enter", hd, {"ticket": ticket})[0], 403)

    def test_with_the_terminal_off_the_address_carries_a_ticket_all_the_same(self):
        """Changed on purpose by stage S4 (T083's P2 stops holding):
        `open` writes a ticket whenever the instance
        keeps a window key, the switch off included, and the ticket is good at `enter` while it is
        off, so the window works the moment the terminal is turned on."""
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        argv = self.fake.wait_calls(1)[0]["argv"]
        m = re.fullmatch(r"--app=http://127\.0\.0\.1:%d/#t=([A-Za-z0-9_-]{43})" % self.inst.port, argv[1])
        self.assertTrue(m, argv[1][:40])
        self.assertIs(service.instance_status(self.info())["terminal"]["enabled"], False, "the switch is off")
        rec = json.loads(self.ticket_json().read_text(encoding="utf-8"))
        self.assertEqual(rec["sha256"], hashlib.sha256(m.group(1).encode()).hexdigest())
        run = self.info()["run"]
        hd = {"Origin": "http://127.0.0.1:%d" % self.inst.port, "Sec-Fetch-Site": "same-origin",
              "Content-Type": "application/json", "X-SCDash-Token": run["token"]}
        st, hdr, _ = h.request(self.inst.port, "POST", "/api/terminal/enter", hd, {"ticket": m.group(1)})
        self.assertEqual(st, 200, "enter works with the switch off")
        self.assertTrue(hdr["set-cookie"].startswith("scdash_term_%d=" % self.inst.port))

    def test_already_open_writes_none(self):
        self.write_config(TERMINAL_ON, profile=str(self.profile))
        self.start()
        self.hold_profile()
        self.connect_page()
        r = self.open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("already open", r.stdout)
        self.assertFalse(self.ticket_json().exists())
        self.assertEqual(self.fake.calls(), [])

    def test_a_browser_that_cannot_be_started_leaves_no_ticket(self):
        self.write_config(TERMINAL_ON, profile=str(self.profile))
        bad = self.inst.dir / "notabrowser.exe"
        bad.write_bytes(b"this is not a program")
        r = self.open("--browser", str(bad), browser=False)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Could not start the browser", r.stdout)
        self.assertTrue(self.info()["healthy"], "the instance is up: a ticket was asked for")
        self.assertFalse(self.ticket_json().exists(), "the ticket of a launch that failed is removed")

    def test_without_a_console_the_ticket_is_in_no_box_and_no_log_line(self):
        """`open` from the shortcut (pythonw): problems go to a box and service.log."""
        self.write_config(TERMINAL_ON, profile=str(self.profile))
        self.start()
        cli = load_cli()
        made = []
        real = __import__("scdash.windowkey", fromlist=["write_ticket"]).write_ticket

        def write_ticket(files, *a, **k):
            made.append(real(files, *a, **k))
            return made[-1]
        args = ["open", "--data", str(self.inst.data), "--port", str(self.inst.port), "--log", str(self.inst.log),
                "--browser", str(self.fake.program), "--main"]
        from scdash import windowkey
        for how, launch in (("failed", mock.Mock(side_effect=OSError(193, "not a program"))),
                            ("opened", mock.Mock(return_value=FakeProc(os.getpid())))):
            with mock.patch.object(windowkey, "write_ticket", side_effect=write_ticket), \
                    mock.patch.object(window, "launch", launch), mock.patch.object(cli, "HAS_CONSOLE", False), \
                    mock.patch.object(winutil, "message_box") as box:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    code = cli.main(args)
            self.assertEqual(code, 1 if how == "failed" else 0, how)
            self.assertEqual(launch.call_count, 1, how)
            self.assertTrue(made, how)
            self.assertIn("#t=" + made[-1], " ".join(launch.call_args.args[0]), how)
            texts = [c.args[1] for c in box.call_args_list] + [buf.getvalue(), self.service_log()]
            self.assertEqual(len(box.call_args_list), 1 if how == "failed" else 0, how)
            for t in made:
                for text in texts:
                    self.assertFalse(t in text, "%s: the ticket is in a box or the log" % how)
            if how == "failed":
                self.assertFalse(self.ticket_json().exists(), "removed after the failed launch")


class ForeignServer:
    """Something on the port that is not the dashboard: answers 404 to everything."""

    def __init__(self, port):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(404)
                self.end_headers()

            def log_message(self, *a):
                pass
        self.httpd = http.server.HTTPServer(("127.0.0.1", port), Handler)
        self.t = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.t.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


# ---------------------------------------------------------------------------- the opener, no processes

class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeProc:
    def __init__(self, pid=999999, alive=True, code=0):
        self.pid, self.alive, self.code = pid, alive, code

    def poll(self):
        return None if self.alive else self.code


class Opener(unittest.TestCase):
    def setUp(self):
        self._td = lib.TempDir()
        self.d = self._td.__enter__()
        self.profile = self.d / "profile"
        self.profile.mkdir()
        self.place = window.placement([])

    def tearDown(self):
        self._td.__exit__(None, None, None)

    def run_opener(self, pages, retry_ms=3000, launcher=None, **kw):
        clock = FakeClock()
        launched = []

        def launch(cmd):
            launched.append(cmd)
            return FakeProc()
        res = window.open_window(Path("C:/b/msedge.exe"), self.profile, "http://127.0.0.1:1/", pages, retry_ms,
                                 self.place, launcher=launcher or launch, clock=clock, sleep=clock.sleep, **kw)
        return res, launched, clock

    def test_the_reconnect_wait_follows_retry_ms(self):
        for retry_ms, want in ((500, 6.5), (3000, 9.0), (60000, 66.0)):
            self.assertAlmostEqual(window.reconnect_wait(retry_ms), want)
            window.lock_file(self.profile).write_bytes(b"")
            res, launched, clock = self.run_opener(lambda: 0, retry_ms)
            self.assertEqual(res["outcome"], "opened", res)
            self.assertEqual(len(launched), 1)
            self.assertGreaterEqual(res["waited"], want)
            self.assertLess(res["waited"], want + 1)

    def test_a_page_that_comes_back_ends_the_wait(self):
        window.lock_file(self.profile).write_bytes(b"")
        clock = FakeClock()
        res = window.open_window(Path("C:/b/msedge.exe"), self.profile, "http://127.0.0.1:1/",
                                 lambda: 1 if clock.t >= 4 else 0, 3000, self.place,
                                 launcher=lambda cmd: self.fail("nothing is started"), clock=clock, sleep=clock.sleep)
        self.assertEqual(res["outcome"], "already_open")
        self.assertLess(res["waited"], 5)

    def test_no_page_and_no_browser_opens_at_once(self):
        res, launched, clock = self.run_opener(lambda: 0)
        self.assertEqual(res["outcome"], "opened")
        self.assertEqual(res["waited"], 0)
        self.assertFalse(res["tab"])

    def test_a_stale_lock_file_does_not_count(self):
        lf = window.lock_file(self.profile)
        lf.write_bytes(b"")
        with mock.patch.object(winutil, "boot_time", return_value=time.time() + 60):
            res, launched, _ = self.run_opener(lambda: 1)
        self.assertEqual(res["outcome"], "opened", "a lock file from before the start is left over")
        self.assertTrue(res["tab"])
        with mock.patch.object(winutil, "boot_time", return_value=time.time() - 60):
            res, launched, _ = self.run_opener(lambda: 1)
        self.assertEqual(res["outcome"], "already_open")

    def test_ownership_needs_a_fresh_lock_file_while_the_process_runs(self):
        lf = window.lock_file(self.profile)

        def browser_that_locks(cmd):
            lf.write_bytes(b"")
            return FakeProc(os.getpid())                     # an id the process table has, with a creation time
        res, _, _ = self.run_opener(lambda: 0, launcher=browser_that_locks)
        self.assertTrue(res["owned"], res)
        self.assertEqual(res["pid"], os.getpid())
        self.assertIsNotNone(res["created"])
        lf.unlink()

        def handed_over(cmd):
            return FakeProc(os.getpid(), alive=False)         # ended at once, no lock file of its own
        res, _, clock = self.run_opener(lambda: 0, launcher=handed_over)
        self.assertEqual(res["outcome"], "opened")
        self.assertFalse(res["owned"])
        self.assertLess(clock.t, 1, "the wait ends when the started process has ended")

        def ended_beside_a_fresh_lock(cmd):
            lf.write_bytes(b"")                               # a lock file appears, but the process has ended
            return FakeProc(os.getpid(), alive=False)
        res, _, _ = self.run_opener(lambda: 0, launcher=ended_beside_a_fresh_lock)
        self.assertFalse(res["owned"], "only a process still running when the lock file appeared")
        lf.unlink()

        def silent(cmd):
            return FakeProc(os.getpid())                      # runs, but no lock file appears
        res, _, clock = self.run_opener(lambda: 0, launcher=silent)
        self.assertFalse(res["owned"])
        self.assertGreaterEqual(clock.t, window.LOCKFILE_WAIT)

    def test_a_lock_file_that_was_there_before_the_launch_is_not_ours(self):
        lf = window.lock_file(self.profile)
        lf.write_bytes(b"")
        os.utime(lf, (time.time() - 30, time.time() - 30))
        res, _, _ = self.run_opener(lambda: 0, retry_ms=500, launcher=lambda cmd: FakeProc(os.getpid()))
        self.assertEqual(res["outcome"], "opened")
        self.assertFalse(res["owned"], "a launch handed to the browser already running is not the service's")

    def test_a_launch_handed_to_the_running_browser_is_named(self):
        """T098: Edge drops a handed-over launch's switches and places the window itself [seen
        2026-11-30, T008], so `open` must be able to say so: `handed` is the profile in use, the
        started process ended, and no fresh lock file of its own."""
        lf = window.lock_file(self.profile)
        lf.write_bytes(b"")                                   # in use: a browser runs from the profile
        res, launched, _ = self.run_opener(lambda: 0, retry_ms=500,
                                           launcher=lambda cmd: FakeProc(os.getpid(), alive=False))
        self.assertEqual((res["outcome"], res["owned"], res["handed"]), ("opened", False, True), res)
        res, _, _ = self.run_opener(lambda: 0, retry_ms=500, launcher=lambda cmd: FakeProc(os.getpid()))
        self.assertFalse(res["handed"], "still running with no fresh lock file: slow, not handed over")
        lf.unlink()
        res, _, _ = self.run_opener(lambda: 0, launcher=lambda cmd: FakeProc(os.getpid(), alive=False))
        self.assertFalse(res["handed"], "not in use: a browser that ended is not a running one")

        def browser_that_locks(cmd):
            lf.write_bytes(b"")
            return FakeProc(os.getpid())
        res, _, _ = self.run_opener(lambda: 0, launcher=browser_that_locks)
        self.assertEqual((res["owned"], res["handed"]), (True, False))

    def test_a_browser_that_ends_at_start_with_another_code_is_not_handed(self):
        """T099: a handed-over launch ends with exit code 0 [seen 2026-11-30, T008]; one that ends at
        start with another code is a browser that failed: not handed, and `ended_at_start`."""
        window.lock_file(self.profile).write_bytes(b"")
        res, _, _ = self.run_opener(lambda: 0, retry_ms=500,
                                    launcher=lambda cmd: FakeProc(os.getpid(), alive=False, code=5))
        self.assertEqual((res["outcome"], res["handed"], res["exit_code"]), ("opened", False, 5), res)
        self.assertTrue(window.ended_at_start(res))
        window.lock_file(self.profile).unlink()
        res, _, _ = self.run_opener(lambda: 0, launcher=lambda cmd: FakeProc(os.getpid(), alive=False, code=5))
        self.assertTrue(window.ended_at_start(res), "not in use either")
        res, _, _ = self.run_opener(lambda: 0, launcher=lambda cmd: FakeProc(os.getpid()))
        self.assertIsNone(res["exit_code"], "still running: no exit code")

    def test_in_use_with_a_fresh_lock_file_of_its_own_is_not_handed(self):
        """T099's surviving mutant M20: the profile in use at the decision, then a fresh lock file
        of the started browser's own. That browser started, so the launch was not handed over,
        whether it still runs or ended."""
        lf = window.lock_file(self.profile)
        lf.write_bytes(b"")
        for alive in (False, True):
            os.utime(lf, (time.time() - 30, time.time() - 30))   # in use: younger than the Windows start

            def browser_that_locks(cmd, alive=alive):
                lf.write_bytes(b"")
                return FakeProc(os.getpid(), alive=alive)
            res, _, _ = self.run_opener(lambda: 0, retry_ms=500, launcher=browser_that_locks)
            self.assertFalse(res["handed"], (alive, res))
            self.assertEqual(res["owned"], alive)

    def test_a_second_opener_waits_for_the_first(self):
        lock = window.OpenerLock(self.profile)
        self.assertTrue(lock.acquire())
        try:
            res, launched, clock = self.run_opener(lambda: 0, retry_ms=500)
            self.assertEqual(res["outcome"], "busy")
            self.assertEqual(launched, [])
            self.assertGreaterEqual(clock.t, window.opener_wait(500))
            other = window.OpenerLock(self.d / "another")
            self.assertTrue(other.acquire(), "a lock per profile folder")
            other.release()
        finally:
            lock.release()
        res, launched, _ = self.run_opener(lambda: 0)
        self.assertEqual(res["outcome"], "opened")

    def test_a_refused_batch_file_and_a_failed_start(self):
        def boom(cmd):
            raise OSError(2, "not found")
        res, _, _ = self.run_opener(lambda: 0, launcher=boom)
        self.assertEqual(res["outcome"], "failed")
        self.assertIn("Could not start the browser", res["text"])
        bad = self.d / "a&b"
        bad.mkdir()
        res = window.open_window(Path("C:/b/browser.cmd"), bad, "http://127.0.0.1:1/", lambda: 0, 3000, self.place,
                                 launcher=lambda cmd: self.fail("never started"))
        self.assertEqual(res["outcome"], "refused")
        self.assertIn("batch file", res["text"])

    def test_every_outcome_carries_the_keys_its_docstring_lists(self):
        """T099's confirming round, T141: `exit_code` was set only after a launch, and neither the
        docstring nor the first `res` listed it, so a refusal's answer lacked the key. Every outcome
        now has the same keys, the ones the docstring names."""
        doc = window.open_window.__doc__.split("Returns {", 1)[1].split("Never shows", 1)[0]
        named = set(re.findall(r'"([a-z_]+)"(?: \(|:|,| and)', doc)) - {"opened", "already_open", "refused",
                                                                        "failed", "busy", "cancelled"}
        def boom(cmd):
            raise OSError(2, "not found")
        failed, _, _ = self.run_opener(lambda: 0, launcher=boom)
        opened, _, _ = self.run_opener(lambda: 0)
        bad = self.d / "a&b"
        bad.mkdir()
        refused = window.open_window(Path("C:/b/browser.cmd"), bad, "http://127.0.0.1:1/", lambda: 0, 3000,
                                     self.place, launcher=lambda cmd: self.fail("never started"))
        for res in (failed, opened, refused):
            self.assertIn("exit_code", res, res["outcome"])
            self.assertEqual(set(res), set(opened), res["outcome"])
        self.assertIn("exit_code", named, "the docstring lists it")
        self.assertEqual(named | {"ticket"}, set(opened), "the docstring's keys are the answer's")
        self.assertIsNone(refused["exit_code"])

    def test_the_ended_text_says_the_wait_and_has_no_backticks(self):
        """T099's confirming round, T141: it said "at once" for a browser that ended anywhere in the
        opener's wait (LOCKFILE_WAIT), and its backticks showed as plain characters in the box."""
        text = window.ENDED_TEXT % ("Edge", 5)
        self.assertNotIn("`", text)
        self.assertNotIn("at once", text)
        self.assertIn("ended within %g s of being started, with exit code 5" % window.LOCKFILE_WAIT, text)

    def test_cancel_ends_the_wait(self):
        window.lock_file(self.profile).write_bytes(b"")
        ev = threading.Event()
        ev.set()
        res, launched, _ = self.run_opener(lambda: 0, cancel=ev)
        self.assertEqual(res["outcome"], "cancelled")
        self.assertEqual(launched, [])


class OpenerTicket(unittest.TestCase):
    """Stage 4b-C, the brief's test 9: the terminal's ticket through the one opener. It is asked
    for under the opener lock, after the placement, only when a launch follows; only the command
    line started carries it; nothing returned or said names it."""

    T = "Tt0-_" * 8 + "abc"                                 # 43 characters, the shape of secrets.token_urlsafe(32)
    BROWSER = Path("C:/b/msedge.exe")
    URL = "http://127.0.0.1:1/"

    def setUp(self):
        self._td = lib.TempDir()
        self.d = self._td.__enter__()
        self.addCleanup(self._td.__exit__, None, None, None)
        self.profile = self.d / "profile"
        self.profile.mkdir()
        self.place = window.placement([])
        self.calls = []

    def ticket(self):
        self.calls.append(1)
        return self.T

    def run_opener(self, pages, ticket=None, launcher=None, browser=None, profile=None, **kw):
        clock = FakeClock()
        launched, said = [], []

        def launch(cmd):
            launched.append(cmd)
            return FakeProc()
        res = window.open_window(browser or self.BROWSER, profile or self.profile, self.URL, pages, 500,
                                 kw.pop("place", self.place), say=said.append, launcher=launcher or launch,
                                 clock=clock, sleep=clock.sleep, ticket=ticket or self.ticket, **kw)
        return res, launched, said

    def free_of_it(self, res, said):
        self.assertNotIn(self.T, json.dumps(res, default=str), "what the opener returns names no ticket")
        self.assertNotIn(self.T, "\n".join(said), "nor does a line it says")

    def test_called_once_for_a_launch_and_only_the_command_line_started_carries_it(self):
        res, launched, said = self.run_opener(lambda: 0)
        self.assertEqual(res["outcome"], "opened")
        self.assertEqual(self.calls, [1])
        self.assertEqual(launched, [window.command(self.BROWSER, self.profile, self.URL + "#t=" + self.T, self.place)])
        self.assertEqual(res["cmd"], window.command(self.BROWSER, self.profile, self.URL, self.place))
        self.assertIs(res["ticket"], True)
        self.free_of_it(res, said)

    def test_never_asked_for_without_a_launch(self):
        window.lock_file(self.profile).write_bytes(b"")
        res, launched, said = self.run_opener(lambda: 1)
        self.assertEqual((res["outcome"], self.calls, launched), ("already_open", [], []))
        self.assertIs(res["ticket"], False)
        ev = threading.Event()
        ev.set()
        res, launched, said = self.run_opener(lambda: 0, cancel=ev)
        self.assertEqual((res["outcome"], self.calls, launched), ("cancelled", [], []))
        window.lock_file(self.profile).unlink()
        lock = window.OpenerLock(self.profile)
        self.assertTrue(lock.acquire())
        try:
            res, launched, said = self.run_opener(lambda: 0)
        finally:
            lock.release()
        self.assertEqual((res["outcome"], self.calls, launched), ("busy", [], []))

        def refused_place():
            raise window.Refused('with_game is "side" with one display')
        res, launched, said = self.run_opener(lambda: 0, place=refused_place)
        self.assertEqual((res["outcome"], self.calls, launched), ("refused", [], []))
        bad = self.d / "a&b"
        bad.mkdir()
        res, launched, said = self.run_opener(lambda: 0, browser=Path("C:/b/browser.cmd"), profile=bad)
        self.assertEqual((res["outcome"], self.calls, launched), ("refused", [], []), "a refused batch file")

    def test_a_failed_start_asks_once_and_hands_nothing_over(self):
        def boom(cmd):
            raise OSError(2, "not found")
        res, launched, said = self.run_opener(lambda: 0, launcher=boom)
        self.assertEqual((res["outcome"], self.calls), ("failed", [1]), "the launch was tried")
        self.assertIs(res["ticket"], False)
        self.free_of_it(res, said)

    def test_a_ticket_that_raises_or_is_not_one_opens_the_window_without_a_fragment(self):
        plain = window.command(self.BROWSER, self.profile, self.URL, self.place)
        for why, fn in (("raises", lambda: (_ for _ in ()).throw(RuntimeError("no key here"))),
                        ("not text", lambda: 12345), ("a character the address cannot carry", lambda: "a&b#c"),
                        ("empty", lambda: ""), ("too long", lambda: "a" * 129)):
            res, launched, said = self.run_opener(lambda: 0, ticket=fn)
            self.assertEqual(res["outcome"], "opened", why)
            self.assertEqual(launched, [plain], why)
            self.assertIs(res["ticket"], False, why)
            lines = [s for s in said if "terminal's key" in s]
            self.assertEqual(len(lines), 1, (why, said))
            self.assertIn("could not be made (%s)" % ("RuntimeError" if why == "raises" else "ValueError"), lines[0])
            self.assertIn("the window opens with its terminal locked", lines[0])

    def test_no_function_or_none_from_it_changes_nothing(self):
        plain = window.command(self.BROWSER, self.profile, self.URL, self.place)
        res0, launched0, said0 = self.run_opener(lambda: 0, ticket=lambda: None)
        clock = FakeClock()
        launched = []
        res = window.open_window(self.BROWSER, self.profile, self.URL, lambda: 0, 500, self.place, say=None,
                                 launcher=lambda cmd: launched.append(cmd) or FakeProc(), clock=clock, sleep=clock.sleep)
        self.assertEqual((launched0, launched), ([plain], [plain]))
        self.assertEqual(said0, [])
        self.assertIs(res["ticket"], False)
        self.assertEqual(res0["cmd"], res["cmd"])


# ---------------------------------------------------------------------------- placement, no processes

def mon(left, top, w, h, scale=1.0, primary=False, taskbar=0):
    return {"bounds": (left, top, left + w, top + h), "work": (left, top, left + w, top + h - taskbar),
            "primary": primary, "scale": scale}


class Placement(unittest.TestCase):
    def test_one_display_centers_a_window_for_the_side_monitors_size(self):
        p = window.placement([mon(0, 0, 3840, 2160, primary=True, taskbar=48)])
        self.assertEqual(p["where"], "main")
        self.assertFalse(p["fullscreen"])
        self.assertEqual(p["size"], (1936, 1119))
        self.assertEqual(p["page"], (1920, 1080))
        self.assertEqual(p["position"], ((3840 - 1936) // 2, (2112 - 1119) // 2))
        self.assertFalse(p["capped"])
        q = window.placement([mon(0, 0, 3840, 2160, primary=True, taskbar=48)], portrait=True)
        self.assertEqual(q["size"], (1096, 1959))
        self.assertEqual(q["page"], (1080, 1920))
        self.assertEqual(q["position"], ((3840 - 1096) // 2, (2112 - 1959) // 2))

    def test_a_small_or_scaled_display_caps_the_window_at_its_work_area(self):
        p = window.placement([mon(0, 0, 1920, 1080, scale=1.25, primary=True, taskbar=48)])
        self.assertTrue(p["capped"])
        self.assertEqual(p["size"], (1536, 825))             # 1920 / 1.25, 1032 / 1.25
        self.assertEqual(p["page"], (1536 - window.FRAME[0], 825 - window.FRAME[1]))
        self.assertEqual(p["position"], (0, 0))
        q = window.placement([mon(0, 0, 3840, 2160, scale=1.5, primary=True, taskbar=72)], portrait=True)
        self.assertEqual(q["size"], (1096, 1392))            # 2088 / 1.5 = 1392 tall at most
        self.assertTrue(q["capped"])

    def test_a_second_display_gets_the_window_full_screen(self):
        side = mon(3840, 0, 1920, 1080)
        p = window.placement([mon(0, 0, 3840, 2160, scale=1.5, primary=True), side], portrait=True)
        self.assertEqual(p["where"], "side")
        self.assertTrue(p["fullscreen"])
        self.assertEqual(p["display"], (1920, 1080))
        (x, y), (w, h) = p["position"], p["size"]
        # The whole window inside the display whether read in physical pixels (3840-5760) or scaled
        # ones (2560-4480): full screen goes to the display the window overlaps most.
        self.assertTrue(3840 + window.INSIDE_MARGIN <= x and x + w <= 4480 - window.INSIDE_MARGIN, (x, w))
        self.assertTrue(window.INSIDE_MARGIN <= y and y + h <= 1080 - window.INSIDE_MARGIN, (y, h))

    def test_a_display_to_the_left_or_turned_to_portrait(self):
        p = window.placement([mon(0, 0, 1920, 1080, primary=True), mon(-1920, 0, 1920, 1080)])
        self.assertEqual((p["position"], p["size"]), ((-1820, 100), (1720, 880)))
        q = window.placement([mon(0, 0, 2560, 1440, primary=True), mon(2560, -300, 1080, 1920)])
        self.assertEqual(q["display"], (1080, 1920))
        (x, y), (w, h) = q["position"], q["size"]
        self.assertTrue(2560 < x and x + w < 3640 and -300 < y and y + h < 1620, (q["position"], q["size"]))

    def test_this_pcs_side_monitor_left_of_the_main_screen_in_portrait(self):
        """The layout of 2026-11-30 [seen, T008]: the side monitor left of the 4K main screen,
        portrait, both at 100 %. Until T008 the window's top-left went to the side display's center
        with no size; Edge gave it its default size (1905x2092), which lay mostly on the main
        screen, and full screen went there. The window must lie on the side display."""
        mons = [mon(0, 0, 3840, 2160, primary=True, taskbar=48), mon(-1080, 240, 1080, 1920)]
        p = window.placement(mons)
        self.assertEqual(p["where"], "side")
        self.assertEqual((p["position"], p["size"]), ((-980, 340), (880, 1720)))
        cmd = window.command("msedge.exe", "p", "http://127.0.0.1:1/", p)
        self.assertEqual(cmd[3:6], ["--window-position=-980,340", "--window-size=880,1720", "--start-fullscreen"])

    def test_the_window_lies_on_the_display_under_both_readings(self):
        """Made-up pairs (a main display at 100 to 250 %, a second one of the side monitor's size
        beside, above or below it at 100 to 200 %): the whole window lies inside the second display
        in the browser's scaled units, and also in physical pixels wherever the two readings overlap
        by more than the margin each way; it never touches the main display's scaled rectangle."""
        import random
        rnd = random.Random(8)
        M = window.INSIDE_MARGIN
        for _ in range(3000):
            ps = rnd.choice((1.0, 1.25, 1.5, 1.75, 2.0, 2.5))
            pw, ph = rnd.choice(((3840, 2160), (2560, 1440), (1920, 1080), (1080, 1920)))
            sw, sh = rnd.choice(((1920, 1080), (1080, 1920)))
            side = rnd.choice("lrtb")
            off = rnd.randint(-sh // 2, ph // 2) if side in "lr" else rnd.randint(-sw // 2, pw // 2)
            l, t = {"l": (-sw, off), "r": (pw, off), "t": (off, -sh), "b": (off, ph)}[side]
            prim = mon(0, 0, pw, ph, scale=ps, primary=True, taskbar=48)
            sec = mon(l, t, sw, sh, scale=rnd.choice((1.0, 1.25, 1.5, 2.0)))
            p = window.placement([prim, sec])
            (x, y), (w, h) = p["position"], p["size"]
            win = (x, y, x + w, y + h)

            def inside(r):
                return r[0] <= win[0] and r[1] <= win[1] and win[2] <= r[2] and win[3] <= r[3]

            phys, dip, pdip = sec["bounds"], window._scaled_rect(sec, prim), window._scaled_rect(prim, prim)
            self.assertTrue(w > 0 and h > 0 and inside(dip), (p, sec, prim))
            both = (max(phys[0], dip[0]), max(phys[1], dip[1]), min(phys[2], dip[2]), min(phys[3], dip[3]))
            if both[2] - both[0] > 2 * M + 2 and both[3] - both[1] > 2 * M + 2:    # + rounding
                self.assertTrue(inside(phys), (p, sec, prim))
            self.assertFalse(win[0] < pdip[2] and pdip[0] < win[2] and win[1] < pdip[3] and pdip[1] < win[3],
                             (p, sec, prim))

    def test_a_display_above_or_below_the_primary(self):
        """A main display at 150 %: the scaled reading of a display beyond its top or bottom edge
        starts at the primary's scaled edge, not at 0 (T019's mutations W24, W25)."""
        prim = mon(0, 0, 3840, 2160, scale=1.5, primary=True)
        below = window.placement([prim, mon(0, 2160, 1920, 1080)])
        x, y = below["position"]
        # Physical 2160-3240, scaled 1440-2520: the overlap is 2160-2520.
        self.assertTrue(2160 + window.INSIDE_MARGIN <= y <= 2520 - window.INSIDE_MARGIN, below["position"])
        above = window.placement([prim, mon(0, -1080, 1920, 1080)])
        x, y = above["position"]
        self.assertTrue(-1080 + window.INSIDE_MARGIN <= y <= -window.INSIDE_MARGIN, above["position"])
        self.assertEqual(window._scaled_rect(mon(0, -1080, 1920, 1080), prim)[1], -1080)
        self.assertEqual(window._scaled_rect(mon(0, 2160, 1920, 1080), prim)[1], 1440)

    def test_the_primary_is_the_one_windows_flags_not_the_first_listed(self):
        side = mon(3840, 0, 1920, 1080)
        prim = mon(0, 0, 3840, 2160, primary=True, taskbar=48)
        p = window.placement([side, prim])
        self.assertEqual(p["where"], "side")
        self.assertEqual(p["display"], (1920, 1080))
        q = window.placement([side, prim], main=True)
        self.assertEqual(q["display"], (3840, 2160))
        self.assertEqual(q["position"], ((3840 - 1936) // 2, (2112 - 1119) // 2))

    def test_the_side_monitors_size_is_preferred_and_main_keeps_a_window(self):
        three = [mon(0, 0, 2560, 1440, primary=True), mon(2560, 0, 2560, 1440), mon(5120, 0, 1080, 1920)]
        self.assertEqual(window.placement(three)["display"], (1080, 1920))
        p = window.placement([mon(0, 0, 3840, 2160, primary=True), mon(3840, 0, 1920, 1080)], main=True)
        self.assertEqual(p["where"], "main")
        self.assertEqual(p["size"], (1936, 1119))

    def test_nothing_known_about_the_display(self):
        p = window.placement([])
        self.assertIsNone(p["position"])
        self.assertEqual(p["size"], (1936, 1119))

    def test_the_command_line(self):
        place = window.placement([mon(0, 0, 3840, 2160, primary=True)])
        cmd = window.command(Path("C:/b/msedge.exe"), Path("C:/p"), "http://127.0.0.1:47826/", place)
        self.assertEqual(cmd[:4], [str(Path("C:/b/msedge.exe")), "--user-data-dir=%s" % Path("C:/p"),
                                   "--app=http://127.0.0.1:47826/", "--window-position=952,520"])
        self.assertEqual(cmd[4], "--window-size=1936,1119")
        self.assertEqual(cmd[5:], list(window.QUIET))
        side = window.placement([mon(0, 0, 1920, 1080, primary=True), mon(1920, 0, 1920, 1080)])
        cmd = window.command("msedge.exe", "p", "http://127.0.0.1:1/", side)
        # The display inset by the margin as position and size, then full screen [seen 2026-11-30, T008].
        self.assertEqual(cmd[3:6], ["--window-position=2020,100", "--window-size=1720,880", "--start-fullscreen"])
        self.assertEqual(cmd[6:], list(window.QUIET))
        self.assertFalse([a for a in cmd if a.startswith("--kiosk")])
        self.assertEqual(set(window.QUIET), {"--no-first-run", "--no-default-browser-check",
                                             "--disable-background-networking", "--disable-component-update",
                                             "--disable-sync"})


# ---------------------------------------------------------------------------- T059: the Layout setting

# Today's command lines: the sha256 of every line `layout_lines` makes, computed with the code before
# T059 (fcc5d2a, 2026-11-30; `.claude/scbot/notes/T059/golden.py` makes it). With the Layout setting
# at its default the lines must be these, byte for byte (the brief's rule).
TODAYS_LINES = "4342eb994875f91c3dd34dd261ae7dd12537c94e60c9a01d250e1ccbab6eedc4"
FLAG_PAIRS = ((False, False), (True, False), (False, True), (True, True))     # (portrait, main)
# What `open` may get for page.orientation that is not a forced layout: each means "Follow the window".
NOT_FORCED = (None, "auto", "", "Portrait", "sideways", 7, True, ["portrait"], {"orientation": "portrait"})
FOUR_K = [mon(0, 0, 3840, 2160, primary=True, taskbar=48)]            # this PC's main screen, at 100 %
THIS_PC = FOUR_K + [mon(-1080, 551, 1080, 1920)]                      # and the side monitor, as seen 2026-11-30
LAND_AT = ["--window-position=952,496", "--window-size=1936,1119"]    # CLAUDE.md's exact command line
PORT_AT = ["--window-position=1372,76", "--window-size=1096,1959"]    # and its --portrait one
SIDE_AT = ["--window-position=-980,651", "--window-size=880,1720", "--start-fullscreen"]


def layout_arrangements(n=2000, seed=59):
    """Made-up arrangements of none to three displays: a main display of six sizes at 100 to 250 %
    with four taskbar heights, and others of three sizes at 100 to 200 % beside, above or below it,
    listed in any order. The same list golden.py made for TODAYS_LINES: change neither alone."""
    import random
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        k = rnd.choice((0, 1, 1, 2, 2, 3))
        ps = rnd.choice((1.0, 1.25, 1.5, 1.75, 2.0, 2.5))
        pw, ph = rnd.choice(((3840, 2160), (2560, 1440), (1920, 1080), (1080, 1920), (1366, 768), (2160, 3840)))
        mons = [] if k == 0 else [mon(0, 0, pw, ph, scale=ps, primary=True, taskbar=rnd.choice((0, 40, 48, 72)))]
        for _ in range(k - 1):
            sw, sh = rnd.choice(((1920, 1080), (1080, 1920), (2560, 1440)))
            side = rnd.choice("lrtb")
            off = rnd.randint(-sh // 2, ph // 2) if side in "lr" else rnd.randint(-sw // 2, pw // 2)
            l, t = {"l": (-sw, off), "r": (pw, off), "t": (off, -sh), "b": (off, ph)}[side]
            mons.insert(rnd.randint(0, len(mons)), mon(l, t, sw, sh, scale=rnd.choice((1.0, 1.25, 1.5, 2.0))))
        out.append(mons)
    return out


def line_of(place):
    return "\x1f".join(window.command("msedge.exe", "C:\\p", "http://127.0.0.1:47826/", place))


def lines_digest(place_for):
    """The sha256 of the command lines `place_for(monitors, portrait, main)` gives for every
    arrangement and pair of flags, in order."""
    lines = [line_of(place_for(mons, portrait, main)) for mons in layout_arrangements() for portrait, main in FLAG_PAIRS]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def at(place):
    """The placement switches of a command line: position and size, and full screen if it is there."""
    return [a for a in window.command("msedge.exe", "C:\\p", "http://127.0.0.1:1/", place)
            if a.startswith(("--window-", "--start-fullscreen"))]


class LayoutSetting(unittest.TestCase):
    """T059 (the user's yes of 2026-11-29): with the Layout
    setting forced to Landscape or Portrait, a window on the main screen takes that shape; the
    flags shape it whatever the setting says, and the page is then said to be drawn smaller; a
    second display is unchanged; anything else is today's window, byte for byte."""

    def test_the_default_starts_todays_command_line_byte_for_byte(self):
        self.assertEqual(lines_digest(lambda m, p, mn: window.placement(m, portrait=p, main=mn)), TODAYS_LINES,
                         "no layout given: every caller before T059")
        for layout in NOT_FORCED:
            self.assertEqual(lines_digest(lambda m, p, mn: window.placement(m, portrait=p, main=mn, layout=layout)),
                             TODAYS_LINES, layout)
        self.assertEqual(lines_digest(lambda m, p, mn: window.placement(m, portrait=p, main=mn, landscape=not p,
                                                                        layout="auto")),
                         TODAYS_LINES, "--landscape with Follow the window is today's window without a flag")
        # And the words: the line `open` prints is today's too.
        self.assertEqual(window.describe(window.placement(FOUR_K, layout="auto"), "Edge"),
                         "Opened the dashboard window (Edge) on the main screen: a 1936x1119 window at 952,496, so "
                         "the page gets about 1920x1080.")
        self.assertEqual(window.describe(window.placement(FOUR_K, portrait=True, layout="auto"), "Edge"),
                         "Opened the dashboard window (Edge) on the main screen: a 1096x1959 window at 1372,76, so "
                         "the page gets about 1080x1920.")
        for layout in NOT_FORCED:
            p = window.placement(FOUR_K, layout=layout)
            self.assertEqual((p["layout"], p["flag"], p["smaller"]), (None, None, None), layout)
            self.assertFalse(window.needs_telling({}, p))

    def test_the_setting_shapes_the_window_on_one_display(self):
        land = window.placement(FOUR_K, layout="landscape")
        port = window.placement(FOUR_K, layout="portrait")
        self.assertEqual(at(land), LAND_AT, "a forced Landscape is today's --main window")
        self.assertEqual(at(port), PORT_AT, "a forced Portrait is today's --portrait window")
        self.assertEqual(at(port), at(window.placement(FOUR_K, portrait=True)))
        self.assertEqual((land["page"], port["page"]), ((1920, 1080), (1080, 1920)))
        for p, layout in ((land, "landscape"), (port, "portrait")):
            self.assertEqual((p["where"], p["layout"], p["flag"], p["smaller"]), ("main", layout, None, None))
            self.assertFalse(window.needs_telling({}, p), "a page at full size: nothing to tell")
        self.assertEqual(window.describe(land, "Edge"),
                         "Opened the dashboard window (Edge) on the main screen: a 1936x1119 window at 952,496, so "
                         "the page gets about 1920x1080. The window is landscape because the Layout setting is "
                         "Landscape.")
        self.assertEqual(window.describe(port, "Edge"),
                         "Opened the dashboard window (Edge) on the main screen: a 1096x1959 window at 1372,76, so "
                         "the page gets about 1080x1920. The window is portrait because the Layout setting is "
                         "Portrait.")
        # --main beside a second display: the main screen, by the same rule.
        self.assertEqual(at(window.placement(THIS_PC, main=True, layout="portrait")), PORT_AT)
        self.assertEqual(at(window.placement(THIS_PC, main=True, layout="landscape")), LAND_AT)
        # Nothing known about the display: the shape alone.
        self.assertEqual(window.placement([], layout="portrait")["size"], (1096, 1959))
        self.assertEqual(window.placement([], layout="landscape")["size"], (1936, 1119))

    def test_the_flags_shape_the_window_against_the_setting_and_say_the_page_is_drawn_smaller(self):
        p = window.placement(FOUR_K, landscape=True, layout="portrait")
        self.assertEqual(at(p), LAND_AT)
        self.assertEqual((p["layout"], p["flag"], p["smaller"]), ("portrait", "landscape", 56))
        self.assertTrue(window.describe(p, "Edge").endswith(
            "so the page gets about 1920x1080. The Layout setting is Portrait, so the page is drawn smaller in this "
            "landscape window: about 56 % of full size. Without --landscape the window would be portrait."))
        self.assertTrue(window.needs_telling({}, p), "said from the shortcut too")
        q = window.placement(FOUR_K, portrait=True, layout="landscape")
        self.assertEqual(at(q), PORT_AT)
        self.assertEqual((q["flag"], q["smaller"]), ("portrait", 56))
        self.assertTrue(window.describe(q, "Edge").endswith(
            "The Layout setting is Landscape, so the page is drawn smaller in this portrait window: about 56 % of full "
            "size. Without --portrait the window would be landscape."))
        self.assertTrue(window.needs_telling({}, q))
        # A flag that agrees with the setting, or any flag with Follow the window: no note.
        for kw in ({"portrait": True, "layout": "portrait"}, {"landscape": True, "layout": "landscape"},
                   {"portrait": True}, {"landscape": True}):
            r = window.placement(FOUR_K, **kw)
            self.assertIsNone(r["smaller"], kw)
            self.assertFalse(window.needs_telling({}, r), kw)
            self.assertNotIn("Layout", window.describe(r, "Edge"), kw)
        # A launch handed to a running browser, or one that ended at once, says only that.
        self.assertEqual(window.opened_text(p, "Edge", {"handed": True}), window.HANDED_TEXT % ("Edge", "Edge"))
        self.assertEqual(window.opened_text(p, "Edge", {"exit_code": 3}), window.ENDED_TEXT % ("Edge", 3))
        self.assertEqual(window.opened_text(p, "Edge", {}), window.describe(p, "Edge"))

    def test_a_screen_with_no_room_for_the_forced_shape(self):
        hd = [mon(0, 0, 1920, 1080, primary=True, taskbar=48)]
        p = window.placement(hd, layout="portrait")
        self.assertEqual((p["position"], p["size"], p["page"], p["capped"]), ((412, 0), (1096, 1032), (1080, 993), True))
        self.assertEqual(p["smaller"], 52)                    # min(1080 / 1080, 993 / 1920)
        self.assertEqual(window.describe(p, "Edge"),
                         "Opened the dashboard window (Edge) on the main screen: a 1096x1032 window at 412,0, so the "
                         "page gets about 1080x993. The screen has no room for more. The Layout setting is Portrait, "
                         "so the page is drawn smaller in this landscape window: about 52 % of full size.")
        # Review T124, F3: no flag, so no box (the design's box is for a flag over the setting): printed and logged.
        self.assertFalse(p["against"])
        self.assertFalse(window.needs_telling({}, p))
        # --portrait against a forced Landscape there: the capped window is landscape, which the layout fits.
        q = window.placement(hd, portrait=True, layout="landscape")
        self.assertEqual((q["page"], q["smaller"]), ((1080, 993), None))
        self.assertNotIn("Layout", window.describe(q, "Edge"))
        self.assertFalse(window.needs_telling({}, q))
        # A main display stood on end, a forced Landscape: the capped window is portrait.
        r = window.placement([mon(0, 0, 1080, 1920, primary=True, taskbar=48)], layout="landscape")
        self.assertEqual((r["size"], r["page"], r["smaller"]), ((1080, 1119), (1064, 1080), 55))

    def test_on_a_screen_with_no_room_the_flag_is_not_named_as_the_cause(self):
        """Review T124, F1: Portrait forced and `--landscape` on 1920x1080 said "Without --landscape the
        window would be portrait", but without the flag the window is 1096x1032: landscape, and drawn
        at the same 52 %. The sentence comes only when the window without the flag would hold the page
        at full size."""
        hd = [mon(0, 0, 1920, 1080, primary=True, taskbar=48)]
        p = window.placement(hd, landscape=True, layout="portrait")
        self.assertEqual((p["size"], p["page"], p["smaller"]), ((1920, 1032), (1904, 993), 52))
        self.assertEqual((p["against"], p["fits_without"]), (True, False))
        self.assertEqual(window.placement(hd, layout="portrait")["smaller"], 52, "without the flag: as small")
        self.assertTrue(window.describe(p, "Edge").endswith(
            "The Layout setting is Portrait, so the page is drawn smaller in this landscape window: about 52 % of full "
            "size."))
        self.assertNotIn("Without --", window.describe(p, "Edge"))
        self.assertTrue(window.needs_telling({}, p), "a flag over the setting: said in a box from pythonw")
        # A flag that agrees with the setting on that screen: no flag sentence, and no box.
        q = window.placement(hd, portrait=True, layout="portrait")
        self.assertEqual((q["smaller"], q["against"]), (52, False))
        self.assertNotIn("Without --", window.describe(q, "Edge"))
        self.assertFalse(window.needs_telling({}, q))
        # The same flag on the 4K screen: the window without it would be portrait at full size, so it is named.
        f = window.placement(FOUR_K, landscape=True, layout="portrait")
        self.assertEqual((f["against"], f["fits_without"]), (True, True))
        self.assertIn("Without --landscape the window would be portrait.", window.describe(f, "Edge"))

    def test_with_main_beside_a_second_display_the_window_without_the_flag_is_on_the_main_screen(self):
        """Review T124, round 3 (its mutant N3): `fits_without` asks about the window `open --main`
        would make without the flag, on the main screen, not the full-screen one on the side
        display (where the page is never drawn smaller). A 1920x1080 main screen with a side display,
        Portrait forced, `--main --landscape`: without the flag the window is 1096x1032, as small."""
        two = [mon(0, 0, 1920, 1080, primary=True, taskbar=48), mon(1920, 0, 1080, 1920)]
        p = window.placement(two, main=True, landscape=True, layout="portrait")
        self.assertEqual((p["where"], p["size"], p["smaller"]), ("main", (1920, 1032), 52))
        self.assertEqual((p["against"], p["fits_without"]), (True, False))
        self.assertNotIn("Without --", window.describe(p, "Edge"))
        self.assertTrue(window.needs_telling({}, p))

    def test_nothing_known_about_the_display_and_a_flag_against_the_setting(self):
        """Review T124, F5 (W6): with no displays known the window is the shape alone; a flag
        against the setting still gives the note, the flag sentence and the box."""
        p = window.placement([], landscape=True, layout="portrait")
        self.assertEqual((p["position"], p["size"], p["page"], p["smaller"]), (None, (1936, 1119), (1920, 1080), 56))
        self.assertEqual((p["against"], p["fits_without"]), (True, True))
        self.assertEqual(window.describe(p, "Edge"),
                         "Opened the dashboard window (Edge) on the main screen: a 1936x1119 window, so the page gets "
                         "about 1920x1080. The Layout setting is Portrait, so the page is drawn smaller in this "
                         "landscape window: about 56 % of full size. Without --landscape the window would be portrait.")
        self.assertTrue(window.needs_telling({}, p))
        q = window.placement([], portrait=True, layout="landscape")
        self.assertEqual((q["size"], q["smaller"]), ((1096, 1959), 56))
        self.assertTrue(window.needs_telling({}, q))

    def test_an_exactly_square_page_is_portrait_as_the_page_has_it(self):
        """Review T124, F5 (W10): the page's fit treats the exact square as portrait (web/style.css,
        `@media (orientation: portrait)`, which includes the square): a forced Portrait fits it, a
        forced Landscape is drawn smaller in a window the note calls portrait."""
        sq = [mon(0, 0, 1096, 1200, primary=True)]
        p = window.placement(sq, layout="landscape")
        self.assertEqual((p["size"], p["page"], p["smaller"]), ((1096, 1119), (1080, 1080), 56))
        self.assertIn("so the page is drawn smaller in this portrait window: about 56 % of full size.",
                      window.describe(p, "Edge"))
        q = window.placement(sq, layout="portrait")
        self.assertEqual((q["page"], q["smaller"]), ((1080, 1161), None))
        self.assertIsNone(window.drawn_at("portrait", (1080, 1080)))

    def test_drawn_at_is_the_pages_own_percentage(self):
        self.assertEqual(window.drawn_at("portrait", (1920, 1080)), 56)       # the design's 56 %
        self.assertEqual(window.drawn_at("landscape", (1080, 1920)), 56)
        self.assertIsNone(window.drawn_at("portrait", (1080, 1920)))
        self.assertIsNone(window.drawn_at("landscape", (1920, 1080)))
        self.assertIsNone(window.drawn_at("portrait", (1000, 1000)), "the exact square counts as portrait")
        self.assertEqual(window.drawn_at("landscape", (1000, 1000)), 52)
        self.assertEqual(window.drawn_at("landscape", (2160, 3840)), 113, "112.5 rounds up, as Math.round does")
        for layout in NOT_FORCED:
            self.assertIsNone(window.drawn_at(layout, (1920, 1080)), layout)
        self.assertIsNone(window.drawn_at("portrait", None))

    def test_a_second_display_is_unchanged_whatever_the_setting(self):
        for mons in layout_arrangements():
            if len(mons) < 2:
                continue
            today = line_of(window.placement(mons))
            for layout in ("landscape", "portrait"):
                for portrait, landscape in ((False, False), (True, False), (False, True)):
                    p = window.placement(mons, portrait=portrait, landscape=landscape, layout=layout)
                    self.assertEqual((p["where"], line_of(p)), ("side", today), (mons, layout, portrait, landscape))
                    self.assertIsNone(p["smaller"])
                    self.assertEqual(window.layout_note(p), "")
                    self.assertFalse(window.needs_telling({}, p))
        for layout in ("auto", "landscape", "portrait"):
            self.assertEqual(at(window.placement(THIS_PC, layout=layout)), SIDE_AT, layout)


class LayoutThroughOpen(unittest.TestCase):
    """T059: `open` reads the Layout setting from the running instance it opens the window for (its
    /api/status `page`, the live value the new page is drawn with), and shapes a window on the main
    screen by it. Every outside call is patched, as in HandedOverLine; the command line is the one
    `open_window` would build from the placement `open` gave it."""

    def run_open(self, status, *flags, monitors=FOUR_K, console=True, config_page=None):
        cli = load_cli()
        res = {"outcome": "opened", "text": "", "pid": 4242, "created": 1.0, "name": "msedge.exe", "owned": True,
               "handed": False, "exit_code": None, "ticket": False, "place": None, "cmd": None, "pages": 0,
               "waited": 0.0, "tab": False}
        with lib.TempDir() as d:
            data = d / "data"
            if config_page is not None:                 # the file says one thing, the instance another
                data.mkdir()
                service.write_json(data / "config.json", {"page": {"orientation": config_page}})
            # Review T124, F2: whatever the code under test does, it cannot reach the live port or the
            # default data folder: a temporary --data, a free --port, and no service start.
            with mock.patch.object(cli, "_ensure_running", return_value=(0, {"healthy": True, "port": 1})), \
                    mock.patch.object(service, "launch_background", side_effect=AssertionError("a service was started")), \
                    mock.patch.object(cli, "HAS_CONSOLE", console), \
                    mock.patch.object(service, "instance_status", return_value=status), \
                    mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                    mock.patch.object(window, "profile_dir", return_value=d / "profile"), \
                    mock.patch.object(winutil, "monitors", return_value=monitors), \
                    mock.patch.object(window, "open_window", return_value=res) as ow, \
                    mock.patch.object(winutil, "message_box") as box:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = cli.main(["open", "--data", str(data), "--port", str(h.free_port())] + list(flags))
            log = (data / "service.log").read_text(encoding="utf-8")
        self.assertEqual(code, 0, buf.getvalue())
        self.assertEqual(ow.call_count, 1)
        place = ow.call_args[0][5]
        return at(place), buf.getvalue(), box.call_args_list, log

    def test_the_running_instances_setting_shapes_the_window(self):
        for word, want in (("auto", LAND_AT), ("landscape", LAND_AT), ("portrait", PORT_AT)):
            got, out, boxes, _ = self.run_open({"page": {"orientation": word, "from": "config.json"}, "pages": 0})
            self.assertEqual(got, want, word)
            self.assertEqual(boxes, [])
            if word == "auto":
                self.assertNotIn("Layout", out)
                self.assertIn("Opened the dashboard window (Edge) on the main screen: a 1936x1119 window at 952,496, so "
                              "the page gets about 1920x1080.\n", out, "today's line, nothing added")
            else:
                self.assertIn("The window is %s because the Layout setting is %s." % (word, word.capitalize()), out)
        # The instance's value, not the file's: an instance that does not say it (from before the setting)
        # gets today's window though config.json says Portrait.
        got, out, _, _ = self.run_open({"pages": 0}, config_page="portrait")
        self.assertEqual(got, LAND_AT)
        got, out, _, _ = self.run_open({"page": {"orientation": "portrait"}}, config_page="landscape")
        self.assertEqual(got, PORT_AT)

    def test_a_setting_that_cannot_be_read_is_todays_window_without_an_error(self):
        statuses = [None, {}, [], "portrait", {"page": None}, {"page": "portrait"}, {"page": {}},
                    {"page": {"orientation": "Portrait"}}, {"page": {"orientation": ["portrait"]}},
                    {"page": {"orientation": 1}}, {"page": {"orientation": None}}]
        for st in statuses:
            got, out, boxes, log = self.run_open(st)
            self.assertEqual(got, LAND_AT, st)
            self.assertNotIn("Layout", out, st)
            self.assertEqual(boxes, [], st)
            self.assertNotIn("ERROR", log, st)
        got, _, _, _ = self.run_open(None, "--portrait")
        self.assertEqual(got, PORT_AT, "--portrait as before")

    def test_layout_of_gives_one_of_the_three_words(self):
        cli = load_cli()
        for word in ("auto", "landscape", "portrait"):
            self.assertEqual(cli.layout_of({"page": {"orientation": word, "from": "config.json"}}), word)
        for st in (None, {}, [], "portrait", {"page": None}, {"page": "portrait"}, {"page": {}},
                   {"page": {"orientation": "Portrait"}}, {"page": {"orientation": " portrait"}},
                   {"page": {"orientation": ["portrait"]}}, {"page": {"orientation": 1}}):
            self.assertEqual(cli.layout_of(st), "auto", st)

    def test_the_flags_win_over_the_setting_and_say_the_page_is_drawn_smaller(self):
        cli = load_cli()
        got, out, boxes, log = self.run_open({"page": {"orientation": "portrait"}}, "--landscape")
        self.assertEqual(got, LAND_AT)
        note = ("The Layout setting is Portrait, so the page is drawn smaller in this landscape window: about 56 % of "
                "full size. Without --landscape the window would be portrait.")
        self.assertIn(note, out)
        self.assertEqual(boxes, [], "printed with a console")
        self.assertIn(note, log)
        got, out, _, _ = self.run_open({"page": {"orientation": "landscape"}}, "--portrait")
        self.assertEqual(got, PORT_AT)
        self.assertIn("The Layout setting is Landscape, so the page is drawn smaller in this portrait window: about "
                      "56 % of full size. Without --portrait the window would be landscape.", out)
        # From the shortcut (no console): an information box, after the log line.
        got, out, boxes, _ = self.run_open({"page": {"orientation": "portrait"}}, "--landscape", console=False)
        self.assertEqual(out, "")
        self.assertEqual(len(boxes), 1)
        (title, text), kw = boxes[0]
        self.assertEqual((title, kw), (cli.TITLE, {"error": False}))
        self.assertTrue(text.startswith("Opened the dashboard window (Edge) on the main screen: a 1936x1119 window"))
        self.assertTrue(text.endswith(note))
        # A flag that agrees with the setting: no note, no box.
        got, out, boxes, _ = self.run_open({"page": {"orientation": "portrait"}}, "--portrait", console=False)
        self.assertEqual((got, boxes), (PORT_AT, []))

    def test_portrait_and_landscape_together_are_refused(self):
        """Review T124, F2: with only `open_window` patched and no --data, a broken refusal went on to
        start a real service on the live port with the default data folder. Now nothing can be started
        whatever the code does: the service start is patched to fail the test, the data folder is a
        temporary one, and the browser lookup and the displays are patched too."""
        cli = load_cli()
        err, out = io.StringIO(), io.StringIO()
        with lib.TempDir() as d, contextlib.redirect_stderr(err), contextlib.redirect_stdout(out), \
                mock.patch.object(cli, "_ensure_running", side_effect=AssertionError("a service start was asked for")) as er, \
                mock.patch.object(service, "launch_background", side_effect=AssertionError("a service was started")) as lb, \
                mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "profile_dir", return_value=d / "profile"), \
                mock.patch.object(winutil, "monitors", return_value=FOUR_K), \
                mock.patch.object(window, "open_window") as ow, mock.patch.object(winutil, "message_box"):
            with self.assertRaises(SystemExit) as cm:
                cli.main(["open", "--data", str(d / "data"), "--port", str(h.free_port()), "--portrait", "--landscape"])
        self.assertEqual(cm.exception.code, 2)
        self.assertIn("not allowed with argument", err.getvalue())
        er.assert_not_called()
        lb.assert_not_called()
        ow.assert_not_called()

    def test_no_flag_on_a_screen_with_no_room_is_printed_and_logged_not_boxed(self):
        """Review T124, F3: a forced layout, no flag, a screen too small for that shape: the note is
        printed with a console and logged, and from the shortcut there is no box (the page shows its
        own note; the design's box is for a flag over the setting)."""
        hd = [mon(0, 0, 1920, 1080, primary=True, taskbar=48)]
        note = ("The Layout setting is Portrait, so the page is drawn smaller in this landscape window: about 52 % of "
                "full size.")
        got, out, boxes, log = self.run_open({"page": {"orientation": "portrait"}}, monitors=hd, console=False)
        self.assertEqual((got, out, boxes), (["--window-position=412,0", "--window-size=1096,1032"], "", []))
        self.assertIn(note, log)
        got, out, boxes, log = self.run_open({"page": {"orientation": "portrait"}}, monitors=hd)
        self.assertIn(note, out)
        self.assertEqual(boxes, [])
        # A flag over the setting there: the box, with the note but no flag sentence (F1).
        got, out, boxes, log = self.run_open({"page": {"orientation": "portrait"}}, "--landscape", monitors=hd,
                                             console=False)
        self.assertEqual(len(boxes), 1)
        self.assertTrue(boxes[0][0][1].endswith(note), boxes[0][0][1])
        # The same with a side display and --main (review T124, round 3, N3).
        got, out, boxes, log = self.run_open({"page": {"orientation": "portrait"}}, "--main", "--landscape",
                                             monitors=hd + [mon(1920, 0, 1080, 1920)])
        self.assertEqual(got, ["--window-position=0,0", "--window-size=1920,1032"])
        self.assertIn(note, out)
        self.assertNotIn("Without --", out)

    def test_nothing_known_about_the_display_and_a_flag_against_the_setting_is_boxed(self):
        got, out, boxes, log = self.run_open({"page": {"orientation": "portrait"}}, "--landscape", monitors=[],
                                             console=False)
        self.assertEqual(got, ["--window-size=1936,1119"])
        self.assertEqual(len(boxes), 1)
        self.assertTrue(boxes[0][0][1].endswith("about 56 % of full size. Without --landscape the window would be "
                                                "portrait."), boxes[0][0][1])

    def test_a_second_display_is_unchanged(self):
        for word in ("auto", "landscape", "portrait"):
            got, out, boxes, _ = self.run_open({"page": {"orientation": word}}, monitors=THIS_PC)
            self.assertEqual((got, boxes), (SIDE_AT, []), word)
            self.assertNotIn("Layout", out)
        got, out, _, _ = self.run_open({"page": {"orientation": "portrait"}}, "--portrait", monitors=THIS_PC)
        self.assertEqual(got, SIDE_AT)
        self.assertIn("--portrait is for the main screen: on the second display the window takes the display's own "
                      "shape.", out)
        got, out, _, _ = self.run_open({"page": {"orientation": "portrait"}}, "--landscape", monitors=THIS_PC)
        self.assertEqual(got, SIDE_AT)
        self.assertIn("--landscape is for the main screen: on the second display the window takes the display's own "
                      "shape.", out)
        got, _, _, _ = self.run_open({"page": {"orientation": "portrait"}}, "--main", monitors=THIS_PC)
        self.assertEqual(got, PORT_AT, "--main: the main screen, by the setting")


class Browser(unittest.TestCase):
    def test_a_named_browser(self):
        with lib.TempDir() as d:
            exe = d / "mybrowser.exe"
            exe.write_bytes(b"")
            self.assertEqual(window.find_browser(str(exe)), exe.resolve())
            self.assertIsNone(window.find_browser(str(d / "missing.exe")))
            self.assertIsNone(window.find_browser("nosuchbrowser-%d" % os.getpid()))
            self.assertIsNone(window.find_browser(str(d)), "a folder is not a browser")
            self.assertIsNone(window.find_browser("a\u0000b"), "a NUL is not found, not a crash")
            self.assertIsNone(window.find_browser(str(d) + "\\a\u0000b.exe"))
            var = "%SCDASH_T_BROWSER%" if winutil.IS_WINDOWS else "$SCDASH_T_BROWSER"
            with mock.patch.dict(os.environ, {"SCDASH_T_BROWSER": str(d)}):
                self.assertEqual(window.find_browser(' "%s%smybrowser.exe" ' % (var, os.sep)), exe.resolve(),
                                 "environment variables expanded, quotes and spaces taken off")

    def test_a_bare_name_is_never_looked_up_in_the_current_folder(self):
        """T019 probe H: `--browser msedge.exe` in a folder holding a file of that name took that
        file, and `shutil.which` also takes a .bat there through PATHEXT (hidden when the shell
        sets NoDefaultCurrentDirectoryInExePath, which is why it is unset here)."""
        name = "scdashbrowser%d" % os.getpid()
        with lib.TempDir() as d, lib.TempDir() as onpath:
            (d / (name + ".exe")).write_bytes(b"")
            (d / (name + "b.bat")).write_text("@echo off\r\n", encoding="ascii")
            old = os.getcwd()
            env = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
            env["PATH"] = os.pathsep.join([".", "", "relative-folder", os.environ.get("PATH", "")])
            os.chdir(d)
            try:
                with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(winutil, "app_path", return_value=None):
                    self.assertIsNone(window.find_browser(name + ".exe"))
                    self.assertIsNone(window.find_browser(name))
                    self.assertIsNone(window.find_browser(name + "b"))
                    self.assertIsNone(window.on_path(name + ".exe"))
                    (onpath / (name + ".exe")).write_bytes(b"")
                    os.environ["PATH"] = os.pathsep.join([".", str(onpath)])
                    self.assertEqual(window.find_browser(name), onpath / (name + ".exe"))
                    self.assertEqual(window.find_browser(name + ".exe"), onpath / (name + ".exe"))
                    rel = "." + os.sep + name + ".exe"
                    self.assertEqual(window.find_browser(rel), (d / (name + ".exe")).resolve(),
                                     "a path with a folder in it is a path")
                    if winutil.IS_WINDOWS:
                        # T037 finding 7: "C:name.exe" is the current folder on drive C, and was found there.
                        drive = os.path.splitdrive(str(d))[0]
                        self.assertTrue((Path(drive + name + ".exe")).is_file(), "the probe's premise")
                        self.assertIsNone(window.find_browser(drive + name + ".exe"))
                        self.assertIsNone(window.find_browser(drive + "." + os.sep + name + ".exe"))
            finally:
                os.chdir(old)

    def test_a_named_program_is_found_through_app_paths_first(self):
        with lib.TempDir() as d, lib.TempDir() as onpath:
            registered = d / "registered" / "mybrowser.exe"
            registered.parent.mkdir()
            registered.write_bytes(b"")
            (onpath / "mybrowser.exe").write_bytes(b"")
            with mock.patch.dict(os.environ, {"PATH": str(onpath)}), \
                    mock.patch.object(winutil, "app_path", side_effect=lambda exe: str(registered)
                                      if exe.lower() == "mybrowser.exe" else None):
                self.assertEqual(window.find_browser("mybrowser.exe"), registered)
                self.assertEqual(window.find_browser("mybrowser"), registered)
            with mock.patch.dict(os.environ, {"PATH": str(onpath)}), \
                    mock.patch.object(winutil, "app_path", return_value=None):
                self.assertEqual(window.find_browser("mybrowser"), onpath / "mybrowser.exe")

    @unittest.skipUnless(winutil.IS_WINDOWS, "App Paths is a Windows registry key")
    def test_edge_then_chrome_by_default(self):
        found = window.find_browser()
        if found is None:
            self.skipTest("neither Edge nor Chrome is installed")
        self.assertIn(found.name.lower(), ("msedge.exe", "chrome.exe"))
        edge = winutil.app_path("msedge.exe")
        if edge and Path(edge).is_file():
            self.assertEqual(found, Path(edge), "Edge comes first")
        self.assertEqual(window.browser_label(found), "Edge" if found.name.lower() == "msedge.exe" else "Chrome")
        self.assertIsNone(winutil.app_path("nosuchprogram-%d.exe" % os.getpid()))

    def test_the_profile_folder(self):
        with lib.TempDir() as d:
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(d)}):
                self.assertEqual(window.profile_dir(None, live=d / "LIVE"), d / "scdash" / "browser")
                self.assertEqual(window.profile_dir("%LOCALAPPDATA%\\other" if winutil.IS_WINDOWS else "$LOCALAPPDATA/other",
                                                    live=d / "LIVE"), (d / "other").resolve())
            prof = d / "browser"
            self.assertFalse(window.profile_in_use(prof))
            prof.mkdir()
            self.assertFalse(window.profile_in_use(prof))
            (prof / ("lockfile" if winutil.IS_WINDOWS else "SingletonLock")).write_bytes(b"")
            self.assertTrue(window.profile_in_use(prof))
            self.assertTrue(window.profile_in_use(prof, boot=time.time() - 60))
            self.assertFalse(window.profile_in_use(prof, boot=time.time() + 60), "older than the Windows start")
        self.assertEqual(window.PROFILE_SHOWN, r"%LOCALAPPDATA%\scdash\browser")

    def test_each_refused_profile_value(self):
        with lib.TempDir() as d:
            repo, live = d / "LIVE" / "repo", d / "LIVE"
            repo.mkdir(parents=True)
            local = d / "AppData" / "Local"
            refused = {
                "relative": "browser",
                "relative with a folder": "sub\\browser",
                "a NUL": "C:\\a\u0000b",
                "inside the repo": str(repo / "dashboard" / "browser"),
                "the repo itself": str(repo),
                "inside the game folder": str(live / "browser"),
                "Edge's own": str(local / "Microsoft" / "Edge" / "User Data"),
                "inside Edge's own": str(local / "Microsoft" / "Edge" / "User Data" / "Default"),
                "Edge Beta's own": str(local / "Microsoft" / "Edge Beta" / "User Data"),
                "Chrome's own": str(local / "Google" / "Chrome" / "User Data"),
                # T037 (mutation N40): Chrome's other channels.
                "Chrome Canary's own": str(local / "Google" / "Chrome SxS" / "User Data"),
                # T037 finding 8: other Chromium browsers, and a prefix that hid the repo.
                "Brave's own": str(local / "BraveSoftware" / "Brave-Browser" / "User Data" / "Default"),
                "Vivaldi's own": str(local / "Vivaldi" / "User Data"),
                "Chromium's own": str(local / "Chromium" / "User Data"),
                "any User Data that holds Local State": str(local / "Some Browser" / "User Data" / "Default"),
                "inside the repo, with \\\\?\\": "\\\\?\\" + str(repo / "browser"),
                "inside the repo, with \\\\.\\": "\\\\.\\" + str(repo / "browser"),
                "inside the game folder, with \\\\?\\": "\\\\?\\" + str(live / "browser"),
                # T037 (mutations N53, N54): the setting resolved, and compared as Windows does.
                "into the repo through ..": str(d / "elsewhere" / ".." / "LIVE" / "repo" / "browser"),
                "the repo in another letter case": str(repo).upper() + "\\browser",
            }
            (local / "Some Browser" / "User Data").mkdir(parents=True)
            (local / "Some Browser" / "User Data" / window.EVERYDAY_MARK).write_text("{}", encoding="utf-8")
            junction = d / "junction"
            try:
                import _winapi
                _winapi.CreateJunction(str(repo), str(junction))
                self.addCleanup(lambda: os.path.isdir(junction) and os.rmdir(junction))
                refused["into the repo through a junction"] = str(junction / "browser")
            except (ImportError, AttributeError, OSError):
                pass
            if not winutil.IS_WINDOWS:
                for why in [w for w in refused if "\\\\" in w or "case" in w]:
                    del refused[why]
            for why, value in refused.items():
                with self.assertRaises(window.Refused, msg=why) as cm:
                    window.profile_dir(value, live=live, repo=repo)
                self.assertIn(window.PROFILE_SETTING, str(cm.exception), why)
            if winutil.IS_WINDOWS:
                self.assertIn("into the repo through a junction", refused, "the junction case ran")
                # resolve() gives an existing folder its real letter case, so compare as Windows does
                # on the words themselves too (mutation N54).
                self.assertTrue(window._inside(r"C:\Some\REPO\browser", r"c:\some\repo"))
                self.assertFalse(window._inside(r"C:\Some\REPO2\browser", r"c:\some\repo"))
                # The prefix: ignored when comparing, and not in the folder the browser is given.
                self.assertTrue(window._inside(r"\\?\C:\Some\repo\browser", r"C:\Some\repo"))
                self.assertTrue(window._inside(r"\\?\UNC\srv\share\repo\b", r"\\srv\share\repo"))
                ok = d / "scdash-browser"
                for pre in ("\\\\?\\", "\\\\.\\"):
                    got = window.profile_dir(pre + str(ok), live=live, repo=repo)
                    self.assertEqual(got, ok.resolve(), pre)
                    self.assertFalse(str(got).startswith("\\\\"), pre)
            if os.path.isdir(junction):
                os.rmdir(junction)                     # the link only, before the folder it points into goes
            for ok in (d / "scdash-browser", local / "Microsoft" / "Edge" / "scdash", local / "User Data",
                       d / "LIVE2" / "browser"):              # beside the game folder, its name a prefix of the other
                self.assertEqual(window.profile_dir(str(ok), live=live, repo=repo), ok.resolve())
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(repo)}):
                with self.assertRaises(window.Refused):
                    window.profile_dir(None, live=live, repo=repo)
            clone = d / "elsewhere" / "clone"                # a clone outside any game folder
            with self.assertRaises(window.Refused) as cm:
                window.profile_dir(str(clone / "browser"), live=None, repo=clone)
            self.assertIn("inside this repo", str(cm.exception))

    def test_a_batch_file_with_a_character_cmd_reads_is_refused(self):
        place = window.placement([])
        for ch in "&|<>^%\"":
            cmd = window.command(Path("C:/b/fake.cmd"), Path("C:/p%sq" % ch), "http://127.0.0.1:1/", place)
            self.assertIn("batch file", window.batch_problem(cmd) or "", ch)
            with self.assertRaises(window.Refused):
                window.launch(cmd)
        ok = window.command(Path("C:/b/fake.cmd"), Path("C:/plain folder/p"), "http://127.0.0.1:1/", place)
        self.assertIsNone(window.batch_problem(ok))
        exe = window.command(Path("C:/b/msedge.exe"), Path("C:/p&q"), "http://127.0.0.1:1/", place)
        self.assertIsNone(window.batch_problem(exe), "only a batch file is parsed again")
        # T037 (mutation N55): the batch file's own path is read by cmd.exe too.
        own = window.command(Path("C:/a&b/fake.cmd"), Path("C:/plain folder/p"), "http://127.0.0.1:1/", place)
        self.assertIn("batch file", window.batch_problem(own) or "")

    @unittest.skipUnless(winutil.IS_WINDOWS, "job objects and creation flags are Windows")
    def test_launch_breaks_away_from_the_callers_job_and_falls_back(self):
        calls = []

        class Spy:
            def __init__(self, cmd, **kw):
                calls.append(kw)
                if fail_first and len(calls) == 1:
                    raise PermissionError(5, "Access is denied")
                self.pid = 1
        cmd = window.command(Path("C:/b/msedge.exe"), Path("C:/p"), "http://127.0.0.1:1/", window.placement([]))
        for fail_first in (False, True):
            calls.clear()
            with mock.patch.object(subprocess, "Popen", Spy):
                window.launch(cmd)
            self.assertTrue(calls[0]["creationflags"] & subprocess.CREATE_BREAKAWAY_FROM_JOB)
            for kw in calls:
                self.assertTrue(kw["creationflags"] & subprocess.CREATE_NO_WINDOW)
                self.assertTrue(kw["creationflags"] & subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                self.assertTrue(kw["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP)
                self.assertEqual(os.path.normcase(kw["cwd"]), os.path.normcase(str(Path.home())))
            self.assertEqual(len(calls), 2 if fail_first else 1)
            if fail_first:
                self.assertFalse(calls[1]["creationflags"] & subprocess.CREATE_BREAKAWAY_FROM_JOB)

    def test_launch_leaves_the_compatibility_layer_out_of_the_browsers_environment(self):
        # T475: with __COMPAT_LAYER set (seen 2026-12-08, inherited from VS Code) Edge relaunches itself
        # and the process started is not the browser, so open_window would misjudge whose window it is.
        calls = []

        class Spy:
            def __init__(self, cmd, **kw):
                calls.append(kw)
                self.pid = 1
        cmd = window.command(Path("C:/b/msedge.exe"), Path("C:/p"), "http://127.0.0.1:1/", window.placement([]))
        for name in ("__COMPAT_LAYER", "__compat_layer"):
            calls.clear()
            with mock.patch.dict(os.environ, {name: "RunAsInvoker", "SCDASH_T_KEEP": "1"}), \
                    mock.patch.object(subprocess, "Popen", Spy):
                window.launch(cmd)
                self.assertTrue([k for k in os.environ if k.upper() == "__COMPAT_LAYER"], "this process keeps it")
            env = calls[0]["env"]
            self.assertEqual([k for k in env if k.upper() == "__COMPAT_LAYER"], [], name)
            self.assertEqual(env.get("SCDASH_T_KEEP"), "1", "the rest of the environment is passed on")
        clean = {k: v for k, v in os.environ.items() if k.upper() != "__COMPAT_LAYER"}
        calls.clear()
        with mock.patch.dict(os.environ, clean, clear=True), mock.patch.object(subprocess, "Popen", Spy):
            window.launch(cmd)
        self.assertNotIn("env", calls[0], "without the variable the launch inherits the environment as it is")
        self.assertEqual(window.browser_env({"__Compat_Layer": "x", "A": "1"}), {"A": "1"})
        self.assertIsNone(window.browser_env({"A": "1"}))


# ---------------------------------------------------------------------------- no console

def load_cli():
    spec = importlib.util.spec_from_file_location("scdash_cli_under_test", str(h.SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class NoConsole(unittest.TestCase):
    """Run from the shortcut, `open` has no console: what the user must see goes into a message
    box, and a problem into the service's log as well."""

    def test_problems_go_to_a_message_box_and_the_log(self):
        cli = load_cli()
        with lib.TempDir() as d:
            paths = service.Paths(d / "data")
            with mock.patch.object(winutil, "message_box") as box:
                out = cli._Out(paths, console=False)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(out.fail("no browser"), 1)
                    self.assertEqual(out.tell("already open"), 0)
                    out.say("Started: pid 1")
                    self.assertEqual(out.fail("not running.", 2, detail="Not started: port 1 is taken."), 2)
                self.assertEqual(buf.getvalue(), "", "nothing printed")
                self.assertEqual(box.call_args_list, [mock.call(cli.TITLE, "no browser", error=True),
                                                      mock.call(cli.TITLE, "already open", error=False),
                                                      mock.call(cli.TITLE, "not running. Not started: port 1 is taken.",
                                                                error=True)])
            text = paths.log.read_text(encoding="utf-8")
            self.assertIn(" ERROR open: no browser", text)
            self.assertIn(" ERROR open: not running. Not started: port 1 is taken.", text)
            self.assertNotIn("already open", text)
            self.assertNotIn("Started", text)
            with mock.patch.object(winutil, "message_box") as box:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    cli._Out(paths, console=True).fail("again")
                    cli._Out(paths, console=True).fail("lead.", detail="the reason, printed already")
                self.assertEqual(box.call_count, 0)
                self.assertIn("again", buf.getvalue())
                self.assertNotIn("the reason", buf.getvalue(), "a reason printed by a step is not printed again")
            self.assertIn("lead. the reason, printed already", paths.log.read_text(encoding="utf-8"))

    def test_an_unexpected_error_is_caught_with_its_traceback_in_the_log(self):
        """T019: `"browser": "a\\u0000b"` under pythonw ended with exit 1 and nothing shown or logged."""
        cli = load_cli()
        with lib.TempDir() as d:
            data = d / "data"
            # Review T124 (round 3): a port of its own and no service start, whatever the code under test does.
            with mock.patch.object(cli, "_open", side_effect=RuntimeError("deep inside")), \
                    mock.patch.object(service, "launch_background", side_effect=AssertionError("a service was started")), \
                    mock.patch.object(cli, "HAS_CONSOLE", False), mock.patch.object(winutil, "message_box") as box:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    code = cli.main(["open", "--data", str(data), "--port", str(h.free_port())])
            self.assertEqual(code, 1)
            self.assertEqual(buf.getvalue(), "")
            self.assertEqual(box.call_count, 1)
            (title, text), kw = box.call_args
            self.assertTrue(kw["error"])
            self.assertIn("RuntimeError", text)
            self.assertIn("service.log", text)
            log = (data / "service.log").read_text(encoding="utf-8")
            self.assertIn("ERROR open: failed with an unexpected error", log)
            self.assertIn("Traceback", log)
            self.assertIn("deep inside", log)
            with mock.patch.object(cli, "_open", side_effect=RuntimeError("again")), \
                    mock.patch.object(service, "launch_background", side_effect=AssertionError("a service was started")), \
                    mock.patch.object(cli, "HAS_CONSOLE", True), mock.patch.object(winutil, "message_box") as box:
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    self.assertEqual(cli.main(["open", "--data", str(data), "--port", str(h.free_port())]), 1)
            self.assertEqual(box.call_count, 0)
            self.assertIn("RuntimeError", out.getvalue())
            self.assertIn("Traceback", err.getvalue())

    def test_nothing_is_opened_unless_the_instance_is_healthy(self):
        cli = load_cli()
        with lib.TempDir() as d:
            data = d / "data"
            data.mkdir()
            service.write_json(data / "config.json", {"window": {"profile": str(d / "profile")}})
            fake = FakeBrowser(d)
            for code, info in ((0, {"healthy": False, "port": 1, "run": None}), (0, None), (2, {"healthy": True, "port": 1})):
                with mock.patch.object(cli, "_ensure_running", return_value=(code, info)), \
                        mock.patch.object(service, "launch_background", side_effect=AssertionError("a service was started")), \
                        mock.patch.object(window, "launch") as launch, mock.patch.object(winutil, "message_box"):
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertNotEqual(cli.main(["open", "--data", str(data), "--port", str(h.free_port()),
                                                      "--browser", str(fake.program)]), 0)
                    self.assertEqual(launch.call_count, 0, (code, info))

    def test_log_lines_are_never_written_through_a_link(self):
        cli = load_cli()
        with lib.TempDir() as d:
            paths = service.Paths(d / "data")
            with mock.patch.object(service, "link_on_the_way", return_value=paths.log):
                cli._log_line(paths, "ERROR", "through a link")
            self.assertFalse(paths.log.exists())
            cli._log_line(paths, "ERROR", "plain")
            self.assertIn("ERROR open: plain", paths.log.read_text(encoding="utf-8"))

    @unittest.skipUnless(winutil.IS_WINDOWS, "a Windows message box")
    def test_already_open_is_information_not_a_warning(self):
        with mock.patch.object(winutil._user32, "MessageBoxW") as mb:
            winutil.message_box("t", "already open", error=False)
            winutil.message_box("t", "broken", error=True)
        info, err = (c.args[3] for c in mb.call_args_list)
        self.assertEqual(info & 0xF0, 0x40, "MB_ICONINFORMATION")
        self.assertEqual(err & 0xF0, 0x10, "MB_ICONERROR")


class HandedOverLine(unittest.TestCase):
    """T098: when the launch went to a browser already running from the profile, `open` says that
    this browser placed the window itself, how to move it, and not where `placement` meant it to
    go (the lead's decision of 2026-11-30: say so; no refusal, no moving the window)."""

    def test_open_during_a_stall_opens_nothing(self):
        """Review T143: while the main loop is stuck the server still answers, no page can connect,
        so the wait for one ended empty and a second window opened. `open` now stops when the
        status says the loop is not turning; with it turning (or no block) it opens as before."""
        cli = load_cli()
        for loop, opens in (({"turning": False, "last_turn_s": 95.2}, False), ({"turning": True}, True),
                            (None, True)):
            res = {"outcome": "already_open", "text": "The dashboard window is already open.", "pages": 1}
            with lib.TempDir() as d:
                data = d / "data"
                with mock.patch.object(cli, "_ensure_running", return_value=(0, {"healthy": True, "port": 1})), \
                        mock.patch.object(cli, "HAS_CONSOLE", True), \
                        mock.patch.object(service, "instance_status", return_value={"loop": loop}), \
                        mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                        mock.patch.object(window, "profile_dir", return_value=d / "profile"), \
                        mock.patch.object(winutil, "monitors", return_value=[mon(0, 0, 3840, 2160, primary=True)]), \
                        mock.patch.object(window, "open_window", return_value=res) as ow, \
                        mock.patch.object(winutil, "message_box"):
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                        code = cli.main(["open", "--data", str(data), "--port", str(h.free_port())])
            self.assertEqual((code, ow.call_count), (0, 1) if opens else (1, 0), loop)
            if not opens:
                self.assertIn("main loop has not turned for 95 s", buf.getvalue())

    def run_open(self, handed, console=True, exit_code=None):
        cli = load_cli()
        res = {"outcome": "opened", "text": "", "pid": 4242, "created": 1.0, "name": "msedge.exe", "owned": False,
               "handed": handed, "exit_code": exit_code, "ticket": False, "place": None, "cmd": None, "pages": 0, "waited": 0.0, "tab": False}
        with lib.TempDir() as d:
            data = d / "data"
            with mock.patch.object(cli, "_ensure_running", return_value=(0, {"healthy": True, "port": 1})), \
                    mock.patch.object(service, "launch_background", side_effect=AssertionError("a service was started")), \
                    mock.patch.object(cli, "HAS_CONSOLE", console), \
                    mock.patch.object(service, "instance_status", return_value={}), \
                    mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                    mock.patch.object(window, "profile_dir", return_value=d / "profile"), \
                    mock.patch.object(winutil, "monitors", return_value=[mon(0, 0, 3840, 2160, primary=True)]), \
                    mock.patch.object(window, "open_window", return_value=res) as ow, \
                    mock.patch.object(winutil, "message_box") as box:
                self.log_at_box = []
                log_file = data / "service.log"
                box.side_effect = lambda *a, **k: self.log_at_box.append(
                    log_file.exists() and " open: started " in log_file.read_text(encoding="utf-8"))
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = cli.main(["open", "--data", str(data), "--port", str(h.free_port())])
            log = (data / "service.log").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertEqual(ow.call_count, 1)
        if console:
            self.assertEqual(box.call_count, 0)
            return buf.getvalue(), log
        self.assertEqual(buf.getvalue(), "", "nothing printed without a console")
        return box.call_args_list, log

    def test_from_the_shortcut_the_handed_over_line_is_a_box(self):
        """The lead's decision (2026-11-30): with no console (pythonw, the shortcut) the line is an
        information box, as "already open" is; the log line stays."""
        cli = load_cli()
        boxes, log = self.run_open(handed=True, console=False)
        self.assertEqual(boxes, [mock.call(cli.TITLE, window.HANDED_TEXT % ("Edge", "Edge"), error=False)])
        self.assertEqual(self.log_at_box, [True], "the log line is written before the box, which waits")
        self.assertIn("was already running", log)
        boxes, log = self.run_open(handed=False, console=False)
        self.assertEqual(boxes, [], "a window of its own needs no box: the window appearing is the news")
        self.assertIn("Opened the dashboard window (Edge) on the main screen", log)

    def test_a_handed_over_launch_says_the_running_browser_placed_it(self):
        out, log = self.run_open(handed=True)
        self.assertIn(window.HANDED_TEXT % ("Edge", "Edge"), out)
        self.assertIn("close the dashboard window (Alt+F4) and open it again", out)
        self.assertNotIn("Opened the dashboard window (Edge) on the main screen", out, "not where it meant to go")
        self.assertIn("was already running", log)

    def test_a_browser_that_ended_at_start_is_said(self):
        """T099: ended within the wait with a code other than 0: no window may have opened, and
        `open` says so, in a box from the shortcut, after the log line."""
        cli = load_cli()
        out, log = self.run_open(handed=False, exit_code=5)
        self.assertIn(window.ENDED_TEXT % ("Edge", 5), out)
        self.assertNotIn("Opened the dashboard window", out)
        self.assertIn("ended within 5 s of being started, with exit code 5", log)
        boxes, _ = self.run_open(handed=False, exit_code=5, console=False)
        self.assertEqual(boxes, [mock.call(cli.TITLE, window.ENDED_TEXT % ("Edge", 5), error=False)])
        self.assertEqual(self.log_at_box, [True])
        out, _ = self.run_open(handed=False, exit_code=0)
        self.assertIn("Opened the dashboard window (Edge) on the main screen", out, "0 and not handed: as before")

    def test_a_window_of_its_own_says_where_it_went(self):
        out, log = self.run_open(handed=False)
        self.assertIn("Opened the dashboard window (Edge) on the main screen", out)
        self.assertNotIn("already running", out)

    def test_the_text_alone(self):
        place = window.placement([mon(0, 0, 3840, 2160, primary=True)])
        self.assertEqual(window.opened_text(place, "Edge", {"handed": False}), window.describe(place, "Edge"))
        self.assertEqual(window.opened_text(place, "Edge", {}), window.describe(place, "Edge"))
        self.assertEqual(window.opened_text(place, "Chrome", {"handed": True}), window.HANDED_TEXT % ("Chrome", "Chrome"))


# ---------------------------------------------------------------------------- shortcut, icon

@unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
class Shortcut(unittest.TestCase):
    def test_the_shortcut_runs_open_through_pythonw(self):
        with lib.TempDir() as d:
            r = h.cli("shortcut", "--folder", d)
            # Plan T627: under the tests' fence no dashboard window is looked up, so the shortcut is
            # written without a taskbar identity and the command exits 3 (tests/test_identity.py).
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("Open the window (`scdash.py open`), run `shortcut` again, then pin.", r.stdout)
            path = d / "SC Dashboard.lnk"
            self.assertTrue(path.is_file(), r.stdout)
            lnk = winutil.read_shortcut(path)
            pyw = Path(sys.executable).with_name("pythonw.exe")
            if pyw.is_file():
                self.assertEqual(os.path.normcase(lnk["target"]), os.path.normcase(str(pyw)))
            self.assertEqual(lnk["arguments"], '"%s" open' % h.SCRIPT.resolve())
            self.assertEqual(os.path.normcase(lnk["workdir"]), os.path.normcase(str(h.REPO.resolve())))
            self.assertEqual(os.path.normcase(lnk["icon"][0]), os.path.normcase(str(lib.DASHBOARD / "scdash.ico")))
            self.assertTrue(lnk["description"])
            self.assertFalse((Path(lib.TEST_DESKTOP) / "SC Dashboard.lnk").exists(), "not on the Desktop unasked")

    def test_desktop_puts_a_copy_on_the_desktop(self):
        desktop = Path(lib.TEST_DESKTOP)
        self.assertEqual(winutil.desktop_folder(), desktop, "the tests' Desktop is a temporary folder")
        self.assertNotIn(os.path.normcase(str(Path.home() / "Desktop")), os.path.normcase(str(desktop)))
        with lib.TempDir() as d:
            try:
                r = h.cli("shortcut", "--folder", d, "--desktop")
                self.assertEqual(r.returncode, 3, r.stdout + r.stderr)     # no window under the fence (T627)
                self.assertTrue((d / "SC Dashboard.lnk").is_file())
                lnk = winutil.read_shortcut(desktop / "SC Dashboard.lnk")
                self.assertEqual(lnk["arguments"], '"%s" open' % h.SCRIPT.resolve())
            finally:
                (desktop / "SC Dashboard.lnk").unlink(missing_ok=True)

    def test_a_shortcut_in_the_repo_is_never_committed(self):
        if shutil.which("git") is None:
            self.skipTest("no git")
        r = subprocess.run(["git", "check-ignore", "-q", "dashboard/SC Dashboard.lnk"], cwd=str(h.REPO),
                           capture_output=True, timeout=30)
        if r.returncode == 128:
            # git answers 128 when this copy is not a checkout at all (an export, a zip): then
            # nothing here can be committed, and there is no ignore rule to ask about.
            self.skipTest("not a git checkout")
        self.assertEqual(r.returncode, 0, "dashboard/SC Dashboard.lnk is not git-ignored")


class Icon(unittest.TestCase):
    def test_the_icon_has_the_sizes_windows_asks_for(self):
        data = (lib.DASHBOARD / "scdash.ico").read_bytes()
        reserved, kind, count = (int.from_bytes(data[i:i + 2], "little") for i in (0, 2, 4))
        self.assertEqual((reserved, kind), (0, 1), "an ICO file")
        sizes = {data[6 + 16 * i] or 256 for i in range(count)}
        self.assertTrue({16, 24, 32, 48, 256} <= sizes, sizes)
        self.assertTrue((lib.DASHBOARD / "make_icon.py").is_file(), "the icon's generator is kept beside it")


if __name__ == "__main__":
    unittest.main()
